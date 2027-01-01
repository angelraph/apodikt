"""A small server must survive a search or a check that eats all its memory."""
import os
import signal
import sys
import time

import pytest

import corpus
from apodikt import certificate
from neurons.desk import Refused, apart

linux = pytest.mark.skipif(sys.platform != "linux", reason="uses Linux process controls")


def die(*args):
    os.kill(os.getpid(), signal.SIGKILL)


def points():
    with open("/proc/self/oom_score_adj") as f:
        return int(f.read())


@linux
def test_a_killed_search_is_reported():
    with pytest.raises(Refused):
        apart(die, seconds=60)


@linux
def test_a_killed_search_costs_one_answer_and_not_the_miner(monkeypatch):
    pytest.importorskip("bittensor")
    from neurons import miner

    monkeypatch.setattr(miner, "answer", die)
    assert miner.attempt("any", 0) is None


@linux
def test_a_search_is_ended_before_the_service_that_started_it():
    assert apart(points, seconds=60) == 900 > points()


def hungry(*args):
    import time

    keep = bytearray(300_000_000)
    time.sleep(60)
    return len(keep)


@pytest.mark.skipif(sys.platform == "win32", reason="uses ps")
def test_a_search_that_grows_too_large_is_ended_from_outside(monkeypatch):
    """This is how it works on a Mac, which cannot limit a process itself."""
    from functools import partial

    monkeypatch.setattr(certificate, "MEMORY_BYTES", 200_000_000)
    monkeypatch.setattr(certificate, "limit_memory", lambda: None)
    monkeypatch.setattr(certificate, "wait", partial(certificate.wait, watch=True))
    began = time.monotonic()
    with pytest.raises(Refused):
        apart(hungry, seconds=50)
    assert time.monotonic() - began < 40


def test_only_a_few_compiled_contracts_are_kept():
    assert corpus.load.cache_info().maxsize <= 16


def test_a_new_rule_is_tried_before_one_that_beat_us():
    pytest.importorskip("bittensor")
    from neurons.miner import Miner

    me = Miner.__new__(Miner)
    me.known, me.tried = {"done": {}}, {"hard": 9, "done": 1, "once": 1}
    assert me.order(["hard", "once", "new", "done"]) == [3, 2, 1, 0]
