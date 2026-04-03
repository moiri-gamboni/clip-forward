"""Shared fixtures for clip-forward tests."""

from __future__ import annotations

import threading
import time
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from clip_forward.clipboard import ClipboardBackend
from clip_forward.daemon import ClipForwardServer


class MockClipboardBackend(ClipboardBackend):
    """Clipboard backend with controllable responses for testing."""

    def __init__(self):
        self.targets: list[str] = []
        self.images: dict[str, bytes] = {}

    def get_targets(self) -> list[str]:
        return list(self.targets)

    def get_image(self, target: str) -> bytes | None:
        return self.images.get(target)


@pytest.fixture
def mock_clipboard():
    return MockClipboardBackend()


@pytest.fixture
def daemon_on_socket(tmp_path, mock_clipboard):
    """Start a daemon on a temporary socket, yield (server, socket_path, backend)."""
    sock_path = str(tmp_path / "clip-forward.sock")
    server = ClipForwardServer(sock_path, mock_clipboard)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    for _ in range(50):
        if Path(sock_path).exists():
            break
        time.sleep(0.01)
    yield server, sock_path, mock_clipboard
    server.shutdown()
