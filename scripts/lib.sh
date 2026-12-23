#!/usr/bin/env bash
# Common helpers for the KiCad scripts in this repo. Source, don't execute.
# shellcheck shell=bash

log() { printf '%s\n' "$*"; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }

# Locate the KiCad application bundle. Override with KICAD_APP=/path/to/KiCad.app
kicad_app_dir() {
    if [ -n "${KICAD_APP:-}" ]; then
        printf '%s\n' "$KICAD_APP"
        return 0
    fi
    local cand
    for cand in \
        "/Applications/KiCad/KiCad.app" \
        "$HOME/Applications/KiCad/KiCad.app"; do
        if [ -d "$cand/Contents/SharedSupport/footprints" ]; then
            printf '%s\n' "$cand"
            return 0
        fi
    done
    return 1
}

# Locate the KiCad share dir (symbols/, footprints/, template/, ...).
# macOS: <app>/Contents/SharedSupport. Linux: /usr/share/kicad (distro packages)
# or the Flatpak share tree. Override with KICAD_SHARE=/path/to/share/kicad
kicad_share_dir() {
    if [ -n "${KICAD_SHARE:-}" ] && [ -d "${KICAD_SHARE:-}/footprints" ]; then
        printf '%s\n' "$KICAD_SHARE"
        return 0
    fi
    local cand app
    if app="$(kicad_app_dir 2>/dev/null)" && [ -d "$app/Contents/SharedSupport/footprints" ]; then
        printf '%s\n' "$app/Contents/SharedSupport"
        return 0
    fi
    for cand in \
        "/usr/share/kicad" \
        "/usr/local/share/kicad" \
        "/var/lib/flatpak/app/org.kicad.KiCad/current/active/files/share/kicad" \
        "$HOME/.local/share/flatpak/app/org.kicad.KiCad/current/active/files/share/kicad"; do
        if [ -d "$cand/footprints" ]; then
            printf '%s\n' "$cand"
            return 0
        fi
    done
    return 1
}

# Locate kicad-cli. Override with KICAD_CLI=/path/to/kicad-cli
find_kicad_cli() {
    if [ -n "${KICAD_CLI:-}" ] && [ -x "${KICAD_CLI:-}" ]; then
        printf '%s\n' "$KICAD_CLI"
        return 0
    fi
    if command -v kicad-cli >/dev/null 2>&1; then
        command -v kicad-cli
        return 0
    fi
    local cand app
    for cand in \
        "/opt/homebrew/bin/kicad-cli" \
        "$HOME/.local/bin/kicad-cli" \
        "/usr/bin/kicad-cli" \
        "/usr/local/bin/kicad-cli"; do
        [ -x "$cand" ] && { printf '%s\n' "$cand"; return 0; }
    done
    if app="$(kicad_app_dir 2>/dev/null)"; then
        cand="$app/Contents/MacOS/kicad-cli"
        [ -x "$cand" ] && { printf '%s\n' "$cand"; return 0; }
    fi
    return 1
}

# Locate KiCad's bundled Python (the only interpreter that can import pcbnew).
# Override with KICAD_PYTHON=/path/to/python3.9
find_bundled_python() {
    if [ -n "${KICAD_PYTHON:-}" ] && [ -x "${KICAD_PYTHON:-}" ]; then
        printf '%s\n' "$KICAD_PYTHON"
        return 0
    fi
    local app cand
    if app="$(kicad_app_dir 2>/dev/null)"; then
        for cand in \
            "$app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3.9" \
            "$app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3"; do
            [ -x "$cand" ] && { printf '%s\n' "$cand"; return 0; }
        done
        # Fallback: any python3.x under the framework (version varies by release)
        cand="$(find "$app/Contents/Frameworks/Python.framework/Versions" \
            -maxdepth 3 -name 'python3.*' -type f -perm -111 2>/dev/null | sort | head -1)"
        [ -n "$cand" ] && [ -x "$cand" ] && { printf '%s\n' "$cand"; return 0; }
    fi
    # Linux native packages: the distro python3 imports pcbnew directly
    # (e.g. /usr/lib/python3/dist-packages on Debian/Ubuntu). Test-import it.
    if [ "$(uname -s)" != "Darwin" ]; then
        local pybin
        for pybin in python3 python3.13 python3.12 python3.11 python3.10; do
            command -v "$pybin" >/dev/null 2>&1 || continue
            if "$pybin" -c 'import pcbnew' >/dev/null 2>&1; then
                command -v "$pybin"
                return 0
            fi
        done
    fi
    return 1
}

# Resolve a project to its .kicad_pro/.kicad_sch/.kicad_pcb files.
# Accepts a project directory path (e.g. projects/my-board) or a bare project
# name (e.g. my-board), which is resolved to <repo>/projects/<name>.
# Sets PROJECT_DIR, PROJECT_NAME, PRO_FILE, SCH_FILE, PCB_FILE.
resolve_project() {
    local dir="${1:?usage: resolve_project <project-dir>|<project-name>}"
    if [ ! -d "$dir" ]; then
        local lib_dir repo_root
        lib_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
        repo_root="$(dirname "$lib_dir")"
        if [ -d "$repo_root/projects/$dir" ]; then
            dir="$repo_root/projects/$dir"
        elif [ -d "projects/$dir" ]; then
            dir="projects/$dir"
        else
            die "project not found: $dir (tried as path and as $repo_root/projects/$dir)"
        fi
    fi
    PROJECT_DIR="$(cd "$dir" && pwd)"
    local pros=("$PROJECT_DIR"/*.kicad_pro)
    [ -e "${pros[0]:-}" ] || die "no .kicad_pro file in $PROJECT_DIR"
    [ "${#pros[@]}" -eq 1 ] || die "multiple .kicad_pro files in $PROJECT_DIR: ${pros[*]}"
    PRO_FILE="${pros[0]}"
    PROJECT_NAME="$(basename "$PRO_FILE" .kicad_pro)"
    SCH_FILE="$PROJECT_DIR/$PROJECT_NAME.kicad_sch"
    PCB_FILE="$PROJECT_DIR/$PROJECT_NAME.kicad_pcb"
}
