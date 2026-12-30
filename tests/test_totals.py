"""A running total must see every write to the mapping, or refuse the contract."""
import pytest

from apodikt import certificate, check_holds, formula, reality, solver, totals
from apodikt.check_broken import DEPLOYER, TARGET, Machine, encode_call
from apodikt.encode import Unsupported, compile_task, with_rule

RULE = "total(balances) == supply"
HEAD = """pragma solidity ^0.8.0;
library SafeMath { function add(uint256 a, uint256 b) internal pure returns (uint256) { return a + b; } }
contract Token {
    using SafeMath for uint256;
    mapping(address => uint256) public balances;
    mapping(address => uint256) other;
    uint256 public supply; address owner = msg.sender; uint256 n;
    constructor() { balances[msg.sender] = 1000; supply = 1000; }
    function mint(uint256 v) external { require(msg.sender == owner); supply += v; balances[msg.sender] += v; }
"""
GOOD = "function transfer(address to, uint256 v) external { balances[msg.sender] -= v; balances[to] += v; }"
# The mistake behind the bZx loss: both balances are read before either is written.
SELF = """function transfer(address to, uint256 v) external {
    uint256 a = balances[msg.sender]; uint256 b = balances[to]; require(a >= v);
    balances[msg.sender] = a - v; balances[to] = b + v; }"""
# The mistake behind the BeautyChain loss: the amount wraps to zero, the credits do not.
BATCH = """function batch(address x, address y, uint256 v) external { unchecked {
    uint256 amount = 2 * v; require(x != y && v > 0 && balances[msg.sender] >= amount);
    balances[msg.sender] -= amount; balances[x] += v; balances[y] += v; } }"""


def token(body: str):
    return compile_task(with_rule(HEAD + body + "\n}", "Token", RULE), "Token")


def settle(body: str):
    task = token(body)
    cert = solver.solve(task, seconds=60)
    assert cert, "no answer"
    assert certificate.judge_safely(task, cert)["ok"]
    return cert["verdict"]


def test_a_correct_token_is_proven():
    assert settle(GOOD) == "HOLDS"


# How most tokens in use today are written: the credit is not checked, because it cannot overflow.
UNCHECKED = """function transfer(address to, uint256 v) external { uint256 a = balances[msg.sender]; require(a >= v);
    unchecked { balances[msg.sender] = a - v; balances[to] += v%s; } }"""


def test_a_token_that_skips_the_overflow_check_is_proven():
    assert settle(UNCHECKED % "") == "HOLDS"


@pytest.mark.parametrize("body", [SELF, BATCH, UNCHECKED % " + 1", UNCHECKED % " * 2"])
def test_known_facts_about_totals_never_prove_a_broken_token(body):
    task = token(body)
    rule = f"(and {' '.join([*solver.rules(task.source), *totals.facts(task.source)])})"
    assert not check_holds.check(task, [{"state": rule}]).ok
    assert not check_holds.check(task, [{"state": "true"}]).ok


@pytest.mark.parametrize("body", [GOOD, SELF, BATCH, UNCHECKED % " + 1"])
def test_known_facts_about_totals_are_true_on_a_real_machine(body):
    task, seen = token(body), []
    names, facts = totals.always(task.source)
    assert names == {"balances", totals.SUM, totals.HIGH} and len(facts) == 2

    def look(vm):
        store = reality.Storage(task, vm)
        for fact in facts:
            try:
                assert reality.evaluate(formula.read(fact), store.get) is not False
            except reality.Unknown:
                seen.append(fact)  # no key was found that breaks it

    reality.explore(task, "known", look, runs=8)
    assert len(seen) > (50 if body == GOOD else 0)  # a broken token stops the run early


def test_paying_yourself_twice_is_found():
    assert settle(SELF) == "BROKEN"


def test_a_total_that_wraps_around_is_still_seen():
    task = token(BATCH)
    vm, call = Machine(), {e["name"]: e for e in task.abi if e["type"] == "function"}
    assert not vm.run(DEPLOYER, TARGET, bytes.fromhex(task.bytecode), 0, True).is_error
    half = ["0x" + "11" * 20, "0x" + "22" * 20, 2**255]
    assert not vm.run(DEPLOYER, TARGET, bytes.fromhex(encode_call(call["batch"], half)[2:]), 0).is_error
    store = reality.Storage(task, vm)
    assert store.get(totals.SUM) == store.get("supply") and store.get(totals.HIGH) == 1
    assert vm.run(DEPLOYER, TARGET, bytes.fromhex(encode_call(call["apodiktRule"], [])[2:]), 0).is_error
    assert not solver.prove(task, seconds=20)


