"""Facts about real transactions that the checker adds to the compiler's model."""
import pytest

from apodikt import check_holds
from apodikt.encode import compile_task


def judge(body, invariant):
    task = compile_task("contract C { uint256 o; bool s; " + body + " }", "C")
    return check_holds.check(task, [{"state": invariant}]).ok


@pytest.mark.parametrize("what", ["uint256(uint160(msg.sender))", "uint256(uint160(tx.origin))", "block.number", "block.timestamp"])
def test_never_zero(what):
    rule = "function f() external { o = " + what + "; s = true; } function r() external view { assert(!s || o > 0); }"
    assert judge(rule, "(or (not s) (> o 0))")


@pytest.mark.parametrize("what", ["uint256(uint160(msg.sender))", "block.number", "block.timestamp", "msg.value", "n"])
def test_nothing_more_is_assumed(what):
    """Any other value, zero for what can be zero, must still be possible."""
    least = 0 if what in ("msg.value", "n") else 1
    rule = "function f(uint256 n) external payable { o = " + what + "; s = true; }" \
           f" function r() external view {{ assert(!s || o != {least}); }}"
    assert not judge(rule, f"(or (not s) (not (= o {least})))")


def test_a_stored_address_may_be_zero():
    rule = "function f(address a) external { o = uint160(a); s = true; } function r() external view { assert(!s || o > 0); }"
    assert not judge(rule, "(or (not s) (> o 0))")


def test_impossible_steps_are_not_created():
    """The added facts must not contradict the model, or anything could be proved."""
    rule = "function f() external { require(msg.sender == tx.origin); s = true; } function r() external view { assert(!s); }"
    assert not judge(rule, "(not s)")
    assert not judge(rule, "true")
