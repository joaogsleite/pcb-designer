#!/usr/bin/env bash
# Export fabrication + documentation outputs for a project into <project>/fab/.
#
# Usage: scripts/export.sh <project-dir>
#
# Produces:
#   fab/gerbers/            Gerber layers (all board layers)
#   fab/drill/              Excellon drill files (PTH/NPTH) + drill report
#   fab/gerbers.zip         JLCPCB-ready upload: manufacturing gerbers +
#                           drill, flattened (no Fab/Courtyard/User layers).
#                           Upload it as-is at jlcpcb.com (Instant Quote);
#                           on the JLCPCB side set layers/thickness to match
#                           the board setup in the .kicad_pcb file.
#   fab/placement.csv       pick-and-place positions (mm)
#   fab/<name>.netlist      KiCad netlist (s-expression)
#   fab/bom.csv             bill of materials
#   fab/schematic.pdf       schematic PDF
#   fab/schematic-svg/      schematic SVGs (one per sheet)
#   fab/board.png           3D-style top render (best effort)
#
# Gerbers/drill/netlist/BOM/PDF failures fail the script; the PNG render is
# best-effort (it needs a display/OpenGL and may be skipped headlessly).
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib.sh
source "$SCRIPT_DIR/lib.sh"

[ $# -eq 1 ] || die "usage: export.sh <project-dir>"
CLI="$(find_kicad_cli 2>/dev/null || true)"
[ -n "$CLI" ] || die "kicad-cli not found. Run scripts/install.sh first."

resolve_project "$1"
FAB="$PROJECT_DIR/fab"
mkdir -p "$FAB/gerbers" "$FAB/drill" "$FAB/schematic-svg"
STATUS=0

step() { if [ $? -eq 0 ]; then echo "ok   $1"; else echo "FAIL $1"; STATUS=1; fi; }

if [ -f "$PCB_FILE" ]; then
    "$CLI" pcb export gerbers -o "$FAB/gerbers" "$PCB_FILE" >/dev/null 2>&1; step "gerbers -> fab/gerbers/"
    "$CLI" pcb export drill --format excellon --generate-report \
           --report-path "$FAB/drill/drill-report.txt" \
           -o "$FAB/drill" "$PCB_FILE" >/dev/null 2>&1; step "drill -> fab/drill/"
    # JLCPCB-ready zip: every manufacturing gerber (all copper incl. inner
    # layers, masks, paste, silkscreen, Edge.Cuts) + drill files, flattened
    # at the archive root. Non-manufacturing layers (Adhesive, Courtyard,
    # Fab, Margin, User_*, job file) are left out. rm -f first so a re-run
    # never carries stale entries from a previous export.
    JLC_ZIP="$FAB/gerbers.zip"
    rm -f "$JLC_ZIP"
    shopt -s nullglob
    jlc_files=()
    for f in "$FAB/gerbers"/*; do
        case "$(basename "$f")" in
            *_Adhesive.*|*_Courtyard.*|*_Fab.*|*-Margin.*|*_Margin.*|*-User_*|*-job.gbrjob) continue ;;
        esac
        jlc_files+=("$f")
    done
    for f in "$FAB/drill"/*.drl; do jlc_files+=("$f"); done
    shopt -u nullglob
    if [ "${#jlc_files[@]}" -gt 0 ] && command -v zip >/dev/null 2>&1; then
        zip -q -j "$JLC_ZIP" "${jlc_files[@]}"; step "gerbers.zip -> fab/gerbers.zip"
    else
        echo "FAIL jlcpcb zip (no gerber/drill files, or 'zip' not installed)"; STATUS=1
    fi
    "$CLI" pcb export pos --format csv --units mm \
           -o "$FAB/placement.csv" "$PCB_FILE" >/dev/null 2>&1; step "placement.csv"
    "$CLI" pcb render --width 1600 --height 1200 \
           -o "$FAB/board.png" "$PCB_FILE" >/dev/null 2>&1 \
        && echo "ok   board.png" || echo "warn board.png skipped (render unavailable)"
else
    echo "skip board exports (no $PROJECT_NAME.kicad_pcb)"
fi

if [ -f "$SCH_FILE" ]; then
    "$CLI" sch export netlist -o "$FAB/$PROJECT_NAME.netlist" "$SCH_FILE" >/dev/null 2>&1; step "netlist"
    "$CLI" sch export bom -o "$FAB/bom.csv" "$SCH_FILE" >/dev/null 2>&1; step "bom.csv"
    "$CLI" sch export pdf -o "$FAB/schematic.pdf" "$SCH_FILE" >/dev/null 2>&1; step "schematic.pdf"
    "$CLI" sch export svg -o "$FAB/schematic-svg" "$SCH_FILE" >/dev/null 2>&1; step "schematic-svg/"
else
    echo "skip schematic exports (no $PROJECT_NAME.kicad_sch)"
fi

echo ""
echo "Outputs in $FAB (exit: $STATUS)"
exit "$STATUS"
