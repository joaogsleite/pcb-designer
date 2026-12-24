# KiCad project — instructions for AI agents

This repo is a KiCad 10 workspace driven from the terminal, with any AI
agent (this file is also linked as `CLAUDE.md`) or directly by a human.
KiCad itself is the GUI the user opens; everything here is scriptable
through `kicad-cli` and KiCad's bundled Python (`pcbnew`).

## Layout

- `projects/<name>/` — one KiCad project per folder
  (`<name>.kicad_pro`, `.kicad_sch`, `.kicad_pcb`; outputs in `fab/` and `reports/`)
- `projects/blink-led/` — first project: minimal working example (DRC-clean generated board)
- `scripts/` — install / verify / new-project / check / export (see `docs/`)
- `docs/` — installation, workflow, CLI cheatsheet, `pcbnew`, troubleshooting

## Rules

1. **Prerequisites**: Python 3 and KiCad must be installed first
   (`./scripts/install.sh`, which installs a missing system `python3` and
   then KiCad; check with `./scripts/verify-install.sh`).
   `kicad-cli` is the interface; don't assume the GUI is running.
2. **Creating boards programmatically**: use the Python that can import
   `pcbnew` (`scripts/lib.sh` → `find_bundled_python`): KiCad's bundled
   Python 3.9 on macOS (the system `python3` cannot import it there), or the
   distro `python3` on Linux native packages. Always create a
   `wx.App(redirect=False)` before using `pcbnew.BOARD()`.
   See `docs/python-pcbnew.md` and `projects/blink-led/generate_board.py`.
3. **Editing `.kicad_sch` / `.kicad_pcb` by hand**: changes are S-expressions;
   a malformed file makes `kicad-cli` fail to load the board/schematic.
   Prefer generation scripts (`pcbnew`) or small, targeted edits, and prove
   the result with `check.sh` immediately afterwards.
4. **Always finish with checks**: run `scripts/check.sh <project>` (ERC + DRC)
   after any schematic/board change and report the result. A fresh board with
   no `Edge.Cuts` outline reports `invalid_outline` — expected until outlined.
5. **Exports**: `scripts/export.sh <project>` writes Gerbers/drill/placement/
   netlist/BOM/PDF/SVG/render into `<project>/fab/`, plus
   `<project>/fab/gerbers.zip` — a flat, JLCPCB-ready archive
   (manufacturing gerbers + drill) the user can upload as-is at
   jlcpcb.com (Instant Quote). When asked how to order from JLCPCB, point
   them at that zip and remind them to verify layers/thickness/dimensions
   against the `.kicad_pcb` setup in JLCPCB's viewer. The zip is for
   bare-board fabrication; JLCPCB SMT assembly additionally needs a BOM/CPL
   with supplier part numbers. Don't commit `fab/` or `reports/`
   (git-ignored), and don't commit `*.kicad_prl` (local user state).
6. **Libraries**: the official symbol/footprint/3D libraries ship in the
   KiCad share dir (macOS: app bundle `Contents/SharedSupport/…`; Linux:
   `/usr/share/kicad/…` — see `kicad_share_dir` in `scripts/lib.sh`) and are
   referenced by the global library tables. Don't vendor copies into projects
   unless a project genuinely needs a custom library (then add a verified copy
   under the project dir and reference it relatively).
7. **No MCP/live-GUI control** in this setup by design — if asked for it, see
   the "Deferred" note in `docs/agent-workflow.md` first.
8. **Deliverables & validation**: A finished project delivers a complete,
   manufacturable schematic and routed PCB under `projects/<name>/`; if it is
   generated programmatically, keep the reproducible generation script in the
   project; its BOM gives exact manufacturer part numbers (including verified
   LCSC `C…` numbers where applicable — see rule 9). For non-trivial
   boards, keep design notes in the project `README.md` documenting component
   selection and datasheet references, applicable power, thermal, current and
   isolation calculations, programming/recovery procedure, GPIO/interface
   mapping, PCB dimensions and stackup, and applicable safety standards and
   assumptions. Resolve all ERC/DRC violations or explicitly justify
   exceptions; flag unmet requirements and unverified assumptions — never
   silently downgrade a specification, and never claim safety or electrical
   compliance from ERC/DRC alone.
9. **LCSC part numbers (BOM)**: every populated (non-DNP) symbol must carry a
   hidden `LCSC` property with its verified `C…` number. For generated
   schematics the source of truth is the generator's component table (e.g.
   `COMP` in `generate_schematic.py`) — never hand-edit `.kicad_sch` or
   `fab/bom.csv` as the only copy. `scripts/export.sh` always exports
   `fab/bom.csv` with an `LCSC` column (grouped by Value+Footprint+LCSC) and
   warns on populated parts missing a number. Verify each number against the
   actual LCSC/JLCPCB listing (exact MPN, specs, package) — never guess or
   invent a C-number. A blank `LCSC` is a documented exception only (part not
   on LCSC / no verified match): list it in the project README/BOM notes,
   never silently leave it, and consign it or source it by MPN. An LCSC
   number only enables JLCPCB matching — THT parts additionally need JLCPCB
   wave/hand-solder eligibility, otherwise source by MPN (PCBWay/AISLER),
   consign, or hand-assemble. See `docs/agent-workflow.md` § BOM and LCSC.

## Handy commands

```sh
make install                            # install Python 3 (if missing) + KiCad, verify
make new    PROJECT=projects/my-board   # scaffold
make check  PROJECT=projects/my-board   # ERC + DRC
make export PROJECT=projects/my-board   # fab outputs incl. gerbers.zip for JLCPCB
make example                            # prove the pipeline on blink-led
```

## Docs map

- `docs/installation.md` — install methods, paths, upgrade/uninstall
- `docs/agent-workflow.md` — prompting patterns for schematic/PCB work
- `docs/kicad-cli-cheatsheet.md` — exact commands used by the scripts
- `docs/python-pcbnew.md` — bundled Python, generation recipes, gotchas
- `docs/troubleshooting.md` — Gatekeeper, PATH, Fontconfig noise, load errors
