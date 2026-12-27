# Running Apodikt on a server

Our validator and miner run this way on one server that also does other work.

1. As root, make a limited account with [`scripts/server_account.sh`](../scripts/server_account.sh). It has no admin rights and is held to 2 processor cores and 2 GB of memory.
2. In that account, clone this repository to `~/apodikt`, make a Python environment in `~/venv` with `pip install -e "apodikt[chain]"`, and put the pinned Solidity compiler where `scripts/setup.sh` puts it.
3. Copy only the working keys (hotkeys) and `coldkeypub.txt` to `~/.bittensor/wallets`. The coldkey stays at home.
4. Make the folder `~/run`, and put `IP=your public address` in `~/miner.env`.
5. Copy the two `.service` files to `~/.config/systemd/user`, change the subnet number and wallet names if yours differ, then:

       systemctl --user daemon-reload
       systemctl --user enable --now apodikt-validator apodikt-miner

Both start again by themselves after a crash, a lost connection or a restart of the server. Their logs are in `~/run`. Ports 8090 (records) and 8091 (the miner's certificates) must be reachable from outside.
