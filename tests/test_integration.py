"""End-to-end integration tests: daemon + shims on a temp socket."""

import os
import stat
import subprocess
from pathlib import Path

import pytest


# A minimal valid PNG (1x1 red pixel)
TEST_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01"
    b"\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde\x00"
    b"\x00\x00\x0cIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00"
    b"\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82"
)

SHIM_DIR = Path(__file__).parent.parent / "shims"


class TestXclipShimWithDaemon:
    """Test xclip shim against a real running daemon."""

    def test_targets_query_returns_image_types(self, daemon_on_socket, tmp_path):
        _, sock_path, backend = daemon_on_socket
        backend.targets = ["image/png", "image/jpeg"]

        # Create a mock real xclip that should NOT be called
        mock_bin = tmp_path / "mock_bin"
        mock_bin.mkdir()
        mock_xclip = mock_bin / "xclip"
        mock_xclip.write_text('#!/bin/bash\necho "SHOULD_NOT_BE_CALLED" >&2\nexit 1\n')
        mock_xclip.chmod(mock_xclip.stat().st_mode | stat.S_IEXEC)

        env = {
            "PATH": f"{SHIM_DIR}:{mock_bin}:{os.environ.get('PATH', '')}",
            "XDG_RUNTIME_DIR": str(Path(sock_path).parent),
            "HOME": str(tmp_path),
        }

        result = subprocess.run(
            [str(SHIM_DIR / "xclip"), "-selection", "clipboard", "-t", "TARGETS", "-o"],
            capture_output=True,
            env=env,
            timeout=5,
        )
        assert result.returncode == 0
        stdout = result.stdout.decode()
        assert "image/png" in stdout
        assert "image/jpeg" in stdout
        assert b"SHOULD_NOT_BE_CALLED" not in result.stderr

    def test_image_read_returns_png_bytes(self, daemon_on_socket, tmp_path):
        _, sock_path, backend = daemon_on_socket
        backend.targets = ["image/png"]
        backend.images["image/png"] = TEST_PNG

        mock_bin = tmp_path / "mock_bin"
        mock_bin.mkdir()
        mock_xclip = mock_bin / "xclip"
        mock_xclip.write_text('#!/bin/bash\necho "SHOULD_NOT_BE_CALLED" >&2\nexit 1\n')
        mock_xclip.chmod(mock_xclip.stat().st_mode | stat.S_IEXEC)

        env = {
            "PATH": f"{SHIM_DIR}:{mock_bin}:{os.environ.get('PATH', '')}",
            "XDG_RUNTIME_DIR": str(Path(sock_path).parent),
            "HOME": str(tmp_path),
        }

        result = subprocess.run(
            [str(SHIM_DIR / "xclip"), "-selection", "clipboard", "-t", "image/png", "-o"],
            capture_output=True,
            env=env,
            timeout=5,
        )
        assert result.returncode == 0
        assert result.stdout == TEST_PNG

    def test_no_image_returns_empty(self, daemon_on_socket, tmp_path):
        """When daemon returns 204 (no image), shim succeeds with empty output."""
        _, sock_path, backend = daemon_on_socket
        backend.targets = ["image/png"]
        backend.images = {}  # no image data

        mock_bin = tmp_path / "mock_bin"
        mock_bin.mkdir()
        mock_xclip = mock_bin / "xclip"
        mock_xclip.write_text('#!/bin/bash\necho "SHOULD_NOT_BE_CALLED" >&2\nexit 1\n')
        mock_xclip.chmod(mock_xclip.stat().st_mode | stat.S_IEXEC)

        env = {
            "PATH": f"{SHIM_DIR}:{mock_bin}:{os.environ.get('PATH', '')}",
            "XDG_RUNTIME_DIR": str(Path(sock_path).parent),
            "HOME": str(tmp_path),
        }

        result = subprocess.run(
            [str(SHIM_DIR / "xclip"), "-selection", "clipboard", "-t", "image/png", "-o"],
            capture_output=True,
            env=env,
            timeout=5,
        )
        # Daemon is reachable but has no image: succeed with empty output (don't fall back)
        assert result.returncode == 0
        assert result.stdout == b""
        assert b"SHOULD_NOT_BE_CALLED" not in result.stderr


class TestWlPasteShimWithDaemon:
    """Test wl-paste shim against a real running daemon."""

    def test_list_types_returns_image_types(self, daemon_on_socket, tmp_path):
        _, sock_path, backend = daemon_on_socket
        backend.targets = ["image/png", "image/webp"]

        mock_bin = tmp_path / "mock_bin"
        mock_bin.mkdir()
        mock_wl = mock_bin / "wl-paste"
        mock_wl.write_text('#!/bin/bash\necho "SHOULD_NOT_BE_CALLED" >&2\nexit 1\n')
        mock_wl.chmod(mock_wl.stat().st_mode | stat.S_IEXEC)

        env = {
            "PATH": f"{SHIM_DIR}:{mock_bin}:{os.environ.get('PATH', '')}",
            "XDG_RUNTIME_DIR": str(Path(sock_path).parent),
            "HOME": str(tmp_path),
        }

        result = subprocess.run(
            [str(SHIM_DIR / "wl-paste"), "--list-types"],
            capture_output=True,
            env=env,
            timeout=5,
        )
        assert result.returncode == 0
        stdout = result.stdout.decode()
        assert "image/png" in stdout
        assert "image/webp" in stdout

    def test_image_read_returns_png_bytes(self, daemon_on_socket, tmp_path):
        _, sock_path, backend = daemon_on_socket
        backend.targets = ["image/png"]
        backend.images["image/png"] = TEST_PNG

        mock_bin = tmp_path / "mock_bin"
        mock_bin.mkdir()
        mock_wl = mock_bin / "wl-paste"
        mock_wl.write_text('#!/bin/bash\necho "SHOULD_NOT_BE_CALLED" >&2\nexit 1\n')
        mock_wl.chmod(mock_wl.stat().st_mode | stat.S_IEXEC)

        env = {
            "PATH": f"{SHIM_DIR}:{mock_bin}:{os.environ.get('PATH', '')}",
            "XDG_RUNTIME_DIR": str(Path(sock_path).parent),
            "HOME": str(tmp_path),
        }

        result = subprocess.run(
            [str(SHIM_DIR / "wl-paste"), "--type", "image/png"],
            capture_output=True,
            env=env,
            timeout=5,
        )
        assert result.returncode == 0
        assert result.stdout == TEST_PNG
