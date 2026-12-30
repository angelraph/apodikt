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
from z3 import z3core as core

MAX_UNFOLD = 20_000
# True of every Ethereum transaction, yet missing from the compiler's model.
# Without them a rule such as "a sold item has an owner" can neither be proved
# (the model imagines a buyer at address zero) nor broken (nobody can be one).
NEVER_ZERO = ("msg.sender", "tx.origin", "block.number", "block.timestamp")


def _read(name: str):
    """Z3's own reading function, without the error check around each call. Terms we read are always valid."""
    checked = getattr(core, name)
    return getattr((checked.__defaults__ or [None])[0], "f", checked)


_func_decl_to_ast = _read("Z3_func_decl_to_ast")
_get_app_arg = _read("Z3_get_app_arg")
_get_app_decl = _read("Z3_get_app_decl")
_get_app_num_args = _read("Z3_get_app_num_args")
_get_ast_id = _read("Z3_get_ast_id")
_get_ast_kind = _read("Z3_get_ast_kind")
_get_index_value = _read("Z3_get_index_value")
_get_quantifier_body = _read("Z3_get_quantifier_body")


class TooComplex(ValueError):
    pass


@dataclass
class Rule:
    clause: _Clause  # instantiated afresh on each use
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


class _Terms:
    """Reads terms through Z3's C interface, which is many times faster than its Python classes."""

    def __init__(self, ctx: z3.Context):
        self.ctx, self.ref = ctx, ctx.ref()
        self.names: dict[int, tuple[str, int]] = {}  # by declaration: name and kind
        self.keep: list = []

    def is_app(self, x) -> bool:
        return _get_ast_kind(self.ref, x) in (z3.Z3_APP_AST, z3.Z3_NUMERAL_AST)

    def children(self, x) -> list:
        return [_get_app_arg(self.ref, x, i) for i in range(_get_app_num_args(self.ref, x))]

    def decl(self, x) -> tuple[str, int]:
        """Name and kind of what a term applies."""
        d = _get_app_decl(self.ref, x)
        i = _get_ast_id(self.ref, _func_decl_to_ast(self.ref, d))
        if i not in self.names:
            f = z3.FuncDeclRef(d, self.ctx)
            self.keep.append(f)
            self.names[i] = f.name(), f.kind()
        return self.names[i]

    def pred(self, x, decls: dict) -> str | None:
        name, kind = self.decl(x) if self.is_app(x) else ("", None)
        return name if kind == z3.Z3_OP_UNINTERPRETED and name in decls else None

    def slot(self, x):
        """A plain variable becomes its number. Anything else has to be rewritten on use."""
        return _get_index_value(self.ref, x) if _get_ast_kind(self.ref, x) == z3.Z3_VAR_AST else x

    def conjuncts(self, x) -> list:
        out, stack = [], [x]
        while stack:
            x = stack.pop()
            kind = self.decl(x)[1] if self.is_app(x) else None
            if kind == z3.Z3_OP_AND:
                stack.extend(reversed(self.children(x)))
            elif kind != z3.Z3_OP_TRUE:
                out.append(x)
        return out

    def mentions(self, x, decls: dict, plain: set[int]) -> bool:
        """Is a predicate used inside? `plain` is shared between calls, because clauses repeat large parts."""
        stack = [x]
        while stack:
            x = stack.pop()
            i = _get_ast_id(self.ref, x)
            if i in plain:
                continue
            plain.add(i)
            if _get_ast_kind(self.ref, x) == z3.Z3_QUANTIFIER_AST:
                stack.append(_get_quantifier_body(self.ref, x))
            elif self.is_app(x):
                if self.pred(x, decls):
                    return True  # the caller gives up here, so `plain` is not used again
                stack.extend(self.children(x))
        return False


