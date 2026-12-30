"""The public record of every round, and the arithmetic that replays it.

A validator writes one JSON file per round plus the certificates it used.
Anyone with those files can redo every judgement and every weight.
"""
from __future__ import annotations

import json
import os
import threading
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path

from . import certificate, rounds, score
from .params import CHALLENGE_SLOT, checker, deadline, fair_queue, round_of, start

STRIKE_ROUNDS = score.WINDOW


class Ledger:
    def __init__(self, folder: str | Path):
        self.folder = Path(folder)
        (self.folder / "rounds").mkdir(parents=True, exist_ok=True)
        (self.folder / "certificates").mkdir(exist_ok=True)

    @staticmethod
    def _write(path: Path, raw: bytes) -> None:
        part = path.with_suffix(f".{threading.get_ident()}.part")  # two miners can find the same proof
        part.write_bytes(raw)
        os.replace(part, path)

    def rounds(self) -> list[dict]:
        files = sorted((self.folder / "rounds").glob("*.json"), key=lambda p: int(p.stem))
        return [json.loads(p.read_text()) for p in files]

    def certificate(self, digest: str) -> dict | None:
        path = self.folder / "certificates" / f"{digest}.json"
        if len(digest) != 64 or not path.exists():
            return None
        return json.loads(path.read_text())

    def keep(self, cert: dict) -> str:
        digest = certificate.digest(cert)
        self._write(self.folder / "certificates" / f"{digest}.json", certificate.canonical(cert))
        return digest

    def save(self, record: dict) -> None:
        self._write(self.folder / "rounds" / f"{record['round']}.json",
                    json.dumps(record, indent=1).encode())  # task order is slot order


def open_tasks(corpus: list[str], history: list[dict]) -> dict[str, int]:
    """Tasks nobody has settled yet, with how many rounds each was offered."""
    state = {t: 0 for t in corpus}
    for r in history:
        state = rounds.after(state, list(r["tasks"]), r["settled"])
    return state


def standing_proofs(history: list[dict]) -> set[str]:
    """Tasks whose accepted answer is HOLDS, so a break would overturn them."""
    out: set[str] = set()
    for r in history:
        for task, verdict in r["settled"].items():
            (out.add if verdict == "HOLDS" else out.discard)(task)
    return out


def _recent(history: list[dict], round_id: int) -> list[dict]:
    """Answers of the last rounds that were checked and not accepted."""
    return [a for r in history if r["round"] >= round_id - STRIKE_ROUNDS
            for a in r["answers"] if a["result"].get("ok") is False and not a["result"].get("skipped")]


def strikes(history: list[dict], round_id: int) -> set[str]:
    """Hotkeys whose recent answers were refused. They are checked last, and only while the task is open."""
    fair = fair_queue(round_id)
    return {a["hotkey"] for a in _recent(history, round_id) if not (fair and a["result"].get("undecided"))}


def slow(history: list[dict], round_id: int) -> set[str]:
    """Hotkeys with a recent check that the validator did not finish.

    That may be the validator's fault, so it must not cost them a payment. It may also be
    an attempt to keep the validator busy, so they still wait until the others are checked.
    """
    if not fair_queue(round_id):
        return set()
    return {a["hotkey"] for a in _recent(history, round_id) if a["result"].get("undecided")} - strikes(history, round_id)


def plan(corpus: list[str], history: list[dict], beacon: str) -> dict[str, int]:
    """The round's tasks and their ages, in slot order."""
    state = open_tasks(corpus, history)
    return {t: state[t] for t in rounds.pick(corpus, state, beacon)}


def judge_round(tasks: dict[str, int], answers: list[dict], proofs: set[str], struck: set[str], beacon: str,
                judge: Callable[[list[dict]], list[dict]], late: set[str] = frozenset()) -> list[dict]:
    """Attach a result to every answer.

    For each task, breaks and proofs are each checked in payment order until
    one is accepted. Later ones cannot win, so they are marked as skipped.
    Hotkeys in `late` wait for the others, but an answer of theirs that comes first
    in payment order is still checked, and wins if it passes. Hotkeys in `struck` lose that right.
    `judge` takes a batch (one per task and verdict) and returns results.
    """
    def payment(a):
        return score._order(score.Answer(
            a["hotkey"], a["task"], a["verdict"], a["block"], a["size"], a["digest"], True, a["registered"]), beacon)

    def order(a):
        return (2 if a["hotkey"] in struck else 1 if a["hotkey"] in late else 0, *payment(a))

    queues: dict[tuple[str, str], list[dict]] = {}
    for a in answers:
        allowed = a["task"] in tasks if a["slot"] != CHALLENGE_SLOT else a["task"] in proofs and a["verdict"] == "BROKEN"
        if allowed:
            queues.setdefault((a["task"], a["verdict"]), []).append(a)
        else:
            a["result"] = {"ok": False, "reason": "this task is not open for that answer"}
    for q in queues.values():
        q.sort(key=order)
    while queues:
        batch = [q.pop(0) for q in queues.values()]
        for a, result in zip(batch, judge(batch)):
            a["result"] = result
            key = (a["task"], a["verdict"])
            if result["ok"]:
                keep = []
                for later in queues[key]:
                    if later["hotkey"] in late and later["hotkey"] not in struck and payment(later) < payment(a):
                        keep.append(later)
                    else:
                        later["result"] = {"ok": False, "skipped": True, "reason": "another answer was already accepted"}
                queues[key] = keep
        queues = {k: q for k, q in queues.items() if q}
    return answers


