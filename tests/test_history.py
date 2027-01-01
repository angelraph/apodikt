"""A miner reads the public rounds once, and can tell what became of its answers."""
import json
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import pytest

from apodikt import history

ME, OTHER = "5" + "A" * 47, "5" + "B" * 47


@pytest.fixture
def site(tmp_path):
    asked = []

    class Handler(SimpleHTTPRequestHandler):
        def do_GET(self):
            asked.append(self.path)
            super().do_GET()

        def log_message(self, *args):
            pass

    rounds = tmp_path / "web" / "rounds"
    rounds.mkdir(parents=True)
    for n in (9, 10, 11):
        (rounds / f"{n}.json").write_text(json.dumps({"round": n, "answers": []}))
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, directory=str(tmp_path / "web")))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}", rounds, asked
    server.shutdown()
    server.server_close()


def test_old_rounds_are_downloaded_once(site, tmp_path):
    url, rounds, asked = site
    assert [r["round"] for r in history.published(url, tmp_path / "kept")] == [9, 10, 11]
    asked.clear()
    (rounds / "12.json").write_text(json.dumps({"round": 12, "answers": []}))
    assert [r["round"] for r in history.published(url, tmp_path / "kept")] == [9, 10, 11, 12]
    assert sorted(asked) == ["/rounds/", "/rounds/12.json"]


def test_a_damaged_copy_is_downloaded_again(site, tmp_path):
    url, _, _ = site
    history.published(url, tmp_path / "kept")
    copy = next((tmp_path / "kept").glob("*/10.json"))
    copy.write_text('{"round": 1')
    assert [r["round"] for r in history.published(url, tmp_path / "kept")] == [9, 10, 11]
    assert json.loads(copy.read_text())["round"] == 10


def test_half_a_round_is_an_error_and_is_not_kept(site, tmp_path):
    url, rounds, _ = site
    (rounds / "11.json").write_text('{"round": 11, "ans')
    with pytest.raises(OSError):
        history.published(url, tmp_path / "kept")
    assert not list((tmp_path / "kept").glob("*/11.json"))


def test_an_unreachable_validator_is_an_ordinary_error():
    with pytest.raises(OSError):
        history.published("http://127.0.0.1:9")


def answer(hotkey, slot, ok, reason="fine"):
    return {"hotkey": hotkey, "slot": slot, "result": {"ok": ok, "reason": reason}}


def test_the_outcome_is_told_in_plain_words():
    record = {"answers": [answer(ME, 2, True), answer(ME, 0, False, "missing invariant"), answer(OTHER, 2, True)], "paid": {ME: 5}}
    assert history.outcome(record, ME) == ["slot 0: not accepted, missing invariant", "slot 2: correct", "you were paid for this round"]
    record["paid"] = {OTHER: 5}
    assert "another miner was first" in history.outcome(record, ME)[-1]
    assert history.outcome(record, "5" + "C" * 47) == []


def test_practice_uses_the_newest_settled_rules():
    rounds = [{"settled": {"a": "HOLDS"}}, {"settled": {}}, {"settled": {"b": "BROKEN", "c": "HOLDS"}}]
    assert history.settled(rounds, 2) == [("b", "BROKEN"), ("c", "HOLDS")]
    assert history.settled(rounds, 9)[-1] == ("a", "HOLDS")
