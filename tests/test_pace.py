"""The checking time of a round, with a clock that only moves when a check runs."""
from apodikt import pace

GOOD = {"ok": True, "reason": "fine"}


class World:
    def __init__(self, needs, last=()):
        self.now, self.needs, self.log, self.said = 0.0, needs, [], []
        self.pace = pace.Pace(self.check, last=last, say=self.said.append, clock=lambda: self.now)

    def check(self, a, limit):
        need = self.needs[a["hotkey"], a["slot"]]
        self.log.append((a["hotkey"], a["slot"]))
        self.now += min(need, limit)
        return dict(GOOD) if need < limit else {"ok": False, "undecided": True, "reason": "checker ran out of time"}


def batch(*keys):
    return [{"hotkey": h, "slot": s} for h, s in keys]


def test_a_slow_correct_answer_gets_a_long_try_after_the_quick_ones():
    keys = [("slow", 0), ("quick", 1)]
    w = World({keys[0]: 300, keys[1]: 5})
    assert [r["ok"] for r in w.pace.judge(batch(*keys))] == [True, True]
    assert w.log == [keys[0], keys[1], keys[0]]
    assert any("second try took 300 s" in line for line in w.said)


def test_endless_answers_cannot_hold_up_the_next_round():
    keys = [(f"bad{n}", s) for n in range(5) for s in range(6)]
    w = World(dict.fromkeys(keys, 10**9))
    for n in range(5):
        out = w.pace.judge(batch(*keys[6 * n:6 * n + 6]))
        assert all(r["undecided"] and not r["ok"] for r in out)
    assert w.now <= pace.ROUND_SECONDS


def test_an_honest_slow_answer_is_finished_beside_a_flood():
    flood = [("bad", s) for s in range(6)]
    honest = ("good", 9)
    w = World({**dict.fromkeys(flood, 10**9), honest: 170})
    assert w.pace.judge(batch(*flood, honest))[-1]["ok"]


def test_long_tries_leave_time_for_later_answers():
    flood, later = [("bad", s) for s in range(6)], ("good", 0)
    w = World({**dict.fromkeys(flood, 10**9), later: 20})
    w.pace.judge(batch(*flood))
    assert w.now <= pace.SECOND_UNTIL
    assert w.pace.judge(batch(later))[0]["ok"]


def test_a_hotkey_that_was_slow_lately_waits():
    w = World({("bad", 0): 10**9, ("good", 1): 200}, last={"bad"})
    assert w.pace.judge(batch(("bad", 0), ("good", 1)))[1]["ok"]
    assert w.log == [("good", 1), ("bad", 0), ("good", 1), ("bad", 0)]


def test_results_keep_the_order_of_the_batch_with_several_workers():
    answers = batch(*[("h", s) for s in range(12)])
    p = pace.Pace(lambda a, limit: {"ok": a["slot"] % 2 == 0, "slot": a["slot"]}, workers=3)
    assert [r["slot"] for r in p.judge(answers)] == list(range(12))
