"""The front desk, with a stand-in for the chain lookup and everything else real."""
import json
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from neurons import desk as d
from neurons.worker import solve

BUGS = Path(__file__).parents[1] / "examples/bugs"
RULE = "total(balances) == totalSupply"
ME = "5" + "A" * 47


@pytest.fixture
def desk(tmp_path):
    seals = {}
    it = d.Desk(tmp_path, lambda hotkey, slot, since: seals.get((hotkey, slot)))
    it.head, it.seals = 1000, seals
    return it


def hand_in(desk, name, visitor="v"):
    body = {"source": (BUGS / f"{name}.sol").read_text(), "contract": "IToken", "rule": RULE, "statement": "No free tokens."}
    return desk.add(body, visitor)["id"]


def test_break_then_fix(desk):
    for name, verdict in (("bzx-broken", "BROKEN"), ("bzx-fixed", "HOLDS")):
        n = hand_in(desk, name)
        job = next(j for j in desk.open()["jobs"] if j["id"] == n)
        cert = solve(job)
        with pytest.raises(d.Refused, match="seal"):
            desk.answer(n, {"hotkey": ME, "certificate": cert})
        desk.seals[ME, d.slot_of(n)] = (d.seal_of(ME, n, cert), 1005)
        assert desk.answer(n, {"hotkey": ME, "certificate": cert})["ok"]
        done = desk.one(n)
        assert (done["state"], done["verdict"], done["sealed"]) == ("done", verdict, 1005)
        assert ("calls" in done) == (verdict == "BROKEN")
        if verdict == "BROKEN":  # the balances now add up to more than was ever made
            whole, supply = (int(x["value"]) for x in done["after"])
            assert whole > supply > 0
        assert d.Desk(desk.folder, None).jobs[n]["verdict"] == verdict  # survives a restart
        with pytest.raises(d.Refused, match="closed"):
            desk.answer(n, {"hotkey": ME, "certificate": cert})


def test_a_forged_answer_is_refused_and_the_job_stays_open(desk):
    n = hand_in(desk, "bzx-broken")
    cert = {"task": desk.jobs[n]["task"], "verdict": "HOLDS", "invariants": [{"state": "true"}]}
    desk.seals[ME, d.slot_of(n)] = (d.seal_of(ME, n, cert), 1005)
    for _ in range(d.STRIKES):
        assert not desk.answer(n, {"hotkey": ME, "certificate": cert})["ok"]
    with pytest.raises(d.Refused, match="too many"):
        desk.answer(n, {"hotkey": ME, "certificate": cert})
    assert desk.one(n)["state"] == "open"


def test_rules_are_suggested(desk):
    found = desk.read({"source": (BUGS / "bzx-broken.sol").read_text()})["contracts"]
    assert found[0]["name"] == "IToken" and found[0]["rules"][0]["rule"] == RULE


@pytest.mark.parametrize("source, says", [
    ("", "Paste"), ("hello", "contract"), ("contract A {", "braces"), ("contract A { uint x = y; }", "compile"), ("x" * 70_000, "large"),
    ('import "/etc/passwd"; contract A {}', "imports"), ("contract A { function f() external { assembly {} } }", "assembly"),
    ("pragma solidity ^0.4.0; contract A { uint x; }", "older"),
])
def test_odd_input_gets_a_clear_answer(desk, source, says):
    with pytest.raises(d.Refused, match=says):
        desk.read({"source": source})


def test_limits(desk, monkeypatch):
    monkeypatch.setattr(desk, "_busy", lambda *a: {"task": "t"})
    for _ in range(d.WAITING):
        hand_in(desk, "bzx-broken")
    with pytest.raises(d.Refused, match="queue"):
        hand_in(desk, "bzx-broken")
    for job in desk.jobs.values():
        job["created"] = 0
    assert desk.open()["jobs"] == [] and desk.one(1)["state"] == "undecided"
    for _ in range(d.PER_VISITOR - d.WAITING):
        hand_in(desk, "bzx-broken")
    with pytest.raises(d.Refused, match="lot of jobs"):
        hand_in(desk, "bzx-broken")
    hand_in(desk, "bzx-broken", "somebody else")


def test_over_http(desk):
    server = d.serve(desk, 0)
    url = f"http://127.0.0.1:{server.server_address[1]}"

    def post(path, raw):
        try:
            with urllib.request.urlopen(urllib.request.Request(url + path, raw), timeout=60) as r:
                return r.status, json.load(r)
        except urllib.error.HTTPError as err:
            return err.code, json.load(err)

    assert post("/read", b"[]")[0] == 400 and post("/read", b"{}")[0] == 422 and post("/x", b"{}")[0] == 404
    assert post("/read", b"x" * (d.BODY + 1))[0] == 413
    assert post("/9/answer", b"{}")[0] == 422
    with urllib.request.urlopen(url + "/", timeout=5) as r:
        assert json.load(r)["count"] == 0
    server.shutdown()
