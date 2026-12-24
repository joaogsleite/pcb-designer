# Using KiCad with an AI agent

AI-agent sessions in this repo follow `AGENTS.md` at the root (also linked
as `CLAUDE.md`): work through `kicad-cli` and generation scripts, finish
every change with ERC/DRC, and keep generated output out of git. This page
is the human-facing version. The same scripts work from a plain terminal —
no agent is required for setup, checks, or exports.

## The loop

```
prompt your AI agent ──▶ edit/generate (pcbnew script or targeted file edits)
                                │
                                ▼
                         scripts/check.sh     (ERC + DRC, must pass)
                                │
                                ▼
                         scripts/export.sh    (Gerbers, drill, BOM, netlist, PDF…)
                                │
                                ▼
                         open the .kicad_pro in the KiCad GUI to review / hand-tune
```

## Creating a new board

```sh
make new PROJECT=projects/my-board
```

Then ask your agent something like:

> "In `projects/my-board`, generate the board with a pcbnew script:
> 50×40 mm outline, MCU footprint U1 at …, crystal + 2 caps, USB-C connector,
> 5 V → 3.3 V regulator. Route power on F.Cu. Run check.sh and export.sh
> and show me the DRC report."

The agent will write a generation script next to the project (model:
[`projects/blink-led/generate_board.py`](../projects/blink-led/generate_board.py)),
run it with KiCad's bundled Python, then run `check.sh`. It should not claim
success from the script alone — only from a clean DRC.

## Creating/editing the schematic

Schematics are the part `pcbnew` can't generate. Options, in order:

1. **Draw it in the GUI** (Schematic Editor) — most reliable for real designs.
   The agent then runs ERC and fixes issues it can see in the report.
2. **Targeted S-expression edits** by the agent — viable for small changes
   (rename a net, change a value/footprint property). Always re-run ERC.
3. **Full generation** — possible but fiddly (symbols must be embedded in
   `lib_symbols`, pins/wires/junctions must line up). Only for deliberately
   generated designs; expect iteration against ERC.

## BOM and LCSC part numbers

Every **populated** symbol carries a hidden custom property named exactly
`LCSC` whose value is its LCSC/JLCPCB part number (`C…`, e.g. `C14663`).
`scripts/export.sh` always exports it: `fab/bom.csv` has columns
`Refs,Value,Footprint,LCSC,Qty,DNP`, identical parts (same
`Value`+`Footprint`+`LCSC`) are grouped into one row for JLCPCB assembly,
and the `LCSC` column is present even when empty. After writing the BOM,
`export.sh` lists (as a warning only, never a failure) the populated —
non-DNP — refs whose `LCSC` is blank, so legacy projects without LCSC data
still export.

A blank `LCSC` means the part is **not JLCPCB-assemblable via LCSC**:
consign that part to JLCPCB, or source it by manufacturer part number (MPN)
elsewhere. Fill in `LCSC` wherever a matching LCSC part exists; leave it
blank only for parts deliberately sourced another way, and keep the exact
MPN in the project README/BOM notes (see `AGENTS.md` rules 8–9).

Verify every number against the actual LCSC/JLCPCB listing (exact MPN,
specs, package) — never guess or invent a `C…` number. An LCSC number only
enables JLCPCB matching: through-hole parts additionally need JLCPCB
wave/hand-solder eligibility, otherwise source by MPN (PCBWay/AISLER),
consign, or hand-assemble after ordering the bare board.

How to add the property:

- **KiCad GUI:** select the symbol → Symbol Properties (`E`) → Fields →
  Add a field named `LCSC` with value `C…`, and clear its Visible/Show
  checkbox so it stays hidden on the sheet (hidden fields still export
  to the BOM). Repeat per ref (grouped refs sharing a part need the same
  value on each symbol).
- **Generated schematics:** the LCSC number lives in the generator's
  component table (e.g. `COMP` in `generate_schematic.py`) — never hand-edit
  `.kicad_sch` or `fab/bom.csv` as the only copy. The script must emit the
  property on every placed symbol instance, e.g. in the S-expression written
  to `.kicad_sch` (copy the `effects`/`hide yes` shape of a hidden property
  such as `Footprint`, at any position):

  ```lisp
  (property "LCSC" "C14663"
      (at 0 0 0)
      (effects (font (size 1.27 1.27)) (hide yes)))
  ```

Either way, re-run `scripts/check.sh` (ERC) and `scripts/export.sh`, then
confirm the number landed in `fab/bom.csv` and the missing-LCSC warning
shrinks.

## Useful prompts

- *"Run ERC/DRC on projects/x and fix what it reports."*
- *"Export fab outputs for projects/x and list what was produced."*
- *"Why does DRC say invalid_outline / unconnected item …?"* → see
  [troubleshooting](troubleshooting.md); a new empty board always reports
  `invalid_outline` until the `Edge.Cuts` outline exists.
- *"Add a KiCad generation script for … like the blink-led example."*

## What this setup deliberately does not do

- **No MCP / live GUI control.** Third-party KiCad MCP servers exist (several
  target KiCad 9/10's IPC API), but maturity varies and they add a moving
  dependency. The CLI + `pcbnew` flow covers create → check → export without
  them. If you later want live editing of the board open in the GUI, that's
  an add-on: evaluate an MCP server against KiCad 10, wire it into your
  agent's config (its MCP settings), and keep `check.sh` as the source of
  truth.
- **No vendored libraries.** Official symbols/footprints/3D models ship in
  the app bundle; projects reference them via the global library tables.

## Verification habit

Any change — schematic, board, or generation script — ends with:

```sh
./scripts/check.sh <project>     # ERC + DRC, non-zero exit on violations
./scripts/export.sh <project>    # only when you want fab outputs
```

`make example` runs both against `projects/blink-led` (the first project) as a smoke test.
