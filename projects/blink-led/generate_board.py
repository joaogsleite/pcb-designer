#!/usr/bin/env python3
"""Generate the blink-led board with KiCad's Python (pcbnew).

Run with the interpreter scripts/lib.sh's find_bundled_python locates:
macOS = KiCad's bundled interpreter (.../KiCad.app/Contents/Frameworks/...
/bin/python3.9); Linux native packages = the distro python3 that imports
pcbnew. On macOS only, do NOT use the system Python (it cannot import pcbnew).

Creates blink-led.kicad_pcb next to this script, mirroring
blink-led.kicad_sch (same refs, values, footprints and nets):

    J1 (DC barrel jack, centre +) -> R1 (330 ohm) -> D1 (red LED) -> GND

Board: 50x30 mm, 2 layers, 1.6 mm thick, outline on Edge.Cuts, four M3
mounting holes. All parts are through-hole so the bare
JLCPCB board can be hand-soldered (no SMD, no stencil). Two 0.3 mm F.Cu
tracks (+5V, LED_A); GND is a B.Cu pour (the through-hole pads tie into it
on the back side, so no vias are needed). Result: DRC reports 0 violations.
"""
import os
import sys

# pcbnew requires a wxWidgets app before BOARD() can be used,
# otherwise it aborts with: assert ""traits"" failed in Get(): create wxApp...
import wx

app = wx.App(redirect=False)

import pcbnew
from pcbnew import VECTOR2I_MM as V, FromMM, ToMM

# Board outline corners (mm): 50x30 mm.
X0, Y0, X1, Y1 = 10.0, 10.0, 60.0, 40.0
CY = 25.0  # component row centre


def find_generated_lib_root():
    """Locate the KiCad footprint libraries (share dir + /footprints).

    macOS: <app>/Contents/SharedSupport/footprints.
    Linux: /usr/share/kicad/footprints (distro packages), /usr/local/share/kicad,
    or the Flatpak tree. KICAD_SHARE overrides all of these.
    """
    import glob

    candidates = []
    share_env = os.environ.get("KICAD_SHARE")
    if share_env:
        candidates.append(os.path.join(share_env, "footprints"))
    # Derive the macOS app path from this interpreter's location when possible:
    interp = sys.executable  # .../KiCad.app/Contents/Frameworks/Python.framework/...
    marker = "/Contents/Frameworks/"
    if marker in interp:
        candidates.append(
            os.path.join(interp.split(marker)[0], "Contents", "SharedSupport", "footprints")
        )
    candidates += [
        "/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints",
        os.path.expanduser("~/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints"),
        "/usr/share/kicad/footprints",
        "/usr/local/share/kicad/footprints",
        "/var/lib/flatpak/app/org.kicad.KiCad/current/active/files/share/kicad/footprints",
        os.path.expanduser(
            "~/.local/share/flatpak/app/org.kicad.KiCad/current/active/files/share/kicad/footprints"
        ),
    ]
    for fp_dir in candidates:
        if fp_dir and os.path.isdir(os.path.join(fp_dir, "Resistor_THT.pretty")):
            return fp_dir
    # Fall back (e.g. /Volumes/KiCad DMG mounts in docs/testing)
    for pat in ("/Volumes/*/KiCad/KiCad.app/Contents/SharedSupport/footprints",):
        hits = glob.glob(pat)
        if hits:
            return hits[0]
    raise SystemExit(
        "Could not find KiCad footprint libraries. Install KiCad first "
        "(scripts/install.sh) or run from a mounted KiCad DMG."
    )


def add_footprint(board, lib_dir, pretty, name, ref, value, x_mm, y_mm, angle=0):
    fp = pcbnew.FootprintLoad(os.path.join(lib_dir, pretty), name)
    if fp is None:
        raise SystemExit(f"Footprint not found: {pretty}/{name}")
    fp.SetReference(ref)
    fp.SetValue(value)
    fp.SetPosition(V(x_mm, y_mm))
    if angle:
        fp.SetOrientationDegrees(angle)
    board.Add(fp)
    return fp


def assign_nets(fp, nets_by_pad):
    """Set nets on every pad whose number is in nets_by_pad (name -> net item)."""
    for pad in fp.Pads():
        net = nets_by_pad.get(pad.GetNumber())
        if net is not None:
            pad.SetNetCode(net.GetNetCode())
            pad.SetNet(net)


def pad_pos_mm(fp, number):
    pad = fp.FindPadByNumber(number)
    if pad is None:
        raise SystemExit(f"pad {number} not found on {fp.GetReference()}")
    pos = pad.GetPosition()
    return ToMM(pos.x), ToMM(pos.y)


def add_track(board, p1, p2, net, width_mm=0.3):
    track = pcbnew.PCB_TRACK(board)
    track.SetStart(V(*p1))
    track.SetEnd(V(*p2))
    track.SetWidth(FromMM(width_mm))
    track.SetLayer(pcbnew.F_Cu)
    track.SetNetCode(net.GetNetCode())
    board.Add(track)


