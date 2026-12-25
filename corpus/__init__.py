"""The public task list: rules about contracts published on Ethereum mainnet."""
from __future__ import annotations

import hashlib
import json
from functools import lru_cache
from pathlib import Path

from apodikt.encode import Task, compile_task, with_rule

from .source import fetch

FILE = Path(__file__).with_name("tasks.jsonl")


@lru_cache(maxsize=1)
def entries() -> dict[str, dict]:
    """Task id -> address, contract, rule, statement and source hash."""
    rows = [json.loads(line) for line in FILE.read_text().splitlines() if line.strip()]
    return {r["id"]: r for r in rows}


def root() -> str:
    """One hash that fixes the whole task list."""
    text = json.dumps([entries()[k] for k in sorted(entries())], sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()


def download() -> None:
    """Get every source before the first round, so a slow website cannot cost an answer."""
    for e in entries().values():
        fetch(e["address"], e["contract"], e["sha256"])


@lru_cache(maxsize=512)
def load(task_id: str) -> Task:
    """Fetch the published source, add the rule and compile it."""
    e = entries()[task_id]
    source = fetch(e["address"], e["contract"], e["sha256"])
    task = compile_task(with_rule(source, e["contract"], e["rule"], e["params"]), e["contract"])
    if task.task_id != task_id:
        raise ValueError(f"task {task_id} rebuilt as {task.task_id}; is the compiler version right?")
    return task
