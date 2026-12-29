"""Answers jobs from a front desk (see neurons/desk.py).

    python -m neurons.worker --network test --netuid N --wallet apodikt/desk --desk http://HOST:8092

Give it a hotkey of its own. A hotkey has one record on chain, so sharing it with
`neurons.miner` would wipe that miner's seals for the round.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import urllib.error
import urllib.request

from apodikt import certificate, solver

from .desk import Refused, apart, build, seal_of, slot_of

log = logging.getLogger("worker")
SECONDS = 420  # for one job, all attempts together


def ask(url: str, body: dict | None = None, seconds: float = 20) -> dict:
    raw = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(url, raw, {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=seconds) as r:
            return json.loads(r.read(4_000_000))
    except urllib.error.HTTPError as err:
        return json.loads(err.read(10_000))


def solve(job: dict) -> dict | None:
    """Try harder each time, and only return what the real judge accepts."""
    task = build(job)
    for attempt, seconds in enumerate((40, 90, 180)):
        cert = solver.solve(task, tries=5000, seconds=seconds, seed=attempt)
        if cert and certificate.judge(task, cert)["ok"]:
            return cert
    return None


async def run(args) -> None:
    import bittensor as bt

    from apodikt import chain

    wallet = bt.Wallet(args.wallet, **({"path": args.wallet_path} if args.wallet_path else {}))
    hotkey = wallet.hotkey.ss58_address
    tried: set[int] = set()
    log.info("answering jobs as %s", hotkey)
    while True:
        try:
            jobs = (await asyncio.to_thread(ask, f"{args.desk}/open"))["jobs"]
        except (OSError, ValueError, KeyError) as err:
            log.warning("desk not reachable: %s", err)
            await asyncio.sleep(10)
            continue
        job = next((j for j in jobs if j["id"] not in tried), None)
        if job is None:
            await asyncio.sleep(2)
            continue
        tried.add(job["id"])
        log.info("job %s: %s | %s", job["id"], job["contract"], job["rule"])
        try:
            cert = await asyncio.to_thread(apart, solve, job, seconds=SECONDS)
            if cert is None:
                log.info("  no answer")
                continue
            async with chain.connect(args.network) as net:
                sealed = await chain.seal(net, wallet, args.netuid, {slot_of(job["id"]): seal_of(hotkey, job["id"], cert)})
            if not sealed.success:
                log.warning("  not sealed: %s", sealed.message)
                continue
            log.info("  %s sealed in %s", cert["verdict"], sealed.extrinsic_id)
            said = await asyncio.to_thread(ask, f"{args.desk}/{job['id']}/answer", {"hotkey": hotkey, "certificate": cert}, 400)
            log.info("  desk: %s", said.get("reason") or said.get("error"))
        except Refused as err:
            log.info("  %s", err)
        except (OSError, ValueError, bt.BittensorError) as err:
            log.warning("  failed: %s", str(err)[:200])


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--network", default="test")
    p.add_argument("--netuid", type=int, required=True)
    p.add_argument("--wallet", required=True, help="WALLET/HOTKEY")
    p.add_argument("--wallet-path", help="wallet folder (default: ~/.bittensor/wallets)")
    p.add_argument("--desk", required=True, help="web address of the front desk")
    args = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    asyncio.run(run(args))


if __name__ == "__main__":
    main()
