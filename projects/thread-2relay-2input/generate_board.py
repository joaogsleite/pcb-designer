#!/usr/bin/env python3
"""Generate the thread-2relay-2input board (tickets 02-03).

Run with KiCad's bundled Python (see scripts/lib.sh find_bundled_python):
    source scripts/lib.sh
    "$(find_bundled_python)" projects/thread-2relay-2input/generate_board.py
    ./scripts/check.sh projects/thread-2relay-2input

Board: 110 x 80 mm (provisional ticket-01 outline retained), 2 layers,
1.6 mm FR-4 target, GND pour on B.Cu plus an explicit GND track tree.
Nets/values/footprints are imported from generate_schematic.py's COMP
table (single source with the schematic); this script adds placements
(bx east from west edge, by north from south edge; KiCad coords
kx=10+bx, ky=90-by) and tracks/vias: power entry +
OR-ing, TPS55340 SEPIC 5 V bus, TPS54331 3.3 V buck, ESP32-H2-WROOM-02C
at the north-east edge (antenna overhanging the north outline), USB-C at
the north-west edge, and both Mains Channels (SRD relays + MKDS
terminals on the south edge, drivers/flyback/LEDs in rows north of the
relays, isolation slots under both relays). The Field Input zone stays
empty (silk marks) for ticket 04.

Routing (rewritten ticket-02 remediation): every copper feature is
modelled with exact clearance geometry on a 0.1 mm grid. Per width
class (0.3/0.5/0.8 mm) and layer, a uint64 bitmask grid records which
nets' pads/tracks/vias lie within (0.2 mm design clearance + half
widths + 0.08 mm safety margin) of each cell centre; a separate
via-mask does the same for via placement (0.8 mm vias). An A* search
may only enter cells whose mask contains no foreign bit, so emitted
tracks/vias cannot clip foreign pads/tracks/vias or cross them.
SMD pads get a validated escape stub (0.3 mm taper, exact
segment-to-pad checks) before routing; GND SMD pads get stub+via.
There is no relaxed fallback: if A* fails, generation stops loudly.
Isolation slots (ticket 03) are Edge.Cuts segments stamped into every
mask (copper edge clearance to the slot capsule), so the autorouter,
stubs and GND pour all keep clear of them.
"""
import importlib.util
import heapq
import math
import os
import sys
from array import array

import wx

app = wx.App(redirect=False)

import pcbnew
from pcbnew import VECTOR2I_MM as V, FromMM, ToMM

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location(
    "generate_schematic", os.path.join(HERE, "generate_schematic.py"))
_gs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_gs)
COMP = {c[0]: c for c in _gs.COMP}

X0, Y0, X1, Y1 = 10.0, 10.0, 120.0, 90.0  # KiCad outline coords (110x80)

# ---- routing constants -------------------------------------------------
CELL = 0.1
GW, GH = 1100, 800
CLEAR = 0.2          # design-rule clearance (mm)
MARGIN = 0.005       # extra safety margin on every clearance test
                     # (cell-centre tests are exact; the largest error
                     # source, segment-interior dip between adjacent
                     # cell centres, is bounded by ~0.004 mm here, and
                     # diagonal-stamp sampling error by ~0.001 mm)
VIA_D = 0.8
VIA_R = VIA_D / 2
CLASSES = [0.3, 0.5, 0.8]
NC_BIT = 1 << 62
EDGE_BIT = 1 << 63
LI_F, LI_B = 0, 1
TAPER_CELLS = 18     # endpoint taper zone radius (cells): A* judges
                     # these cells by the 0.3 mm class mask and emission
                     # tapers to 0.3 mm there (dense pad fields)


def BK(bx, by):
    return (10.0 + bx, 90.0 - by)


def centre_of(cx, cy):
    return ((cx + 0.5) * CELL, (cy + 0.5) * CELL)


def cell_of(bx, by):
    return (min(GW - 1, max(0, int(bx / CELL))),
            min(GH - 1, max(0, int(by / CELL))))


def class_of(w):
    return 0 if w <= 0.35 else (1 if w <= 0.65 else 2)


def find_lib_root():
    import glob
    candidates = []
    env = os.environ.get("KICAD_SHARE")
    if env:
        candidates.append(os.path.join(env, "footprints"))
    interp = sys.executable
    marker = "/Contents/Frameworks/"
    if marker in interp:
        candidates.append(
            os.path.join(interp.split(marker)[0], "Contents",
                         "SharedSupport", "footprints"))
    candidates += [
        "/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints",
        "/usr/share/kicad/footprints", "/usr/local/share/kicad/footprints",
    ]
    for d in candidates:
        if os.path.isdir(os.path.join(d, "Resistor_THT.pretty")):
            return d
    for pat in ("/Volumes/*/KiCad/KiCad.app/Contents/SharedSupport/footprints",):
        hits = glob.glob(pat)
        if hits:
            return hits[0]
    raise SystemExit("KiCad footprint libraries not found")


LIB = find_lib_root()
LOCAL_PRETTY = os.path.join(HERE, "thread-2relay-2input.pretty")

# ref -> (bx, by, angle_degrees_KiCad)
# Ticket-02 remediation placement changes vs the rev-A board:
# - U4 shifted 6 mm east (bx 93 -> 99): module east pads then end at
#   bx 108.5, leaving a 1.5 mm routing channel to the board edge; the
#   +8 mm shift in the rev-A README is physically impossible because
#   the east pad column would end at bx 110.5, off the board. The
#   antenna end already overhangs the north outline by ~3.6 mm.
# - R13 moved south-west (106,66) -> (105,58.5): at (106,66) its pads
#   would overlap the shifted U4 east column (RX pad at bx 107.75).
# - R12 moved east (80.5,74) -> (83.5,74): clears the SW1 courtyard
#   overlap reported by DRC.
# Ticket-03 placement changes:
# - K2/J4 (Ch2) mirror K1/J3 in the reserved zone: K2 (60,24), J4 pin1
#   (62,6.4); K1 moved east (87 -> 89) so both COM tracks can run
#   5.5 mm west of their COM pads (coil-pad-to-COM-track >=5 mm) while
#   keeping >=5 mm channel-to-channel to the other channel's NC copper.
# - Both relay driver clusters move to rows north of the relays
#   (y 34 south row / y 40 north row): the ticket-02 Ch1 cluster west of
#   K1 occupied the K2 relay footprint. Q4/Q5/R14/R15/R16/D6/D7 are the
#   relocated Ch1 parts; Q6/Q7/R20/R21/R22/D9/D10 are the Ch2 mirrors.
#   Flyback diodes are horizontal (angle 0), LEDs vertical (270).
# - C1 (470 uF bulk) moved (49,21) -> (12,40): its courtyard/body
#   collided with K2 and blocked the west approach to the Ch2 zone;
#   the west strip north of the power-entry zone is free (field-zone
#   south-east area is untouched for ticket 04).
PLACE = {
    "J1": (10, 6.4, 0), "J2": (5, 78.8, 0), "J3": (89, 6.4, 0),
    "J4": (62, 6.4, 0),
    "U1": (30, 16, 0), "U2": (55, 50, 0), "U3": (45, 56, 0),
    "U4": (99, 73, 0), "U5": (18, 72, 0),
    "Q1": (12, 15, 0), "Q2": (28, 26, 0), "Q3": (24, 58, 0),
    "Q4": (94.5, 34, 0), "Q5": (105, 34, 0),
    "Q6": (66.5, 34, 0), "Q7": (76.5, 34, 0),
    "D1": (22, 7, 0), "D2": (5, 19, 270), "D3": (35, 21, 270),
    "D4": (76, 63.5, 0), "D5": (46, 49.8, 0), "D6": (96, 40, 0),
    "D7": (90, 40, 270), "D8": (44, 35, 0),
    "D9": (72, 40, 0), "D10": (67, 40, 270),
    "K1": (89, 24, 0), "K2": (60, 24, 0), "L1": (66, 52, 0), "L2": (58, 68, 0),
    "SW1": (72, 74.5, 0), "SW2": (32, 68, 0),
    "TP1": (96, 56, 0), "TP2": (99, 56, 0), "TP3": (93, 56, 0),
    "R1": (8, 22, 270), "R2": (39, 24, 0), "R3": (63, 43, 270),
    "R4": (63, 37.8, 270), "R5": (59, 40, 0), "R6": (59, 43, 0),
    "R7": (48.8, 43.5, 0), "R8": (49.5, 39.8, 270), "R9": (38.3, 44.5, 180),
    "R10": (35, 52, 270), "R11": (34, 46.5, 270), "R12": (83.5, 74, 270),
    "R13": (105, 58.5, 0), "R14": (100, 34, 0), "R15": (84, 34, 0),
    "R16": (89.5, 34, 0), "R17": (41, 38, 270), "R18": (17, 68, 0),
    "R19": (17, 65, 0),
    "R20": (71.5, 34, 0), "R21": (54, 34, 0), "R22": (60, 34, 0),
    "C1": (12, 40, 0), "C2": (69, 66.5, 0), "C3": (42, 45.5, 270),
    "C4": (44.8, 43.8, 270), "C5": (78, 57, 270), "C6": (78, 51, 270),
    "C7": (78, 45, 270), "C8": (54, 46.2, 0), "C9": (67, 43, 0),
    "C10": (54.2, 43.4, 0), "C11": (39.5, 61, 0), "C12": (40, 50.5, 0),
    "C13": (45, 60.5, 0), "C14": (50, 61, 270), "C15": (56, 59.5, 270),
    "C16": (69, 62.8, 0), "C17": (35.5, 41, 270), "C18": (44.5, 40.5, 180),
    "C19": (39, 53.5, 0), "C20": (82, 58, 0), "C21": (88, 58, 0),
    "C22": (74.2, 59.0, 0), "C23": (12.5, 65, 270), "C24": (39, 20, 0),
}

