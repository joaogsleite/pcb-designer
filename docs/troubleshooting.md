# Troubleshooting

## `brew install --cask kicad` fails: "sudo: a terminal is required"

Homebrew's cask copies the demos artifact to
`/Library/Application Support/kicad`, which needs admin rights. In an
interactive Terminal.app that just prompts for your password — fine. In an
agent/CI shell there's no TTY and it fails. Solutions:

- Run `./scripts/install.sh` yourself in Terminal.app, or
- Pre-create the directory once: `sudo mkdir -p "/Library/Application Support/kicad"`, or
- Use the installer's automatic fallback (official DMG → `/Applications/KiCad`,
  symlinks in `~/.local/bin`) — no sudo involved.

## `kicad-cli: command not found`

The binary lives in the app bundle; it must be on your PATH. Homebrew symlinks
it to `/opt/homebrew/bin` (already on PATH). DMG installs symlink it to
`~/.local/bin` — if your shell doesn't have that on PATH, add:

```sh
export PATH="$HOME/.local/bin:$PATH"   # ~/.zshenv
```

`scripts/verify-install.sh` tells you exactly which case you're in. The repo
scripts also look in `/opt/homebrew/bin`, `~/.local/bin` and the app bundle
directly (`scripts/lib.sh`), so they work even before PATH is fixed.

## Linux: Flatpak/AppImage installed, scripts can't find KiCad

By design: the repo scripts expect a native package install (`kicad-cli` on
PATH, share dir `/usr/share/kicad`, distro `python3` importing `pcbnew`).
Flatpak's sandbox (unpredictable paths, restricted filesystem access) and
AppImage's mount-point runtime break those lookups. Install via your distro
packages instead — `scripts/install.sh` does this per distro family
(see [installation](installation.md#linux)). If you must keep a Flatpak
install for the GUI, install the native package alongside it just for the
CLI/scripts; they coexist fine.

## macOS blocks the app on first launch (Gatekeeper)

Open the app once from Finder/`open /Applications/KiCad/KiCad.app` and approve
the prompt. DMG installs done by the script already strip quarantine
(`xattr -dr com.apple.quarantine`); Homebrew handles it for its own installs.

## `Fontconfig error: Cannot load default config file: No such file: (null)`

Harmless stderr noise from `kicad-cli` in shells without fontconfig setup.
Commands still succeed; ignore it (or filter stderr in your own pipelines).

## `Failed to load board: Unexpected … in …kicad_pcb, line N`

The file is malformed S-expression (often a hand-written `(setup …)` block
with keys KiCad 10 doesn't accept, or a truncated edit). Regenerate the board
with `pcbnew` instead of hand-writing it — see
[python-pcbnew](python-pcbnew.md). `kicad-cli pcb upgrade` can migrate older
but valid files.

## DRC: `invalid_outline` on a new project

Expected: a fresh board has no `Edge.Cuts` outline. Draw the board edge in
the PCB Editor (or add outline segments in your generation script), then
re-run `scripts/check.sh`.

## DRC: `solder_mask_bridge` / unconnected pads after generation

Usually pads/tracks are on different (unnamed) nets. Create named nets with
`pcbnew.NETINFO_ITEM`, then `pad.SetNetCode(code); pad.SetNet(net)` and
`track.SetNetCode(code)` — see `projects/blink-led/generate_board.py`.

## `assert ""traits"" failed in Get(): create wxApp before calling this`

Your generation script used `pcbnew.BOARD()` before creating a wxWidgets app.
Add `import wx; app = wx.App(redirect=False)` before importing/using pcbnew.

## `python3: command not found` / no working system Python

The repo scripts need a working system `python3` (≥ 3.8) in addition to
KiCad's bundled interpreter. Run `./scripts/install.sh` — it installs one
if missing. On macOS that means Homebrew (`brew install python`); if
Homebrew itself is missing, the installer exits and asks you to install
it from <https://brew.sh> first. Note a bare `/usr/bin/python3` on a fresh
Mac may be a stub that fails until the Xcode Command Line Tools are
present — `scripts/verify-install.sh` executes the interpreter to check,
rather than trusting its path. This is unrelated to `pcbnew`: on macOS the
system Python still cannot import `pcbnew` (see below).

## `import pcbnew` fails under system Python

Expected on macOS — `pcbnew` only loads in KiCad's bundled interpreter
(`find_bundled_python` in `scripts/lib.sh`); the system Python is not it.
On Linux with a native package, the distro `python3` *is* the right one —
if the import fails there, KiCad's Python package isn't installed
(reinstall via `scripts/install.sh`).

## ERC/DRC "passes" but reports say otherwise

`kicad-cli` exits 0 without `--exit-code-violations` even when violations
exist. The repo wrappers always pass the flag (and `--severity-error`);
if you call the CLI directly, add it too.

## `pcb render` fails headlessly

The 3D render needs a display/OpenGL. `scripts/export.sh` treats it as
best-effort (warns and continues); run it from a desktop session if you need
the PNG.
