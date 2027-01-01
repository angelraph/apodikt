"""Does this kind of computer build the same proof questions, and proofs that Linux accepts?

    python scripts/same.py make FILE     write fingerprints of real contracts, and a few fresh proofs
    python scripts/same.py judge FILE... compare the fingerprints and judge every proof here
"""
from __future__ import annotations

import hashlib
import json
import platform
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import corpus  # noqa: E402
from apodikt import certificate, history, solver  # noqa: E402
from neurons.join import VALIDATOR  # noqa: E402


def fingerprint(task_id: str) -> str:
    task = corpus.load(task_id)
    return hashlib.sha256(json.dumps([task.queries, task.bytecode, task.abi, task.storage], sort_keys=True).encode()).hexdigest()


def make(path: str) -> None:
    ids = sorted(corpus.entries())[::6]
    with ThreadPoolExecutor(3) as pool:
        prints = dict(zip(ids, pool.map(fingerprint, ids)))
    certs = []
    for task_id, _ in history.settled(history.published(VALIDATOR), 4):
        cert = solver.solve(corpus.load(task_id), tries=2000, seconds=90)
        if cert:
            certs.append(cert)
    Path(path).write_text(json.dumps({"on": platform.platform(), "prints": prints, "certificates": certs}))
    print(platform.platform(), len(prints), "contracts", len(certs), "answers")


def judge(paths: list[str]) -> int:
    found = [json.loads(Path(p).read_text()) for p in paths]
    bad = 0
    for f in found:
        other = [k for k, v in f["prints"].items() if found[0]["prints"][k] != v]
        verdicts = [certificate.judge_safely(corpus.load(c["task"]), c) for c in f["certificates"]]
        refused = [v["reason"] for v in verdicts if not v["ok"]]
        bad += len(other) + len(refused) + (not verdicts)
        print(f"{f['on']}: {len(f['prints'])} contracts, {len(other)} differ; {len(verdicts)} answers, {len(refused)} refused here", *refused[:3])
    return bool(bad)


if __name__ == "__main__":
    if sys.argv[1] == "make":
        make(sys.argv[2])
    else:
        sys.exit(judge(sys.argv[2:]))
