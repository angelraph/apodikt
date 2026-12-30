"""The reference miner's brain. Nothing here is trusted by validators.

Proving: guess many simple facts about the contract, then repeatedly delete
the ones that a transaction can violate (the Houdini method). If what remains
implies the rule, that is a proof.
Breaking: a longer, boundary-seeking random search.
"""
from __future__ import annotations

import itertools
import random
import re
import time
from types import SimpleNamespace

import z3
from eth_abi import encode as abi_encode

from . import baseline, chc, check_holds, formula, reality, totals
from .check_broken import DEPLOYER, TARGET, Machine, _assert_failed, encode_call
from .check_broken import check as check_trace
from .encode import Task, _strip_comments

UNITS = {"wei": 1, "gwei": 10**9, "ether": 10**18, "seconds": 1, "minutes": 60, "hours": 3600, "days": 86_400, "weeks": 604_800}
_TOK = re.compile(r"\s*(\d[\d_]*(?:e\d+)?|[A-Za-z_]\w*|<=|>=|==|!=|&&|\|\||[-+*/%()<>!\[\].])")


class _Expr:
    """Tiny Solidity-expression reader, enough for typical rules."""

    LEVELS = [["||"], ["&&"], ["==", "!="], ["<", "<=", ">", ">="], ["+", "-"], ["*", "/", "%"]]
    SMT = {"||": "or", "&&": "and", "==": "=", "/": "div", "%": "mod"}

    def __init__(self, text: str):
        self.toks, pos = [], 0
        text = text.strip()
        while pos < len(text):
            m = _TOK.match(text, pos)
            if not m:
                raise ValueError("unsupported expression")
            self.toks.append(m.group(1))
            pos = m.end()
        self.i = 0

    def peek(self):
        return self.toks[self.i] if self.i < len(self.toks) else None

    def parse(self, level=0) -> str:
        if level == len(self.LEVELS):
            return self.atom()
        left = self.parse(level + 1)
        while self.peek() in self.LEVELS[level]:
            op = self.toks[self.i]
            self.i += 1
            right = self.parse(level + 1)
            left = f"(not (= {left} {right}))" if op == "!=" else f"({self.SMT.get(op, op)} {left} {right})"
        return left

    def atom(self) -> str:
        t = self.peek()
        self.i += 1
        if t == "(":
            inner = self.parse()
            self.i += 1
            return inner
        if t == "!":
            return f"(not {self.atom()})"
        if t and t[0].isdigit():
            n, _, e = t.replace("_", "").partition("e")
            unit = UNITS.get(self.peek(), 0)
            self.i += bool(unit)
            return str(int(n) * 10 ** int(e or 0) * (unit or 1))
        if t is None or not re.match(r"[A-Za-z_]", t):
            raise ValueError("unsupported expression")
        out = t
        while self.peek() in ("[", ".", "("):
            op = self.toks[self.i]
            self.i += 1
            if op == "(":  # a cast such as uint256(x) or address(0)
                if not re.fullmatch(r"address|payable|u?int\d*", out):
                    raise ValueError("unsupported expression")
                out = self.parse()
            elif op == "[":
                out = f"(at {out} {self.parse()})"
            else:
                out = f"(.{self.peek()} {out})"
            if op != "." and self.peek() != {"(": ")", "[": "]"}[op]:
                raise ValueError("unsupported expression")
            self.i += 1
        return out


def to_smt(text: str) -> str | None:
    try:
        e = _Expr(text)
        out = e.parse()
        return out if e.peek() is None else None
    except (ValueError, IndexError):
        return None


