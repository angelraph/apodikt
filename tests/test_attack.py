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


def test_diary_survives_a_restart(tmp_path):
    path = tmp_path / "attacks.json"
    attack.Diary(path).add(round=1, who="forger", tried={0: "x"}, sealed="1-1")
    attack.Diary(path).add(round=2, who="copycat", tried={5: "y"}, sealed="2-1")
    assert [r["round"] for r in json.loads(path.read_text())] == [1, 2]
