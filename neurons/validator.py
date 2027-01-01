"""Validator: pick tasks, collect sealed answers, check them, set weights.

    python -m neurons.validator --network test --netuid N --wallet validator/default
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from functools import partial

import bittensor as bt

import corpus
from apodikt import certificate, chain, inbox, ledger
from apodikt.params import CHALLENGE_SLOT, checker, deadline, round_of, settle_at, start
from apodikt.rounds import TASKS_PER_ROUND

log = logging.getLogger("validator")
SLOTS = [*range(TASKS_PER_ROUND), CHALLENGE_SLOT]


def catch_up(url: str, book: ledger.Ledger) -> None:
    """Take over the rounds we missed from another validator, but only if they check out.

    Which tasks open next follows from the history, so validators need the same one.
    Every certificate is judged here once, and every weight is worked out again.
    """
    from apodikt.cli import fetch_records

    path = book.folder / "judged.json"  # our own verdicts, so a restart is quick
    seen: dict[str, dict] = json.loads(path.read_text()) if path.exists() else {}

    def judge(batch: list[tuple[str, dict]], version: int) -> list[dict]:
        out = []
        for task_id, cert in batch:
            key = f"{task_id}|{certificate.digest(cert)}" + ("" if version == 1 else f"|{version}") if cert else ""
            if key not in seen:
                seen[key] = certificate.judge_safely(corpus.load(task_id), cert, seconds=3600, checker=version)
                path.write_text(json.dumps(seen))
            out.append(seen[key])
        return out

    while True:
        known = {r["round"] for r in book.rounds()}
        fetch_records(url, book.folder, skip=known)
        fresh = sorted({r["round"] for r in book.rounds()} - known)
        if not fresh:
            return
        log.info("checking %s new rounds from %s", len(fresh), url)
        problems = ledger.replay(book, corpus.at, judge, worth=corpus.worth,
                                 say=lambda text: text.startswith("UNPAID") and log.warning(text))
        if problems:
            for n in fresh:
                (book.folder / "rounds" / f"{n}.json").unlink()
            raise SystemExit(f"the history published at {url} does not check out: {problems[0]}")
        log.info("the history checks out: %s rounds, %s certificates", len(known) + len(fresh), len(seen))


class Validator:
    def __init__(self, args):
        self.args = args
        self.wallet = bt.Wallet(args.wallet, **({"path": args.wallet_path} if args.wallet_path else {}))
        self.ledger = ledger.Ledger(args.records)
        self.inbox = inbox.Inbox(args.records)

    def judge(self, version: int, batch: list[dict]) -> list[dict]:
        def one(a):
            return certificate.judge_safely(corpus.load(a["task"]), self.ledger.certificate(a["digest"]), checker=version)

        with ThreadPoolExecutor(self.args.checkers) as pool:
            results = list(pool.map(one, batch))
        # The clock is not the same on every machine. An unfinished check gets one more try, on its own.
        return [one(a) if r.get("undecided") else r for a, r in zip(batch, results)]

    def collect(self, round_id: int, sealed, members, where) -> list[dict]:
        """Find the certificate behind each seal: handed in here, at the miner's own address, or
        handed in at the other validator. It counts only if it matches what was sealed."""
        web = inbox.Fetcher()

        def one(s):
            places = [lambda: self.inbox.get(round_id, s.hotkey, s.slot)]
            if s.hotkey in where:
                places.append(lambda: web.get(where[s.hotkey], f"/{round_id}/{s.slot}"))
            if self.args.history:
                places.append(lambda: web.get(self.args.history.rstrip("/"), inbox.address("", round_id, s.hotkey, s.slot)))
            cert = next((c for c in (p() for p in places) if inbox.fits(c, s.hotkey, round_id, s.commitment)), None)
            if cert is None:
                return None
            self.ledger.keep(cert)
            return {"hotkey": s.hotkey, "slot": s.slot, "block": s.block, "commitment": s.commitment, "task": str(cert.get("task")),
                    "verdict": str(cert.get("verdict")), "digest": certificate.digest(cert), "size": len(certificate.canonical(cert)),
                    "registered": members[s.hotkey].registered}

        with ThreadPoolExecutor(32) as pool:
            return [a for a in pool.map(one, sealed) if a]

    async def read_seals(self, net, round_id: int):
        """Everything as it stood at the deadline: who is a member, and what each of them sealed."""
        end = start(round_id) + self.args.commit_blocks
        view = await net.at(end)
        members = await chain.members(view, self.args.netuid)
        return view, members, await chain.sealed(net, self.args.netuid, list(members), SLOTS, start(round_id), end)

    async def open_inbox(self, net, round_id: int) -> None:
        """Take answers from miners that cannot be reached from outside. Nothing else depends on it."""
        await net.wait_for_block(deadline(round_id) + 2)
        try:
            _, _, found = await self.read_seals(net, round_id)
            await asyncio.to_thread(self.inbox.open, round_id, found)
            log.info("round %s: inbox open for %s seals", round_id, len(found))
        except (bt.BittensorError, OSError, RuntimeError) as err:
            log.warning("round %s: the inbox stays closed: %s", round_id, str(err)[:160])

    async def run_round(self, net, round_id: int) -> dict:
        history = self.ledger.rounds()
        beacon = await chain.block_hash(net, start(round_id))
        task_list, root = corpus.at(round_id)
        tasks = ledger.plan(task_list, history, beacon)
        view, members, found = await self.read_seals(net, round_id)
        where = await chain.endpoints(view, self.args.netuid, sorted({s.hotkey for s in found}), self.args.allow_private)
        answers = await asyncio.to_thread(self.collect, round_id, found, members, where)
        self.inbox.close()
        log.info("round %s: %s sealed, %s revealed", round_id, len(found), len(answers))
        judged = await asyncio.to_thread(
            ledger.judge_round, tasks, answers, ledger.standing_proofs(history),
            ledger.strikes(history, round_id), beacon, partial(self.judge, checker(round_id)),
            ledger.slow(history, round_id))
        record = ledger.close(round_id, beacon, tasks, judged,
                              {h: [m.uid, m.registered] for h, m in members.items()}, history, root, corpus.worth)
        self.ledger.save(record)
        for a in judged:
            log.info("  %s slot %s %s: %s", a["hotkey"][:8], a["slot"], a["verdict"], a["result"]["reason"])
        for task in record["alarms"]:
            log.warning("  ALARM: a break defeated a proof for task %s", task)
        return record

    async def set_weights(self, net, record: dict) -> None:
        weights = {int(u): w for u, w in record["weights"].items()}
        try:
            result = await chain.set_weights(net, self.wallet, self.args.netuid, weights)
            log.info("weights %s: %s", weights, result.extrinsic_id if result.success else result.message)
        except bt.BittensorError as err:  # e.g. set too recently; the next round tries again
            log.info("weights not set: %s", str(err)[:160])

    async def run(self) -> None:
        async with chain.connect(self.args.network) as net:
            done = max((r["round"] for r in self.ledger.rounds()), default=-1)
            current = round_of(await net.block())
            target = current if current > done else current + 1
            count = 0
            while not self.args.rounds or count < self.args.rounds:
                log.info("waiting for block %s to settle round %s", settle_at(target), target)
                await self.open_inbox(net, target)
                await net.wait_for_block(settle_at(target))
                record = await self.run_round(net, target)
                await self.set_weights(net, record)
                count += 1
                target = max(target + 1, round_of(await net.block()))


def main() -> None:
    from apodikt.params import COMMIT_BLOCKS

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--network", default="test")
    p.add_argument("--netuid", type=int, required=True)
    p.add_argument("--wallet", default="validator/default", help="WALLET/HOTKEY")
    p.add_argument("--wallet-path", help="wallet folder (default: ~/.bittensor/wallets)")
    p.add_argument("--records", default="records", help="folder for public round files")
    p.add_argument("--history", help="web address of another validator; rounds we missed and answers handed in there are taken over and checked")
    p.add_argument("--port", type=int, default=8090, help="serves the records and takes answers from miners; 0 turns it off")
    p.add_argument("--checkers", type=int, default=2, help="certificates checked at once")
    p.add_argument("--rounds", type=int, default=0, help="stop after this many (0 = keep going)")
    p.add_argument("--allow-private", action="store_true", help="development only: accept miners on private addresses")
    args = p.parse_args()
    args.commit_blocks = COMMIT_BLOCKS
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    corpus.download()
    validator = Validator(args)
    if args.history:
        catch_up(args.history, validator.ledger)
    if args.port:
        handler = type("Handler", (inbox.Records,), {"inbox": validator.inbox})
        server = inbox.Server(("", args.port), partial(handler, directory=args.records))
        threading.Thread(target=server.serve_forever, daemon=True).start()
    asyncio.run(validator.run())


if __name__ == "__main__":
    main()
