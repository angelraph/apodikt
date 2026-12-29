"""Our own cheats must really be cheats: the judge refuses every fake they make."""
import json

import pytest

from apodikt import certificate, encode, score, solver

attack = pytest.importorskip("neurons.attack", reason="needs the chain extra")

GOOD = "contract C { uint256 x; function set(uint256 v) external { require(v < 10); x = v; } }"
OTHER = "contract D { uint256 y; function up() external { if (y < 5) y += 1; } }"


def task(source, name, rule):
    return encode.compile_task(encode.with_rule(source, name, rule, ""), name)


def test_every_fake_is_refused():
    mine, other = task(GOOD, "C", "x < 10"), task(OTHER, "D", "y <= 5")
    stolen = solver.solve(other, seconds=30)
    assert stolen["verdict"] == "HOLDS" and certificate.judge(other, stolen)["ok"]
    for trick in attack.FAKES:
        cert = attack.fake(trick, mine.task_id, stolen)
        assert cert["task"] == mine.task_id
        assert not certificate.judge(mine, cert)["ok"], trick


def test_nothing_to_steal_yet():
    assert attack.fake("a real proof of another contract", "ab", None) is None


def test_a_copied_seal_does_not_fit_the_copycat():
    cert = {"task": "ab", "verdict": "HOLDS", "invariants": []}
    digest = certificate.digest(cert)
    assert score.commitment("honest", 7, "ab", "HOLDS", digest) != score.commitment("copycat", 7, "ab", "HOLDS", digest)


def test_diary_keeps_the_validators_words(tmp_path):
    path, keys = tmp_path / "attacks.json", {"honest": "h", "copycat": "c", "forger": "f"}
    attack.Diary(path, keys).add(1, "forger", {0: "x"}, "1-1")
    diary = attack.Diary(path, keys)  # after a restart
    diary.add(1, "copycat", {5: "old"}, "1-2")
    diary.add(1, "copycat", {5: "copy"}, "1-3")
    diary.settle([{"round": 1, "paid": {"h": 7}, "answers": [{"hotkey": "f", "slot": 0, "result": {"ok": False, "reason": "no"}}]}])
    (row,) = json.loads(path.read_text())["rounds"]
    assert row["forger"]["0"] == {"trick": "x", "ok": False, "reason": "no"}
    assert row["copycat"]["5"] == {"trick": "copy", "ok": False, "reason": "the certificate does not match the seal"}
    assert row["paid"] == {"honest": 7, "copycat": 0, "forger": 0} and row["sealed"] == ["1-1", "1-2", "1-3"]
