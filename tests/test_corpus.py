"""The task list may grow, but never for rounds already played."""
import json
from pathlib import Path

import corpus

ROUNDS = sorted((Path(__file__).parents[1] / "evidence/testnet-790/rounds").glob("*.json"))


def test_published_rounds_keep_their_list():
    assert ROUNDS
    for path in ROUNDS:
        record = json.loads(path.read_text())
        ids, root = corpus.at(record["round"])
        assert root == record["corpus"] and set(record["tasks"]) <= set(ids)


def test_later_tasks_open_in_their_round(monkeypatch):
    rows = {"a": {"id": "a"}, "b": {"id": "b", "from": 10}}
    monkeypatch.setattr(corpus, "entries", lambda: rows)
    corpus.at.cache_clear()
    try:
        assert corpus.at(9)[0] == ("a",) and corpus.at(10)[0] == ("a", "b")
        assert corpus.at(9)[1] != corpus.at(10)[1]
    finally:
        corpus.at.cache_clear()
