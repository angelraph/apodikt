"""What free tools already solve. Those tasks earn nothing.

Two stages, both with step limits rather than timers:
  1. Z3's Horn solver (Spacer) on the compiler's own query.
  2. A seeded random tester for breaks.
"""
from __future__ import annotations

import random
import re

import z3
from eth_abi import encode as abi_encode

from . import check_broken
from .check_broken import BadTrace, Machine, _assert_failed, encode_call
from .encode import Task, _strip_comments

SPACER_RLIMIT = 60_000_000
FUZZ_RUNS = 2_000
FUZZ_LENGTH = 12
SENDERS = ["0x" + f"{b:02x}" * 20 for b in (0xB0, 0xB1, 0xB2)] + ["0x" + check_broken.DEPLOYER.hex()]


def spacer(task: Task, rlimit: int = SPACER_RLIMIT, seed: int = 0, seconds: int = 0) -> str:
    """HOLDS, BROKEN (claimed, without a runnable trace) or UNKNOWN."""
    answers = []
    for query in task.queries:
        ctx = z3.Context()
        s = z3.SolverFor("HORN", ctx=ctx)
        s.set("rlimit", rlimit)
        s.set("random_seed", seed)
        if seconds:
            s.set("timeout", seconds * 1000)
        s.add(z3.parse_smt2_string(query, ctx=ctx))
        try:
            answers.append(str(s.check()))
        except z3.Z3Exception:
            answers.append("unknown")
        if answers[-1] == "unsat":
            return "BROKEN"
    return "HOLDS" if all(a == "sat" for a in answers) else "UNKNOWN"


def constants(source: str) -> list[int]:
    found = {0, 1, 2, 3, 10, 100, 10**18, 2**255, 2**256 - 1}
    for m in re.finditer(r"\b(\d[\d_]*)(?:e(\d+))?\b", source):
        v = int(m.group(1).replace("_", "")) * 10 ** min(int(m.group(2) or 0), 77)
        found |= {v - 1, v, v + 1}
    return sorted(v for v in found if 0 <= v < 2**256)


def random_value(kind: str, rng: random.Random, pool: list[int]):
    if kind == "bool":
        return rng.random() < 0.5
    if kind == "address":
        return rng.choice(SENDERS)
    m = re.fullmatch(r"(u?)int(\d+)", kind)
    if m:
        bits = int(m.group(2)) - (0 if m.group(1) else 1)
        v = rng.choice(pool) if rng.random() < 0.6 else rng.getrandbits(rng.randint(1, bits))
        v %= 2**bits
        return v if m.group(1) or rng.random() < 0.7 else -v
    m = re.fullmatch(r"bytes(\d+)", kind)
    if m:
        return rng.randbytes(int(m.group(1)))
    if kind.endswith("]"):
        base, size = kind[: kind.rindex("[")], kind[kind.rindex("[") + 1 : -1]
        return [random_value(base, rng, pool) for _ in range(int(size) if size else rng.randint(0, 3))]
    if kind in ("bytes", "string"):
        return b"" if kind == "bytes" else ""
    raise BadTrace(f"type {kind} not supported by the tester")


def calls(task: Task) -> tuple[list[dict], list[dict]]:
    """Functions that change state, and those worth probing after each change.

    A rule added by `with_rule` holds the only added assert, so when the
    contract has none of its own, that one function is all there is to probe.
    """
    functions = [e for e in task.abi if e["type"] == "function"]
    actions = [e for e in functions if e["stateMutability"] not in ("view", "pure")]
    probes = [e for e in functions if e["stateMutability"] in ("view", "pure")]
    if len(re.findall(r"\bassert\s*\(", _strip_comments(task.source))) == 1:
        probes = [e for e in probes if e["name"] == "apodiktRule"] or probes
    return actions, probes


def fuzz(task: Task, runs: int = FUZZ_RUNS, length: int = FUZZ_LENGTH, seed: str = "") -> dict | None:
    """Return a shortest-prefix trace that breaks the rule, if one turns up."""
    rng = random.Random(task.task_id + seed)
    pool = constants(task.source)
    actions, probes = calls(task)
    ctor = next((e for e in task.abi if e["type"] == "constructor"), None)
    for _ in range(runs):
        try:
            kinds = [i["type"] for i in ctor["inputs"]] if ctor else []
            args = abi_encode(kinds, [random_value(k, rng, pool) for k in kinds])
            trace = {"constructor_args": "0x" + args.hex(), "steps": []}
            vm = Machine()
            made = vm.run(check_broken.DEPLOYER, check_broken.TARGET, bytes.fromhex(task.bytecode) + args, 0, True)
            if _assert_failed(made):
                return trace
            if made.is_error:
                continue
            for _ in range(length):
                for entry in ([rng.choice(actions)] if actions else []) + probes:
                    data = encode_call(entry, [random_value(i["type"], rng, pool) for i in entry["inputs"]])
                    payable = entry["stateMutability"] == "payable" and rng.random() < 0.7
                    step = {"from": rng.choice(SENDERS), "data": data,
                            "value": rng.choice([v for v in pool if v < 2**90]) if payable else 0,
                            "wait": rng.choice([0, 1, 12, 86_400]) if entry in actions else 0}
                    vm.time += step["wait"]
                    vm.block += 1
                    result = vm.run(bytes.fromhex(step["from"][2:]), check_broken.TARGET,
                                    bytes.fromhex(data[2:]), step["value"])
                    if _assert_failed(result):
                        trace["steps"].append(step)
                        return trace
                    if entry in actions and not result.is_error:
                        trace["steps"].append(step)
                    elif entry in actions:  # keep time consistent with the recorded trace
                        vm.time -= step["wait"]
                    if vm.gas < 5_000_000:
                        break
        except BadTrace:
            return None
    return None


def solves(task: Task, seconds: int = 0) -> str | None:
    """Which free tool settles this task, if any.

    Spacer saying BROKEN without a runnable trace settles nothing: nobody
    could be paid for it, and it may only be a gap in the compiler's model.
    """
    if fuzz(task):
        return "tester"
    return "spacer" if spacer(task, seconds=seconds) == "HOLDS" else None
