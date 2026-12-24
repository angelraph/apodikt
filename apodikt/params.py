"""Round timing. Every validator must use the same values."""
from __future__ import annotations

import os

ROUND_BLOCKS = int(os.environ.get("APODIKT_ROUND_BLOCKS", "150"))    # 30 minutes at 12 s
COMMIT_BLOCKS = int(os.environ.get("APODIKT_COMMIT_BLOCKS", "100"))  # sealed answers accepted
REVEAL_BLOCKS = int(os.environ.get("APODIKT_REVEAL_BLOCKS", "15"))   # time to publish certificates
CHALLENGE_SLOT = 200  # channel for overturning a proof that was accepted earlier

if not 0 < COMMIT_BLOCKS < COMMIT_BLOCKS + REVEAL_BLOCKS < ROUND_BLOCKS:
    raise SystemExit("round timing does not add up")


def round_of(block: int) -> int:
    return block // ROUND_BLOCKS


def start(round_id: int) -> int:
    return round_id * ROUND_BLOCKS


def deadline(round_id: int) -> int:
    return start(round_id) + COMMIT_BLOCKS


def settle_at(round_id: int) -> int:
    return deadline(round_id) + REVEAL_BLOCKS
