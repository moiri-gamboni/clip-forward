"""CLI entry point with subcommands."""

from __future__ import annotations

import argparse
import importlib.resources
import json
import os
import shutil
import socket
import stat
import sys
from pathlib import Path

from clip_forward import __version__


DEFAULT_SHIM_DIR = os.path.expanduser("~/.local/lib/clip-forward/shims")


def main():
    parser = argparse.ArgumentParser(
        prog="clip-forward",
        description="SSH clipboard image forwarding for Linux",
    )
    parser.add_argument("--version", action="version", version=f"clip-forward {__version__}")
    sub = parser.add_subparsers(dest="command")

    # serve
    p_serve = sub.add_parser("serve", help="Start the clipboard forwarding daemon")
    p_serve.add_argument("--socket", help="Unix socket path (default: $XDG_RUNTIME_DIR/clip-forward.sock)")
    p_serve.add_argument("--verbose", "-v", action="store_true", help="Log requests to stderr")

    # install-shims
    p_shims = sub.add_parser("install-shims", help="Install xclip/wl-paste shim scripts")
    p_shims.add_argument("--dir", default=DEFAULT_SHIM_DIR, help=f"Target directory (default: {DEFAULT_SHIM_DIR})")
    p_shims.add_argument("--force", action="store_true", help="Overwrite existing shims")

    # check
    sub.add_parser("check", help="Verify daemon, socket, and shim PATH ordering")

    args = parser.parse_args()

    if args.command is None or args.command == "serve":
        cmd_serve(args)
    elif args.command == "install-shims":
        cmd_install_shims(args)
    elif args.command == "check":
        cmd_check(args)


def cmd_serve(args):
    from clip_forward.clipboard import detect_backend
    from clip_forward.daemon import run_daemon

    backend = detect_backend()
    if backend is None:
        print("clip-forward: no clipboard backend detected (need DISPLAY or WAYLAND_DISPLAY)", file=sys.stderr)
        sys.exit(1)

    socket_path = getattr(args, "socket", None)
    verbose = getattr(args, "verbose", False)
    run_daemon(backend, socket_path=socket_path, verbose=verbose)


def cmd_install_shims(args):
    target_dir = Path(args.dir)
    target_dir.mkdir(parents=True, exist_ok=True)

    # Find shims in the package
    shim_source = Path(__file__).parent.parent.parent / "shims"
    if not shim_source.is_dir():
        # Installed via pip/uv: check shared data
        shim_source = Path(sys.prefix) / "share" / "clip-forward" / "shims"
    if not shim_source.is_dir():
        print("clip-forward: cannot find shim scripts", file=sys.stderr)
        sys.exit(1)

    for name in ("xclip", "wl-paste"):
        src = shim_source / name
        dst = target_dir / name
        if dst.exists() and not args.force:
            print(f"  skip: {dst} (already exists, use --force to overwrite)")
            continue
        shutil.copy2(src, dst)
        dst.chmod(dst.stat().st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)
        print(f"  installed: {dst}")

    print(f"\nShims installed to {target_dir}")
    print(f"\nAdd to your shell config (e.g. ~/.bashrc):")
    print(f'  export PATH="{target_dir}:$PATH"')


def cmd_check(args):
    from clip_forward.daemon import default_socket_path

    ok = True

    # Check socket
    sock_path = default_socket_path()
    if Path(sock_path).exists():
        print(f"  [ok] socket exists: {sock_path}")
    else:
        print(f"  [!!] socket missing: {sock_path}")
        ok = False

    # Check daemon responding
    if Path(sock_path).exists():
        try:
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.settimeout(2)
            s.connect(sock_path)
            s.sendall(b"GET /health HTTP/1.1\r\nHost: localhost\r\n\r\n")
            data = s.recv(1024)
            s.close()
            if b"200" in data:
                print("  [ok] daemon responding")
            else:
                print("  [!!] daemon not responding correctly")
                ok = False
        except (ConnectionRefusedError, OSError) as e:
            print(f"  [!!] daemon unreachable: {e}")
            ok = False

    # Check shim PATH ordering
    for tool in ("xclip", "wl-paste"):
        which = shutil.which(tool)
        if which is None:
            print(f"  [--] {tool}: not on PATH")
            continue
        which_path = Path(which).resolve()
        # Check if it's our shim (contains "clip-forward")
        try:
            content = Path(which).read_text()
            if "clip-forward" in content:
                print(f"  [ok] {tool}: shim active ({which})")
            else:
                print(f"  [!!] {tool}: real binary found first ({which}), shims not on PATH or not prepended")
                ok = False
        except OSError:
            print(f"  [!!] {tool}: cannot read {which}")
            ok = False

    sys.exit(0 if ok else 1)
