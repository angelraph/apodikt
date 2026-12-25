"""Everything Apodikt reads from or writes to Bittensor."""
from __future__ import annotations

import ipaddress
from dataclasses import dataclass

import bittensor as bt
from bittensor import storage as st

MAX_NEURONS = 4096  # sanity bound only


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


def _raw32(fields) -> str | None:
    """The sealed hash, if the commitment is exactly one 32-byte value."""
    if len(fields) != 1 or not isinstance(fields[0], dict):
        return None
    (kind, value), = fields[0].items()
    if kind != "Raw32":
        return None
    if isinstance(value, str) and value.startswith("0x"):
        raw = bytes.fromhex(value[2:])
    elif isinstance(value, str):
        raw = value.encode()
    else:
        raw = bytes(value[0] if len(value) == 1 and not isinstance(value, bytes) else value)
    return raw.hex() if len(raw) == 32 else None


async def sealed(view, netuid: int, hotkeys: list[str], slots: list[int]) -> list[Sealed]:
    """Commitments as they stood at this view's block."""
    wanted = [(h, s) for h in hotkeys for s in slots]
    out = []
    for i in range(0, len(wanted), 400):
        part = wanted[i : i + 400]
        rows = await view.query_batch(st.Commitments.ChannelCommitmentOf, [[netuid, h, s] for h, s in part])
        for (hotkey, slot), row in zip(part, rows):
            if row is None:
                continue
            value = _raw32(list((row.get("info") or {}).get("fields") or []))
            if value:
                out.append(Sealed(hotkey, slot, int(row["block"]), value))
    return out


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


async def seal(chain, wallet, netuid: int, slot: int, commitment: str):
    intent = bt.SetChannelCommitment(netuid=netuid, channel=slot, data=commitment, encoding="hex")
    return await chain.execute(intent, wallet)


async def announce(chain, wallet, netuid: int, ip: str, port: int):
    return await chain.execute(bt.ServeAxon(netuid=netuid, ip=ip, port=port), wallet)


async def set_weights(chain, wallet, netuid: int, weights: dict[int, int]):
    uids = sorted(weights)
    return await chain.execute(bt.SetWeights(netuid=netuid, uids=uids, weights=[weights[u] for u in uids]), wallet)
