#!/usr/bin/env bash
# Verify a KiCad installation: kicad-cli, bundled Python/pcbnew, libraries, PATH.
# Exit code 0 only if everything needed by the other scripts works.
set -u

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib.sh
source "$SCRIPT_DIR/lib.sh"

FAILURES=0
ok()   { printf '  ok   %s\n' "$*"; }
bad()  { printf '  FAIL %s\n' "$*"; FAILURES=$((FAILURES + 1)); }

echo "== KiCad installation check =="

# System python3 for the repo scripts (install.sh's DMG parsing); distinct
# from the pcbnew-capable interpreter checked below.
if command -v python3 >/dev/null 2>&1 \
    && python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 8) else 1)' >/dev/null 2>&1; then
    ok "python3: $(python3 --version 2>&1) ($(command -v python3))"
else
    bad "working python3 (>= 3.8) not found. Run scripts/install.sh (on macOS without Homebrew it will ask you to install Homebrew first)"
fi

CLI="$(find_kicad_cli 2>/dev/null || true)"
if [ -n "$CLI" ]; then
    VERSION="$("$CLI" version 2>/dev/null | head -1)"
    ok "kicad-cli: $VERSION ($CLI)"
else
    bad "kicad-cli not found. Run scripts/install.sh"
fi

if command -v kicad-cli >/dev/null 2>&1; then
    ok "kicad-cli is on PATH"
else
    bad "kicad-cli is not on PATH for new shells (found at: ${CLI:-none})."
    echo "       Add its directory to PATH in ~/.zshenv, e.g.:"
    echo "         export PATH=\"\$HOME/.local/bin:\$PATH\""
fi

SHARE="$(kicad_share_dir 2>/dev/null || true)"
if [ -n "$SHARE" ]; then
    ok "share dir: $SHARE"
    [ -d "$SHARE/symbols" ] \
        && ok "symbol libraries present" \
        || bad "symbol libraries missing under $SHARE/symbols"
    [ -d "$SHARE/footprints" ] \
        && ok "footprint libraries present" \
        || bad "footprint libraries missing under $SHARE/footprints"
else
    bad "KiCad share dir not found (looked in the macOS app bundle, /usr/share/kicad, /usr/local/share/kicad, Flatpak)"
fi

PY="$(find_bundled_python 2>/dev/null || true)"
if [ -n "$PY" ]; then
    ok "Python (pcbnew): $PY"
    PCBVER="$("$PY" -c 'import wx; wx.App(redirect=False); import pcbnew; print(pcbnew.GetBuildVersion())' 2>/dev/null || true)"
    if [ -n "$PCBVER" ]; then
        ok "pcbnew importable (KiCad $PCBVER)"
    else
        bad "bundled Python exists but 'import pcbnew' failed (see docs/python-pcbnew.md)"
    fi
else
    bad "Python with pcbnew not found (bundled interpreter on macOS, distro python3 on Linux); pcbnew scripts will not work"
fi

echo ""
if [ "$FAILURES" -eq 0 ]; then
    echo "All checks passed."
    exit 0
else
    echo "$FAILURES check(s) failed. See docs/troubleshooting.md"
    exit 1
fi
