#!/usr/bin/env bash
# Install Python 3 (if missing) and KiCad (macOS or Linux), then verify.
# Run this yourself in a terminal (package installation asks for your
# password via sudo).
#
# Usage:
#   ./scripts/install.sh              # auto-detect OS/distro, install, verify
#   ./scripts/install.sh --force      # reinstall KiCad even if kicad-cli works
#   ./scripts/install.sh --brew-only  # macOS only: Homebrew, no DMG fallback
#
# Python: a working system python3 (>= 3.8) is required by the repo scripts;
# it is installed only if missing (Homebrew on macOS, distro packages on
# Linux). On macOS a missing python3 with no Homebrew exits with instructions
# to install Homebrew first. This system Python is separate from KiCad's
# bundled Python, which still provides pcbnew on macOS.
# macOS:  brew install --cask kicad, with a sudo-free official-DMG fallback
#         (used when brew cannot prompt for a password, e.g. no TTY).
# Linux:  distro packages — Arch (pacman), Debian/Ubuntu (KiCad PPA, then apt),
#         Fedora (COPR), openSUSE (zypper). Flatpak/AppImage are NOT installed
#         by this script (their sandboxes break the repo scripts); see
#         docs/installation.md.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib.sh
source "$SCRIPT_DIR/lib.sh"

BREW_ONLY=0
FORCE=0
for arg in "$@"; do
    case "$arg" in
        --brew-only) BREW_ONLY=1 ;;
        --force) FORCE=1 ;;
        -h|--help) grep '^#' "$0" | sed 's/^# //'; exit 0 ;;
        *) die "unknown argument: $arg (try --help)" ;;
    esac
done

OS="$(uname -s)"
log "$OS $(uname -m)"

# Disk space: the macOS DMG is ~1.3 GB, the unpacked suite ~4 GB; distro
# packages need less, but keep the same conservative check everywhere.
FREE_MB="$(df -m / | tail -1 | awk '{print $4}')"
[ "$FREE_MB" -gt 6000 ] || die "only ${FREE_MB} MB free on /; KiCad needs ~6 GB during install"
log "disk: ${FREE_MB} MB free"

# A working system python3 for the repo scripts (JSON parsing in this
# installer and new-project.sh). Deliberately executes the interpreter:
# on a fresh Mac /usr/bin/python3 can be a stub that fails until the
# Xcode Command Line Tools are present. This is NOT the pcbnew python —
# on macOS that remains KiCad's bundled interpreter (see lib.sh).
python3_ok() {
    command -v python3 >/dev/null 2>&1 || return 1
    python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 8) else 1)' >/dev/null 2>&1
}

log_python3() {
    log "python3 already installed: $(python3 --version 2>&1) ($(command -v python3))"
}

ensure_python_macos() {
    if python3_ok; then
        log_python3
        return 0
    fi
    command -v brew >/dev/null 2>&1 || die "a working python3 was not found and Homebrew is not installed. \
Install Homebrew from https://brew.sh, then re-run ./scripts/install.sh"
    log "python3 not found (or too old); installing via Homebrew: brew install python"
    brew install python || die "Homebrew Python install failed; see docs/troubleshooting.md"
    hash -r 2>/dev/null || true
    python3_ok || die "python3 still not working after 'brew install python'; see docs/troubleshooting.md"
    log_python3
}

# Sets DISTRO_ID / DISTRO_ID_LIKE from /etc/os-release (Linux only).
detect_distro() {
    DISTRO_ID=""; DISTRO_ID_LIKE=""
    if [ -r /etc/os-release ]; then
        # shellcheck disable=SC1091
        . /etc/os-release
        DISTRO_ID="${ID:-}"; DISTRO_ID_LIKE="${ID_LIKE:-}"
    fi
}

