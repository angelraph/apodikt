<div align="center">

<br>
<a href="https://apodikt.vercel.app"><picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/logo-dark.svg">
  <img src="docs/images/logo-light.svg" width="300" alt="Apodikt">
</picture></a>
<br><br>

**Prove it, or break it.**

Give Apodikt a Solidity contract and one rule it must never break.<br>
Miners on Bittensor return a proof that the rule always holds, or the exact transactions that break it.

[Website](https://apodikt.vercel.app) · [Demo video](https://youtu.be/Rp_kqeqGemo) · [Check a contract](https://apodikt.vercel.app/check) · [App tour](docs/TOUR.md) · [Evidence](evidence/testnet-790/README.md) · [Docs](https://apodikt.vercel.app/docs)

[![Tests](https://github.com/angelraph/apodikt/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/angelraph/apodikt/actions/workflows/ci.yml)
[![History replay](https://github.com/angelraph/apodikt/actions/workflows/history.yml/badge.svg?branch=main)](https://github.com/angelraph/apodikt/actions/workflows/history.yml)

<a href="https://apodikt.vercel.app"><img src="docs/images/tour-home.webp" width="880" alt="The Apodikt home page, showing a real token bug broken in two transactions"></a>

<sub>Bittensor testnet, NetUID 790 · Track 1, 2026 Bittensor Global Hackathon</sub>

</div>

## Why it exists

In 2020 someone sent bZx tokens to themselves and ended up with more than they started with. Reports put the loss at about $8 million. Two audit firms had read that code.

Tests cover the cases somebody thought of. A proof covers all of them. Proofs are hard to find and easy to check, and that is the kind of work Bittensor is good at paying for.

We rebuilt a short copy of that bug and gave it to the subnet. This is what came back:

<table>
<tr>
<td width="50%"><a href="https://apodikt.vercel.app/r/3"><img src="docs/images/tour-broken.webp" alt="The broken token: two transactions create one token unit from nowhere"></a></td>
<td width="50%"><a href="https://apodikt.vercel.app/r/2"><img src="docs/images/tour-proven.webp" alt="The fixed token: proven, with every step confirmed by Z3 and cvc5"></a></td>
</tr>
<tr>
<td><b>Broken.</b> Two transactions make a token unit from nothing. You can run them in your own browser.</td>
<td><b>Fixed, then proven.</b> No list of transactions can break the rule. Two separate solvers accepted every step.</td>
</tr>
</table>

## A look around

<table>
<tr>
<td width="50%"><a href="https://apodikt.vercel.app/check"><img src="docs/images/tour-check.webp" alt="The page where you paste a contract"></a><br><b>Check a contract.</b> Paste code and pick a rule we suggest, or write your own.</td>
<td width="50%"><a href="https://apodikt.vercel.app/explore"><img src="docs/images/tour-explore.webp" alt="A list of rules about contracts on Ethereum mainnet and their results"></a><br><b>Read real results.</b> Rules about contracts published on Ethereum, each with its evidence.</td>
</tr>
<tr>
<td><a href="https://apodikt.vercel.app/network"><img src="docs/images/tour-network.webp" alt="The live round clock and the latest rounds"></a><br><b>Watch a round.</b> The clock follows the live testnet block.</td>
<td><a href="https://apodikt.vercel.app/attacks"><img src="docs/images/tour-attacks.webp" alt="Live earnings of the honest miner and two cheats"></a><br><b>See the cheats fail.</b> We attack our own subnet and publish what it earns.</td>
</tr>
</table>

[Take the full tour](docs/TOUR.md), or [start with the vending machine](https://apodikt.vercel.app/start) if smart contracts are new to you.

## How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/architecture-dark.png">
  <img src="docs/images/architecture-light.png" alt="Architecture: a block hash picks tasks from the public list. Miners read the contract, search, and seal a hash of their certificate on Bittensor. After the deadline validators open the certificates, judge proofs with Z3 and cvc5 and breaks on a fresh EVM, then set weights. Every record is public and can be judged again.">
</picture>

1. **Draw.** A block hash nobody can predict picks up to six open tasks from the public list.
2. **Search.** Miners look for a proof or a break.
3. **Seal.** A hash of the answer goes on chain, tied to the miner's own key. A copy of it is useless.
4. **Publish.** Answers come out only after the deadline.
5. **Judge and pay.** An answer passes or it does not. The earliest valid one earns the task's share, and unsolved shares are burned.
6. **Record.** Everything is public, so anyone can repeat every decision.

A break always overrides an earlier proof, and is paid. Contracts sent in from the website or GitHub are sealed and judged with the same checker, by the front desk instead of a validator. They never earn subnet rewards.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/round-dark.png">
  <img src="docs/images/round-light.png" alt="One round is 150 blocks: 100 to search and seal, 15 to publish, 35 to judge and pay">
</picture>

## The evidence

Counted on 30 December 2026, after round 58,476. You can check every line without trusting us.

| Claim | Check it yourself |
|---|---|
| **148 rounds** played on public testnet | [All round files](evidence/testnet-790/rounds), with block numbers |
| **68 rules** about published Ethereum contracts settled: 61 proven, 7 broken | [Each rule, its contract and its certificate](evidence/testnet-790/README.md) |
| **249 answers from our own cheats, none accepted** | [The same records](evidence/testnet-790/README.md), or [live](https://apodikt.vercel.app/attacks) |
| The whole history gives the same verdicts, payments and weights on another machine | [History replay](https://github.com/angelraph/apodikt/actions/workflows/history.yml), set to run every day |
| **Three famous token bugs** broken, fixed and proven | [bZx, BeautyChain and SmartMesh](https://apodikt.vercel.app/hacks), and [their code](examples/bugs) |
| Cheats earned nothing on a private chain before launch | [Two recorded rounds](evidence/devnet-2026-12-25/README.md) |

**What we have not shown yet.** Two outside miners have joined, and both are swaps. Fexx, who builds [Quench](https://github.com/fexx301/quench), joined on 1 January 2027, and we run a miner on Quench in return. In round 58,609 their miner settled two rules that our own had no answer for. Aulia, who builds [Assay](https://github.com/AncungAulia/assay), joined on 2 January, and our miner runs on Assay. Theirs was first paid in round 58,626, for breaking a rule that nobody else settled. Every other miner and both validators are ours, and nobody has paid us. Many rounds end with no answer, because some rules still beat our miner.

## Try it

**In your browser**, with nothing to install: [apodikt.vercel.app/check](https://apodikt.vercel.app/check).

**On your machine**, with Linux or WSL and Python 3.12 or newer:

```bash
git clone https://github.com/angelraph/apodikt
cd apodikt
scripts/setup.sh
.venv/bin/apodikt check examples/Token.sol --contract Token --rule "totalSupply <= cap"
```

The rule breaks: the owner can mint, then lower the cap below the supply. Add `require(newCap >= totalSupply);` to `setCap`, run it again, and the same command proves the rule.

**On every pull request**, with a rule written next to the code:

```solidity
/// @custom:apodikt total(deposits) == totalDeposits
mapping(address => uint256) public deposits;
```

```yaml
- uses: angelraph/apodikt@main
  with: {files: "contracts/*.sol"}
```

`total(deposits)` is every entry of the mapping added up. [How to set it up](https://apodikt.vercel.app/docs/github).

**As a miner.** Our miner is a baseline, and it can be beaten. [The miner guide](https://apodikt.vercel.app/docs/miners) takes you from an empty machine to your first round. To try it with no wallet and no cost, run `bash scripts/join.sh`: it checks your computer and solves a real rule. Linux, Macs and Windows with WSL all work.

## How miners are paid

```
task price   = worth × min(3, 1 + 0.25 × rounds unsolved)
miner weight = the miner's shares ÷ (all paid shares + burned shares), over the last 14 rounds
```

`worth` is 1 for most rules and 3 for rules about money, such as "all balances together equal the supply". No judge's opinion appears anywhere in the formula. It uses whole numbers only, so everyone who has the public files gets the same weights.

| Attack | What stops it |
|---|---|
| Copying a sealed answer | The seal contains the miner's own key, and answers appear only after the deadline |
| Sending made-up proofs | Two solvers check every step, and a refused miner is judged last for 14 rounds |
| Opening many accounts | One winner per task. A tie goes to the account that joined first |
| Posting a question you can already answer | Customer checks never earn subnet rewards |
| A dishonest validator | Every judgement and weight can be computed again from public files |

What is still open is on the [security page](https://apodikt.vercel.app/security).

## What an answer means

- **Proven** means true after every sequence of transactions, in the Solidity compiler's model of that exact source. It covers one rule. It does not say the contract is safe.
- **Broken** means the listed transactions made the rule fail on a real EVM.
- **Undecided** says nothing about safety.

<details>
<summary><b>Known limits</b></summary>

- Solidity 0.8.39 only. No inline assembly. One flattened file.
- A proof can state a fact about a total, but it cannot yet step from the total to a single entry. So "no single balance exceeds the supply" can be broken but not proven.
- Miners see the code they work on, so everything sent in is public.
- The task list is public, so miners can prepare answers early.
- Weights depend on honest stake, as on any subnet.

</details>

## Inside the repository

| Path | What it does |
|---|---|
| [`apodikt/`](apodikt) | The core. `encode.py`, `chc.py` and `totals.py` turn a contract and a rule into logic. `check_holds.py`, `check_broken.py` and `reality.py` are the judge. `solver.py` is our miner's search. `score.py` and `ledger.py` keep the public accounts |
| [`neurons/`](neurons) | Miner, validator, front desk, and our copycat and forger |
| [`corpus/`](corpus) | The public task list: 884 rules about 699 contracts, pinned by hash |
| [`evidence/`](evidence) | Public records, ready to replay |
| [`action.yml`](action.yml), [`action/`](action) | The GitHub check |
| [`site/`](site) | The website, with an EVM that replays breaks in your browser |
| [`deploy/`](deploy) | Running everything on a server that stays on |
| [`tests/`](tests) | Known answers, forged certificates and attacks on the scoring |

```bash
.venv/bin/ruff check . && .venv/bin/python -m pytest -n 4
```

[Contributing](CONTRIBUTING.md) · [Reporting a problem](SECURITY.md)

## Licence

[MIT](LICENSE), copyright 2026 The Apodikt authors. You may use and change this code, and copies must keep the copyright notice. The contracts in the task list are fetched from a pinned public archive and checked by hash. They are not redistributed here, because many carry no open licence.