@pytest.mark.parametrize("body", [
    "function f(address a) external { delete balances[a]; }",
    "function f(address a) external { balances[a]++; }",
    "function f(address a) external { if (n > 1) balances[a] = 5; else balances[a] = 6; }",
    "function f(address a) external { unchecked { balances[a] -= 7; } }",
    "function f(address a) external { for (uint256 i; i < 3; i++) balances[a] += i; }",
    "function f(address a) external { balances[a] = balances[a].add(balances[owner]); }",
    "function f() external { balances[address(uint160(balances[owner]))] = 9; }",
    "modifier m(address a) { balances[a] = 3; _; } function f(address a) external m(a) { n = 1; }",
])
def test_every_plain_write_is_counted(body):
    """Run it for real and compare the running total with the true one."""
    task = token(body)
    who = [DEPLOYER, b"\x11" * 20, b"\x22" * 20, (1000).to_bytes(20, "big"), (9).to_bytes(20, "big")]
    call = {e["name"]: e for e in task.abi if e["type"] == "function"}
    vm = Machine()
    vm.run(DEPLOYER, TARGET, bytes.fromhex(task.bytecode), 0, True)
    done = 0
    for a in (who[1], who[2], who[0], who[1], who[0]):
        args = ["0x" + a.hex()] if call["f"]["inputs"] else []
        done += not vm.run(DEPLOYER, TARGET, bytes.fromhex(encode_call(call["f"], args)[2:]), 0).is_error
        store = reality.Storage(task, vm)
        true = sum(store.get("balances").at(int.from_bytes(w, "big")) for w in who)
        assert store.get(totals.HIGH) * 2**256 + store.get(totals.SUM) == true
    assert done


def test_a_key_that_changes_when_asked_twice_is_still_counted():
    """Each call writes 9 under a key that depends on the gas left."""
    task = token("function f() external { balances[address(uint160(gasleft()))] = 9; }")
    call = {e["name"]: e for e in task.abi if e["type"] == "function"}
    vm = Machine()
    vm.run(DEPLOYER, TARGET, bytes.fromhex(task.bytecode), 0, True)
    assert not vm.run(DEPLOYER, TARGET, bytes.fromhex(encode_call(call["f"], [])[2:]), 0).is_error
    store = reality.Storage(task, vm)
    assert store.get(totals.SUM) == 1009 and store.get(totals.HIGH) == 0


@pytest.mark.parametrize("body", [
    "function f(address a) external { n = balances[a] = 5; }",
    "function f(address a) external { (balances[a]) = 5; }",
    "function f(address a) external { n = balances[a]++; }",
    "function f(address a) external { (balances[a], n) = (1, 2); }",
    "function f(address a) external { for (uint256 i; i < 3; balances[a]++) i++; }",
    "function g() internal returns (uint256) { balances[owner] = 1; return 2; } function f() external { balances[owner] = g(); }",
    "function f() external { balances[address(uint160(n++))] = 1; }",
    "function g(mapping(address => uint256) storage m) internal { m[owner] = 1; } function f() external { g(balances); }",
    "function f() external { mapping(address => uint256) storage m = n > 1 ? balances : other; m[owner] = 1; }",
    "function f(address a) external { a.delegatecall(''); }",
    "function f() external { assembly { sstore(0, 1) } }",
    "uint256 apodiktSum;",
])
def test_a_write_that_cannot_be_followed_is_refused(body):
    with pytest.raises(Unsupported):
        token(body)


def test_inherited_balances_are_followed():
    source = """pragma solidity ^0.8.0;
contract Base { mapping(address => uint256) internal balances; uint256 internal supply;
    function _give(address a, uint256 v) internal { balances[a] += v; supply += v; } }
contract Token is Base { function gift(address a) external { _give(a, 1); } function leak(address a) external { balances[a] += 1; } }"""
    task = compile_task(with_rule(source, "Token", RULE), "Token")
    assert solver.solve(task, seconds=45)["verdict"] == "BROKEN"
    fixed = source.replace("function leak(address a) external { balances[a] += 1; }", "")
    assert solver.solve(compile_task(with_rule(fixed, "Token", RULE), "Token"), seconds=45)["verdict"] == "HOLDS"


def test_only_simple_total_rules_are_read():
    assert totals.expand("total(b) <= cap") == "apodiktHigh == 0 && apodiktSum <= cap"
    for rule in ("total(b) == total(c)", "supply == total(b)", "total(b) == x || true", "!(total(b) == x)", "total(b) >= x"):
        with pytest.raises(Unsupported):
            totals.expand(rule)


def test_the_tag_of_the_github_check_is_allowed_but_the_name_is_not():
    code = "contract C { mapping(address => uint256) b; uint256 t; function f() external { b[msg.sender] += 1; t += 1; } %s }"
    for extra, fine in (("/// @custom:apodikt total(b) == t\n uint256 x;", True), ("uint256 apodiktSum;", False),
                        ('string s = "/*"; uint256 apodiktSum; string e = "*/";', False)):
        try:
            totals.track(code % extra, "C", "b")
            assert fine, extra
        except Unsupported as err:
            assert not fine and "reserved" in str(err), (extra, err)


def test_assembly_cannot_hide_between_strings():
    trick = 'contract C { string s = "/*"; uint256 x; function f() external { assembly { sstore(1, 5) } } string e = "*/"; }'
    with pytest.raises(Unsupported):
        compile_task(with_rule(trick, "C", "x == 0", ""), "C")
