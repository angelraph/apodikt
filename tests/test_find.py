"""The search must only offer rules that somebody could settle."""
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
    assert len(pick.choose([row(1), row(2)], {"k": {"address": f"0x{1:040x}"}})) == 1
