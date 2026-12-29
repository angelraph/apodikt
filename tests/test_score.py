import random

from apodikt import rounds
from apodikt.score import PRICE_CAP, U16, UNIT, Answer, commitment, price, settle, weights


def a(who, block=1, verdict="HOLDS", valid=True, size=10, task="t"):
    return Answer(who, task, verdict, block, size, "d", valid)


def test_earliest_valid_answer_takes_the_whole_task():
    r = settle({"t": 0}, [a("late", 9), a("first", 3), a("invalid", 1, valid=False)], "b")
    assert r.paid == {"first": UNIT} and r.burned == 0


def test_break_beats_an_earlier_proof_and_raises_an_alarm():
    r = settle({"t": 0}, [a("prover", 1), a("breaker", 9, "BROKEN")], "b")
    assert r.paid == {"breaker": UNIT} and r.alarms == ("t",) and r.settled == {"t": "BROKEN"}


def test_unsolved_tasks_burn_and_get_dearer_up_to_a_cap():
    assert settle({"t": 0}, [], "b").burned == UNIT
    assert price(1) > price(0) and price(10_000) == PRICE_CAP


def test_weights_are_exact_and_order_free():
    answers = [a(f"m{i}", i, task=f"t{i % 5}") for i in range(20)]
    tasks = {f"t{i}": i for i in range(6)}
    uids = {f"m{i}": i + 1 for i in range(20)}
    base = weights([settle(tasks, answers, "b")], uids)
    assert sum(base.values()) == U16
    for seed in range(20):
        shuffled = random.Random(seed).sample(answers, len(answers))
        assert weights([settle(tasks, shuffled, "b")], uids) == base


def test_departed_miner_is_burned():
    assert weights([settle({"t": 0}, [a("gone")], "b")], {}) == {0: U16}


def test_commitment_is_bound_to_every_field():
    base = ["hk", 1, "t", "HOLDS", "d"]
    seen = {commitment(*base)}
    for i, other in enumerate(["hk2", 2, "t2", "BROKEN", "d2"]):
        seen.add(commitment(*[other if i == j else v for j, v in enumerate(base)]))
    assert len(seen) == 6


def test_round_selection_changes_with_the_beacon_and_drops_solved():
    corpus = [f"t{i}" for i in range(40)]
    pool = {t: 0 for t in corpus}
    first = rounds.pick(corpus, pool, "a")
    assert first != rounds.pick(corpus, pool, "b") and len(first) == 6
    pool = rounds.after(pool, first, {first[0]: "HOLDS"})
    assert first[0] not in pool and pool[first[1]] == 1


def test_extra_hotkeys_do_not_help_in_an_exact_tie():
    crowd = [Answer(f"s{i}", "t", "HOLDS", 5, 10, "d", True, registered=200 + i) for i in range(20)]
    older = Answer("older", "t", "HOLDS", 5, 10, "d", True, registered=100)
    assert all(settle({"t": 0}, [older, *crowd], f"b{n}").paid == {"older": UNIT} for n in range(50))


def test_a_rule_about_money_pays_more():
    tasks = {"t": 0, "u": 1}
    plain, rich = settle(tasks, [a("x")], "b"), settle(tasks, [a("x")], "b", {"t": 3, "u": 2})
    assert plain.paid == {"x": UNIT} and rich.paid == {"x": 3 * UNIT}
    assert rich.burned == 2 * plain.burned and price(99, 4) == 4 * PRICE_CAP
