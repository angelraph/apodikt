<p align="center"><img src="site/public/logo.svg" width="260" alt="Apodikt"></p>

# Apodikt

**Prove it, or break it.** Give Apodikt a Solidity contract and one rule it must never break. Miners return either a proof that the rule always holds, or the exact transactions that break it. Anyone can check either answer.

A Bittensor subnet for Track 1 of the 2026 Bittensor Global Hackathon.

> **Status:** the checker, solver, scoring and website work today. The miner and validator have completed two rounds on a private Bittensor chain, where [two cheats earned nothing](evidence/devnet-2026-12-25/README.md). **The testnet NetUID is 790**, registered on 26 December 2026 at block 8,743,563. The subnet was started the same day at block 8,743,662. **Its first public round settled that day**: our miner sealed three proofs, both checkers accepted them and the validator set the weights ([records](evidence/testnet-790/README.md)). Since 27 December both run on [a server that stays on](deploy/README.md), and anyone can redo its rounds with `apodikt recompute http://91.90.80.176:8090`. So far we run the only miner and the only validator.

## Try it

Linux or WSL, Python 3.12 or newer:

```bash
git clone https://github.com/angelraph/apodikt
cd apodikt
scripts/setup.sh
.venv/bin/apodikt check examples/Token.sol --contract Token --rule "totalSupply <= cap"
```

The rule breaks: the owner can mint, then lower the cap below the supply. Add `require(newCap >= totalSupply);` to `setCap`, run it again, and the same command proves the rule.

## How a round works

1. A block hash picks up to six open tasks from a public list. Tasks that free tools can settle never enter the list. New tasks name the round they open in, so everyone switches together and old rounds can still be judged again.
2. Miners search, then seal a hash of their answer on chain. It is bound to their hotkey, so copies are useless.
3. After the deadline miners publish their certificates.
4. Validators judge each one:
   - **HOLDS:** every step of the invariant proof must pass Z3 *and* cvc5. Then the claimed facts are compared with the contract running on a real EVM.
   - **BROKEN:** the transactions are replayed on a fresh EVM, and the contract's own assert must fail.
5. Each task pays one fixed share to the earliest valid answer. Unsolved shares are burned.
6. A break always overrides an earlier proof, and is paid.

A round is 150 blocks: 100 to answer, 15 to publish, the rest to check.

## What a verdict means

`HOLDS` means true after every sequence of transactions **in the Solidity compiler's model** of that exact source. It is not a statement that the contract is safe. `BROKEN` means the listed transactions made the rule fail on a real EVM. `UNDECIDED` says nothing about safety.

## Layout

| Path | What it does |
|---|---|
| `apodikt/encode.py`, `chc.py` | Contract and rule to logic (constrained Horn clauses) |
| `apodikt/check_holds.py`, `check_broken.py`, `reality.py` | The judge |
| `apodikt/baseline.py` | Free tools that decide what is too easy to pay for |
| `apodikt/solver.py` | Our reference solver |
| `apodikt/score.py`, `rounds.py`, `ledger.py` | Integer scoring and replayable public records |
| `neurons/` | Miner and validator |
| `corpus/` | Rules about contracts published on Ethereum, pinned by hash |
| `deploy/` | Running both on a server that stays on |
| `scripts/devnet.py` | Runs those rounds yourself: a validator, an honest miner and two cheats |
| `evidence/` | Public records of the rounds, ready to replay |
| `site/` | The website, including a browser EVM that replays breaks |
| `tests/` | Known answers, forged certificates, attacks on scoring |

## Test

```bash
.venv/bin/ruff check . && .venv/bin/python -m pytest -n 4
```

## Known limits

- Solidity 0.8.39 only. No inline assembly. One flattened file.
- Proofs cannot yet state facts about the sum of a mapping, so "no balance exceeds the supply" can be broken but not proven.
- The task list is public, so miners can prepare answers early.
- Weights depend on honest stake, as on any subnet. Every judgement and weight can be recomputed with `apodikt recompute`.

Contract sources are fetched from a pinned public archive and checked by hash. They are not redistributed here, because many carry no open licence.

MIT licensed.
