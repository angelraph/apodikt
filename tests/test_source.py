"""Downloading contract sources: busy servers are retried, wrong files refused."""
import pickle
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from corpus import source

ADDRESS = "0x" + "ab" * 20


@pytest.fixture
def site(monkeypatch, tmp_path):
    """A real local web server that answers with the given status codes in turn."""
    codes = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(codes.pop(0))
            self.end_headers()
            self.wfile.write(b"contract A {}")

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(source, "CACHE", tmp_path)
    monkeypatch.setattr(source, "url", lambda a, n: f"http://127.0.0.1:{server.server_port}/")
    monkeypatch.setattr(source.time, "sleep", lambda s: None)
    yield codes
    server.shutdown()


def test_busy_server_is_retried(site):
    site += [503, 503, 200]
    assert source.fetch(ADDRESS, "A") == "contract A {}"
    assert source.fetch(ADDRESS, "A") == "contract A {}"  # from disk; the server has no answers left


def test_error_survives_a_process_pool(site):
    site += [503] * 5
    with pytest.raises(OSError) as caught:
        source.fetch(ADDRESS, "A")
    assert "503" in str(pickle.loads(pickle.dumps(caught.value)))


def test_missing_file_is_not_retried(site):
    site += [404]
    with pytest.raises(OSError, match="404"):
        source.fetch(ADDRESS, "A")


def test_changed_source_is_refused(site):
    site += [200]
    with pytest.raises(ValueError, match="recorded hash"):
        source.fetch(ADDRESS, "A", "00" * 32)
