"""The search must only offer rules that somebody could settle."""
import io
import json

import pytest

from apodikt.encode import compile_task, with_rule
from corpus import find, pick

SALE = """pragma solidity ^0.8.0;
contract Sale {
    uint256 public sold; uint256 public maxSupply = 50; address owner = msg.sender; %s
    constructor(address x) { %s }
    function buy(uint256 n) external { require(sold + n <= maxSupply); sold += n; }
    function grow() external { maxSupply += 1; }
}"""


def test_rules_come_from_the_names():
    source = SALE % ("mapping(address => uint256) balance;", "")
    task = compile_task(with_rule(source, "Sale", "block.number >= 0"), "Sale")
    rules = [r for _, r, _ in find.propose(source, task.storage)]
    assert "sold <= maxSupply" in rules and "owner != address(0)" in rules
    assert "maxSupply <= sold" not in rules


def test_only_like_is_compared_with_like():
    assert find.at_most("tokensSold", "maxTokens") and find.at_most("startDate", "endDate")
    assert find.at_most("rewardClaimed", "totalReward")
    assert not find.at_most("totalWithdrawn", "totalUsers") and not find.at_most("totalClaimed", "totalStaked")


def test_contracts_that_cannot_run_alone_are_skipped():
    alone = SALE % ("", "")
    needs = SALE % ("uint256 y;", "y = I(x).f();")
    needs = needs.replace("contract Sale", "interface I { function f() external returns (uint256); }\ncontract Sale")
    assert find.runs(compile_task(with_rule(alone, "Sale", "sold <= maxSupply"), "Sale"))
    assert not find.runs(compile_task(with_rule(needs, "Sale", "sold <= maxSupply"), "Sale"))


def test_near_copies_are_dropped():
    def row(n, **more):
        return {"id": f"{n:064x}", "address": f"0x{n:040x}", "contract": f"C{n}", "rule": f"x{n} <= cap", "shape": str(n), "free_tool": None, **more}

    assert len(pick.choose([row(1), row(2), row(3, free_tool="spacer"), row(4, skipped="no")], {})) == 2
    assert len(pick.choose([row(n, rule="sold <= cap") for n in range(30)], {})) == pick.SAME_RULE
    listed = {"address": f"0x{1:040x}", "contract": "Other", "rule": "a <= b"}
    assert len(pick.choose([row(1), row(2)], {"k": listed})) == 1
    copied = {"address": "0x9", "contract": "c1", "rule": "x_1 <= cap"}  # the same rule from another address
    assert [r["contract"] for r in pick.choose([row(1), row(2)], {"k": copied})] == ["C2"]


def test_a_dropped_connection_is_tried_again(monkeypatch):
    calls = []

    def answer(ask, timeout):
        calls.append(1)
        if len(calls) < 3:
            raise ConnectionResetError
        return io.BytesIO(json.dumps([{"id": i, "result": "0x1" if i == 0 else "0x0"} for i in range(6)]).encode())

    monkeypatch.setattr(pick.urllib.request, "urlopen", answer)
    monkeypatch.setattr(pick.time, "sleep", lambda s: None)
    assert pick.holding(["0x" + "1" * 40]) == {"0x" + "1" * 40: ["ETH"]}

    monkeypatch.setattr(pick.urllib.request, "urlopen", lambda ask, timeout: (_ for _ in ()).throw(ConnectionResetError()))
    with pytest.raises(OSError):
        pick.holding(["0x" + "1" * 40])


def test_money_rules_are_proposed_first():
    source = SALE % ("mapping(address => uint256) balances; uint256 totalSupply; mapping(address => uint256) stakedBy; uint256 totalStaked;", "")
    task = compile_task(with_rule(source, "Sale", "block.number >= 0"), "Sale")
    rules = [r for _, r, _ in find.propose(source, task.storage)]
    assert rules[:2] == ["total(balances) == totalSupply", "total(stakedBy) == totalStaked"]
    assert find.supply_of("balances", ["price"]) is None and find.supply_of("allowance", ["totalSupply"]) is None


def test_tokens_that_still_trade_are_left_out(monkeypatch):
    live, dead, none = ("0x" + c * 40 for c in "abc")

    def ask(calls):
        out = []
        for _, (call, _) in calls:
            pool = next((c for c in "ab" if c * 40 in call["data"]), None)
            if call["data"].startswith("0x70a08231"):
                out.append(hex(10**18 if "a" * 39 in call["data"] else 5))
            else:
                out.append("0x" + (pool * 40 if pool else "").rjust(64, "0"))
        return out

    monkeypatch.setattr(pick, "_ask", ask)
    assert pick.trading([live, dead, none]) == {live}
