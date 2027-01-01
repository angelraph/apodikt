"""A way to hand in answers without an open port.

A miner that nobody can reach from outside sends its certificates to the
validator instead. The inbox opens once the deadline has passed, so nobody can
learn an answer while it could still be copied. It takes a certificate only if
that is exactly what the miner sealed on chain. So it needs no login, and it does
not matter who delivers.

What came in is public at once. Other validators read it from there.
"""
from __future__ import annotations

import http.client
import json
import re
import shutil
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from collections.abc import Iterable
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import certificate, score

AT_ONCE = 32        # deliveries read at the same time
PER_ADDRESS = 8     # of those, from one address
READ_SECONDS = 10   # for one whole certificate
VISITORS = 200      # connections served at the same time
VISITORS_EACH = 50  # of those, from one address
ROUTE = re.compile(r"/inbox/(\d{1,12})/([1-9A-HJ-NP-Za-km-z]{40,60})-(\d{1,3})\.json")


def address(url: str, round_id: int, hotkey: str, slot: int) -> str:
    return f"{url.rstrip('/')}/inbox/{round_id}/{hotkey}-{slot}.json"


def fits(cert: dict | None, hotkey: str, round_id: int, sealed: str) -> bool:
    """Is this the certificate behind the seal?"""
    if cert is None:
        return False
    try:
        digest = certificate.digest(cert)
    except (RecursionError, ValueError):
        return False
    return score.commitment(hotkey, round_id, str(cert.get("task")), str(cert.get("verdict")), digest) == sealed


def parse(raw: bytes) -> dict | None:
    try:
        value = json.loads(raw) if len(raw) <= certificate.MAX_BYTES else None
    except (ValueError, RecursionError):
        return None
    return value if isinstance(value, dict) else None


class Inbox:
    """One round at a time. Older deliveries are deleted: what counted is in the records."""

    def __init__(self, records: str | Path):
        self.folder = Path(records) / "inbox"
        self.round = -1
        self.sealed: dict[tuple[str, int], str] = {}
        self._reading: Counter[str] = Counter()
        self._lock = threading.Lock()

    def open(self, round_id: int, sealed: Iterable) -> None:
        """Start taking certificates for these seals."""
        (self.folder / str(round_id)).mkdir(parents=True, exist_ok=True)
        for old in self.folder.iterdir():
            if old.is_dir() and old.name != str(round_id):
                shutil.rmtree(old, ignore_errors=True)
        with self._lock:
            self.round, self.sealed = round_id, {(s.hotkey, s.slot): s.commitment for s in sealed}

    def close(self) -> None:
        with self._lock:
            self.round, self.sealed = -1, {}

    def expects(self, round_id: int, hotkey: str, slot: int) -> int:
        """200 if a certificate would be looked at now, otherwise the answer to give."""
        with self._lock:
            if round_id != self.round:
                return 409  # too early or too late
            return 200 if (hotkey, slot) in self.sealed else 404

    def put(self, round_id: int, hotkey: str, slot: int, raw: bytes) -> int:
        code = self.expects(round_id, hotkey, slot)
        if code != 200:
            return code
        cert = parse(raw)
        if not fits(cert, hotkey, round_id, self.sealed.get((hotkey, slot), "")):
            return 422
        path = self.folder / str(round_id) / f"{hotkey}-{slot}.json"
        part = path.with_suffix(f".{threading.get_ident()}.part")
        try:
            part.write_bytes(certificate.canonical(cert))
            part.replace(path)
        except OSError:  # the round was closed meanwhile, or the disk is full
            return 503
        return 200

    def get(self, round_id: int, hotkey: str, slot: int) -> dict | None:
        try:
            return parse((self.folder / str(round_id) / f"{hotkey}-{slot}.json").read_bytes())
        except OSError:
            return None

    def enter(self, who: str) -> bool:
        with self._lock:
            if self._reading.total() >= AT_ONCE or self._reading[who] >= PER_ADDRESS:
                return False
            self._reading[who] += 1
            return True

    def leave(self, who: str) -> None:
        with self._lock:
            self._reading[who] -= 1
            if self._reading[who] <= 0:
                del self._reading[who]


