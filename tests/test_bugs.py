"""Three famous token losses, rebuilt: the bug is found and the fix is proven."""
from pathlib import Path

import pytest

from apodikt import certificate, solver
from apodikt.encode import compile_task, with_rule

FOLDER = Path(__file__).parents[1] / "examples/bugs"


@pytest.mark.parametrize("name, contract", [("bzx", "IToken"), ("bec", "BecToken"), ("smt", "SmtToken")])
@pytest.mark.parametrize("version, verdict", [("broken", "BROKEN"), ("fixed", "HOLDS")])
def test_bug_is_found_and_fix_is_proven(name, contract, version, verdict):
    source = (FOLDER / f"{name}-{version}.sol").read_text()
    task = compile_task(with_rule(source, contract, "total(balances) == totalSupply"), contract)
    answers = (solver.solve(task, tries=5000, seconds=90, seed=n) for n in range(3))
    found = next(a for a in answers if a)
    assert found["verdict"] == verdict and certificate.judge_safely(task, found)["ok"]
