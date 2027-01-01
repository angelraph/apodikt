"""Run real rounds with an honest miner and two cheats on a local chain.

Start a chain first (needs Docker):

    docker run -d --name apodikt-chain -p 127.0.0.1:9966:9944 ghcr.io/raofoundation/subtensor-localnet:testnet False

Then:

    python scripts/devnet.py --rounds 2

This is a private chain with worthless coins, but nothing in the protocol is
stubbed: real extrinsics, real solving, real judging, real weights.

  honest   runs neurons/miner.py unchanged
  copycat  copies the honest miner's sealed hash, then its certificates
  forger   seals an empty "proof" for every task before anyone else
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
# Real 12 second blocks, with shorter rounds than testnet. Set before the protocol is imported.
TIMING = {"APODIKT_ROUND_BLOCKS": "80", "APODIKT_COMMIT_BLOCKS": "60", "APODIKT_REVEAL_BLOCKS": "10"}
for name, value in TIMING.items():
    os.environ.setdefault(name, value)

import bittensor as bt  # noqa: E402
from bittensor import storage as st  # noqa: E402
from bittensor.keyfiles import Keypair  # noqa: E402

import corpus  # noqa: E402
from apodikt import certificate, chain, ledger, score  # noqa: E402
from apodikt.history import published  # noqa: E402
from apodikt.params import deadline, round_of, start  # noqa: E402
from neurons.miner import Vault, serve  # noqa: E402

RECORDS = "http://127.0.0.1:8190"
HERE = "127.0.0.2"  # this machine too; the chain refuses 127.0.0.1


class Dev:
    """The chain's built-in rich account."""

    coldkey = coldkeypub = hotkey = Keypair.create_from_uri("//Alice")


async def send(net, intent, wallet, what: str):
    for _ in range(6):  # a busy block can turn a transaction away
        try:
            result = await net.execute(intent, wallet)
        except bt.BittensorError as err:
            result = None
            print(f"{what}: {str(err)[:120]}; trying again", flush=True)
        if result and result.success:
            break
        await asyncio.sleep(4)
    if result is None:
        raise SystemExit(1)
    print(f"{what}: {'ok' if result.success else result.message}", flush=True)
    if not result.success:
        raise SystemExit(1)
    return result


async def setup(net, folder: Path) -> tuple[int, dict]:
    wallets = {}
    for name in ("validator", "honest", "copycat", "forger"):
        w = bt.Wallet(name, "default", path=str(folder))
        if not w.coldkey_file.exists_on_device():
            w.create_new_coldkey(use_password=False, suppress=True)
            w.create_new_hotkey(suppress=True)
        wallets[name] = w
        await send(net, bt.Transfer(dest_ss58=w.coldkeypub.ss58_address, amount_tao=20_000 if name == "validator" else 100), Dev, f"fund {name}")
    before = {int(k[0] if isinstance(k, (list, tuple)) else k) for k, _ in await net.query_map(st.SubtensorModule.NetworksAdded, [])}
    await send(net, bt.RegisterSubnet(), wallets["validator"], "register subnet")
    after = {int(k[0] if isinstance(k, (list, tuple)) else k) for k, _ in await net.query_map(st.SubtensorModule.NetworksAdded, [])}
    netuid = max(after - before)
    print("netuid", netuid, flush=True)
    for name in ("honest", "copycat", "forger"):
        await send(net, bt.BurnedRegister(netuid=netuid), wallets[name], f"register {name}")
    for _ in range(40):
        result = await net.execute(bt.StartCall(netuid=netuid), wallets["validator"])
        if result.success:
            break
        await asyncio.sleep(3)
    print("start subnet:", "ok" if result.success else result.message, flush=True)
    hotkey = wallets["validator"].hotkey.ss58_address
    await send(net, bt.AddStake(hotkey_ss58=hotkey, netuid=netuid, amount_tao=1000, slippage_protection=False), wallets["validator"], "stake validator")
    return netuid, wallets