class Records(SimpleHTTPRequestHandler):
    """The public records, and the inbox beside them. Set `inbox` on a subclass."""

    inbox: Inbox | None = None
    timeout = 30  # a silent visitor must not hold a thread for ever

    def log_message(self, *args):
        pass

    def end_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        super().end_headers()

    def do_POST(self):
        m = ROUTE.fullmatch(self.path)
        size = self.headers.get("Content-Length", "")
        if self.inbox is None or not m:
            return self._say(404)
        if not re.fullmatch(r"\d{1,9}", size):
            return self._say(411)
        if int(size) > certificate.MAX_BYTES:
            return self._say(413)
        where = int(m[1]), m[2], int(m[3])
        who = self.client_address[0]
        if not self.inbox.enter(who):
            return self._say(503)
        try:
            raw = self._read(int(size))
        finally:
            self.inbox.leave(who)
        # Read first, refuse afterwards: otherwise the connection can break before the miner hears why.
        return self._say(408 if raw is None else self.inbox.put(*where, raw))

    def _read(self, size: int) -> bytes | None:
        """The body, or None if it does not arrive in time. Every wait counts, so a slow drip does not help."""
        raw, until = b"", time.monotonic() + READ_SECONDS
        try:
            while len(raw) < size:
                left = until - time.monotonic()
                if left <= 0:
                    return None
                self.connection.settimeout(left)
                part = self.rfile.read1(size - len(raw))
                if not part:
                    return None
                raw += part
        except OSError:
            return None
        finally:
            self.connection.settimeout(self.timeout)
        return raw

    def _say(self, code: int) -> None:
        self.close_connection = True
        self.send_response(code)
        self.send_header("Content-Length", "0")
        self.send_header("Connection", "close")
        self.end_headers()


class Server(ThreadingHTTPServer):
    """Serves a limited number of visitors at once, so a flood cannot use up the validator's memory."""

    daemon_threads = True
    request_queue_size = 128  # all miners knock at the same moment, right after the deadline

    def __init__(self, *args, **kwargs):
        self._here: Counter[str] = Counter()
        self._door = threading.Lock()
        super().__init__(*args, **kwargs)

    def verify_request(self, request, client_address) -> bool:
        who = client_address[0]
        with self._door:
            if self._here.total() >= VISITORS or self._here[who] >= VISITORS_EACH:
                return False
            self._here[who] += 1
            return True

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            who = client_address[0]
            with self._door:
                self._here[who] -= 1
                if self._here[who] <= 0:
                    del self._here[who]


def download(url: str, seconds: float = READ_SECONDS) -> dict | None:
    """Fetch one certificate. It follows no redirect, and the whole visit must fit in the time given,
    so a miner that sends one byte at a time cannot hold up a round."""
    where = urllib.parse.urlsplit(url)
    kind = http.client.HTTPSConnection if where.scheme == "https" else http.client.HTTPConnection
    link = kind(where.hostname, where.port, timeout=seconds)

    def hang_up():
        try:
            link.sock.shutdown(socket.SHUT_RDWR)
        except (OSError, AttributeError):
            pass

    alarm = threading.Timer(seconds, hang_up)
    alarm.daemon = True
    try:
        link.connect()
        alarm.start()
        link.request("GET", where.path, headers={"Connection": "close"})
        answer = link.getresponse()
        return parse(answer.read(certificate.MAX_BYTES + 1)) if answer.status == 200 else None
    except (OSError, ValueError, http.client.HTTPException, AttributeError):
        return None
    finally:
        alarm.cancel()
        link.close()


class Fetcher:
    """Downloads for one round. An address that did not answer in time is not asked again."""

    def __init__(self, seconds: float = READ_SECONDS):
        self.seconds, self.dead = seconds, set()

    def get(self, base: str, path: str) -> dict | None:
        if base in self.dead:
            return None
        began = time.monotonic()
        found = download(base + path, self.seconds)
        if found is None and time.monotonic() - began > self.seconds * 0.9:
            self.dead.add(base)
        return found


def deliver(url: str, round_id: int, hotkey: str, slot: int, raw: bytes) -> int:
    """Hand one certificate to a validator. Returns its answer, or 0 if it could not be reached."""
    request = urllib.request.Request(address(url, round_id, hotkey, slot), data=raw, method="POST",
                                     headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=15) as r:
            return r.status
    except urllib.error.HTTPError as err:
        return err.code
    except OSError:
        return 0


FINAL = {200, 404, 413, 422, 501}  # trying again would change nothing
