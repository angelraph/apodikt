"""The GitHub check: finds rules in comments and fails only when one breaks."""
import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("check", Path(__file__).parent.parent / "action" / "check.py")
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)

TOKEN = """
contract Token {
    /// @custom:apodikt total(balances) == totalSupply
    mapping(address => uint256) public balances;
    /// @custom:apodikt (address a) balances[a] <= totalSupply;
    uint256 public totalSupply;
}
/** @custom:apodikt (x + y) == z */
"""


def test_finds_rules_and_their_contract():
    a, b, c = check.rules(TOKEN)
    assert a == {"line": 3, "contract": "Token", "params": "", "rule": "total(balances) == totalSupply"}
    assert (b["params"], b["rule"]) == ("address a", "balances[a] <= totalSupply")
    assert (c["params"], c["rule"]) == ("", "(x + y) == z")


@pytest.mark.parametrize("answers, code", [(("HOLDS", "HOLDS"), 0), (("HOLDS", None), 0), (("BROKEN", "HOLDS"), 1)])
def test_only_a_break_fails_the_check(tmp_path, monkeypatch, answers, code):
    (tmp_path / "T.sol").write_text(TOKEN.split("/** ")[0])
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "out.md"))
    sent = []

    def ask(desk, path="", body=None):
        if body:
            sent.append(body)
            return {"id": len(sent)}
        verdict = answers[int(path[1:]) - 1]
        return {"state": "done", "verdict": verdict} if verdict else {"state": "undecided"}

    monkeypatch.setattr(check, "ask", ask)
    assert check.main() == code
    assert [b["contract"] for b in sent] == ["Token", "Token"]
    assert (tmp_path / "out.md").read_text().count("| `") == 2
