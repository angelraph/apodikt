"""Let the reference miner try every task, and judge what it finds.

    python -m corpus.attempt [--shard 0/12] [--seconds 200] [--attempt 0] [--out found.jsonl]
"""
from __future__ import annotations

import argparse
import json
import time
from collections import Counter
from multiprocessing import Pool

from neurons.miner import answer

from . import entries


def one(job):
    task_id, attempt, seconds = job
    start = time.monotonic()
    try:
        cert = answer(task_id, attempt, seconds)
        said = cert["verdict"] if cert else "nothing"
    except Exception as err:  # noqa: BLE001 - report it and go on with the rest
        cert, said = None, f"{type(err).__name__}: {err}"[:200]
    return task_id, said, cert, time.monotonic() - start


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--shard", default="0/1")
    p.add_argument("--seconds", type=float, default=200)
    p.add_argument("--attempt", type=int, default=0)
    p.add_argument("--workers", type=int, default=2)
    p.add_argument("--rounds", default="0-99999999", help="only rules that open in these rounds, such as 0-58500")
    p.add_argument("--out")
    p.add_argument("--count-only", action="store_true", help="say how many were settled and nothing about which")
    args = p.parse_args()
    part, of = map(int, args.shard.split("/"))
    first, last = map(int, args.rounds.split("-"))
    chosen = [t for t in sorted(entries()) if first <= entries()[t].get("from", 0) <= last][part::of]
    count: Counter[str] = Counter()
    with Pool(args.workers, maxtasksperchild=1) as pool:
        for task_id, said, cert, took in pool.imap_unordered(one, [(t, args.attempt, args.seconds) for t in chosen]):
            count["settled" if cert else "not settled" if said == "nothing" else "error"] += 1
            if args.count_only:
                continue
            e = entries()[task_id]
            print(f"RESULT {task_id[:8]} {said:<8} {took:4.0f}s {e['contract']}: {e['rule']}", flush=True)
            if cert and args.out:
                with open(args.out, "a") as f:
                    f.write(json.dumps(cert) + "\n")
    print(dict(count))


if __name__ == "__main__":
    main()