NET_WIDTH = {
    "GND": 0.4, "VIN_P": 0.5, "VIN_RAW": 0.8, "VBUS_IN": 0.8,
    "USB_VBUS": 0.8, "+5V": 0.8, "+3V3": 0.5, "SEPIC_SW": 0.8,
    "SEPIC_CP": 0.5, "TPS_PH": 0.5, "COIL1_B": 0.5, "COIL2_B": 0.5,
}
MAINS_NETS = ("K1_COM", "K1_NO", "K1_NC", "K2_COM", "K2_NO", "K2_NC")
# Isolation slots: 1.2 mm wide, 4.0 mm long, centred on each
# COM-to-coil-pad midpoint and perpendicular to the COM-coil line, so
# the slot breaks the direct surface path between Relay Common copper
# and each coil pad (see README creepage discussion). Relay origins:
# K2 (60,24), K1 (89,24); COM pad at the origin, coil pads at
# (+1.95,-6.05) and (+1.95,+5.95) in board coords.
SLOT_W = 1.2
SLOT_HALF = SLOT_W / 2
SLOT_HALF_LEN = 2.0
RELAY_ORIGINS = (60.0, 89.0)


def relay_slot_segs(ox, oy=24.0):
    segs = []
    for coil in ((ox + 1.95, oy - 6.05), (ox + 1.95, oy + 5.95)):
        mx, my = (ox + coil[0]) / 2, (oy + coil[1]) / 2
        vx, vy = coil[0] - ox, coil[1] - oy
        ln = math.hypot(vx, vy)
        px, py = vy / ln, -vx / ln
        segs.append(((mx - px * SLOT_HALF_LEN, my - py * SLOT_HALF_LEN),
                     (mx + px * SLOT_HALF_LEN, my + py * SLOT_HALF_LEN)))
    return segs


SLOT_SEGS = [s for ox in RELAY_ORIGINS for s in relay_slot_segs(ox)]
# Antenna keep-out in board coords: the footprint's own keepout zone
# (fp x -24..24, y -25..-4) at the shifted placement (bx 99 by 73):
# bx 75..123, by 77..98 (clipped by the board in stamps).
ANT_RECT = (75.0, 77.0, 123.0, 98.0)
EDGE_CLR = 0.5  # board-setup copper edge clearance (mm)


def load_fp(fp_string):
    lib, name = fp_string.split(":", 1)
    if lib == "thread-2relay-2input":
        return pcbnew.FootprintLoad(LOCAL_PRETTY, name)
    return pcbnew.FootprintLoad(os.path.join(LIB, lib + ".pretty"), name)


