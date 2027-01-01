# Running Apodikt on a server

Our validator and miner run this way on one server that also does other work.

1. As root, make a limited account with [`scripts/server_account.sh`](../scripts/server_account.sh). It has no admin rights and is held to 2 processor cores and 2 GB of memory.
2. In that account, clone this repository to `~/apodikt`, make a Python environment in `~/venv` with `pip install -e "apodikt[chain]"`, and put the pinned Solidity compiler where `scripts/setup.sh` puts it.
3. Copy only the working keys (hotkeys) and `coldkeypub.txt` to `~/.bittensor/wallets`. The coldkey stays at home.
4. Make the folder `~/run`, and put `IP=your public address` in `~/miner.env`.
5. Copy `apodikt-validator.service` and `apodikt-miner.service` to `~/.config/systemd/user`, change the subnet number and wallet names if yours differ, then:

       systemctl --user daemon-reload
       systemctl --user enable --now apodikt-validator apodikt-miner

Both start again by themselves after a crash, a lost connection or a restart of the server. Their logs are in `~/run`. Port 8090 must be reachable from outside: it serves the records, and miners hand in their answers there. Port 8091 is needed only if the miner serves its own certificates with `--ip`.

The other services are optional, and each needs a hotkey and a place of its own:

| Service | What it does | Ports |
|---|---|---|
| `apodikt-desk` | takes in contracts from the website | 8092 |
| `apodikt-worker` | a miner that answers them | none |
| `apodikt-attack` | our copycat and forger, to show what cheating earns | 8093, 8094 |
| `apodikt-second` | a second validator. It first takes over the public history of the first one and checks all of it | 8095 |

`scripts/add_keys.py` makes the keys and gives them places on a test subnet with one password.
