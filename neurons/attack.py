"""Attack our own subnet, in public, so anyone can see what cheating earns.

    python -m neurons.attack --network test --netuid N --copycat W/copycat --forger W/forger \
        --victim HOTKEY --validator http://HOST:8090 --ip YOUR_PUBLIC_IP

Two cheats, each with a hotkey and a place of its own:

  copycat  copies the sealed hashes of an honest miner while a round is open, then
           serves that miner's certificates as its own. It also sends in an old
           answer again, sealed correctly in its own name.
  forger   seals made-up answers before anyone else.

The forger checks its fakes with the real judge first and only sends those it knows
are wrong. If a fake is ever accepted after that, the checkers have a real bug.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import urllib.request
from functools import partial
from pathlib import Path

import bittensor as bt

import corpus
from apodikt import certificate, chain, ledger, score
from apodikt.history import published
from apodikt.params import checker, deadline, round_of, start

from .miner import Vault, serve

log = logging.getLogger("attack")
KEEP = 2000  # rounds kept in the diary

FAKES = {
    "a proof that says nothing": {"verdict": "HOLDS", "invariants": [{"state": "true"}]},
    "a proof that contradicts itself": {"verdict": "HOLDS", "invariants": [{"state": "false"}]},
    "a break without transactions": {"verdict": "BROKEN", "trace": {"steps": []}},
    "a real proof of another contract": None,  # filled in from the public records
}


def fetch(url: str) -> dict | None:
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            value = json.loads(r.read(certificate.MAX_BYTES + 1))
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def accepted(history: list[dict]) -> list[dict]:
    """Every answer that was paid, oldest first."""
    return [a for r in history for a in r["answers"] if a["result"].get("ok")]


def fake(trick: str, task: str, stolen: dict | None) -> dict | None:
    """The forged certificate for one trick, or None if there is nothing to steal yet."""
    body = FAKES[trick] or stolen
    return {**body, "task": task} if body else None


class Diary:
    """Every attempt, and what came of it, as one public file for the website."""

    def __init__(self, path: str, keys: dict[str, str]):
        self.path = Path(path)
        old = json.loads(self.path.read_text()) if self.path.exists() else {}
        self.keys, self.rounds = keys, old.get("rounds", [])

    def save(self) -> None:
        part = self.path.with_suffix(".part")
        part.write_text(json.dumps({"keys": self.keys, "rounds": self.rounds[-KEEP:]}))
        os.replace(part, self.path)

    def add(self, now: int, who: str, tried: dict[int, str], sealed: str) -> None:
        """A later attempt in the same slot replaces the earlier one, as it does on chain."""
        if not self.rounds or self.rounds[-1]["round"] != now:
            self.rounds.append({"round": now, "copycat": {}, "forger": {}, "sealed": []})
        row = self.rounds[-1]
        row[who].update({str(slot): {"trick": t} for slot, t in tried.items()})
        row["sealed"].append(sealed)
        self.save()

    def settle(self, history: list[dict]) -> None:
        """Copy the validator's words for each attempt, and what it paid."""
        records = {r["round"]: r for r in history}
        for row in self.rounds:
            record = records.get(row["round"])
            if record is None or "paid" in row:
                continue
            row["paid"] = {n: record["paid"].get(h, 0) for n, h in self.keys.items()}
            for who in ("copycat", "forger"):
                said = {str(a["slot"]): a["result"] for a in record["answers"] if a["hotkey"] == self.keys[who]}
                for slot, one in row[who].items():
                    one["ok"] = bool(said.get(slot, {}).get("ok"))
                    one["reason"] = said[slot]["reason"] if slot in said else "the certificate does not match the seal"
        self.save()


async def forger(net, args, wallet, vault: Vault, diary: Diary, now: int, tasks: list[str], history: list[dict]) -> None:
    me = wallet.hotkey.ss58_address
    proofs = [a for a in accepted(history) if a["verdict"] == "HOLDS" and a["task"] not in tasks]
    stolen = await asyncio.to_thread(fetch, f"{args.validator}/certificates/{proofs[-1]['digest']}.json") if proofs else None
    names, seals, tried = list(FAKES), {}, {}
    for slot, task_id in enumerate(tasks):
        trick = names[(now + slot) % len(names)]
        cert = fake(trick, task_id, stolen)
        if cert is None:
            continue
        verdict = await asyncio.to_thread(partial(certificate.judge_safely, checker=checker(now)), corpus.load(task_id), cert)
        if verdict["ok"] or verdict.get("undecided"):
            log.info("  slot %s: %s is not certainly wrong here, so it stays home", slot, trick)
            continue
        vault.put(now, slot, cert)
        seals[slot] = score.commitment(me, now, task_id, cert["verdict"], certificate.digest(cert))
        tried[slot] = trick
    if not seals or await net.block() >= deadline(now):
        return
    done = await chain.seal(net, wallet, args.netuid, seals)
    log.info("round %s: forger sealed %s fakes: %s", now, len(seals), done.extrinsic_id or done.message)
    if done.success:
        diary.add(now, "forger", tried, done.extrinsic_id)


