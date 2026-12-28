"""Find new tasks: read published contracts, propose rules, keep the hard ones.

Goes through the index of verified mainnet contracts, keeps those the compiler
can model, and proposes rules from the names and types of their own variables
("minted never exceeds maxSupply"). A rule survives only if neither free tool
can settle it with its full budget. Nothing here says a surviving rule is true.

    python -m corpus.find --shard 0/12 --minutes 40 --out found.jsonl
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import time
import urllib.request
from multiprocessing import Pool

from apodikt import baseline, chc
from apodikt.encode import Unsupported, _strip_comments, compile_task, with_rule

from .source import COMMIT, REPO, fetch

INDEX = f"https://raw.githubusercontent.com/{REPO}/{COMMIT}/contracts/mainnet/contracts.json"
PER_CONTRACT = 8  # rules tried for one contract

DONE = {"minted", "sold", "claimed", "raised", "withdrawn", "paid", "released", "burned", "used", "spent",
        "distributed", "counter", "count", "current", "reserved", "redeemed", "issued", "filled"}
CAP = {"max", "cap", "limit", "supply", "total", "goal", "maximum", "hardcap", "allocation"}
NARROW = {"per", "tx", "wallet", "address", "user", "account", "transaction", "holder"}
OPEN, SHUT = {"start", "begin", "opening", "starts", "started"}, {"end", "finish", "closing", "ends", "deadline", "expiry"}
FEE = {"fee", "fees", "tax", "percent", "percentage", "royalty", "commission", "bps"}
TIME = {"time", "timestamp", "date", "at", "deadline", "until", "block"}
SUMMED = re.compile(r"balance|saved|staked|deposit|share", re.I)  # needs a fact about a sum


def words(name: str) -> set[str]:
    return {w.lower() for w in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", name)}


def at_most(low: str, high: str) -> bool:
    """Do the names suggest that `low` should never pass `high`?"""
    a, b = words(low), words(high)
    if a & OPEN and b & SHUT and not a & SHUT:
        return True
    if a & {"min", "minimum"} and b & {"max", "maximum"}:
        return a - {"min", "minimum"} == b - {"max", "maximum"}
    return bool(a & DONE and b & CAP and not a & CAP - {"total", "supply"} and not (a | b) & {"price", "fee", "cost"})


def pairs(names: list[str], fixed: set[str]) -> list[tuple[str, str]]:
    return [(a, b) for a in names for b in names if a != b and not {a, b} <= fixed and at_most(a, b)]


def propose(source: str, storage: dict) -> list[tuple[str, str, str]]:
    """(params, rule, statement) for one contract, most telling first."""
    types = storage.get("types") or {}
    seen: dict[str, dict] = {v["label"]: types[v["type"]] for v in storage.get("storage", [])}
    label = {n: t["label"] for n, t in seen.items()}
    code = _strip_comments(source)
    fixed = set(re.findall(r"\buint\d*\s+(?:(?:public|private|internal|constant|immutable)\s+)*(?:constant|immutable)\s+"
                           r"(?:(?:public|private|internal)\s+)?(\w+)", code))
    numbers = [n for n, t in label.items() if t.startswith("uint")]
    out = []
    for a, b in pairs([*numbers, *sorted(fixed)], fixed):
        if not (words(a) | words(b)) & NARROW:
            out.append(("", f"{a} <= {b}", f"{a} never exceeds {b}."))
    for name, kind in seen.items():
        value = types.get(kind.get("value", ""), {})
        key = (types.get(kind.get("key", ""), {}).get("label") or "").split(" ")[0]
        key = "address" if key == "contract" else key
        if not value or not re.fullmatch(r"address|u?int\d*|bytes32", key):
            continue
        params, spot = f"{key} a", f"{name}[a]"
        if value.get("members"):
            fields = {m["label"]: types[m["type"]]["label"] for m in value["members"]}
            amounts = [f for f, t in fields.items() if t.startswith("uint")]
            for x, y in pairs(amounts, set()):
                out.append((params, f"{spot}.{x} <= {spot}.{y}", f"In every {name} entry, {x} never exceeds {y}."))
            for who in [f for f, t in fields.items() if t.startswith("address")][:1]:
                for x in amounts[:2]:
                    out.append((params, f"{spot}.{who} != address(0) || {spot}.{x} == 0",
                                f"A {name} entry without {who} has no {x}."))
        elif value["label"].startswith("uint") and not SUMMED.search(name):
            for cap in [*numbers, *sorted(fixed)]:
                if words(cap) & {"max", "limit", "maximum"} and words(cap) & NARROW and words(name) & (DONE | {"mints", "purchased", "bought"}):
                    out.append((params, f"{spot} <= {cap}", f"No entry of {name} goes above {cap}."))
                elif "total" in words(cap) and cap not in fixed and words(cap) - {"total"} & words(name):
                    out.append((params, f"{spot} <= {cap}", f"No single entry of {name} is larger than {cap}."))
        elif value["label"] == "address" and key.startswith("uint"):
            for n in numbers:
                if words(n) & {"id", "count", "counter", "next", "index", "current", "supply", "minted", "total"}:
                    out.append((params, f"a <= {n} || {name}[a] == address(0)", f"{name} has no entry past {n}."))
    for n in numbers:
        if words(n) & FEE and not words(n) & {"total", "collected", "max", "address"}:
            for cap in (100, 1000, 10000):
                if cap == 100 or re.search(rf"\b{cap}\b", code):
                    out.append(("", f"{n} <= {cap}", f"{n} never goes above {cap}."))
    flags = [n for n, t in label.items() if t == "bool"]
    for f in flags:
        for n in numbers:
            if words(n) & TIME and words(f) & words(n) - TIME:
                out.append(("", f"!{f} || {n} > 0", f"When {f} is set, {n} is set too."))
    for n in ("owner", "_owner"):
        if label.get(n) == "address":
            out.append(("", f"{n} != address(0)", "There is always an owner."))
    return list(dict.fromkeys(out))[:PER_CONTRACT]


def screen(entry: tuple[str, str]) -> list[dict]:
    """Every rule about one contract that the free tools cannot settle."""
    address, contract = entry
    out: list[dict] = []
    info = {"address": address, "contract": contract}
    try:
        source = fetch(address, contract)
        pragma = re.search(r"pragma solidity\s*([^;]+);", _strip_comments(source))
        if not 900 < len(source) < 24_000 or not pragma or not re.match(r"\s*(\^|>)", pragma[1]):
            return [{**info, "skipped": "size or version"}]
        storage = compile_task(with_rule(source, contract, "block.number >= 0"), contract).storage
        ideas = propose(source, storage)
    except (Unsupported, ValueError, OSError) as err:
        return [{**info, "skipped": str(err)[:120]}]
    except Exception as err:  # noqa: BLE001 - one odd contract must not stop the search
        return [{**info, "skipped": f"{type(err).__name__}: {err}"[:120]}]
    if not ideas:
        return [{**info, "skipped": "no rule to propose"}]
    shape = hashlib.sha256(re.sub(r"\s+", "", _strip_comments(source)).encode()).hexdigest()
    for params, rule, statement in ideas:
        row = {**info, "params": params, "rule": rule, "statement": statement, "shape": shape,
               "sha256": hashlib.sha256(source.encode()).hexdigest()}
        start = time.monotonic()
        try:
            task = compile_task(with_rule(source, contract, rule, params), contract)
            row["id"] = task.task_id
            for q in task.queries:
                chc.parse(q)
            if baseline.fuzz(task, runs=60):
                row["free_tool"] = "tester"
            elif baseline.spacer(task, seconds=10) == "HOLDS":
                row["free_tool"] = "spacer"
            else:
                row["free_tool"] = baseline.solves(task)
        except Exception as err:  # noqa: BLE001
            row["skipped"] = f"{type(err).__name__}: {err}"[:120]
        row["seconds"] = round(time.monotonic() - start, 1)
        out.append(row)
    return out


def published(part: int, of: int) -> list[tuple[str, str]]:
    """This shard's contracts, busiest first. Same names stay together, so copies are seen once."""
    with urllib.request.urlopen(INDEX, timeout=120) as r:
        rows = [json.loads(line) for line in r.read().decode("utf-8", "replace").splitlines() if line.strip()]
    best: dict[str, tuple[int, str]] = {}
    for e in rows:
        name = str(e["name"])
        if not str(e["compiler"]).startswith("v0.8") or not re.fullmatch(r"\w+", name):
            continue
        if int(hashlib.sha256(name.encode()).hexdigest(), 16) % of == part:
            best[name] = max(best.get(name, (-1, "")), (int(e.get("txcount") or 0), e["address"]))
    return [(address, name) for name, (_, address) in sorted(best.items(), key=lambda x: (-x[1][0], x[0]))]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--shard", default="0/1", help="which part of how many")
    p.add_argument("--minutes", type=float, default=40)
    p.add_argument("--out", required=True)
    args = p.parse_args()
    part, of = map(int, args.shard.split("/"))
    todo = published(part, of)
    end, seen, count, hard = time.monotonic() + 60 * args.minutes, set(), 0, 0
    print(len(todo), "contracts in this shard", flush=True)
    with Pool(4, maxtasksperchild=20) as pool, open(args.out, "w") as f:
        for rows in pool.imap_unordered(screen, todo):
            count += 1
            if rows[0].get("shape") not in seen or rows[0].get("shape") is None:
                seen.add(rows[0].get("shape"))
                for row in rows:
                    f.write(json.dumps(row) + "\n")
                    if "id" in row and not row.get("skipped") and not row["free_tool"]:
                        hard += 1
                        print("HARD", row["contract"], "|", row["params"], "|", row["rule"], flush=True)
                f.flush()
            if time.monotonic() > end:
                pool.terminate()
                break
    print("RESULT", count, "contracts read,", hard, "hard rules", flush=True)


if __name__ == "__main__":
    main()
