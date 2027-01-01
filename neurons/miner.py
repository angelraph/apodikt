"""Miner: solve this round's tasks, seal the answers, publish them afterwards.

    python -m neurons.miner --network test --netuid N --wallet miner/default --validator URL

It needs no open port: after the deadline it hands its answers to the validators it knows.
With --ip it also serves them itself, for validators it does not know.

Replace `answer()` with something smarter: that is where miners compete.
Only the hotkey is used here. Keep the coldkey on another machine.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import logging
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import bittensor as bt

import corpus
from apodikt import certificate, chain, history, inbox, ledger, pace, score, solver
from apodikt.params import CHECKER, checker, deadline, round_of, settle_at, start

from .desk import Refused, apart

log = logging.getLogger("miner")


def answer(task_id: str, attempt: int = 0, seconds: float = 200, version: int = CHECKER) -> dict | None:
    """Return a certificate that the real judge accepts, or None.

    A task that beat us comes back in later rounds, so each attempt searches
    somewhere new.
    """
    task = corpus.load(task_id)
    cert = solver.solve(task, tries=5000, seconds=seconds, seed=attempt)
    began = time.monotonic()
    if not cert or not certificate.judge(task, cert, version)["ok"]:
        return None
    took = time.monotonic() - began
    if took > pace.SECOND_SECONDS / 3:
        log.warning("rule %s: this answer took %.0f s to check here. Validators stop after %s s, so a shorter proof is safer.",
                    task_id[:10], took, pace.SECOND_SECONDS)
    return cert


def attempt(task_id: str, number: int, version: int = CHECKER) -> dict | None:
    """One try in a process of its own. If a search eats too much memory, only that search ends."""
    try:
        return apart(answer, task_id, number, 200, version, seconds=500)
    except Refused:
        return None


class Vault:
    """Certificates on disk. Each is served only once its round has closed."""

    def __init__(self, folder: str):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.block = 0

    def path(self, round_id: int, slot: int) -> Path:
        return self.folder / f"{round_id}-{slot}.json"

    def put(self, round_id: int, slot: int, cert: dict) -> None:
        self.path(round_id, slot).write_bytes(certificate.canonical(cert))

    def get(self, round_id: int, slot: int) -> bytes | None:
        path = self.path(round_id, slot)
        return path.read_bytes() if self.block > deadline(round_id) and path.exists() else None

    def slots(self, round_id: int) -> list[int]:
        return sorted(int(p.stem.split("-")[1]) for p in self.folder.glob(f"{round_id}-*.json"))


def serve(vault: Vault, port: int) -> None:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            m = re.fullmatch(r"/(\d{1,12})/(\d{1,3})", self.path)
            body = vault.get(int(m[1]), int(m[2])) if m else None
            self.send_response(200 if body else 404)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body or b"")))
            self.end_headers()
            self.wfile.write(body or b"")

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("", port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()


class Miner:
    def __init__(self, args):
        self.args = args
        self.wallet = bt.Wallet(args.wallet, **({"path": args.wallet_path} if args.wallet_path else {}))
        self.hotkey = self.wallet.hotkey.ss58_address
        self.vault = Vault(args.answers)
        self.known: dict[str, dict] = {}
        self.tried: dict[str, int] = {}
        # Every miner starts its random searches somewhere else, so two of them don't repeat each other's work.
        self.first = int.from_bytes(hashlib.sha256(self.hotkey.encode()).digest()[:4], "big")
        self.told: int | None = None

    def order(self, tasks: list[str]) -> list[int]:
        """The slots of a round, answers we already have first and then the rules tried least."""
        return sorted(range(len(tasks)), key=lambda s: -1 if tasks[s] in self.known else self.tried.get(tasks[s], 0))

    def kept(self, round_id: int, tasks: list[str]) -> dict[int, str]:
        """Seals we made earlier in this round, if the miner was stopped or lost its connection.
        A record on chain is replaced as a whole, so leaving them out would throw them away."""
        seals = {}
        for slot in self.vault.slots(round_id):
            try:
                cert = json.loads(self.vault.path(round_id, slot).read_bytes())
            except ValueError:
                continue
            if slot < len(tasks) and cert.get("task") == tasks[slot]:
                self.known[tasks[slot]] = cert
                seals[slot] = score.commitment(self.hotkey, round_id, tasks[slot], cert["verdict"], certificate.digest(cert))
        return seals

    def tell(self, rounds: list[dict]) -> None:
        """Say what became of our answers in the rounds settled since we last looked."""
        newest = max((r["round"] for r in rounds), default=-1)
        for r in rounds:
            if self.told is not None and r["round"] > self.told:
                for line in history.outcome(r, self.hotkey):
                    log.info("result of round %s: %s", r["round"], line)
        self.told = newest

    async def play(self, net, round_id: int) -> None:
        rounds = await asyncio.to_thread(history.published, self.args.validator[0], self.vault.folder / "rounds")
        rounds = [r for r in rounds if r["round"] < round_id]
        self.tell(rounds)
        beacon = await chain.block_hash(net, start(round_id))
        tasks = list(ledger.plan(corpus.at(round_id)[0], rounds, beacon))
        log.info("round %s: %s tasks", round_id, len(tasks))
        seals = self.kept(round_id, tasks)
        if seals:
            log.info("  kept from before: slots %s", sorted(seals))
            if await net.block() < deadline(round_id):
                await chain.seal(net, self.wallet, self.args.netuid, seals)
        free = asyncio.Semaphore(self.args.solvers)

        async def one(slot: int, task_id: str):
            if task_id not in self.known:
                number = self.tried.get(task_id, 0)
                self.tried[task_id] = number + 1
                async with free:
                    cert = await asyncio.to_thread(attempt, task_id, self.first + number, checker(round_id))
                if cert is None:
                    return slot, task_id, None
                self.known[task_id] = cert
            return slot, task_id, self.known[task_id]

        # Rules we have tried least go first, so a hard old rule never takes the time of a new one.
        work = [asyncio.create_task(one(slot, tasks[slot])) for slot in self.order(tasks) if slot not in seals]
        for next_done in asyncio.as_completed(work):
            slot, task_id, cert = await next_done
            if cert is None:
                log.info("  slot %s: no answer", slot)
                continue
            if await net.block() >= deadline(round_id):
                log.info("  slot %s: solved too late", slot)
                continue
            self.vault.put(round_id, slot, cert)
            seals[slot] = score.commitment(self.hotkey, round_id, task_id, cert["verdict"], certificate.digest(cert))
            result = await chain.seal(net, self.wallet, self.args.netuid, seals)
            log.info("  slot %s: %s sealed in %s", slot, cert["verdict"], result.extrinsic_id or result.message)

    async def hand_in(self, round_id: int) -> None:
        """After the deadline, send this round's answers to every validator we know."""
        while self.vault.block <= deadline(round_id) + 2:
            await asyncio.sleep(1)
        todo = {(url, slot) for url in self.args.validator for slot in self.vault.slots(round_id)}
        said: dict[str, list[int]] = {}
        while todo and self.vault.block < settle_at(round_id):
            for url, slot in sorted(todo):
                raw = self.vault.get(round_id, slot)
                code = await asyncio.to_thread(inbox.deliver, url, round_id, self.hotkey, slot, raw) if raw else 404
                if code in inbox.FINAL:
                    todo.discard((url, slot))
                    said.setdefault(url, []).append(code)
            if todo:
                await asyncio.sleep(3)
        for url in self.args.validator:
            codes = said.get(url, [])
            missed = len(codes) - codes.count(200) + sum(u == url for u, _ in todo)
            if codes or missed:
                log.info("round %s: %s took %s answers%s", round_id, url, codes.count(200), f", {missed} not taken" if missed else "")

    async def clock(self, net) -> None:
        async for header in net.blocks():
            self.vault.block = header.number

    async def run(self) -> None:
        async with chain.connect(self.args.network) as net:
            self.vault.block = await net.block()
            if self.hotkey not in await chain.members(await net.at(self.vault.block), self.args.netuid):
                raise SystemExit(f"{self.args.wallet} ({self.hotkey}) has no place on subnet {self.args.netuid} yet. "
                                 "Take one with: btcli subnets register")
            clock = asyncio.create_task(self.clock(net))
            if self.args.ip:
                result = await chain.announce(net, self.wallet, self.args.netuid, self.args.ip, self.args.port)
                if not result.success:  # validators could never fetch an answer
                    raise SystemExit(f"the chain refused the address {self.args.ip}: {result.message}")
                log.info("announced %s:%s", self.args.ip, self.args.port)
            else:
                log.info("no address given: answers are handed to the validators after each deadline")
            last, count, sending, sent = -1, 0, None, -1
            try:
                while not self.args.rounds or count < self.args.rounds:
                    if clock.done():
                        clock.result()
                    now = round_of(self.vault.block)
                    if now > sent and self.vault.block < settle_at(now):  # beside the search, which can run past the deadline
                        sending, sent = asyncio.create_task(self.hand_in(now)), now
                    if now > last and self.vault.block < deadline(now):
                        try:
                            await self.play(net, now)
                            last, count = now, count + 1
                        except OSError as err:
                            log.warning("validator records not reachable: %s", err)
                    if sending and sending.done() and sending.exception():
                        log.warning("handing in failed: %s", sending.exception())
                        sending = None
                    await asyncio.sleep(1)
                await net.wait_for_block(start(last + 1))  # keep serving until the round is settled
            finally:
                clock.cancel()
                if sending:
                    sending.cancel()

    async def keep_going(self) -> None:
        """A dropped connection or a sleeping laptop must not end the miner."""
        while True:
            try:
                return await self.run()
            except Exception as err:  # the chain library raises many kinds
                if self.args.rounds:
                    raise
                log.warning("connection lost (%s: %s), trying again in 15 seconds", type(err).__name__, str(err)[:200])
                await asyncio.sleep(15)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--network", default="test")
    p.add_argument("--netuid", type=int, required=True)
    p.add_argument("--wallet", default="miner/default", help="WALLET/HOTKEY")
    p.add_argument("--wallet-path", help="wallet folder (default: ~/.bittensor/wallets)")
    p.add_argument("--validator", required=True, nargs="+", metavar="URL",
                   help="web address of a validator's public records; answers are handed in there. The first also tells which tasks are open")
    p.add_argument("--ip", help="optional: public address where validators can reach this miner")
    p.add_argument("--port", type=int, default=8091, help="used only with --ip")
    p.add_argument("--answers", default="answers", help="folder for certificates")
    p.add_argument("--solvers", type=int, default=2, help="tasks attempted at once")
    p.add_argument("--rounds", type=int, default=0)
    args = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    corpus.download()
    miner = Miner(args)
    if args.ip:
        serve(miner.vault, args.port)
    asyncio.run(miner.keep_going())


if __name__ == "__main__":
    main()
