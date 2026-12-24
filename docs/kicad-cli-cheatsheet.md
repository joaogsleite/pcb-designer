# `kicad-cli` cheatsheet (KiCad 10.0.9)

Everything `scripts/check.sh` and `scripts/export.sh` run. Verified against
`kicad-cli … --help` on KiCad 10.0.9; outputs/`-o` semantics as shown.

## Checks

```sh
# Schematic ERC (exit code is non-zero only with --exit-code-violations)
kicad-cli sch erc --exit-code-violations --severity-error \
    -o reports/erc.txt my.kicad_sch

# PCB DRC (--refill-zones first if you have copper zones)
kicad-cli pcb drc --exit-code-violations --severity-error \
    --refill-zones -o reports/drc.txt my.kicad_pcb
```

Variants: `--format json` for machine-readable reports, `--severity-all`
to include warnings, `--schematic-parity` (DRC) to compare board vs schematic
nets, `-D KEY=VALUE` for project variables. `scripts/check.sh` uses
`--severity-error` so warnings don't fail the check; read the report for them.

## Schematic exports

```sh
kicad-cli sch export netlist -o fab/my.netlist my.kicad_sch   # --format kicadsexpr|kicadxml|spice|…
kicad-cli sch export bom \
    --fields "Reference,Value,Footprint,LCSC,QUANTITY,DNP" \
    --labels "Refs,Value,Footprint,LCSC,Qty,DNP" \
    --group-by "Value,Footprint,LCSC" \
    -o fab/bom.csv my.kicad_sch
kicad-cli sch export pdf     -o fab/schematic.pdf my.kicad_sch
kicad-cli sch export svg     -o fab/schematic-svg/ my.kicad_sch   # NOTE: -o is a directory
```

The BOM command above is what `scripts/export.sh` runs: it always emits an
`LCSC` column (blank where a symbol has no `LCSC` property) and groups
identical parts — same `Value`+`Footprint`+`LCSC` — into one row with
combined refs. After generating `bom.csv`, `export.sh` warns (without
failing) about populated (non-DNP) refs whose `LCSC` is blank. See
[agent-workflow](agent-workflow.md#bom-and-lcsc-part-numbers) for the
`LCSC` property convention.

## PCB exports

```sh
kicad-cli pcb export gerbers -o fab/gerbers/ my.kicad_pcb    # -o is a directory
kicad-cli pcb export drill --format excellon \
    --generate-report --report-path fab/drill-report.txt \
    -o fab/drill/ my.kicad_pcb
kicad-cli pcb export pos --format csv --units mm -o fab/placement.csv my.kicad_pcb
kicad-cli pcb render --width 1600 --height 1200 -o fab/board.png my.kicad_pcb
```

Also available: `pcb export pdf|svg|dxf|step|stl|glb|ipc2581|odb++ …`,
`sch export dxf|ps|…`, `fp`/`sym` library utilities, and `sch|pcb upgrade`
to migrate file formats. Run `kicad-cli <cmd> … --help` for the full list.

## Exit codes & noise

- Without `--exit-code-violations`, ERC/DRC exit 0 even with violations —
  always add the flag in scripts (both wrappers here do).
- Load failures (malformed `.kicad_pcb`/`.kicad_sch`) exit non-zero with
  `Failed to load board: … line N` — fix the file, don't retry blindly.
- A stray `Fontconfig error: Cannot load default config file` on stderr is
  harmless (see [troubleshooting](troubleshooting.md)).
- `pcb render` needs a display/OpenGL; treat it as best-effort in scripts.
