"""One entry point for judging an answer, run in a limited child process."""
from __future__ import annotations

import hashlib
import json
import multiprocessing as mp
import subprocess
import sys
import time
from dataclasses import asdict
from pathlib import Path

from .encode import Task
from .params import CHECKER

MAX_BYTES = 64_000
WALL_SECONDS = 240  # safety net only; solver step limits decide first
MEMORY_BYTES = 3 * 1024**3


def canonical(cert: dict) -> bytes:
    return json.dumps(cert, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def digest(cert: dict) -> str:
    return hashlib.sha256(canonical(cert)).hexdigest()


def judge(task: Task, cert: dict, checker: int = CHECKER) -> dict:
    """Judge in this process. Prefer `judge_safely` for untrusted input."""
    from . import check_broken, check_holds, reality

    if not isinstance(cert, dict) or cert.get("task") != task.task_id:
        return {"ok": False, "reason": "certificate is for a different task"}
    if len(canonical(cert)) > MAX_BYTES:
        return {"ok": False, "reason": "certificate is too large"}
    if cert.get("verdict") == "HOLDS":
        verdict = asdict(check_holds.check(task, cert.get("invariants"), checker))
        if verdict["ok"]:
            clash = reality.contradiction(task, cert["invariants"], seed=digest(cert))
            if clash:
                return {"ok": False, "model_gap": True, "reason": clash}
        return verdict
    if cert.get("verdict") == "BROKEN":
        return asdict(check_broken.check(task, cert.get("trace")))
    return {"ok": False, "reason": "verdict must be HOLDS or BROKEN"}


def expendable(points: int) -> None:
    """If memory runs out, Linux should end this process before the service that started it."""
    try:
        Path("/proc/self/oom_score_adj").write_text(str(points))
    except OSError:
        pass  # not Linux


def limit_memory() -> None:
    if sys.platform == "darwin":
        return  # a Mac refuses this limit, so `wait` watches the process from outside
    try:
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    except ImportError:
        pass  # not available on Windows; the CLI still works there


def _resident(pid: int) -> int:
    """The memory a process holds, in bytes."""
    out = subprocess.run(["ps", "-o", "rss=", "-p", str(pid)], capture_output=True, text=True, timeout=10).stdout.strip()
    return int(out) * 1024 if out.isdigit() else 0


def wait(pipe, proc, seconds: float, watch: bool = sys.platform == "darwin") -> bool:
    """Wait for a child's answer. Where the system cannot limit its memory, end it from here."""
    if not watch:
        return pipe.poll(seconds)
    end = time.monotonic() + seconds
    while (left := end - time.monotonic()) > 0:
        if pipe.poll(min(1, left)):
            return True
        if _resident(proc.pid) > MEMORY_BYTES:
            proc.kill()
    return False


def _child(task, cert, checker, pipe):
    expendable(600)
    limit_memory()
    try:
        pipe.send(judge(task, cert, checker))
    except BaseException as err:  # noqa: BLE001 - report, never crash the validator
        pipe.send({"ok": False, "undecided": True, "reason": f"checker stopped: {type(err).__name__}"})


def judge_safely(task: Task, cert: dict, seconds: int = WALL_SECONDS, checker: int = CHECKER) -> dict:
    ctx = mp.get_context("spawn")
    here, there = ctx.Pipe(duplex=False)
    proc = ctx.Process(target=_child, args=(task, cert, checker, there), daemon=True)
    proc.start()
    there.close()
    try:
        if wait(here, proc, seconds):
            return here.recv()
        return {"ok": False, "undecided": True, "reason": "checker ran out of time"}
    except EOFError:
        return {"ok": False, "undecided": True, "reason": "checker crashed"}
    finally:
        proc.kill()
        proc.join()
