import json
import subprocess

import pytest
from cases import BROKEN, HOLDS, H

from apodikt import certificate, check_broken, check_holds
from apodikt.encode import compile_task, solc_path

SENDERS = ["0x" + f"{i:02x}" * 20 for i in range(0xB0, 0xB4)]


def trace_for(name, task, calls):
    if calls == "reenter":
        return reenter_trace(task)
    by_name = {e["name"]: e for e in task.abi if e["type"] == "function"}
    ctor = (1000).to_bytes(32, "big").hex() if name == "ctor" else ""
    return {
        "constructor_args": "0x" + ctor,
        "steps": [
            {"from": SENDERS[s], "data": check_broken.encode_call(by_name[f], a), "value": v, "wait": w}
            for f, a, s, v, w in calls
        ],
    }


def build(source, name):
    req = {"language": "Solidity", "sources": {"A.sol": {"content": source}},
           "settings": {"evmVersion": "cancun", "outputSelection": {"*": {"*": ["evm.bytecode.object"]}}}}
    out = json.loads(subprocess.run([solc_path(), "--standard-json"], input=json.dumps(req),
                                    capture_output=True, text=True).stdout)
    return "0x" + out["contracts"]["A.sol"][name]["evm"]["bytecode"]["object"]


def reenter_trace(task):
    helper = build(H + "interface T { function inc() external; } contract A { function f() external { T(msg.sender).inc(); } }", "A")
    go = next(e for e in task.abi if e.get("name") == "go")
    at = "0x" + "ee" * 20
    return {"steps": [{"from": SENDERS[0], "deploy": helper, "at": at},
                      {"from": SENDERS[0], "data": check_broken.encode_call(go, [at])}]}


def loop_invariants(task):
    out = []
    for q in task.queries:
        inv = {}
        for place, names in check_holds.needed(q).items():
            order = "<" if "body" in place else "<="
            inv[place] = f"(and (= s (* 2 i)) ({order} i n') (< n' 1000) (= error 0))" if "i" in names else "true"
        out.append(inv)
    return out


@pytest.mark.parametrize("name", HOLDS)
def test_holds(name):
    source, inv = HOLDS[name]
    task = compile_task(source)
    verdict = check_holds.check(task, inv or loop_invariants(task))
    assert verdict.ok, (verdict, [check_holds.needed(q) for q in task.queries])


@pytest.mark.parametrize("name", BROKEN)
def test_broken(name, monkeypatch):
    source, calls = BROKEN[name]
    monkeypatch.setattr(check_broken, "MAX_STEPS", 128)
    task = compile_task(source)
    result = check_broken.check(task, trace_for(name, task, calls))
    assert result.ok, result


@pytest.mark.parametrize("name", [n for n in HOLDS if n != "loop"])
def test_true_proof_is_rejected_on_the_broken_twin(name):
    task = compile_task(BROKEN[name][0])
    verdict = check_holds.check(task, HOLDS[name][1])
    assert not verdict.ok and "is false" in verdict.reason, verdict


@pytest.mark.parametrize("name", [n for n in BROKEN if n not in ("sale",)])
def test_break_is_rejected_on_the_safe_twin(name):
    task = compile_task(HOLDS[name][0])
    assert check_broken.check(task, trace_for(name, task, BROKEN[name][1])).reason.startswith(("every", "the target did not"))


def test_judge_in_child_process():
    task = compile_task(HOLDS["vault"][0])
    cert = {"task": task.task_id, "verdict": "HOLDS", "invariants": HOLDS["vault"][1]}
    assert certificate.judge_safely(task, cert)["ok"]
