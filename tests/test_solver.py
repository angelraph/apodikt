"""The reference miner: units, helper contracts and breaks that need them."""
from apodikt import certificate, solver
from apodikt.check_broken import TARGET, Machine
from apodikt.encode import compile_task

ME = b"\xb0" * 20
AT = bytes.fromhex(solver.HELPER[2:])
TOKEN = "interface IERC20 { function transferFrom(address a, address b, uint256 n) external returns (bool);" \
        " function balanceOf(address a) external view returns (uint256); }\n"


def test_units_are_numbers():
    assert solver.to_smt("timeLock == 3 days") == "(= timeLock 259200)"
    assert solver.to_smt("supply <= 127000001 ether") == "(<= supply 127000001000000000000000000)"
    assert solver.to_smt("a % 2 == 0") == "(= (mod a 2) 0)"


def test_helper_answers():
    for owner, inner in ((True, []), (False, [b"\x01\x02\x03\x04", b"\x05" * 36])):
        vm = Machine()
        assert not vm.run(ME, AT, solver.helper(777, inner, owner), 0, True).is_error

        def ask(size, vm=vm):
            out = vm.run(ME, AT, bytes(size), 0)
            assert not out.is_error
            return int.from_bytes(out.output, "big")

        assert ask(4) == 777
        assert ask(36) == (int.from_bytes(ME, "big") if owner else 777)
        assert ask(68) == ask(100) == 1


def solved(source, name):
    task = compile_task(source, name)
    cert = solver.solve(task, tries=400, seconds=60)
    assert cert and certificate.judge(task, cert)["ok"]
    return cert


def test_break_behind_a_token():
    """Nothing can be paid in, so nothing goes wrong, until a token exists."""
    cert = solved(TOKEN + """contract Shop {
        IERC20 token; uint256 public paid; uint256 public sold;
        constructor(address t) { token = IERC20(t); }
        function buy(uint256 n) external { require(n > 0 && n < 1000); require(token.transferFrom(msg.sender, address(this), n)); paid += n; sold += 1; }
        function rule() external view { assert(sold == 0); }
    }""", "Shop")
    assert cert["verdict"] == "BROKEN" and any("deploy" in s for s in cert["trace"]["steps"])


def test_break_in_the_middle_of_a_transaction():
    """`half` equals `full` between transactions, but not while the token runs."""
    cert = solved(TOKEN + """contract Swap {
        IERC20 token; uint256 public half; uint256 public full;
        constructor(address t) { token = IERC20(t); }
        function go(uint256 n) external { require(n < 1000); half = n; token.balanceOf(address(this)); full = n; }
        function rule() external view { assert(half == full); }
    }""", "Swap")
    assert cert["verdict"] == "BROKEN" and TARGET.hex() in str(cert["trace"]["steps"])


def test_every_second_slot():
    cert = solved("""contract Slots {
        uint256 next; mapping(uint256 => address) owner;
        function add(address a) external { owner[next] = a; next += 2; }
        function rule(uint256 a) external view { assert(a % 2 == 0 || owner[a] == address(0)); }
    }""", "Slots")
    assert cert["verdict"] == "HOLDS"


def test_split_proof_across_untrusted_calls():
    """Every step carries the rule, so the second checker can follow it."""
    task = compile_task(TOKEN + """contract Slots {
        IERC20 token; uint256 next; mapping(uint256 => address) owner;
        constructor(address t) { token = IERC20(t); }
        function add(address a) external { require(token.balanceOf(a) > 0); owner[next] = a; next += 2; }
        function rule(uint256 a) external view { assert(a % 2 == 0 || owner[a] == address(0)); }
    }""", "Slots")
    found = [solver._split(task, q, [], float("inf")) for q in task.queries]
    assert all(found) and len(found[0]) > 3
    assert certificate.judge(task, {"task": task.task_id, "verdict": "HOLDS", "invariants": found})["ok"]


def test_named_constants_are_read_as_their_value():
    code = "contract C { uint256 public constant LIMIT = 100 ether; uint constant TOP = 10 ** 3; uint constant TWO = 2 * TOP; uint256 n;" \
           " function f(uint256 v) external { require(n + v <= LIMIT); n += v; } function r() public view { assert(n <= LIMIT); } }"
    assert solver.rules(code) == ["(<= n 100000000000000000000)"]
    assert "constant TOP = " in solver._with_values(code) and "2 * 1000" in solver._with_values(code)
    two = "contract A { uint constant X = 1; } contract C { uint constant X = 2; uint n; function r() public view { assert(n <= X); } }"
    assert solver.rules(two) == ["(<= n X)"]  # which one is meant is not clear, so leave the name
    assert solver.prove(compile_task("pragma solidity ^0.8.0; " + code), seconds=30)
