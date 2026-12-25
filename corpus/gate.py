"""Second, stricter pass over a study: only what survives becomes a task.

Every rule that looked hard gets the free tools' full budget again. Every
certificate is judged again. Survivors go into `corpus/tasks.jsonl`.

    python -m corpus.gate study.jsonl gated.jsonl [corpus/tasks.jsonl]
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from multiprocessing import Pool

from apodikt import baseline, certificate
from apodikt.encode import compile_task, with_rule

from .source import fetch

FIELDS = ("id", "address", "contract", "params", "rule", "statement", "sha256")


def needs_sum(row: dict) -> bool:
    """`balance <= supply` needs a fact about a sum, which proofs cannot state yet."""
    return re.search(r"(balance|saved|staked).*<=.*supply", row["rule"], re.IGNORECASE) is not None


def again(row: dict) -> dict:
    if "id" not in row or row.get("free_tool"):
        return row
    start = time.monotonic()
    source = fetch(row["address"], row["contract"], row["sha256"])
    task = compile_task(with_rule(source, row["contract"], row["rule"], row["params"]), row["contract"])
    if row.get("certificate"):
        verdict = certificate.judge(task, row["certificate"])
        row["miner"] = row["certificate"]["verdict"] if verdict["ok"] else None
        row["judged"] = verdict["reason"]
    unsettled_sum = needs_sum(row) and not row.get("miner")  # cannot become a task, so do not spend long on it
    if row.get("miner") != "HOLDS" and baseline.fuzz(task, runs=300 if unsettled_sum else baseline.FUZZ_RUNS):
        row["free_tool"] = "tester"
    elif row.get("miner") != "BROKEN" and not unsettled_sum:
        row["free_tool"] = "spacer" if baseline.spacer(task) == "HOLDS" else None
    row["gate_seconds"] = round(time.monotonic() - start, 1)
    return row


def main(study: str, target: str, tasks: str | None = None) -> None:
    with open(study) as f:
        rows = [json.loads(line) for line in f]
    done = {}
    if os.path.exists(target):
        with open(target) as f:
            done = {(r["address"], r["rule"]): r for r in map(json.loads, f)}
    todo = [r for r in rows if (r["address"], r["rule"]) not in done]
    todo.sort(key=lambda r: not r.get("certificate"))
    with Pool(4, maxtasksperchild=2) as pool, open(target, "a") as f:
        for row in pool.imap_unordered(again, todo):
            done[row["address"], row["rule"]] = row
            f.write(json.dumps(row) + "\n")
            f.flush()
    if tasks:
        hard = [r for r in done.values() if "id" in r and not r.get("free_tool") and (r.get("miner") or not needs_sum(r))]
        with open(tasks, "w", newline="\n") as f:
            for r in sorted(hard, key=lambda r: r["id"]):
                f.write(json.dumps({k: r[k] for k in FIELDS}) + "\n")
        print(len(hard), "tasks;", sum(bool(r.get("miner")) for r in hard), "settled by our miner")


if __name__ == "__main__":
    main(*sys.argv[1:4])
