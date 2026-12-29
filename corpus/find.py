"""Find new tasks: read published contracts, propose rules, keep the hard ones.

Goes through a public mirror of verified mainnet contracts, keeps those the compiler
can model, and proposes rules from the names and types of their own variables
("minted never exceeds maxSupply"). A rule survives only if neither free tool
can settle it with its full budget. Nothing here says a surviving rule is true.

    python -m corpus.find --shard 0/12 --minutes 40 --out found.jsonl
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import re
import signal
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from multiprocessing import Pool, TimeoutError

from eth_abi import encode as abi_encode

from apodikt import baseline, chc, totals
from apodikt.check_broken import DEPLOYER, TARGET, Machine, encode_call
from apodikt.encode import Task, Unsupported, _strip_comments, compile_task, with_rule

from .source import COMMIT, REPO, fetch

FOLDER = f"https://api.github.com/repos/{REPO}/git/trees/{COMMIT}:contracts/mainnet/"
PER_CONTRACT = 5  # rules tried for one contract
STUCK = 1500  # seconds after which a contract is given up
SIZE = (900, 24_000)  # bytes of source

DONE = {"minted", "sold", "claimed", "raised", "withdrawn", "paid", "released", "burned", "used", "spent",
        "distributed", "counter", "count", "current", "reserved", "redeemed", "issued", "filled"}
CAP = {"max", "cap", "limit", "supply", "total", "goal", "maximum", "hardcap", "allocation"}
PEOPLE = {"users", "stakers", "holders", "investors", "players", "members", "price", "cost", "fee", "rate", "time", "day", "days"}
NARROW = {"per", "tx", "wallet", "address", "user", "account", "transaction", "holder"}
OPEN, SHUT = {"start", "begin", "opening", "starts", "started"}, {"end", "finish", "closing", "ends", "deadline", "expiry"}
FEE = {"fee", "fees", "tax", "percent", "percentage", "royalty", "commission", "bps"}
TIME = {"time", "timestamp", "date", "at", "deadline", "until", "block"}
MONEY = 3  # a rule that guards every balance pays this many times the usual price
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
    if not a & DONE or a & CAP - {"total", "supply"} or (a | b) & PEOPLE:
        return False
    # "total" alone is no limit: total claimed and total staked may count different things.
    return bool(b & CAP - {"total"} or "total" in b and (a & b) - {"total"} - DONE)


def pairs(names: list[str], fixed: set[str]) -> list[tuple[str, str]]:
    return [(a, b) for a in names for b in names if a != b and not {a, b} <= fixed and at_most(a, b)]


def supply_of(name: str, numbers: list[str]) -> str | None:
    """The variable that should equal the sum of this mapping, going by the names."""
    if re.fullmatch(r"_?(balances?|balanceOf|userBalances?|tokenBalances?)", name):
        return next((n for n in numbers if re.fullmatch(r"_?(totalSupply|supply|tokenSupply|totalTokens)_?", n)), None)
    root = {re.sub(r"(ed|es|s|d|e|ing|ings)$", "", w) for w in words(name)} - {"", "user", "of", "amount", "balanc", "tot", "total"}
    if not SUMMED.search(name) or not root:
        return None
    return next((n for n in numbers if words(n) & {"total", "all"} and not words(n) & NARROW and not words(n) & PEOPLE
                 and {re.sub(r"(ed|es|s|d|e|ing|ings)$", "", w) for w in words(n)} & root), None)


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
    for name, kind in seen.items():  # rules about money come first
        total = supply_of(name, [*numbers, *sorted(fixed)]) if kind["label"].endswith("uint256)") else None
        if total and re.fullmatch(r"mapping\(address => uint256\)", kind["label"]):
            out.append(("", f"total({name}) == {total}", ("Tokens never appear from nowhere, and none go missing." if "supply" in words(total)
                                                              else f"All {name} together are exactly {total}.")))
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
                if words(n) & {"id", "count", "counter", "next", "index", "current", "supply", "minted", "total"} and not words(n) & PEOPLE:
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


def runs(task: Task, tries: int = 40) -> bool:
    """Can it be deployed on an empty chain, and does something in it work there?

    A token that needs an exchange in its constructor cannot, so no break of it
    could ever be shown. Its rules look hard only because nothing can run.
    """
    rng = random.Random(task.task_id)
    pool = baseline.constants(task.source)
    actions, _ = baseline.calls(task)
    ctor = next((e for e in task.abi if e["type"] == "constructor"), None)
    kinds = [i["type"] for i in ctor["inputs"]] if ctor else []
    worked = set()
    for _ in range(tries):
        vm = Machine()
        args = abi_encode(kinds, [baseline.random_value(k, rng, pool) for k in kinds])
        if vm.run(DEPLOYER, TARGET, bytes.fromhex(task.bytecode) + args, 0, True).is_error:
            continue
        for _ in range(10):
            if not actions:
                return False
            e = rng.choice(actions)
            data = encode_call(e, [baseline.random_value(i["type"], rng, pool) for i in e["inputs"]])
            value = 10**17 if e["stateMutability"] == "payable" else 0
            if not vm.run(rng.choice([DEPLOYER, b"\xb0" * 20]), TARGET, bytes.fromhex(data[2:]), value).is_error:
                worked.add(e["name"])
        if len(worked) > 1:
            return True
    return False


def screen(entry: tuple[str, str], money: bool = False) -> list[dict]:
    """Every proposed rule about one contract, with what the free tools said."""
    signal.alarm(STUCK)  # ends this worker, and the pool starts another
    address, contract = entry
    out: list[dict] = []
    info = {"address": address, "contract": contract}
    try:
        source = fetch(address, contract)
        plain = compile_task(with_rule(source, contract, "block.number >= 0"), contract)
        ideas = [i for i in propose(source, plain.storage) if not money or totals.used(i[1])]
        if ideas and not runs(plain):
            return [{**info, "skipped": "does not run on its own"}]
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
        if totals.used(rule):
            row["worth"] = MONEY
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
    """This shard's contracts of a workable size, in a fixed order that favours nobody."""
    out = []
    for n in range(part, 256, of):
        ask = urllib.request.Request(f"{FOLDER}{n:02x}", headers={"User-Agent": "corpus"})
        if os.environ.get("GITHUB_TOKEN"):
            ask.add_header("Authorization", "Bearer " + os.environ["GITHUB_TOKEN"])
        with urllib.request.urlopen(ask, timeout=60) as r:
            files = json.load(r)["tree"]
        for f in files:
            m = re.fullmatch(r"([0-9a-fA-F]{40})_(\w+)\.sol", f["path"])
            if m and SIZE[0] < f.get("size", 0) < SIZE[1]:
                out.append(("0x" + m[1], m[2]))
    return sorted(out, key=lambda e: hashlib.sha256(e[0].encode()).hexdigest())


