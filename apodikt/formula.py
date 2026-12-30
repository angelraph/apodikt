"""The small language miners write invariants in.

Certificates are untrusted input. They never reach a solver as text: they are
parsed here into formulas over named contract variables. The one quantifier,
`(forall key fact)`, states a fact about every key of a mapping.
"""
from __future__ import annotations

import re

import z3

MAX_CHARS = 20_000
MAX_DEPTH = 60
MAX_DIGITS = 80
_TOKEN = re.compile(r"\s*([()]|[^\s()]+)")


class BadFormula(ValueError):
    pass


def read(text: str):
    if not isinstance(text, str) or len(text) > MAX_CHARS:
        raise BadFormula("formula missing or too long")
    tokens = _TOKEN.findall(text)
    stack: list[list] = [[]]
    for t in tokens:
        if t == "(":
            stack.append([])
            if len(stack) > MAX_DEPTH:
                raise BadFormula("formula nested too deeply")
        elif t == ")":
            if len(stack) < 2:
                raise BadFormula("unbalanced parentheses")
            done = stack.pop()
            stack[-1].append(done)
        else:
            stack[-1].append(t)
    if len(stack) != 1 or len(stack[0]) != 1:
        raise BadFormula("expected exactly one expression")
    return stack[0][0]


class Instances:
    """Replaces `forall` by plain facts about single keys.

    A fact that must be refuted fails for some key, so that key gets a name.
    A fact that is assumed is only used for the keys that matter. That assumes
    less than the original, so whatever is refuted this way is refuted for good.
    """

    MOST = 1500

    def __init__(self, ctx: z3.Context):
        self.ctx, self.keys, self.waiting, self.made = ctx, [], [], 0

    def _name(self, prefix: str, sort):
        self.made += 1
        return z3.Const(f"{prefix}!{self.made}", sort)

    def assumed(self, positive: bool, fact):
        if positive:
            mark = self._name("each", z3.BoolSort(self.ctx))
            self.waiting.append((mark, fact, set()))
            return mark
        self.keys.append(self._name("key", z3.IntSort(self.ctx)))
        return fact(self.keys[-1])

    def refuted(self, positive: bool, fact):
        return self.assumed(not positive, fact)

    def facts(self, more=()) -> list[z3.ExprRef]:
        """What the assumed facts say about every named key, and about the keys in `more`."""
        out, busy = [], True
        while busy:
            busy = False
            for mark, fact, done in list(self.waiting):
                for key in [*self.keys, *more]:
                    if key.get_id() not in done and len(out) < self.MOST:
                        done.add(key.get_id())
                        out.append(z3.Implies(mark, fact(key)))
                        busy = True
        return out


def build(tree, env: dict[str, z3.ExprRef], ctx: z3.Context, accessors: dict, each=None) -> z3.ExprRef:
    """`each` is one of the two methods of `Instances`; without it `forall` stays as it is."""
    e = _build(tree, env, ctx, accessors, each)
    if not z3.is_bool(e):
        raise BadFormula("an invariant must be true or false")
    return e


def _build(t, env, ctx, acc, each=None, positive=True):
    if isinstance(t, str):
        if t in env:
            return env[t]
        if t in ("true", "false"):
            return z3.BoolVal(t == "true", ctx)
        if re.fullmatch(r"\d+", t) and len(t) <= MAX_DIGITS:
            return z3.IntVal(int(t), ctx)
        raise BadFormula(f"unknown name {t[:40]!r}")
    if not t or not isinstance(t[0], str):
        raise BadFormula("expected an operator")
    if t[0] == "forall":
        if len(t) != 3 or not isinstance(t[1], str) or not re.fullmatch(r"[a-z]\w{0,15}", t[1]) or t[1] in env:
            raise BadFormula("write (forall key fact) with a new key name")
        if each:
            def fact(value):
                body = _build(t[2], {**env, t[1]: value}, ctx, acc, each, positive)
                _bools([body])
                return body

            return each(positive, fact)
        key = z3.Int(f"key!{t[1]}", ctx)
        body = _build(t[2], {**env, t[1]: key}, ctx, acc)
        _bools([body])
        return z3.ForAll([key], body)
    op = t[0]
    if op in ("and", "or", "not", "=>"):
        flipped = len(t) - 1 if op == "not" else op == "=>" and 1  # how many of the first parts are denied
        xs = [_build(x, env, ctx, acc, each, positive != (i < flipped)) for i, x in enumerate(t[1:])]
    else:
        xs = [_build(x, env, ctx, acc) for x in t[1:]]
    try:
        return _apply(op, xs, acc)
    except (z3.Z3Exception, IndexError, TypeError, AttributeError) as err:
        raise BadFormula(f"bad use of {op[:40]!r}") from err


def _ints(xs):
    if not xs or not all(z3.is_int(x) for x in xs):
        raise BadFormula("expected integers")


def _bools(xs):
    if not xs or not all(z3.is_bool(x) for x in xs):
        raise BadFormula("expected true/false values")


def _apply(op, xs, acc):
    if op in ("and", "or", "not", "=>"):
        _bools(xs)
        if op == "and":
            return z3.And(*xs)
        if op == "or":
            return z3.Or(*xs)
        if op == "not" and len(xs) == 1:
            return z3.Not(xs[0])
        if op == "=>" and len(xs) == 2:
            return z3.Implies(xs[0], xs[1])
    elif op in ("<", "<=", ">", ">=") and len(xs) == 2:
        _ints(xs)
        a, b = xs
        return {"<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b}[op]
    elif op == "=" and len(xs) == 2 and xs[0].sort() == xs[1].sort():
        return xs[0] == xs[1]
    elif op in ("+", "*"):
        _ints(xs)
        out = xs[0]
        for x in xs[1:]:
            out = out + x if op == "+" else out * x
        return out
    elif op == "-":
        _ints(xs)
        if len(xs) <= 2:
            return -xs[0] if len(xs) == 1 else xs[0] - xs[1]
    elif op in ("div", "mod") and len(xs) == 2:
        _ints(xs)
        return xs[0] / xs[1] if op == "div" else xs[0] % xs[1]
    elif op == "ite" and len(xs) == 3 and z3.is_bool(xs[0]) and xs[1].sort() == xs[2].sort():
        return z3.If(xs[0], xs[1], xs[2])
    elif op == "at" and len(xs) == 2:  # mapping or array element
        base = xs[0]
        if base.sort().kind() == z3.Z3_DATATYPE_SORT:
            base = base.sort().accessor(0, 0)(base)
        return z3.Select(base, xs[1])
    elif op == "len" and len(xs) == 1 and xs[0].sort().kind() == z3.Z3_DATATYPE_SORT:
        return xs[0].sort().accessor(0, 1)(xs[0])
    elif op.startswith(".") and len(xs) == 1 and op[1:] in acc:  # struct or tx field
        return acc[op[1:]](xs[0])
    raise BadFormula(f"operator {op[:40]!r} is not allowed here")