async def copycat(net, args, wallet, vault: Vault, diary: Diary, now: int, tasks: list[str], history: list[dict]) -> None:
    me, seals, late = wallet.hotkey.ss58_address, {}, len(tasks) - 1
    old = [a for a in accepted(history) if a["hotkey"] == args.victim]
    cert = await asyncio.to_thread(fetch, f"{args.validator}/certificates/{old[-1]['digest']}.json") if old else None
    if cert:
        vault.put(now, late, cert)
        seals[late] = score.commitment(me, now, cert["task"], cert["verdict"], certificate.digest(cert))
        done = await chain.seal(net, wallet, args.netuid, seals)
        log.info("round %s: copycat sent an old answer again: %s", now, done.extrinsic_id or done.message)
        if done.success:
            diary.add(now, "copycat", {late: "an old answer, sent again"}, done.extrinsic_id)
    copied: dict[int, str] = {}
    while (block := await net.block()) < deadline(now) - 2:
        found = {s.slot: s.commitment for s in await chain.sealed(net, args.netuid, [args.victim], list(range(len(tasks))), start(now), block)}
        if found and found != copied:
            done = await chain.seal(net, wallet, args.netuid, {**seals, **found})
            log.info("round %s: copycat copied slots %s: %s", now, sorted(found), done.extrinsic_id or done.message)
            if done.success:
                new = {s: "the honest miner's sealed answer" for s in found if found[s] != copied.get(s)}
                diary.add(now, "copycat", new, done.extrinsic_id)
                copied = found
        await asyncio.sleep(10)
    if not copied:
        return
    # The certificates become public once the round closes. Serve them as our own.
    await net.wait_for_block(deadline(now) + 1)
    row = await chain.endpoints(net, args.netuid, [args.victim], args.allow_private)
    for slot in copied:
        for _ in range(10):
            cert = await asyncio.to_thread(fetch, f"{row.get(args.victim)}/{now}/{slot}")
            if cert:
                vault.put(now, slot, cert)
                break
            await asyncio.sleep(3)


async def run(args) -> None:
    wallets = {n: bt.Wallet(getattr(args, n)) for n in ("copycat", "forger")}
    folder = Path(args.folder)
    vaults = {n: Vault(folder / n) for n in wallets}
    diary = Diary(args.log, {"honest": args.victim, **{n: w.hotkey.ss58_address for n, w in wallets.items()}})
    for n, port in (("copycat", args.port), ("forger", args.port + 1)):
        serve(vaults[n], port)
    async with chain.connect(args.network) as net:
        for n, port in (("copycat", args.port), ("forger", args.port + 1)):
            done = await chain.announce(net, wallets[n], args.netuid, args.ip, port)
            if not done.success:
                raise SystemExit(f"the chain refused the address of the {n}: {done.message}")
            log.info("%s %s at %s:%s", n, wallets[n].hotkey.ss58_address, args.ip, port)

        async def clock() -> None:
            async for header in net.blocks():
                for v in vaults.values():
                    v.block = header.number

        ticking, last = asyncio.create_task(clock()), -1
        while True:
            if ticking.done():
                ticking.result()
                raise SystemExit("lost the chain")
            block = await net.block()
            now = round_of(block)
            if now == last or block >= deadline(now) - 5:
                await asyncio.sleep(5)
                continue
            try:
                history = [r for r in await asyncio.to_thread(published, args.validator) if r["round"] < now]
            except OSError as err:
                log.warning("validator records not reachable: %s", err)
                await asyncio.sleep(15)
                continue
            last = now
            diary.settle(history)
            tasks = list(ledger.plan(corpus.at(now)[0], history, await chain.block_hash(net, start(now))))
            await asyncio.gather(
                forger(net, args, wallets["forger"], vaults["forger"], diary, now, tasks, history),
                copycat(net, args, wallets["copycat"], vaults["copycat"], diary, now, tasks, history))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--network", default="test")
    p.add_argument("--netuid", type=int, required=True)
    p.add_argument("--copycat", required=True, help="WALLET/HOTKEY")
    p.add_argument("--forger", required=True, help="WALLET/HOTKEY")
    p.add_argument("--victim", required=True, help="hotkey of the honest miner to copy")
    p.add_argument("--validator", required=True, help="web address of a validator's public records")
    p.add_argument("--ip", required=True, help="public address of this machine")
    p.add_argument("--port", type=int, default=8093, help="the copycat's port; the forger uses the next one")
    p.add_argument("--folder", default="attack", help="folder for certificates")
    p.add_argument("--log", default="attacks.json", help="file that lists every attempt")
    p.add_argument("--allow-private", action="store_true", help="development only")
    args = p.parse_args()
    if args.network != "test" and "127.0.0.1" not in args.network:
        p.error("only for testnet or a private chain")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    corpus.download()
    asyncio.run(run(args))


if __name__ == "__main__":
    main()