ensure_python_linux() {
    if python3_ok; then
        log_python3
        return 0
    fi
    detect_distro
    log "python3 not found (or too old); installing it with your package manager..."
    case " $DISTRO_ID $DISTRO_ID_LIKE " in
        *" arch "*|*" manjaro "*|*" endeavouros "*)
            sudo pacman -S --needed python
            ;;
        *" debian "*|*" ubuntu "*)
            sudo apt-get update
            sudo apt-get install -y python3
            ;;
        *" fedora "*|*" rhel "*|*" centos "*)
            sudo dnf install -y python3
            ;;
        *" suse "*|*" opensuse "*)
            sudo zypper install -y python3
            ;;
        *)
            die "a working python3 was not found and there is no automated installer for distro \
'${DISTRO_ID:-unknown}'. Install python3 with your package manager, then re-run ./scripts/install.sh"
            ;;
    esac
    hash -r 2>/dev/null || true
    python3_ok || die "python3 still not working after installing it; see docs/troubleshooting.md"
    log_python3
}

already_ok() {
    local cli
    if cli="$(find_kicad_cli 2>/dev/null)" && "$cli" version >/dev/null 2>&1; then
        log "KiCad already installed: $("$cli" version) ($cli)"
        return 0
    fi
    return 1
}

finish() {
    log ""
    log "Installed. Verifying..."
    "$SCRIPT_DIR/verify-install.sh"
}

# ================================================================ macOS =====
try_brew() {
    command -v brew >/dev/null 2>&1 || { log "brew not found; skipping Homebrew"; return 1; }
    log "Installing via Homebrew: brew install --cask kicad"
    log "(Homebrew may prompt for your password to create /Library/Application Support/kicad)"
    if brew install --cask kicad; then
        hash -r 2>/dev/null || true
        already_ok
        return $?
    fi
    log "Homebrew install failed (often: no TTY for sudo). Falling back to the DMG method..."
    return 1
}

dmg_url() {
    local url=""
    if command -v brew >/dev/null 2>&1; then
        url="$(brew info --cask kicad --json=v2 2>/dev/null \
            | python3 -c 'import json,sys; print(json.load(sys.stdin)["casks"][0]["url"])' 2>/dev/null || true)"
    fi
    if [ -z "$url" ]; then
        local cached
        cached="$(ls -t "$HOME"/Library/Caches/Homebrew/downloads/*kicad*.dmg 2>/dev/null | head -1 || true)"
        [ -n "$cached" ] && url="file://$cached"
    fi
    [ -n "$url" ] || die "could not determine the KiCad DMG URL (is Homebrew present? Install Homebrew from https://brew.sh and re-run ./scripts/install.sh)"
    printf '%s\n' "$url"
}

