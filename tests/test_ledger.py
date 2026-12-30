"""Round records: checking order, settlement, challenges and replay."""
import copy
import json

import pytest

from apodikt import certificate, ledger, params, score
from apodikt.params import CHALLENGE_SLOT, start

BEACON = "0x" + "11" * 32
CORPUS = sorted(f"{i:064x}" for i in range(12))


def cert(task, verdict="HOLDS", good=True, note=""):
    return {"task": task, "verdict": verdict, "good": good, "note": note}


def judge(book):
    """Stands in for the real judge, which has its own tests: `good` decides."""
    calls = []

    def run(batch):
        calls.extend(batch)
        return [{"ok": book.certificate(a["digest"])["good"], "reason": "-"} for a in batch]

    run.calls = calls
    return run


def answer(book, rid, hotkey, slot, c, block=1, registered=0):
    digest = book.keep(c)
    return {"hotkey": hotkey, "slot": slot, "block": start(rid) + block, "task": c["task"], "verdict": c["verdict"],
            "digest": digest, "size": len(certificate.canonical(c)), "registered": registered,
            "commitment": score.commitment(hotkey, rid, c["task"], c["verdict"], digest)}


def play(book, rid, make):
    history = book.rounds()
    tasks = ledger.plan(CORPUS, history, BEACON)
    answers = make(list(tasks))
    run = judge(book)
    ledger.judge_round(tasks, answers, ledger.standing_proofs(history), ledger.strikes(history, rid), BEACON, run,
                       ledger.slow(history, rid))
    members = {h: [i + 1, 0] for i, h in enumerate("abcdefgh")}
    record = ledger.close(rid, BEACON, tasks, answers, members, history, "root")
    book.save(record)
    return json.loads(json.dumps(record)), run  # as another machine would read it


def test_first_valid_answer_is_paid_and_later_ones_are_not_checked(tmp_path):
    book = ledger.Ledger(tmp_path)
    r, run = play(book, 5, lambda t: [
        answer(book, 5, "a", 0, cert(t[0], good=False), block=1),
        answer(book, 5, "b", 0, cert(t[0]), block=2),
        answer(book, 5, "c", 0, cert(t[0], note="copy"), block=3)])
    assert r["paid"] == {"b": score.UNIT}
    assert [a["hotkey"] for a in run.calls] == ["a", "b"]


def test_spam_is_checked_last_next_time(tmp_path):
    book = ledger.Ledger(tmp_path)
    play(book, 5, lambda t: [answer(book, 5, "a", 0, cert(t[0], good=False))])
    _, run = play(book, 6, lambda t: [
        answer(book, 6, "a", 1, cert(t[1], good=False), block=1), answer(book, 6, "b", 1, cert(t[1]), block=9)])
    assert [a["hotkey"] for a in run.calls] == ["b"]


def unfinished(book, rid, hotkey="a"):
    """A round in which the validator ran out of time on this hotkey's answer."""
    r, _ = play(book, rid, lambda t: [answer(book, rid, hotkey, 0, cert(t[0], good=False))])
    r["answers"][0]["result"] = {"ok": False, "undecided": True, "reason": "checker ran out of time"}
    book.save(r)


@pytest.mark.parametrize("fair", [True, False])
def test_an_unfinished_check_costs_a_place_only_under_the_old_rule(tmp_path, monkeypatch, fair):
    monkeypatch.setattr(params, "FAIR_QUEUE_FROM", 6 if fair else 7)
    book = ledger.Ledger(tmp_path)
    unfinished(book, 5)
    r, run = play(book, 6, lambda t: [
        answer(book, 6, "a", 1, cert(t[1]), block=1), answer(book, 6, "b", 1, cert(t[1], note="own"), block=9)])
    assert [a["hotkey"] for a in run.calls] == (["b", "a"] if fair else ["b"])  # the others never wait for it
    assert list(r["paid"]) == (["a"] if fair else ["b"])
    good = lambda batch, version: [{"ok": c["good"], "reason": "-"} for _, c in batch]  # noqa: E731
    assert ledger.replay(book, lambda rid: (CORPUS, "root"), good) == []
    monkeypatch.setattr(params, "FAIR_QUEUE_FROM", 7 if fair else 6)
    assert ledger.replay(book, lambda rid: (CORPUS, "root"), good)  # the start round matters, and replay notices


def test_a_slow_miner_is_not_checked_when_it_could_not_win(tmp_path, monkeypatch):
    monkeypatch.setattr(params, "FAIR_QUEUE_FROM", 0)
    book = ledger.Ledger(tmp_path)
    unfinished(book, 5)
    r, run = play(book, 6, lambda t: [
        answer(book, 6, "a", 1, cert(t[1]), block=9), answer(book, 6, "b", 1, cert(t[1], note="own"), block=1)])
    assert [a["hotkey"] for a in run.calls] == ["b"] and list(r["paid"]) == ["b"]