def _with_values(code: str) -> str:
    """Write each number constant as its value, which is how the compiler reads it."""
    found: dict[str, set[str]] = {}
    for m in re.finditer(r"\bu?int\d*\s+([^;={}()]*\bconstant\b[^;={}()]*)=([^;]+);", code):
        name = [w for w in m[1].split() if w not in ("public", "private", "internal", "constant", "override")]
        value = re.sub(r"\b10\s*\*\*\s*(\d{1,2})\b", lambda p: str(10 ** int(p[1])), m[2])
        if len(name) == 1:
            found.setdefault(name[0], set()).add(value.strip())
    for name, values in found.items():
        if len(values) == 1 and re.fullmatch(r"\d[\d_]*(e\d+)?(\s+[a-z]+)?", value := next(iter(values))):
            code = re.sub(rf"(?<![\w.]){name}\b(?!\s*=[^=])", value, code)
    return code


def rules(source: str) -> list[str]:
    """The rules as formulas; rule parameters become `forall`."""
    out = []
    code = _with_values(_strip_comments(source))
    for m in re.finditer(r"\bassert\s*\((.*?)\)\s*;", code, flags=re.S):
        text = to_smt(m.group(1))
        if text is None:
            continue
        head = re.search(r"function\s+\w+\s*\(([^)]*)\)[^{}]*\{[^{}]*$", code[: m.start()])
        for p in reversed(head.group(1).split(",") if head and head.group(1).strip() else []):
            text = f"(forall {p.split()[-1]} {text})"
        out.append(text)
    return out


def candidates(source: str, ints: list[str], bools: list[str], maps: dict[str, str]) -> list[str]:
    """Simple facts worth trying. `maps` gives each integer-valued mapping."""
    facts = list(rules(source))
    facts += [f"(<= {a} {b})" for a, b in itertools.permutations(ints, 2)]
    facts += [f"(= {a} {b})" for a, b in itertools.combinations(ints, 2)]
    facts += [f"(= {a} 0)" for a in ints] + [f"(> {a} 0)" for a in ints]
    for n in {int(n) for r in facts for n in re.findall(r"\(mod \w+ (\d+)\)", r)}:  # "only every second id is used"
        facts += [f"(= (mod {a} {n}) {left})" for a in ints for left in range(min(n, 8))]
    for m in re.finditer(r"\brequire\s*\(([^;]*?)(?:,\s*[\"'][^;]*)?\)\s*;", _with_values(_strip_comments(source)), flags=re.S):
        facts += [r for part in m.group(1).split("&&") if (r := to_smt(part))]
    guarded = [f"(or {b} {f})" for b in bools for f in facts[:60]]
    guarded += [f"(or (not {b}) {f})" for b in bools for f in facts[:60]]
    pairs = []
    if len(ints) <= 8:
        pairs = [f"(<= (+ {a} {b}) {c})" for a, b in itertools.combinations(ints, 2) for c in ints if c not in (a, b)]
    each = []
    for m, get in maps.items():
        at = get.format(f"(at {m} k)")
        each += [f"(forall k {f})" for f in (f"(= {at} 0)", f"(>= {at} 0)")]
        each += [f"(forall k (<= {at} {v}))" for v in ints]
        each += [f"(forall k (<= {at} {g.format(f'(at {n} k)')}))" for n, g in maps.items() if (n, g) != (m, get)]
    return list(dict.fromkeys(facts + each + guarded + pairs + bools + [f"(not {b})" for b in bools]))


def prove(task: Task, extra: list[str] = (), seconds: float = 60) -> list[dict[str, str]] | None:
    """One set of facts per compiler query, or None.

    First Houdini over simple facts, which gives short proofs. If that takes
    long or the judge cannot follow it, state the rule at every step of the
    program instead: more places, but each step is far easier to check.
    `extra` lets an LLM or a human add guesses.
    """
    answer, deadline = [], time.monotonic() + seconds
    extra = [*extra, *totals.facts(task.source)]
    for query in task.queries:
        first = min(deadline, time.monotonic() + seconds / 3)
        for attempt, *limit in ((_simple, first), (_split, deadline), (_simple, deadline)):
            try:
                found = attempt(task, query, extra, *limit)
            except (chc.TooComplex, formula.BadFormula, z3.Z3Exception, RecursionError):
                found = None
            if found is not None:
                break
        else:
            return None
        answer.append(found)
    return answer


