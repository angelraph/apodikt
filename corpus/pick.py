"""Add found rules to the task list, each with the round it opens in.

Takes what `corpus.find` found, drops near copies and too many versions of the
same rule, and opens the rest at a steady pace. The order comes from a hash,
not from what our own miner can solve.

Answers are public, and a break is a recipe. So a contract that holds ether or
one of the main tokens on mainnet today is left out.

    python -m corpus.pick --first ROUND --every 2 found/*.jsonl
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import time
import urllib.request
from collections import Counter

from . import FILE, entries

FIELDS = ("id", "address", "contract", "params", "rule", "statement", "sha256")
SAME_CONTRACT = 3  # rules about one contract
SAME_NAME = 3      # rules about contracts that share a name
SAME_RULE = 8      # contracts asked the same question
SAME_MONEY = 40    # the same, for rules about a sum: one question, but it matters for every token


RPC = "https://ethereum-rpc.publicnode.com"
TOKENS = {
    "USDT": "0xdAC17F958D2ee523a2206206994597C13D831ec7", "USDC": "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48",
    "DAI": "0x6B175474E89094C44Da98b954EedeAC495271d0F", "WETH": "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2",
    "WBTC": "0x2260FAC5E5542a773Aa44fBCfeDf7C193bc2C599",
}


def _answers(ask: urllib.request.Request, tries: int = 6) -> dict[int, str]:
    """A dropped connection is tried again. An answer that never comes stops the run."""
    for left in reversed(range(tries)):
        try:
            with urllib.request.urlopen(ask, timeout=30) as r:
                return {x["id"]: x["result"] for x in json.load(r)}
        except (OSError, KeyError, ValueError):
            if not left:
                raise
            time.sleep(tries - left)
    raise AssertionError("unreachable")


def holding(addresses: list[str]) -> dict[str, list[str]]:
    """Which of these contracts hold ether or a main token on mainnet now."""
    asks = [(a, "ETH", "eth_getBalance", [a, "latest"]) for a in addresses]
    asks += [(a, name, "eth_call", [{"to": token, "data": "0x70a08231" + a[2:].lower().rjust(64, "0")}, "latest"])
             for a in addresses for name, token in TOKENS.items()]
    out: dict[str, list[str]] = {}
    for i in range(0, len(asks), 20):
        part = asks[i : i + 20]
        body = json.dumps([{"jsonrpc": "2.0", "id": n, "method": m, "params": ps} for n, (_, _, m, ps) in enumerate(part)])
        ask = urllib.request.Request(RPC, body.encode(), {"Content-Type": "application/json", "User-Agent": "corpus"})
        answers = _answers(ask)
        for n, (address, name, _, _) in enumerate(part):
            if int(answers[n], 16):
                out.setdefault(address, []).append(name)
    return out


def hard(row: dict) -> bool:
    return bool(row.get("id")) and not row.get("skipped") and "free_tool" in row and row["free_tool"] is None


def _copy(row: dict) -> tuple[str, str, str]:
    return "copy", row["contract"].lower(), re.sub(r"\W|_", "", row["rule"]).lower()


def choose(rows: list[dict], known: dict[str, dict]) -> list[dict]:
    rows = sorted((r for r in rows if hard(r)), key=lambda r: hashlib.sha256(r["id"].encode()).hexdigest())
    used = {e["address"].lower() for e in known.values()}
    count, out, ids = Counter({_copy(e) for e in known.values()}), [], set(known)
    for r in rows:
        question = re.sub(r"\W|_", "", r["rule"]).lower()
        alike = SAME_MONEY if "worth" in r else SAME_RULE
        limits = {("contract", r["shape"]): SAME_CONTRACT, ("name", r["contract"].lower()): SAME_NAME, ("rule", question): alike,
                  ("fee", "fee" in question or "tax" in question): SAME_RULE * 3 if "fee" in question or "tax" in question else len(rows),
                  _copy(r): 1}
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
    rich = holding(sorted({r["address"] for r in new}))
    for address, what in rich.items():
        print("left out, holds", ", ".join(what), address)
    rows = [r for r in rows if r["address"] not in rich]
    new = [r for r in new if r["address"] not in rich]
    with open(FILE, "a", newline="\n") as f:
        for i, r in enumerate(new):
            opens = args.first + args.every * max(0, i + 1 - args.at_once)
            f.write(json.dumps({**{k: r[k] for k in (*FIELDS, "worth") if k in r}, "from": opens}) + "\n")
    print(sum(map(hard, rows)), "hard rules found,", len(new), "added")
    if new:
        print("last one opens in round", opens)


if __name__ == "__main__":
    main()
