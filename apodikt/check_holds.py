"""Check a HOLDS certificate: do these invariants prove the rule?

Every obligation must be refuted by two independent solvers. Limits are
counted in solver steps, not seconds, so validators agree on slow machines.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import cvc5
import z3

from . import chc, formula, totals
from .encode import Task
from .params import CHECKER

Z3_RLIMIT = 40_000_000
Z3_FORALL_RLIMIT = 1_000_000  # a false "for every key" claim can otherwise run for minutes
CVC5_RLIMIT = 600_000
CVC5_METHODS = ({"nl-cov": "true"}, {})  # tried in order; both are sound


@dataclass(frozen=True)
class Verdict:
    ok: bool
    reason: str
    obligations: int = 0
    failed_at: str | None = None


def label(pred: str) -> str:
    """Stable, readable names for the places that need an invariant."""
    if pred.startswith("interface_"):
        return "state"
    if pred.startswith("nondet_interface_"):
        return "reentry"
    return pred


def needed(query: str) -> dict[str, list[str]]:
    """What a certificate for this query must supply: place -> variables."""
    s = chc.parse(query)
    return {label(p): s.args[p] for p in sorted(s.cyclic())}


def _quantified(e) -> bool:
    seen, stack = set(), [e]
    while stack:
        x = stack.pop()
        if z3.is_quantifier(x):
            return True
        if x.get_id() not in seen:
            seen.add(x.get_id())
            stack.extend(x.children())
    return False


def _z3_refutes(goal) -> str:
    s = z3.Solver(ctx=goal.ctx)
    s.set("rlimit", Z3_FORALL_RLIMIT if _quantified(goal) else Z3_RLIMIT)
    s.set("random_seed", 0)
    s.add(goal)
    return str(s.check())


def _cvc5_refutes(goal) -> str:
    s = z3.Solver(ctx=goal.ctx)
    s.add(goal)
    text, answer = "(set-logic ALL)\n" + s.to_smt2(), "unknown"
    for method in CVC5_METHODS:
        answer = _cvc5_run(text, method)
        if answer in ("sat", "unsat"):
            break
    return answer


def _cvc5_run(text: str, method: dict[str, str]) -> str:
    solver = cvc5.Solver(cvc5.TermManager())
    solver.setOption("rlimit", str(CVC5_RLIMIT))
    solver.setOption("arrays-exp", "true")  # needed for "all entries are zero"
    for key, value in method.items():
        solver.setOption(key, value)
    parser = cvc5.InputParser(solver)
    parser.setStringInput(cvc5.InputLanguage.SMT_LIB_2_6, text, "goal")
    symbols, result = parser.getSymbolManager(), "unknown"
    while True:
        command = parser.nextCommand()
        if command.isNull():
            return result
        said = str(command.invoke(solver, symbols)).strip()
        if said.startswith("(error"):
            return "error " + said[:200]
        if said:
            result = said.split()[0]


def obligations(query: str, invariants: dict[str, str], source: str = "", checker: int = CHECKER):
    """Every proof step as (place, formula). Each formula must be impossible."""
    for place, goal, _ in _steps(query, invariants, source, checker):
        yield place, goal()


def _steps(query: str, invariants: dict[str, str], source: str, checker: int = CHECKER):
    """Every step twice: as it stands, and in an easier form that assumes less."""
    s = chc.parse(query)
    cyclic = s.cyclic()
    by_label = {label(p): p for p in cyclic}
    if len(by_label) != len(cyclic):
        raise chc.TooComplex("ambiguous invariant places")
    unknown = set(invariants) - set(by_label)
    if unknown:
        raise formula.BadFormula(f"no such place: {sorted(unknown)[0][:60]!r}")
    trees = {by_label[name]: formula.read(text) for name, text in invariants.items()}

    names, known = totals.always(source) if checker > 1 else (set(), [])
    known = [formula.read(fact) for fact in known]

    def written(each=None, assumed=False):
        def make(pred):
            def build(args):
                env = dict(zip(s.args[pred], args))
                facts = [trees[pred], *(known if assumed and names <= set(env) else ())]
                return z3.And(*[formula.build(tree, env, s.ctx, s.accessors, each) for tree in facts], z3.BoolVal(True, s.ctx))
            return build
        return {pred: make(pred) for pred in trees}

    chosen = {pred: lambda args, pred=pred: formula.build(trees[pred], dict(zip(s.args[pred], args)), s.ctx, s.accessors)
              for pred in trees}
    if not s.acyclic_without(set(chosen)):
        missing = sorted(label(p) for p in cyclic - set(chosen))
        raise formula.BadFormula("missing invariant for: " + ", ".join(missing))
    if checker == 1 or not known and not any("forall" in text for text in invariants.values()):
        for place, goal in chc.Reducer(s, chosen).obligations():
            yield place, lambda goal=goal: goal, None
        return
    for rule in s.rules:
        if trees.get(rule.head) == "true":  # nothing is claimed here, so there is nothing to refute
            nothing = z3.BoolVal(False, s.ctx)
            yield rule.head, lambda nothing=nothing: nothing, None
        elif rule.head is None or rule.head in trees:
            each = formula.Instances(s.ctx)
            place, goal = chc.Reducer(s, written(each.assumed, assumed=True), written(each.refuted)).obligation(rule)
            whole = lru_cache(lambda rule=rule: chc.Reducer(s, chosen).obligation(rule)[1])
            yield place, whole, z3.And(goal, *each.facts(chc.index_terms(goal)))


def check(task: Task, invariants: list[dict[str, str]], checker: int = CHECKER) -> Verdict:
    """`invariants` holds one mapping per compiler query, in order."""
    if not isinstance(invariants, list) or len(invariants) != len(task.queries):
        return Verdict(False, f"need invariants for exactly {len(task.queries)} rule(s)")
    count = 0
    try:
        for query, inv in zip(task.queries, invariants):
            if not isinstance(inv, dict):
                return Verdict(False, "malformed certificate")
            for place, whole, easier in _steps(query, inv, getattr(task, "source", ""), checker):
                count += 1
                for name, solve in (("z3", _z3_refutes), ("cvc5", _cvc5_refutes)):
                    answer = "unsat" if easier is not None and solve(easier) == "unsat" else solve(whole())
                    if answer != "unsat":
                        why = "is false" if answer == "sat" else f"was not settled by {name} ({answer})"
                        return Verdict(False, f"a proof step {why}", count, label(place))
    except (formula.BadFormula, chc.TooComplex, RecursionError) as err:
        return Verdict(False, str(err) or "certificate is too deep", count)
    return Verdict(True, "every step confirmed by z3 and cvc5", count)