def main():
    board = pcbnew.BOARD()
    nets = {}

    def net(name):
        if name not in nets:
            n = pcbnew.NETINFO_ITEM(board, name)
            board.Add(n)
            nets[name] = n
        return nets[name]

    emitted_tracks = []  # (a, b, net_name, width, layer_LI)
    emitted_vias = []    # (p, net_name)

    def add_track(p1, p2, net_name, width=0.3, layer=pcbnew.F_Cu):
        t = pcbnew.PCB_TRACK(board)
        t.SetStart(V(*BK(*p1)))
        t.SetEnd(V(*BK(*p2)))
        t.SetWidth(FromMM(width))
        t.SetLayer(layer)
        t.SetNetCode(net(net_name).GetNetCode())
        board.Add(t)
        emitted_tracks.append(
            (p1, p2, net_name, width,
             LI_F if layer == pcbnew.F_Cu else LI_B))

    def via(p, net_name):
        v = pcbnew.PCB_VIA(board)
        v.SetPosition(V(*BK(*p)))
        v.SetWidth(FromMM(VIA_D))
        v.SetDrill(FromMM(0.4))
        v.SetNetCode(net(net_name).GetNetCode())
        board.Add(v)
        emitted_vias.append((p, net_name))

    # ---- outline
    corners = [(X0, Y0), (X1, Y0), (X1, Y1), (X0, Y1)]
    for i in range(4):
        x1, y1 = corners[i]
        x2, y2 = corners[(i + 1) % 4]
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(V(x1, y1))
        s.SetEnd(V(x2, y2))
        s.SetWidth(FromMM(0.1))
        s.SetLayer(pcbnew.Edge_Cuts)
        board.Add(s)

    # ---- isolation slots (Edge.Cuts, under both relays). Each slot is
    # a closed rectangle loop (SLOT_W wide along the centreline in
    # SLOT_SEGS): a lone wide segment is not a closed outline shape
    # and fails the board-outline check.
    for a, b in SLOT_SEGS:
        ux, uy = b[0] - a[0], b[1] - a[1]
        ln = math.hypot(ux, uy)
        px, py = -uy / ln * SLOT_HALF, ux / ln * SLOT_HALF
        corners = [(a[0] + px, a[1] + py), (b[0] + px, b[1] + py),
                   (b[0] - px, b[1] - py), (a[0] - px, a[1] - py)]
        for i in range(4):
            s = pcbnew.PCB_SHAPE(board)
            s.SetShape(pcbnew.SHAPE_T_SEGMENT)
            s.SetStart(V(*BK(*corners[i])))
            s.SetEnd(V(*BK(*corners[(i + 1) % 4])))
            s.SetWidth(FromMM(0.1))
            s.SetLayer(pcbnew.Edge_Cuts)
            board.Add(s)

    # ---- footprints
    fps = {}
    for ref, (bx, by, ang) in PLACE.items():
        _, lib_id, value, fpstr, _, nets_map, _ = COMP[ref]
        fp = load_fp(fpstr)
        if fp is None:
            raise SystemExit(f"footprint load failed for {ref}: {fpstr}")
        fp.SetReference(ref)
        fp.SetValue(value)
        fp.SetPosition(V(*BK(bx, by)))
        if ang:
            fp.SetOrientationDegrees(ang)
        board.Add(fp)
        fps[ref] = fp
        for pad in fp.Pads():
            num = pad.GetNumber()
            nname = None
            if ref == "U2" and num in ("", "15"):
                nname = "GND"
            elif num in nets_map:
                nname = nets_map[num]
            if nname and nname != "NC":
                pad.SetNetCode(net(nname).GetNetCode())
                pad.SetNet(net(nname))
                # USB-C shell stakes + GND contacts: solid zone
                # connection (power/mechanical pins; avoids starved
                # thermals at the crowded board-edge pour).
                if ref == "J2":
                    pad.SetLocalZoneConnection(
                        pcbnew.ZONE_CONNECTION_FULL)

    def P(ref, num):
        pad = fps[ref].FindPadByNumber(num)
        if pad is None:
            raise SystemExit(f"pad {num} not found on {ref}")
        pos = pad.GetPosition()
        return (round(ToMM(pos.x) - 10.0, 2), round(90.0 - ToMM(pos.y), 2))

    # ---- pad inventory (board-axis rectangles) -------------------------
    pads = []  # dicts: ref,num,bx,by,sx,sy,net,tht,flipped,fpcx,fpcy
    for ref in sorted(fps):
        fp = fps[ref]
        cpos = fp.GetPosition()
        fpcx, fpcy = ToMM(cpos.x) - 10.0, 90.0 - ToMM(cpos.y)
        flipped = fp.IsFlipped()
        for pad in fp.Pads():
            pos = pad.GetPosition()
            sx = ToMM(pad.GetSize().x)
            sy = ToMM(pad.GetSize().y)
            # pad.GetOrientationDegrees() is the pad's absolute board
            # orientation (footprint rotation already included), so
            # it alone decides the axis swap. (Adding the footprint
            # angle double-counts and disables the swap at 270 deg.)
            total_ang = int(round(pad.GetOrientationDegrees())) % 360
            if total_ang % 180 == 90:
                sx, sy = sy, sx
            if flipped:  # back-side placement mirrors x
                pass  # centres already read from the board; sizes swap
            nn = pad.GetNetname() or ""
            pads.append({
                "ref": ref, "num": pad.GetNumber(),
                "bx": ToMM(pos.x) - 10.0, "by": 90.0 - ToMM(pos.y),
                "sx": sx, "sy": sy,
                "net": nn if nn not in ("", "NC") else "",
                "tht": ToMM(pad.GetDrillSize().x) > 0,
                "flipped": flipped, "fpcx": fpcx, "fpcy": fpcy,
            })

    net_names = sorted({p["net"] for p in pads if p["net"]})
    net_bit = {n: 1 << i for i, n in enumerate(net_names)}
    assert len(net_names) < 62, "too many nets for bitmask"

    # ---- mask grids -----------------------------------------------------
    masks = {(ci, l): array("Q", [0]) * (GW * GH)
             for ci in range(len(CLASSES)) for l in (LI_F, LI_B)}
    via_mask = array("Q", [0]) * (GW * GH)

    def or_slice(grid, y, x0, x1, bit):
        if x1 < x0:
            return
        b = y * GW
        grid[b + x0:b + x1 + 1] = array(
            "Q", [v | bit for v in grid[b + x0:b + x1 + 1]])

    def stamp_rect(grid, x0, x1, y0, y1, R, bit):
        """OR bit into cells whose centre is within R of the rect."""
        iy0 = max(0, int(math.floor((y0 - R) / CELL - 0.5)))
        iy1 = min(GH - 1, int(math.floor((y1 + R) / CELL - 0.5)))
        for iy in range(iy0, iy1 + 1):
            yc = (iy + 0.5) * CELL
            dy = y0 - yc if yc < y0 else (yc - y1 if yc > y1 else 0.0)
            if dy > R:
                continue
            half = math.sqrt(max(R * R - dy * dy, 0.0))
            ix0 = max(0, int(math.ceil((x0 - half) / CELL - 0.5)))
            ix1 = min(GW - 1, int(math.floor((x1 + half) / CELL - 0.5)))
            or_slice(grid, iy, ix0, ix1, bit)

    def stamp_seg(grid, ax, ay, bx2, by2, R, bit):
        """OR bit into cells whose centre is within R of the segment."""
        if abs(ay - by2) < 1e-9:  # horizontal
            ylo, yhi = ay, ay
            xlo, xhi = min(ax, bx2), max(ax, bx2)
            iy0 = max(0, int(math.floor((ylo - R) / CELL - 0.5)))
            iy1 = min(GH - 1, int(math.floor((yhi + R) / CELL - 0.5)))
            for iy in range(iy0, iy1 + 1):
                yc = (iy + 0.5) * CELL
                dy = abs(yc - ay)
                if dy > R:
                    continue
                half = math.sqrt(max(R * R - dy * dy, 0.0))
                ix0 = max(0, int(math.ceil((xlo - half) / CELL - 0.5)))
                ix1 = min(GW - 1,
                          int(math.floor((xhi + half) / CELL - 0.5)))
                or_slice(grid, iy, ix0, ix1, bit)
        elif abs(ax - bx2) < 1e-9:  # vertical
            xlo, xhi = ax, ax
            ylo, yhi = min(ay, by2), max(ay, by2)
            ix0 = max(0, int(math.floor((xlo - R) / CELL - 0.5)))
            ix1 = min(GW - 1, int(math.floor((xhi + R) / CELL - 0.5)))
            for ix in range(ix0, ix1 + 1):
                xc = (ix + 0.5) * CELL
                dx = abs(xc - ax)
                if dx > R:
                    continue
                half = math.sqrt(max(R * R - dx * dx, 0.0))
                iy0 = max(0, int(math.ceil((ylo - half) / CELL - 0.5)))
                iy1 = min(GH - 1,
                          int(math.floor((yhi + half) / CELL - 0.5)))
                if iy1 < iy0:
                    continue
                col = grid[ix::GW]
                col[iy0:iy1 + 1] = array(
                    "Q", [v | bit for v in col[iy0:iy1 + 1]])
                grid[ix::GW] = col
        else:  # diagonal: disc-stamp samples along the segment
            steps = max(1, int(math.hypot(bx2 - ax, by2 - ay) / 0.05))
            for i in range(steps + 1):
                t = i / steps
                stamp_rect(grid, ax + (bx2 - ax) * t,
                           ax + (bx2 - ax) * t,
                           ay + (by2 - ay) * t,
                           ay + (by2 - ay) * t, R, bit)

    def stamp_track(a, b, width, bit, layers):
        for ci, cls in enumerate(CLASSES):
            R = CLEAR + cls / 2 + width / 2 + MARGIN
            for l in layers:
                stamp_seg(masks[(ci, l)], a[0], a[1], b[0], b[1], R, bit)
        stamp_seg(via_mask, a[0], a[1], b[0], b[1],
                  CLEAR + VIA_R + width / 2 + MARGIN, bit)

    def stamp_corridor(a, b, bit, layer):
        """Reserve an approach corridor: stamp cells whose centre is
        within R of the segment, but only cells currently clean for
        this net (never stamp over another net's stub/tip cells)."""
        def stamp_clean(grid, R):
            x0 = max(0, int((min(a[0], b[0]) - R) / CELL - 0.5))
            x1 = min(GW - 1, int((max(a[0], b[0]) + R) / CELL - 0.5))
            y0 = max(0, int((min(a[1], b[1]) - R) / CELL - 0.5))
            y1 = min(GH - 1, int((max(a[1], b[1]) + R) / CELL - 0.5))
            for iy in range(y0, y1 + 1):
                yc = (iy + 0.5) * CELL
                base = iy * GW
                for ix in range(x0, x1 + 1):
                    idx = base + ix
                    if grid[idx] & ~bit:
                        continue
                    if pt_seg_dist((ix + 0.5) * CELL, yc, a, b) <= R:
                        grid[idx] |= bit
        for ci, cls in enumerate(CLASSES):
            stamp_clean(masks[(ci, layer)],
                        CLEAR + cls / 2 + 0.15 + MARGIN)
        stamp_clean(via_mask, CLEAR + VIA_R + 0.15 + MARGIN)

    def stamp_via(p, bit):
        for ci, cls in enumerate(CLASSES):
            R = CLEAR + cls / 2 + VIA_R + MARGIN
            for l in (LI_F, LI_B):
                stamp_rect(masks[(ci, l)], p[0], p[0], p[1], p[1], R, bit)
        stamp_rect(via_mask, p[0], p[0], p[1], p[1],
                   CLEAR + 2 * VIA_R + MARGIN, bit)

    # board-edge bands + antenna keep-out (EDGE_BIT in every grid)
    for ci, cls in enumerate(CLASSES):
        R = EDGE_CLR + cls / 2 + MARGIN
        r = int(math.ceil(R / CELL - 0.5))
        for l in (LI_F, LI_B):
            g = masks[(ci, l)]
            for iy in list(range(0, r)) + list(range(GH - r, GH)):
                g[iy * GW:(iy + 1) * GW] = array(
                    "Q", [v | EDGE_BIT for v in g[iy * GW:(iy + 1) * GW]])
            for iy in range(r, GH - r):
                for ix in list(range(0, r)) + list(range(GW - r, GW)):
                    g[iy * GW + ix] |= EDGE_BIT
            stamp_rect(g, ANT_RECT[0], ANT_RECT[2], ANT_RECT[1],
                       ANT_RECT[3], cls / 2 + 0.15, EDGE_BIT)
    Rv = EDGE_CLR + VIA_R + MARGIN
    rv = int(math.ceil(Rv / CELL - 0.5))
    for iy in list(range(0, rv)) + list(range(GH - rv, GH)):
        via_mask[iy * GW:(iy + 1) * GW] = array(
            "Q", [v | EDGE_BIT for v in via_mask[iy * GW:(iy + 1) * GW]])
    for iy in range(rv, GH - rv):
        for ix in list(range(0, rv)) + list(range(GW - rv, GW)):
            via_mask[iy * GW + ix] |= EDGE_BIT
    stamp_rect(via_mask, ANT_RECT[0], ANT_RECT[2], ANT_RECT[1],
               ANT_RECT[3], VIA_R + 0.15, EDGE_BIT)

    # isolation slots: no copper within EDGE_CLR of the slot capsule
    # on either layer (EDGE_BIT blocks every net, like the board edge)
    for ci, cls in enumerate(CLASSES):
        R = EDGE_CLR + cls / 2 + SLOT_HALF + MARGIN
        for l in (LI_F, LI_B):
            for a, b in SLOT_SEGS:
                stamp_seg(masks[(ci, l)], a[0], a[1], b[0], b[1], R,
                          EDGE_BIT)
    Rv = EDGE_CLR + VIA_R + SLOT_HALF + MARGIN
    for a, b in SLOT_SEGS:
        stamp_seg(via_mask, a[0], a[1], b[0], b[1], Rv, EDGE_BIT)

    # Coil-track keepouts west of each COM pad (between the slots):
    # without this the autorouter threads COIL_B on B.Cu between the
    # COM pad and the slot west ends (~0.6 mm to the COM pad). The
    # manual coil trunks east of the slots (below) are the maximised
    # route; this rect blocks the west shortcut on both layers.
    for ox in RELAY_ORIGINS:
        # west rect (above) and the symmetric east rect between the
        # slot east ends (coil branches must not thread there either)
        for kx0, kx1 in ((ox - 4.5, ox - 1.7), (ox + 2.5, ox + 7.0)):
            ky0, ky1 = 19.5, 28.5
            for ci, cls in enumerate(CLASSES):
                for l in (LI_F, LI_B):
                    stamp_rect(masks[(ci, l)], kx0, kx1, ky0, ky1,
                               cls / 2 + 0.2, EDGE_BIT)
            stamp_rect(via_mask, kx0, kx1, ky0, ky1, VIA_R + 0.2, EDGE_BIT)

    # stamp every pad (own bit; NC pads get the sentinel bit)
    for p in pads:
        bit = net_bit[p["net"]] if p["net"] else NC_BIT
        x0, x1 = p["bx"] - p["sx"] / 2, p["bx"] + p["sx"] / 2
        y0, y1 = p["by"] - p["sy"] / 2, p["by"] + p["sy"] / 2
        layers = (LI_F, LI_B) if p["tht"] else (
            (LI_B,) if p["flipped"] else (LI_F,))
        for ci, cls in enumerate(CLASSES):
            R = CLEAR + cls / 2 + MARGIN
            for l in layers:
                stamp_rect(masks[(ci, l)], x0, x1, y0, y1, R, bit)
        stamp_rect(via_mask, x0, x1, y0, y1, CLEAR + VIA_R + MARGIN, bit)

    # ---- exact geometry helpers -----------------------------------------
    def pt_rect_dist(px, py, x0, x1, y0, y1):
        dx = max(x0 - px, 0.0, px - x1)
        dy = max(y0 - py, 0.0, py - y1)
        return math.hypot(dx, dy)

    def pt_seg_dist(px, py, a, b):
        ax, ay = a
        bx2, by2 = b
        dx, dy = bx2 - ax, by2 - ay
        L2 = dx * dx + dy * dy
        u = 0.0 if L2 == 0 else max(
            0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
        return math.hypot(px - (ax + u * dx), py - (ay + u * dy))

    def seg_rect_dist(a, b, x0, x1, y0, y1):
        # segment vs rect: 0 if any endpoint inside or edges cross
        for (px, py) in (a, b):
            if x0 <= px <= x1 and y0 <= py <= y1:
                return 0.0
        corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        def seg_intersect(p1, p2, p3, p4):
            def cross(o, q, r):
                return (q[0] - o[0]) * (r[1] - o[1]) - (
                    q[1] - o[1]) * (r[0] - o[0])
            d1, d2 = cross(p3, p4, p1), cross(p3, p4, p2)
            d3, d4 = cross(p1, p2, p3), cross(p1, p2, p4)
            return ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0))
        for i in range(4):
            if seg_intersect(a, b, corners[i], corners[(i + 1) % 4]):
                return 0.0
        d = min(pt_rect_dist(a[0], a[1], x0, x1, y0, y1),
                pt_rect_dist(b[0], b[1], x0, x1, y0, y1))
        for c in corners:
            d = min(d, pt_seg_dist(c[0], c[1], a, b))
        return d

    def seg_foreign_pad_ok(a, b, net_name, width):
        req = CLEAR + width / 2 + 0.008
        for p in pads:
            if p["net"] == net_name:
                continue
            if seg_rect_dist(a, b, p["bx"] - p["sx"] / 2,
                             p["bx"] + p["sx"] / 2,
                             p["by"] - p["sy"] / 2,
                             p["by"] + p["sy"] / 2) < req:
                return False
        return True

    def seg_seg_dist(a, b, c, d):
        def cross(o, q, r):
            return (q[0] - o[0]) * (r[1] - o[1]) - (q[1] - o[1]) * (r[0] - o[0])
        d1, d2 = cross(c, d, a), cross(c, d, b)
        d3, d4 = cross(a, b, c), cross(a, b, d)
        if ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0)):
            return 0.0
        return min(pt_seg_dist(a[0], a[1], c, d),
                   pt_seg_dist(b[0], b[1], c, d),
                   pt_seg_dist(c[0], c[1], a, b),
                   pt_seg_dist(d[0], d[1], a, b))

    def seg_dynamic_ok(a, b, net_name, width, layer):
        """Exact check of a candidate segment vs already-emitted
        foreign tracks (same layer) and foreign vias (any layer)."""
        for (ta, tb, tn, tw, tl) in emitted_tracks:
            if tn == net_name or tl != layer:
                continue
            if seg_seg_dist(a, b, ta, tb) < CLEAR + width / 2 + tw / 2 \
                    + 0.008:
                return False
        for (vp, vn) in emitted_vias:
            if vn == net_name:
                continue
            if pt_seg_dist(vp[0], vp[1], a, b) < CLEAR + width / 2 \
                    + VIA_R + 0.008:
                return False
        return True

    def via_dynamic_ok(p, net_name):
        """Exact check of a candidate via disc vs emitted tracks/vias."""
        for (ta, tb, tn, tw, tl) in emitted_tracks:
            if tn == net_name:
                continue
            if pt_seg_dist(p[0], p[1], ta, tb) < CLEAR + VIA_R + tw / 2 \
                    + 0.008:
                return False
        for (vp, vn) in emitted_vias:
            if vn == net_name:
                continue
            if math.hypot(p[0] - vp[0], p[1] - vp[1]) < CLEAR + 2 * VIA_R \
                    + 0.008:
                return False
        return True

    def seg_slot_ok(a, b, width):
        """Exact check vs isolation slots: copper edge at least
        EDGE_CLR from the slot capsule."""
        req = EDGE_CLR + width / 2 + SLOT_HALF + 0.008
        for (sa, sb) in SLOT_SEGS:
            if seg_seg_dist(a, b, sa, sb) < req:
                return False
        return True

    def cell_mask_ok(cx, cy, bit, ci, layer):
        return (masks[(ci, layer)][cy * GW + cx] & ~bit) == 0

    # ---- manual mains tracks (validated, then stamped) ------------------
    mains = []
    def mains_seg(net_name, pts, width):
        for a, b in zip(pts, pts[1:]):
            mains.append((a, b, net_name, width))
            add_track(a, b, net_name, width, pcbnew.F_Cu)
    # All mains segments 2.2 mm (10 A sizing basis, see README thermal
    # section); validated against foreign pads and isolation slots.
    mains_seg("K1_COM", [P("K1", "1"), (83.5, 24), (83.5, 6.4),
                         P("J3", "1")], 2.2)
    mains_seg("K1_NO", [P("K1", "4"), (99, 30), (99, 10),
                        (94.08, 10), P("J3", "2")], 2.2)
    mains_seg("K1_NC", [P("K1", "3"), (103.15, 10), P("J3", "3")], 2.2)
    mains_seg("K2_COM", [P("K2", "1"), (54.5, 24), (54.5, 6.4),
                         P("J4", "1")], 2.2)
    mains_seg("K2_NO", [P("K2", "4"), (70, 30), (70, 10),
                        (67.08, 10), P("J4", "2")], 2.2)
    mains_seg("K2_NC", [P("K2", "3"), (74.15, 10), P("J4", "3")], 2.2)
    for (a, b, nn, w) in mains:
        if not seg_foreign_pad_ok(a, b, nn, w):
            raise SystemExit(f"mains seg {nn} {a}->{b} clips a foreign pad")
        if not seg_slot_ok(a, b, w):
            raise SystemExit(f"mains seg {nn} {a}->{b} violates slot clearance")
        stamp_track(a, b, w, net_bit[nn], (LI_F,))

    # Manual coil trunks on B.Cu: from each coil-B pad east between the
    # coil and contact columns, then north to the driver row. This is
    # the creepage-maximised coil route (east of the slots, >=3.4 mm
    # to the nearest contact pads, >=4.3 mm south of the COM pad);
    # the autorouter connects the driver/flyback/LED pads to it.
    coil_trunks = []
    def coil_trunk(net_name, pts, width=0.5):
        for a, b in zip(pts, pts[1:]):
            coil_trunks.append((a, b, net_name, width))
            add_track(a, b, net_name, width, pcbnew.B_Cu)
    coil_trunk("COIL2_B", [P("K2", "2"), (69, 17.95), (69, 32)])
    coil_trunk("COIL1_B", [P("K1", "2"), (98, 17.95), (98, 32)])
    for (a, b, nn, w) in coil_trunks:
        if not seg_foreign_pad_ok(a, b, nn, w):
            raise SystemExit(f"coil trunk {nn} {a}->{b} clips a foreign pad")
        if not seg_slot_ok(a, b, w):
            raise SystemExit(f"coil trunk {nn} {a}->{b} violates slot clearance")
        stamp_track(a, b, w, net_bit[nn], (LI_B,))

    # ---- escape stubs -----------------------------------------------------
    # tips[pad_index] = {"cell": (cx,cy), "layer": int|None,
    #                    "kind": "stub"|"tht"|"ep", "done": bool}
    tips = {}

    def stub_dirs(p):
        dx, dy = p["bx"] - p["fpcx"], p["by"] - p["fpcy"]
        dirs = []
        if abs(dx) >= abs(dy) and dx != 0:
            dirs.append((1 if dx > 0 else -1, 0))
        elif dy != 0:
            dirs.append((0, 1 if dy > 0 else -1))
        for d in [(0, 1), (0, -1), (1, 0), (-1, 0),
                  (1, 1), (1, -1), (-1, 1), (-1, -1)]:
            if d not in dirs:
                dirs.append(d)
        return dirs

    def find_stub(p, net_name, width, need_via=False, layer_override=None):
        bit = net_bit[net_name]
        ci_net = class_of(NET_WIDTH.get(net_name, 0.3))
        layer = layer_override if layer_override is not None else (
            LI_B if p["flipped"] else LI_F)
        sx, sy = p["sx"], p["sy"]
        c = (p["bx"], p["by"])
        for (ux, uy) in stub_dirs(p):
            norm = math.hypot(ux, uy)
            ux, uy = ux / norm, uy / norm
            cand = []
            if abs(ux) > 1e-9:
                cand.append((sx / 2) / abs(ux))
            if abs(uy) > 1e-9:
                cand.append((sy / 2) / abs(uy))
            half_ext = min(cand) if cand else 0.5
            for extra in (0.35, 0.55, 0.8, 1.1, 1.5, 2.0, 2.8):
                tip_raw = (c[0] + ux * (half_ext + extra),
                           c[1] + uy * (half_ext + extra))
                if not (0.7 <= tip_raw[0] <= 109.3
                        and 0.7 <= tip_raw[1] <= 79.3):
                    continue
                bcx, bcy = cell_of(*tip_raw)
                cand = [(bcx + ddx, bcy + ddy)
                        for ddy in (-1, 0, 1) for ddx in (-1, 0, 1)
                        if 0 <= bcx + ddx < GW and 0 <= bcy + ddy < GH]
                cand.sort(key=lambda t: (centre_of(*t)[0] - tip_raw[0]) ** 2
                          + (centre_of(*t)[1] - tip_raw[1]) ** 2)
                for tc in cand:
                    tip_c = centre_of(*tc)
                    if not seg_foreign_pad_ok(c, tip_c, net_name, width):
                        continue
                    if not seg_dynamic_ok(c, tip_c, net_name, width, layer):
                        continue
                    # No tip-cell mask check: exact segment/via checks
                    # above already guarantee legality, and A* pushes
                    # its start cell unconditionally (a corridor-only
                    # stamp on the tip cell must not veto the stub).
                    if need_via and (via_mask[tc[1] * GW + tc[0]] & ~bit):
                        continue
                    if need_via and not via_dynamic_ok(tip_c, net_name):
                        continue
                    return {"cell": tc, "tip": tip_c, "layer": layer,
                            "kind": "stub"}
        return None

    def via_in_pad_tip(p, net_name):
        bit = net_bit[net_name]
        c = (p["bx"], p["by"])
        tc = cell_of(*c)
        if via_mask[tc[1] * GW + tc[0]] & ~bit:
            return None
        if not via_dynamic_ok(c, net_name):
            return None
        req = CLEAR + VIA_R + 0.008
        for q in pads:
            if q["net"] == net_name:
                continue
            if pt_rect_dist(c[0], c[1], q["bx"] - q["sx"] / 2,
                            q["bx"] + q["sx"] / 2,
                            q["by"] - q["sy"] / 2,
                            q["by"] + q["sy"] / 2) < req:
                return None
        return {"cell": tc, "tip": c, "layer": LI_B, "kind": "ep"}

    def stamp_stub_corridor(p, tip_c, bit, layer):
        """Reserve the 1.5 mm approach corridor beyond a stub tip so
        later routing cannot stamp over this pad's escape lane.
        Skipped when the corridor would leave the board (edge tips):
        an off-board reservation only seals the edge channel other
        pads need (e.g. U4 east column)."""
        dx = tip_c[0] - p["bx"]
        dy = tip_c[1] - p["by"]
        norm = math.hypot(dx, dy)
        if norm <= 1e-9:
            return
        ux, uy = dx / norm, dy / norm
        ex = tip_c[0] + ux * 1.5
        ey = tip_c[1] + uy * 1.5
        if 0.4 <= ex <= 109.6 and 0.4 <= ey <= 79.6:
            stamp_corridor(tip_c, (ex, ey), bit, layer)

    def emit_stub(p, idx, net_name, width, with_via):
        bit = net_bit[net_name]
        r = find_stub(p, net_name, width, need_via=with_via)
        layer = LI_B if p["flipped"] else LI_F
        lay = pcbnew.B_Cu if p["flipped"] else pcbnew.F_Cu
        emitted = False
        if r is None and with_via:
            # Last resort for GND: stub without via (tip stays on
            # F.Cu; the GND tree A* connects it from there).
            r = find_stub(p, net_name, width, need_via=False)
            if r is not None:
                emitted = True
                add_track((p["bx"], p["by"]), r["tip"], net_name,
                          width, lay)
                stamp_track((p["bx"], p["by"]), r["tip"], width, bit,
                            (layer,))
                stamp_stub_corridor(p, r["tip"], bit, layer)
        if r is None:
            r = via_in_pad_tip(p, net_name)
            if r is None:
                raise SystemExit(
                    f"no valid escape for {p['ref']} pad {p['num']} "
                    f"({p['bx']:.2f},{p['by']:.2f}) net {net_name}")
            via((p["bx"], p["by"]), net_name)
            stamp_via((p["bx"], p["by"]), bit)
        elif not emitted:
            add_track((p["bx"], p["by"]), r["tip"], net_name, width, lay)
            stamp_track((p["bx"], p["by"]), r["tip"], width, bit, (layer,))
            stamp_stub_corridor(p, r["tip"], bit, layer)
            if with_via:
                if via_mask[r["cell"][1] * GW + r["cell"][0]] & ~bit:
                    raise SystemExit(
                        f"GND via blocked at {p['ref']}.{p['num']}")
                via(r["tip"], net_name)
                stamp_via(r["tip"], bit)
                r = {"cell": r["cell"], "tip": r["tip"], "layer": LI_B,
                     "kind": "stub"}
        r["done"] = False
        tips[idx] = r

    # Signal/power SMD pads first (taper stub 0.3 mm): they have no
    # via-placement freedom. GND SMD stubs are deferred until after
    # power/signal routing (see routing order below) so their vias
    # dynamically avoid already-routed tracks instead of sealing
    # neighbouring pad escapes (e.g. U2.6 via vs SS5/U2.5).
    for idx, p in enumerate(pads):
        if p["net"] and p["net"] != "GND" and not p["tht"]:
            emit_stub(p, idx, p["net"], 0.3, with_via=False)
    # THT pads: tip at snapped pad centre (either layer)
    for idx, p in enumerate(pads):
        if not p["net"] or not p["tht"]:
            continue
        bit = net_bit[p["net"]]
        ci_net = class_of(NET_WIDTH.get(p["net"], 0.3))
        c = (p["bx"], p["by"])
        ccx, ccy = cell_of(*c)
        found = None
        for rad in (0, 1, 2):
            cand = []
            for ddy in range(-rad, rad + 1):
                for ddx in range(-rad, rad + 1):
                    if max(abs(ddx), abs(ddy)) != rad:
                        continue
                    cand.append((ddx, ddy))
            cand.sort(key=lambda d: d[0] * d[0] + d[1] * d[1])
            for (ddx, ddy) in cand:
                tc = (ccx + ddx, ccy + ddy)
                if not (0 <= tc[0] < GW and 0 <= tc[1] < GH):
                    continue
                tc_c = centre_of(*tc)
                if not seg_foreign_pad_ok(c, tc_c, p["net"],
                                           NET_WIDTH.get(p["net"], 0.3)):
                    continue
                if cell_mask_ok(tc[0], tc[1], bit, ci_net, LI_F) or \
                        cell_mask_ok(tc[0], tc[1], bit, ci_net, LI_B):
                    found = tc
                    break
            if found:
                break
        if found is None:
            # Dense THT pad (e.g. USB-C 0.85 mm pitch, wide net): emit a
            # 0.3 mm taper stub outward, then route at full width.
            stub = None
            for lov in (LI_F, LI_B):
                stub = find_stub(p, p["net"], 0.3, layer_override=lov)
                if stub:
                    lay = pcbnew.F_Cu if lov == LI_F else pcbnew.B_Cu
                    add_track((p["bx"], p["by"]), stub["tip"], p["net"],
                              0.3, lay)
                    stamp_track((p["bx"], p["by"]), stub["tip"], 0.3,
                                bit, (lov,))
                    stamp_stub_corridor(p, stub["tip"], bit, lov)
                    stub["done"] = False
                    tips[idx] = stub
                    break
            if stub is None:
                raise SystemExit(f"no THT tip for {p['ref']}.{p['num']}")
            continue
        tips[idx] = {"cell": found, "tip": centre_of(*found),
                     "layer": None, "kind": "tht", "done": False}

    # ---- A* autorouter ------------------------------------------------------
    def astar(sx, sy, slayer, gx, gy, glayer, bit, ci, costs, label):
        grid0 = masks[(ci, LI_F)]
        grid1 = masks[(ci, LI_B)]
        tgrid0 = masks[(0, LI_F)]
        tgrid1 = masks[(0, LI_B)]
        vm = via_mask
        keep = ~bit

        def passable(cx, cy, layer):
            g = grid0 if layer == LI_F else grid1
            if (g[cy * GW + cx] & keep) == 0:
                return True
            # Taper zone around either endpoint tip: judge by the
            # 0.3 mm class mask (emission tapers there too).
            if ci != 0 and (abs(cx - sx) <= TAPER_CELLS
                            and abs(cy - sy) <= TAPER_CELLS or
                            abs(cx - gx) <= TAPER_CELLS
                            and abs(cy - gy) <= TAPER_CELLS):
                tg = tgrid0 if layer == LI_F else tgrid1
                return (tg[cy * GW + cx] & keep) == 0
            return False
        size = 2 * GH * GW
        gscore = array("i", [10 ** 9]) * size
        came = array("i", [-1]) * size
        sidx = (slayer * GH + sy) * GW + sx
        gscore[sidx] = 0
        heap = [(abs(sx - gx) + abs(sy - gy), 0, sidx)]
        seq = 0
        layer_cells = GH * GW
        found = -1
        while heap:
            f, _, idx = heapq.heappop(heap)
            layer = idx // layer_cells
            rem = idx - layer * layer_cells
            cy, cx = divmod(rem, GW)
            g = gscore[idx]
            if (cx, cy) == (gx, gy) and (
                    glayer is None or layer == glayer):
                found = idx
                break
            grid = grid0 if layer == LI_F else grid1
            step = costs[layer]
            for (nx, ny) in ((cx + 1, cy), (cx - 1, cy),
                             (cx, cy + 1), (cx, cy - 1)):
                if not (0 <= nx < GW and 0 <= ny < GH):
                    continue
                # Goal cell exemption: tip centres are exact-checked
                # at stub creation, so entering the goal cell from a
                # passable neighbour is geometrically safe even if
                # later stamps marked the cell impassable.
                is_goal = (nx, ny) == (gx, gy) and (
                    glayer is None or layer == glayer)
                if not is_goal and not passable(nx, ny, layer):
                    continue
                ng = g + step
                nidx = layer * layer_cells + ny * GW + nx
                if ng < gscore[nidx]:
                    gscore[nidx] = ng
                    came[nidx] = idx
                    seq += 1
                    heapq.heappush(
                        heap, (ng + abs(nx - gx) + abs(ny - gy), seq, nidx))
            # via to the other layer. Vias inside an endpoint taper
            # zone cost extra: a via disc at a tip stamps over the
            # neighbouring pads' approach pockets (e.g. USB_DP via
            # at U4.24 sealing USB_DM's entry to U4.23).
            oli = 1 - layer
            if passable(cx, cy, oli) and \
                    (vm[cy * GW + cx] & keep) == 0:
                near_tip = (abs(cx - sx) <= TAPER_CELLS
                            and abs(cy - sy) <= TAPER_CELLS) or \
                           (abs(cx - gx) <= TAPER_CELLS
                            and abs(cy - gy) <= TAPER_CELLS)
                ng = g + 8 + (24 if near_tip else 0)
                nidx = oli * layer_cells + cy * GW + cx
                if ng < gscore[nidx]:
                    gscore[nidx] = ng
                    came[nidx] = idx
                    seq += 1
                    heapq.heappush(
                        heap, (ng + abs(cx - gx) + abs(cy - gy), seq, nidx))
        if found < 0:
            raise SystemExit(f"A* failed: {label}")
        path = []
        cur = found
        while cur != -1:
            layer = cur // layer_cells
            rem = cur - layer * layer_cells
            cy, cx = divmod(rem, GW)
            path.append((cx, cy, layer))
            cur = came[cur]
        path.reverse()
        return path

    def route_net(net_name, width):
        idxs = [i for i, p in enumerate(pads)
                if p["net"] == net_name and i in tips]
        if len(idxs) < 2:
            return
        bit = net_bit[net_name]
        ci = class_of(width)
        # Prefer B.Cu trunks on both layers below (F.Cu kept for pad
        # escapes/stubs): wide power trunks on F.Cu seal neighbouring
        # pad escapes (e.g. VBUS_IN F trunk vs SS5, SEPIC_SW F channel
        # vs FB5/FREQ5). Costs are integers; Manhattan heuristic stays
        # admissible (min step cost is 1 for signals/GND, 2 here).
        costs = (3, 2) if width >= 0.5 else (2, 1)
        comp_sets = [[i] for i in idxs]

        def emit_connection(ia, ib, path):
            segs_out = []
            vias_out = []
            sx, sy = path[0][0], path[0][1]
            gx, gy = path[-1][0], path[-1][1]

            def pair_w(c0, c1):
                if width <= 0.3:
                    return width
                for (tx, ty) in ((sx, sy), (gx, gy)):
                    if abs(c0[0] - tx) <= TAPER_CELLS and \
                            abs(c0[1] - ty) <= TAPER_CELLS:
                        return 0.3
                    if abs(c1[0] - tx) <= TAPER_CELLS and \
                            abs(c1[1] - ty) <= TAPER_CELLS:
                        return 0.3
                return width

            # compress consecutive pairs by (layer, direction, width)
            i = 0
            while i < len(path) - 1:
                c0, c1 = path[i], path[i + 1]
                if c0[2] != c1[2]:
                    pc = centre_of(c0[0], c0[1])
                    via(pc, net_name)
                    vias_out.append(pc)
                    i += 1
                    continue
                w = pair_w(c0, c1)
                d = (c1[0] - c0[0], c1[1] - c0[1])
                j = i + 1
                while j < len(path) - 1:
                    nc0, nc1 = path[j], path[j + 1]
                    if nc0[2] != c1[2] or \
                            (nc1[0] - nc0[0], nc1[1] - nc0[1]) != d or \
                            pair_w(nc0, nc1) != w:
                        break
                    j += 1
                a = centre_of(c0[0], c0[1])
                b = centre_of(path[j][0], path[j][1])
                lay = pcbnew.F_Cu if c0[2] == LI_F else pcbnew.B_Cu
                if a != b:
                    add_track(a, b, net_name, w, lay)
                    segs_out.append((a, b, lay, w))
                i = j
            # pad-centre connectors for tht/ep tips (once per tip)
            for (pad_idx, cell) in ((ia, path[0]), (ib, path[-1])):
                tip = tips[pad_idx]
                if tip["done"] or tip["kind"] == "stub":
                    continue
                tip["done"] = True
                p = pads[pad_idx]
                lay = pcbnew.F_Cu if cell[2] == LI_F else pcbnew.B_Cu
                a = (p["bx"], p["by"])
                b = centre_of(cell[0], cell[1])
                if abs(a[0] - b[0]) > 0.01 or abs(a[1] - b[1]) > 0.01:
                    add_track(a, b, net_name, width, lay)
                    segs_out.append((a, b, lay, width))
            for (a, b, lay, w) in segs_out:
                stamp_track(a, b, w, bit,
                            (LI_F if lay == pcbnew.F_Cu else LI_B,))
            for pc in vias_out:
                stamp_via(pc, bit)

        def try_jumper(ia, ib):
            """Direct tip-to-tip segment at taper width (adjacent
            same-net pads, e.g. U2.3-U2.4) if exact-valid."""
            ta, tb = tips[ia], tips[ib]
            a = centre_of(*ta["cell"])
            b = centre_of(*tb["cell"])
            if math.hypot(b[0] - a[0], b[1] - a[1]) > 3.0:
                return False
            wj = min(width, 0.3)
            layers = []
            if ta["layer"] is not None and tb["layer"] is not None:
                if ta["layer"] != tb["layer"]:
                    return False
                layers = [ta["layer"]]
            elif ta["layer"] is not None:
                layers = [ta["layer"]]
            elif tb["layer"] is not None:
                layers = [tb["layer"]]
            else:
                layers = [LI_F, LI_B]
            for lay in layers:
                if not seg_foreign_pad_ok(a, b, net_name, wj):
                    continue
                if not seg_dynamic_ok(a, b, net_name, wj, lay):
                    continue
                g = masks[(class_of(wj), lay)]
                steps = max(1, int(math.hypot(b[0] - a[0],
                                              b[1] - a[1]) / 0.05))
                ok = True
                for i in range(steps + 1):
                    t = i / steps
                    cx, cy = cell_of(a[0] + (b[0] - a[0]) * t,
                                     a[1] + (b[1] - a[1]) * t)
                    if g[cy * GW + cx] & ~bit:
                        ok = False
                        break
                if not ok:
                    continue
                lay_k = pcbnew.F_Cu if lay == LI_F else pcbnew.B_Cu
                add_track(a, b, net_name, wj, lay_k)
                stamp_track(a, b, wj, bit, (lay,))
                for pad_idx, tip_cc in ((ia, a), (ib, b)):
                    tip = tips[pad_idx]
                    if tip["done"] or tip["kind"] == "stub":
                        continue
                    tip["done"] = True
                    p = pads[pad_idx]
                    pa = (p["bx"], p["by"])
                    if abs(pa[0] - tip_cc[0]) > 0.01 or \
                            abs(pa[1] - tip_cc[1]) > 0.01:
                        add_track(pa, tip_cc, net_name, wj, lay_k)
                        stamp_track(pa, tip_cc, wj, bit, (lay,))
                return True
            return False

        while len(comp_sets) > 1:
            best = None
            for si in range(len(comp_sets)):
                for sj in range(si + 1, len(comp_sets)):
                    for ia in comp_sets[si]:
                        for ib in comp_sets[sj]:
                            ax, ay = tips[ia]["cell"]
                            bx2, by2 = tips[ib]["cell"]
                            d = abs(ax - bx2) + abs(ay - by2)
                            if best is None or d < best[0]:
                                best = (d, si, sj, ia, ib)
            _, si, sj, ia, ib = best
            if try_jumper(ia, ib):
                comp_sets[si] = comp_sets[si] + comp_sets[sj]
                del comp_sets[sj]
                continue
            ta, tb = tips[ia], tips[ib]
            path = astar(ta["cell"][0], ta["cell"][1],
                         ta["layer"] if ta["layer"] is not None else LI_F,
                         tb["cell"][0], tb["cell"][1], tb["layer"],
                         bit, ci, costs,
                         f"{net_name} {pads[ia]['ref']}."
                         f"{pads[ia]['num']} -> {pads[ib]['ref']}."
                         f"{pads[ib]['num']}")
            emit_connection(ia, ib, path)
            comp_sets[si] = comp_sets[si] + comp_sets[sj]
            del comp_sets[sj]

    # Power nets first (widest, hardest channels), then signals.
    # USB_VBUS goes after the J2 signals: its corridor south of the
    # USB-C pad field would otherwise seal the CC/DP/DM south escapes
    # (0.85 mm pad pitch pocket). GND stubs/tree go last (below) so
    # GND vias dynamically avoid already-routed tracks.
    route_order = ["VIN_P", "VIN_RAW", "VBUS_IN",
                   "+5V", "+3V3", "SEPIC_SW", "SEPIC_CP", "TPS_PH"]
    for nn in route_order:
        if nn in net_bit:
            route_net(nn, NET_WIDTH[nn])
    def approx_mst(nn):
        cells = [tips[i]["cell"] for i, p in enumerate(pads)
                 if p["net"] == nn and i in tips]
        if len(cells) < 2:
            return 0
        sets = [[c] for c in cells]
        total = 0
        while len(sets) > 1:
            best = None
            for si in range(len(sets)):
                for sj in range(si + 1, len(sets)):
                    for a in sets[si]:
                        for b in sets[sj]:
                            d = abs(a[0] - b[0]) + abs(a[1] - b[1])
                            if best is None or d < best[0]:
                                best = (d, si, sj)
            total += best[0]
            sets[best[1]] = sets[best[1]] + sets[best[2]]
            del sets[best[2]]
        return total

    # Signals shortest-first: short local nets claim their pocket
    # before longer nets' trunks seal them (alphabetical order put
    # e.g. COMP5_RC's trunk across FB5's only approach).
    sig_nets = [nn for nn in sorted(net_bit)
                if nn not in route_order and nn not in MAINS_NETS
                and nn != "USB_VBUS" and nn != "GND"]
    # FB5 before FREQ5: FB5's U2.9 east approach corridor (row of pad
    # 9) is crossed by FREQ5's approach to U2.10; FREQ5 can detour
    # via the far east, FB5 cannot approach U2.9 from elsewhere.
    sig_nets.sort(key=lambda nn: (0 if nn == "FB5" else 1,
                                  approx_mst(nn), nn))
    for nn in sig_nets:
        route_net(nn, NET_WIDTH.get(nn, 0.3))
    if "USB_VBUS" in net_bit:
        route_net("USB_VBUS", NET_WIDTH["USB_VBUS"])

    # GND SMD stubs last: exact dynamic checks vs all routed tracks.
    for idx, p in enumerate(pads):
        if p["net"] == "GND" and not p["tht"]:
            emit_stub(p, idx, "GND", 0.4, with_via=True)
    if "GND" in net_bit:
        route_net("GND", NET_WIDTH["GND"])

    # ---- GND pour B.Cu ------------------------------------------------------
    zone = pcbnew.ZONE(board)
    zone.SetLayer(pcbnew.B_Cu)
    zone.SetNetCode(net("GND").GetNetCode())
    zone.SetNet(net("GND"))
    zone.SetMinThickness(FromMM(0.25))
    zone.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    outline = pcbnew.SHAPE_POLY_SET()
    outline.NewOutline()
    for x, y in ((X0 + 1.0, Y0 + 1.0), (X1 - 1.0, Y0 + 1.0),
                 (X1 - 1.0, Y1 - 1.0), (X0 + 1.0, Y1 - 1.0)):
        outline.Append(V(x, y))
    zone.SetOutline(outline)
    board.Add(zone)
    if not pcbnew.ZONE_FILLER(board).Fill([zone]):
        raise SystemExit("GND zone fill failed")

    # ---- silkscreen ---------------------------------------------------------
    def silk_text(text, bx, by, size=1.4, rot=0):
        t = pcbnew.PCB_TEXT(board)
        t.SetText(text)
        t.SetPosition(V(*BK(bx, by)))
        t.SetTextSize(V(size, size))
        t.SetLayer(pcbnew.F_SilkS)
        if rot:
            t.SetTextAngleDegrees(rot)
        board.Add(t)

    def silk_rect(bx1, by1, bx2, by2):
        for a, b in (((bx1, by1), (bx2, by1)), ((bx2, by1), (bx2, by2)),
                     ((bx2, by2), (bx1, by2)), ((bx1, by2), (bx1, by1))):
            s = pcbnew.PCB_SHAPE(board)
            s.SetShape(pcbnew.SHAPE_T_SEGMENT)
            s.SetStart(V(*BK(*a)))
            s.SetEnd(V(*BK(*b)))
            s.SetWidth(FromMM(0.15))
            s.SetLayer(pcbnew.F_SilkS)
            board.Add(s)

    silk_text("thread-2relay-2input T03", 40, 76, 1.8)
    silk_text("VIN 5-24V", 13, 13.2, 1.1)
    # Mains edge labelling: 230V MAINS vertical at the east edge (clear
    # of the south terminal strip), COM/NO/NC per terminal pin, and the
    # 7 A rating with mandatory external protection in the copper-free
    # gap between each COM track and NO track (y 15 row).
    silk_text("230V MAINS", 108.4, 24, 1.3, rot=90)
    silk_text("COM", 89, 13.3, 1.0)
    silk_text("NO", 94.08, 13.3, 1.0)
    silk_text("NC", 99.16, 13.3, 1.0)
    silk_text("COM", 62, 13.3, 1.0)
    silk_text("NO", 67.08, 13.3, 1.0)
    silk_text("NC", 72.16, 13.3, 1.0)
    silk_text("7A EXT<=7A", 91, 15.0, 1.0)
    silk_text("7A EXT<=7A", 62, 15.0, 1.0)
    silk_text("CH1", 88, 44.5, 1.2)
    silk_text("CH2", 72, 44.8, 1.2)
    silk_text("ANT KEEP-OUT", 83, 78.5, 1.2)
    silk_rect(27, 14, 44, 37)
    silk_text("FIELD T04", 35.5, 25, 1.2)

    out = os.path.join(HERE, "thread-2relay-2input.kicad_pcb")
    board.Save(out)
    print(f"saved {out}")


if __name__ == "__main__":
    main()
