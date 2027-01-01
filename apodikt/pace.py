"""How long a validator spends checking the answers of one round.

Most checks take seconds, and a few honest ones take minutes. Every answer first gets a short
try, so a slow one never keeps the quick ones waiting. Then the unfinished ones get a long try.
The whole round has a limit, because the next one needs the validator in time.
"""
from __future__ import annotations

import time
from collections.abc import Callable, Container
from concurrent.futures import ThreadPoolExecutor

FIRST_SECONDS = 60
SECOND_SECONDS = 360
SECOND_UNTIL = 15 * 60  # no long try goes on after this, so later answers still get their short one
ROUND_SECONDS = 20 * 60  # the next round's answers arrive about 27 minutes after this one's

NO_TIME = {"ok": False, "undecided": True, "reason": "no checking time was left in this round"}


class Pace:
    """The checking time of one round. `check` takes an answer and a limit in seconds."""

    def __init__(self, check: Callable[[dict, float], dict], workers: int = 1, last: Container[str] = (),
                 say: Callable[[str], None] = lambda text: None, clock: Callable[[], float] = time.monotonic):
        self.check, self.workers, self.last, self.say, self.clock = check, workers, last, say, clock
        self.began = clock()

    def spent(self) -> float:
        return self.clock() - self.began

    def _try(self, a: dict, limit: float, until: float, name: str) -> dict | None:
        left = min(limit, until - self.spent())
        if left < 1:
            return None
        began = self.clock()
        result = self.check(a, left)
        took = self.clock() - began
        if name == "second" or took > 30:
            self.say(f"{a['hotkey'][:8]} slot {a['slot']}: {name} try took {took:.0f} s"
                     + (", not finished" if result.get("undecided") else ""))
        return result

    def judge(self, batch: list[dict]) -> list[dict]:
        """Results in the order of the batch. Hotkeys in `last`, which were refused or slow lately, wait for the others."""
        order = sorted(range(len(batch)), key=lambda i: batch[i]["hotkey"] in self.last)
        with ThreadPoolExecutor(self.workers) as pool:
            first = pool.map(lambda i: self._try(batch[i], FIRST_SECONDS, ROUND_SECONDS, "first") or dict(NO_TIME), order)
            results = dict(zip(order, first))

        # One at a time. Everyone's first slow answer comes before anyone's second, and whoever sent fewest goes first.
        mine: dict[str, list[int]] = {}
        for i in order:
            if results[i].get("undecided"):
                mine.setdefault(batch[i]["hotkey"], []).append(i)
        slow = [(who in self.last, turn, len(group), i) for who, group in mine.items() for turn, i in enumerate(group)]
        for *_, i in sorted(slow):
            results[i] = self._try(batch[i], SECOND_SECONDS, SECOND_UNTIL, "second") or results[i]
        return [results[i] for i in range(len(batch))]
