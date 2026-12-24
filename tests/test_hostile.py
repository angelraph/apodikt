"""Forged and malformed certificates."""
import pytest
from cases import HOLDS, VAULT, H, c
from test_gate import SENDERS, build

from apodikt import check_broken, check_holds, formula
from apodikt.check_broken import encode_call
from apodikt.encode import Unsupported, compile_task

AT = "0x" + "ee" * 20


@pytest.fixture(scope="module")
def vault():
    return compile_task(HOLDS["vault"][0])


@pytest.mark.parametrize("text", [
    "true", "false", "(>= shares total)", "(= total shares) (check-sat)", "(>= total", "(forall ((x Int)) true)",
    "(assert false)", "nosuch", "(+ total 1)", "(and)", "(>= total bal)", "(" * 100 + ")" * 100, "x" * 30_000,
    "(let ((a 1)) true)", "(! true :pattern (total))", 5, None,
])
def test_bad_invariants_never_pass(vault, text):
    assert not check_holds.check(vault, [{"state": text}]).ok


def test_missing_or_extra_places(vault):
    for inv in ([{}], [], [{"state": "(>= total shares)", "other": "true"}], "x", [None]):
        assert not check_holds.check(vault, inv).ok


@pytest.mark.parametrize("trace", [
    None, {}, {"steps": "x"}, {"steps": [1]}, {"steps": [{"from": "0xzz", "data": "0x"}]},
    {"steps": [{"from": "0x" + "aa" * 20, "data": "0x"}]}, {"steps": [{"from": SENDERS[0], "value": -1}]},
    {"steps": [{"from": SENDERS[0], "wait": -5}]}, {"steps": [{"from": SENDERS[0]}] * 65},
    {"steps": [{"from": SENDERS[0], "value": True}]},
])
def test_bad_traces_never_pass(vault, trace):
    assert not check_broken.check(vault, trace).ok


def test_someone_elses_assert_does_not_count():
    """A helper that panics, called by the target or directly, proves nothing."""
    helper = build(H + "contract P { function f() external pure { assert(false); } }", "P")
    task = compile_task(c("uint x; function go(I t) external { t.f(); } function rule() external view { assert(x == 0); }",
                          extra="interface I { function f() external; }\n"))
    go = next(e for e in task.abi if e.get("name") == "go")
    steps = [{"from": SENDERS[0], "deploy": helper, "at": AT},
             {"from": SENDERS[0], "data": encode_call(go, [AT])},
             {"from": SENDERS[0], "to": AT, "data": "0x26121ff0"}]
    result = check_broken.check(task, {"steps": steps})
    assert not result.ok and result.reason.startswith("every")


def test_running_target_code_on_foreign_storage_does_not_count():
    src = c("uint x; function rule() external view { assert(x == 0); }")
    proxy = build(H + """contract D { uint x = 5; function f(address t) external {
        (bool ok, bytes memory r) = t.delegatecall(abi.encodeWithSignature("rule()")); ok; r; } }""", "D")
    f = {"name": "f", "inputs": [{"type": "address"}]}
    steps = [{"from": SENDERS[0], "deploy": proxy, "at": AT},
             {"from": SENDERS[0], "to": AT, "data": encode_call(f, ["0x" + "aa" * 20])}]
    result = check_broken.check(compile_task(src), {"steps": steps})
    assert not result.ok and result.reason.startswith("every")


@pytest.mark.parametrize("source", [
    c("function f() external pure { assembly { } assert(true); }"), c("uint x;"),
    H + "contract T { function f() external { assert(true) } }", "import 'x.sol'; " + c("function f() external pure { assert(true); }"),
])
def test_unsupported_contracts_are_refused(source):
    with pytest.raises(Unsupported):
        compile_task(source)


def test_formula_reader_limits():
    with pytest.raises(formula.BadFormula):
        formula.read("(a) (b)")
    assert compile_task(c(VAULT % "a")).task_id == compile_task(HOLDS["vault"][0]).task_id
