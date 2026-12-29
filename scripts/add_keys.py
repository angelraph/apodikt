"""Make working keys and give each a place on the subnet, with one password.

    python scripts/add_keys.py --netuid 790 --wallet apodikt desk copycat forger second --stake second=0.1

It shows the price first and asks before it spends. Each key gets a random
secret that is saved only in its own file and never shown. These keys hold no
money. If one is lost, make another.
"""
from __future__ import annotations

import argparse
import asyncio
from types import SimpleNamespace

import bittensor as bt
from bittensor import storage as st

S = st.SubtensorModule


def unlocked(key, wallet: bt.Wallet) -> SimpleNamespace:
    return SimpleNamespace(coldkey=key, coldkeypub=key, hotkey=wallet.hotkey, hotkeypub=wallet.hotkey)


async def spend(args, ready: dict, todo: list[str], backed: str, amount: float) -> None:
    """Uses a new connection: the first one can go dead while it waits for a person to type."""
    print("Password accepted. Connecting.", flush=True)
    async with asyncio.timeout(300), bt.Subtensor(args.network) as net:
        for name in todo:
            price = int(await net.query(S.Burn, [args.netuid])) / 1e9
            if price > args.most:
                raise SystemExit(f"The price is now {price} test TAO, so {name} was left out.")
            result = await net.execute(bt.BurnedRegister(netuid=args.netuid), ready[name])
            print(f"{name}: {'has a place, ' + ready[name].hotkey.ss58_address if result.success else result.message}", flush=True)
        if backed:
            address = ready[backed].hotkey.ss58_address
            result = await net.execute(bt.AddStake(hotkey_ss58=address, netuid=args.netuid, amount_tao=amount, slippage_protection=False), ready[backed])
            print(f"stake on {backed}: {'ok' if result.success else result.message}", flush=True)


async def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("names", nargs="+", help="names for the new hotkeys")
    p.add_argument("--netuid", type=int, required=True)
    p.add_argument("--wallet", required=True)
    p.add_argument("--network", default="test")
    p.add_argument("--most", type=float, default=0.01, help="highest price for one place, in TAO")
    p.add_argument("--stake", default="", help="NAME=TAO: also put this much stake behind one key, so it can be a validator")
    args = p.parse_args()
    backed, _, amount = args.stake.partition("=")
    if args.network != "test":
        p.error("this script is for testnet only")

    if backed and (backed not in args.names or not 0 < float(amount) <= 1):
        p.error("--stake takes one of the names and at most 1 test TAO")
    wallets = {n: bt.Wallet(args.wallet, n) for n in args.names}
    owner = bt.Wallet(args.wallet)
    async with bt.Subtensor(args.network) as net:
        taken = {str(k) for _, k in await net.query_map(S.Keys, [args.netuid])}
        for name, w in wallets.items():
            if not w.hotkey_file.exists_on_device():
                w.create_new_hotkey(use_password=False, suppress=True)
                print(f"made the key {name}")
        todo = [n for n, w in wallets.items() if w.hotkey.ss58_address not in taken]
        if backed and int(await net.query(S.TotalHotkeyAlpha, [wallets[backed].hotkey.ss58_address, args.netuid]) or 0):
            backed = ""
        if not todo and not backed:
            print("All of them already have a place. Nothing was spent.")
            return
        price = int(await net.query(S.Burn, [args.netuid])) / 1e9
        free = int((await net.query(st.System.Account, [owner.coldkeypub.ss58_address]))["data"]["free"]) / 1e9
        print(f"\nWallet {owner.coldkeypub.ss58_address} has {free:.4f} test TAO.")
        print(f"One place on subnet {args.netuid} costs {price:.6f} test TAO now. The price can rise a little after each one.")
        print(f"This buys {len(todo)}: {', '.join(todo) or 'none'}. It stops if one costs more than {args.most} test TAO.")
        if backed:
            print(f"It also stakes {amount} test TAO on {backed}. Stake stays yours and can be taken back.")
    print()
    if input("Type yes to go on: ").strip().lower() != "yes":
        print("Nothing was spent.")
        return
    key = owner.unlock_coldkey()
    # Bittensor opens the key file again for every transaction, unless it gets the open key itself.
    ready = {n: unlocked(key, w) for n, w in wallets.items()}
    await spend(args, ready, todo, backed, float(amount or 0))
    print("Done.")


if __name__ == "__main__":
    asyncio.run(main())
