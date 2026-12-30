"""Features that real published contracts need: per-account rules, struct
fields, loops, untrusted calls, and shared code used more than once."""
import pytest

from apodikt import check_broken, check_holds, reality, solver
from apodikt.encode import Unsupported, compile_task, with_rule

BOOK = """pragma solidity ^0.8.0;
contract Book {
    struct Entry { uint256 id; address owner; }
    mapping(uint256 => Entry) entries;
    uint256 total;
    mapping(address => uint256) paid;
    function add(uint256 id) external { entries[id] = Entry(id, msg.sender); }
    function pay(uint256 v) external { paid[msg.sender] += v; total += v; }
}"""


def test_rule_with_a_parameter_and_struct_field():
    task = compile_task(with_rule(BOOK, "Book", "entries[a].id == 0 || entries[a].id == a", "uint256 a"), "Book")
    proof = solver.prove(task)
    assert proof and check_holds.check(task, proof).ok
    assert reality.contradiction(task, proof) is None


def test_false_per_account_fact_is_refused_and_seen_in_the_evm():
    task = compile_task(with_rule(BOOK, "Book", "paid[a] == 0", "address a"), "Book")
    claim = [{"state": "(forall k (= (at paid k) 0))"}]
    assert not check_holds.check(task, claim).ok
    assert reality.contradiction(task, claim)


HELPER = """pragma solidity ^0.8.0;
contract Twice {
    uint256 x;
    function bump(uint256 by) internal { if (by > 5) x += 2; else x += 1; }
    function go(uint256 a, uint256 b) external { require(x == 0); bump(a); bump(b); }
}"""


@pytest.mark.parametrize(("limit", "true"), [(4, True), (3, False), (2, False)])
def test_a_helper_called_twice_counts_twice(limit, true):
    """Sharing one copy of `bump` between both calls would wrongly prove x <= 2 or 3."""
    task = compile_task(with_rule(HELPER, "Twice", f"x <= {limit}"), "Twice")
    assert check_holds.check(task, [{"state": f"(and (<= 0 x) (<= x {limit}))"}]).ok is true


CALLS = """pragma solidity ^0.8.0;
interface Token { function send(address to) external; }
contract Vault {
    bool open; uint256 deadline; Token token;
    constructor(Token t) { token = t; }
    function start(uint64 t) external { require(!open && t > 0); BODY }
}"""


@pytest.mark.parametrize(("body", "safe"), [
    ("open = true; deadline = t; token.send(msg.sender);", True),
    ("open = true; token.send(msg.sender); deadline = t;", False),
])
def test_untrusted_calls(body, safe):
    task = compile_task(with_rule(CALLS.replace("BODY", body), "Vault", "!open || deadline > 0"), "Vault")
    assert (solver.prove(task) is not None) is safe


def test_loops():
    source = """pragma solidity ^0.8.0; contract L { uint256 n; uint256 cap = 9; mapping(address => bool) ok;
      function add(address[] memory who) external { for (uint256 i = 0; i < who.length; i++) { ok[who[i]] = true; } }
      function up() external { if (n < cap) n++; } }"""
    task = compile_task(with_rule(source, "L", "n <= cap"), "L")
    assert solver.prove(task)


def test_rule_is_added_without_touching_the_source():
    source = 'contract A { string s = "}"; /* } */ uint x; }\ncontract B { }'
    out = with_rule(source, "A", "x == 0")
    assert out.replace("\n    function apodiktRule() external view { assert(x == 0); }\n", "") == source


@pytest.mark.parametrize(("rule", "params"), [("x == 0); selfdestruct(p", ""), ("true", "uint a) public { } function z("), ("a; b", "")])
def test_rule_text_cannot_add_code(rule, params):
    with pytest.raises(Unsupported):
        task = compile_task(with_rule("pragma solidity ^0.8.0; contract A { uint x; }", "A", rule, params), "A")
        assert not check_broken.check(task, {"steps": []}).ok


@pytest.mark.parametrize("ctor", ["", "constructor(P memory p) { a = p.a; require(a > 0); }"])
def test_a_struct_in_a_call_does_not_stop_the_miner(ctor):
    code = "pragma solidity ^0.8.0; contract C { struct P { uint256 a; } uint256 public a = 1; %s " \
           "function set(P memory p) external { require(p.a > 0); a = p.a; } }"
    task = compile_task(with_rule(code % ctor, "C", "a > 0"), "C")
    assert solver.solve(task, seconds=40)["verdict"] == "HOLDS"
