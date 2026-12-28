"""Add found rules to the task list, each with the round it opens in.

Takes what `corpus.find` found, drops near copies and too many versions of the
same rule, and opens the rest at a steady pace. The order comes from a hash,
not from what our own miner can solve.

    python -m corpus.pick --first ROUND --every 2 found/*.jsonl
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter

from . import FILE, entries

FIELDS = ("id", "address", "contract", "params", "rule", "statement", "sha256")
SAME_CONTRACT = 3  # rules about one contract
SAME_NAME = 3      # rules about contracts that share a name
SAME_RULE = 8      # contracts asked the same question


def hard(row: dict) -> bool:
    return bool(row.get("id")) and not row.get("skipped") and "free_tool" in row and row["free_tool"] is None


def choose(rows: list[dict], known: dict[str, dict]) -> list[dict]:
    rows = sorted((r for r in rows if hard(r)), key=lambda r: hashlib.sha256(r["id"].encode()).hexdigest())
    used = {e["address"].lower() for e in known.values()}
    count, out, ids = Counter(), [], set(known)
    for r in rows:
        question = re.sub(r"\W|_", "", r["rule"]).lower()
        limits = {("contract", r["shape"]): SAME_CONTRACT, ("name", r["contract"].lower()): SAME_NAME, ("rule", question): SAME_RULE,
                  ("fee", "fee" in question or "tax" in question): SAME_RULE * 3 if "fee" in question or "tax" in question else len(rows),
                  ("copy", r["contract"].lower(), question): 1}
        if r["id"] in ids or r["address"].lower() in used or any(count[k] >= n for k, n in limits.items()):
            continue
        count.update(limits.keys())
        ids.add(r["id"])
        out.append(r)
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("found", nargs="+")
    p.add_argument("--first", type=int, required=True, help="round the first new task opens in; must be in the future")
    p.add_argument("--every", type=int, default=2, help="rounds between openings")
    p.add_argument("--at-once", type=int, default=0, help="tasks that open together in the first round")
    args = p.parse_args()
    rows = []
    for name in args.found:
        with open(name) as f:
            rows += [json.loads(line) for line in f]
    new = choose(rows, entries())
    with open(FILE, "a", newline="\n") as f:
        for i, r in enumerate(new):
            opens = args.first + args.every * max(0, i + 1 - args.at_once)
            f.write(json.dumps({**{k: r[k] for k in FIELDS}, "from": opens}) + "\n")
    print(sum(map(hard, rows)), "hard rules found,", len(new), "added")
    if new:
        print("last one opens in round", opens)


if __name__ == "__main__":
    main()