try_dmg() {
    local url dmg="$HOME/Library/Caches/Homebrew/downloads/kicad-install.dmg"
    url="$(dmg_url)"
    case "$url" in
        file://*) dmg="${url#file://}" ;;
        *)
            mkdir -p "$(dirname "$dmg")"
            log "Downloading $url"
            curl -L --fail --progress-bar -o "$dmg" "$url"
            ;;
    esac
    [ -f "$dmg" ] || die "DMG not found: $dmg"

    local mount
    mount="$(hdiutil attach -nobrowse -readonly "$dmg" \
        | awk '/\/Volumes\// {print $NF}' | tail -1)"
    [ -n "$mount" ] && [ -d "$mount/KiCad/KiCad.app" ] \
        || die "unexpected DMG layout at: ${mount:-<not mounted>}"
    # shellcheck disable=SC2064
    trap "hdiutil detach '$mount' >/dev/null 2>&1 || true" EXIT

    local dest_root="/Applications/KiCad"
    [ -w /Applications ] || dest_root="$HOME/Applications/KiCad"
    mkdir -p "$(dirname "$dest_root")"
    # Replace a partial/broken previous copy, but only if it really is a KiCad suite.
    if [ -d "$dest_root/KiCad.app" ]; then
        log "Removing previous (incomplete) install at $dest_root"
        rm -rf "$dest_root"
    fi
    log "Copying app suite to $dest_root (a few GB, takes a minute)..."
    ditto "$mount/KiCad" "$dest_root"
    xattr -dr com.apple.quarantine "$dest_root" 2>/dev/null || true

    # Symlink the suite's command-line tools into ~/.local/bin (already on PATH
    # on most setups; the verify script will tell you if it is not).
    mkdir -p "$HOME/.local/bin"
    local bin
    for bin in "$dest_root"/KiCad.app/Contents/MacOS/*; do
        [ -f "$bin" ] && [ -x "$bin" ] || continue
        ln -sf "$bin" "$HOME/.local/bin/$(basename "$bin")"
    done
    hash -r 2>/dev/null || true
    hdiutil detach "$mount" >/dev/null 2>&1 || true
    trap - EXIT
    already_ok
}

install_macos() {
    if [ "$BREW_ONLY" -eq 1 ]; then
        try_brew || die "Homebrew install failed. Re-run without --brew-only for the DMG fallback."
    elif already_ok; then
        :
    elif ! try_brew; then
        try_dmg || die "Both Homebrew and DMG installs failed. See docs/troubleshooting.md"
    fi
    log "First launch: open /Applications/KiCad/KiCad.app once (or the GUI apps inside"
    log "it) and approve any macOS security prompt, then you are done."
}

# ================================================================ Linux =====
install_linux() {
    [ "$BREW_ONLY" -eq 0 ] || die "--brew-only is macOS/Homebrew only"

    detect_distro
    local id="$DISTRO_ID" id_like="$DISTRO_ID_LIKE"
    log "distro: ${id:-unknown} (${id_like:-no ID_LIKE})"
    case " $id $id_like " in
        *" arch "*|*" manjaro "*|*" endeavouros "*)
            command -v pacman >/dev/null || die "pacman not found on an Arch-like system?"
            sudo pacman -S --needed kicad python
            ;;
        *" debian "*|*" ubuntu "*)
            if command -v add-apt-repository >/dev/null 2>&1; then
                log "Adding KiCad PPA (ppa:kicad/kicad-10.0-releases); falling back to apt if unavailable..."
                sudo add-apt-repository -y ppa:kicad/kicad-10.0-releases || true
            fi
            sudo apt-get update
            sudo apt-get install -y kicad python3
            ;;
        *" fedora "*|*" rhel "*|*" centos "*)
            sudo dnf copr enable -y g/kicad/kicad || true
            sudo dnf install -y kicad python3
            ;;
        *" suse "*|*" opensuse "*)
            sudo zypper install -y kicad python3
            ;;
        *)
            die "No automated installer for distro '${id:-unknown}'. Install python3 and KiCad 9/10 \
with your package manager (or see https://www.kicad.org/download/linux/), then re-run \
./scripts/install.sh; verify with scripts/verify-install.sh. Native packages are required: \
the Flatpak/AppImage sandboxes break the repo scripts (docs/installation.md)."
            ;;
    esac
    hash -r 2>/dev/null || true
    already_ok || die "package installed but kicad-cli still not working; see docs/troubleshooting.md"
}

# ================================================================= main =====
# Python first, always (no-op if present): the DMG fallback below needs it,
# and a machine with KiCad but no system python3 should still be fixed
# rather than hitting the "already installed" early exit.
case "$OS" in
    Darwin) ensure_python_macos ;;
    Linux)
        [ "$BREW_ONLY" -eq 0 ] || die "--brew-only is macOS/Homebrew only"
        ensure_python_linux
        ;;
    *) die "unsupported OS: $OS (this installer supports macOS and Linux)" ;;
esac

if [ "$FORCE" -eq 0 ] && already_ok; then
    log "Nothing to do. Use --force to reinstall KiCad."
    exit 0
fi

case "$OS" in
    Darwin) install_macos ;;
    Linux)  install_linux ;;
    *) die "unsupported OS: $OS (this installer supports macOS and Linux)" ;;
esac

finish