def readable(entry: tuple[str, str]) -> bool:
    """Download one source and see whether our compiler version may read it."""
    try:
        code = _strip_comments(fetch(*entry))
    except (ValueError, OSError):
        return False
    pragma = re.search(r"pragma solidity\s*([^;]+);", code)
    return bool(pragma and re.match(r"\s*(\^\s*0\.8|>)", pragma[1]) and "<0.8" not in pragma[1].replace(" ", "")
                and not re.search(r"\b(assembly|import)\b|uniswap|router", code, re.I))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--shard", default="0/1", help="which part of how many")
    p.add_argument("--read", type=int, default=6000, help="how many sources to download")
    p.add_argument("--minutes", type=float, default=40, help="then stop")
    p.add_argument("--money", action="store_true", help="only rules about the sum of a mapping")
    p.add_argument("--out", required=True)
    args = p.parse_args()
    part, of = map(int, args.shard.split("/"))
    todo = published(part, of)
    end, seen, count, hard = time.monotonic() + 60 * args.minutes, set(), 0, 0
    print(len(todo), "contracts in this shard", flush=True)
    with Pool(4, maxtasksperchild=20) as pool, ThreadPoolExecutor(12) as net, open(args.out, "w") as f:
        fits = [e for e, ok in zip(todo, net.map(readable, todo[:args.read]), strict=False) if ok]
        print(len(fits), "of", min(len(todo), args.read), "can be read", flush=True)
        results = pool.imap_unordered(partial(screen, money=args.money), fits)
        while count < len(fits):
            try:
                rows = results.next(timeout=max(0.1, end - time.monotonic()))
            except TimeoutError:
                break
            count += 1
            if rows[0].get("shape") is None or rows[0]["shape"] not in seen:
                seen.add(rows[0].get("shape"))
                for row in rows:
                    f.write(json.dumps(row) + "\n")
                    if "id" in row and not row.get("skipped") and not row["free_tool"]:
                        hard += 1
                        print("HARD", row["contract"], "|", row["params"], "|", row["rule"], flush=True)
                f.flush()
        print("RESULT", count, "of", len(fits), "contracts tried,", hard, "hard rules", flush=True)
        pool.terminate()


if __name__ == "__main__":
    main()
