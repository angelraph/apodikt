#!/usr/bin/env bash
# Get a computer ready to mine: install, check, and practise on a real rule.
# It costs nothing and never asks for a password. Usage: bash scripts/join.sh
set -euo pipefail
cd "$(dirname "$0")/.."
echo "Installing. This takes a few minutes the first time."
bash scripts/setup.sh --chain >/dev/null
exec .venv/bin/python -m neurons.join "$@"