def index_terms(e: z3.ExprRef, most: int = 40) -> list[z3.ExprRef]:
    """The whole-number keys at which arrays are read or written inside `e`.

    Fixed positions are left out, except zero: they are nearly always the
    letters of an error message, and there are hundreds of those.
    """
    terms, seen, stack, out = _Terms(e.ctx), set(), [e.as_ast()], {}
    while stack and len(out) < most:
        x = stack.pop()
        i = _get_ast_id(terms.ref, x)
        if i in seen or not terms.is_app(x):
            continue
        seen.add(i)
        parts = terms.children(x)
        stack.extend(parts)
        if len(parts) > 1 and terms.decl(x)[1] in (z3.Z3_OP_SELECT, z3.Z3_OP_STORE):
            key = z3.z3._to_expr_ref(parts[1], e.ctx)
            if z3.is_int(key) and (not z3.is_int_value(key) or key.as_long() == 0):
                out[key.get_id()] = key
    return list(out.values())


class _Clause:
    """A clause taken apart once, so that each use only has to fill in names."""

    def __init__(self, whole: z3.ExprRef, terms: _Terms, decls: dict, plain: set[int]):
        self.whole = whole  # keeps every part below alive
        bound = z3.is_quantifier(whole)
        n = whole.num_vars() if bound else 0
        self.sorts = [whole.var_sort(i) for i in range(n)]
        inner = whole.body() if bound else whole
        body, self.head = (inner.arg(0), inner.arg(1)) if z3.is_implies(inner) else (None, inner)
        self.plain, self.preds = [], []
        for c in terms.conjuncts(body.as_ast()) if body is not None else []:
            name = terms.pred(c, decls)
            if name:
                self.preds.append((name, [terms.slot(a) for a in terms.children(c)]))
                if decls[name] is None:
                    decls[name] = z3.z3._to_expr_ref(c, whole.ctx).decl()
            elif terms.mentions(c, decls, plain):
                raise TooComplex("predicate used inside a formula")
            else:
                self.plain.append(terms.slot(c))
        self.links = [terms.slot(a) for a in terms.children(self.head.as_ast())] if terms.is_app(self.head.as_ast()) else []
        # What holds for this transaction because it happens on Ethereum.
        self.real = [(i, [f for f in (s.accessor(0, j) for j in range(s.constructor(0).arity())) if f.name() in NEVER_ZERO])
                     for i, s in enumerate(self.sorts) if s.name() == "tx_type"]


def parse(query: str) -> System:
    ctx = z3.Context()
    clauses = list(z3.parse_smt2_string(query, ctx=ctx))
    decls: dict[str, z3.FuncDeclRef] = {}
    for m in re.finditer(r"\(declare-fun\s+(\|[^|]*\||\S+)\s", query):
        decls[m.group(1).strip("|")] = None  # type: ignore[assignment]

    system, terms = System(ctx, [], decls, {}), _Terms(ctx)
    plain: set[int] = set()  # parts already known to mention no predicate
    for whole in clauses:
        clause = _Clause(whole, terms, decls, plain)
        name = None if z3.is_false(clause.head) else terms.pred(clause.head.as_ast(), decls)
        if name:
            decls[name] = clause.head.decl()
            if name not in system.args:
                system.args[name] = _arg_names(whole, clause.links)
        elif not z3.is_false(clause.head):
            raise TooComplex("unexpected clause head")
        system.rules.append(Rule(clause, tuple(p for p, _ in clause.preds), name))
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


