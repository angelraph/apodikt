"""Command line: check a contract, verify an answer, replay a subnet's history."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import certificate, encode, ledger, solver
from .params import checker

MEANING = {
    "HOLDS": "The rule holds after every possible sequence of transactions, in the Solidity compiler's model.",
    "BROKEN": "These transactions break the rule on a real EVM.",
}


def _task(args) -> encode.Task:
    source = Path(args.file).read_text(encoding="utf-8")
    if args.rule:
        if not args.contract:
            raise encode.Unsupported("--rule needs --contract")
        source = encode.with_rule(source, args.contract, args.rule, args.params)
    return encode.compile_task(source, args.contract)


def check(args) -> int:
    """Try to settle a rule here, then judge our own answer."""
    task = _task(args)
    print(f"task {task.task_id}")
    cert = solver.solve(task, extra=args.guess, tries=args.tries, seconds=args.seconds)
    if cert is None:
        print("UNDECIDED: found neither a proof nor a break. This says nothing about safety.")
        return 2
    result = certificate.judge_safely(task, cert)
    if not result["ok"]:
        print(f"UNDECIDED: our own answer was refused ({result['reason']}).")
        return 2
    print(f"{cert['verdict']}: {MEANING[cert['verdict']]}")
    if args.out:
        Path(args.out).write_bytes(certificate.canonical(cert))
        print(f"certificate written to {args.out}")
    else:
        print(json.dumps(cert, indent=1))
    return 0 if cert["verdict"] == "HOLDS" else 1


def verify(args) -> int:
    """Judge someone else's certificate for a contract file or a corpus task."""
    cert = json.loads(Path(args.certificate).read_text())
    if args.file:
        task = _task(args)
    else:
        import corpus

        entry = corpus.entries().get(cert.get("task"))
        if entry is None:
            print("this task is not in the corpus; pass the contract with --file")
            return 2
        print(f"{entry['contract']} at {entry['address']}\nrule: {entry['statement']}  [{entry['rule']}]")
        task = corpus.load(cert["task"])
    result = certificate.judge_safely(task, cert)
    print(("ACCEPTED " if result["ok"] else "REFUSED ") + str(cert.get("verdict")) + ": " + result["reason"])
    return 0 if result["ok"] else 1


def fetch_records(url: str, folder: Path, skip=()) -> None:
    """Copy a validator's round files and certificates, except rounds we already have."""
    def get(path: str, limit: int = 8_000_000) -> bytes:
        with urllib.request.urlopen(f"{url.rstrip('/')}/{path}", timeout=30) as r:
            return r.read(limit)

    target = ledger.Ledger(folder)
    for n in re.findall(r'href="(\d+)\.json"', get("rounds/").decode()):
        if int(n) in skip:
            continue
        raw = get(f"rounds/{n}.json")
        for a in json.loads(raw)["answers"]:
            if re.fullmatch(r"[0-9a-f]{64}", str(a.get("digest"))):
                cert = json.loads(get(f"certificates/{a['digest']}.json"))
                if certificate.digest(cert) != a["digest"]:
                    raise ValueError(f"certificate {a['digest']} is not the one that was sealed")
                target.keep(cert)
        (target.folder / "rounds" / f"{n}.json").write_bytes(raw)


def recompute(args) -> int:
    """Redo every judgement and weight a validator published."""
    import corpus

    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(args.records)
        if re.match(r"https?://", args.records):
            folder = Path(tmp)
            fetch_records(args.records, folder)
        if not (folder / "rounds").is_dir():
            print(f"no round files in {args.records}")
            return 2
        cache: dict[tuple[str, str, int], dict] = {}

        def one(task_id: str, cert: dict | None, version: int) -> dict:
            key = task_id, certificate.digest(cert) if cert else "", version
            if key not in cache:
                cache[key] = certificate.judge_safely(corpus.load(task_id), cert, seconds=3600, checker=version)  # no hurry here
            return cache[key]

        def judge(batch, version):
            return [one(task_id, cert, version) for task_id, cert in batch]

        # Judge every answer first, a few at once and contract by contract. The replay then only looks them up.
        records = ledger.Ledger(folder)
        asked = sorted({(a["task"], a["digest"], checker(r["round"])) for r in records.rounds() for a in r["answers"]})
        with ThreadPoolExecutor(min(4, os.cpu_count() or 1)) as pool:
            list(pool.map(lambda a: one(a[0], records.certificate(a[1]), a[2]), asked))
        print(f"{len(asked)} different answers judged", flush=True)
        problems = ledger.replay(records, corpus.at, judge, say=print, worth=corpus.worth)
        count = len(records.rounds())
    for p in problems:
        print("MISMATCH", p)
    print(f"{count} rounds replayed, {len(problems)} mismatches")
    return 1 if problems or not count else 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="apodikt", description=__doc__)
    sub = p.add_subparsers(required=True)

    def contract_options(c, required: bool):
        c.add_argument("--file" if not required else "file", help="Solidity source file")
        c.add_argument("--contract", help="contract name (default: the last one in the file)")
        c.add_argument("--rule", help='a rule to add, such as "balances[a] <= supply"')
        c.add_argument("--params", default="", help='what the rule holds for, such as "address a"')

    c = sub.add_parser("check", help="prove or break a rule about a contract")
    contract_options(c, required=True)
    c.add_argument("--guess", action="append", default=[], help="an extra fact for the prover to try")
    c.add_argument("--tries", type=int, default=300)
    c.add_argument("--seconds", type=float, default=90)
    c.add_argument("--out", help="write the certificate to this file")
    c.set_defaults(run=check)

    c = sub.add_parser("verify", help="judge a certificate")
    c.add_argument("certificate")
    contract_options(c, required=False)
    c.set_defaults(run=verify)

    c = sub.add_parser("recompute", help="replay a validator's public records")
    c.add_argument("records", help="folder or web address")
    c.set_defaults(run=recompute)

    args = p.parse_args(argv)
    try:
        return args.run(args)
    except (encode.Unsupported, OSError, ValueError) as err:
        print(f"error: {err}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
