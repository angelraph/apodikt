"""Save finished checks from the front desk as data for the Real bugs page.

    python scripts/save_checks.py bzx=3,2 bec=4,5 smt=6,7

Each pair is NAME=BROKEN_CHECK,FIXED_CHECK. Nothing is written unless every check
is finished, has the verdict we expect and was made from the file in examples/bugs.
"""
import json
import sys
import urllib.request
from pathlib import Path

DESK = "https://apodikt.vercel.app/api/jobs"
ROOT = Path(__file__).resolve().parent.parent
KEEP = ("id", "created", "finished", "block", "sealed", "hotkey", "verdict", "rule", "statement", "contract", "result")


def load(number: str, name: str, verdict: str) -> dict:
    with urllib.request.urlopen(f"{DESK}/{number}", timeout=30) as r:
        job = json.load(r)
    kind = "broken" if verdict == "BROKEN" else "fixed"
    source = (ROOT / "examples" / "bugs" / f"{name}-{kind}.sol").read_text(encoding="utf8")
    if job.get("verdict") != verdict or job["source"].split() != source.split():
        sys.exit(f"check {number} is not a finished {verdict} answer for {name}-{kind}.sol")
    return job


out = {}
for pair in sys.argv[1:]:
    name, numbers = pair.split("=")
    bad, good = (load(n, name, v) for n, v in zip(numbers.split(","), ("BROKEN", "HOLDS"), strict=True))
    trace = bad["certificate"]["trace"]
    out[name] = {
        "broken": {k: bad[k] for k in KEEP} | {"calls": bad["calls"], "after": bad["after"], "trace": trace},
        "fixed": {k: good[k] for k in KEEP},
        "bytecode": bad["bytecode"],
    }
(ROOT / "site/src/data/bugs.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf8", newline="\n")
print("saved", ", ".join(out))
