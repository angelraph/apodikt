#!/usr/bin/env bash
# Run our validator and miner on Bittensor testnet, side by side on one machine.
#
#   scripts/testnet.sh                 stop with Ctrl-C
#
# Both use hotkeys only, so nobody has to type a wallet password. If one stops
# (a lost connection, a sleeping laptop) it starts again after 15 seconds.
# The miner announces 127.0.0.2: only a validator on this machine can reach it.
set -u
cd "$(dirname "$0")/.."
PY=${PY:-.venv/bin/python}
NETUID=${NETUID:-790}
RUN=${RUN:-$HOME/apodikt-run}
VALIDATOR=${VALIDATOR:-apodikt/owner}
MINER=${MINER:-apodikt/miner}
mkdir -p "$RUN"
trap 'trap - INT TERM EXIT; kill 0' INT TERM EXIT

keep() {  # name, then the command
  local name=$1; shift
  while true; do
    "$@" 2>&1 | tee -a "$RUN/$name.log"
    echo "$(date +%H:%M:%S) $name stopped; starting it again in 15 seconds" | tee -a "$RUN/$name.log"
    sleep 15
  done
}

keep validator "$PY" -u -m neurons.validator --network test --netuid "$NETUID" --wallet "$VALIDATOR" --records "$RUN/records" --allow-private &
sleep 10
keep miner "$PY" -u -m neurons.miner --network test --netuid "$NETUID" --wallet "$MINER" --validator http://127.0.0.1:8090 --ip 127.0.0.2 --answers "$RUN/answers" &
wait