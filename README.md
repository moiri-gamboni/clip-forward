# clip-forward

SSH clipboard image forwarding for Linux. Paste images into Claude Code (or any tool that reads `xclip`/`wl-paste`) running on a remote server over SSH.

## How it works

1. A daemon on your laptop reads the real clipboard and serves images over HTTP on a Unix domain socket
2. SSH `RemoteForward` tunnels the socket to the remote server
3. Shim scripts on the server shadow `xclip`/`wl-paste`, intercepting image clipboard reads and fetching from the tunnel
4. Non-image clipboard operations pass through to real binaries unaffected

When the tunnel is down, shims silently fall back to real binaries. No degradation.

## Quick start

### Laptop (where you copy images)

```bash
# Install
uv tool install clip-forward

# Install shims (for local clipboard reading by the daemon)
# Not needed if xclip or wl-paste is already installed

# Start the daemon
clip-forward serve

# Or install as a systemd user service
cp contrib/clip-forward.service ~/.config/systemd/user/
systemctl --user enable --now clip-forward
```

### Server (where Claude Code runs)

```bash
# Install
uv tool install clip-forward

# Install shim scripts
clip-forward install-shims
# Follow the printed PATH instructions
```

### SSH config

Add to your `~/.ssh/config` on the laptop:

```
Host your-server
    RemoteForward /run/user/REMOTE_UID/clip-forward.sock /run/user/LOCAL_UID/clip-forward.sock
```

Replace `REMOTE_UID` and `LOCAL_UID` with the actual user IDs (`id -u` on each machine).

On the server, enable automatic stale socket cleanup:

```bash
echo "StreamLocalBindUnlink yes" | sudo tee /etc/ssh/sshd_config.d/50-clip-forward.conf
sudo systemctl restart ssh
```

### Verify

```bash
# On the server, over SSH with the tunnel active:
clip-forward check
```

## Supported formats

PNG, JPEG, WebP, GIF (any `image/*` MIME type in the clipboard).

## Supported clipboard backends

Detected automatically based on environment variables:

| Display server | Tool | Detection |
|---|---|---|
| Wayland | `wl-paste` | `$WAYLAND_DISPLAY` set |
| X11 | `xclip` | `$DISPLAY` set |

Wayland is preferred when both are available.

## Troubleshooting

**Images not pasting over SSH:**
- Verify the daemon is running on the laptop: `clip-forward check` (run locally)
- Verify the tunnel is active: `ls -la /run/user/$(id -u)/clip-forward.sock` on the server
- Verify shims are first on PATH: `which xclip` should point to the shim, not `/usr/bin/xclip`

**Stale socket after SSH disconnect:**
- Ensure `StreamLocalBindUnlink yes` is in your sshd config (see setup above)
- This makes sshd automatically remove stale sockets on reconnect

**Wrong UID in RemoteForward:**
- Socket paths include the UID: `/run/user/1000/clip-forward.sock`
- If laptop and server UIDs differ, use the correct UID for each side in your SSH config

## CLI reference

```
clip-forward serve [--socket PATH] [--verbose]    Start the daemon
clip-forward install-shims [--dir PATH] [--force]  Install shim scripts
clip-forward check                                  Verify setup
clip-forward --version                              Show version
```

## License

AGPL-3.0-or-later
