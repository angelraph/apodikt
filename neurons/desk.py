"""The front desk: anyone hands in a contract and a rule, and miners answer it.

    python -m neurons.desk --network test --netuid N --jobs jobs

A job is open to every registered miner. A miner seals its answer on chain first
and then sends it here. The desk looks the seal up on chain, judges the answer
with the same checker the rounds use, and publishes the first one that passes.

Jobs never earn subnet rewards. A miner could otherwise hand in a question it
already knows the answer to. This process holds no keys at all.

    GET  /            the latest jobs
    GET  /N           one job
    GET  /open        jobs that still need an answer, for miners
    POST /read        {source}: the contracts in it, with rules worth asking
    POST /            {source, contract, rule, params, statement}: hand in a job
    POST /N/answer    {hotkey, certificate}: a miner's answer
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import multiprocessing as mp
import re
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from apodikt import certificate, score, totals
from apodikt.encode import MAX_SOURCE_BYTES, Task, Unsupported, _strip_comments, compile_task, with_rule

log = logging.getLogger("desk")

BODY = 200_000         # bytes; a certificate and a contract both fit
OPEN_SECONDS = 600     # then a job is closed as undecided
WAITING = 12           # jobs open at once
PER_HOUR = 120         # jobs from everybody together
PER_VISITOR = 15       # jobs from one address in an hour
READ_SECONDS = 40
STRIKES = 3            # refused answers from one miner for one job


class Refused(Exception):
    """Something the visitor can read and act on."""


def slot_of(job: int) -> int:
    """Where a miner writes the seal for this job. Rounds use other slots."""
    return 100 + job % 100


def seal_of(hotkey: str, job: int, cert: dict) -> str:
    return score.commitment(hotkey, f"job-{job}", str(cert.get("task")), str(cert.get("verdict")), certificate.digest(cert))


def explain(err: Exception) -> str:
    text = str(err)
    if "compiler version" in text:
        return "This contract asks for an older Solidity version. We read contracts that compile with Solidity 0.8.39."
    if "imports are not resolved" in text:
        return "This file imports other files. Paste one flat file with everything in it."
    if "inline assembly" in text or "cannot be tracked" in text:
        return "This contract uses low-level code that could write anywhere, so we cannot follow it safely."
    if "too large" in text:
        return "This file is too large. The limit is 64 KB."
    if "unbalanced braces" in text:
        return "Some braces in this file do not match. Check that you pasted all of it."
    return text[:1].upper() + text[1:300]


def check_text(source) -> str:
    if not isinstance(source, str) or not source.strip():
        raise Refused("Paste a Solidity contract first.")
    if len(source.encode()) > MAX_SOURCE_BYTES:
        raise Refused("This file is too large. The limit is 64 KB.")
    code = _strip_comments(source)  # nothing reaches the compiler that could make it open other files
    if re.search(r"\bimport\b", code):
        raise Refused("This file imports other files. Paste one flat file with everything in it.")
    if re.search(r"\bassembly\b", code):
        raise Refused("This contract uses inline assembly, which our proofs do not cover yet.")
    return source


def read(source: str) -> dict:
    """The contracts in a file and the rules their own variable names suggest."""
    from corpus.find import propose

    names = list(dict.fromkeys(re.findall(r"\bcontract\s+([A-Za-z_]\w*)", _strip_comments(source))))
    found = []
    for name in reversed(names[-6:]):  # the main contract usually comes last
        try:
            plain = compile_task(with_rule(source, name, "block.number >= 0"), name)
        except Unsupported as err:
            if "does not compile" in str(err) or "version" in str(err) or not found:
                raise
            continue
        if not plain.bytecode:
            continue  # abstract: it cannot be deployed
        rules = []
        for params, rule, statement in propose(source, plain.storage):
            row = {"params": params, "rule": rule, "statement": statement}
            try:
                with_rule(source, name, rule, params)
            except Unsupported as err:
                row["blocked"] = explain(err)
            rules.append(row)
        found.append({"name": name, "rules": rules, "variables": [v["label"] for v in plain.storage.get("storage", [])]})
    if not found:
        raise Unsupported("no contract here can be deployed on its own")
    return {"contracts": found}


def prepare(job: dict) -> dict:
    task = build(job)
    if not task.bytecode:
        raise Unsupported("this contract cannot be deployed on its own")
    if not task.queries:
        raise Unsupported("the compiler found nothing to check in this rule")
    return {"task": task.task_id}


def build(job: dict) -> Task:
    return compile_task(with_rule(job["source"], job["contract"], job["rule"], job["params"]), job["contract"])


def decide(job: dict, cert: dict) -> dict:
    """Judge an answer, and add what the website needs to show and replay it."""
    from corpus.site import _step

    task = build(job)
    out = {"result": certificate.judge(task, cert)}
    if out["result"]["ok"] and cert["verdict"] == "BROKEN":
        out["bytecode"] = "0x" + task.bytecode
        out["calls"] = [_step(task.abi, s) for s in cert["trace"]["steps"]]
        out["after"] = aftermath(task, cert["trace"], job["rule"])
    return out


def aftermath(task: Task, trace: dict, rule: str) -> list[dict]:
    """The numbers in the rule once the steps have run, to show what went wrong."""
    from apodikt.check_broken import DEPLOYER, TARGET, Machine
    from apodikt.reality import Storage

    vm = Machine()
    raw = bytes.fromhex(task.bytecode + trace.get("constructor_args", "0x")[2:])
    vm.run(DEPLOYER, TARGET, raw, trace.get("deploy_value", 0), create=True)
    for s in trace["steps"]:
        vm.time += s.get("wait", 0)
        vm.block += 1
        to = bytes.fromhex((s.get("at") or s.get("to") or "0x" + TARGET.hex())[2:])
        vm.run(bytes.fromhex(s["from"][2:]), to, bytes.fromhex(s.get("deploy", s.get("data", "0x"))[2:]), s.get("value", 0), "deploy" in s)
    store, out = Storage(task, vm), []
    if totals.used(rule):
        whole = store.get(totals.HIGH) * 2**256 + store.get(totals.SUM)
        out.append({"name": totals.mapping(rule), "total": True, "value": str(whole)})
    for name in dict.fromkeys(re.findall(r"[A-Za-z_]\w*", re.sub(r"total\(.*?\)", "", rule))):
        kind = store.types.get(store.vars.get(name, {}).get("type"), {}).get("label", "")
        if re.fullmatch(r"u?int\d*", kind):
            out.append({"name": name, "value": str(store.get(name))})
    return out


def _child(work, args, pipe):
    certificate.expendable(900)
    try:
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (certificate.MEMORY_BYTES, certificate.MEMORY_BYTES))
    except ImportError:
        pass
    try:
        pipe.send(("ok", work(*args)))
    except Unsupported as err:
        pipe.send(("refused", explain(err)))
    except BaseException as err:  # noqa: BLE001
        pipe.send(("failed", f"{type(err).__name__}: {err}"[:200]))


def apart(work, *args, seconds: float):
    """Run on a visitor's code in a process of its own, and end it when time is up."""
    ctx = mp.get_context("spawn")
    here, there = ctx.Pipe(duplex=False)
    proc = ctx.Process(target=_child, args=(work, args, there), daemon=True)
    proc.start()
    there.close()
    try:
        kind, value = here.recv() if here.poll(seconds) else ("refused", "This took too long, so we stopped it.")
    except EOFError:
        kind, value = "failed", "the checker stopped"
    finally:
        proc.kill()
        proc.join()
    if kind == "ok":
        return value
    if kind == "failed":
        log.warning("%s: %s", work.__name__, value)
        value = "We could not read this contract."
    raise Refused(value)


