"""Tests for the HTTP daemon serving clipboard over Unix socket."""

import http.client
import json
import socket
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from clip_forward.daemon import ClipForwardServer


class UnixHTTPConnection(http.client.HTTPConnection):
    """HTTP connection over a Unix domain socket."""

    def __init__(self, socket_path):
        super().__init__("localhost")
        self.socket_path = socket_path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.connect(self.socket_path)


@pytest.fixture
def mock_backend():
    backend = MagicMock()
    backend.get_targets.return_value = ["image/png", "image/jpeg"]
    backend.get_image.return_value = b"\x89PNG\r\n\x1a\n" + b"\x00" * 100
    return backend


@pytest.fixture
def server(tmp_path, mock_backend):
    sock_path = str(tmp_path / "test.sock")
    srv = ClipForwardServer(sock_path, mock_backend)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    # Wait for socket to be ready
    for _ in range(50):
        if Path(sock_path).exists():
            break
        time.sleep(0.01)
    yield srv, sock_path
    srv.shutdown()


class TestHealthEndpoint:
    def test_returns_ok(self, server):
        _, sock_path = server
        conn = UnixHTTPConnection(sock_path)
        conn.request("GET", "/health")
        resp = conn.getresponse()
        assert resp.status == 200
        body = json.loads(resp.read())
        assert body["status"] == "ok"
        conn.close()


class TestTargetsEndpoint:
    def test_returns_image_targets(self, server, mock_backend):
        _, sock_path = server
        conn = UnixHTTPConnection(sock_path)
        conn.request("GET", "/clipboard/targets")
        resp = conn.getresponse()
        assert resp.status == 200
        body = json.loads(resp.read())
        assert "image/png" in body["targets"]
        assert "image/jpeg" in body["targets"]
        conn.close()

    def test_returns_204_when_no_images(self, server, mock_backend):
        mock_backend.get_targets.return_value = []
        _, sock_path = server
        conn = UnixHTTPConnection(sock_path)
        conn.request("GET", "/clipboard/targets")
        resp = conn.getresponse()
        assert resp.status == 204
        conn.close()


class TestClipboardEndpoint:
    def test_returns_image_bytes(self, server, mock_backend):
        _, sock_path = server
        conn = UnixHTTPConnection(sock_path)
        conn.request("GET", "/clipboard?target=image/png")
        resp = conn.getresponse()
        assert resp.status == 200
        assert resp.getheader("Content-Type") == "image/png"
        data = resp.read()
        assert data[:4] == b"\x89PNG"
        conn.close()

    def test_returns_204_when_no_image(self, server, mock_backend):
        mock_backend.get_image.return_value = None
        _, sock_path = server
        conn = UnixHTTPConnection(sock_path)
        conn.request("GET", "/clipboard?target=image/png")
        resp = conn.getresponse()
        assert resp.status == 204
        conn.close()

    def test_returns_400_without_target_param(self, server):
        _, sock_path = server
        conn = UnixHTTPConnection(sock_path)
        conn.request("GET", "/clipboard")
        resp = conn.getresponse()
        assert resp.status == 400
        conn.close()

    def test_returns_400_for_non_image_target(self, server):
        _, sock_path = server
        conn = UnixHTTPConnection(sock_path)
        conn.request("GET", "/clipboard?target=text/plain")
        resp = conn.getresponse()
        assert resp.status == 400
        conn.close()


class TestUnknownEndpoint:
    def test_returns_404(self, server):
        _, sock_path = server
        conn = UnixHTTPConnection(sock_path)
        conn.request("GET", "/nonexistent")
        resp = conn.getresponse()
        assert resp.status == 404
        conn.close()


class TestStopSignal:
    def test_serve_exits_promptly_on_sigterm(self, tmp_path):
        """The daemon must exit on SIGTERM; a hang makes systemd wait out its stop timeout."""
        import signal
        import subprocess
        import sys

        sock_path = tmp_path / "stop.sock"
        proc = subprocess.Popen(
            [sys.executable, "-m", "clip_forward", "serve", "--socket", str(sock_path)]
        )
        try:
            deadline = time.monotonic() + 10
            while not sock_path.exists():
                assert proc.poll() is None, "daemon exited before it started serving"
                assert time.monotonic() < deadline, "daemon did not create its socket"
                time.sleep(0.05)
            proc.send_signal(signal.SIGTERM)
            assert proc.wait(timeout=5) == 0
            assert not sock_path.exists(), "socket file left behind"
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
