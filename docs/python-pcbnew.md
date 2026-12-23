# Python / `pcbnew` in KiCad 10

KiCad ships its own Python because `pcbnew` (the board API) is a C++ extension
compiled against KiCad's libraries — it only loads in that interpreter.
The system Python (3.15 here) **cannot** import it.

## Finding the bundled interpreter

```sh
source scripts/lib.sh
find_bundled_python
# /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3.9
```

(`scripts/lib.sh` also honours `KICAD_APP` / `KICAD_PYTHON` overrides.)
Version is 3.9 on KiCad 10.0.9 — the exact patch version varies by release,
which is why the scripts look it up instead of hard-coding a path.

**Linux:** native distro packages ship `pcbnew` for the distro `python3`
(e.g. `/usr/lib/python3/dist-packages/pcbnew.py` on Debian/Ubuntu), so there
is no separate bundled interpreter — `find_bundled_python` test-imports each
candidate `python3` and returns the first that can import `pcbnew`. The
footprint libraries live in the share dir (`/usr/share/kicad/footprints`)
instead of the macOS app bundle; `kicad_share_dir` in `scripts/lib.sh`
locates either.

## The one gotcha: create a wxApp first

On macOS, using `pcbnew.BOARD()` before a wxWidgets app exists aborts with:

```
assert ""traits"" failed in Get(): create wxApp before calling this
```

Every generation script must start like this:

```python
import wx
app = wx.App(redirect=False)
import pcbnew
```

## Minimal generation script

Full working version: [`projects/blink-led/generate_board.py`](../projects/blink-led/generate_board.py).
Key points, all validated on KiCad 10.0.9:

```python
import wx
app = wx.App(redirect=False)
import pcbnew
from pcbnew import VECTOR2I_MM as V, FromMM

board = pcbnew.BOARD()
lib = "/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints"  # macOS; Linux: "/usr/share/kicad/footprints"

# Nets: create named nets, then assign pads/tracks to them.
net = pcbnew.NETINFO_ITEM(board, "LED_A")
board.Add(net)
code = net.GetNetCode()

# Footprints load by library directory + name (exact .kicad_mod base name).
r1 = pcbnew.FootprintLoad(lib + "/Resistor_SMD.pretty", "R_0603_1608Metric")
r1.SetReference("R1"); r1.SetValue("330"); r1.SetPosition(V(20, 25))
board.Add(r1)
r1.FindPadByNumber("2").SetNetCode(code)
r1.FindPadByNumber("2").SetNet(net)

# Board outline on Edge.Cuts: use PCB_SHAPE segments.
# (PCB_TRACK on Edge_Cuts raises SystemError on 10.0.9 — don't.)
seg = pcbnew.PCB_SHAPE(board)
seg.SetShape(pcbnew.SHAPE_T_SEGMENT)
seg.SetStart(V(10, 10)); seg.SetEnd(V(65, 10))
seg.SetWidth(FromMM(0.1)); seg.SetLayer(pcbnew.Edge_Cuts)
board.Add(seg)

# Copper track:
tr = pcbnew.PCB_TRACK(board)
tr.SetStart(V(20.8, 25)); tr.SetEnd(V(34.2, 25))
tr.SetWidth(FromMM(0.25)); tr.SetLayer(pcbnew.F_Cu); tr.SetNetCode(code)
board.Add(tr)

board.Save("my.kicad_pcb")
```

Then prove it: `./scripts/check.sh <project>` (expect DRC 0 violations for
the blink-led example).

## Notes

- Footprint/symbol names must match the installed libraries exactly
  (e.g. `LED_0603_1608Metric` in `LED_SMD.pretty`). Browse
  `Contents/SharedSupport/footprints/` when in doubt; `FootprintLoad`
  returns `None` for a wrong name.
- `scripts/new-project.sh` uses the same pattern to generate an empty board.
  Hand-writing a `.kicad_pcb` skeleton is brittle (`(setup …)` keys are
  strict) — generate instead.
- Schematic generation is not part of `pcbnew`; see
  [agent-workflow](agent-workflow.md#creatingediting-the-schematic).
- `pcbnew.GetBuildVersion()` prints the KiCad version; `verify-install.sh`
  uses it as a smoke test.
