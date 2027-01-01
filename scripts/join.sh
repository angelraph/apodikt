#!/usr/bin/env bash
# Get a computer ready to mine: install, check, and practise on a real rule.
# It costs nothing and never asks for a password. Usage: bash scripts/join.sh
set -euo pipefail
cd "$(dirname "$0")/.."
stop() { echo "STOP: $1" >&2; exit 1; }
[ "$(uname -s)" = Linux ] || stop "this needs Linux. On Windows, install WSL with 'wsl --install' and run it there."
[ "$(uname -m)" = x86_64 ] || stop "this needs a 64-bit Intel or AMD processor, because the Solidity compiler we use is built for that."
command -v curl >/dev/null || stop "curl is missing. On Ubuntu: sudo apt install curl"
command -v python3 >/dev/null || stop "Python is missing. On Ubuntu 24.04: sudo apt install python3 python3-venv"
python3 -c 'import sys; sys.exit(sys.version_info < (3, 12))' || stop "Python 3.12 or newer is needed, and this is $(python3 -V). Ubuntu 24.04 has it."
python3 -c 'import ensurepip, venv' 2>/dev/null || stop "one Python part is missing. On Ubuntu: sudo apt install python3-venv"
echo "Installing. This takes a few minutes the first time."
bash scripts/setup.sh --chain >/dev/null
exec .venv/bin/python -m neurons.join "$@"