async def cheat(net, netuid: int, wallets: dict, folder: Path, rounds: int) -> None:
    """Both attackers, playing as hard as the protocol lets them."""
    forged, copied = Vault(folder / "forger"), Vault(folder / "copycat")
    serve(forged, 8193)
    serve(copied, 8192)
    await send(net, bt.ServeAxon(netuid=netuid, ip=HERE, port=8193), wallets["forger"], "announce forger")
    await send(net, bt.ServeAxon(netuid=netuid, ip=HERE, port=8192), wallets["copycat"], "announce copycat")
    honest = wallets["honest"].hotkey.ss58_address
    played, last = 0, -1
    while played < rounds + 1:
        block = await net.block()
        forged.block = copied.block = block
        now = round_of(block)
        if now == last or block >= deadline(now):
            await asyncio.sleep(1)
            continue
        last, played = now, played + 1
        history = [r for r in await asyncio.to_thread(published, RECORDS) if r["round"] < now]
        tasks = ledger.plan(corpus.at(now)[0], history, await chain.block_hash(net, start(now)))
        me = wallets["forger"].hotkey.ss58_address
        fakes, copies = {}, {}
        for slot, task in enumerate(tasks):
            cert = {"task": task, "verdict": "HOLDS", "invariants": [{"state": "true"}]}
            forged.put(now, slot, cert)
            fakes[slot] = score.commitment(me, now, task, "HOLDS", certificate.digest(cert))
        result = await chain.seal(net, wallets["forger"], netuid, fakes)
        if not result.success:
            raise SystemExit(f"the forger could not seal: {result.message}")
        print(f"round {now}: forger sealed {len(tasks)} fake proofs", flush=True)
        while (block := await net.block()) < deadline(now) - 3:
            found = {s.slot: s.commitment for s in await chain.sealed(net, netuid, [honest], list(range(len(tasks))), start(now), block)}
            if found != copies:
                copies = found
                result = await chain.seal(net, wallets["copycat"], netuid, copies)
                print(f"round {now}: copycat copied slots {sorted(copies)}: {'ok' if result.success else result.message}", flush=True)
            await asyncio.sleep(4)
        while (block := await net.block()) <= deadline(now) + 1:
            await asyncio.sleep(0.3)
        for slot in copies:  # the answers are public now; serve them as our own
            raw = (folder / "honest" / f"{now}-{slot}.json").read_bytes()
            copied.put(now, slot, json.loads(raw))
        forged.block = copied.block = block


async def ready(network: str) -> None:
    for _ in range(60):
        try:
            async with chain.connect(network) as net:
                if await net.block() > 2:
                    return
        except (bt.BittensorError, OSError):
            pass
        await asyncio.sleep(3)
    raise SystemExit(f"no chain at {network}")


async def main(args) -> None:
    folder = Path(args.folder).resolve()
    folder.mkdir(parents=True, exist_ok=True)
    os.environ["BT_WALLET_PASSWORD"] = ""
    await ready(args.network)
    async with chain.connect(args.network) as net:
        netuid, wallets = await setup(net, folder / "wallets")
        common = [sys.executable, "-m"]
        shared = ["--network", args.network, "--netuid", str(netuid), "--wallet-path", str(folder / "wallets")]
        logs = [open(folder / f"{n}.log", "w") for n in ("validator", "honest")]  # noqa: SIM115
        validator = subprocess.Popen([*common, "neurons.validator", *shared, "--wallet", "validator/default", "--records", str(folder / "records"),
                                      "--port", "8190", "--allow-private", "--rounds", str(args.rounds)], cwd=ROOT, stderr=logs[0], stdout=logs[0])
        for _ in range(60):  # it serves its records once it has the contracts
            try:
                await asyncio.to_thread(published, RECORDS)
                break
            except OSError:
                await asyncio.sleep(2)
        reach = [] if args.no_port else ["--ip", HERE, "--port", "8191"]
        honest = subprocess.Popen([*common, "neurons.miner", *shared, "--wallet", "honest/default", "--validator", RECORDS, *reach,
                                   "--answers", str(folder / "honest"), "--solvers", "3"], cwd=ROOT, stderr=logs[1], stdout=logs[1])
        try:
            job = asyncio.create_task(cheat(net, netuid, wallets, folder, args.rounds))
            while validator.poll() is None:
                if job.done() and job.exception():
                    raise job.exception()
                await asyncio.sleep(2)
            job.cancel()
            if validator.returncode:
                raise SystemExit(f"the validator stopped with an error; see {folder / 'validator.log'}")
            if honest.poll() is not None:
                raise SystemExit(f"the honest miner stopped early; see {folder / 'honest.log'}")
        finally:
            honest.terminate()
            validator.terminate()
        names = {w.hotkey.ss58_address: n for n, w in wallets.items()}
        totals: dict[str, int] = {}
        for r in ledger.Ledger(folder / "records").rounds():
            for a in r["answers"]:
                print(r["round"], names.get(a["hotkey"]), a["slot"], a["verdict"], a["result"]["reason"])
            for hotkey, amount in r["paid"].items():
                totals[names[hotkey]] = totals.get(names[hotkey], 0) + amount
        print("paid:", {n: totals.get(n, 0) / score.UNIT for n in ("honest", "copycat", "forger")})
        if not totals.get("honest") or totals.get("copycat") or totals.get("forger"):
            raise SystemExit("FAILED: the honest miner must be paid and the cheats must not")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--network", default="ws://127.0.0.1:9966")
    p.add_argument("--rounds", type=int, default=2)
    p.add_argument("--folder", default="devnet")
    p.add_argument("--no-port", action="store_true", help="the honest miner cannot be reached; it hands its answers in")
    asyncio.run(main(p.parse_args()))
