"""Is this computer ready to mine? Checks it, practises on a real rule and says what to do next.

    python -m neurons.join

It costs nothing and changes nothing on chain. It never asks for a password.
"""
from __future__ import annotations

import argparse
import asyncio
import os
import sys
import time
from pathlib import Path

import corpus
from apodikt import chain, history, inbox

VALIDATOR = "http://91.90.80.176:8090"
NOBODY = "5" + "A" * 47


def say(good: bool | None, text: str) -> bool:
    print({True: "  ok    ", False: "  STOP  ", None: "  note  "}[good] + text, flush=True)
    return good is not False


def machine() -> bool:
    cores = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count() or 1
    say(True if cores >= 4 else None, f"{cores} processor cores" + ("" if cores >= 4 else ". It works, but 4 or more find answers faster"))
    try:
        pages = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") / 1e9
        say(True if pages >= 3.5 else None, f"{pages:.1f} GB of memory" + ("" if pages >= 3.5 else ". Start the miner with --solvers 1"))
    except (ValueError, OSError, AttributeError):
        pass
    return True


def validator(url: str) -> list[dict]:
    """The validator must be readable, and it must take answers from here."""
    try:
        rounds = history.published(url, "answers/rounds")
    except OSError as err:
        say(False, f"the validator at {url} cannot be reached from here: {err}")
        return []
    say(True, f"the validator answers, with {len(rounds)} settled rounds")
    code = inbox.deliver(url, 1, NOBODY, 0, b"{}")  # round 1 is long over, so the right answer is "not open"
    if not say(code == 409, "answers can be handed in from here, no open port needed" if code == 409
               else f"the validator does not take answers from here (code {code}). A firewall or proxy may be in the way"):
        return []
    return rounds


def practise(rounds: list[dict], count: int) -> bool:
    from .miner import attempt

    rules = history.settled(rounds, count)
    for n, (task_id, verdict) in enumerate(rules, 1):
        task = corpus.entries()[task_id]
        print(f"  ...   practice {n} of {len(rules)}: {task.get('contract', 'a contract')} from Ethereum mainnet. This can take a few minutes", flush=True)
        began = time.monotonic()
        cert = attempt(task_id, 0)
        took = time.monotonic() - began
        if cert:
            words = "proved it always holds" if cert["verdict"] == "HOLDS" else "found the transactions that break it"
            say(cert["verdict"] == verdict, f"{words} in {took:.0f} seconds, and the real judge accepted it")
            return cert["verdict"] == verdict
        say(None, f"no answer after {took:.0f} seconds. That happens, trying another")
    return say(False, "no practice rule was answered. Please tell us: https://github.com/angelraph/apodikt/issues")


async def place(network: str, netuid: int, wallet: str, folder: str | None) -> bool | None:
    """Does the wallet's hotkey have a place on the subnet? None if Bittensor cannot be reached."""
    import bittensor as bt

    name, _, hotkey = wallet.partition("/")
    root = Path(folder or "~/.bittensor/wallets").expanduser()
    try:
        async with chain.connect(network) as net:
            block = await net.block()
            say(True, f"Bittensor {network} network answers, block {block}")
            if not (root / name / "hotkeys" / hotkey).is_file():
                say(None, f"no wallet called {wallet} yet")
                return False
            address = bt.Wallet(wallet, **({"path": folder} if folder else {})).hotkey.ss58_address
            found = (await chain.members(await net.at(block), netuid)).get(address)
    except Exception as err:  # the library raises many kinds
        say(False, f"Bittensor {network} network: {type(err).__name__}: {str(err)[:200]}")
        return None
    if found:
        return say(True, f"{wallet} has place {found.uid} on subnet {netuid}")
    say(None, f"{wallet} has no place on subnet {netuid} yet")
    return False


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--network", default="test")
    p.add_argument("--netuid", type=int, default=790)
    p.add_argument("--wallet", default="miner/default", help="WALLET/HOTKEY")
    p.add_argument("--wallet-path", help="wallet folder (default: ~/.bittensor/wallets)")
    p.add_argument("--validator", default=VALIDATOR, metavar="URL")
    p.add_argument("--practice", type=int, default=3, help="how many settled rules to try at most, 0 for none")
    args = p.parse_args()

    print("\nYour computer")
    machine()
    print("\nThe subnet")
    rounds = validator(args.validator)
    member = asyncio.run(place(args.network, args.netuid, args.wallet, args.wallet_path))
    if not rounds or member is None:
        return 1
    if args.practice:
        print("\nPractice. These rules are already settled, so this earns nothing")
        if not practise(rounds, args.practice):
            return 1

    name, _, hotkey = args.wallet.partition("/")
    python = f"{os.path.relpath(sys.prefix)}/bin"
    print("\nYour computer is ready. Next:")
    if not member:
        print(f"""
  1. Make a wallet, if you have none. Write its recovery words on paper and show them to nobody:
     {python}/btcli wallet create --wallet {name} --wallet-hotkey {hotkey}

  2. Get a little test TAO from the Bittensor Discord, then take a place. It shows the price and asks first:
     {python}/btcli subnets register --netuid {args.netuid} --network {args.network} --wallet {name} --wallet-hotkey {hotkey}

  3. Start mining:""")
    extra = f" --wallet-path {args.wallet_path}" if args.wallet_path else ""
    print(f"     {python}/python -m neurons.miner --network {args.network} --netuid {args.netuid} "
          f"--wallet {args.wallet} --validator {args.validator}{extra}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
