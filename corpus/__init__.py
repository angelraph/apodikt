"""The public task list: rules about contracts published on Ethereum mainnet."""
from __future__ import annotations

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

from apodikt.encode import Task, compile_task, with_rule
from apodikt.score import MAX_WORTH

from .source import fetch

FILE = Path(__file__).with_name("tasks.jsonl")


@lru_cache(maxsize=1)
def entries() -> dict[str, dict]:
    """Task id -> address, contract, rule, statement and source hash."""
    rows = [json.loads(line) for line in FILE.read_text().splitlines() if line.strip()]
    return {r["id"]: r for r in rows}


@lru_cache(maxsize=4096)
def at(round_id: int) -> tuple[tuple[str, ...], str]:
    """The task list of one round, and one hash that fixes it.

    A task may name the round it opens in (`from`). Everybody switches in that
    round, and earlier rounds keep the list they were played with. So tasks
    are only ever added for rounds still to come, and never edited.
    """
    ids = tuple(sorted(k for k, e in entries().items() if e.get("from", 0) <= round_id))
    text = json.dumps([entries()[k] for k in ids], sort_keys=True, separators=(",", ":"))
    return ids, hashlib.sha256(text.encode()).hexdigest()


def worth(task_id: str) -> int:
    """How many times the usual price this rule pays. Rules about money pay more."""
    return min(MAX_WORTH, max(1, int(entries().get(task_id, {}).get("worth", 1))))


def download() -> None:
    """Get every source before the first round, so a slow website cannot cost an answer."""
    sources = {(e["address"], e["contract"], e["sha256"]) for e in entries().values()}
    with ThreadPoolExecutor(8) as pool:
        for _ in pool.map(lambda s: fetch(*s), sorted(sources)):
            pass


@lru_cache(maxsize=16)  # a round needs six; keeping them all slowly fills a small server
def load(task_id: str) -> Task:
    """Fetch the published source, add the rule and compile it."""
    e = entries()[task_id]
    source = fetch(e["address"], e["contract"], e["sha256"])
    task = compile_task(with_rule(source, e["contract"], e["rule"], e["params"]), e["contract"])
    if task.task_id != task_id:
        raise ValueError(f"task {task_id} rebuilt as {task.task_id}; is the compiler version right?")
    return task
