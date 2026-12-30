"""Rules about the sum of a mapping, such as "all balances add up to the supply".

Solidity has no way to say "the total of every entry", and the compiler's model
has none either. So we keep a running total beside the contract. Every write to
the mapping, `m[k] = v;`, becomes

    { address key = k;  uint256 was = m[key];  m[key] = v;  total += m[key] - was; }

and `total(m)` can then be used in a rule. The total is exact. It is kept as
`apodiktHigh * 2**256 + apodiktSum`, so tokens that appear from nowhere are seen
even when they add up to a multiple of 2**256, as in the BeautyChain bug.

The key is worked out once: asking twice could give two answers, for example
when it depends on the gas that is left.

A missed write would allow a false proof. So this works from the compiler's own
syntax tree, and any use of the mapping that is not clearly a read or a plain
write on its own line makes the contract unsupported.
"""
from __future__ import annotations

import json
import re
import subprocess
from functools import lru_cache

SUM, HIGH = "apodiktSum", "apodiktHigh"
_TOTAL = re.compile(r"\btotal\(\s*(\w+)\s*\)")
_WHOLE = re.compile(r"\s*total\(\s*(\w+)\s*\)\s*(==|<=)\s*([^=<>&|!]+?)\s*")
# A key is copied into a local variable, so it must be a simple value.
_KEY = re.compile(r"address|bytes32|bool|u?int\d*")


# Add the change to the total. No step here can overflow, so none can revert and
# hide a transaction. One expression instead of branches keeps proofs about
# loops short, because every branch inside a loop needs a fact of its own.
_MAX = "type(uint256).max"
_CHANGE = f""" uint256 apodiktNow = ENTRY;
    uint256 apodiktStep = apodiktNow >= apodiktWas ? apodiktNow - apodiktWas : apodiktWas - apodiktNow;
    bool apodiktUp = apodiktNow >= apodiktWas;
    bool apodiktFits = apodiktUp ? {SUM} <= {_MAX} - apodiktStep : {SUM} >= apodiktStep;
    {HIGH} += apodiktFits ? int256(0) : apodiktUp ? int256(1) : int256(-1);
    {SUM} = apodiktUp
        ? (apodiktFits ? {SUM} + apodiktStep : {SUM} - ({_MAX} - apodiktStep) - 1)
        : (apodiktFits ? {SUM} - apodiktStep : {SUM} + ({_MAX} - apodiktStep) + 1); }}"""


def _unsupported(message: str):
    from .encode import Unsupported

    return Unsupported(message)


def used(rule: str) -> bool:
    return bool(_TOTAL.search(rule))


def expand(rule: str) -> str:
    """`total(m) == x` or `total(m) <= x`, as plain Solidity over the running total."""
    m = _WHOLE.fullmatch(rule)
    if not m or used(m[3]):
        raise _unsupported("a total rule must read total(mapping) == value or total(mapping) <= value")
    return f"{HIGH} == 0 && {SUM} {m[2]} {m[3]}"


def mapping(rule: str) -> str:
    return _TOTAL.search(rule)[1]


@lru_cache(maxsize=256)
def _tree(source: str) -> str:
    from .encode import EVM_VERSION, solc_path

    request = {"language": "Solidity", "sources": {"Task.sol": {"content": source}},
               "settings": {"evmVersion": EVM_VERSION, "outputSelection": {"*": {"": ["ast"]}}}}
    run = subprocess.run([solc_path(), "--standard-json"], input=json.dumps(request), capture_output=True, text=True, timeout=120)
    out = json.loads(run.stdout)
    for err in out.get("errors", []):
        if err["severity"] == "error":
            raise _unsupported("does not compile: " + err["message"].splitlines()[0])
    return json.dumps(out["sources"]["Task.sol"]["ast"])


def always(source: str) -> tuple[set[str], list[str]]:
    """What is true of any total, whatever the contract does: (names used, facts).

    The entries are never negative and the running total is exact, so no entry,
    and no two different entries together, can be larger than the total. A miner
    could not prove this, because a proof talks about a few entries at a time.
    """
    m = re.search(rf"(\w+)\s*;\s*uint256 internal {SUM}; int256 internal {HIGH};", source)
    if not m:
        return set(), []
    one, two, fits = f"(at {m[1]} apodikta)", f"(at {m[1]} apodiktb)", f"(= {HIGH} 0)"
    return {m[1], SUM, HIGH}, [f"(forall apodikta (and (>= {one} 0) (=> {fits} (<= {one} {SUM}))))",
                               f"(forall apodikta (forall apodiktb (=> (and {fits} (not (= apodikta apodiktb))) (<= (+ {one} {two}) {SUM}))))"]


def facts(source: str) -> list[str]:
    """What a proof about a total usually needs: numbers stay in their range."""
    m = re.search(rf"assert\({HIGH} == 0 && {SUM} (?:==|<=) ([^;]*)\);", source)
    if not m:
        return []
    names = [SUM, *(w for w in re.findall(r"[A-Za-z_]\w*", m[1]))]
    return [f"(= {HIGH} 0)", *(f for n in dict.fromkeys(names) for f in (f"(>= {n} 0)", f"(<= {n} {2**256 - 1})")),
            *_payouts(source, m[1].strip())]


