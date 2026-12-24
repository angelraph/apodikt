"""Which tasks a round contains, derived from public randomness."""
from __future__ import annotations

import hashlib

TASKS_PER_ROUND = 6


def pick(corpus: list[str], open_tasks: dict[str, int], beacon: str, count: int = TASKS_PER_ROUND) -> list[str]:
    """Shuffle unsettled tasks by the beacon. Nobody can predict or steer it."""
    ready = [t for t in corpus if t in open_tasks]
    return sorted(ready, key=lambda t: hashlib.sha256(f"{beacon}|{t}".encode()).hexdigest())[:count]


def after(open_tasks: dict[str, int], picked: list[str], settled: dict[str, str]) -> dict[str, int]:
    """Solved tasks leave the pool; attempted ones gain a round of age."""
    out = {}
    for task, age in open_tasks.items():
        if task in settled:
            continue
        out[task] = age + (task in picked)
    return out