def _arg_names(clause: z3.ExprRef, head: list) -> list[str]:
    """Readable argument names, e.g. `total_3_1` in the clause becomes `total`."""
    n = clause.num_vars() if z3.is_quantifier(clause) else 0
    raw = []
    for i, a in enumerate(head):
        name = clause.var_name(n - 1 - a) if isinstance(a, int) else f"arg{i}"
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
    """Builds the checks a set of invariants must pass.

    A contract needs hundreds of thousands of small terms, so this part talks
    to Z3's C interface directly. `alive` keeps every term from being freed.
    """

    def __init__(self, system: System, invariants: dict[str, object], goals: dict[str, object] | None = None):
        self.s = system
        self.inv = invariants
        self.goals = goals or invariants  # how an invariant is written where it has to be shown
        self.fresh = 0
        self.steps = 0
        self.counts: dict[str, Counter] = {}
        self.by_head: dict[str, list[Rule]] = {}
        for r in system.rules:
            if r.head:
                self.by_head.setdefault(r.head, []).append(r)
        self.ref = system.ctx.ref()
        self.alive = z3.AstVector(ctx=system.ctx)
        self.true, self.false = (self._own(z3.BoolVal(v, system.ctx)) for v in (True, False))
        self.zero = self._own(z3.IntVal(0, system.ctx))
        self.bool = z3.BoolSort(system.ctx)

    def _keep(self, ast):
        core.Z3_ast_vector_push(self.ref, self.alive.vector, ast)
        return ast

    def _own(self, e: z3.ExprRef):
        """The same for a Python term, which must not be freed before it is stored."""
        return self._keep(e.as_ast())

    def _wrap(self, ast) -> z3.ExprRef:
        return z3.z3._to_expr_ref(ast, self.s.ctx)

    @staticmethod
    def _array(asts: list):
        return (z3.Ast * len(asts))(*asts)

    def _and(self, parts: list):
        return self._keep(core.Z3_mk_and(self.ref, len(parts), self._array(parts)))

    def _equal(self, a, b):
        return self._keep(core.Z3_mk_eq(self.ref, a, b))

    def _open(self, rule: Rule):
        """The clause with fresh names: plain conditions, predicates used, and a way to fill in the rest."""
        self.steps += 1
        if self.steps > MAX_UNFOLD:
            raise TooComplex("the contract has too many paths")
        c = rule.clause
        consts = [self._const(s) for s in c.sorts]
        consts.reverse()  # the solver counts variables from the innermost
        names, n = self._array(consts), len(consts)

        def fill(slot):
            if isinstance(slot, int):
                return consts[slot]
            return self._keep(core.Z3_substitute_vars(self.ref, slot, n, names)) if n else slot

        plain = []
        for i, fields in c.real:
            tx = self._array([consts[n - 1 - i]])
            for f in fields:
                value = self._keep(core.Z3_mk_app(self.ref, f.ast, 1, tx))
                plain.append(self._keep(core.Z3_mk_gt(self.ref, value, self.zero)))
        plain += [fill(e) for e in c.plain]
        return plain, [(name, [fill(a) for a in args]) for name, args in c.preds], c, fill

    def _expand(self, name: str, args: list):
        if name in self.inv:
            return self._own(self.inv[name]([self._wrap(a) for a in args]))
        root, shared = self.scope[-1]
        if root[name] <= 1:
            # At most one use per execution, so all paths may share one copy.
            if name not in shared:
                decl = self.s.decls[name]
                on, consts = self._const(self.bool), [self._const(decl.domain(i)) for i in range(len(args))]
                shared[name] = on, consts
                self.side.append(self._keep(core.Z3_mk_implies(self.ref, on, self._options(name, consts))))
            on, consts = shared[name]
            return self._and([on, *[self._equal(a, c) for a, c in zip(args, consts)]])
        # Used repeatedly (a helper called twice): this use gets its own copy.
        self.scope.append((self._uses(name), {}))
        try:
            return self._options(name, args)
        finally:
            self.scope.pop()

    def _options(self, name: str, args: list):
        options = []
        for rule in self.by_head.get(name, []):
            plain, preds, clause, fill = self._open(rule)
            links = [self._equal(a, fill(b)) for a, b in zip(args, clause.links)]
            options.append(self._and([*links, *plain, *[self._expand(*p) for p in preds], self.true]))
        options.append(self.false)
        return self._keep(core.Z3_mk_or(self.ref, len(options), self._array(options)))

    def _const(self, sort):
        self.fresh += 1
        return self._keep(core.Z3_mk_const(self.ref, core.Z3_mk_string_symbol(self.ref, f"v{self.fresh}"), sort.ast))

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
        plain, preds, clause, fill = self._open(rule)
        assumed = [*plain, *[self._expand(*p) for p in preds]]
        return [self._wrap(e) for e in (*assumed, *self.side)], self._wrap(fill(clause.head.as_ast()))

    def obligations(self):
        """Each yielded formula must be unsatisfiable."""
        for rule in self.s.rules:
            if rule.head is None or rule.head in self.inv:
                yield self.obligation(rule)

    def obligation(self, rule: Rule):
        goal, head = self.step(rule)
        if rule.head is not None:
            goal.append(z3.Not(self.goals[rule.head](head.children())))
        return rule.head or "rule", z3.And(*goal, self._wrap(self.true))
