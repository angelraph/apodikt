"""Everything Apodikt reads from or writes to Bittensor."""
from __future__ import annotations

import ipaddress
from dataclasses import dataclass

import bittensor as bt
from bittensor import storage as st

MAX_NEURONS = 4096  # sanity bound only
MAX_FIELDS = 3      # the chain's limit for one record
MAX_UPDATES = 12    # versions of one record we look at; a round needs 7 at most


@dataclass(frozen=True)
class Member:
    hotkey: str
    uid: int
    registered: int


@dataclass(frozen=True)
class Sealed:
    hotkey: str
    slot: int
    block: int
    commitment: str  # 64 hex characters


def connect(network: str):
    """Use as `async with connect("test") as chain`."""
    return bt.Subtensor(network)


async def block_hash(chain, block: int) -> str:
    """Only the hash. Reading the whole block needs old state, which ordinary nodes discard."""
    found = await chain._block_hash(block)
    if not found:
        raise RuntimeError(f"block {block} is not available")
    return found


async def members(view, netuid: int) -> dict[str, Member]:
    keys = await view.query_map(st.SubtensorModule.Keys, [netuid])
    since = {int(uid): int(b) for uid, b in await view.query_map(st.SubtensorModule.BlockAtRegistration, [netuid])}
    found = sorted((int(uid), str(hotkey)) for uid, hotkey in keys)[:MAX_NEURONS]
    return {hotkey: Member(hotkey, uid, since.get(uid, 0)) for uid, hotkey in found}


def pack(seals: dict[int, str]) -> list[dict[str, str]]:
    """One record for the chain: each seal is a slot number and its 32-byte hash."""
    raw = b"".join(bytes([slot]) + bytes.fromhex(h) for slot, h in sorted(seals.items()))
    parts = [raw[i : i + 128] for i in range(0, len(raw), 128)]
    if len(parts) > MAX_FIELDS:
        raise ValueError("too many seals for one record")
    return [{f"Raw{len(p)}": "0x" + p.hex()} for p in parts]


def unpack(fields) -> dict[int, str]:
    """The seals in a record. Anything that is not exactly that counts as none:
    a miner can write whatever it likes here."""
    raw = b""
    for field in fields:
        if not isinstance(field, dict) or len(field) != 1:
            return {}
        (kind, value), = field.items()
        if not kind.startswith("Raw") or not kind[3:].isdigit():
            return {}
        size = int(kind[3:])
        if isinstance(value, str):
            try:
                part = bytes.fromhex(value[2:]) if value.startswith("0x") and len(value) == 2 + 2 * size else value.encode()
            except ValueError:
                return {}
        else:
            try:
                part = bytes(value[0] if len(value) == 1 and not isinstance(value, bytes) and not isinstance(value[0], int) else value)
            except (TypeError, ValueError):
                return {}
        if len(part) != size:
            return {}
        raw += part
    if len(raw) % 33:
        return {}
    out: dict[int, str] = {}
    for i in range(0, len(raw), 33):
        out.setdefault(raw[i], raw[i + 1 : i + 33].hex())
    return out


async def sealed(chain, netuid: int, hotkeys: list[str], slots: list[int], since: int, until: int) -> list[Sealed]:
    """Seals as they stood at block `until`, each with the block it first appeared in.

    A hotkey has one record, and every update replaces it. So we step back
    through the earlier versions, to `since` at most. A seal keeps its time only
    while it stays in the record unchanged.
    """
    wanted = set(slots)
    final: dict[str, dict[int, str]] = {}
    first: dict[tuple[str, int], int] = {}
    kept: dict[str, set[int]] = {}
    steps = dict.fromkeys(hotkeys, 0)
    ask = dict.fromkeys(hotkeys, until)
    while ask:
        block = max(ask.values())
        group = [h for h, b in ask.items() if b == block]
        view = await chain.at(block)
        for i in range(0, len(group), 400):
            part = group[i : i + 400]
            rows = await view.query_batch(st.Commitments.CommitmentOf, [[netuid, h] for h in part])
            for hotkey, row in zip(part, rows):
                del ask[hotkey]
                written = int(row["block"]) if row else -1
                if written < since:
                    continue
                found = {s: h for s, h in unpack(list((row.get("info") or {}).get("fields") or [])).items() if s in wanted}
                if hotkey not in final:
                    final[hotkey], kept[hotkey] = found, set(found)
                kept[hotkey] = {s for s in kept[hotkey] if found.get(s) == final[hotkey][s]}
                for s in kept[hotkey]:
                    first[hotkey, s] = written
                steps[hotkey] += 1
                if kept[hotkey] and written > since and steps[hotkey] < MAX_UPDATES:
                    ask[hotkey] = written - 1
    return [Sealed(h, s, first[h, s], final[h][s]) for h in hotkeys if h in final for s in sorted(final[h])]


async def endpoints(view, netuid: int, hotkeys: list[str], allow_private: bool = False) -> dict[str, str]:
    """Where each miner says it serves certificates. Private addresses are
    refused, so a miner cannot aim validators at their own internal network."""
    rows = await view.query_batch(st.SubtensorModule.Axons, [[netuid, h] for h in hotkeys])
    out = {}
    for hotkey, row in zip(hotkeys, rows):
        if not row or not int(row.get("port") or 0):
            continue
        ip = ipaddress.ip_address(int(row["ip"]))
        if not ip.is_global and not allow_private:
            continue
        host = f"[{ip}]" if ip.version == 6 else str(ip)
        out[hotkey] = f"http://{host}:{int(row['port'])}"
    return out


async def seal(chain, wallet, netuid: int, seals: dict[int, str]):
    """Publish every seal of the round so far. Signed by the hotkey, and free."""
    call = bt.calls.Commitments.set_commitment(netuid=netuid, info={"fields": [pack(seals)]})
    return await chain.submit_call(call, wallet, signer="hotkey")


async def announce(chain, wallet, netuid: int, ip: str, port: int):
    return await chain.execute(bt.ServeAxon(netuid=netuid, ip=ip, port=port), wallet)


async def set_weights(chain, wallet, netuid: int, weights: dict[int, int]):
    uids = sorted(weights)
    return await chain.execute(bt.SetWeights(netuid=netuid, uids=uids, weights=[weights[u] for u in uids]), wallet)
