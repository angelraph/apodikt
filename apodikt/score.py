"""Who gets paid. Pure integer arithmetic over public records.

Anyone holding the same files computes the same weights, bit for bit.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass

U16 = 65_535
UNIT = 1_000_000      # price of a fresh task
RISE = 250_000        # added for each round a task stays unsolved
PRICE_CAP = 3 * UNIT  # limits the reward for sitting on an answer
MAX_WORTH = 4         # a rule that guards money can pay up to this many times more
WINDOW = 14           # rounds that count toward current weights


@dataclass(frozen=True)
class Answer:
    hotkey: str
    task: str
    verdict: str   # HOLDS or BROKEN
    block: int     # when the sealed commitment landed on chain
    size: int      # certificate bytes
    digest: str
    valid: bool    # what the checkers said
    registered: int = 0  # block at which the hotkey joined the subnet


@dataclass(frozen=True)
class RoundResult:
    paid: dict[str, int]
    burned: int
    settled: dict[str, str]        # task -> verdict
    alarms: tuple[str, ...] = ()   # tasks where both verdicts were accepted


def commitment(hotkey: str, round_id: int, task: str, verdict: str, digest: str) -> str:
    """What a miner seals. Bound to the hotkey, so a copy fits nobody else."""
    text = "|".join(["apodikt-v1", hotkey, str(round_id), task, verdict, digest])
    return hashlib.sha256(text.encode()).hexdigest()


def price(rounds_unsolved: int, worth: int = 1) -> int:
    return worth * min(PRICE_CAP, UNIT + RISE * max(0, rounds_unsolved))


def _order(a: Answer, beacon: str):
    # Exact ties go to the longest-registered hotkey. Extra hotkeys are always
    # newer than an operator's first one, so a crowd gains nothing in a tie.
    tie = hashlib.sha256(f"{beacon}|{a.task}|{a.hotkey}".encode()).hexdigest()
    return a.block, a.size, a.registered, tie


def settle(tasks: dict[str, int], answers: list[Answer], beacon: str, worth: dict[str, int] | None = None) -> RoundResult:
    """`tasks` maps each task to the number of rounds it has gone unsolved.
    `worth` multiplies the price of tasks the public list marks as more valuable."""
    worth = worth or {}
    paid: dict[str, int] = {}
    settled, alarms, burned = {}, [], 0
    for task in sorted(tasks):
        good = [a for a in answers if a.task == task and a.valid]
        broken = [a for a in good if a.verdict == "BROKEN"]
        if broken and len(broken) < len(good):
            alarms.append(task)  # a proof and a break cannot both be right
        # An executed break is a fact; a proof is about a model. Facts win.
        pool = broken or good
        if not pool:
            burned += price(tasks[task], worth.get(task, 1))
            continue
        winner = min(pool, key=lambda a: _order(a, beacon))
        paid[winner.hotkey] = paid.get(winner.hotkey, 0) + price(tasks[task], worth.get(task, 1))
        settled[task] = winner.verdict
    return RoundResult(dict(sorted(paid.items())), burned, settled, tuple(alarms))


def weights(history: list[RoundResult], uids: dict[str, int], burn_uid: int = 0) -> dict[int, int]:
    """Weights over the last WINDOW rounds; unsolved work goes to the burn UID."""
    recent = history[-WINDOW:]
    totals: dict[int, int] = {burn_uid: 0}
    for r in recent:
        totals[burn_uid] += r.burned
        for hotkey, amount in r.paid.items():
            uid = uids.get(hotkey, burn_uid)  # left the subnet: burn it
            totals[uid] = totals.get(uid, 0) + amount
    whole = sum(totals.values())
    if whole == 0:
        return {burn_uid: U16}
    out = {uid: amount * U16 // whole for uid, amount in sorted(totals.items())}
    out[burn_uid] += U16 - sum(out.values())
    return {uid: w for uid, w in out.items() if w}
