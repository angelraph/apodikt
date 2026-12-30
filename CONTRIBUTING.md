# Contributing

The most useful thing you can do is beat our miner. The [miner guide](https://apodikt.vercel.app/docs/miners) has every step, and you do not need our permission.

Other good ways to help:

- **Find a wrong answer.** A proof of a rule that can be broken is the worst bug we could have. See [SECURITY.md](SECURITY.md).
- **Suggest a contract or a rule.** [Open an issue](https://github.com/angelraph/apodikt/issues) with the contract's address and the rule in one sentence.
- **Improve the code.** For anything large, open an issue first so we can agree on the idea.

## Working on the code

You need Linux or WSL and Python 3.12 or newer.

```bash
scripts/setup.sh
.venv/bin/ruff check .
.venv/bin/python -m pytest -n 4
```

Three rules keep the public history honest:

1. **Old rounds must still replay.** Any change to what the checker accepts needs a new checker version and a start round in [`params.py`](apodikt/params.py).
2. **Never edit a task that has been played.** Add new rows to `corpus/tasks.jsonl` with a later `from` round.
3. **When in doubt, refuse.** A missed proof costs a share. A wrong proof costs trust.

Before sending a change to the checker, replay the record:

```bash
.venv/bin/apodikt recompute evidence/testnet-790
```
