# clip-forward

Paste images from your laptop's clipboard into Claude Code running on a Linux server over SSH: copy an image on the laptop, press Ctrl+V in Claude Code on the server, and the prompt shows `[Image #1]`.

## How it works

On Linux, Claude Code reads a clipboard image by running `xclip -selection clipboard -t TARGETS -o` (which types are on offer) and then `xclip -selection clipboard -t image/png -o` (the image). A server has no clipboard of yours, so clip-forward puts a small `xclip` stand-in on the server's PATH that asks the laptop instead, through a Unix socket your SSH connection forwards back to the laptop. There, a socket-activated systemd user service answers each request from the real clipboard, with images only.

```
server: Claude Code ─ xclip (stand-in) ─ clip-image.sock ┐
                                                         │ ssh RemoteForward
laptop: clipboard ─ xclip / wl-paste ─ clip-image@.service ┘
```

What pastes: PNG, JPEG, WebP and GIF, as image data (a screenshot, a browser's Copy Image) or as a copied image file (file managers offer a file reference, not image data). Claude Code only ever asks for `image/png`, then `image/bmp`, but it reads the format from the bytes it gets, so the laptop answers with whichever of these the clipboard holds, PNG first. Text is never sent.

## Requirements

- **Laptop:** Linux with a systemd user session, on X11 or Wayland. The installer adds `xclip` (GNOME and X11) or `wl-clipboard` (other Wayland desktops) with apt, and its self-test needs `python3`.
- **Server:** bash, coreutils and `ncat` (`sudo apt install ncat`), and no X display: the stand-in takes xclip's name.
- An SSH connection from the laptop to the server that stays open while you work, such as VS Code Remote-SSH or a terminal.

Tested with Claude Code 2.1.304, an Ubuntu 24.04 server and an Ubuntu GNOME (Wayland) laptop.

## Setup

### 1. Laptop

In a clone of this repository:

```bash
./install-laptop.sh
```

Run it as yourself, not with sudo: it installs a user service. It installs the clipboard tool, `~/.local/bin/clip-image-serve` and the units `clip-image.socket` and `clip-image@.service` into `~/.config/systemd/user`, enables the socket, and tests it by putting a small image on the clipboard and reading it back. Rerun it to update.

### 2. SSH forward

In the laptop's `~/.ssh/config`, in the server's `Host` block (`REMOTE_UID` is `id -u` on the server; ssh expands `%i` to the laptop's UID):

```
Host myserver
  RemoteForward /run/user/REMOTE_UID/clip-image.sock /run/user/%i/clip-image.sock
  ControlMaster auto
  ControlPath ~/.ssh/cm-%C
  ControlPersist 1m
```

On the server, let sshd replace a socket an earlier connection left behind, or the forward fails once the first connection has gone:

```bash
echo 'StreamLocalBindUnlink yes' | sudo tee /etc/ssh/sshd_config.d/50-clip-forward.conf
sudo systemctl reload ssh
```

Connection sharing (`ControlMaster`) matters with that setting: every connection that asks for the forward takes over the socket path, and when a short one (a quick `ssh`, an `rsync`) closes, the path is dead while your long-lived connection still holds a listener nothing can reach. With one shared connection, only the first asks. After changing the config, close the shared connection (`ssh -O exit myserver`) and reconnect.

### 3. Server

Clone this repository on the server too (here into `~/clip-forward`), then put the stand-in on PATH:

```bash
ln -s ~/clip-forward/xclip ~/.local/bin/xclip    # any directory ahead of /usr/bin on PATH
```

Claude Code finds the stand-in through its PATH on each Ctrl+V, so sessions already running pick it up. Check with `command -v xclip` in the shell you start Claude Code from.

### Check

Copy an image on the laptop, then on the server run `xclip -selection clipboard -t TARGETS -o`: it prints an image type. Press Ctrl+V in Claude Code: the prompt shows `[Image #1]`.

## Security

- **Any process running as you on the server can read the clipboard image while the forward is up**, at any time, not only when you press Ctrl+V. That includes an agent session tricked by a malicious page. After pasting a sensitive screenshot, copy something else.
- **Text is never sent**, so copied passwords stay on the laptop. The stand-in refuses every read that is not `TARGETS` or `image/*`. The laptop answers only those two kinds of request, and serves a referenced file only when its first bytes are those of PNG, JPEG, WebP or GIF.
- The socket lives in your runtime directory (`/run/user/UID`, mode 0700) on both machines, not on a TCP port, so other users on either machine cannot reach it.

## Troubleshooting

- **Each request is logged on the laptop:** `journalctl --user -u 'clip-image@*'` shows the request, what answered it (`answered from the clipboard's image/png`, `answered from the file …`) or why nothing did.
- **No socket on the server** (`ls -la /run/user/$(id -u)/clip-image.sock`): the forward is not up. Check the `RemoteForward` line and reconnect with `ssh -O exit myserver` first.
- **Testing the whole path without disturbing the clipboard:** copying a command to run it, or its output to report it, replaces the image. From the laptop, `ssh myserver '~/.local/bin/xclip -selection clipboard -t TARGETS -o'` goes server and back through the forward.
- **The image comes back with other bytes than you copied:** a clipboard manager such as GPaste takes copied images over and offers them anew, re-encoded. Claude Code does not mind.
- **Ctrl+V in VS Code's terminal:** on Linux, VS Code's terminal paste is Ctrl+Shift+V, so Ctrl+V reaches Claude Code unless you have rebound it.

## Protocol

One request line per connection; the laptop answers and closes.

| Request | Reply |
|---|---|
| `targets` | the image types on the clipboard, one per line; empty when there are none |
| `image/<type>` | the size in bytes on a line, then the bytes; empty when there is no such image. `image/png` answers whichever of PNG, JPEG, WebP or GIF the clipboard holds, PNG first, then a referenced image file |

The laptop reads the whole image before sending anything, so a clipboard tool that fails sends nothing, and the stand-in checks the size, so a connection dropped mid-image pastes nothing rather than a broken image. Update both ends together when the protocol changes.

## Tests

`tests/test.sh` runs the stand-in against the laptop script, served by `systemd-socket-activate` as the socket unit does, with stub clipboard tools for both xclip and wl-paste. It includes Claude Code's two commands verbatim, and needs `systemd-socket-activate` and `ncat`.

## License

AGPL-3.0-or-later.
