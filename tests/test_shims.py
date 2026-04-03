"""Tests for xclip and wl-paste shim scripts."""

import json
import os
import stat
import subprocess
import tempfile
from pathlib import Path

import pytest


@pytest.fixture
def shim_env(tmp_path):
    """Set up a test environment with shims, mock real binaries, and a fake socket."""
    shim_dir = Path(__file__).parent.parent / "shims"

    # Create mock "real" xclip that records its args
    mock_bin = tmp_path / "mock_bin"
    mock_bin.mkdir()

    mock_xclip = mock_bin / "xclip"
    mock_xclip.write_text('#!/bin/bash\necho "REAL_XCLIP_CALLED $*" >&2\necho "real-xclip-output"\n')
    mock_xclip.chmod(mock_xclip.stat().st_mode | stat.S_IEXEC)

    mock_wl_paste = mock_bin / "wl-paste"
    mock_wl_paste.write_text('#!/bin/bash\necho "REAL_WL_PASTE_CALLED $*" >&2\necho "real-wl-paste-output"\n')
    mock_wl_paste.chmod(mock_wl_paste.stat().st_mode | stat.S_IEXEC)

    # PATH: shim dir first, then mock bin dir
    path = f"{shim_dir}:{mock_bin}:{os.environ.get('PATH', '')}"

    env = {
        "PATH": path,
        "HOME": str(tmp_path),
        "XDG_RUNTIME_DIR": str(tmp_path),
    }

    return {
        "shim_dir": shim_dir,
        "mock_bin": mock_bin,
        "env": env,
        "tmp_path": tmp_path,
    }


def run_shim(shim_name, args, env, timeout=5):
    """Run a shim script and return the result."""
    shim_path = env["shim_dir"] / shim_name
    result = subprocess.run(
        [str(shim_path)] + args,
        capture_output=True,
        env=env["env"],
        timeout=timeout,
    )
    return result


class TestXclipShim:
    def test_non_output_mode_delegates(self, shim_env):
        """Input mode (no -o) should delegate to real xclip."""
        result = run_shim("xclip", ["-selection", "clipboard"], shim_env)
        assert b"REAL_XCLIP_CALLED" in result.stderr

    def test_primary_selection_delegates(self, shim_env):
        """Primary selection should delegate to real xclip."""
        result = run_shim("xclip", ["-selection", "primary", "-t", "image/png", "-o"], shim_env)
        assert b"REAL_XCLIP_CALLED" in result.stderr

    def test_text_target_delegates(self, shim_env):
        """Non-image target should delegate to real xclip."""
        result = run_shim("xclip", ["-selection", "clipboard", "-t", "text/plain", "-o"], shim_env)
        assert b"REAL_XCLIP_CALLED" in result.stderr

    def test_no_args_delegates(self, shim_env):
        """No args should delegate to real xclip."""
        result = run_shim("xclip", [], shim_env)
        assert b"REAL_XCLIP_CALLED" in result.stderr

    def test_image_target_tries_socket_then_falls_back(self, shim_env):
        """Image target with no daemon running should fall back to real xclip."""
        result = run_shim("xclip", ["-selection", "clipboard", "-t", "image/png", "-o"], shim_env)
        # Socket doesn't exist, so should fall back to real xclip
        assert b"REAL_XCLIP_CALLED" in result.stderr

    def test_targets_query_tries_socket_then_falls_back(self, shim_env):
        """TARGETS query with no daemon should fall back to real xclip."""
        result = run_shim("xclip", ["-selection", "clipboard", "-t", "TARGETS", "-o"], shim_env)
        assert b"REAL_XCLIP_CALLED" in result.stderr


class TestWlPasteShim:
    def test_no_args_delegates(self, shim_env):
        """No args (text paste) should delegate to real wl-paste."""
        result = run_shim("wl-paste", [], shim_env)
        assert b"REAL_WL_PASTE_CALLED" in result.stderr

    def test_primary_delegates(self, shim_env):
        """Primary selection should delegate to real wl-paste."""
        result = run_shim("wl-paste", ["--primary", "--type", "image/png"], shim_env)
        assert b"REAL_WL_PASTE_CALLED" in result.stderr

    def test_text_type_delegates(self, shim_env):
        """Non-image type should delegate to real wl-paste."""
        result = run_shim("wl-paste", ["--type", "text/plain"], shim_env)
        assert b"REAL_WL_PASTE_CALLED" in result.stderr

    def test_image_type_tries_socket_then_falls_back(self, shim_env):
        """Image type with no daemon should fall back to real wl-paste."""
        result = run_shim("wl-paste", ["--type", "image/png"], shim_env)
        assert b"REAL_WL_PASTE_CALLED" in result.stderr

    def test_list_types_tries_socket_then_falls_back(self, shim_env):
        """--list-types with no daemon should fall back to real wl-paste."""
        result = run_shim("wl-paste", ["--list-types"], shim_env)
        assert b"REAL_WL_PASTE_CALLED" in result.stderr

    def test_short_flag_list_types_tries_socket(self, shim_env):
        """-l with no daemon should fall back to real wl-paste."""
        result = run_shim("wl-paste", ["-l"], shim_env)
        assert b"REAL_WL_PASTE_CALLED" in result.stderr
