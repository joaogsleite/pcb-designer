# Installing KiCad (macOS & Linux)

Verified on macOS (Apple M4, macOS 26.6, Homebrew — KiCad **10.0.9**).
Linux uses native distro packages (see the Linux section below); the rest of
this repo (`kicad-cli`, scripts, docs) is identical on both.

## One command

```sh
./scripts/install.sh
./scripts/verify-install.sh
```

This installs a working system `python3` (≥ 3.8) if one is missing — via
Homebrew on macOS, or as part of the distro package command on Linux — then
installs KiCad and verifies everything. The system `python3` is separate
from KiCad's bundled Python, which remains the interpreter that can import
`pcbnew` on macOS (see [Python / `pcbnew`](python-pcbnew.md)).

On macOS, if neither a working `python3` nor Homebrew is present, the
installer exits and asks you to install Homebrew first (from
<https://brew.sh>), then re-run it. It does not install Homebrew for you.

Run the installer yourself in Terminal.app: the Homebrew method asks for your
password once (to create `/Library/Application Support/kicad` for the demos
folder). In a non-interactive shell that prompt fails with
`sudo: a terminal is required to read the password` — the installer detects
that and falls back to the sudo-free DMG method automatically.

## Method 1 — Homebrew (primary)

```sh
brew install --cask kicad
```

Installs into `/Applications/KiCad/` and symlinks `kicad-cli` (and the other
suite binaries) into `/opt/homebrew/bin`. Keeps KiCad updateable with
`brew upgrade --cask kicad`.

## Method 2 — Official DMG (no sudo, fallback)

```sh
# What scripts/install.sh does:
brew info --cask kicad --json=v2   # -> DMG URL (or use the Homebrew download cache)
hdiutil attach -nobrowse -readonly kicad-unified-universal-10.0.9.dmg
ditto /Volumes/KiCad/KiCad /Applications/KiCad
xattr -dr com.apple.quarantine /Applications/KiCad
ln -s /Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli ~/.local/bin/kicad-cli
```

Notes:

- The DMG contains a `KiCad/` folder with one `.app` per tool
  (`KiCad.app`, `PCB Editor.app`, `Schematic Editor.app`, …) plus a top-level
  `demos/` folder. Only the app suite is copied; demos are skipped (they're
  also inside the app bundle's resources).
- If `/Applications` isn't writable, the suite goes to `~/Applications/KiCad`.
- The download URL is read from Homebrew's cask metadata at runtime, so the
  installer script doesn't hard-code a version. A previously downloaded DMG
  in `~/Library/Caches/Homebrew/downloads/` is reused when present.

## Linux

`scripts/install.sh` detects the distro from `/etc/os-release` and runs
the matching native install (run it in a terminal; it uses `sudo`). Python 3
rides along in the same package command (`python` on Arch, `python3`
elsewhere); if KiCad is already installed but `python3` is missing, the
script installs just the Python package and exits.

| Distro family | What the script runs |
|---|---|
| Arch / Manjaro / EndeavourOS | `sudo pacman -S --needed kicad python` |
| Debian / Ubuntu (+ derivatives) | adds `ppa:kicad/kicad-10.0-releases` if available, then `sudo apt-get install -y kicad python3` |
| Fedora / RHEL | `sudo dnf copr enable -y g/kicad/kicad`, then `sudo dnf install -y kicad python3` |
| openSUSE | `sudo zypper install -y kicad python3` |

Anything else: install KiCad 9/10 with your package manager (see
<https://www.kicad.org/download/linux/>), then run `scripts/verify-install.sh`.

**Native packages are required for this repo's scripts.** Flatpak and
AppImage installs put `kicad-cli` and Python inside a sandbox/mount point
that the scripts' path lookups can't reliably use, and the Flatpak sandbox
also restricts filesystem access to project folders. On Linux the scripts
expect:

- `kicad-cli` on PATH (`/usr/bin/kicad-cli` typically)
- share dir `/usr/share/kicad` (symbols/footprints/template)
- the distro `python3` importing `pcbnew` directly (no separate bundled
  interpreter — `scripts/lib.sh` test-imports candidates to find it)

User config lives in `~/.config/kicad/` on Linux
(`~/Library/Preferences/kicad/` on macOS).

## Where things live

| Thing | Path |
|---|---|
| App suite (macOS) | `/Applications/KiCad/*.app` |
| Share dir (libraries) | macOS: `KiCad.app/Contents/SharedSupport`; Linux: `/usr/share/kicad` |
| `kicad-cli` (Linux) | `/usr/bin/kicad-cli` (on PATH) |
| Python with `pcbnew` (Linux) | distro `python3` (e.g. `/usr/bin/python3`) |
| User config (Linux) | `~/.config/kicad/` |
| `kicad-cli` | Homebrew: `/opt/homebrew/bin/kicad-cli`; DMG: `~/.local/bin/kicad-cli` → `.../KiCad.app/Contents/MacOS/kicad-cli` |
| Symbols | `KiCad.app/Contents/SharedSupport/symbols/*.kicad_sym` |
| Footprints | `KiCad.app/Contents/SharedSupport/footprints/*.pretty` |
| 3D models | `KiCad.app/Contents/SharedSupport/footprints/…/*.3dshapes` (in `3dmodels/`) |
| Bundled Python | `KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3.9` |
| Global config | `~/Library/Preferences/kicad/` (created on first GUI run) |
| Demos (Homebrew) | `/Library/Application Support/kicad/demos` |

## First launch

Open `/Applications/KiCad/KiCad.app` once and approve any macOS security
prompt. (DMG installs via the script strip the quarantine flag; Homebrew
installs are handled by Homebrew.) KiCad then offers to download symbols /
footprints / 3D libraries on demand — **not needed for this setup**: the
official libraries already ship inside the app bundle and are wired up by
the global library tables on first run.

## Size & requirements

DMG ≈ 1.3 GB; unpacked suite ≈ 4 GB. The installer checks for ≥ 6 GB free.
`verify-install.sh` confirms `kicad-cli`, `pcbnew`, the libraries and PATH.

## Upgrade / uninstall

```sh
brew upgrade --cask kicad        # Homebrew installs
brew uninstall --cask kicad      # remove Homebrew install

# Linux: use the distro's normal upgrade/remove (pacman -Syu / apt upgrade /
# dnf upgrade / zypper update), or remove the package (pacman -R / apt remove /
# dnf remove) and, on Debian/Ubuntu, the PPA if added.

# DMG installs: delete /Applications/KiCad (and the ~/.local/bin symlinks),
# then re-run scripts/install.sh --force

# Python is not removed by uninstalling KiCad: on macOS use
# `brew uninstall python` if you want it gone; on Linux remove the
# python3/python package with your distro's normal remove command.
```

User settings survive in `~/Library/Preferences/kicad/` either way.
