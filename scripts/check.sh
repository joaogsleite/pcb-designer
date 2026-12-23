#!/usr/bin/env bash
# Run schematic ERC and PCB DRC for a project. Reports land in <project>/reports/.
#
# Usage: scripts/check.sh <project-dir>
# Exit code is non-zero if ERC or DRC reports any violation
# (kicad-cli is invoked with --exit-code-violations).
# Note: a brand-new board with no Edge.Cuts outline reports invalid_outline.
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib.sh
source "$SCRIPT_DIR/lib.sh"

[ $# -eq 1 ] || die "usage: check.sh <project-dir>"
CLI="$(find_kicad_cli 2>/dev/null || true)"
[ -n "$CLI" ] || die "kicad-cli not found. Run scripts/install.sh first."

resolve_project "$1"
mkdir -p "$PROJECT_DIR/reports"
STATUS=0

# run_one <label> <report-file> <kicad-cli args...>
run_one() {
    local label="$1" report="$2"
    shift 2
    local output rc
    output="$("$CLI" "$@" 2>&1)"
    rc=$?
    printf '%s\n' "$output" | grep -E '^(Found|Saved)' || true
    if [ "$rc" -eq 0 ]; then
        echo "$label PASS (report: reports/$(basename "$report"))"
    else
        echo "$label FAIL (see reports/$(basename "$report"))"
        STATUS=1
    fi
}

if [ -f "$SCH_FILE" ]; then
    echo "ERC  $SCH_FILE"
    run_one "ERC" "$PROJECT_DIR/reports/erc.txt" \
        sch erc --exit-code-violations --severity-error \
        -o "$PROJECT_DIR/reports/erc.txt" "$SCH_FILE"
else
    echo "ERC  skipped (no $PROJECT_NAME.kicad_sch)"
fi

if [ -f "$PCB_FILE" ]; then
    echo "DRC  $PCB_FILE"
    run_one "DRC" "$PROJECT_DIR/reports/drc.txt" \
        pcb drc --exit-code-violations --severity-error \
        -o "$PROJECT_DIR/reports/drc.txt" "$PCB_FILE"
else
    echo "DRC  skipped (no $PROJECT_NAME.kicad_pcb)"
fi

exit "$STATUS"