def _by_total(task: Task) -> list[dict[str, str]] | None:
    """For a rule about a total, the rule itself is usually the whole proof."""
    answer, facts = [], totals.facts(task.source)
    for query in task.queries if facts else ():
        places = check_holds.needed(query)
        if set(places) != {"state"}:
            return None
        known = [f for f in facts if f.count("(") == 1 and f.split()[1] in places["state"]]
        answer.append({"state": f"(and {' '.join([*rules(task.source), *known])})"})
    return answer if answer and check_holds.check(task, answer).ok else None


def _accepted(task, query: str, facts: dict[str, str]) -> bool:
    return _judged(task, query, facts).ok


def _judged(task, query, facts):
    return check_holds.check(SimpleNamespace(queries=[query], source=task.source), [facts])


def _simple(task, query, extra, deadline):
    if time.monotonic() > deadline:
        return None
    found = _Houdini(task, query, list(extra), deadline).run()
    return found if found is not None and _accepted(task, query, found) else None


def _own_keys(tree, names=()):
    """Rename `forall` keys, which may otherwise clash with a function's own arguments."""
    if isinstance(tree, str):
        return "key_" + tree if tree in names else tree
    if tree[0] == "forall":
        return ["forall", "key_" + tree[1], _own_keys(tree[2], (*names, tree[1]))]
    return [tree[0], *(_own_keys(x, names) for x in tree[1:])]


def _split(task, query, extra, deadline):
    """The rule, alone or with a pattern such as "always even", at every place."""
    needed = check_holds.needed(query)
    if "state" not in needed:
        return None
    guess = _Houdini(task, query, list(extra), float("inf"))
    guess._start()
    wrong = guess._observe()
    known = {_text(f[1]): id(f) not in wrong for f in guess.facts.get("state", [])}
    main = [r for r in rules(task.source) if r in known]
    if not main or not all(known[r] for r in main):
        return None
    numbers = {v["label"] for v in task.storage.get("storage", []) if v["type"].startswith("t_uint")}
    patterns = [f for f, alive in known.items() if alive and (f in extra or (m := re.match(r"\(= \(mod (\w+) ", f)) and m[1] in numbers)]
    for facts in ([*main, *patterns], *([*main, f] for f in patterns[:4] if len(patterns) > 1), main) if patterns else (main,):
        tree = _own_keys(_all([formula.read(f) for f in facts]))
        used = set(re.findall(r"[A-Za-z_]\w*", _text(tree))) & set(needed["state"])
        later = ["=>", tree, _all([["=", "error", "0"], _prime(tree, needed["state"])])]
        found = {place: _text(tree if place == "state" else later) for place, names in needed.items()
                 if place == "state" or all(n + "'" in names for n in used)}
        while time.monotonic() < deadline:
            verdict = _judged(task, query, found)
            if verdict.ok:
                return found
            if verdict.failed_at in (None, "state", "reentry") or verdict.failed_at not in found:
                break
            del found[verdict.failed_at]  # say nothing here (a library function, say) and let the steps around it carry on
    return None


def _prime(tree, names, bound=()):
    if isinstance(tree, str):
        return tree + "'" if tree in names and tree not in bound else tree
    if tree[0] == "forall":
        return ["forall", tree[1], _prime(tree[2], names, (*bound, tree[1]))]
    return [tree[0], *(_prime(x, names, bound) for x in tree[1:])]


def _text(tree) -> str:
    return tree if isinstance(tree, str) else "(" + " ".join(_text(x) for x in tree) + ")"


def _all(trees: list):
    return "true" if not trees else trees[0] if len(trees) == 1 else ["and", *trees]


