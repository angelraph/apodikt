"""Fetch published contract sources. We never redistribute them: the corpus
keeps each contract's address, pinned location and hash, and this downloads it.
"""
from __future__ import annotations

import hashlib
import os
import re
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO = "tintinweb/smart-contract-sanctuary-ethereum"  # mirror of Etherscan-verified sources
COMMIT = "015d0105102504dc8733a18c3543f87f1829a5e8"
CACHE = Path(os.environ.get("APODIKT_SOURCES", Path.home() / ".cache" / "apodikt" / "sources"))


def url(address: str, name: str) -> str:
    if not re.fullmatch(r"0x[0-9a-fA-F]{40}", address) or not re.fullmatch(r"[\w$]+", name):
        raise ValueError("bad contract reference")
    bare = address[2:]
    return f"https://raw.githubusercontent.com/{REPO}/{COMMIT}/contracts/mainnet/{bare[:2].lower()}/{bare}_{name}.sol"


def _download(link: str) -> bytes:
    """Busy servers are normal, so try a few times. A missing file is final."""
    for wait in (2, 5, 15, 30, 0):
        try:
            with urllib.request.urlopen(link, timeout=30) as r:
                return r.read(200_000)
        except OSError as err:
            if not wait or isinstance(err, urllib.error.HTTPError) and err.code == 404:
                raise OSError(f"could not download {link}: {err}") from None
            time.sleep(wait)
    raise AssertionError


def fetch(address: str, name: str, sha256: str | None = None) -> str:
    """The exact published source, checked against its recorded hash."""
    path = CACHE / f"{address}_{name}.sol"
    if path.exists():
        raw = path.read_bytes()
    else:
        raw = _download(url(address, name))
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_suffix(f".{os.getpid()}-{threading.get_ident()}.part")
        part.write_bytes(raw)
        part.replace(path)
    if sha256 and hashlib.sha256(raw).hexdigest() != sha256:
        path.unlink(missing_ok=True)
        raise ValueError(f"source of {address} does not match its recorded hash")
    return raw.decode("utf-8")