class Desk:
    def __init__(self, folder: str | Path, find_seal):
        """`find_seal(hotkey, slot, since)` returns the (commitment, block) on chain, or None."""
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.find_seal, self.head = find_seal, 0
        self.lock, self.reading, self.judging = threading.Lock(), threading.Semaphore(1), threading.Lock()
        self.jobs = {int(p.stem): json.loads(p.read_text()) for p in self.folder.glob("*.json")}
        self.recent: deque[tuple[float, str]] = deque()
        self.refused: dict[tuple[int, str], int] = {}

    def save(self, job: dict) -> None:
        path = self.folder / f"{job['id']}.json"
        part = path.with_suffix(".part")
        part.write_text(json.dumps(job))
        part.replace(path)

    def tidy(self) -> None:
        """Close what nobody answered in time."""
        with self.lock:
            for job in self.jobs.values():
                if job["state"] == "open" and time.time() - job["created"] > OPEN_SECONDS:
                    job.update(state="undecided", finished=time.time())
                    self.save(job)

    def _busy(self, work, *args):
        if not self.reading.acquire(timeout=30):
            raise Refused("The desk is busy. Try again in a minute.")
        try:
            return apart(work, *args, seconds=READ_SECONDS)
        finally:
            self.reading.release()

    def read(self, body: dict) -> dict:
        return self._busy(read, check_text(body.get("source")))

    def add(self, body: dict, visitor: str) -> dict:
        source = check_text(body.get("source"))
        fields = {k: str(body.get(k) or "").strip() for k in ("contract", "rule", "params", "statement")}
        if not re.fullmatch(r"[A-Za-z_]\w{0,99}", fields["contract"]) or not fields["rule"] or len(fields["rule"]) > 500:
            raise Refused("Choose a contract and a rule first.")
        if totals.used(fields["rule"]):
            fields["rule"] = " ".join(fields["rule"].split())
        self.tidy()
        with self.lock:
            now = time.time()
            while self.recent and now - self.recent[0][0] > 3600:
                self.recent.popleft()
            if sum(j["state"] == "open" for j in self.jobs.values()) >= WAITING:
                raise Refused("The queue is full. Try again in a few minutes.")
            if len(self.recent) >= PER_HOUR or sum(v == visitor for _, v in self.recent) >= PER_VISITOR:
                raise Refused("That is a lot of jobs for one hour. Try again later.")
            self.recent.append((now, visitor))
        if not self.head:
            raise Refused("The desk has lost its connection to Bittensor. Try again in a minute.")
        ready = self._busy(prepare, {**fields, "source": source})
        with self.lock:
            job = {"id": max(self.jobs, default=0) + 1, "state": "open", "created": time.time(), "block": self.head,
                   **fields, "statement": fields["statement"][:200], "source": source, **ready}
            self.jobs[job["id"]] = job
            self.save(job)
        log.info("job %s: %s | %s", job["id"], job["contract"], job["rule"])
        return {"id": job["id"]}

    def open(self) -> dict:
        self.tidy()
        with self.lock:
            out = [j for j in self.jobs.values() if j["state"] == "open"]
            for j in out:
                j.setdefault("offered", time.time())
            return {"jobs": [{k: j[k] for k in ("id", "contract", "rule", "params", "source", "task")} for j in out]}

    def latest(self) -> dict:
        self.tidy()
        with self.lock:
            rows = sorted(self.jobs.values(), key=lambda j: -j["id"])[:20]
            keep = ("id", "state", "created", "finished", "contract", "rule", "statement", "verdict")
            return {"head": self.head, "count": len(self.jobs), "jobs": [{k: j[k] for k in keep if k in j} for j in rows]}

    def one(self, number: int) -> dict | None:
        self.tidy()
        with self.lock:
            job = self.jobs.get(number)
            return {**job, "now": time.time()} if job else None

    def answer(self, number: int, body: dict) -> dict:
        hotkey, cert = body.get("hotkey"), body.get("certificate")
        job = self.jobs.get(number)
        if not job or job["state"] != "open":
            raise Refused("this job is closed")
        if not isinstance(hotkey, str) or not re.fullmatch(r"\w{40,60}", hotkey) or not isinstance(cert, dict):
            raise Refused("send a hotkey and a certificate")
        if len(certificate.canonical(cert)) > certificate.MAX_BYTES or cert.get("task") != job["task"]:
            raise Refused("this certificate is for another job")
        if self.refused.get((number, hotkey), 0) >= STRIKES:
            raise Refused("too many refused answers")
        seal = self.find_seal(hotkey, slot_of(number), job["block"] - 2)
        if not seal or seal[0] != seal_of(hotkey, number, cert):
            raise Refused("no matching seal from a registered miner is on chain")
        with self.judging:  # one at a time, in the order they arrive
            if job["state"] != "open":
                raise Refused("another answer was accepted first")
            with self.lock:
                job["judging"] = {"hotkey": hotkey, "block": seal[1], "since": time.time()}
            try:
                said = apart(decide, job, cert, seconds=certificate.WALL_SECONDS)
            except Refused as err:
                said = {"result": {"ok": False, "reason": str(err)}}
            with self.lock:
                job.pop("judging", None)
                if not said["result"]["ok"]:
                    self.refused[number, hotkey] = self.refused.get((number, hotkey), 0) + 1
                    return said["result"]
                job.update(state="done", finished=time.time(), verdict=cert["verdict"], hotkey=hotkey, sealed=seal[1],
                           seal=seal[0], certificate=cert, **said)
                self.save(job)
        log.info("job %s: %s from %s", number, cert["verdict"], hotkey[:8])
        return said["result"]


