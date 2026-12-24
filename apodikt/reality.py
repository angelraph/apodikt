"""Compare a proof with the real EVM.

A proof is about the compiler's model of Solidity. If that model is wrong, a
flawless proof can still be false. So we run the contract for real, read its
storage after every transaction, and evaluate the claimed invariant there.
One disagreement voids the proof and exposes the faulty model.
"""
from __future__ import annotations

import random

from eth_abi import encode as abi_encode
from eth_hash.auto import keccak

from . import baseline, formula
from .check_broken import DEPLOYER, TARGET, BadTrace, Machine, _assert_failed, encode_call
from .encode import Task

RUNS, LENGTH = 24, 10
KEYS = [int(a, 16) for a in baseline.SENDERS] + [int.from_bytes(TARGET, "big"), 0, 1, 2, 3, 10, 100]


class Unknown(Exception):
    """The value is not visible in storage, so this part is skipped."""


class Mapping:
    def __init__(self, view, slot: int, kind: dict):
        self.view, self.slot, self.kind = view, slot, kind

    def at(self, key):
        if isinstance(key, bool) or not isinstance(key, int):
            raise Unknown
        where = keccak((key % 2**256).to_bytes(32, "big") + self.slot.to_bytes(32, "big"))
        return self.view.read(int.from_bytes(where, "big"), 0, self.kind["value"])


class Struct:
    def __init__(self, view, slot: int, members: list[dict]):
        self.view, self.slot, self.members = view, slot, members

    def field(self, name: str):
        for m in self.members:
            if m["label"] == name.rsplit("_accessor_", 1)[-1]:
                return self.view.read(self.slot + int(m["slot"]), m["offset"], m["type"])
        raise Unknown


class Storage:
    def __init__(self, task: Task, vm: Machine):
        self.types = task.storage.get("types") or {}
        self.vars = {v["label"]: v for v in task.storage.get("storage", [])}
        self.state = vm.state

    def get(self, name: str):
        v = self.vars.get(name)
        if v is None:
            raise Unknown
        return self.read(int(v["slot"]), v["offset"], v["type"])

    def read(self, slot: int, offset: int, type_id: str):
        kind = self.types[type_id]
        if kind["encoding"] == "mapping":
            return Mapping(self, slot, kind)
        if "members" in kind:
            return Struct(self, slot, kind["members"])
        if kind["encoding"] != "inplace" or "base" in kind:
            raise Unknown
        size, text = int(kind["numberOfBytes"]), kind["label"]
        raw = self.state.get_storage(TARGET, slot) >> (8 * offset) & (2 ** (8 * size) - 1)
        if text == "bool":
            return bool(raw)
        if text.startswith("int") and raw >= 2 ** (8 * size - 1):
            return raw - 2 ** (8 * size)
        if text.startswith(("int", "uint", "address", "contract", "enum")):
            return raw
        raise Unknown


def evaluate(tree, get):
    """Three-valued: raises Unknown unless the answer is certain."""
    if isinstance(tree, str):
        if tree in ("true", "false"):
            return tree == "true"
        return int(tree) if tree.isdigit() else get(tree)
    op, raw = tree[0], tree[1:]
    if op in ("and", "or", "=>"):
        if op == "=>":
            op, raw = "or", [["not", raw[0]], raw[1]]
        decisive, unsure = op == "or", False
        for x in raw:
            try:
                if evaluate(x, get) is decisive:
                    return decisive
            except Unknown:
                unsure = True
        if unsure:
            raise Unknown
        return not decisive
    if op == "forall":
        # A failing key is certain; a passing sample says nothing about the rest.
        key, fact = raw
        for k in KEYS:
            try:
                if evaluate(fact, lambda n, k=k: k if n == key else get(n)) is False:
                    return False
            except Unknown:
                continue
        raise Unknown
    if op == "ite":
        return evaluate(raw[1] if evaluate(raw[0], get) else raw[2], get)
    xs = [evaluate(x, get) for x in raw]
    if op == "not":
        return not xs[0]
    if op == "at" and isinstance(xs[0], Mapping):
        return xs[0].at(xs[1])
    if op.startswith(".") and len(xs) == 1 and isinstance(xs[0], Struct):
        return xs[0].field(op[1:])
    if any(isinstance(x, Mapping | Struct) for x in xs) or op.startswith(".") or op in ("at", "len"):
        raise Unknown
    if op == "=":
        return xs[0] == xs[1]
    if op in ("<", "<=", ">", ">="):
        a, b = xs
        return {"<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b}[op]
    if op == "+":
        return sum(xs)
    if op == "-":
        return -xs[0] if len(xs) == 1 else xs[0] - xs[1]
    if op == "*":
        out = 1
        for x in xs:
            out *= x
        return out
    if op in ("div", "mod"):
        a, b = xs
        if b == 0:
            raise Unknown  # the logic leaves this undefined
        r = a % abs(b)
        return r if op == "mod" else (a - r) // b
    raise Unknown


def explore(task: Task, seed: str, look, runs: int = RUNS):
    """Drive the contract with random calls. `look(vm)` runs after each change
    and stops the search by returning True. Returns why it stopped, or None."""
    rng = random.Random(task.task_id + seed)
    pool = baseline.constants(task.source)
    actions, probes = baseline.calls(task)
    ctor = next((e for e in task.abi if e["type"] == "constructor"), None)
    for n in range(runs):
        values = pool if n % 2 else [rng.randint(1, 1000) for _ in range(6)]
        try:
            kinds = [i["type"] for i in ctor["inputs"]] if ctor else []
            args = abi_encode(kinds, [baseline.random_value(k, rng, values) for k in kinds])
            vm = Machine()
            made = vm.run(DEPLOYER, TARGET, bytes.fromhex(task.bytecode) + args, 0, True)
        except BadTrace:
            return None
        if made.is_error:
            continue
        if look(vm):
            return "deployment"
        for _ in range(LENGTH):
            for e in ([rng.choice(actions)] if actions else []) + probes:
                try:
                    data = encode_call(e, [baseline.random_value(i["type"], rng, values) for i in e["inputs"]])
                except BadTrace:
                    continue
                value = rng.choice([0, 1, 10**18]) if e["stateMutability"] == "payable" else 0
                vm.time += rng.choice([0, 12, 86_400, 40 * 86_400])
                vm.block += 1
                sender = rng.choice(baseline.SENDERS)
                result = vm.run(bytes.fromhex(sender[2:]), TARGET, bytes.fromhex(data[2:]), value)
                if _assert_failed(result):
                    return "assert"
                if not result.is_error and e in actions and look(vm):
                    return "transaction"
            if vm.gas < 2_000_000:
                break
    return None


def contradiction(task: Task, invariants: list[dict[str, str]], seed: str = "") -> str | None:
    trees = [formula.read(i["state"]) for i in invariants if "state" in i]

    def disagrees(vm):
        store = Storage(task, vm)
        for tree in trees:
            try:
                if evaluate(tree, store.get) is False:
                    return True
            except Unknown:
                continue
        return False

    return {
        None: None,
        "deployment": "a real deployment contradicts this proof",
        "transaction": "a real transaction sequence contradicts this proof",
        "assert": "a real transaction sequence breaks the rule this proof claims",
    }[explore(task, seed, disagrees)]