def add_text(board, text, x_mm, y_mm, size_mm):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(text)
    t.SetPosition(V(x_mm, y_mm))  # default justification is centre/centre
    t.SetTextSize(V(size_mm, size_mm))
    t.SetLayer(pcbnew.F_SilkS)
    board.Add(t)


def main():
    out_dir = os.path.dirname(os.path.abspath(__file__))
    lib_dir = find_generated_lib_root()
    board = pcbnew.BOARD()

    nets = {}
    for name in ("+5V", "LED_A", "GND"):
        net = pcbnew.NETINFO_ITEM(board, name)
        board.Add(net)
        nets[name] = net

    # J1: DC barrel jack (Same Sky PJ-063AH), opening facing the left edge.
    # Pin 1 = centre pin (+5V), pin 2 = sleeve (GND), MP = mounting feet
    # (tied to GND). Rotated -90 so the jack mouth points at the board edge.
    j1 = add_footprint(board, lib_dir, "Connector_BarrelJack.pretty",
                       "BarrelJack_CUI_PJ-063AH_Horizontal", "J1", "PJ-063AH",
                       24, CY, angle=-90)
    assign_nets(j1, {"1": nets["+5V"], "2": nets["GND"], "MP": nets["GND"]})

    # R1: 330 ohm axial through-hole, horizontal along the row.
    r1 = add_footprint(board, lib_dir, "Resistor_THT.pretty",
                       "R_Axial_DIN0207_L6.3mm_D2.5mm_P7.62mm_Horizontal",
                       "R1", "330", 30, CY)
    assign_nets(r1, {"1": nets["+5V"], "2": nets["LED_A"]})

    # D1: 5 mm red LED. Footprint pad 1 is the cathode (flat side of the
    # body), pad 2 the anode (long lead) -- matches Device:LED (1=K, 2=A).
    # Rotated 180 so the anode faces R1 (west) and the cathode GND (east).
    d1 = add_footprint(board, lib_dir, "LED_THT.pretty", "LED_D5.0mm",
                       "D1", "5MM RED", 52.54, CY, angle=180)
    assign_nets(d1, {"2": nets["LED_A"], "1": nets["GND"]})

    # Four M3 mounting holes, 4 mm in from each corner. Top-row footprints
    # are rotated 180 so their reference silkscreen stays on the board.
    for ref, x, y, ang in (("H1", 14, 14, 180), ("H2", 56, 14, 180),
                           ("H3", 14, 36, 0), ("H4", 56, 36, 0)):
        add_footprint(board, lib_dir, "MountingHole.pretty",
                      "MountingHole_3.2mm_M3", ref, "MountingHole_3.2mm_M3",
                      x, y, angle=ang)

    # Board outline 50x30 mm on Edge.Cuts. Use PCB_SHAPE segments:
    # PCB_TRACK on Edge_Cuts fails with SystemError on KiCad 10.0.9.
    corners = [(X0, Y0), (X1, Y0), (X1, Y1), (X0, Y1)]
    for i in range(4):
        x1, y1 = corners[i]
        x2, y2 = corners[(i + 1) % 4]
        seg = pcbnew.PCB_SHAPE(board)
        seg.SetShape(pcbnew.SHAPE_T_SEGMENT)
        seg.SetStart(V(x1, y1))
        seg.SetEnd(V(x2, y2))
        seg.SetWidth(FromMM(0.1))
        seg.SetLayer(pcbnew.Edge_Cuts)
        board.Add(seg)

    # Tracks on F.Cu, pad centre to pad centre (positions read back from
    # the placed footprints, so the routing follows the placements).
    add_track(board, pad_pos_mm(j1, "1"), pad_pos_mm(r1, "1"), nets["+5V"])
    add_track(board, pad_pos_mm(r1, "2"), pad_pos_mm(d1, "2"), nets["LED_A"])

    # GND pour on B.Cu: the through-hole GND pads (J1 pins/feet, D1 cathode)
    # connect to it on the back side. Inset 0.5 mm from the board edge.
    zone = pcbnew.ZONE(board)
    zone.SetLayer(pcbnew.B_Cu)
    zone.SetNetCode(nets["GND"].GetNetCode())
    zone.SetNet(nets["GND"])
    zone.SetMinThickness(FromMM(0.25))
    inset = 0.5
    outline = pcbnew.SHAPE_POLY_SET()
    outline.NewOutline()
    for x, y in ((X0 + inset, Y0 + inset), (X1 - inset, Y0 + inset),
                 (X1 - inset, Y1 - inset), (X0 + inset, Y1 - inset)):
        outline.Append(V(x, y))
    zone.SetOutline(outline)
    board.Add(zone)
    if not pcbnew.ZONE_FILLER(board).Fill([zone]):
        raise SystemExit("GND zone fill failed")

    # Silkscreen: title, supply warning, LED anode marker (+ by the anode
    # pad, west of the LED body).
    add_text(board, "blink-led", (X0 + X1) / 2, 15.0, 2.0)
    add_text(board, "+5V DC IN", 21.0, 34.6, 1.4)
    add_text(board, "+", 48.3, 22.3, 1.6)

    out = os.path.join(out_dir, "blink-led.kicad_pcb")
    board.Save(out)
    print(f"saved {out}")


if __name__ == "__main__":
    main()