def serve(desk: Desk, port: int) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        timeout = 30

        def reply(self, status: int, value: dict) -> None:
            raw = json.dumps(value).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            path = self.path.split("?")[0].rstrip("/")
            if path in ("", "/open"):
                return self.reply(200, desk.open() if path else desk.latest())
            m = re.fullmatch(r"/(\d{1,9})", path)
            job = desk.one(int(m[1])) if m else None
            self.reply(200 if job else 404, job or {"error": "There is no job with this number."})

        def do_POST(self):
            path = self.path.split("?")[0].rstrip("/")
            size = self.headers.get("Content-Length") or ""
            if not size.isdigit() or int(size) > BODY:
                self.close_connection = True
                return self.reply(413, {"error": "This file is too large. The limit is 64 KB."})
            try:
                body = json.loads(self.rfile.read(int(size)))
                if not isinstance(body, dict):
                    raise ValueError
            except (ValueError, RecursionError):
                return self.reply(400, {"error": "Send JSON."})
            m = re.fullmatch(r"/(\d{1,9})/answer", path)
            try:
                if path == "/read":
                    return self.reply(200, desk.read(body))
                if path == "":
                    visitor = (self.headers.get("x-vercel-forwarded-for") or self.client_address[0]).split(",")[0].strip()[:60]
                    return self.reply(200, desk.add(body, visitor))
                if m:
                    return self.reply(200, desk.answer(int(m[1]), body))
                self.reply(404, {"error": "Nothing here."})
            except Refused as err:
                self.reply(422, {"error": str(err)})
            except Exception:  # one odd request must not hide the rest
                log.exception("request failed")
                self.reply(500, {"error": "Something went wrong on our side. Try again in a minute."})

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("", port), Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


