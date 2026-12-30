"""An upgrade of the checker must leave every earlier round as it was."""
from test_ledger import CORPUS, answer, cert, play

from apodikt import ledger, params


def test_each_round_is_replayed_with_the_checker_of_its_time(tmp_path, monkeypatch):
    monkeypatch.setattr(params, "CHECKER_2_FROM", 6)
    book, asked = ledger.Ledger(tmp_path), []
    for rid in (5, 6):
        play(book, rid, lambda t, rid=rid: [answer(book, rid, "a", 0, cert(t[0]))])

    def judge(batch, version):
        asked.append(version)
        return [{"ok": c["good"], "reason": "-"} for _, c in batch]

    assert ledger.replay(book, lambda rid: (CORPUS, "root"), judge) == []
    assert asked == [1, 2]
