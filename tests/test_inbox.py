"""Handing in answers without an open port: only what was sealed gets in, and only after the deadline."""
import json
import socket
import threading
import time
import urllib.error
import urllib.request
from functools import partial
from http.server import BaseHTTPRequestHandler
from types import SimpleNamespace

import pytest

from apodikt import certificate, inbox, score

ME, OTHER = "5" + "A" * 47, "5" + "B" * 47
CERT = {"task": "t1", "verdict": "HOLDS", "invariants": [{"state": "x >= 0"}]}


def seal(cert, hotkey=ME, round_id=7, slot=0):
    return SimpleNamespace(hotkey=hotkey, slot=slot, block=1,
                           commitment=score.commitment(hotkey, round_id, cert["task"], cert["verdict"], certificate.digest(cert)))


@pytest.fixture
def box(tmp_path):
    return inbox.Inbox(tmp_path)


@pytest.fixture
def web(box, tmp_path):
    handler = type("Handler", (inbox.Records,), {"inbox": box})
    server = inbox.Server(("127.0.0.1", 0), partial(handler, directory=str(tmp_path)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield Web(f"http://127.0.0.1:{server.server_port}", server)
    server.shutdown()
    server.server_close()


class Web(str):
    """The address, with the server behind it."""

    def __new__(cls, url, server):
        self = super().__new__(cls, url)
        self.server = server
        return self


RAW = certificate.canonical(CERT)


def until(ready, seconds=20):
    end = time.monotonic() + seconds
    while not ready():
        assert time.monotonic() < end, "it took too long"
        time.sleep(0.02)


def test_a_sealed_answer_gets_in_and_others_can_read_it(box, web):
    box.open(7, [seal(CERT)])
    assert inbox.deliver(web, 7, ME, 0, RAW) == 200
    assert box.get(7, ME, 0) == CERT
    with urllib.request.urlopen(inbox.address(web, 7, ME, 0)) as r:
        assert json.loads(r.read()) == CERT
    assert inbox.deliver(web, 7, ME, 0, RAW) == 200  # sending it twice does no harm


def test_nothing_gets_in_before_the_deadline_or_after_the_round(box, web):
    assert inbox.deliver(web, 7, ME, 0, RAW) == 409
    box.open(7, [seal(CERT)])
    assert inbox.deliver(web, 8, ME, 0, RAW) == 409
    box.close()
    assert inbox.deliver(web, 7, ME, 0, RAW) == 409
    assert box.get(7, ME, 0) is None


def test_only_the_sealed_answer_fits(box, web):
    box.open(7, [seal(CERT), seal(CERT, OTHER, slot=1)])
    assert inbox.deliver(web, 7, ME, 0, certificate.canonical({**CERT, "verdict": "BROKEN"})) == 422
    assert inbox.deliver(web, 7, ME, 1, RAW) == 404            # this miner sealed nothing there
    assert inbox.deliver(web, 7, OTHER, 1, RAW) == 200
    assert inbox.deliver(web, 7, ME, 0, b"not json") == 422
    assert inbox.deliver(web, 7, ME, 0, b"[" * 50_000) == 422  # nested too deep to read
    assert box.get(7, ME, 0) is None


def test_a_copied_seal_does_not_fit_the_copier(box):
    copied = SimpleNamespace(hotkey=OTHER, slot=0, block=2, commitment=seal(CERT).commitment)
    box.open(7, [seal(CERT), copied])
    assert box.put(7, OTHER, 0, RAW) == 422
    assert box.put(7, ME, 0, RAW) == 200


def test_a_wrong_delivery_cannot_replace_a_right_one(box):
    box.open(7, [seal(CERT)])
    assert box.put(7, ME, 0, RAW) == 200
    assert box.put(7, ME, 0, b"{}") == 422
    assert box.get(7, ME, 0) == CERT


def test_a_new_round_clears_the_old_one_and_a_restart_keeps_the_same_one(box, tmp_path):
    box.open(7, [seal(CERT)])
    box.put(7, ME, 0, RAW)
    again = inbox.Inbox(tmp_path)
    again.open(7, [seal(CERT)])
    assert again.get(7, ME, 0) == CERT
    again.open(8, [])
    assert again.get(7, ME, 0) is None and not (tmp_path / "inbox" / "7").exists()


def test_oversized_and_odd_requests_are_refused(box, web):
    box.open(7, [seal(CERT)])
    assert inbox.deliver(web, 7, ME, 0, b"x" * (certificate.MAX_BYTES + 1)) in (413, 0)  # refused unread
    for path in ("/inbox/7/../../secret-0.json", "/rounds/1.json", f"/inbox/7/{ME}-0", "/"):
        with pytest.raises((urllib.error.HTTPError, OSError)) as err:
            urllib.request.urlopen(urllib.request.Request(web + path, data=b"{}", method="POST"), timeout=5)
        assert getattr(err.value, "code", 404) == 404
    assert [p.name for p in box.folder.rglob("*") if p.is_file()] == []


def test_slow_senders_are_cut_off_and_do_not_block_others(box, web, monkeypatch):
    monkeypatch.setattr(inbox, "READ_SECONDS", 3)
    box.open(7, [seal(CERT)])
    port = int(web.rsplit(":", 1)[1])
    slow = []
    for _ in range(inbox.PER_ADDRESS):
        s = socket.create_connection(("127.0.0.1", port), timeout=5)
        s.sendall(f"POST /inbox/7/{ME}-0.json HTTP/1.1\r\nHost: x\r\nContent-Length: 500\r\n\r\n{{".encode())
        slow.append(s)
    until(lambda: box._reading.total() == inbox.PER_ADDRESS)
    assert inbox.deliver(web, 7, ME, 0, RAW) in (503, 0)  # this address has used up its share
    until(lambda: not box._reading)
    assert inbox.deliver(web, 7, ME, 0, RAW) == 200
    for s in slow:
        assert b" 408 " in s.recv(200)
        s.close()


def test_a_validator_that_is_away_is_not_an_error():
    assert inbox.deliver("http://127.0.0.1:9", 7, ME, 0, RAW) == 0
    assert 0 not in inbox.FINAL and 409 not in inbox.FINAL and 503 not in inbox.FINAL


@pytest.fixture
def miner():
    """A miner's own address, with a few ways to misbehave."""
    class Odd(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path == "/drip":
                self.wfile.write(b"HTTP/1.1 200 OK\r\nContent-Length: 60000\r\n\r\n")
            if self.path in ("/drip", "/drip-head"):
                for _ in range(100):
                    try:
                        self.wfile.write(b"x")
                    except OSError:
                        return
                    time.sleep(0.1)
                return
            if self.path == "/moved":
                self.send_response(302)
                self.send_header("Location", "/good")
                self.end_headers()
                return
            body = RAW if self.path == "/good" else b"y" * (certificate.MAX_BYTES + 9)
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = inbox.Server(("127.0.0.1", 0), Odd)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


def test_downloads_take_the_good_answer_and_nothing_odd(miner):
    assert inbox.download(miner + "/good") == CERT
    assert inbox.download(miner + "/moved") is None  # it must not send us elsewhere
    assert inbox.download(miner + "/huge") is None
    assert inbox.download("http://127.0.0.1:9/good", 1) is None


@pytest.mark.parametrize("path", ["/drip", "/drip-head"])
def test_a_miner_that_sends_one_byte_at_a_time_cannot_hold_up_a_round(miner, path):
    web, began = inbox.Fetcher(seconds=1), time.monotonic()
    assert web.get(miner, path) is None
    assert time.monotonic() - began < 3
    assert web.get(miner, "/good") is None  # not asked again this round
    assert inbox.Fetcher().get(miner, "/good") == CERT


def test_a_flood_of_visitors_is_turned_away_and_then_served_again(web, monkeypatch):
    monkeypatch.setattr(inbox, "VISITORS_EACH", 5)
    port = int(web.rsplit(":", 1)[1])
    idle = [socket.create_connection(("127.0.0.1", port), timeout=5) for _ in range(5)]
    until(lambda: web.server._here.total() == 5)
    with pytest.raises(OSError):
        urllib.request.urlopen(web + "/", timeout=3)
    for s in idle:
        s.close()
    until(lambda: not web.server._here)
    with urllib.request.urlopen(web + "/", timeout=3) as r:
        assert r.status == 200


def test_many_miners_can_hand_in_at_the_same_moment(box, web, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor

    monkeypatch.setattr(inbox, "PER_ADDRESS", inbox.AT_ONCE)  # in this test they all come from one address
    names = ["5" + c + "C" * 46 for c in "ABCDEFGHJKLMNPQRSTUVWXYZ"]
    box.open(7, [seal(CERT, n) for n in names])

    def hand_in(name):
        for _ in range(20):
            if inbox.deliver(web, 7, name, 0, RAW) == 200:
                return True
            time.sleep(0.2)
        return False

    with ThreadPoolExecutor(len(names)) as pool:
        assert all(pool.map(hand_in, names))
    assert all(box.get(7, n, 0) == CERT for n in names)