async def follow(desk: Desk, network: str) -> None:
    """Keep the newest block number at hand, whatever happens to the connection."""
    from apodikt import chain

    while True:
        try:
            async with chain.connect(network) as net:
                while True:
                    desk.head = await asyncio.wait_for(net.block(), 30)
                    await asyncio.sleep(6)
        except Exception as err:  # noqa: BLE001
            desk.head = 0
            log.warning("chain not reachable: %s", str(err)[:120])
            await asyncio.sleep(5)


def main() -> None:
    from apodikt import chain

    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--network", default="test")
    p.add_argument("--netuid", type=int, required=True)
    p.add_argument("--jobs", default="jobs", help="folder for the job files")
    p.add_argument("--port", type=int, default=8092)
    args = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")

    async def look(hotkey: str, slot: int, since: int):
        async with chain.connect(args.network) as net:
            now = await net.block()
            view = await net.at(now)
            if hotkey not in await chain.members(view, args.netuid):
                return None
            found = await chain.sealed(net, args.netuid, [hotkey], [slot], since, now)
            return (found[0].commitment, found[0].block) if found else None

    desk = Desk(args.jobs, lambda *a: asyncio.run(asyncio.wait_for(look(*a), 60)))
    serve(desk, args.port)
    log.info("desk open on port %s with %s jobs on file", args.port, len(desk.jobs))
    asyncio.run(follow(desk, args.network))


if __name__ == "__main__":
    main()
