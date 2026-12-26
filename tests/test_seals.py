"""Reading sealed answers back from the chain, including records written to cause trouble."""
import asyncio

import pytest

chain = pytest.importorskip("apodikt.chain", reason="needs the Bittensor SDK")
H = [f"{i:02x}" * 32 for i in range(9)]


class Fake:
    """A chain that remembers every version of each hotkey's record."""

    def __init__(self, versions):  # {hotkey: [(block, fields)]}
        self.versions, self.asked = versions, 0

    async def at(self, block):
        fake = self

        class View:
            async def query_batch(self, _, keys):
                fake.asked += 1
                out = []
                for _netuid, hotkey in keys:
                    past = [(b, f) for b, f in fake.versions.get(hotkey, []) if b <= block]
                    out.append({"block": past[-1][0], "info": {"fields": past[-1][1]}} if past else None)
                return out

        return View()


def read(versions, since=100, until=200):
    fake = Fake(versions)
    found = asyncio.run(chain.sealed(fake, 1, list(versions), [0, 1, 2, 3, 4, 5, 200], since, until))
    return {(s.hotkey, s.slot): (s.block, s.commitment) for s in found}, fake


@pytest.mark.parametrize("n", range(1, 8))
def test_a_record_survives_the_round_trip(n):
    seals = {(200 if i == 6 else i): H[i] for i in range(n)}
    assert chain.unpack(chain.pack(seals)) == seals


def test_adding_an_answer_keeps_the_time_of_earlier_ones():
    found, _ = read({"a": [(110, chain.pack({0: H[0]})), (120, chain.pack({0: H[0], 2: H[2]})), (150, chain.pack({0: H[0], 2: H[2], 1: H[1]}))]})
    assert found == {("a", 0): (110, H[0]), ("a", 1): (150, H[1]), ("a", 2): (120, H[2])}


def test_a_changed_or_withdrawn_answer_loses_its_time():
    found, _ = read({"a": [(110, chain.pack({0: H[0], 1: H[1]})), (120, chain.pack({0: H[5]})), (130, chain.pack({0: H[0], 1: H[1]}))]})
    assert found == {("a", 0): (130, H[0]), ("a", 1): (130, H[1])}


def test_only_this_round_counts():
    old = [(90, chain.pack({0: H[0]}))]
    assert read({"a": old})[0] == {}
    assert read({"a": [*old, (105, chain.pack({0: H[0], 1: H[1]}))]})[0] == {("a", 0): (105, H[0]), ("a", 1): (105, H[1])}
    assert read({"a": [(110, chain.pack({0: H[0]})), (201, chain.pack({0: H[1]}))]})[0] == {("a", 0): (110, H[0])}


def test_many_updates_cannot_keep_a_validator_busy():
    _, fake = read({"a": [(100 + i, chain.pack({0: H[0]})) for i in range(90)]})
    assert fake.asked == chain.MAX_UPDATES


@pytest.mark.parametrize("fields", [
    [], [None], ["Raw33"], [{"Raw33": "0x" + "zz" * 33}], [{"Raw33": "0x00"}], [{"Raw33": 7}], [{"Raw33": [999] * 33}],
    [{"Raw32": "0x" + H[0]}], [{"RawX": "a"}], [{"Raw": "a"}], [{"BlakeTwo256": H[0]}], [{"Raw33": "a", "Raw1": "b"}],
    [{"TimelockEncrypted": {"encrypted": "0x00", "reveal_round": 1}}],
])
def test_junk_records_are_ignored(fields):
    assert chain.unpack(fields) == {}
    assert read({"a": [(110, fields)]})[0] == {}


def test_bytes_the_sdk_shows_as_text_are_read():
    raw = "A" * 33
    assert chain.unpack([{"Raw33": raw}]) == {65: raw[1:].encode().hex()}
    assert chain.unpack([{"Raw33": (tuple(raw.encode()),)}]) == chain.unpack([{"Raw33": raw}])
