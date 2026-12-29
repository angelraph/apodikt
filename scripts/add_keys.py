"""Make working keys and give each a place on the subnet, with one password.

    python scripts/add_keys.py --netuid 790 --wallet apodikt desk copycat forger

It shows the price first and asks before it spends. Each key gets a random
secret that is saved only in its own file and never shown. These keys hold no
money. If one is lost, make another.
"""
from __future__ import annotations

import argparse
import asyncio

import bittensor as bt
from bittensor import storage as st

S = st.SubtensorModule


async def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("names", nargs="+", help="names for the new hotkeys")
    p.add_argument("--netuid", type=int, required=True)
    p.add_argument("--wallet", required=True)
    p.add_argument("--network", default="test")
    p.add_argument("--most", type=float, default=0.01, help="highest price for one place, in TAO")
    args = p.parse_args()
    if args.network != "test":
        p.error("this script is for testnet only")

    wallets = {n: bt.Wallet(args.wallet, n) for n in args.names}
    owner = bt.Wallet(args.wallet)
    async with bt.Subtensor(args.network) as net:
        taken = {str(k) for _, k in await net.query_map(S.Keys, [args.netuid])}
        for name, w in wallets.items():
            if not w.hotkey_file.exists_on_device():
                w.create_new_hotkey(use_password=False, suppress=True)
                print(f"made the key {name}")
        todo = [n for n, w in wallets.items() if w.hotkey.ss58_address not in taken]
        if not todo:
            print("All of them already have a place. Nothing was spent.")
            return
        price = int(await net.query(S.Burn, [args.netuid])) / 1e9
        free = int((await net.query(st.System.Account, [owner.coldkeypub.ss58_address]))["data"]["free"]) / 1e9
        print(f"\nWallet {owner.coldkeypub.ss58_address} has {free:.4f} test TAO.")
        print(f"One place on subnet {args.netuid} costs {price:.6f} test TAO now. The price can rise a little after each one.")
        print(f"This buys {len(todo)}: {', '.join(todo)}. It stops if one costs more than {args.most} test TAO.\n")
        if input("Type yes to go on: ").strip().lower() != "yes":
            print("Nothing was spent.")
            return
        owner.unlock_coldkey()
        for name in todo:
            price = int(await net.query(S.Burn, [args.netuid])) / 1e9
            if price > args.most:
                raise SystemExit(f"The price is now {price} test TAO, so {name} was left out.")
            result = await net.execute(bt.BurnedRegister(netuid=args.netuid), wallets[name])
            print(f"{name}: {'has a place, ' + wallets[name].hotkey.ss58_address if result.success else result.message}", flush=True)
    print("Done.")


if __name__ == "__main__":
    asyncio.run(main())
