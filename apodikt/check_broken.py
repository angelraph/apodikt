"""Check a BROKEN certificate by running it.

A break is a list of transactions against a fresh deployment. It counts only
if one of the target's own `assert` statements fails. The compiler reports
that as Panic(0x01).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from eth.constants import BLANK_ROOT_HASH
from eth.db.atomic import AtomicDB
from eth.vm.execution_context import ExecutionContext
from eth.vm.forks.cancun.computation import CancunComputation
from eth.vm.forks.cancun.state import CancunState
from eth.vm.forks.cancun.transaction_context import CancunTransactionContext
from eth.vm.message import Message
from eth_abi import encode as abi_encode
from eth_hash.auto import keccak

from .encode import Task

PANIC_ASSERT = bytes.fromhex("4e487b71") + (1).to_bytes(32, "big")
TARGET = bytes.fromhex("aa" * 20)
DEPLOYER = bytes.fromhex("d0" * 20)
GAS = 30_000_000
MAX_STEPS = 64
MAX_VALUE = 2**96
MAX_DATA = 24_576
START_TIME = 1_800_000_000


class BadTrace(ValueError):
    pass


@dataclass(frozen=True)
class Outcome:
    ok: bool
    reason: str
    step: int | None = None


def _hex(v, limit=MAX_DATA) -> bytes:
    if not isinstance(v, str) or not re.fullmatch(r"0x([0-9a-fA-F]{2})*", v) or len(v) > 2 + 2 * limit:
        raise BadTrace("bad hex data")
    return bytes.fromhex(v[2:])


def _address(v) -> bytes:
    raw = _hex(v, 20)
    if len(raw) != 20 or raw == TARGET or int.from_bytes(raw, "big") < 2**16:
        raise BadTrace("address not allowed")
    return raw


def _uint(v, limit) -> int:
    if isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= limit:
        raise BadTrace("number out of range")
    return v


def selector(entry: dict) -> bytes:
    def kind(i):
        if i["type"].startswith("tuple"):
            return "(" + ",".join(kind(c) for c in i["components"]) + ")" + i["type"][5:]
        return i["type"]

    return keccak(f"{entry['name']}({','.join(kind(i) for i in entry['inputs'])})".encode())[:4]


def encode_call(entry: dict, args: list) -> str:
    return "0x" + (selector(entry) + abi_encode([i["type"] for i in entry["inputs"]], args)).hex()


class Machine:
    """A minimal EVM: fresh state, any senders, time only moves forward."""

    def __init__(self, gas: int = GAS):
        self.state = CancunState(AtomicDB(), None, BLANK_ROOT_HASH)
        self.time, self.block, self.gas = START_TIME, 20_000_000, gas

    def run(self, sender: bytes, to: bytes, data: bytes, value: int, create: bool = False):
        context = ExecutionContext(
            coinbase=b"\xcb" * 20, timestamp=self.time, block_number=self.block, difficulty=0,
            mix_hash=keccak(self.block.to_bytes(32, "big")), gas_limit=GAS, prev_hashes=[],
            chain_id=1, base_fee_per_gas=0, excess_blob_gas=0,
        )
        state = self.state
        state.execution_context = context
        if state.get_code(sender):
            raise BadTrace("a contract cannot send a transaction")
        if create and state.get_code(to):
            raise BadTrace("address already used")
        state.delta_balance(sender, value)
        state.increment_nonce(sender)
        state.mark_address_warm(sender)
        state.mark_address_warm(to)
        message = Message(
            gas=self.gas, sender=sender, value=value,
            to=b"" if create else to, create_address=to if create else None,
            data=b"" if create else data, code=data if create else state.get_code(to),
        )
        tx = CancunTransactionContext(gas_price=0, origin=sender)
        apply = CancunComputation.apply_create_message if create else CancunComputation.apply_message
        result = apply(state, message, tx)
        self.gas -= result.get_gas_used()
        # End of transaction. Hashing the state is skipped: nothing reads it.
        state.lock_changes()
        state.clear_transient_storage()
        return result


def _assert_failed(c) -> bool:
    """Did the target's own code, on its own storage, hit a failing assert?"""
    m = c.msg
    own = m.storage_address == TARGET and m.code_address == TARGET
    if own and c.is_error and c.output == PANIC_ASSERT:
        # A panic passed up from someone else's code is not the target's assert.
        borrowed = any(
            k.is_error and k.output == PANIC_ASSERT and k.msg.code_address != TARGET for k in c.children
        )
        if not borrowed:
            return True
    return any(_assert_failed(k) for k in c.children)


def check(task: Task, trace: dict) -> Outcome:
    try:
        return _check(task, trace)
    except (BadTrace, KeyError, TypeError) as err:
        return Outcome(False, f"malformed trace: {err}")
    except RecursionError:
        return Outcome(False, "trace nests too deeply")


def _check(task: Task, trace: dict) -> Outcome:
    if not isinstance(trace, dict) or not isinstance(trace.get("steps"), list):
        raise BadTrace("steps missing")
    steps = trace["steps"]
    if len(steps) > MAX_STEPS:
        raise BadTrace("too many steps")
    vm = Machine()
    init = bytes.fromhex(task.bytecode) + _hex(trace.get("constructor_args", "0x"))
    made = vm.run(DEPLOYER, TARGET, init, _uint(trace.get("deploy_value", 0), MAX_VALUE), create=True)
    if _assert_failed(made):
        return Outcome(True, "assert fails during deployment", -1)
    if made.is_error:
        return Outcome(False, "the target did not deploy with these arguments")

    for n, step in enumerate(steps):
        if not isinstance(step, dict):
            raise BadTrace("bad step")
        vm.time += _uint(step.get("wait", 0), 2**40)
        vm.block += 1
        create = "deploy" in step
        data = _hex(step["deploy"] if create else step.get("data", "0x"))
        to = _address(step["at"]) if create else (_address(step["to"]) if "to" in step else TARGET)
        result = vm.run(_address(step["from"]), to, data, _uint(step.get("value", 0), MAX_VALUE), create)
        if _assert_failed(result):
            return Outcome(True, "the target's assert fails", n)
        if vm.gas <= 0:
            return Outcome(False, "gas budget used up", n)
    return Outcome(False, "every transaction ran and no assert failed")