class _Houdini:
    """Finds facts at three kinds of place: between transactions (`state`),
    across untrusted calls (`reentry`) and at loop heads.

    At the last two a fact may be conditional: "if the contract was healthy
    before, this holds now". Those are stored with `given=True`.
    """

    def __init__(self, task, query, extra, deadline):
        self.task, self.query, self.deadline = task, query, deadline
        self.sys = chc.parse(query)
        self.extra = extra
        self.hopeful = False
        names, known = totals.always(task.source)
        self.always = names, [formula.read(f) for f in known]
        places = {check_holds.label(p): p for p in self.sys.cyclic()}
        self.places = {n: p for n, p in places.items() if n in ("state", "reentry") or "_header_" in n and "if_header" not in n}

    def _build(self, place, tree, args, ground=False, each=None):
        env, depth = dict(zip(self.sys.args[self.places[place]], args)), 0
        while ground and not isinstance(tree, str) and tree[0] == "forall":
            env = {**env, tree[1]: z3.Int(f"any{depth}", self.sys.ctx)}
            tree, depth = tree[2], depth + 1
        return formula.build(tree, env, self.sys.ctx, self.sys.accessors, each)

    def _start(self):
        """Every guess that type-checks, per place, as (given, tree)."""
        args = {n: self.sys.args[p] for n, p in self.places.items()}
        sorts = {n: {a: self.sys.decls[p].domain(i) for i, a in enumerate(args[n])} for n, p in self.places.items()}
        hidden = ("this", "error", "abi", "crypto", "tx", "state")

        def ok(place, tree):
            try:
                self._build(place, tree, [z3.Const(a + "?", s) for a, s in sorts[place].items()])
                return True
            except formula.BadFormula:
                return False

        base = sorts.get("state", {})
        ints = [a for a, s in base.items() if s.kind() == z3.Z3_INT_SORT and a not in hidden]
        bools = [a for a, s in base.items() if s.kind() == z3.Z3_BOOL_SORT]
        maps = {}
        for a, s in base.items():
            if a in hidden or s.kind() != z3.Z3_DATATYPE_SORT or not s.num_constructors() or s.constructor(0).arity() < 1:
                continue
            arr = s.accessor(0, 0).range()
            if arr.kind() == z3.Z3_ARRAY_SORT and arr.domain().kind() == z3.Z3_INT_SORT and arr.range().kind() == z3.Z3_INT_SORT:
                maps[a] = "{}"
        hints = [formula.read(t) for t in self.extra]
        guesses = [*hints, *(formula.read(t) for t in candidates(self.task.source, ints, bools, maps))]
        self.facts = {n: [] for n in self.places}
        if "state" in self.places:
            self.facts["state"] = [(False, t) for t in guesses if ok("state", t)]
        for place in self.places:
            if place == "state":
                continue
            names = [a for a in args[place] if a + "'" in sorts[place]]
            facts = [(False, ["=", a + "'", a]) for a in names]
            facts += [(False, ["=", "error", "0"]), (True, ["=", "error", "0"])]
            facts += [(False, ["<=", a, a + "'"]) for a in names if sorts[place][a].kind() == z3.Z3_INT_SORT]
            facts += [(g, _prime(t, names)) for g in (True, False) for _, t in self.facts.get("state", [])]
            facts += [(g, _prime(t, names)) for g in (True, False) for t in hints if not ok("state", t)]  # about a loop's own variables
            for lock in [a for a in names if re.search(r"status|lock|enter|mutex", a, re.I)]:
                held = lock if sorts[place][lock].kind() == z3.Z3_BOOL_SORT else ["=", lock, next((a for a in names if a == "_ENTERED"), "2")]
                facts += [(False, ["=>", held, ["=", a + "'", a]]) for a in names if a != "state"]
            local = [a for a in args[place] if not a.endswith("'") and a not in names and a not in hidden]
            local = [a for a in local if sorts[place][a].kind() == z3.Z3_INT_SORT]
            facts += [(False, [op, a, b]) for a in local for b in ("0", *local) if a != b for op in ("<=", ">=")]
            self.facts[place] = [f for f in facts if ok(place, f[1])]

    def _healthy(self):
        return _all([t for _, t in self.facts.get("state", [])])

    def _invariant(self, place):
        now, given = ([t for g, t in self.facts[place] if g is want] for want in (False, True))
        if self.hopeful and place != "state":
            names = self.sys.args[self.places["state"]] if "state" in self.places else []
            now += [["=", "error", "0"], *(["=>", t, _prime(t, names)] for _, t in self.facts.get("state", []))]
        elif given:
            now.append(["=>", self._healthy(), _all(given)])
        return _all(now)

    def _filter(self, solver, place, head, facts, given):
        """Keep only the facts this step cannot violate."""
        goals = [(f, self._build(place, f[1], head, ground=True)) for f in facts]
        true, keep = z3.BoolVal(True, self.sys.ctx), []
        solver.push()
        if given:
            each = self._instances()
            solver.add(self._build(place, self._healthy(), head, each=each.assumed))
            solver.add(*each.facts(self.terms))
        while goals:
            if time.monotonic() > self.deadline:
                raise chc.TooComplex("out of time")
            solver.push()
            solver.add(z3.Not(z3.And(*[e for _, e in goals], true)))
            answer = solver.check()
            model = solver.model() if answer == z3.sat else None
            solver.pop()
            if answer == z3.unsat:
                keep += [f for f, _ in goals]
                break
            if model is not None:
                left = [(f, e) for f, e in goals if not z3.is_false(model.eval(e, model_completion=True))]
                if len(left) < len(goals):
                    goals = left
                    continue
            if len(goals) == 1:
                break
            half = len(goals) // 2  # undecided together: try smaller groups
            solver.pop()
            for part in (goals[:half], goals[half:]):
                keep += self._filter(solver, place, head, [f for f, _ in part], given)
            return keep
        solver.pop()
        return keep

    def _prepare(self, rule):
        """Unfold a step once, leaving each place's fact as a hole to fill in."""
        by_pred = {p: n for n, p in self.places.items()}
        holes = {p: (lambda args, p=p: self.sys.decls[p](*args)) for p in by_pred}
        reducer = chc.Reducer(self.sys, holes)
        assumed, head = reducer.step(rule)
        goal = z3.Goal(ctx=self.sys.ctx)
        goal.add(*assumed)
        if rule.head:
            decl = self.sys.decls[rule.head]
            mark = z3.Function("goal!", *[decl.domain(i) for i in range(decl.arity())], z3.BoolSort(self.sys.ctx))
            goal.add(mark(*head.children()))
        tactics = [z3.Tactic(t, ctx=self.sys.ctx) for t in ("simplify", "propagate-values", "solve-eqs")]
        (small,) = z3.Then(*tactics)(goal)
        parts, target = [], None
        for e in small:
            if z3.is_app(e) and e.decl().name() == "goal!":
                target = e.children()
            else:
                parts.append(e)
        body, apps, seen, stack = z3.And(*parts, z3.BoolVal(True, self.sys.ctx)), [], set(), list(parts)
        while stack:
            e = stack.pop()
            if e.get_id() in seen:
                continue
            seen.add(e.get_id())
            if z3.is_app(e) and e.decl().name() in by_pred:
                apps.append((e, by_pred[e.decl().name()]))
            stack.extend(e.children())
        return by_pred.get(rule.head), target, body, apps

    def _with_known(self, place, tree):
        names, known = self.always
        return ["and", tree, *known] if known and names <= set(self.sys.args[self.places[place]]) else tree

    def _instances(self):
        each = formula.Instances(self.sys.ctx)
        each.keys += [z3.Int(f"any{depth}", self.sys.ctx) for depth in range(2)]
        return each

    def _solver(self, body, apps, show=None):
        """Everything this step may assume and, if given, the denial of what it has to show."""
        now, each = {n: self._invariant(n) for n in self.places}, self._instances()
        parts = [z3.substitute(body, *[(e, self._build(n, self._with_known(n, now[n]), e.children(), each=each.assumed))
                                       for e, n in apps]) if apps else body]
        if show:
            place, target = show
            parts.append(z3.Not(self._build(place, now[place], target, each=each.refuted)))
        whole = z3.And(*parts, z3.BoolVal(True, self.sys.ctx))
        self.terms = chc.index_terms(whole)
        solver = z3.Solver(ctx=self.sys.ctx)
        solver.set("timeout", 3000)
        solver.add(whole, *each.facts(self.terms))
        return solver

    def _observe(self):
        """Drop guesses that a real run of the contract already contradicts."""
        guesses = [(f, f[1]) for f in self.facts.get("state", [])]
        wrong: set[int] = set()

        def look(vm):
            store = reality.Storage(self.task, vm)
            for f, tree in guesses:
                if id(f) not in wrong:
                    try:
                        if reality.evaluate(tree, store.get) is False:
                            wrong.add(id(f))
                    except reality.Unknown:
                        pass
            return False

        reality.explore(self.task, "guess", look, runs=12)
        return wrong

    def run(self) -> dict[str, str] | None:
        if self.places and not self.sys.acyclic_without(set(self.places.values())):
            return None
        self._start()
        wrong = self._observe()
        dead = {_text(f[1]) for f in self.facts.get("state", []) if id(f) in wrong}
        if "state" in self.facts:
            names = self.sys.args[self.places["state"]]
            for place, facts in self.facts.items():
                gone = dead if place == "state" else {_text(_prime(formula.read(d), names)) for d in dead}
                self.facts[place] = [f for f in facts if _text(f[1]) not in gone]
        everything = self.facts
        steps = [self._prepare(r) for r in self.sys.rules if r.head is None or r.head in self.places.values()]
        self.goals = [s for s in steps if s[0] is None]
        self.steps = [s for s in steps if s[0] is not None]
        # Few guesses first: solvers slow down sharply as irrelevant ones pile up.
        wanted = {w for r in rules(self.task.source) for w in re.findall(r"\w+", r)}
        for stage in range(3):
            self.facts = {p: [f for f in fs if self._stage(f, wanted) <= stage] for p, fs in everything.items()}
            self._settle()
            answer = self._shrink()
            if answer is not None:
                return answer
        return None

    def _stage(self, fact, wanted) -> int:
        words = set(re.findall(r"[A-Za-z_]\w*", _text(fact[1]).replace("'", ""))) - {"forall", "at", "and", "or", "not", "k", "div", "mod"}
        text = _text(fact[1]).replace("'", "")
        if text == "(= error 0)" or text in rules(self.task.source) or text in self.extra or "'" in _text(fact[1]) and fact[1][0] == "=" and len(words) == 1:
            return 0
        return 1 if words <= wanted | {"error"} else 2

    def _settle(self):
        """Delete violated facts until every remaining one is preserved.

        A junk fact inside "the contract was healthy" makes that condition
        useless and would take true facts down with it. So first assume that
        calls and loops keep every fact that held before them, and drop state
        facts that fail even then. Only then test that assumption for real.
        """
        self.hopeful = True
        self._drain([s for s in self.steps if s[0] == "state"])
        self.hopeful = False
        self._drain(self.steps)

    def _drain(self, steps):
        changed = True
        while changed:
            changed = False
            for place, target, body, apps in steps:
                if not self.facts[place] or target is None:
                    continue
                solver = self._solver(body, apps)
                kept = []
                for given in (False, True):
                    group = [f for f in self.facts[place] if f[0] is given]
                    kept += self._filter(solver, place, target, group, given) if group else []
                if len(kept) < len(self.facts[place]):
                    self.facts[place], changed = kept, True

    def _certificate(self):
        return {n: _text(self._invariant(n)) for n in self.places}

    def _works(self):
        if time.monotonic() > self.deadline:
            return False
        for place, target, body, apps in [*self.goals, *self.steps]:
            show = (place, target) if place is not None and target is not None else None
            if self._solver(body, apps, show).check() != z3.unsat:
                return False
        return True

    def _shrink(self):
        """Keep only facts the proof needs, so the certificate stays readable."""
        if not self._works():
            return None
        for place in self.places:
            size = max(1, len(self.facts[place]) // 2)
            while size:
                i = 0
                while i < len(self.facts[place]):
                    full = self.facts[place]
                    self.facts[place] = full[:i] + full[i + size :]
                    if not self._works():
                        self.facts[place] = full
                        i += size
                size //= 2
        return self._certificate()


HELPER = "0x" + "c0" * 20


def helper(number: int, calls: list[bytes], owner: bool) -> bytes:
    """Deployable code for a stand-in for the tokens and pools a contract calls.

    It says yes to everything (returns 1), answers questions without arguments
    with `number`, and questions with one argument with the person who started
    the transaction (`owner`, right for "who owns this?" and a large balance)
    or `number`. Before answering it makes `calls` to the target, which is how
    a rule that is false only halfway through a transaction gets noticed.
    """
    answer = "5f5260205ff3"
    after = 39 * len(calls)
    one, none = after + 24, after + 32  # where the other two answers start
    data = none + 40
    code = ""
    for c in calls:
        code += f"61{len(c):04x}61{data:04x}5f39" + f"5f5f61{len(c):04x}5f5f73{TARGET.hex()}5af150"
        data += len(c)
    code += f"3660241461{one:04x}57" + f"3660041461{none:04x}57" + "6001" + answer
    code += "5b" + (f"32{answer}" if owner else f"61{none:04x}56").ljust(14, "0")
    code += "5b" + f"7f{number:064x}" + answer + b"".join(calls).hex()
    size = len(code) // 2
    return bytes.fromhex(f"61{size:04x}80600a5f395ff3" + code)


def break_rule(task: Task, tries: int = 400, seed: int = 0, seconds: float = 45) -> dict | None:
    """Longer search: bursts of repeated calls, long waits, boundary values,
    and helper contracts where the target expects a token or a pool."""
    rng = random.Random(f"{task.task_id}:{seed}")
    pool = baseline.constants(task.source)
    ctor = next((e for e in task.abi if e["type"] == "constructor"), None)
    if ctor and not _writable(ctor):
        return None
    actions, probes = ([e for e in some if _writable(e)] for some in baseline.calls(task))
    if not actions and not probes:
        return None
    waits = [0, 1, 3600, 86_400, 30 * 86_400, 400 * 86_400]
    code = _strip_comments(task.source)
    fixed = [a for a in dict.fromkeys(a.lower() for a in re.findall(r"\b0x[0-9a-fA-F]{40}\b", code)) if int(a, 16) >= 2**16]
    talks = bool(fixed) or bool(re.search(r"\binterface\b|\.(delegate|static)?call\b", code))

    def value(kind, values, helped):
        if kind == "address" and helped and rng.random() < 0.5:
            return rng.choice([HELPER, *fixed])
        return baseline.random_value(kind, rng, values)

    seen: list[int] = []
    deadline = time.monotonic() + seconds
    for _ in range(tries):
        if time.monotonic() > deadline:
            break
        small = rng.random() < 0.5
        values = [rng.randint(1, 300) for _ in range(6)] if small else pool + seen[-20:]
        kinds = [i["type"] for i in ctor["inputs"]] if ctor else []
        helped = talks and rng.random() < 0.7
        args = abi_encode(kinds, [value(k, values, helped) for k in kinds])
        vm = Machine()
        made = vm.run(DEPLOYER, TARGET, bytes.fromhex(task.bytecode) + args, 0, True)
        trace = {"constructor_args": "0x" + args.hex(), "steps": []}
        if _assert_failed(made):
            return trace
        if made.is_error:
            continue
        if helped:
            inner = [bytes.fromhex(encode_call(p, [value(i["type"], [0, 1, 2, 3], True) for i in p["inputs"]])[2:])
                     for p in probes[:3] for _ in range(4 if p["inputs"] else 1)] if rng.random() < 0.6 else []
            init = helper(rng.choice([1, 1000, 10**18, 2 * 10**18]), inner, rng.random() < 0.7)
            for at in [HELPER, *fixed[:4]]:
                vm.block += 1
                vm.run(bytes.fromhex(baseline.SENDERS[0][2:]), bytes.fromhex(at[2:]), init, 0, True)
                trace["steps"].append({"from": baseline.SENDERS[0], "deploy": "0x" + init.hex(), "at": at})
        burst = rng.random() < 0.25
        someone = rng.choice(baseline.SENDERS) if rng.random() < 0.5 else None  # owner-only steps need one person
        entry = rng.choice(actions or probes)
        limit = 63 if burst else rng.randint(3, 16)
        misses = 0
        while len(trace["steps"]) < limit and misses < 12:
            if not burst or misses:
                entry = rng.choice(actions or probes)
            wait = rng.choice(waits) if not burst else 0
            for e, w in [(entry, wait)] + [(p, 0) for p in probes]:
                vals = []
                for i in e["inputs"]:
                    v = value(i["type"], values, helped)
                    if isinstance(v, int) and not isinstance(v, bool) and rng.random() < 0.4 and i["type"].startswith("uint"):
                        v = rng.choice(values) * rng.choice([1, 1, 2, 3, 100]) // rng.choice([1, 1, 2, 3]) % 2 ** int(i["type"][4:])
                    vals.append(v)
                data = encode_call(e, vals)
                pay = rng.choice([1, 1000, 10**15, 10**18, 5 * 10**18]) if e["stateMutability"] == "payable" else 0
                step = {"from": someone or rng.choice(baseline.SENDERS), "data": data, "value": pay, "wait": w}
                vm.time += w
                vm.block += 1
                result = vm.run(bytes.fromhex(step["from"][2:]), TARGET, bytes.fromhex(data[2:]), pay)
                if _assert_failed(result):
                    trace["steps"].append(step)
                    return _trim(task, trace)
                if e is entry:
                    if result.is_error:
                        vm.time -= w
                        misses += 1
                    else:
                        misses = 0
                        trace["steps"].append(step)
                        seen += [v for v in vals if isinstance(v, int)]
            if vm.gas < 2_000_000:
                break
    return None


def _trim(task: Task, trace: dict) -> dict | None:
    if not check_trace(task, trace).ok:
        return None
    i = 0
    while i < len(trace["steps"]) - 1:
        shorter = {**trace, "steps": trace["steps"][:i] + trace["steps"][i + 1 :]}
        if check_trace(task, shorter).ok:
            trace = shorter
        else:
            i += 1
    for i, step in enumerate(trace["steps"]):  # no waiting that is not needed
        if step.get("wait"):
            sooner = {**trace, "steps": [*trace["steps"][:i], {**step, "wait": 0}, *trace["steps"][i + 1 :]]}
            if check_trace(task, sooner).ok:
                trace = sooner
    return trace


def _writable(entry: dict) -> bool:
    """Can we make up values for this call? Structs are left to the prover."""
    return not any(i["type"].startswith("tuple") for i in entry["inputs"])


def solve(task: Task, extra: list[str] = (), tries: int = 400, seconds: float = 60, seed: int = 0) -> dict | None:
    """A quick look for a break, then a proof, then a longer look."""
    proof = _by_total(task)
    if proof is not None:
        return {"task": task.task_id, "verdict": "HOLDS", "invariants": proof}
    trace = break_rule(task, tries=min(400, tries), seed=2 * seed, seconds=min(20, seconds / 4))
    if trace is None:
        proof = prove(task, extra, seconds)
        if proof is not None:
            return {"task": task.task_id, "verdict": "HOLDS", "invariants": proof}
        trace = break_rule(task, tries=tries, seed=2 * seed + 1, seconds=max(45, seconds / 3))
    return {"task": task.task_id, "verdict": "BROKEN", "trace": trace} if trace else None