def close(round_id: int, beacon: str, tasks: dict[str, int], answers: list[dict], members: dict[str, list[int]],
          history: list[dict], corpus_root: str, worth: Callable[[str], int] = lambda task: 1) -> dict:
    """Settle a judged round and work out the resulting weights."""
    final = [score.Answer(a["hotkey"], a["task"], a["verdict"], a["block"], a["size"], a["digest"],
                          bool(a["result"]["ok"]), a["registered"]) for a in answers]
    # A successful challenge is paid like a task at its highest price.
    overturned = {a.task: score.WINDOW for a in final if a.valid and a.task not in tasks}
    played = {**tasks, **overturned}
    result = score.settle(played, final, beacon, {t: worth(t) for t in played})
    alarms = sorted({*result.alarms, *overturned})
    past = [score.RoundResult(r["paid"], r["burned"], r["settled"]) for r in history]
    weights = score.weights([*past, result], {h: uid for h, (uid, _) in members.items()})
    return {
        "version": 1, "round": round_id, "start": start(round_id), "deadline": deadline(round_id),
        "beacon": beacon, "corpus": corpus_root, "tasks": tasks,
        "answers": sorted(answers, key=lambda a: (a["slot"], a["block"], a["hotkey"])),
        **{k: v for k, v in asdict(result).items() if k != "alarms"}, "alarms": alarms,
        "members": dict(sorted(members.items())), "weights": {str(u): w for u, w in weights.items()},
    }


def replay(ledger: Ledger, task_list: Callable[[int], tuple], judge, say=lambda text: None,
           worth: Callable[[str], int] = lambda task: 1) -> list[str]:
    """Redo a published history from its certificates. Returns every mismatch.

    `task_list` gives the tasks open in a round and the hash of that list.
    `judge` takes (task, certificate) pairs and the version of the checker to use.

    A validator that ran out of time paid nothing for that answer, and later rounds
    were built on that. The replay follows the record there, but it names every
    such answer that turns out to be correct, so nobody can use the excuse unseen.
    """
    problems: list[str] = []
    history: list[dict] = []
    for r in ledger.rounds():
        rid = r["round"]
        corpus, corpus_root = task_list(rid)
        if r["corpus"] != corpus_root:
            return [*problems, f"round {rid} used a different task list"]
        if list(plan(corpus, history, r["beacon"]).items()) != list(r["tasks"].items()):
            problems.append(f"round {rid}: tasks do not follow from the beacon and the history")
        answers = []
        late = {a["commitment"] for a in r["answers"] if a["result"].get("undecided")}

        def redo(batch, rid=rid, late=late):
            out = judge([(a["task"], ledger.certificate(a["digest"])) for a in batch], checker(rid))
            for i, a in enumerate(batch):
                if a["commitment"] in late:
                    if out[i]["ok"]:
                        say(f"UNPAID round {rid}: a correct answer from {a['hotkey']} was refused because the check did not finish")
                    out[i] = {"ok": False, "undecided": True, "reason": "the validator did not finish this check"}
            return out

        for a in r["answers"]:
            a = {k: v for k, v in a.items() if k != "result"}
            sealed = score.commitment(a["hotkey"], rid, a["task"], a["verdict"], a["digest"])
            if sealed != a["commitment"] or not r["start"] <= a["block"] <= r["deadline"] or round_of(a["block"]) != rid:
                problems.append(f"round {rid}: answer from {a['hotkey']} does not match its commitment")
                continue
            answers.append(a)
        judge_round(r["tasks"], answers, standing_proofs(history), strikes(history, rid), r["beacon"], redo,
                    slow(history, rid))
        again = close(rid, r["beacon"], r["tasks"], answers, r["members"], history, corpus_root, worth)
        for key in ("settled", "paid", "burned", "alarms", "weights"):
            if json.loads(json.dumps(again[key])) != r[key]:
                problems.append(f"round {rid}: {key} should be {again[key]}, the file says {r[key]}")
        say(f"round {rid}: {len(answers)} answers, settled {len(again['settled'])}")
        history.append(r)
    return problems
