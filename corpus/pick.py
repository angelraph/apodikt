"""Add found rules to the task list, each with the round it opens in.

Takes what `corpus.find` found, drops near copies and too many versions of the
same rule, and opens the rest at a steady pace. The order comes from a hash,
not from what our own miner can solve.

Answers are public, and a break is a recipe. So a contract that holds ether or
one of the main tokens on mainnet today is left out, and so is a token that still trades.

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
SAME_MONEY = 1000  # the same, for rules about a sum: one question, but it matters for every token


RPC = "https://ethereum-rpc.publicnode.com"
TOKENS = {
    "USDT": "0xdAC17F958D2ee523a2206206994597C13D831ec7", "USDC": "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48",
    "DAI": "0x6B175474E89094C44Da98b954EedeAC495271d0F", "WETH": "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2",
    "WBTC": "0x2260FAC5E5542a773Aa44fBCfeDf7C193bc2C599",
}

# What a trading pool may still hold before we call the token alive: about 100 dollars.
DUST = {"WETH": 3 * 10**16, "USDT": 100 * 10**6, "USDC": 100 * 10**6}
PAIRS = ("0x5C69bEe701ef814a2B6a3EDD4B1652CB9cc5aA6f", "0xC0AEe478e3658e2610c5F7A4A2E1777cE9e4f2Ac")  # Uniswap 2, SushiSwap
POOLS = "0x1F98431c8aD98523631AE4a59f267346ea31F984"  # Uniswap 3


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


def _ask(calls: list[tuple[str, list]]) -> list[str]:
    """Many questions to a mainnet node, twenty at a time."""
    out: list[str] = []
    for i in range(0, len(calls), 20):
        part = calls[i : i + 20]
        body = json.dumps([{"jsonrpc": "2.0", "id": n, "method": m, "params": ps} for n, (m, ps) in enumerate(part)])
        ask = urllib.request.Request(RPC, body.encode(), {"Content-Type": "application/json", "User-Agent": "corpus"})
        answers = _answers(ask)
        out += [answers[n] for n in range(len(part))]
    return out


def _word(address: str) -> str:
    return address[2:].lower().rjust(64, "0")


def _balance(token: str, of: str) -> tuple[str, list]:
    return "eth_call", [{"to": token, "data": "0x70a08231" + _word(of)}, "latest"]


def holding(addresses: list[str]) -> dict[str, list[str]]:
    """Which of these contracts hold ether or a main token on mainnet now."""
    asks = [(a, "ETH", ("eth_getBalance", [a, "latest"])) for a in addresses]
    asks += [(a, name, _balance(token, a)) for a in addresses for name, token in TOKENS.items()]
    out: dict[str, list[str]] = {}
    for (address, name, _), found in zip(asks, _ask([c for *_, c in asks])):
        if int(found, 16):
            out.setdefault(address, []).append(name)
    return out


def trading(addresses: list[str]) -> set[str]:
    """Which of these are tokens that people can still sell for a main token.

    A break of a money rule can be a way to make tokens from nothing. A contract
    that holds nothing itself can still hurt people whose money sits in a trading
    pool, so we look for pools on Uniswap versions 2 and 3 and SushiSwap.
    """
    asks = []
    for a in addresses:
        for main, dust in DUST.items():
            pair = _word(a) + _word(TOKENS[main])
            asks += [(a, main, dust, ("eth_call", [{"to": f, "data": "0xe6a43905" + pair}, "latest"])) for f in PAIRS]
            asks += [(a, main, dust, ("eth_call", [{"to": POOLS, "data": "0x1698ee82" + pair + f"{fee:064x}"}, "latest"])) for fee in (100, 500, 3000, 10000)]
    pools = [(a, main, dust, "0x" + found[-40:]) for (a, main, dust, _), found in zip(asks, _ask([c for *_, c in asks])) if int(found, 16)]
    held = _ask([_balance(TOKENS[main], pool) for _, main, _, pool in pools])
    return {a for (a, _, dust, _), found in zip(pools, held) if int(found, 16) > dust}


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
    known, checked = entries(), set()
    while True:  # each contract we leave out makes room for another one to check
        new = choose(rows, known)
        fresh = {r["address"]: "worth" in r for r in new if r["address"] not in checked}
        if not fresh:
            break
        checked |= set(fresh)
        rich = holding(sorted(fresh))
        alive = trading(sorted(a for a, money in fresh.items() if money and a not in rich))
        for address, what in rich.items():
            print("left out, holds", ", ".join(what), address)
        for address in sorted(alive):
            print("left out, still trades", address)
        rows = [r for r in rows if r["address"] not in rich and r["address"] not in alive]
    with open(FILE, "a", newline="\n") as f:
        for i, r in enumerate(new):
            opens = args.first + args.every * max(0, i + 1 - args.at_once)
            f.write(json.dumps({**{k: r[k] for k in (*FIELDS, "worth") if k in r}, "from": opens}) + "\n")
    print(sum(map(hard, rows)), "hard rules found,", len(new), "added")
    if new:
        print("last one opens in round", opens)


if __name__ == "__main__":
    main()
