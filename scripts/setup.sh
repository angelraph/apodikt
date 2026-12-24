#!/usr/bin/env bash
# Install Apodikt on Linux (or WSL). Usage: scripts/setup.sh [--chain]
set -euo pipefail
cd "$(dirname "$0")/.."
SOLC=solc-linux-amd64-v0.8.39+commit.ce47f2c8
SHA256=b8b0642d46838575d3177628b685564b52f51f2aee546cb4dce781951d23c666
python3 -c 'import sys; sys.exit("Python 3.12 or newer is needed") if sys.version_info < (3, 12) else None'
python3 -m venv .venv
.venv/bin/pip install --quiet --upgrade pip
if [ "${1:-}" = "--chain" ]; then .venv/bin/pip install --quiet -e ".[dev,chain]"; else .venv/bin/pip install --quiet -e ".[dev]"; fi
bin="$HOME/apodikt-env/bin/solc-0.8.39"
if [ ! -x "$bin" ]; then
  mkdir -p "$(dirname "$bin")"
  curl -fsSL "https://binaries.soliditylang.org/linux-amd64/$SOLC" -o "$bin.part"
  echo "$SHA256  $bin.part" | sha256sum --check --quiet
  chmod +x "$bin.part" && mv "$bin.part" "$bin"
fi
"$bin" --version | tail -1
echo "Ready. Try: .venv/bin/apodikt check examples/Token.sol --contract Token --rule \"totalSupply <= cap\""
