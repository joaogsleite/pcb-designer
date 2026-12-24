# PCB Designer

PCB Designer is a terminal-driven workspace for designing PCBs with KiCad 10
on macOS and Linux — directly, or through any AI agent — using `kicad-cli`
and KiCad's bundled Python (`pcbnew`). No MCP server: you (or your agent)
edit project files and generation scripts, prove the result with ERC/DRC,
and export fabrication outputs, opening KiCad itself only to review or
hand-tune the design in the GUI.

## Quick start

```sh
./scripts/install.sh         # installs Python 3 if missing, then KiCad 10.x, verifies
./scripts/verify-install.sh        # python3, kicad-cli, pcbnew, libraries, PATH
make example                       # ERC/DRC + exports on projects/blink-led (first project)
```

Then create your first board:

```sh
make new PROJECT=projects/my-board
./scripts/check.sh  projects/my-board
./scripts/export.sh projects/my-board
```

Open `projects/my-board/my-board.kicad_pro` in KiCad to draw/edit in the GUI.

## Ordering from JLCPCB

`scripts/export.sh` (or `make export PROJECT=...`) also writes
`projects/<name>/fab/gerbers.zip`: the manufacturing gerbers
(copper, mask, paste, silkscreen, outline) plus drill files, flattened at
the archive root. Upload that zip as-is at jlcpcb.com (**Instant Quote →
Add your gerber file**), then verify the layer count, thickness, and
dimensions in JLCPCB's viewer match the board setup before paying. The zip
covers bare-board fabrication; JLCPCB SMT assembly additionally needs a
BOM/CPL with supplier part numbers. Project symbols therefore carry a hidden
`LCSC` property (verified `C…` number — see `AGENTS.md` rule 9 and
[`docs/agent-workflow.md`](docs/agent-workflow.md#bom-and-lcsc-part-numbers));
`scripts/export.sh` always emits that column in the grouped `fab/bom.csv`
and warns on populated parts missing a number.

## Layout

| Path | What |
|---|---|
| `scripts/install.sh` | Installs Python 3 if missing, then KiCad (Homebrew, with sudo-free DMG fallback) |
| `scripts/verify-install.sh` | Checks CLI, bundled Python/`pcbnew`, libraries, PATH |
| `scripts/new-project.sh` | Scaffolds a project (`.kicad_pro/.kicad_sch/.kicad_pcb`) |
| `scripts/check.sh` | ERC + DRC via `kicad-cli`, reports in `reports/` |
| `scripts/export.sh` | Gerbers, drill, placement, netlist, BOM (with LCSC column), PDF/SVG, render + JLCPCB zip → `fab/` |
| `scripts/lib.sh` | Shared helpers (locate CLI / bundled Python / project files) |
| `projects/<name>/` | Your projects (`fab/` and `reports/` are generated, git-ignored) |
| `projects/blink-led/` | First project: tiny working example, generated board, DRC-clean |
| `docs/` | Installation, agent workflow, CLI cheatsheet, `pcbnew`, troubleshooting |

## How AI agents use KiCad

See `AGENTS.md` (repo root; `CLAUDE.md` is a symlink to it) — it tells any AI
agent session in this repo how to work: generate/edit with scripts, always
finish with `check.sh`, never commit `fab/` or `reports/`. Details in
[`docs/agent-workflow.md`](docs/agent-workflow.md). Everything also works
from a plain terminal with no agent involved.

## Docs

- [Installation (macOS & Linux)](docs/installation.md)
- [Agent workflow](docs/agent-workflow.md)
- [`kicad-cli` cheatsheet](docs/kicad-cli-cheatsheet.md)
- [Python / `pcbnew`](docs/python-pcbnew.md)
- [Troubleshooting](docs/troubleshooting.md)

## Requirements

macOS (Apple Silicon or Intel) or Linux (distro packages; see
`docs/installation.md`), ~6 GB free disk during install. `scripts/install.sh`
installs a working system `python3` if one is missing (on macOS via Homebrew;
without Homebrew it exits and asks you to install Homebrew first). For
`pcbnew` use KiCad's bundled Python on macOS, or the distro `python3` on
Linux (the scripts locate the right one via `scripts/lib.sh`) — that is
separate from the system `python3` used by the helper scripts.
