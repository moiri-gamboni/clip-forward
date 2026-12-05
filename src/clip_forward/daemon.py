"""HTTP server serving clipboard images over a Unix domain socket."""

from __future__ import annotations

import atexit
import json
import os
import signal
import socketserver
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from clip_forward.clipboard import ClipboardBackend


class ClipForwardHandler(BaseHTTPRequestHandler):
    """HTTP request handler for clipboard forwarding."""

    # Silence per-request log lines
    def log_message(self, format, *args):
        if self.server.verbose:
            super().log_message(format, *args)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/")

        if path == "/health":
            self._handle_health()
        elif path == "/clipboard/targets":
            self._handle_targets()
        elif path == "/clipboard":
            params = parse_qs(parsed.query)
            self._handle_clipboard(params)
        else:
            self._send_error(404, "Not found")

    def _handle_health(self):
        body = json.dumps({"status": "ok"}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _handle_targets(self):
        backend: ClipboardBackend = self.server.backend
        targets = backend.get_targets()
        if not targets:
            self.send_response(204)
            self.end_headers()
            return
        body = json.dumps({"targets": targets}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _handle_clipboard(self, params: dict):
        target_list = params.get("target")
        if not target_list:
            self._send_error(400, "Missing 'target' query parameter")
            return
        target = target_list[0]
        if not target.startswith("image/"):
            self._send_error(400, "Target must be an image/* MIME type")
            return

        backend: ClipboardBackend = self.server.backend
        data = backend.get_image(target)
        if data is None:
            self.send_response(204)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", target)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _send_error(self, code: int, message: str):
        body = json.dumps({"error": message}).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class ClipForwardServer(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    """Threaded HTTP server on a Unix domain socket."""

    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, socket_path: str, backend: ClipboardBackend, verbose: bool = False):
        self.backend = backend
        self.verbose = verbose
        self._socket_path = Path(socket_path)
        # Remove stale socket if it exists
        self._socket_path.unlink(missing_ok=True)
        super().__init__(socket_path, ClipForwardHandler)

    def server_close(self):
        super().server_close()
        self._socket_path.unlink(missing_ok=True)


def default_socket_path() -> str:
    """Return the default socket path using XDG_RUNTIME_DIR."""
    runtime_dir = os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
    return os.path.join(runtime_dir, "clip-forward.sock")


def run_daemon(backend: ClipboardBackend, socket_path: str | None = None, verbose: bool = False):
    """Start the daemon and block until interrupted."""
    if socket_path is None:
        socket_path = default_socket_path()

    server = ClipForwardServer(socket_path, backend, verbose=verbose)
    atexit.register(server.server_close)

    def handle_signal(signum, frame):
        # Not server.shutdown(): it blocks until serve_forever() returns, and serve_forever()
        # is the frame this handler interrupted, so the process would never exit (systemd then
        # waits out its 90 s stop timeout at every logout and shutdown). SystemExit unwinds
        # serve_forever(); the atexit hook closes the server and removes the socket.
        sys.exit(0)

    signal.signal(signal.SIGTERM, handle_signal)
    signal.signal(signal.SIGINT, handle_signal)

    if verbose:
        print(f"clip-forward: serving on {socket_path}", file=sys.stderr)

    server.serve_forever()
