<p align="center"><img src="site/public/logo.svg" width="260" alt="Apodikt"></p>

# Apodikt

**Prove it, or break it.** Give Apodikt a Solidity contract and one rule it must never break. Miners on Bittensor return either a proof that the rule always holds, or the exact transactions that break it. Anyone can check either answer.

Track 1 entry for the 2026 Bittensor Global Hackathon. **Testnet NetUID: 790.**

| See it | |
|---|---|
| [Watch the demo](https://youtu.be/Rp_kqeqGemo) | Three minutes: a famous bug broken, fixed and proven on the live subnet |
| [Check your own contract](https://apodikt.vercel.app/check) | Paste code, pick a rule, and the subnet answers |
| [Three famous bugs](https://apodikt.vercel.app/hacks) | bZx, BeautyChain and SmartMesh: broken, fixed, then proven |
| [Live attacks](https://apodikt.vercel.app/attacks) | Our own copycat and forger attack every round, and their earnings are public |
| [The pitch](https://apodikt.vercel.app/pitch) | Customers, proposed prices and the road to mainnet |
| [Daily replay](https://github.com/angelraph/apodikt/actions/workflows/history.yml) | A separate machine judges the whole history again |

## Where it stands

- Registered on testnet on 26 December 2026 at block 8,743,563. The first public round settled the same day.
- One miner, two cheats, a front desk for customers and two validators run on [a server that stays on](deploy/README.md). **All of them are ours.** No outside miner has joined yet, and nobody has paid us.
- Every round file is public. Redo all of them with `apodikt recompute http://91.90.80.176:8090`.
- Earlier, on a private chain, [two cheats earned nothing](evidence/devnet-2026-12-25/README.md) against an honest miner.

## Try it

On the website, with no install: [apodikt.vercel.app/check](https://apodikt.vercel.app/check).

On your machine, with Linux or WSL and Python 3.12 or newer:

```bash
git clone https://github.com/angelraph/apodikt
cd apodikt
scripts/setup.sh
.venv/bin/apodikt check examples/Token.sol --contract Token --rule "totalSupply <= cap"
```

The rule breaks: the owner can mint, then lower the cap below the supply. Add `require(newCap >= totalSupply);` to `setCap`, run it again, and the same command proves the rule.

On every pull request, with a rule written next to the code:

```solidity
/// @custom:apodikt total(deposits) == totalDeposits
mapping(address => uint256) public deposits;
```

```yaml
- uses: angelraph/apodikt@main
  with: {files: "contracts/*.sol"}
```

`total(deposits)` is every entry of the mapping added up. [How to set it up](https://apodikt.vercel.app/docs/github).

## How a round works

1. A block hash picks up to six open tasks from a public list. Tasks that free tools can settle never enter the list. New tasks name the round they open in, so everyone switches together and old rounds can still be judged again.
2. Miners search, then seal a hash of their answer on chain. It is bound to their hotkey, so copies are useless.
3. After the deadline miners publish their certificates.
4. Validators judge each one:
   - **HOLDS:** every step of the invariant proof must pass Z3 *and* cvc5. Then the claimed facts are compared with the contract running on a real EVM.
   - **BROKEN:** the transactions are replayed on a fresh EVM, and the contract's own assert must fail.
5. Each task pays its share to the earliest valid answer. Unsolved shares are burned.
6. A break always overrides an earlier proof, and is paid.

A round is 150 blocks, about 30 minutes: 100 to answer, 15 to publish, the rest to check.

## How miners are paid

```
task price   = worth × min(3, 1 + 0.25 × rounds unsolved)
miner weight = the miner's shares ÷ (all paid shares + burned shares), over the last 14 rounds
```

`worth` is 1 for most rules and 3 for rules about money, such as "all balances together equal the supply". There is no judge's opinion anywhere in the formula. It uses whole numbers only, so everyone who has the public round files gets the same weights.

| Attack | What stops it |
|---|---|
| Copying a sealed answer | The seal contains the miner's own key, and answers appear only after the deadline |
| Sending made-up proofs | Two solvers check every step, and a refused miner is judged last for 14 rounds |
| Opening many accounts | One winner per task. A tie goes to the account that joined first |
| Posting a question you can already answer | Customer checks never earn subnet rewards |
| A dishonest validator | Every judgement and weight can be computed again from public files |

What is still open is on the [security page](https://apodikt.vercel.app/security).

## What a verdict means

`HOLDS` means true after every sequence of transactions **in the Solidity compiler's model** of that exact source. It is not a statement that the contract is safe. `BROKEN` means the listed transactions made the rule fail on a real EVM. `UNDECIDED` says nothing about safety.

## Layout

| Path | What it does |
|---|---|
| `apodikt/encode.py`, `chc.py`, `totals.py` | Contract and rule to logic (constrained Horn clauses), with running totals |
| `apodikt/check_holds.py`, `check_broken.py`, `reality.py` | The judge |
| `apodikt/baseline.py` | Free tools that decide what is too easy to pay for |
| `apodikt/solver.py` | Our reference solver |
| `apodikt/score.py`, `rounds.py`, `ledger.py` | Integer scoring and replayable public records |
| `neurons/` | Miner, validator, front desk, and our copycat and forger |
| `corpus/` | Rules about contracts published on Ethereum, pinned by hash |
| `action.yml`, `action/` | The GitHub check |
| `deploy/` | Running everything on a server that stays on |
| `evidence/` | Public records of early rounds, ready to replay |
| `site/` | The website, including a browser EVM that replays breaks |
| `tests/` | Known answers, forged certificates, attacks on scoring |

## Test

```bash
.venv/bin/ruff check . && .venv/bin/python -m pytest -n 4
```

## Known limits

- Solidity 0.8.39 only. No inline assembly. One flattened file.
- A proof can state a fact about a total, but it cannot yet step from the total to a single entry. So "no single balance exceeds the supply" can be broken but not proven.
- Miners see the code they work on, so everything sent in is public.
- The task list is public, so miners can prepare answers early.
- Weights depend on honest stake, as on any subnet.

Contract sources are fetched from a pinned public archive and checked by hash. They are not redistributed here, because many carry no open licence.

MIT licensed.
