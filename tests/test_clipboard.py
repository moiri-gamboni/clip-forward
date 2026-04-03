"""Tests for clipboard backend detection and image reading."""

import subprocess
from unittest.mock import patch, MagicMock

import pytest

from clip_forward.clipboard import ClipboardBackend, detect_backend, XclipBackend, WlPasteBackend


class TestDetectBackend:
    def test_wayland_preferred_when_both_set(self):
        env = {"WAYLAND_DISPLAY": "wayland-0", "DISPLAY": ":0"}
        with patch.dict("os.environ", env, clear=True):
            with patch("shutil.which", return_value="/usr/bin/wl-paste"):
                backend = detect_backend()
        assert isinstance(backend, WlPasteBackend)

    def test_xclip_when_only_display(self):
        env = {"DISPLAY": ":0"}
        with patch.dict("os.environ", env, clear=True):
            with patch("shutil.which", return_value="/usr/bin/xclip"):
                backend = detect_backend()
        assert isinstance(backend, XclipBackend)

    def test_wayland_when_only_wayland(self):
        env = {"WAYLAND_DISPLAY": "wayland-0"}
        with patch.dict("os.environ", env, clear=True):
            with patch("shutil.which", return_value="/usr/bin/wl-paste"):
                backend = detect_backend()
        assert isinstance(backend, WlPasteBackend)

    def test_none_when_no_display(self):
        with patch.dict("os.environ", {}, clear=True):
            backend = detect_backend()
        assert backend is None

    def test_none_when_binary_missing(self):
        env = {"DISPLAY": ":0"}
        with patch.dict("os.environ", env, clear=True):
            with patch("shutil.which", return_value=None):
                backend = detect_backend()
        assert backend is None


class TestXclipBackend:
    def setup_method(self):
        self.backend = XclipBackend("/usr/bin/xclip")

    def test_get_targets_parses_output(self):
        result = MagicMock()
        result.returncode = 0
        result.stdout = b"TARGETS\nTIMESTAMP\nimage/png\nimage/jpeg\ntext/plain\n"
        with patch("subprocess.run", return_value=result) as mock_run:
            targets = self.backend.get_targets()
        assert targets == ["image/png", "image/jpeg"]
        mock_run.assert_called_once_with(
            ["/usr/bin/xclip", "-selection", "clipboard", "-t", "TARGETS", "-o"],
            capture_output=True,
            timeout=5,
        )

    def test_get_targets_empty_on_failure(self):
        result = MagicMock()
        result.returncode = 1
        result.stdout = b""
        with patch("subprocess.run", return_value=result):
            targets = self.backend.get_targets()
        assert targets == []

    def test_get_targets_empty_on_timeout(self):
        with patch("subprocess.run", side_effect=subprocess.TimeoutExpired("xclip", 5)):
            targets = self.backend.get_targets()
        assert targets == []

    def test_get_image_returns_bytes(self):
        png_data = b"\x89PNG\r\n\x1a\n" + b"\x00" * 100
        result = MagicMock()
        result.returncode = 0
        result.stdout = png_data
        with patch("subprocess.run", return_value=result) as mock_run:
            data = self.backend.get_image("image/png")
        assert data == png_data
        mock_run.assert_called_once_with(
            ["/usr/bin/xclip", "-selection", "clipboard", "-t", "image/png", "-o"],
            capture_output=True,
            timeout=30,
        )

    def test_get_image_none_on_failure(self):
        result = MagicMock()
        result.returncode = 1
        result.stdout = b""
        with patch("subprocess.run", return_value=result):
            data = self.backend.get_image("image/png")
        assert data is None

    def test_get_image_rejects_non_image_target(self):
        data = self.backend.get_image("text/plain")
        assert data is None


class TestWlPasteBackend:
    def setup_method(self):
        self.backend = WlPasteBackend("/usr/bin/wl-paste")

    def test_get_targets_parses_output(self):
        result = MagicMock()
        result.returncode = 0
        result.stdout = b"image/png\nimage/webp\ntext/plain\n"
        with patch("subprocess.run", return_value=result) as mock_run:
            targets = self.backend.get_targets()
        assert targets == ["image/png", "image/webp"]
        mock_run.assert_called_once_with(
            ["/usr/bin/wl-paste", "--list-types"],
            capture_output=True,
            timeout=5,
        )

    def test_get_image_returns_bytes(self):
        png_data = b"\x89PNG\r\n\x1a\n" + b"\x00" * 100
        result = MagicMock()
        result.returncode = 0
        result.stdout = png_data
        with patch("subprocess.run", return_value=result) as mock_run:
            data = self.backend.get_image("image/png")
        assert data == png_data
        mock_run.assert_called_once_with(
            ["/usr/bin/wl-paste", "--type", "image/png"],
            capture_output=True,
            timeout=30,
        )
