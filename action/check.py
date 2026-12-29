"""Ask the subnet about every rule written next to the code.

A rule is a comment inside the contract it is about:

    /// @custom:apodikt total(balances) == totalSupply
    /// @custom:apodikt (address a) balances[a] <= totalSupply

Needs nothing but Python. The check fails if a rule breaks. A rule that nobody
could settle in time is a warning, because it says nothing about safety.
"""
from __future__ import annotations

import glob
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

RULE = re.compile(r"^\s*(?:///|\*|/\*\*)\s*@custom:apodikt\s+(.+?)\s*(?:\*/\s*)?$")
PARAMS = re.compile(r"^\(((?:\s*\w[\w\[\]]*\s+\w+\s*,?)+)\)\s*(.+)$")
CONTRACT = re.compile(r"^\s*(?:abstract\s+)?contract\s+([A-Za-z_]\w*)")
WAIT = 11 * 60


def rules(source: str) -> list[dict]:
    """Every rule in a file, with its line and the contract around it."""
    out, name = [], None
    for number, line in enumerate(source.splitlines(), 1):
        if m := CONTRACT.match(line):
            name = m[1]
        elif m := RULE.match(line):
            p = PARAMS.match(m[1])
            params, rule = (p[1].strip(), p[2]) if p else ("", m[1])
            out.append({"line": number, "contract": name, "params": params, "rule": rule.rstrip(";").strip()})
    return out


def ask(desk: str, path: str = "", body: dict | None = None) -> dict:
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(f"{desk}/api/jobs{path}", data, {"Content-Type": "application/json", "User-Agent": "apodikt-action"})
    try:
        with urllib.request.urlopen(request, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as err:
        try:
            return {"error": json.load(err).get("error") or f"HTTP {err.code}"}
        except ValueError:
            return {"error": f"HTTP {err.code}"}
    except OSError as err:
        return {"error": f"could not reach the desk: {err}"}


def note(kind: str, file: str, line: int, text: str) -> None:
    text = text.replace("%", "%25").replace("\r", " ").replace("\n", " ")
    print(f"::{kind} file={file},line={line},title=Apodikt::{text}", flush=True)


def main() -> int:
    desk = os.environ.get("APODIKT_DESK", "https://apodikt.vercel.app").rstrip("/")
    files = sorted({f for p in os.environ.get("APODIKT_FILES", "**/*.sol").split() for f in glob.glob(p, recursive=True)})
    waiting, table, bad = [], [], False
    for file in files:
        with open(file, encoding="utf-8") as f:
            source = f.read()
        for r in rules(source):
            if not r["contract"]:
                note("error", file, r["line"], "Put this rule inside the contract it is about.")
                bad = True
                continue
            said = ask(desk, body={"source": source, "contract": r["contract"], "rule": r["rule"], "params": r["params"], "statement": ""})
            if "id" not in said:
                note("warning", file, r["line"], f"Not checked: {said.get('error')}")
                table.append((r["rule"], "Not checked", said.get("error", "")))
                continue
            waiting.append((file, r, said["id"]))
            print(f"{file}:{r['line']} {r['rule']} -> {desk}/r/{said['id']}", flush=True)
    if not waiting and not table and not bad:
        print("No rules found. Write one as a comment inside a contract: /// @custom:apodikt total(balances) == totalSupply")
        return 0
    end = time.time() + WAIT
    for file, r, number in waiting:
        link, job = f"{desk}/r/{number}", {}
        while time.time() < end:
            job = ask(desk, f"/{number}")
            if job.get("state") in ("done", "undecided"):
                break
            time.sleep(5)
        verdict = job.get("verdict")
        if verdict == "BROKEN":
            bad = True
            note("error", file, r["line"], f"This rule breaks. See the transactions: {link}")
        elif verdict != "HOLDS":
            note("warning", file, r["line"], f"Not settled, so this says nothing about safety: {link}")
        table.append((r["rule"], {"HOLDS": "Proven", "BROKEN": "Broken"}.get(verdict, "Not settled"), link))
    for rule, verdict, where in table:
        print(f"{verdict:12} {rule}  {where}")
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a", encoding="utf-8") as f:
            f.write("### Apodikt\n\n| Rule | Answer | Evidence |\n|---|---|---|\n")
            f.writelines(f"| `{rule.replace('|', chr(92) + '|')}` | {verdict} | {where} |\n" for rule, verdict, where in table)
    return int(bad)


if __name__ == "__main__":
    sys.exit(main())
