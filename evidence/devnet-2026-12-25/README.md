# Two rounds on a private Bittensor chain, 25 December 2026

One validator, one honest miner and two cheats, all run by us on a private Subtensor chain with worthless coins. This is not testnet. The programs, transactions, solving and judging were real; [this public run](https://github.com/angelraph/apodikt/actions/runs/51695757369) has the full log.

| Miner | Answers sealed | Shares paid |
|---|---|---|
| Honest | 10 | 10 |
| Copycat: seals the honest miner's hash as its own | 10 | 0 |
| Forger: seals an empty proof for every task first | 12 | 0 |

One task went unsolved in both rounds, so its share was burned each time.

Replay every judgement and weight yourself, with no wallet:

```bash
git checkout 51b49365069f44d88ec6d41fb8309ab7941b6bec   # the version that ran, with its task list
scripts/setup.sh
git checkout main -- evidence
APODIKT_ROUND_BLOCKS=3600 APODIKT_COMMIT_BLOCKS=2400 APODIKT_REVEAL_BLOCKS=120 \
  .venv/bin/apodikt recompute evidence/devnet-2026-12-25
```

Expected: `2 rounds replayed, 0 mismatches`. Local blocks take 0.25 seconds, so these rounds use more of them than testnet rounds will.
