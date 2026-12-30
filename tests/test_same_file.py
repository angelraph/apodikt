"""Answers are collected and checked in parallel, and two of them can need the same file."""
import threading
from pathlib import Path

import pytest

from apodikt import ledger
from corpus import source

ADDRESS = "0x" + "1" * 40


@pytest.fixture
def written(monkeypatch):
    """Hold both writers until each has written its part, and note where they wrote."""
    gate, write, paths = threading.Barrier(2, timeout=10), Path.write_bytes, []

    def slow(self, raw):
        write(self, raw)
        paths.append(self)
        gate.wait()

    monkeypatch.setattr(Path, "write_bytes", slow)
    return paths


def both(work):
    def one():
        try:
            work()
        except OSError:
            pass  # Windows locks a file that is being replaced; the paths tell us enough

    threads = [threading.Thread(target=one) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()


def test_two_miners_with_the_same_proof(tmp_path, written):
    book = ledger.Ledger(tmp_path)
    both(lambda: book.keep({"task": "t", "verdict": "HOLDS"}))
    assert len(set(written)) == 2


def test_two_checks_of_the_same_contract(tmp_path, written, monkeypatch):
    monkeypatch.setattr(source, "CACHE", tmp_path)
    monkeypatch.setattr(source, "_download", lambda url: b"contract A {}")
    both(lambda: source.fetch(ADDRESS, "A"))
    assert len(set(written)) == 2
