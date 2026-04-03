"""Clipboard backend detection and image reading."""

from __future__ import annotations

import os
import shutil
import subprocess

IMAGE_TARGETS = frozenset({"image/png", "image/jpeg", "image/webp", "image/gif"})


class ClipboardBackend:
    """Base class for clipboard backends."""

    def get_targets(self) -> list[str]:
        raise NotImplementedError

    def get_image(self, target: str) -> bytes | None:
        raise NotImplementedError


class XclipBackend(ClipboardBackend):
    def __init__(self, binary: str):
        self.binary = binary

    def get_targets(self) -> list[str]:
        try:
            result = subprocess.run(
                [self.binary, "-selection", "clipboard", "-t", "TARGETS", "-o"],
                capture_output=True,
                timeout=5,
            )
        except (subprocess.TimeoutExpired, OSError):
            return []
        if result.returncode != 0:
            return []
        targets = result.stdout.decode("utf-8", errors="replace").strip().splitlines()
        return [t for t in targets if t.startswith("image/")]

    def get_image(self, target: str) -> bytes | None:
        if not target.startswith("image/"):
            return None
        try:
            result = subprocess.run(
                [self.binary, "-selection", "clipboard", "-t", target, "-o"],
                capture_output=True,
                timeout=30,
            )
        except (subprocess.TimeoutExpired, OSError):
            return None
        if result.returncode != 0:
            return None
        return result.stdout


class WlPasteBackend(ClipboardBackend):
    def __init__(self, binary: str):
        self.binary = binary

    def get_targets(self) -> list[str]:
        try:
            result = subprocess.run(
                [self.binary, "--list-types"],
                capture_output=True,
                timeout=5,
            )
        except (subprocess.TimeoutExpired, OSError):
            return []
        if result.returncode != 0:
            return []
        targets = result.stdout.decode("utf-8", errors="replace").strip().splitlines()
        return [t for t in targets if t.startswith("image/")]

    def get_image(self, target: str) -> bytes | None:
        if not target.startswith("image/"):
            return None
        try:
            result = subprocess.run(
                [self.binary, "--type", target],
                capture_output=True,
                timeout=30,
            )
        except (subprocess.TimeoutExpired, OSError):
            return None
        if result.returncode != 0:
            return None
        return result.stdout


def detect_backend() -> ClipboardBackend | None:
    """Auto-detect the clipboard backend based on display environment."""
    if os.environ.get("WAYLAND_DISPLAY"):
        binary = shutil.which("wl-paste")
        if binary:
            return WlPasteBackend(binary)
    if os.environ.get("DISPLAY"):
        binary = shutil.which("xclip")
        if binary:
            return XclipBackend(binary)
    return None
