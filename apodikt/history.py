"""A validator's public rounds, as a miner reads them."""
from __future__ import annotations

import hashlib
import http.client
import json
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

AT_ONCE = 8


def _get(address: str, limit: int) -> bytes:
    try:
        with urllib.request.urlopen(address, timeout=20) as r:
            return r.read(limit)
    except http.client.HTTPException as err:  # cut off half way
        raise OSError(f"{address}: {err!r}") from err


def _record(raw: bytes, number: int) -> dict:
    try:
        record = json.loads(raw)
        if record["round"] == number:
            return record
    except (ValueError, KeyError, TypeError):
        pass
    raise OSError(f"round {number} did not arrive complete")


def published(url: str, folder: str | Path | None = None) -> list[dict]:
    """Every settled round, oldest first. They fix which tasks are open.

    A settled round never changes, so with a folder each one is downloaded once.
    """
    url = url.rstrip("/")
    names = sorted({int(n) for n in re.findall(r'href="(\d{1,12})\.json"', _get(f"{url}/rounds/", 4_000_000).decode())})
    kept = Path(folder) / hashlib.sha256(url.encode()).hexdigest()[:12] if folder else None
    if kept:
        kept.mkdir(parents=True, exist_ok=True)

    def one(number: int) -> dict:
        path = kept / f"{number}.json" if kept else None
        if path and path.exists():
            try:
                return _record(path.read_bytes(), number)
            except OSError:
                path.unlink()
        raw = _get(f"{url}/rounds/{number}.json", 8_000_000)
        record = _record(raw, number)
        if path:
            part = path.with_suffix(".part")
            part.write_bytes(raw)
            part.replace(path)
        return record

    with ThreadPoolExecutor(AT_ONCE) as pool:
        return list(pool.map(one, names))


def outcome(record: dict, hotkey: str) -> list[str]:
    """What became of one miner's answers, in plain words."""
    mine = [a for a in record["answers"] if a["hotkey"] == hotkey]
    if not mine:
        return []
    lines = []
    for a in sorted(mine, key=lambda a: a["slot"]):
        result = a.get("result") or {}
        if result.get("ok"):
            lines.append(f"slot {a['slot']}: correct")
        else:
            lines.append(f"slot {a['slot']}: not accepted, {str(result.get('reason') or 'it was not judged')[:160]}")
    paid = record["paid"].get(hotkey, 0)
    right = any((a.get("result") or {}).get("ok") for a in mine)
    lines.append("you were paid for this round" if paid else
                 "nothing paid: another miner was first, or the rule was already settled" if right else "nothing paid")
    return lines


def settled(rounds: list[dict], count: int) -> list[tuple[str, str]]:
    """The rules settled most recently, each with its verdict. Good for practice, because an answer surely exists."""
    out: dict[str, str] = {}
    for record in reversed(rounds):
        for task, verdict in record["settled"].items():
            out.setdefault(task, verdict)
        if len(out) >= count:
            break
    return list(out.items())[:count]
