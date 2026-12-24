"""Regression tests for a real unsoundness we hit in the compiler's model."""
import json
import subprocess

from cases import H

from apodikt import baseline, certificate, encode, reality
from apodikt.encode import compile_task

SOURCE = H + """contract Task { uint assets; uint supply;
 function deposit(uint a) external { require(a > 0 && a < 1e24 && assets < 1e24 && supply < 1e24);
  uint s = supply == 0 ? a : (a * supply + assets - 1) / assets; require(s > 0); assets += a; supply += s; }
 function rule() external view { assert(assets == 0); } }"""
FALSE_PROOF = [{"state": "(and (= assets 0) (= supply 0))"}]


def test_the_rule_is_really_false():
    assert baseline.fuzz(compile_task(SOURCE), runs=10)


def test_exact_division_encoding_refuses_the_false_proof():
    task = compile_task(SOURCE)
    cert = {"task": task.task_id, "verdict": "HOLDS", "invariants": FALSE_PROOF}
    assert not certificate.judge(task, cert)["ok"]


def test_default_encoding_accepts_it_and_reality_check_catches_it(monkeypatch):
    real = subprocess.run

    def with_default_division(cmd, **kw):
        if "--standard-json" in cmd:
            req = json.loads(kw["input"])
            req["settings"]["modelChecker"]["divModNoSlacks"] = False
            kw["input"] = json.dumps(req)
        return real(cmd, **kw)

    monkeypatch.setattr(encode.subprocess, "run", with_default_division)
    task = compile_task(SOURCE)
    assert baseline.spacer(task) == "HOLDS"  # the compiler's model is wrong here
    cert = {"task": task.task_id, "verdict": "HOLDS", "invariants": FALSE_PROOF}
    verdict = certificate.judge(task, cert)
    assert not verdict["ok"] and verdict.get("model_gap"), verdict


def test_reality_check_reads_packed_and_mapped_storage():
    src = H + """contract Task { uint8 a; bool b; address o; mapping(address => uint) m; constructor() { o = msg.sender; }
     function f() external { a = 7; b = true; m[msg.sender] = 3; } function rule() external view { assert(a <= 7); } }"""
    task = compile_task(src)
    good = "(and (or (= a 7) (= a 0)) (= o %d) (<= (at m o) 3))" % int("d0" * 20, 16)
    assert reality.contradiction(task, [{"state": good}]) is None
    assert reality.contradiction(task, [{"state": "(not b)"}])
    assert reality.contradiction(task, [{"state": "(= (at m %d) 0)" % int("b0" * 20, 16)}])
