"""The comparison between computers forgives the order inside an `and`, and nothing else."""
import importlib.util
from pathlib import Path

import pytest

pytest.importorskip("z3")
spec = importlib.util.spec_from_file_location("same", Path(__file__).parents[1] / "scripts" / "same.py")
same = importlib.util.module_from_spec(spec)
spec.loader.exec_module(same)
A = "(assert (=> (and (= x 1) (and (= y 2) (p x y))) (q x)))"


def test_order_inside_an_and_is_forgiven():
    assert same.meaning(A) == same.meaning("(assert (=> (and (= y 2)\n (and (= x 1) (p x y))) (q x)))")


@pytest.mark.parametrize("other", [
    "(assert (=> (and (= x 1) (and (= y 3) (p x y))) (q x)))",
    "(assert (=> (and (= x 1) (and (= y 2) (p y x))) (q x)))",
    "(assert (=> (and (= x 1) (= y 2)) (q x)))",
    "(assert (=> (or (= x 1) (or (= y 2) (p x y))) (q x)))",
    "(assert (=> (q x) (and (= x 1) (and (= y 2) (p x y)))))",
])
def test_every_other_change_is_noticed(other):
    assert same.meaning(A) != same.meaning(other)