def _payouts(source: str, whole: str) -> list[str]:
    """Paying a list of people: the sender paid for all of them before the loop,
    so halfway through, the total is short by what is still to be paid."""
    from .solver import to_smt

    out = []
    for m in re.finditer(r"\bfor\s*\(\s*uint\d*\s+(\w+)[^;]*;\s*\1\s*<\s*([\w.]+)\s*;[^)]*\)", source):
        for paid in re.finditer(r"\[apodiktKey\]\s*(?:\+=\s*|=[^;]*?(?:\+|\.add\()\s*)([\w.\[\]]+)\)?\s*;", source[m.end() : m.end() + 1500]):
            left, each, total = to_smt(m[2]), to_smt(paid[1]), to_smt(whole)
            if left and each and total:
                out += [f"(= (+ (+ (* {HIGH} {2**256}) {SUM}) (* (- {left} {m[1]}) {each})) {total})", f"(<= {m[1]} {left})", f"(>= {each} 0)"]
            break
    return list(dict.fromkeys(out))


def _walk(node, above=()):
    """Every node with the chain of (parent, field) that leads to it."""
    if isinstance(node, list):
        for x in node:
            yield from _walk(x, above)
    elif isinstance(node, dict):
        if "nodeType" in node:
            yield node, above
        for field, x in node.items():
            if isinstance(x, dict | list):
                yield from _walk(x, (*above, (node, field)) if "nodeType" in node else above)


def _calm(node, top) -> None:
    """Refuse anything inside the write that could change state on its own."""
    for n, _ in _walk(node):
        kind = n["nodeType"]
        if n is top:
            continue
        if kind == "Assignment" or kind == "UnaryOperation" and n["operator"] in ("++", "--", "delete"):
            raise _unsupported("a write to this mapping contains another write")
        if kind == "FunctionCall" and n["kind"] != "typeConversion":
            said = (n["expression"].get("typeDescriptions") or {}).get("typeString") or ""
            if not re.match(r"function \([^)]*\) (internal |external )?(pure|view)\b", said):
                raise _unsupported("a write to this mapping calls a function that may change state")
        if kind == "NewExpression":
            raise _unsupported("a write to this mapping creates a contract")


def _span(node) -> tuple[int, int]:
    start, length, _ = map(int, node["src"].split(":"))
    return start, start + length


def track(source: str, contract: str, name: str) -> str:
    """The same contract with a running total of `name` kept beside it."""
    # The tag of our GitHub check is fine: "@" cannot appear in code, only in comments and text.
    if "apodikt" in source.lower().replace("@custom:apodikt", ""):
        raise _unsupported("the name apodikt is reserved")
    if re.search(r"\b(delegatecall|callcode|assembly)\b", source):
        raise _unsupported("code that may write to any storage slot cannot be tracked")
    tree = json.loads(_tree(source))
    nodes = {n["id"]: n for n, _ in _walk(tree) if "id" in n}
    target = next((n for n in nodes.values() if n["nodeType"] == "ContractDefinition" and n["name"] == contract), None)
    if target is None:
        raise _unsupported(f"contract {contract} not found")
    line = target["linearizedBaseContracts"]
    found = [v for c in line for v in nodes[c]["nodes"]
             if v["nodeType"] == "VariableDeclaration" and v.get("stateVariable") and v["name"] == name]
    if len(found) != 1:
        raise _unsupported(f"no single mapping called {name}")
    var = found[0]
    kind = re.fullmatch(r"mapping\((\w+)(?: \w+)? => uint(\d+)(?: \w+)?\)", var["typeDescriptions"]["typeString"])
    if not kind or not _KEY.fullmatch(kind[1]):
        raise _unsupported(f"{name} is not a simple mapping of whole numbers")

    raw, edits = source.encode(), []
    declared = _span(var)[1]
    end = raw.index(b";", declared) + 1
    if raw[declared:end].strip() != b";":
        raise _unsupported(f"cannot read the declaration of {name}")
    edits.append((end, end, f" uint256 internal {SUM}; int256 internal {HIGH};"))

    for node, above in _walk(tree):
        if node.get("referencedDeclaration") != var["id"]:
            continue
        if node["nodeType"] != "Identifier":  # a path in documentation, `Base.balances`, or something new
            raise _unsupported(f"{name} is used in a way that cannot be tracked")
        entry, field = above[-1]
        if entry["nodeType"] != "IndexAccess" or field != "baseExpression":
            raise _unsupported(f"{name} is passed around as a whole")
        above = above[:-1]
        parent, field = above[-1]
        while parent["nodeType"] == "TupleExpression":  # brackets, or (a, m[k]) = f()
            entry, above = parent, above[:-1]
            parent, field = above[-1]
        writes = (parent["nodeType"] == "Assignment" and field == "leftHandSide"
                  or parent["nodeType"] == "UnaryOperation" and parent["operator"] in ("++", "--", "delete"))
        if not writes:
            continue
        if entry["nodeType"] != "IndexAccess":
            raise _unsupported(f"{name} is written in a group assignment")
        statement, field = above[-2]
        outer, place = above[-3]
        if statement["nodeType"] != "ExpressionStatement" or place in ("loopExpression", "initializationExpression"):
            raise _unsupported(f"{name} is written inside a larger expression")
        _calm(parent, parent)
        a, b = _span(entry["indexExpression"])
        key = raw[a:b].decode()
        start, stop = _span(statement)
        stop = raw.index(b";", stop) + 1 if raw[stop - 1 : stop] != b";" else stop
        if raw[_span(statement)[1] : stop].strip() not in (b"", b";"):
            raise _unsupported(f"cannot read a write to {name}")
        edits.append((start, start, f"{{ {kind[1]} apodiktKey = {key}; uint256 apodiktWas = {name}[apodiktKey]; "))
        edits.append((a, b, "apodiktKey"))
        edits.append((stop, stop, _CHANGE.replace("ENTRY", f"{name}[apodiktKey]")))

    for at, to, text in sorted(edits, key=lambda e: e[0], reverse=True):
        raw = raw[:at] + text.encode() + raw[to:]
    return raw.decode()
