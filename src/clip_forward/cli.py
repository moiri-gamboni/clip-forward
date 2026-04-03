"""CLI entry point (stub, fleshed out in Phase 3)."""

from __future__ import annotations


def main():
    from clip_forward.daemon import run_daemon, default_socket_path
    from clip_forward.clipboard import detect_backend

    backend = detect_backend()
    if backend is None:
        import sys
        print("clip-forward: no clipboard backend detected (need DISPLAY or WAYLAND_DISPLAY)", file=sys.stderr)
        sys.exit(1)
    run_daemon(backend)
