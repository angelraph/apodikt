"""Turn a Solidity contract with `assert` rules into a checkable task.

The pinned compiler does the translation: its SMTChecker emits constrained
Horn clauses (CHC). Anything the compiler says it cannot model precisely is
rejected here, because a proof about an imprecise model would mean little.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from functools import lru_cache

from . import totals

SOLC_VERSION = "0.8.39+commit.ce47f2c8"
EVM_VERSION = "cancun"
MAX_SOURCE_BYTES = 64_000

# Compiler messages that do not affect the meaning of the model.
_QUERY = "2339"  # "CHC: Requested query"
_BENIGN = {
    _QUERY,
    "5840",  # "N verification conditions could not be proved" (no solver attached)
    "1878",  # missing SPDX licence
    "3420",  # missing pragma
    "2018",  # mutability can be restricted
    "2072",  # unused local variable
    "5667",  # unused parameter
    "9207",  # `transfer` is deprecated
    "9302",  # return value of a low-level call ignored
    "8506",  # old ABI coder pragma
    "9170",  # comparing contract types is deprecated
    "6335",  # future keyword used as a name
    "2462",  # constructor visibility is ignored
    "3628",  # payable fallback without receive
}


_CODE_NOISE = re.compile(
    r"""//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'""", re.S
)


class Unsupported(ValueError):
    """The contract is outside what Apodikt can judge."""


@dataclass(frozen=True)
class Task:
    source: str
    contract: str
    abi: tuple
    bytecode: str
    queries: tuple[str, ...]
    storage: dict = field(default_factory=dict, compare=False)

    @property
    def task_id(self) -> str:
        blob = json.dumps([SOLC_VERSION, EVM_VERSION, self.contract, self.source])
        return hashlib.sha256(blob.encode()).hexdigest()


def solc_path() -> str:
    path = os.environ.get("APODIKT_SOLC") or os.path.expanduser("~/apodikt-env/bin/solc-0.8.39")
    if not os.path.exists(path):
        path = shutil.which("solc") or ""
    if not path:
        raise RuntimeError("solc not found; run scripts/setup.sh or set APODIKT_SOLC")
    return path


@lru_cache
def _version(path: str) -> str:
    return subprocess.run([path, "--version"], capture_output=True, text=True, timeout=30).stdout


def _strip_comments(source: str) -> str:
    return re.sub(r"//[^\n]*|/\*.*?\*/", " ", source, flags=re.S)


def with_rule(source: str, contract: str, rule: str, params: str = "") -> str:
    """Append a rule to a published contract without changing any of its code.

    `params`, such as "address a, address b", makes the rule hold for all values.
    A rule may use `total(balances)`; then a running total is kept beside the code.
    """
    if not re.fullmatch(r"(\w+ \w+(, \w+ \w+)*)?", params):
        raise Unsupported("parameters look like: address a, uint256 b")
    if not re.fullmatch(r"[\w\s.()\[\]+\-*/%<>=!&|,]{1,2000}", rule):
        raise Unsupported("a rule must be a plain Solidity expression")
    if totals.used(rule):
        source, rule = totals.track(source, contract, totals.mapping(rule)), totals.expand(rule)
    # Same-length blanking keeps positions, so comments cannot hide a brace.
    blank = _CODE_NOISE.sub(lambda m: re.sub(r"[^\n]", " ", m.group()), source)
    start = re.search(rf"\bcontract\s+{re.escape(contract)}\b[^{{]*{{", blank)
    if not start:
        raise Unsupported(f"contract {contract} not found")
    depth, i = 1, start.end()
    while depth and i < len(blank):
        depth += {"{": 1, "}": -1}.get(blank[i], 0)
        i += 1
    if depth:
        raise Unsupported("unbalanced braces")
    return source[: i - 1] + f"\n    function apodiktRule({params}) external view {{ assert({rule}); }}\n" + source[i - 1 :]


def compile_task(source: str, contract: str | None = None) -> Task:
    if len(source.encode()) > MAX_SOURCE_BYTES:
        raise Unsupported("source is too large")
    code = _strip_comments(source)
    if re.search(r"\bassembly\b", code):
        raise Unsupported("inline assembly is not modelled")
    if re.search(r"\bimport\b", code):
        raise Unsupported("flatten the contract first; imports are not resolved")
    if not re.search(r"\bassert\s*\(", code):
        raise Unsupported("no assert(...) rule found")

    names = re.findall(r"\bcontract\s+([A-Za-z_$][\w$]*)", code)
    if not names:
        raise Unsupported("no contract found")
    contract = contract or names[-1]

    request = {
        "language": "Solidity",
        "sources": {"Task.sol": {"content": source}},
        "settings": {
            "evmVersion": EVM_VERSION,
            "outputSelection": {"*": {"*": ["abi", "evm.bytecode.object", "storageLayout"]}},
            "modelChecker": {
                "engine": "chc",
                "solvers": ["smtlib2"],
                "targets": ["assert"],
                "contracts": {"Task.sol": [contract]},
                "printQuery": True,
                "showUnsupported": True,
                "extCalls": "untrusted",
                # The default encoding invents helper variables for x / y. In a
                # branch that is not taken those can contradict each other and
                # erase real executions, which would allow false proofs.
                "divModNoSlacks": True,
            },
        },
    }
    path = solc_path()
    if SOLC_VERSION not in _version(path):
        raise RuntimeError(f"wrong solc: Apodikt is pinned to {SOLC_VERSION}")
    run = subprocess.run(
        [path, "--standard-json"], input=json.dumps(request), capture_output=True, text=True, timeout=600
    )
    out = json.loads(run.stdout)

    queries = []
    for err in out.get("errors", []):
        code_, message = err.get("errorCode"), err["message"]
        if err["severity"] == "error":
            raise Unsupported("does not compile: " + message.splitlines()[0])
        if code_ == _QUERY:
            queries.append(message.split("\n", 1)[1])
        elif code_ not in _BENIGN:
            raise Unsupported(f"compiler warning {code_}: {message.splitlines()[0]}")
    if not queries:
        raise Unsupported("the compiler produced no proof query for this contract")

    built = out["contracts"]["Task.sol"].get(contract)
    if not built or not built["evm"]["bytecode"]["object"]:
        raise Unsupported(f"contract {contract} is missing or abstract")
    return Task(source, contract, tuple(built["abi"]), built["evm"]["bytecode"]["object"], tuple(queries),
                built.get("storageLayout") or {})
