#!/usr/bin/env bash
# Install Apodikt on Linux, WSL or a Mac. Usage: scripts/setup.sh [--chain]
set -euo pipefail
cd "$(dirname "$0")/.."
stop() { echo "STOP: $1" >&2; exit 1; }

# The same compiler release everywhere. Another one would make proofs that validators refuse.
case "$(uname -s) $(uname -m)" in
  "Linux x86_64")  os=linux-amd64;  sum=b8b0642d46838575d3177628b685564b52f51f2aee546cb4dce781951d23c666 ;;
  "Linux aarch64") os=linux-arm64;  sum=9dbfa9fe45407d5a0c73a844b0afbc69d5c70ff42867f0334b024218580200e6 ;;
  Darwin\ *)       os=macosx-amd64; sum=6134d77c433e3b714b64b4101a6147cacff93d50137c0b66ab80825fb274ef51 ;;  # runs on Apple chips and on Intel
  *) stop "this runs on Linux and on Macs. On Windows, install WSL with 'wsl --install' and run it there." ;;
esac
if [ "$os" = macosx-amd64 ]; then get="brew install python@3.12"; else get="sudo apt install python3 python3-venv"; fi
command -v curl >/dev/null || stop "curl is missing. On Ubuntu: sudo apt install curl"

python=
for p in ${PYTHON:-python3.12 python3.13 python3}; do
  if command -v "$p" >/dev/null && "$p" -c 'import sys, ensurepip, venv; sys.exit(sys.version_info < (3, 12))' 2>/dev/null; then python=$p; break; fi
done
[ -n "$python" ] || stop "Python 3.12 is needed, with its venv part. Try: $get"
"$python" - <<'EOF' || stop "this Python cannot open secure websites. If it came from python.org, run 'Install Certificates.command' in its folder under Applications."
import sys
import urllib.error
import urllib.request
try:
    urllib.request.urlopen("https://binaries.soliditylang.org/", timeout=30)
except urllib.error.HTTPError:
    pass
except urllib.error.URLError as err:
    sys.exit("CERTIFICATE" in str(err.reason).upper())
EOF

"$python" -m venv .venv
.venv/bin/pip install --quiet --upgrade pip
if [ "${1:-}" = "--chain" ]; then .venv/bin/pip install --quiet -e ".[dev,chain]"; else .venv/bin/pip install --quiet -e ".[dev]"; fi
bin="$HOME/apodikt-env/bin/solc-0.8.39"
if [ ! -x "$bin" ]; then
  mkdir -p "$(dirname "$bin")"
  curl -fsSL "https://binaries.soliditylang.org/$os/solc-$os-v0.8.39+commit.ce47f2c8" -o "$bin.part"
  "$python" -c 'import hashlib, sys; sys.exit(hashlib.sha256(open(sys.argv[1], "rb").read()).hexdigest() != sys.argv[2])' "$bin.part" "$sum" ||
    stop "the downloaded compiler is not the published one. Please try again."
  chmod +x "$bin.part" && mv "$bin.part" "$bin"
fi
"$bin" --version | tail -1
echo "Ready. Try: .venv/bin/apodikt check examples/Token.sol --contract Token --rule \"totalSupply <= cap\""
