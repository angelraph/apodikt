"""Turn candidate rules into corpus tasks.

For each rule: fetch the published source, add the rule, check that the model
covers the contract, and run the free tools. Then our own miner tries it.
Every answer recorded here was accepted by the real judge.

    python -m corpus.build rules.json out.jsonl
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from multiprocessing import Pool

from apodikt import baseline, certificate, solver
from apodikt.encode import Unsupported, compile_task, with_rule

from .source import fetch


def study(entry):
    address, contract, params, rule, statement = entry
    out = {"address": address, "contract": contract, "params": params, "rule": rule, "statement": statement}
    start = time.monotonic()
    try:
        source = fetch(address, contract)
        out["sha256"] = hashlib.sha256(source.encode()).hexdigest()
        task = compile_task(with_rule(source, contract, rule, params), contract)
        out["id"] = task.task_id
        out["free_tool"] = baseline.solves(task, seconds=30)
        out["gate_seconds"] = round(time.monotonic() - start, 1)
        cert = solver.solve(task, tries=150, seconds=60)
        out["miner"] = None
        if cert:
            verdict = certificate.judge(task, cert)
            out["miner"] = cert["verdict"] if verdict["ok"] else "refused: " + verdict["reason"]
            out["certificate"] = cert
    except (Unsupported, ValueError, OSError) as err:
        out["skipped"] = str(err)[:200]
    except Exception as err:  # noqa: BLE001 - one odd contract must not stop the study
        out["skipped"] = f"{type(err).__name__}: {err}"[:200]
    out["seconds"] = round(time.monotonic() - start, 1)
    return out


def main(rules: str, target: str) -> None:
    with open(rules) as f:
        entries = json.load(f)
    done = set()
    if os.path.exists(target):  # pick up where an earlier run stopped
        with open(target) as f:
            done = {(r["address"], r["rule"]) for r in map(json.loads, f)}
    entries = [e for e in entries if (e[0], e[3]) not in done]
    with Pool(4, maxtasksperchild=4) as pool, open(target, "a") as f:
        for row in pool.imap_unordered(study, entries):
            f.write(json.dumps(row) + "\n")
            f.flush()


if __name__ == "__main__":
    main(*sys.argv[1:3])
