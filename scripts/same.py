"""Does this kind of computer build the same proof questions, and proofs that Linux accepts?

    python scripts/same.py make FILE     write fingerprints of real contracts, and a few fresh proofs
    python scripts/same.py judge FILE... compare the fingerprints and judge every proof here
"""
from __future__ import annotations

import hashlib
import json
import platform
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import corpus  # noqa: E402
from apodikt import certificate, history, solver  # noqa: E402


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def meaning(query: str) -> str:
    """A hash of a proof question that ignores only the order of the parts of an `and`.

    Where two branches meet, the compiler writes "a and b" or "b and a", depending on
    where its memory happens to lie. That varies even on one computer and means the same.
    """
    def closed(node):
        return _hash("and " + " ".join(sorted(node))) if isinstance(node, list) else node

    stack: list[list] = [[]]
    for token in re.findall(r'"[^"]*"|\|[^|]*\||[()]|[^\s()|"]+', re.sub(r"(?m)^\s*;.*$", "", query)):
        if token == "(":
            stack.append([])
        elif token == ")":
            node = stack.pop()
            if node and node[0] == "and":
                stack[-1].append([part for n in node[1:] for part in (n if isinstance(n, list) else [n])])
            else:
                stack[-1].append(_hash("(" + " ".join(map(closed, node)) + ")"))
        else:
            stack[-1].append(token)
    if len(stack) != 1:
        raise ValueError("unbalanced question")
    return _hash(" ".join(map(closed, stack[0])))


def fingerprint(task_id: str) -> list[str]:
    """What must be equal everywhere, and the exact text, which may differ in order."""
    task = corpus.load(task_id)
    rest = json.dumps([task.bytecode, task.abi, task.storage], sort_keys=True)
    return [_hash(rest + "".join(map(meaning, task.queries))), _hash("".join(task.queries))]


def make(path: str) -> None:
    from neurons.join import VALIDATOR  # needs the Bittensor library, and comparing does not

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
        other = [k for k, v in f["prints"].items() if found[0]["prints"][k][0] != v[0]]
        order = [k for k, v in f["prints"].items() if found[0]["prints"][k][1] != v[1] and k not in other]
        verdicts = [certificate.judge_safely(corpus.load(c["task"]), c) for c in f["certificates"]]
        refused = [v["reason"] for v in verdicts if not v["ok"]]
        bad += len(other) + len(refused) + (not verdicts)
        print(f"{f['on']}: {len(f['prints'])} contracts, {len(other)} differ, {len(order)} only in order;",
              f"{len(verdicts)} answers, {len(refused)} refused here", *refused[:3])
    return bool(bad)


if __name__ == "__main__":
    if sys.argv[1] == "make":
        make(sys.argv[2])
    else:
        sys.exit(judge(sys.argv[2:]))
