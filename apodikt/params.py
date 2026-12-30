"""Round timing. Every validator must use the same values."""
from __future__ import annotations

import os

ROUND_BLOCKS = int(os.environ.get("APODIKT_ROUND_BLOCKS", "150"))    # 30 minutes at 12 s
COMMIT_BLOCKS = int(os.environ.get("APODIKT_COMMIT_BLOCKS", "100"))  # sealed answers accepted
REVEAL_BLOCKS = int(os.environ.get("APODIKT_REVEAL_BLOCKS", "15"))   # time to publish certificates
CHALLENGE_SLOT = 200  # channel for overturning a proof that was accepted earlier

# A stronger checker starts at a set round. Earlier rounds are always replayed with the one they were
# judged by, so the history never changes. Version 2 settles more rules about "every key" and about totals.
CHECKER = 2
CHECKER_2_FROM = int(os.environ.get("APODIKT_CHECKER_2_FROM", "58476"))

# From this round on, a check that the validator could not finish no longer costs the miner its place.
# See `ledger.slow`.
FAIR_QUEUE_FROM = int(os.environ.get("APODIKT_FAIR_QUEUE_FROM", "58482"))

if not 0 < COMMIT_BLOCKS < COMMIT_BLOCKS + REVEAL_BLOCKS < ROUND_BLOCKS:
    raise SystemExit("round timing does not add up")


def round_of(block: int) -> int:
    return block // ROUND_BLOCKS


def checker(round_id: int) -> int:
    return 2 if round_id >= CHECKER_2_FROM else 1


def fair_queue(round_id: int) -> bool:
    return round_id >= FAIR_QUEUE_FROM


def start(round_id: int) -> int:
    return round_id * ROUND_BLOCKS


def deadline(round_id: int) -> int:
    return start(round_id) + COMMIT_BLOCKS


def settle_at(round_id: int) -> int:
    return deadline(round_id) + REVEAL_BLOCKS
