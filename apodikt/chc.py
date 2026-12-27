"""Horn clauses: parsing, and reducing a proof to a few plain checks.

A compiler query has dozens of predicates, but only the ones on a cycle (the
contract state between transactions, loop heads, re-entrant calls) need an
invariant. All others are unfolded from their definitions. So a miner sends a
few short formulas and the validator derives the rest.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field

import z3

MAX_UNFOLD = 20_000
# True of every Ethereum transaction, yet missing from the compiler's model.
# Without them a rule such as "a sold item has an owner" can neither be proved
# (the model imagines a buyer at address zero) nor broken (nobody can be one).
NEVER_ZERO = ("msg.sender", "tx.origin", "block.number", "block.timestamp")


class TooComplex(ValueError):
    pass


@dataclass
class Rule:
    quantifier: z3.ExprRef  # original clause, instantiated afresh on each use
    body_preds: tuple[str, ...]
    head: str | None


@dataclass
class System:
    ctx: z3.Context
    rules: list[Rule]
    decls: dict[str, z3.FuncDeclRef]
    args: dict[str, list[str]]
    accessors: dict[str, z3.FuncDeclRef] = field(default_factory=dict)

    def cyclic(self) -> set[str]:
        """Predicates that can reach themselves."""
        edges: dict[str, set[str]] = {p: set() for p in self.decls}
        for r in self.rules:
            if r.head:
                edges[r.head] |= set(r.body_preds)
        found = set()
        for start in edges:
            seen, stack = set(), list(edges[start])
            while stack:
                p = stack.pop()
                if p not in seen:
                    seen.add(p)
                    stack.extend(edges[p])
            if start in seen:
                found.add(start)
        return found

    def acyclic_without(self, cut: set[str]) -> bool:
        edges: dict[str, set[str]] = {p: set() for p in self.decls if p not in cut}
        for r in self.rules:
            if r.head and r.head not in cut:
                edges[r.head] |= set(r.body_preds) - cut
        state: dict[str, int] = {}

        def visit(p: str) -> bool:
            if state.get(p) == 1:
                return False
            if state.get(p) == 2:
                return True
            state[p] = 1
            ok = all(visit(q) for q in edges[p])
            state[p] = 2
            return ok

        return all(visit(p) for p in edges)


def _conjuncts(e: z3.ExprRef) -> list[z3.ExprRef]:
    out, stack = [], [e]
    while stack:
        x = stack.pop()
        if z3.is_and(x):
            stack.extend(reversed(x.children()))
        elif not z3.is_true(x):
            out.append(x)
    return out


def _real(tx: z3.ExprRef) -> list[z3.ExprRef]:
    """What holds for this transaction because it happens on Ethereum."""
    fields = [tx.sort().accessor(0, i) for i in range(tx.sort().constructor(0).arity())]
    return [f(tx) > 0 for f in fields if f.name() in NEVER_ZERO]


def _is_pred(e: z3.ExprRef, decls: dict) -> bool:
    return z3.is_app(e) and e.decl().kind() == z3.Z3_OP_UNINTERPRETED and e.decl().name() in decls


def _split(e: z3.ExprRef) -> tuple[z3.ExprRef | None, z3.ExprRef]:
    if z3.is_implies(e):
        return e.arg(0), e.arg(1)
    return None, e


def parse(query: str) -> System:
    ctx = z3.Context()
    clauses = list(z3.parse_smt2_string(query, ctx=ctx))
    decls: dict[str, z3.FuncDeclRef] = {}
    for m in re.finditer(r"\(declare-fun\s+(\|[^|]*\||\S+)\s", query):
        decls[m.group(1).strip("|")] = None  # type: ignore[assignment]

    system = System(ctx, [], decls, {})
    for clause in clauses:
        inner = clause.body() if z3.is_quantifier(clause) else clause
        body, head = _split(inner)
        preds = []
        for c in _conjuncts(body) if body is not None else []:
            if _is_pred(c, decls):
                preds.append(c.decl().name())
                decls[c.decl().name()] = c.decl()
            elif _mentions_pred(c, decls):
                raise TooComplex("predicate used inside a formula")
        if z3.is_false(head):
            name = None
        elif _is_pred(head, decls):
            name = head.decl().name()
            decls[name] = head.decl()
            if name not in system.args:
                system.args[name] = _arg_names(clause, head)
        else:
            raise TooComplex("unexpected clause head")
        system.rules.append(Rule(clause, tuple(preds), name))
    for name in [n for n, d in decls.items() if d is None]:
        del decls[name]
    seen: set[int] = set()
    for name, d in decls.items():
        system.args.setdefault(name, [f"arg{i}" for i in range(d.arity())])
        for i in range(d.arity()):
            _collect_accessors(d.domain(i), system.accessors, seen)
    # Let miners write `.owner` for a struct field when only one struct has it.
    short: dict[str, list] = {}
    for full, a in system.accessors.items():
        if "_accessor_" in full and "_tuple_accessor_" not in full:
            short.setdefault(full.rsplit("_accessor_", 1)[1], []).append(a)
    for name, found in short.items():
        if len(found) == 1:
            system.accessors.setdefault(name, found[0])
    return _relevant(system)


def _collect_accessors(sort, out: dict, seen: set[int]) -> None:
    """Field readers of a sort and of everything stored inside it."""
    if sort.get_id() in seen:
        return
    seen.add(sort.get_id())
    if sort.kind() == z3.Z3_ARRAY_SORT:
        _collect_accessors(sort.range(), out, seen)
    elif sort.kind() == z3.Z3_DATATYPE_SORT:
        for k in range(sort.num_constructors()):
            for j in range(sort.constructor(k).arity()):
                a = sort.accessor(k, j)
                out[a.name()] = a
                _collect_accessors(a.range(), out, seen)


def _relevant(system: System) -> System:
    """Drop clauses that cannot contribute to breaking the rule."""
    if not any(r.head is None for r in system.rules):
        raise TooComplex("query has no goal")
    keep: set[str] = set()
    stack = [p for r in system.rules if r.head is None for p in r.body_preds]
    while stack:
        p = stack.pop()
        if p not in keep:
            keep.add(p)
            stack.extend(q for r in system.rules if r.head == p for q in r.body_preds)
    system.rules = [r for r in system.rules if r.head is None or r.head in keep]
    system.decls = {p: d for p, d in system.decls.items() if p in keep}
    return system


def _mentions_pred(e: z3.ExprRef, decls: dict) -> bool:
    seen, stack = set(), [e]
    while stack:
        x = stack.pop()
        if x.get_id() in seen:
            continue
        seen.add(x.get_id())
        if _is_pred(x, decls):
            return True
        stack.extend(x.children())
    return False


def _arg_names(clause: z3.ExprRef, head: z3.ExprRef) -> list[str]:
    """Readable argument names, e.g. `total_3_1` in the clause becomes `total`."""
    n = clause.num_vars() if z3.is_quantifier(clause) else 0
    raw = []
    for i, a in enumerate(head.children()):
        name = clause.var_name(n - 1 - z3.get_var_index(a)) if z3.is_var(a) else f"arg{i}"
        raw.append(re.sub(r"_\d+$", "", name))
    short = [re.sub(r"(_\d+)?(_length_pair)?$", "", r) for r in raw]
    names = []
    for i, name in enumerate(short):
        # Re-entry predicates carry the state before and after: x and x'.
        if short.count(name) == 2 and name in names:
            name += "'"
        elif short.count(name) > 2:
            name = f"{name}@{i}"
        names.append(name)
    return names


class Reducer:
    """Builds the checks a set of invariants must pass."""

    def __init__(self, system: System, invariants: dict[str, object]):
        self.s = system
        self.inv = invariants
        self.fresh = 0
        self.steps = 0
        self.counts: dict[str, Counter] = {}
        self.by_head: dict[str, list[Rule]] = {}
        for r in system.rules:
            if r.head:
                self.by_head.setdefault(r.head, []).append(r)

    def _open(self, rule: Rule):
        self.steps += 1
        if self.steps > MAX_UNFOLD:
            raise TooComplex("the contract has too many paths")
        q = rule.quantifier
        if z3.is_quantifier(q):
            consts = []
            for i in range(q.num_vars()):
                self.fresh += 1
                consts.append(z3.Const(f"v{self.fresh}", q.var_sort(i)))
            inner = z3.substitute_vars(q.body(), *reversed(consts))
        else:
            inner = q
        body, head = _split(inner)
        plain, preds = [], []
        if z3.is_quantifier(q):
            plain = [fact for c in consts if c.sort().name() == "tx_type" for fact in _real(c)]
        for c in _conjuncts(body) if body is not None else []:
            (preds if _is_pred(c, self.s.decls) else plain).append(c)
        return plain, preds, head

    def _expand(self, app: z3.ExprRef) -> z3.ExprRef:
        name, args = app.decl().name(), app.children()
        if name in self.inv:
            return self.inv[name](args)
        root, shared = self.scope[-1]
        if root[name] <= 1:
            # At most one use per execution, so all paths may share one copy.
            if name not in shared:
                on, consts = self._const(z3.BoolSort(self.s.ctx)), [self._const(a.sort()) for a in args]
                shared[name] = on, consts
                self.side.append(z3.Implies(on, self._options(name, consts)))
            on, consts = shared[name]
            return z3.And(on, *[a == c for a, c in zip(args, consts)])
        # Used repeatedly (a helper called twice): this use gets its own copy.
        self.scope.append((self._uses(name), {}))
        try:
            return self._options(name, args)
        finally:
            self.scope.pop()

    def _options(self, name: str, args: list[z3.ExprRef]) -> z3.ExprRef:
        options = []
        for rule in self.by_head.get(name, []):
            plain, preds, head = self._open(rule)
            links = [a == b for a, b in zip(args, head.children())]
            options.append(z3.And(*links, *plain, *[self._expand(p) for p in preds], self._true()))
        return z3.Or(*options, z3.BoolVal(False, self.s.ctx))

    def _const(self, sort) -> z3.ExprRef:
        self.fresh += 1
        return z3.Const(f"v{self.fresh}", sort)

    def _uses(self, name: str) -> Counter:
        """The most times each predicate can appear in one execution of `name`."""
        if name not in self.counts:
            most: Counter = Counter()
            if name not in self.inv:
                for rule in self.by_head.get(name, []):
                    most |= self._together(rule.body_preds)
                most[name] += 1
            self.counts[name] = most
        return self.counts[name]

    def _together(self, names) -> Counter:
        total: Counter = Counter()
        for n in names:
            total += self._uses(n)
        return total

    def step(self, rule: Rule):
        """One proof step: everything assumed, plus the clause's conclusion."""
        self.side, self.scope = [], [(self._together(rule.body_preds), {})]
        plain, preds, head = self._open(rule)
        assumed = [*plain, *[self._expand(p) for p in preds]]
        return [*assumed, *self.side], head

    def _true(self):
        return z3.BoolVal(True, self.s.ctx)

    def obligations(self):
        """Each yielded formula must be unsatisfiable."""
        for rule in self.s.rules:
            if rule.head is not None and rule.head not in self.inv:
                continue
            goal, head = self.step(rule)
            if rule.head is not None:
                goal.append(z3.Not(self.inv[rule.head](head.children())))
            yield rule.head or "rule", z3.And(*goal, self._true())
