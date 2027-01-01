"""Where a validator finds certificates: its inbox, the miner's address, another validator's inbox."""
import threading
from functools import partial
from types import SimpleNamespace

import pytest

pytest.importorskip("bittensor", reason="needs the Bittensor SDK")

from apodikt import certificate, inbox, ledger, score  # noqa: E402
from neurons.miner import Miner, Vault  # noqa: E402
from neurons.validator import Validator  # noqa: E402

ME = "5" + "A" * 47
CERT = {"task": "t1", "verdict": "HOLDS", "invariants": [{"state": "x >= 0"}]}
SEAL = SimpleNamespace(hotkey=ME, slot=0, block=1,
                       commitment=score.commitment(ME, 7, "t1", "HOLDS", certificate.digest(CERT)))
MEMBERS = {ME: SimpleNamespace(registered=5)}


def validator(folder, history=None):
    v = Validator.__new__(Validator)  # no wallet and no chain: only the collecting part
    v.args, v.ledger, v.inbox = SimpleNamespace(history=history), ledger.Ledger(folder), inbox.Inbox(folder)
    return v


def open_to_the_world(v, folder):
    handler = type("Handler", (inbox.Records,), {"inbox": v.inbox})
    server = inbox.Server(("127.0.0.1", 0), partial(handler, directory=str(folder)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_port}"


def test_two_validators_see_the_same_answers_when_only_one_was_handed_them(tmp_path):
    first = validator(tmp_path / "a")
    server, url = open_to_the_world(first, tmp_path / "a")
    try:
        second = validator(tmp_path / "b", history=url)
        first.inbox.open(7, [SEAL])
        assert second.collect(7, [SEAL], MEMBERS, {}) == []
        assert inbox.deliver(url, 7, ME, 0, certificate.canonical(CERT)) == 200
        found = first.collect(7, [SEAL], MEMBERS, {})
        first.inbox.close()
        assert found and found == second.collect(7, [SEAL], MEMBERS, {})
        assert found[0]["digest"] == certificate.digest(CERT) and found[0]["registered"] == 5
        assert second.ledger.certificate(found[0]["digest"]) == CERT
    finally:
        server.shutdown()
        server.server_close()


def test_a_dead_or_lying_address_does_not_stop_a_handed_in_answer(tmp_path):
    v = validator(tmp_path)
    v.inbox.open(7, [SEAL])
    v.inbox.put(7, ME, 0, certificate.canonical(CERT))
    assert len(v.collect(7, [SEAL], MEMBERS, {ME: "http://127.0.0.1:9"})) == 1


def test_a_miner_without_a_port_hands_in_after_the_deadline(tmp_path):
    import asyncio

    from apodikt.params import deadline

    v = validator(tmp_path / "v")
    server, url = open_to_the_world(v, tmp_path / "v")
    m = Miner.__new__(Miner)
    m.args, m.hotkey, m.vault = SimpleNamespace(validator=[url, "http://127.0.0.1:9"]), ME, Vault(tmp_path / "m")
    m.vault.put(7, 0, CERT)
    m.vault.block = deadline(7)

    async def play():
        job = asyncio.create_task(m.hand_in(7))
        await asyncio.sleep(1.5)
        assert v.inbox.get(7, ME, 0) is None  # nothing leaves the miner before the deadline
        m.vault.block = deadline(7) + 3
        await asyncio.sleep(1.5)              # the inbox is not open yet, so it tries again
        v.inbox.open(7, [SEAL])
        for _ in range(100):
            if v.inbox.get(7, ME, 0):
                break
            await asyncio.sleep(0.2)
        m.vault.block = deadline(7) + 50      # the round is over; the other validator never answered
        await asyncio.wait_for(job, 30)

    try:
        asyncio.run(play())
        assert v.inbox.get(7, ME, 0) == CERT
    finally:
        server.shutdown()
        server.server_close()


def test_a_restarted_miner_keeps_the_answers_it_sealed(tmp_path):
    m = Miner.__new__(Miner)
    m.hotkey, m.known, m.vault = ME, {}, Vault(tmp_path)
    m.vault.put(7, 0, CERT)
    m.vault.put(7, 1, CERT)                          # a different rule sits in this slot
    m.vault.path(7, 2).write_text('{"task": "t')     # the computer went off while writing
    assert m.kept(7, ["t1", "t2", "t3"]) == {0: SEAL.commitment}
    assert m.known == {"t1": CERT}
    assert m.kept(8, ["t1"]) == {}


def test_a_lost_connection_does_not_end_the_miner(monkeypatch):
    import asyncio

    from neurons import miner

    m, tries = Miner.__new__(Miner), []
    m.args = SimpleNamespace(rounds=0)

    async def run():
        tries.append(1)
        if len(tries) < 3:
            raise ConnectionError("gone")

    async def at_once(seconds):
        pass

    m.run = run
    monkeypatch.setattr(miner.asyncio, "sleep", at_once)
    asyncio.run(m.keep_going())
    assert len(tries) == 3
