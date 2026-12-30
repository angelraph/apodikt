"""The easier form of a proof step must never refute something that can happen."""
import random

import pytest
import z3

from apodikt import formula

NAMES = ("a", "b", "c")


def tree(rng, depth, keys=()):
    """A random formula over two mappings and three numbers, with `forall` in any position."""
    if depth == 0:
        def number():
            pick = rng.random()
            if pick < 0.5:
                return ["at", rng.choice(("m", "n")), rng.choice([*NAMES, *keys, *keys])]
            return rng.choice([*NAMES, *keys, "0", "1", "2"])
        return [rng.choice(("<", "<=", "=")), number(), number()]
    op = rng.choice(("and", "or", "not", "=>", "forall", "forall"))
    if op == "forall" and len(keys) < 2:
        k = f"k{len(keys)}"
        return ["forall", k, tree(rng, depth - 1, (*keys, k))]
    parts = 1 if op == "not" else 2
    return [op if op != "forall" else "and", *(tree(rng, depth - 1, keys) for _ in range(parts))]


@pytest.mark.parametrize("seed", range(150))
def test_the_easier_form_only_assumes_less(seed):
    rng, ctx = random.Random(seed), z3.Context()
    array = z3.ArraySort(z3.IntSort(ctx), z3.IntSort(ctx))
    env = {**{n: z3.Int(n, ctx) for n in NAMES}, "m": z3.Const("m", array), "n": z3.Const("n", array)}
    known, shown = tree(rng, 3), tree(rng, 2)
    try:
        whole = z3.And(formula.build(known, env, ctx, {}), z3.Not(formula.build(shown, env, ctx, {})))
        each = formula.Instances(ctx)
        easier = z3.And(formula.build(known, env, ctx, {}, each.assumed), z3.Not(formula.build(shown, env, ctx, {}, each.refuted)))
    except formula.BadFormula:
        pytest.skip("not a formula")
    easier = z3.And(easier, *each.facts([env["a"], env["b"]]))
    solver = z3.Solver(ctx=ctx)
    solver.set("timeout", 2000)
    solver.add(easier)
    if solver.check() == z3.unsat:
        solver.reset()
        solver.add(whole)
        assert solver.check() != z3.sat, (known, shown)


def test_the_easier_form_is_strong_enough_for_an_ordinary_step():
    ctx = z3.Context()
    array = z3.ArraySort(z3.IntSort(ctx), z3.IntSort(ctx))
    m, x = z3.Const("m", array), z3.Int("x", ctx)
    rule = formula.read("(forall k (>= (at m k) 0))")
    each = formula.Instances(ctx)
    before = formula.build(rule, {"m": m}, ctx, {}, each.assumed)
    after = formula.build(rule, {"m": z3.Store(m, x, m[x] + 1)}, ctx, {}, each.refuted)
    solver = z3.Solver(ctx=ctx)
    solver.add(before, z3.Not(after), *each.facts([x]))
    assert solver.check() == z3.unsat