def test_a_refused_answer_still_costs_the_place_of_a_slow_miner(tmp_path, monkeypatch):
    monkeypatch.setattr(params, "FAIR_QUEUE_FROM", 0)
    book = ledger.Ledger(tmp_path)
    unfinished(book, 5)
    play(book, 6, lambda t: [answer(book, 6, "a", 1, cert(t[1], good=False))])
    r, run = play(book, 7, lambda t: [
        answer(book, 7, "a", 2, cert(t[2]), block=1), answer(book, 7, "b", 2, cert(t[2], note="own"), block=9)])
    assert [a["hotkey"] for a in run.calls] == ["b"] and list(r["paid"]) == ["b"]


def test_a_break_overturns_an_accepted_proof(tmp_path):
    book = ledger.Ledger(tmp_path)
    first, _ = play(book, 5, lambda t: [answer(book, 5, "a", 0, cert(t[0]))])
    task = next(iter(first["settled"]))
    second, _ = play(book, 6, lambda t: [answer(book, 6, "b", CHALLENGE_SLOT, cert(task, "BROKEN"))])
    assert second["alarms"] == [task]
    assert second["paid"]["b"] == score.PRICE_CAP
    assert task not in ledger.standing_proofs(book.rounds())


def test_challenge_slot_cannot_be_used_for_ordinary_answers(tmp_path):
    book = ledger.Ledger(tmp_path)
    r, run = play(book, 5, lambda t: [answer(book, 5, "a", CHALLENGE_SLOT, cert(t[0]))])
    assert not r["paid"] and not run.calls


def test_answer_for_a_task_outside_the_round_is_refused(tmp_path):
    book = ledger.Ledger(tmp_path)
    r, _ = play(book, 5, lambda t: [answer(book, 5, "a", 0, cert(next(x for x in CORPUS if x not in t)))])
    assert not r["paid"]


def test_replay_accepts_honest_records_and_finds_every_edit(tmp_path):
    book = ledger.Ledger(tmp_path)
    play(book, 5, lambda t: [answer(book, 5, "a", 0, cert(t[0])), answer(book, 5, "b", 1, cert(t[1], "BROKEN"))])
    good, _ = play(book, 6, lambda t: [answer(book, 6, "b", 0, cert(t[0]))])

    def replay():
        return ledger.replay(book, lambda rid: (CORPUS, "root"), lambda batch, version: [{"ok": c["good"], "reason": "-"} for _, c in batch])

    assert replay() == []
    edits = [
        lambda r: r["paid"].update(c=5), lambda r: r["weights"].update({"3": 9}), lambda r: r.update(burned=0),
        lambda r: r["tasks"].pop(next(iter(r["tasks"]))), lambda r: r["answers"][0].update(hotkey="c"),
        lambda r: r["answers"][0].update(block=r["deadline"] + 1), lambda r: r["answers"].clear(),
        lambda r: r.update(beacon="0x" + "22" * 32), lambda r: r["members"].update(b=[7, 0]),
    ]
    for edit in edits:
        bad = copy.deepcopy(good)
        edit(bad)
        book.save(bad)
        assert replay(), "an edited record went unnoticed"
    book.save(good)
    assert replay() == []


def test_a_correct_answer_refused_for_time_is_named_but_changes_nothing(tmp_path):
    book = ledger.Ledger(tmp_path)
    good, _ = play(book, 5, lambda t: [answer(book, 5, "a", 0, cert(t[0], good=False))])
    kept = book.keep(cert(good["answers"][0]["task"]))
    a = good["answers"][0]
    a.update(digest=kept, commitment=score.commitment("a", 5, a["task"], a["verdict"], kept),
             result={"ok": False, "undecided": True, "reason": "checker ran out of time"})
    book.save(good)
    said = []

    def replay():
        said.clear()
        return ledger.replay(book, lambda rid: (CORPUS, "root"),
                             lambda batch, version: [{"ok": c["good"], "reason": "-"} for _, c in batch], say=said.append)

    assert replay() == [] and any(s.startswith("UNPAID round 5") for s in said)
    a["result"] = {"ok": False, "reason": "a proof step is false"}  # any other excuse is still caught
    book.save(good)
    assert replay()


def test_a_longer_list_leaves_earlier_rounds_alone(tmp_path):
    book = ledger.Ledger(tmp_path)
    late = "f" * 64

    def task_list(rid):
        return (CORPUS, "root") if rid < 6 else ([*CORPUS, late], "longer")

    for rid in (5, 6):
        history = book.rounds()
        tasks = ledger.plan(task_list(rid)[0], history, BEACON)
        book.save(ledger.close(rid, BEACON, tasks, [], {"a": [1, 0]}, history, task_list(rid)[1]))
    assert ledger.replay(book, task_list, lambda batch, version: []) == []
    assert "different task list" in ledger.replay(book, lambda rid: (CORPUS, "root"), lambda batch, version: [])[0]


def test_weights_use_every_unit(tmp_path):
    book = ledger.Ledger(tmp_path)
    r, _ = play(book, 5, lambda t: [answer(book, 5, "a", 0, cert(t[0]))])
    assert sum(r["weights"].values()) == 65_535 and r["weights"]["0"] > 0
