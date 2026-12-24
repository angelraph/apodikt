"""Export studied tasks for the website, with calls decoded for readers.

    python -m corpus.site study.jsonl site/src/data/tasks.json
"""
from __future__ import annotations

import json
import sys

from eth_abi import decode

from apodikt.check_broken import selector
from apodikt.encode import compile_task, with_rule

from .source import fetch


def _plain(v):
    if isinstance(v, bytes):
        return "0x" + v.hex()
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    return v if isinstance(v, (bool, str)) else str(v)


def _call(abi, data: str) -> dict:
    raw = bytes.fromhex(data[2:])
    for e in abi:
        if e["type"] == "function" and selector(e) == raw[:4]:
            values = decode([i["type"] for i in e["inputs"]], raw[4:]) if e["inputs"] else ()
            return {"name": e["name"], "args": [
                {"name": i["name"], "type": i["type"], "value": _plain(v)} for i, v in zip(e["inputs"], values, strict=True)
            ]}
    return {"name": "fallback", "args": []}


def export(row: dict) -> dict:
    keep = ("id", "address", "contract", "params", "rule", "statement", "sha256", "free_tool", "miner", "certificate")
    out = {k: row.get(k) for k in keep}
    source = fetch(row["address"], row["contract"], row["sha256"])
    out["lines"] = source.count("\n") + 1
    if row.get("miner") == "BROKEN":
        task = compile_task(with_rule(source, row["contract"], row["rule"], row["params"]), row["contract"])
        out["bytecode"] = "0x" + task.bytecode
        out["calls"] = [_call(task.abi, s.get("data", "0x")) for s in row["certificate"]["trace"]["steps"]]
    return out


def main(study: str, target: str) -> None:
    with open(study) as f:
        rows = [r for r in map(json.loads, f) if "id" in r and "free_tool" in r]
    rows.sort(key=lambda r: (r["contract"], r["rule"]))
    with open(target, "w") as f:
        json.dump([export(r) for r in rows], f, indent=1)
    print(len(rows), "tasks written")


if __name__ == "__main__":
    main(*sys.argv[1:3])
