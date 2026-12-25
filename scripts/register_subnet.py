"""Register the subnet as soon as the network has a free slot.

Bittensor lets one new subnet in every `NetworkRateLimit` blocks, for everybody
together (720 blocks on testnet, about 2.4 hours). This waits for the slot to
open, sends one registration, and waits for the next slot if somebody else was
faster. A registration the network turns away costs nothing.

    python scripts/register_subnet.py --wallet apodikt --hotkey owner

Your wallet password is asked for once, by Bittensor's own wallet code, and is
never stored. Stop at any time with Ctrl-C.

It cannot register twice: every attempt carries the same account nonce, and the
chain accepts each nonce once.
"""
from __future__ import annotations

import argparse
import asyncio
import http.client
import json
import time
from urllib.parse import urlsplit

import bittensor as bt
from bittensor import storage as st

S = st.SubtensorModule
RPC = {"test": "https://test.finney.opentensor.ai"}


def say(text: str) -> None:
    print(time.strftime("%H:%M:%S"), text, flush=True)


class Link:
    """One open connection to the chain, so that sending takes a single round trip."""

    def __init__(self, url: str):
        self.at = urlsplit(url)
        self.http = None

    def ask(self, method: str, params: list) -> dict:
        body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
        for last in (False, True):
            try:
                if self.http is None:
                    kind = http.client.HTTPSConnection if self.at.scheme == "https" else http.client.HTTPConnection
                    self.http = kind(self.at.hostname, self.at.port, timeout=10)
                self.http.request("POST", "/", body, {"Content-Type": "application/json", "User-Agent": "apodikt"})
                return json.loads(self.http.getresponse().read())
            except (OSError, http.client.HTTPException, ValueError):
                self.http = None
                if last:
                    raise ConnectionError(f"no answer to {method}") from None

    async def block(self) -> int:
        return int((await asyncio.to_thread(self.ask, "chain_getHeader", []))["result"]["number"], 16)


def number(key) -> int:
    return int(key[0] if isinstance(key, (list, tuple)) else key)


async def owned(net, address: str) -> list[int]:
    return sorted(number(k) for k, v in await net.query_map(S.SubnetOwner) if str(v) == address)


async def nonce_of(net, address: str) -> int:
    return int((await net.query(st.System.Account, [address]))["nonce"])


async def opens_at(net) -> int:
    last = int(await net.query(S.LastRateLimitedBlock, ["NetworkLastRegistered"]) or 0)
    return last + int(await net.query(S.NetworkRateLimit)) if last else 0


async def one_slot(net, link: Link, wallet, key, nonce: int, most: float) -> bool:
    """Wait for the next slot and try to take it. True when the registration is on chain."""
    opens, head, told = await opens_at(net), await net.block(), 0.0
    say(f"block {head:,}; the next slot opens at block {opens:,}, in about {max(0, opens - head) * 12 // 60} minutes")
    while head < opens - 6:
        await asyncio.sleep(min(30, (opens - head - 6) * 6))
        head = await net.block()
        if time.monotonic() - told > 900:
            told = time.monotonic()
            say(f"waiting, {opens - head:,} blocks to go")
    if await opens_at(net) != opens:
        return False

    cost = int((await asyncio.to_thread(link.ask, "subnetInfo_getLockCost", []))["result"]) / 1e9
    if cost > most:
        raise SystemExit(f"The price is now {cost} TAO, above your limit of {most}. Nothing was sent.")
    call = await net.compose(st_call(wallet.hotkeypub.ss58_address))

    async def signed() -> str:
        raw, _ = await net._substrate.sign_extrinsic(call, key, nonce=nonce, period=64)
        return "0x" + bytes(raw).hex()

    ready = await signed()
    say(f"price {cost} TAO; ready, signed and waiting for block {opens:,}")
    # A transaction is checked against the block after the current one.
    while (head := await link.block()) < opens - 1:
        await asyncio.sleep(0.2)

    accepted, give_up = False, max(head, opens) + 3
    while head < give_up:
        reply = await asyncio.to_thread(link.ask, "author_submitExtrinsic", [ready])
        if "result" in reply:
            say(f"sent at block {head:,}: {reply['result']}")
            accepted = True
            break
        say(f"block {head:,}: not accepted yet ({str(reply['error'].get('data') or reply['error'].get('message'))[:90]})")
        ready = await signed()  # a refused transaction is remembered, so sign a fresh one
        head = await link.block()
        if await opens_at(net) != opens:
            break
    until = await net.block() + (5 if accepted else 1)
    while await net.block() <= until:
        if await nonce_of(net, key.ss58_address) > nonce:
            return True
        await asyncio.sleep(2)
    return await nonce_of(net, key.ss58_address) > nonce


def st_call(hotkey: str):
    from bittensor import calls

    return calls.SubtensorModule.register_network(hotkey=hotkey)


async def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--wallet", required=True)
    p.add_argument("--hotkey", required=True)
    p.add_argument("--wallet-path", default="~/.bittensor/wallets")
    p.add_argument("--network", default="test", help="test, or the ws:// address of a private chain")
    p.add_argument("--most", type=float, default=1.0, help="highest price to pay, in TAO")
    p.add_argument("--slots", type=int, default=10, help="how many slots to try for")
    args = p.parse_args()
    if args.network not in RPC and not args.network.startswith("ws://127.0.0.1"):
        p.error("this script is for testnet or a private chain only")
    link = Link(RPC.get(args.network) or args.network.replace("ws://", "http://"))

    wallet = bt.Wallet(args.wallet, args.hotkey, path=args.wallet_path)
    address = wallet.coldkeypub.ss58_address
    say(f"wallet {address}")
    async with bt.Subtensor(args.network) as net:
        if mine := await owned(net, address):
            raise SystemExit(f"This wallet already owns subnet {mine}. Nothing was sent.")
        nonce = await nonce_of(net, address)
    key = wallet.unlock_coldkey()
    say(f"unlocked. It will spend at most {args.most} test TAO plus a small fee, once.")

    tried = 0
    while tried < args.slots:
        try:
            async with bt.Subtensor(args.network) as net:
                done = await nonce_of(net, address) > nonce or await one_slot(net, link, wallet, key, nonce, args.most)
                if done:
                    mine = await owned(net, address)
                    if mine:
                        say(f"DONE. Your NetUID is {mine[-1]}.")
                    else:
                        say("The transaction is on chain but no subnet is listed yet. Do not run this again; check first.")
                    return
                tried += 1
                say("Somebody else took that slot. Nothing was spent.")
        except (OSError, asyncio.TimeoutError, bt.BittensorError) as err:
            say(f"connection problem ({type(err).__name__}: {str(err)[:80]}); trying again")
            await asyncio.sleep(5)
    say("No slot after all tries. Nothing was spent.")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nStopped.")
