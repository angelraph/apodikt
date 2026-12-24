"""Twenty small contracts with hand-written answers.

HOLDS answers give an invariant per place. BROKEN answers give calls as
(function, args, sender index, value, wait).
"""
H = "// SPDX-License-Identifier: MIT\npragma solidity >=0.8.0;\n"


def c(body, name="T", extra=""):
    return H + extra + f"contract {name} {{ {body} }}\n"


VAULT = """uint total; uint shares; mapping(address=>uint) bal;
 function deposit(uint a) external { require(a > 0 && a < 1e30); total += a; shares += a; bal[msg.sender] += a; }
 function withdraw(uint a) external { require(bal[msg.sender] >= a && shares >= a); bal[msg.sender] -= a; total -= a; shares -= %s; }
 function check() external view { assert(total >= shares); }"""
SALE = """uint sold; uint constant CAP = 1000;
 function buy(uint n) external { require(n <= 10); require(sold %s CAP); sold += n; }
 function check() external view { assert(sold <= CAP + 9); }"""
AMM = """uint x; uint y; uint k; bool on;
 function init(uint a, uint b) external { require(!on && a > 0 && b > 0 && a < 1e18 && b < 1e18); x = a; y = b; k = a * b; on = true; }
 function swap(uint dx) external { require(on && dx > 0 && dx < 1e18); uint nx = x + dx; uint ny = %s; x = nx; y = ny; }
 function check() external view { assert(x * y >= k); }"""
LOOP = """function sum(uint n) external pure { require(n < 1000); uint i; uint s; while (i < n) { s += 2; i++; } assert(s == %s); }"""
OWNER = """address owner; bool taken; constructor() { owner = msg.sender; }
 function set(address a) external { %s owner = a; taken = true; }
 function check() external view { assert(!taken); }"""
LOCK = """uint n; uint seen; bool locked;
 function go(I t) external { %s seen = n; t.f(); assert(n == seen); %s }
 function inc() external { %s n++; }"""
IFACE = "interface I { function f() external; }\n"
TIME = """uint start; uint end; function open() external { require(start == 0); start = block.timestamp; end = block.timestamp + %s; }
 function check() external view { assert(end >= start %s); }"""
PHASE = """uint8 phase; uint paid;
 function next() external { require(phase < 3); phase++; }
 function pay() external { require(phase %s 2); paid = 1; }
 function check() external view { assert(paid == 0 || phase >= 2); }"""
SPLIT = """uint a; uint b; uint t;
 function add(uint v) external { require(v < 1e20 && t < 1e30); a += v / 2; b += %s; t += v; }
 function check() external view { assert(a + b == t); }"""
CTOR = """uint cap; uint n; constructor(uint x) { %s cap = x; }
 function inc() external { require(n < cap); n++; }
 function check() external view { assert(n <= 5); }"""

HOLDS = {
    "vault": (c(VAULT % "a"), [{"state": "(>= total shares)"}]),
    "sale": (c(SALE % "<"), [{"state": "(<= sold 1009)"}]),
    "amm": (c(AMM % "(k + nx - 1) / nx"), [{"state": "(>= (* x y) k)"}]),
    "loop": (c(LOOP % "2 * n"), None),
    "owner": (c(OWNER % "require(msg.sender != msg.sender);"), [{"state": "(not taken)"}]),
    "lock": (c(LOCK % ("require(!locked); locked = true;", "locked = false;", "require(!locked);"), extra=IFACE),
             [{"state": "true", "reentry": "(=> locked (and (= error 0) locked' (= n n') (= seen seen')))"}]),
    "time": (c(TIME % ("1 days", "")), [{"state": "(>= end start)"}]),
    "phase": (c(PHASE % ">="), [{"state": "(or (= paid 0) (>= phase 2))"}]),
    "split": (c(SPLIT % "v - v / 2"), [{"state": "(= (+ a b) t)"}]),
    "ctor": (c(CTOR % "require(x <= 5);"), [{"state": "(and (<= n cap) (<= cap 5))"}]),
}

BROKEN = {
    "vault": (c(VAULT % "(a > 100 ? a - 1 : a)"),
              [("deposit", [200], 0, 0, 0), ("withdraw", [101], 0, 0, 0), ("check", [], 0, 0, 0)]),
    "sale": (c(SALE % "<="), [("buy", [10], 0, 0, 0)] * 101 + [("check", [], 0, 0, 0)]),
    "amm": (c(AMM % "k / nx"), [("init", [10, 10], 0, 0, 0), ("swap", [1], 0, 0, 0), ("check", [], 0, 0, 0)]),
    "loop": (c(LOOP % "(n == 7 ? 13 : 2 * n)"), [("sum", [7], 0, 0, 0)]),
    "owner": (c(OWNER % "require(msg.sender != owner);"), [("set", ["0x" + "11" * 20], 0, 0, 0), ("check", [], 0, 0, 0)]),
    "lock": (c(LOCK % ("", "", ""), extra=IFACE), "reenter"),
    "time": (c(TIME % ("1 days", "+ 2 days")), [("open", [], 0, 0, 0), ("check", [], 0, 0, 0)]),
    "phase": (c(PHASE % ">=" .replace(">=", "<=")), [("pay", [], 0, 0, 0), ("check", [], 0, 0, 0)]),
    "split": (c(SPLIT % "v / 2"), [("add", [3], 0, 0, 0), ("check", [], 0, 0, 0)]),
    "ctor": (c(CTOR % ""), [("inc", [], 0, 0, 0)] * 6 + [("check", [], 0, 0, 0)]),
}
