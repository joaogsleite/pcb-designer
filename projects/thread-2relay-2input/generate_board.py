#!/usr/bin/env python3
"""Generate the thread-2relay-2input board (ticket 02 tracer subset).

Run with KiCad's bundled Python (see scripts/lib.sh find_bundled_python):
    source scripts/lib.sh
    "$(find_bundled_python)" projects/thread-2relay-2input/generate_board.py
    ./scripts/check.sh projects/thread-2relay-2input

Board: 110 x 80 mm (provisional ticket-01 outline retained), 2 layers,
1.6 mm FR-4 target, GND pour on B.Cu. Nets/values/footprints are imported
from generate_schematic.py's COMP table (single source with the schematic);
this script adds placements (bx east from west edge, by north from south
edge; KiCad coords kx=10+bx, ky=90-by), tracks and vias for the tracer
subset: power entry + OR-ing, TPS55340 SEPIC 5 V bus, TPS54331 3.3 V buck,
ESP32-H2-WROOM-02C at the north-east edge (antenna overhanging), USB-C at
the north-west edge, Mains Channel 1 (SRD relay + MKDS terminal) at the
south-east. Mains Channel 2 and Field Input zones stay empty (silk marks).

Routing notes: F.Cu primary; B.Cu jumpers (via pairs) at crossings.
KiCad rotation: SetOrientationDegrees(theta) maps fp (fx,fy) to board
(bx_off, by_off) = (cos*fx + sin*fy, sin*fx - cos*fy), theta in degrees
(verified empirically against DRC pad positions). Pad centres are read
back with P() so endpoints always land on real pads.
"""
import importlib.util
import os
import sys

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


def BK(bx, by):
    return (10.0 + bx, 90.0 - by)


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
PLACE = {
    "J1": (10, 6.4, 0), "J2": (5, 78.8, 0), "J3": (89, 6.4, 0),
    "U1": (30, 16, 0), "U2": (55, 50, 0), "U3": (45, 56, 0),
    "U4": (93, 73, 0), "U5": (18, 72, 0),
    "Q1": (12, 15, 0), "Q2": (28, 26, 0), "Q3": (24, 58, 0),
    "Q4": (72, 22, 0), "Q5": (72, 15, 0),
    "D1": (22, 7, 0), "D2": (5, 19, 270), "D3": (35, 21, 270),
    "D4": (76, 63.5, 0), "D5": (47, 49.8, 0), "D6": (80, 24, 270),
    "D7": (72, 28, 0), "D8": (44, 35, 0),
    "K1": (87, 24, 0), "L1": (66, 52, 0), "L2": (58, 68, 0),
    "SW1": (72, 74.5, 0), "SW2": (32, 68, 0),
    "TP1": (96, 56, 0), "TP2": (99, 56, 0), "TP3": (93, 56, 0),
    "R1": (8, 22, 270), "R2": (39, 24, 0), "R3": (63, 43, 270),
    "R4": (63, 37.8, 270), "R5": (59, 40, 0), "R6": (59, 43, 0),
    "R7": (48.8, 43.5, 0), "R8": (49.5, 39.8, 270), "R9": (38.3, 44.5, 180),
    "R10": (35, 52, 270), "R11": (34, 46.5, 270), "R12": (80.5, 74, 270),
    "R13": (106, 66, 0), "R14": (74, 18.5, 0), "R15": (75.5, 14, 270),
    "R16": (82, 32, 0), "R17": (41, 38, 270), "R18": (17, 68, 0),
    "R19": (17, 65, 0),
    "C1": (49, 21, 0), "C2": (69, 66.5, 0), "C3": (42, 45.5, 270),
    "C4": (44.8, 43.8, 270), "C5": (78, 57, 270), "C6": (78, 51, 270),
    "C7": (78, 45, 270), "C8": (54, 46.2, 0), "C9": (67, 43, 0),
    "C10": (54.2, 43.4, 0), "C11": (39.5, 61, 0), "C12": (40, 50.5, 0),
    "C13": (45, 60.5, 0), "C14": (50, 61, 270), "C15": (56, 59.5, 270),
    "C16": (69, 62.8, 0), "C17": (35.5, 41, 270), "C18": (44.5, 40.5, 180),
    "C19": (39, 53.5, 0), "C20": (82, 58, 0), "C21": (88, 58, 0),
    "C22": (74.2, 59.0, 0), "C23": (12.5, 65, 270), "C24": (39, 20, 0),
}

TRACKS = []  # (p1, p2, net, layer) board coords, for GND-via clearance search
VIAS = []    # (bx, by, net) for GND-via clearance search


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

    def add_track(p1, p2, net_name, width=0.3, layer=pcbnew.F_Cu):
        t = pcbnew.PCB_TRACK(board)
        t.SetStart(V(*BK(*p1)))
        t.SetEnd(V(*BK(*p2)))
        t.SetWidth(FromMM(width))
        t.SetLayer(layer)
        t.SetNetCode(net(net_name).GetNetCode())
        board.Add(t)
        TRACKS.append((p1, p2, net_name, layer, width))

    def seg(net_name, pts, width=0.3, layer=pcbnew.F_Cu):
        for a, b in zip(pts, pts[1:]):
            add_track(a, b, net_name, width, layer)

    def via(p, net_name):
        v = pcbnew.PCB_VIA(board)
        v.SetPosition(V(*BK(*p)))
        v.SetWidth(FromMM(0.8))
        v.SetDrill(FromMM(0.4))
        v.SetNetCode(net(net_name).GetNetCode())
        board.Add(v)
        VIAS.append((p[0], p[1], net_name))
        return v

    def jumper(net_name, f1, v1, bpts, v2, f2, w=0.3):
        add_track(f1, v1, net_name, w, pcbnew.F_Cu)
        via(v1, net_name)
        seg(net_name, [v1] + bpts + [v2], w, pcbnew.B_Cu)
        via(v2, net_name)
        add_track(v2, f2, net_name, w, pcbnew.F_Cu)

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

    def P(ref, num):
        pad = fps[ref].FindPadByNumber(num)
        if pad is None:
            raise SystemExit(f"pad {num} not found on {ref}")
        pos = pad.GetPosition()
        return (round(ToMM(pos.x) - 10.0, 2), round(90.0 - ToMM(pos.y), 2))

    def seg_intersect(a, b, c, d):
        def orient(p, q, r):
            v = (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
            return 0 if abs(v) < 1e-9 else (1 if v > 0 else -1)
        o1, o2 = orient(a, b, c), orient(a, b, d)
        o3, o4 = orient(c, d, a), orient(c, d, b)
        return o1 * o2 < 0 and o3 * o4 < 0

    def gnd_vias():
        """SMD GND pads: via + stub, direction chosen to avoid crossings."""
        pad_list = []  # (ref, centre, half_sx, half_sy, is_gnd)
        for ref2, fp2 in fps.items():
            for pad in fp2.Pads():
                pos = pad.GetPosition()
                pad_list.append((ref2, (ToMM(pos.x) - 10.0,
                                        90.0 - ToMM(pos.y)),
                                 ToMM(pad.GetSize().x) / 2,
                                 ToMM(pad.GetSize().y) / 2,
                                 pad.GetNetCode() == net("GND").GetNetCode(),
                                 getattr(pad, "_gx", pos)))
        for ref, fp in fps.items():
            cpos = fp.GetPosition()
            cx, cy = ToMM(cpos.x) - 10.0, 90.0 - ToMM(cpos.y)
            for pad in fp.Pads():
                if pad.GetNetCode() != net("GND").GetNetCode():
                    continue
                if ref == "U2" and pad.GetNumber() in ("", "15"):
                    continue  # EP handled manually (single via south-west)
                if ToMM(pad.GetDrillSize().x) > 0:
                    continue
                pos = pad.GetPosition()
                px, py = ToMM(pos.x) - 10.0, 90.0 - ToMM(pos.y)
                dx, dy = px - cx, py - cy
                dirs = []
                if abs(dx) >= abs(dy) and dx != 0:
                    dirs.append((1 if dx > 0 else -1, 0))
                elif dy != 0:
                    dirs.append((0, 1 if dy > 0 else -1))
                for d in [(0, 1), (0, -1), (1, 0), (-1, 0),
                          (1, 1), (1, -1), (-1, 1), (-1, -1)]:
                    if d not in dirs:
                        dirs.append(d)
                Geom = None
                def pt_seg_dist(pt, a, b):
                    ax, ay = a; bx, by = b; x, y = pt
                    dx, dy = bx - ax, by - ay
                    L2 = dx * dx + dy * dy
                    u = 0 if L2 == 0 else max(0, min(1, ((x - ax) * dx + (y - ay) * dy) / L2))
                    qx, qy = ax + u * dx, ay + u * dy
                    return ((x - qx) ** 2 + (y - qy) ** 2) ** 0.5
                def seg_seg_dist(a, b, c, d):
                    if seg_intersect(a, b, c, d):
                        return 0.0
                    return min(pt_seg_dist(a, c, d), pt_seg_dist(b, c, d),
                               pt_seg_dist(c, a, b), pt_seg_dist(d, a, b))
                def seg_rect_dist(p1, p2, qx, qy, hsx, hsy):
                    x_lo, x_hi = qx - hsx, qx + hsx
                    y_lo, y_hi = qy - hsy, qy + hsy
                    def pt_rect_dist(px, py):
                        dx = max(x_lo - px, 0.0, px - x_hi)
                        dy = max(y_lo - py, 0.0, py - y_hi)
                        return (dx * dx + dy * dy) ** 0.5
                    corners = [(x_lo, y_lo), (x_hi, y_lo),
                               (x_hi, y_hi), (x_lo, y_hi)]
                    if x_lo <= p1[0] <= x_hi and y_lo <= p1[1] <= y_hi:
                        return 0.0
                    if x_lo <= p2[0] <= x_hi and y_lo <= p2[1] <= y_hi:
                        return 0.0
                    for e1, e2 in zip(corners, corners[1:] + corners[:1]):
                        if seg_intersect(p1, p2, e1, e2):
                            return 0.0
                    return min([pt_rect_dist(*p1), pt_rect_dist(*p2)] +
                               [pt_seg_dist(cn, p1, p2) for cn in corners])
                # stub width 0.4 (half 0.2), via radius 0.4, design
                # centreline margins include 0.25 clearance
                for ux, uy in dirs:
                    for stub_len in (1.4, 1.0, 0.7, 0.5):
                        vx, vy = px + ux * stub_len, py + uy * stub_len
                        if not (1.6 <= vx <= 108.4 and 1.6 <= vy <= 78.4):
                            continue
                        ok = True
                        for (a, b, nn, lay, w2) in TRACKS:
                            if nn == "GND":
                                continue
                            hw = w2 / 2
                            if lay == pcbnew.F_Cu and \
                                    seg_seg_dist((px, py), (vx, vy), a, b) < 0.2 + hw + 0.25:
                                ok = False
                                break
                            if pt_seg_dist((vx, vy), a, b) < 0.4 + hw + 0.25:
                                ok = False
                                break
                        if ok:
                            for (r2, (qx, qy), hsx, hsy, is_gnd, _g) in pad_list:
                                if is_gnd:
                                    continue
                                if abs(qx - px) < 1e-6 and abs(qy - py) < 1e-6:
                                    continue  # own pad
                                if seg_rect_dist((px, py), (vx, vy), qx, qy,
                                                 hsx, hsy) < 0.45:
                                    ok = False
                                    break
                                if seg_rect_dist((vx, vy), (vx, vy), qx, qy,
                                                 hsx, hsy) < 0.62:
                                    ok = False
                                    break
                        if ok:
                            for (wx, wy, wn) in VIAS:
                                if wn == "GND":
                                    continue
                                if ((vx - wx) ** 2 + (vy - wy) ** 2) ** 0.5 < 1.05:
                                    ok = False
                                    break
                                if pt_seg_dist((wx, wy), (px, py), (vx, vy)) < 0.85:
                                    ok = False
                                    break
                        if ok:
                            Geom = (vx, vy)
                            break
                    if Geom is not None:
                        break
                if Geom is None:
                    print(f"GND via skipped (no clear direction): {ref} "
                          f"pad at ({px:.1f},{py:.1f})")
                    continue
                add_track((px, py), Geom, "GND", 0.4, pcbnew.F_Cu)
                via(Geom, "GND")

    # ================= routing =================
    # Manual first: mains channel (2.0 mm) and explicit GND pour-island links.
    # Then a grid A* autorouter (0.5 mm cells, 2 layers) for power/signal nets.
    seg("K1_COM", [P("K1", "1"), (85.5, 24), (85.5, 6.4), P("J3", "1")], 2.0)
    seg("K1_NO", [P("K1", "4"), (97, 30), (97, 10)], 2.0)
    seg("K1_NO", [(97, 10), (96.5, 10), (96.5, 6.4), P("J3", "2")], 1.6)
    seg("K1_NC", [P("K1", "3"), (101.15, 10), P("J3", "3")], 2.0)
    seg("GND", [(38.5, 63.5), (40, 63.5)], 0.4)
    via((40, 63.5), "GND")
    seg("GND", [P("J2", "B12"), (3.2, 77.45), (3.2, 77.2)], 0.4)
    jumper("GND", (3.2, 77.2), (3.2, 77.2), [(3.2, 74.8)], (3.2, 74.8), (3.2, 74.2), 0.4)
    seg("GND", [P("J2", "B1"), (10.95, 76)], 0.4)
    via((10.95, 76), "GND")
    seg("GND", [(12.3, 77.82), (12.3, 76)], 0.4)
    via((12.3, 76), "GND")
    seg("GND", [(54, 47.5), (53.3, 47.5), (53.3, 47.6)], 0.5)
    via((53.3, 47.6), "GND")
    seg("GND", [P("U2", "6"), (52.14, 47.7)], 0.4)
    via((52.14, 47.7), "GND")
    seg("GND", [P("U2", "7"), (51.14, 48.05)], 0.4)
    via((51.14, 48.05), "GND")
    seg("GND", [P("U2", "11"), P("U2", "12")], 0.4)
    via((59.4, 49.7), "GND")
    seg("GND", [P("U3", "7"), (49.9, 56.63)], 0.4)
    via((49.9, 56.63), "GND")
    seg("GND", [P("U5", "1"), (15.8, 72.75)], 0.4)
    via((15.8, 72.75), "GND")
    seg("GND", [P("R5", "2"), (60.55, 41.2)], 0.4)
    via((60.55, 41.2), "GND")
    seg("GND", [P("C19", "2"), (41.0, 53.2)], 0.4)
    via((41.0, 53.2), "GND")
    seg("GND", [P("C22", "2"), (75.24, 61.0)], 0.4)
    via((75.24, 61.0), "GND")
    seg("GND", [(3.4, 78.9), (3.65, 77.82)], 0.4)
    via((3.4, 78.9), "GND")
    seg("GND", [(50.0, 58.04), (56.0, 56.54)], 0.4)
    via((56.2, 41.9), "GND")
    seg("GND", [(60.55, 41.2), (56.2, 41.2)], 0.4)
    seg("GND", [(68.04, 41.6), (68.3, 47.75)], 0.4, pcbnew.B_Cu)
    seg("GND", [P("C12", "2"), (41.3, 49.3)], 0.4)
    via((41.3, 49.3), "GND")
    seg("GND", [P("R8", "2"), (47.9, 36.8)], 0.4)
    via((47.9, 36.8), "GND")
    seg("GND", [P("C10", "2"), (55.24, 41.9)], 0.4)
    via((55.24, 41.9), "GND")
    seg("GND", [P("U4", "29"), (90.8, 69.27)], 0.4)
    via((90.8, 69.27), "GND")
    seg("GND", [(52.14, 47.7), (53.3, 47.6)], 0.4, pcbnew.B_Cu)
    seg("GND", [(3.0, 72.0), (3.0, 78.9)], 0.4, pcbnew.B_Cu)
    seg("GND", [(15.8, 72.75), (15.8, 73.3), (13.7, 73.3), (13.7, 68.0),
                (19.55, 68.0)], 0.4, pcbnew.B_Cu)
    seg("GND", [(41.0, 53.2), (36.5, 21.0), (35.0, 15.92)], 0.4, pcbnew.B_Cu)
    seg("GND", [(41.0, 53.2), (40.6, 51.3)], 0.4, pcbnew.B_Cu)
    seg("GND", [(42.0, 43.6), (44.8, 42.8)], 0.4, pcbnew.B_Cu)
    seg("GND", [(47.9, 36.8), (44.0, 35.0)], 0.4, pcbnew.B_Cu)
    seg("GND", [(51.14, 48.05), (50.2, 48.05), (50.2, 49.6)], 0.4)
    seg("GND", [(53.3, 47.6), (53.6, 49.9)], 0.4, pcbnew.B_Cu)
    seg("GND", [(55.24, 41.9), (56.2, 41.9), (56.2, 44.9)], 0.4, pcbnew.B_Cu)
    seg("GND", [(53.3, 47.6), (55.04, 46.2)], 0.4)
    seg("GND", [(63.0, 34.85), (52.6, 33.9), (52.6, 41.2)], 0.4, pcbnew.B_Cu)
    seg("GND", [(79.4, 55.44), (84.41, 58.0)], 0.4)
    seg("GND", [(90.75, 62.75), (92.53, 67.87)], 0.4)
    seg("GND", [(59.4, 48.3), (59.4, 49.7)], 0.4,
        pcbnew.B_Cu)
    # Manual short links in dense pad fields (seed autorouter components):
    seg("TPS_PH", [P("U3", "8"), (45.85, 57.91), P("D5", "1")], 0.5)
    # TPS_PH U3.8->C13.2 hop via B.Cu (F.Cu west seg blocked by +3V3 lane)
    seg("TPS_PH", [P("U3", "8"), (49.0, 57.91)], 0.5)
    via((49.0, 57.91), "TPS_PH")
    seg("TPS_PH", [(49.0, 57.91), (45.9, 57.91), (45.9, 60.5)], 0.5,
        pcbnew.B_Cu)
    via((45.9, 60.5), "TPS_PH")
    seg("TPS_PH", [(45.9, 60.5), P("C13", "2")], 0.5)
    seg("VBUS_IN", [P("U2", "4"), P("U2", "3")], 0.3)
    seg("SEPIC_SW", [P("U2", "1"), P("U2", "2")], 0.3)
    # SEPIC_CP: east of C16, south, west below C16, into L1.2 top edge
    # (L1.1 SEPIC_SW pad blocks the direct west approach)
    seg("SEPIC_CP", [P("C2", "2"), (69.1, 66.5)], 0.5)
    seg("SEPIC_CP", [(69.1, 66.5), (69.1, 53.6), (64.25, 53.6),
                     P("L1", "2")], 0.3)
    via((69.1, 60.0), "SEPIC_CP")
    # COIL1_B: south of R15, east along y11, north into D6.2
    # (direct east blocked by R15.1/R14.2; goal apron sealed by relay pads)
    seg("COIL1_B", [P("Q5", "3"), (72.94, 11.0), (80.0, 11.0),
                    P("D6", "2")], 0.3)
    # FB5: east from U2.9, south in the R6.2/R3 gap, into R3.2
    # (U2.9 apron sealed north by GND pin, south/east by COMP5 route)
    seg("FB5", [P("U2", "9"), (58.6, 48.7)], 0.3)
    via((58.6, 48.7), "FB5")
    seg("FB5", [(58.6, 48.7), (61.62, 48.7), (61.62, 41.45)], 0.3,
        pcbnew.B_Cu)
    via((61.62, 41.45), "FB5")
    seg("FB5", [(61.62, 41.45), P("R3", "2")], 0.3)
    # FREQ5: east from U2.10, north to a via, B.Cu south (FB5 blocks the
    # F.Cu south path), via up west of R5.2, into R5.1
    seg("FREQ5", [P("U2", "10"), (59.1, 49.6)], 0.3)
    via((59.1, 49.6), "FREQ5")
    seg("FREQ5", [(59.1, 49.6), (60.5, 49.6), (60.5, 50.8)], 0.3,
        pcbnew.B_Cu)
    via((60.5, 50.8), "FREQ5")
    seg("FREQ5", [(60.5, 50.8), (60.5, 40.3), (58.0, 40.3)], 0.3,
        pcbnew.B_Cu)
    via((58.0, 40.3), "FREQ5")
    seg("FREQ5", [(58.0, 40.3), P("R5", "1")], 0.3)
    # GPIO10: west stub + via, B.Cu south along east side, via up at
    # (75.5,22), F.Cu into Q4.3 (goal apron sealed on both layers)
    seg("GPIO10", [P("U4", "5"), (82.5, 69.9)], 0.3)
    via((82.5, 69.9), "GPIO10")
    seg("GPIO10", [(82.5, 69.9), (82.5, 22.0), (75.5, 22.0)], 0.3,
        pcbnew.B_Cu)
    via((75.5, 22.0), "GPIO10")
    seg("GPIO10", [(75.5, 22.0), P("Q4", "3")], 0.3)
    # LED1_A: north of R16.1/R16.2 (+5V) pads, east, south into R16.2
    seg("LED1_A", [P("D7", "2"), (74.54, 33.8), (83.55, 33.8),
                   P("R16", "2")], 0.3)
    # MOD_EN: SW1 twin pin-1 pads, clear channel at y68
    seg("MOD_EN", [(72.0, 74.5), (78.5, 74.5)], 0.3)
    seg("MOD_EN", [(76.5, 74.5), (76.5, 57.8), (73.16, 57.8), P("C22", "1")], 0.3)
    # STAT_N: south of U1, east along y12.5, north between D3 and C24.1,
    # west into D3.1 (D3.2 GND pad blocks the direct north approach)
    seg("STAT_N", [P("U1", "4"), (31.14, 14.2)], 0.3)
    via((31.14, 14.2), "STAT_N")
    seg("STAT_N", [(31.14, 14.2), (31.14, 11.5), (36.8, 11.5),
                   (36.8, 21.0)], 0.3, pcbnew.B_Cu)
    via((36.8, 21.0), "STAT_N")
    seg("STAT_N", [(36.8, 21.0), P("D3", "1")], 0.3)
    # STAT_N long segment: B.Cu trunk at y24 (F.Cu corridor blocked)
    seg("STAT_N", [P("R2", "2"), (42.5, 24.0)], 0.3)
    via((42.5, 24.0), "STAT_N")
    seg("STAT_N", [(42.5, 24.0), (73.5, 24.0), (73.5, 23.0)], 0.3,
        pcbnew.B_Cu)
    via((73.5, 23.0), "STAT_N")
    seg("STAT_N", [(73.5, 23.0), P("Q4", "1")], 0.3)
    # TPS_COMP: south from C19.1 in the x38.0 channel, east into R9.1
    seg("TPS_COMP", [P("C19", "1"), (38.0, 53.5), (38.0, 44.5),
                     P("R9", "1")], 0.3)
    # TPS_FB: east from U3.5, south west of U2 EP pad, west into R7.2
    seg("TPS_FB", [P("U3", "5"), (59.9, 54.09), (59.9, 44.35),
                   P("R7", "2")], 0.3)
    # TPS_SS: south stub + via, B.Cu west/south, via up into C17.1
    seg("TPS_SS", [P("U3", "4"), (42.0, 53.2)], 0.3)
    via((42.0, 53.2), "TPS_SS")
    seg("TPS_SS", [(42.0, 53.2), (35.5, 52.0), (35.5, 43.0)], 0.3,
        pcbnew.B_Cu)
    via((35.5, 43.0), "TPS_SS")
    seg("TPS_SS", [(35.5, 43.0), P("C17", "1")], 0.3)
    # TPS_EN: west above C19/R10 pads, south west of R10.1, east into R10.2
    seg("TPS_EN", [P("U3", "3"), (33.5, 55.37), (33.5, 50.45),
                   P("R10", "2")], 0.3)
    # SEPIC_SW: west stub + via, B.Cu south/east/north (TPS_FB F.Cu seg
    # and L1.2 block the F.Cu corridor), via up in the L1 channel gap
    seg("SEPIC_SW", [P("U2", "1"), (50.0, 51.95)], 0.8)
    via((50.0, 51.95), "SEPIC_SW")
    seg("SEPIC_SW", [(50.0, 51.95), (50.0, 37.0), (66.5, 37.0),
                     (66.5, 56.25)], 0.8, pcbnew.B_Cu)
    via((66.0, 56.25), "SEPIC_SW")
    seg("SEPIC_SW", [(66.0, 56.25), P("L1", "1")], 0.8)
    # COMP5_RC: west stub + via, B.Cu dip below FB5 seg/FREQ5 trunk,
    # via up west of C9.1, F.Cu north/east into C9.1
    seg("COMP5_RC", [P("R6", "2"), (58.8, 43.0)], 0.3)
    via((58.8, 43.0), "COMP5_RC")
    seg("COMP5_RC", [(58.8, 43.0), (58.8, 39.75), (64.6, 39.75), (64.6, 40.6)], 0.3,
        pcbnew.B_Cu)
    via((64.6, 40.6), "COMP5_RC")
    seg("COMP5_RC", [(64.6, 40.6), (64.6, 43.0), P("C9", "1")], 0.3)
    # LTC_GATE: east/south/west detour (U1.2/U1.6 block west/north exits),
    # north in the clear x26.5 column, east into Q2.1
    seg("LTC_GATE", [P("U1", "5"), (33.5, 16.0), (33.5, 12.0),
                     (26.5, 12.0), (26.5, 26.0), P("Q2", "1")], 0.3)
    # MOD_BOOT: west stub + via (clear of GPIO10 B.Cu trunk), B.Cu west
    # at y65.4, north at x41, via up, F.Cu into SW2.1 east pad
    seg("MOD_BOOT", [P("U4", "8"), (81.5, 65.4)], 0.3)
    via((81.5, 65.4), "MOD_BOOT")
    seg("MOD_BOOT", [(81.5, 65.4), (41.0, 65.4), (41.0, 68.0)], 0.3,
        pcbnew.B_Cu)
    via((41.0, 68.0), "MOD_BOOT")
    seg("MOD_BOOT", [(41.0, 68.0), (38.5, 68.0)], 0.3)
    # TPS_PH: jog to y60.85 (between C14.2/C14.1), east, north into L2.1
    seg("TPS_PH", [P("C13", "2"), (48.0, 60.85), (53.85, 60.85),
                   P("L2", "1")], 0.5)
    # MOD_EN: west from SW1.1 twin pad, north into R12.2
    seg("MOD_EN", [(78.5, 74.5), (81.5, 74.5), P("R12", "2")], 0.3)
    # SS5: west stub + via (east/south/north exits blocked), B.Cu to C8.1
    seg("SS5", [P("U2", "5"), (50.85, 49.35)], 0.3)
    via((50.85, 49.35), "SS5")
    seg("SS5", [(50.85, 49.35), (50.85, 46.2), P("C8", "1")], 0.3,
        pcbnew.B_Cu)
    via(P("C8", "1"), "SS5")
    # STAT_N: north from D3.1 above R2.1, east, south into R2.2 top
    seg("STAT_N", [P("D3", "1"), (35.0, 25.6), (40.55, 25.6),
                   P("R2", "2")], 0.3)
    # STAT_N D3.1->Q3.1: north stub + via, B.Cu north/west (above Q3 PTH
    # pads), south, via up, F.Cu east into Q3.1 west edge
    seg("STAT_N", [P("D3", "1"), (34.2, 22.5)], 0.3)
    via((34.2, 22.5), "STAT_N")
    seg("STAT_N", [(34.2, 22.5), (34.2, 61.0), (21.0, 61.0), (21.0, 58.0)],
        0.3, pcbnew.B_Cu)
    via((21.0, 58.0), "STAT_N")
    seg("STAT_N", [(21.0, 58.0), P("Q3", "1")], 0.3)
    # TPS_EN R10.2->R11.1: east stub, south east of R11.1 pad, west in
    seg("TPS_EN", [P("R10", "2"), (35.3, 50.45), (35.3, 48.05),
                   P("R11", "1")], 0.3)
    # +3V3 U4.14->R12.1: south/west/north/west/south (NC row + EPAD block
    # east/north exits from U4.14)
    seg("+3V3", [P("U4", "14"), (92.25, 62.0), (88.0, 62.0), (88.0, 76.1),
                 (80.5, 76.1), P("R12", "1")], 0.5)
    # +3V3 C14.1->R7.1: west column south (TPS_FB/D5.2 block x50 lane)
    seg("+3V3", [P("C14", "1"), (48.5, 62.56)], 0.5)
    via((48.5, 62.56), "+3V3")
    seg("+3V3", [(48.5, 62.56), (48.5, 43.5), P("R7", "1")], 0.5,
        pcbnew.B_Cu)
    via(P("R7", "1"), "+3V3")
    # +3V3 R7.1->R17.1: south, west below C18.2, north into R17.1
    seg("+3V3", [P("R7", "1"), (47.25, 39.3), (41.0, 39.3),
                 P("R17", "1")], 0.5)
    # COMP5 R6.1->U2.8: north at x57.45, east into U2.8 west edge
    seg("COMP5", [P("R6", "1"), (57.45, 42.0)], 0.3)
    via((57.45, 42.0), "COMP5")
    seg("COMP5", [(57.45, 42.0), (57.45, 48.05)], 0.3, pcbnew.B_Cu)
    via((57.45, 48.05), "COMP5")
    seg("COMP5", [(57.45, 48.05), P("U2", "8")], 0.3)
    # VIN_P Q2.2->U1.1 via B.Cu (F.Cu exits clip Q2.1 pad)
    seg("VIN_P", [P("Q2", "2"), (30.54, 25.3)], 0.5)
    via((30.54, 25.3), "VIN_P")
    seg("VIN_P", [(30.54, 25.3), (29.95, 25.3), (29.95, 16.95),
                  P("U1", "1")], 0.5, pcbnew.B_Cu)
    via(P("U1", "1"), "VIN_P")
    # USB_VBUS Q3.2->C23.1 via B.Cu south trunk
    seg("USB_VBUS", [P("Q3", "2"), (26.54, 56.3)], 0.8)
    via((26.54, 56.3), "USB_VBUS")
    seg("USB_VBUS", [(26.54, 56.3), (12.5, 56.3), P("C23", "1")], 0.8,
        pcbnew.B_Cu)
    via(P("C23", "1"), "USB_VBUS")
    # TPS_COMP: south from C19.1, east below U3 west pads, north east of
    # U3.5/U3.6, west into U3.6 (U3.3 pad blocks the direct west approach)
    seg("TPS_COMP", [P("C19", "1"), (37.96, 52.4), (41.9, 52.4),
                     (42.0, 51.5), (43.2, 51.5), (43.2, 52.4),
                     (44.6, 52.4)], 0.3)
    via((44.6, 52.4), "TPS_COMP")
    seg("TPS_COMP", [(44.6, 52.4), (44.6, 55.37), (49.3, 55.37)], 0.3,
        pcbnew.B_Cu)
    via((49.3, 55.37), "TPS_COMP")
    seg("TPS_COMP", [(49.3, 55.37), P("U3", "6")], 0.3)
    # UART_RX: west stub + via, B.Cu south/west, via-in-pad at TP1
    seg("UART_RX", [P("U4", "21"), (100.1, 65.4)], 0.3)
    via((100.1, 65.4), "UART_RX")
    seg("UART_RX", [(100.1, 65.4), (100.1, 55.4), (96.0, 55.4),
                    P("TP1", "1")], 0.3,
        pcbnew.B_Cu)
    via(P("TP1", "1"), "UART_RX")
    # USB_DP: west stub + via, B.Cu trunk at y71.05, via up east of U4.23
    seg("USB_DP", [P("U5", "2"), (14.5, 71.05)], 0.3)
    via((14.5, 71.05), "USB_DP")
    seg("USB_DP", [(14.5, 71.05), (99.5, 71.05), (99.5, 69.9)], 0.3,
        pcbnew.B_Cu)
    via((99.5, 69.9), "USB_DP")
    seg("USB_DP", [(99.5, 69.9), P("U4", "24")], 0.3)
    # USB_DM: diagonal stub + via, B.Cu trunk at y64.8 (below MOD_BOOT
    # corner), north at x100.6, via up into U4.23
    seg("USB_DM", [P("U5", "3"), (21.5, 64.8)], 0.3)
    via((21.5, 64.8), "USB_DM")
    seg("USB_DM", [(21.5, 64.8), (82.0, 64.8), (82.0, 70.5), (83.5, 70.5),
                (83.5, 64.8), (100.6, 64.8), (100.6, 68.4)], 0.3,
        pcbnew.B_Cu)
    via((100.6, 68.4), "USB_DM")
    seg("USB_DM", [(100.6, 68.4), P("U4", "23")], 0.3)
    # SEPIC_SW north leg: west from L1.1 into the x66 channel, north,
    # east into C2.1 (C16.1 blocks the direct x67.75 north path)
    seg("SEPIC_SW", [P("L1", "1"), (66.0, 56.25), (66.0, 66.5),
                     P("C2", "1")], 0.8)
    # GPIO25: east below R13.1, north east of it, east into R13.2
    seg("GPIO25", [P("U4", "20"), (105.6, 63.9), (105.6, 66.0),
                   P("R13", "2")], 0.3)
    # +5V U3.2->C12.1: east stub + via, B.Cu south/west, via-in-pad C12.1
    seg("+5V", [P("U3", "2"), (43.6, 56.63)], 0.8)
    via((43.6, 56.63), "+5V")
    seg("+5V", [(43.6, 56.63), (43.6, 50.5), P("C12", "1")], 0.8,
        pcbnew.B_Cu)
    via(P("C12", "1"), "+5V")
    # +5V C12.1->R10.1 via B.Cu (TPS_COMP L-seg blocks F.Cu exits)
    seg("+5V", [P("C12", "1"), (38.96, 49.6)], 0.5)
    via((38.96, 49.6), "+5V")
    seg("+5V", [(38.96, 49.6), (35.0, 49.6), P("R10", "1")], 0.5,
        pcbnew.B_Cu)
    via(P("R10", "1"), "+5V")
    # +5V C12.1->R3.1: B.Cu trunk dipping below SEPIC_SW south seg,
    # north between COMP5_RC end and SEPIC_SW seg, via-in-pad R3.1
    seg("+5V", [P("C12", "1"), (48.8, 50.5), (48.8, 36.0),
                (67.4, 36.0), (67.4, 57.2), (57.0, 57.2), (57.0, 44.55),
                P("R3", "1")], 0.5,
        pcbnew.B_Cu)
    via(P("R3", "1"), "+5V")
    # COMP5: south/east from C10.1 (relaxed path clipped TPS_FB endpoint)
    seg("COMP5", [P("C10", "1"), (53.16, 42.5)], 0.3)
    via((53.16, 42.5), "COMP5")
    seg("COMP5", [(53.16, 42.5), (53.16, 44.5)], 0.3, pcbnew.B_Cu)
    via((53.16, 44.5), "COMP5")
    seg("COMP5", [(53.16, 44.5), (57.45, 44.5), P("R6", "1")], 0.3)
    # MOD_BOOT: SW2 twin pin-1 pads, clear channel at y68
    seg("MOD_BOOT", [(38.5, 68.0), (32.0, 68.0)], 0.3)
    # TPS_COMP R9.1->C18.1: south west of R17.1, east below C18.2, north in
    seg("TPS_COMP", [P("R9", "1"), (39.7, 44.5), (39.7, 38.5),
                     (45.54, 38.5), P("C18", "1")], 0.3)
    # TPS_COMP_RC: parallel hop below TPS_COMP seg, north into C18.2
    seg("TPS_COMP_RC", [P("R9", "2"), (36.75, 43.0)], 0.3)
    via((36.75, 43.0), "TPS_COMP_RC")
    seg("TPS_COMP_RC", [(36.75, 43.0), (36.75, 37.9), (43.46, 37.9),
                        P("C18", "2")], 0.3, pcbnew.B_Cu)
    via(P("C18", "2"), "TPS_COMP_RC")
    # LED2_A: south/west/north detour below D8.1 (U4 keepout via avoided)
    seg("LED2_A", [P("D8", "2"), (46.54, 33.5), (41.0, 33.5),
                   P("R17", "2")], 0.3)
    # UART_TX: west stub + via, B.Cu south east of DM trunk end, west
    # below UART_RX corner, north via-in-pad at TP2
    seg("UART_TX", [P("U4", "22"), (101.35, 66.9)], 0.3)
    via((101.35, 66.9), "UART_TX")
    seg("UART_TX", [(101.35, 66.9), (101.35, 32.0), (103.2, 32.0),
                    (103.2, 19.9), (77.5, 19.9),
                    (77.5, 56.0),
                    P("TP2", "1")], 0.3, pcbnew.B_Cu)
    via(P("TP2", "1"), "UART_TX")
    # VBUS_IN escape from U2.3: NW diagonal (inner-ring sealed east/south),
    # south at x47.2, west into C4.1 (width 0.5 near the HTSSOP row)
    seg("VBUS_IN", [P("U2", "3"), (45.3, 51.2)], 0.5)
    via((45.3, 51.2), "VBUS_IN")
    seg("VBUS_IN", [(45.3, 51.2), (45.3, 33.5), (36.1, 33.5), (36.1, 44.84), P("C4", "1")], 0.5,
        pcbnew.B_Cu)
    via(P("C4", "1"), "VBUS_IN")
    # VBUS_IN U2.3->L1.3: west stub + via, B.Cu east trunk, via-in-pad
    seg("VBUS_IN", [P("U2", "3"), (50.9, 50.65)], 0.5)
    via((50.9, 50.65), "VBUS_IN")
    seg("VBUS_IN", [(50.9, 50.65), (54.3, 50.65), (54.3, 39.15),
                    (59.15, 39.15)], 0.5, pcbnew.B_Cu)
    via((59.15, 39.15), "VBUS_IN")
    seg("VBUS_IN", [(59.15, 39.15), (59.15, 50.5)], 0.3)
    via((59.15, 50.5), "VBUS_IN")
    seg("VBUS_IN", [(59.15, 50.5), (64.25, 50.5), P("L1", "3")], 0.3,
        pcbnew.B_Cu)
    via(P("L1", "3"), "VBUS_IN")
    # VBUS_IN U1.6->Q2.3: west stub, north, east below Q2 pads, north in
    seg("VBUS_IN", [P("U1", "6"), (29.95, 16.95), (29.95, 24.5)], 0.3)
    seg("VBUS_IN", [(29.95, 24.5), (33.08, 24.5), P("Q2", "3")], 0.5)
    # VBUS_IN C3.1->Q2.3 via B.Cu (STAT_N seg blocks F.Cu west path)
    seg("VBUS_IN", [P("C3", "1"), (42.0, 45.5)], 0.5)
    via((42.0, 45.5), "VBUS_IN")
    seg("VBUS_IN", [(42.0, 45.5), (41.3, 45.5), (41.3, 61.8), (29.08, 61.8),
                    P("Q3", "3")], 0.5, pcbnew.B_Cu)
    seg("VBUS_IN", [(42.0, 45.5), (42.0, 21.6), (33.08, 21.6),
                    P("Q2", "3")], 0.5, pcbnew.B_Cu)
    # DRV1_G: south from Q4.2, east into R14.1
    seg("DRV1_G", [P("Q4", "2"), (71.06, 18.5), P("R14", "1")], 0.3)
    # +3V3 C15.1->C14.1: west at y61.06, north into C14.1
    seg("+3V3", [P("C15", "1"), (56.0, 62.3), (50.0, 62.3), P("C14", "1")], 0.5)
    # DRV1_G2: east at y15.95 (above Q5.3), south into R15.1 top
    seg("DRV1_G2", [P("Q5", "1"), (75.5, 15.95), P("R15", "1")], 0.3)
    seg("DRV1_G2", [P("R15", "1"), P("R14", "2")], 0.3)
    # TPS_BOOT: north from U3.1, east into C13.1
    seg("TPS_BOOT", [P("U3", "1"), (42.52, 60.5), P("C13", "1")], 0.3)
    # +5V C5.1->D4.1: diagonal NW, north between C22.2/D4.2, west into D4.1
    seg("+5V", [P("D4", "1"), (74.4, 64.0)], 0.5)
    via((74.4, 64.0), "+5V")
    seg("+5V", [(74.4, 64.0), (74.4, 21.4), (78.0, 21.4),
                (78.0, 55.3),
                P("C5", "1")], 0.5, pcbnew.B_Cu)
    via(P("C5", "1"), "+5V")
    seg("+5V", [P("D6", "1"), (77.9, 24.0)], 0.5)
    via((77.9, 24.0), "+5V")
    seg("+5V", [P("C6", "1"), (76.0, 52.56)], 0.5)
    via((76.0, 52.56), "+5V")
    seg("+5V", [(76.0, 52.56), (76.0, 64.2), (74.4, 64.0)], 0.5, pcbnew.B_Cu)
    # SEPIC_CP tail: B.Cu east at y60, north, via-in-pad at D4.2
    seg("SEPIC_CP", [(69.1, 60.0), (78.15, 60.0), (78.15, 62.6)], 0.5,
        pcbnew.B_Cu)
    via((78.15, 62.6), "SEPIC_CP")
    # USB-C escape (manual, inter-row channel by78.12 width 0.2):
    seg("USB_VBUS", [P("J2", "A4"), (5.85, 76.2)], 0.2)
    seg("USB_VBUS", [P("J2", "B9"), (5.85, 76.2)], 0.2)
    seg("USB_VBUS", [P("J2", "A9"), (10.1, 76.2)], 0.2)
    seg("USB_VBUS", [P("J2", "B4"), (10.1, 76.2)], 0.2)
    seg("USB_VBUS", [(2, 76.2), (10.1, 76.2)], 0.2)
    seg("USB_VBUS", [(2, 76.2), (2, 62)], 0.8)
    seg("USB_DP", [P("J2", "A6"), (7.55, 74)], 0.3, pcbnew.B_Cu)
    seg("USB_DP", [P("J2", "B7"), (7.55, 74)], 0.3, pcbnew.B_Cu)
    via((7.55, 74), "USB_DP")
    seg("USB_DP", [(7.55, 74), (7.55, 72.6), (14.5, 72.6)], 0.3)
    via((14.5, 72.6), "USB_DP")
    seg("USB_DP", [(14.5, 72.6), (14.5, 71.05)], 0.3, pcbnew.B_Cu)
    seg("USB_DM", [P("J2", "A7"), (8.4, 67.4), (5.9, 67.4), (5.9, 73.1)], 0.3, pcbnew.B_Cu)
    seg("USB_DM", [P("J2", "B6"), (8.4, 67.4), (5.9, 67.4), (5.9, 73.1)], 0.3, pcbnew.B_Cu)
    via((5.9, 73.1), "USB_DM")
    seg("USB_DM", [(5.9, 73.1), (5.9, 71.7), (19.5, 71.7), P("U5", "3")], 0.3)
    seg("CC1", [P("J2", "A5"), (6.7, 68)], 0.3, pcbnew.B_Cu)
    via((6.7, 68), "CC1")
    seg("CC1", [(6.7, 68), P("R18", "1")], 0.3)
    seg("CC2", [P("J2", "B5"), (9.25, 66.0)], 0.3, pcbnew.B_Cu)
    via((9.25, 66.0), "CC2")
    seg("CC2", [(9.25, 66.0), (9.25, 64.45), (15.45, 64.45), P("R19", "1")], 0.3)
    # Escape stubs: seed a short track outward from every SMD pad of dense
    # ICs (>=6 pads; J2 excluded, manually escaped) so the autorouter
    # cannot seal a pad inside a moat formed by earlier-routed tracks.
    for ref, fp in fps.items():
        if ref == "J2" or len(list(fp.Pads())) < 6:
            continue
        lay = pcbnew.B_Cu if fp.IsFlipped() else pcbnew.F_Cu
        rot = int(fp.GetOrientationDegrees()) % 180 == 90
        cpos = fp.GetPosition()
        cx0, cy0 = ToMM(cpos.x) - 10.0, 90.0 - ToMM(cpos.y)
        for pad in fp.Pads():
            if ToMM(pad.GetDrillSize().x) > 0:
                continue  # SMD pads only
            nn = pad.GetNetname()
            if not nn or nn in ("NC", "GND"):
                continue
            pos = pad.GetPosition()
            bx, by = ToMM(pos.x) - 10.0, 90.0 - ToMM(pos.y)
            dx, dy = bx - cx0, by - cy0
            if max(abs(dx), abs(dy)) < 0.5:
                continue  # central exposed pad; connected separately
            sx = ToMM(pad.GetSize().x)
            sy = ToMM(pad.GetSize().y)
            if rot:
                sx, sy = sy, sx
            if abs(dx) >= abs(dy):
                tip = (bx + (1 if dx > 0 else -1) * (sx / 2 + 0.7), by)
            else:
                tip = (bx, by + (1 if dy > 0 else -1) * (sy / 2 + 0.7))
            seg(nn, [(bx, by), tip], 0.25, lay)

    # ---- grid autorouter -------------------------------------------------
    import heapq as _hq
    GW, GH, CELL = 440, 320, 0.25
    CLASSES = [0.3, 0.5, 0.8, 2.0]
    def wclass(w):
        return min(CLASSES, key=lambda c: abs(c - w))
    def cell_of(bx, by):
        return (min(GW - 1, max(0, int(round((bx - 0.25) / CELL)))),
                min(GH - 1, max(0, int(round((by - 0.25) / CELL)))))
    def centre_of(cx, cy):
        return (0.25 + cx * CELL, 0.25 + cy * CELL)
    # pad rects per net (NC pads collected separately as sentinel net 254
    # so tracks never cross their copper)
    net_pads = {}
    nc_pads = []
    for ref, fp in fps.items():
        for pad in fp.Pads():
            nn = pad.GetNetname()
            pos = pad.GetPosition()
            bx, by = ToMM(pos.x) - 10.0, 90.0 - ToMM(pos.y)
            sx, sy = ToMM(pad.GetSize().x), ToMM(pad.GetSize().y)
            if int(fp.GetOrientationDegrees()) % 180 == 90:
                sx, sy = sy, sx
            tht = ToMM(pad.GetDrillSize().x) > 0
            if not nn:
                nc_pads.append((bx, by, sx, sy, tht))
                continue
            net_pads.setdefault(nn, []).append((bx, by, sx, sy, tht))
    net_index = {n: i + 1 for i, n in enumerate(sorted(net_pads))}
    net_pads["\x00NC"] = nc_pads
    net_index["\x00NC"] = 254
    # per-class pad-owner grids (inflated rects stamped with net index)
    pad_owner = {(c, l): bytearray(GW * GH) for c in CLASSES for l in (0, 1)}
    # hard pad rects (clearance inflation only, no escape apron) for the
    # relaxed autoroute fallback
    pad_hard = {(c, l): bytearray(GW * GH) for c in CLASSES for l in (0, 1)}
    # Tiered stamping: pad rects for all nets first, then growing
    # inflations, so the nearest pad wins its inner ring. Prevents dense
    # neighbours (e.g. HTSSOP 0.65mm pitch) from enclosing a pad escape.
    _tier_order = ["\x00NC"] + [n for n in net_pads if n != "\x00NC"]
    for tier in (0.0, 0.125, 0.25, 0.5, 0.75, 1.0, 1.25, None):
        for nn in _tier_order:
            plist = net_pads[nn]
            ni = net_index[nn]
            for c in CLASSES:
                # +0.5mm escape apron beyond the clearance ring so a pad's
                # own net can always walk its ring and exit between tracks
                infl_full = 0.75 + c / 2
                infl = infl_full if tier is None else min(tier, infl_full)
                for (bx, by, sx, sy, tht) in plist:
                    for l in ((0, 1) if tht else (0,)):
                        g = pad_owner[(c, l)]
                        x0 = max(0, int((bx - sx / 2 - infl - 0.25) / CELL))
                        x1 = min(GW - 1, int((bx + sx / 2 + infl - 0.25) / CELL) + 1)
                        y0 = max(0, int((by - sy / 2 - infl - 0.25) / CELL))
                        y1 = min(GH - 1, int((by + sy / 2 + infl - 0.25) / CELL) + 1)
                        for yy in range(y0, y1 + 1):
                            if abs(0.25 + yy * CELL - by) > sy / 2 + infl + 1e-6:
                                continue
                            base = yy * GW
                            for xx in range(x0, x1 + 1):
                                if abs(0.25 + xx * CELL - bx) > sx / 2 + infl + 1e-6:
                                    continue
                                if g[base + xx] == 0:
                                    g[base + xx] = ni
                        gh = pad_hard[(c, l)]
                        infl_h = min(infl, 0.25 + c / 2)
                        hx0 = max(0, int((bx - sx / 2 - infl_h - 0.25) / CELL))
                        hx1 = min(GW - 1, int((bx + sx / 2 + infl_h - 0.25) / CELL) + 1)
                        hy0 = max(0, int((by - sy / 2 - infl_h - 0.25) / CELL))
                        hy1 = min(GH - 1, int((by + sy / 2 + infl_h - 0.25) / CELL) + 1)
                        for yy in range(hy0, hy1 + 1):
                            if abs(0.25 + yy * CELL - by) > sy / 2 + infl_h + 1e-6:
                                continue
                            base = yy * GW
                            for xx in range(hx0, hx1 + 1):
                                if abs(0.25 + xx * CELL - bx) > sx / 2 + infl_h + 1e-6:
                                    continue
                                if gh[base + xx] == 0:
                                    gh[base + xx] = ni
    # Ownership-blind hard rects (centre within any pad rect inflated by
    # clearance+halfwidth) + exact tier-0 rect ownership. Prevents wide
    # tracks escaping a pad from clipping the neighbouring pad.
    hard_any = {(c, l): bytearray(GW * GH) for c in CLASSES for l in (0, 1)}
    rect0 = {(c, l): bytearray(GW * GH) for c in CLASSES for l in (0, 1)}
    for nn, plist in net_pads.items():
        ni = net_index[nn]
        for c in CLASSES:
            infl_h = 0.25 + c / 2
            for (bx, by, sx, sy, tht) in plist:
                for l in ((0, 1) if tht else (0,)):
                    g = hard_any[(c, l)]
                    x0 = max(0, int((bx - sx / 2 - infl_h - 0.25) / CELL))
                    x1 = min(GW - 1, int((bx + sx / 2 + infl_h - 0.25) / CELL) + 1)
                    y0 = max(0, int((by - sy / 2 - infl_h - 0.25) / CELL))
                    y1 = min(GH - 1, int((by + sy / 2 + infl_h - 0.25) / CELL) + 1)
                    for yy in range(y0, y1 + 1):
                        if abs(0.25 + yy * CELL - by) > sy / 2 + infl_h + 1e-6:
                            continue
                        base = yy * GW
                        for xx in range(x0, x1 + 1):
                            if abs(0.25 + xx * CELL - bx) > sx / 2 + infl_h + 1e-6:
                                continue
                            g[base + xx] = 1
                    g0 = rect0[(c, l)]
                    rx0 = max(0, int((bx - sx / 2 - 0.25) / CELL))
                    rx1 = min(GW - 1, int((bx + sx / 2 - 0.25) / CELL) + 1)
                    ry0 = max(0, int((by - sy / 2 - 0.25) / CELL))
                    ry1 = min(GH - 1, int((by + sy / 2 - 0.25) / CELL) + 1)
                    for yy in range(ry0, ry1 + 1):
                        if abs(0.25 + yy * CELL - by) > sy / 2 + 1e-6:
                            continue
                        base = yy * GW
                        for xx in range(rx0, rx1 + 1):
                            if abs(0.25 + xx * CELL - bx) > sx / 2 + 1e-6:
                                continue
                            if g0[base + xx] == 0:
                                g0[base + xx] = ni
    # per-(class,layer) owner grids: 0=free, 255=edge/keepout, else net idx
    blk = {(c, l): bytearray(GW * GH) for c in CLASSES for l in (0, 1)}
    inner_blk = {(c, l): bytearray(GW * GH) for c in CLASSES for l in (0, 1)}  # (r-1) stamps: relaxed-mode hard block
    for c in CLASSES:
        for l in (0, 1):
            g = blk[(c, l)]
            gi = inner_blk[(c, l)]
            for yy in range(GH):
                for xx in range(GW):
                    bx, by = centre_of(xx, yy)
                    if bx < 0.8 or bx > 109.2 or by < 0.8 or by > 79.2:
                        g[yy * GW + xx] = 255
                        gi[yy * GW + xx] = 255
                    elif bx >= 68.5 and by > 76.8:
                        g[yy * GW + xx] = 255
                        gi[yy * GW + xx] = 255
    track_owner = bytearray(GW * GH * 2)

    def stamp_cells(cells, width, net_name, layers, overwrite=False):
        ni = net_index.get(net_name, 0)
        for (cx, cy, li) in cells:
            _ti = (li * GH + cy) * GW + cx
            if overwrite or track_owner[_ti] == 0:
                track_owner[_ti] = ni
            for c in CLASSES:
                r = int((width / 2 + c / 2 + 0.25) / CELL + 0.5)
                for l in layers:
                    g = blk[(c, l)]
                    for yy in range(max(0, cy - r), min(GH, cy + r + 1)):
                        base = yy * GW
                        for xx in range(max(0, cx - r), min(GW, cx + r + 1)):
                            if g[base + xx] != 255 and (overwrite or g[base + xx] == 0):
                                g[base + xx] = ni
                    gi = inner_blk[(c, l)]
                    ri = r - 1
                    for yy in range(max(0, cy - ri), min(GH, cy + ri + 1)):
                        base = yy * GW
                        for xx in range(max(0, cx - ri), min(GW, cx + ri + 1)):
                            if gi[base + xx] != 255 and (overwrite or gi[base + xx] == 0):
                                gi[base + xx] = ni

    # stamp pre-routed manual tracks/vias (recorded widths)
    for (a, b, nn, lay, wdt) in TRACKS:
        li = 0 if lay == pcbnew.F_Cu else 1
        nseg = max(1, int(max(abs(b[0] - a[0]), abs(b[1] - a[1])) / CELL) + 1)
        cells = []
        for i in range(nseg + 1):
            bx = a[0] + (b[0] - a[0]) * i / nseg
            by = a[1] + (b[1] - a[1]) * i / nseg
            cx, cy = cell_of(bx, by)
            cells.append((cx, cy, li))
        stamp_cells(cells, wdt, nn, (li,))
    for (vx, vy, vn) in VIAS:
        cx, cy = cell_of(vx, vy)
        stamp_cells([(cx, cy, 0), (cx, cy, 1)], 0.8, vn, (0, 1), overwrite=True)

    def astar(start, goal, net_name, width, relaxed=False):
        ni = net_index.get(net_name, 0)
        wc = wclass(width)
        sx, sy = start
        gx, gy = goal
        def passable(cx, cy, li):
            idx = cy * GW + cx
            po = pad_owner[(wc, li)][idx]
            to = track_owner[(li * GH + cy) * GW + cx]
            if to == ni:
                return True  # own track centreline (incl. escape stubs;
                # blk ring stamps of later nets may overwrite the ring)
            if inner_blk[(wc, li)][idx] not in (0, ni):
                return False  # too close to a foreign centreline, even
                # inside own apron (emission would clip that track)
            # Ownership-blind pad guard: emitted track must not clip a
            # foreign pad even inside its own apron (blk may be stale).
            if hard_any[(wc, li)][idx] and rect0[(wc, li)][idx] != ni and \
                    pad_hard[(wc, li)][idx] != ni:
                return False
            if po == ni:
                return True  # own pad + inflation ring always reachable
            # Hard blocks: blk stamps are first-wins, but centreline/pad
            # ownership still wins over blk rings.
            if to != 0:
                return False  # another net's track centreline
            if not relaxed and po != 0:
                return False  # another net's pad/apron
            ow = blk[(wc, li)][idx]
            if ow == 255:
                return False
            if pad_hard[(wc, li)][idx] not in (0, ni):
                return False  # inside another pad's hard rect
            if ow == ni:
                return True  # own track ring
            if relaxed:
                # Last resort: cross stamp rings / pad aprons at high cost,
                # but never another track's centreline or a pad hard-rect.
                if inner_blk[(wc, li)][idx] not in (0, ni):
                    return False  # within (r-1) cells of another centreline
                return pad_hard[(wc, li)][idx] in (0, ni)
            if ow != 0:
                return False
            return po == 0
        def step_cost(cx, cy, li2):
            if not relaxed:
                return 1
            idx = cy * GW + cx
            ow = blk[(wc, li2)][idx]
            if ow != 0 and ow != 255 and ow != ni:
                return 40  # crossing another net's stamp ring
            if pad_owner[(wc, li2)][idx] not in (0, ni):
                return 10  # through another pad's apron (outside hard-rect)
            return 1
        def heur(cx, cy):
            return abs(cx - gx) + abs(cy - gy)
        def _via_clear(cx, cy, li2, niv):
            for ly in (li2, 1 - li2):
                for dy in range(-4, 5):
                    for dx in range(-4, 5):
                        nx, ny = cx + dx, cy + dy
                        if 0 <= nx < GW and 0 <= ny < GH:
                            _to = track_owner[(ly * GH + ny) * GW + nx]
                            if _to != 0 and _to != niv:
                                return False
            return True
        openh = [(heur(sx, sy), 0, sx, sy, 0)]
        came = {}
        gscore = {(sx, sy, 0): 0}
        found = None
        iters = 0
        while openh:
            f, g, cx, cy, li = _hq.heappop(openh)
            if (cx, cy, li) == (gx, gy, 0) or (cx, cy, li) == (gx, gy, 1):
                found = (cx, cy, li)
                break
            iters += 1
            if iters > 3000000:
                break
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = cx + dx, cy + dy
                if not (0 <= nx < GW and 0 <= ny < GH):
                    continue
                if not passable(nx, ny, li):
                    continue
                ng = g + step_cost(nx, ny, li)
                key = (nx, ny, li)
                if ng < gscore.get(key, 1 << 30):
                    gscore[key] = ng
                    came[key] = (cx, cy, li)
                    _hq.heappush(openh, (ng + heur(nx, ny), ng, nx, ny, li))
            # via to other layer, cost 6
            oli = 1 - li
            if passable(cx, cy, oli) and \
                    blk[(0.8, oli)][cy * GW + cx] in (0, ni) and \
                    _via_clear(cx, cy, oli, ni):
                ng = g + 6
                key = (cx, cy, oli)
                if ng < gscore.get(key, 1 << 30):
                    gscore[key] = ng
                    came[key] = (cx, cy, li)
                    _hq.heappush(openh, (ng + heur(cx, cy), ng, cx, cy, oli))
        if found is None:
            print(f"ASTAR FAIL {net_name} start={start} goal={goal} iters={iters} relaxed={relaxed}")
            if relaxed:
                return None
            for label, (ccx, ccy) in (("START", start), ("GOAL", goal)):
                for li in (0, 1):
                    print(f"  {label} layer{li} "
                          f"(o=ownpad .=free P=otherpad B=othertrack "
                          f"t=owntrack E=edge):")
                    for yy in range(ccy + 10, ccy - 11, -1):
                        row = ""
                        for xx in range(ccx - 12, ccx + 13):
                            if not (0 <= xx < GW and 0 <= yy < GH):
                                row += "?"
                                continue
                            idx = yy * GW + xx
                            po = pad_owner[(wc, li)][idx]
                            ow = blk[(wc, li)][idx]
                            if (xx, yy) == (ccx, ccy):
                                row += "@"
                            elif po == ni:
                                row += "o"
                            elif ow == 255:
                                row += "E"
                            elif ow == ni or \
                                    track_owner[(li * GH + yy) * GW + xx] == ni:
                                row += "t"
                            elif ow != 0:
                                row += "B"
                            elif po != 0:
                                row += "P"
                            else:
                                row += "."
                        print("   " + row)
            return None
        path = [found]
        while path[-1] != (sx, sy, 0):
            path.append(came[path[-1]])
        path.reverse()
        return path

    def route_net(net_name, width):
        pads = net_pads.get(net_name, [])
        if len(pads) < 2:
            return
        pts = [(p[0], p[1]) for p in pads]
        pad_tht = {(p[0], p[1]): p[4] for p in pads}
        wc_rt = wclass(width)
        ni0 = net_index.get(net_name, 0)
        seeded, rest = [], []
        for (bx, by, sx, sy, tht) in pads:
            hit = False
            x0 = max(0, int((bx - sx / 2 - 0.25) / CELL))
            x1 = min(GW - 1, int((bx + sx / 2 - 0.25) / CELL) + 1)
            y0 = max(0, int((by - sy / 2 - 0.25) / CELL))
            y1 = min(GH - 1, int((by + sy / 2 - 0.25) / CELL) + 1)
            for yy in range(y0, y1 + 1):
                for xx in range(x0, x1 + 1):
                    if track_owner[yy * GW + xx] == ni0 or \
                            track_owner[GH * GW + yy * GW + xx] == ni0:
                        hit = True
                        break
                if hit:
                    break
            (seeded if hit else rest).append((bx, by))
        comp_sets = [[pt] for pt in pts]
        if seeded:
            rest = [pt for pt in pts if pt not in seeded]
            if len(seeded) >= 2:
                # Seeded pads may sit in several disjoint manual/stub
                # components; only the largest counts as connected.
                own = set()
                for yy in range(GH):
                    b0 = yy * GW
                    b1 = GH * GW + b0
                    for xx in range(GW):
                        if track_owner[b0 + xx] == ni0 or \
                                track_owner[b1 + xx] == ni0:
                            own.add((xx, yy))
                # Dilate by 1 cell: stamp first-wins can eat single cells
                # at crossings with earlier nets, breaking 4/8-connectivity
                # of a physically continuous manual track.
                dil = set(own)
                for (ox, oy) in own:
                    for ddx in (-1, 0, 1):
                        for ddy in (-1, 0, 1):
                            dil.add((ox + ddx, oy + ddy))
                own = dil
                comp = {}
                pad_comp = {}
                cid = 0
                for (pbx, pby, psx, psy, _pt) in pads:
                    if (pbx, pby) not in seeded:
                        continue
                    x0 = max(0, int((pbx - psx / 2 - 0.25) / CELL))
                    x1 = min(GW - 1, int((pbx + psx / 2 - 0.25) / CELL) + 1)
                    y0 = max(0, int((pby - psy / 2 - 0.25) / CELL))
                    y1 = min(GH - 1, int((pby + psy / 2 - 0.25) / CELL) + 1)
                    found = None
                    for yy in range(y0, y1 + 1):
                        for xx in range(x0, x1 + 1):
                            if (xx, yy) in own:
                                found = (xx, yy)
                                break
                        if found:
                            break
                    if found is None:
                        continue
                    if found not in comp:
                        stack = [found]
                        comp[found] = cid
                        while stack:
                            ccx, ccy = stack.pop()
                            for ddx, ddy in ((1, 0), (-1, 0), (0, 1), (0, -1),
                                             (1, 1), (1, -1), (-1, 1), (-1, -1)):
                                nb = (ccx + ddx, ccy + ddy)
                                if nb in own and nb not in comp:
                                    comp[nb] = cid
                                    stack.append(nb)
                        cid += 1
                    pad_comp[(pbx, pby)] = comp[found]
                if pad_comp:
                    by_cid = {}
                    for pt, c in pad_comp.items():
                        by_cid.setdefault(c, []).append(pt)
                    comp_sets = list(by_cid.values())
                    assigned = {pt for sset in comp_sets for pt in sset}
                    for pt in pts:
                        if pt not in assigned:
                            comp_sets.append([pt])
        while len(comp_sets) > 1:
            # nearest pair across different pre-connected sets
            best = None
            for si in range(len(comp_sets)):
                for sj in range(si + 1, len(comp_sets)):
                    for c in comp_sets[si]:
                        for r in comp_sets[sj]:
                            d = abs(c[0] - r[0]) + abs(c[1] - r[1])
                            if best is None or d < best[0]:
                                best = (d, si, sj, c, r)
            _, si, sj, a_pt, b_pt = best
            sc = cell_of(*a_pt)
            gc = cell_of(*b_pt)
            path = astar(sc, gc, net_name, width)
            if path is None:
                print(f"RELAXED retry {net_name} {a_pt} -> {b_pt}")
                path = astar(sc, gc, net_name, width, relaxed=True)
            if path is None:
                raise SystemExit(f"autoroute failed: {net_name} "
                                 f"{a_pt} -> {b_pt}")
            # emit segments (compress collinear runs per layer)
            runs = []
            cur = [path[0]]
            for cell in path[1:]:
                if cell[2] != cur[-1][2]:
                    runs.append(cur)
                    cur = [cell]
                elif len(cur) >= 2 and (cell[0] - cur[-1][0],
                                        cell[1] - cur[-1][1]) != \
                        (cur[-1][0] - cur[-2][0], cur[-1][1] - cur[-2][1]):
                    runs.append(cur)
                    cur = [cur[-1], cell]
                else:
                    cur.append(cell)
            runs.append(cur)
            cells_all = []
            for run in runs:
                li = run[0][2]
                lay = pcbnew.F_Cu if li == 0 else pcbnew.B_Cu
                wp = [centre_of(run[0][0], run[0][1])]
                for cell in run[1:]:
                    wp.append(centre_of(cell[0], cell[1]))
                    cells_all.append((cell[0], cell[1], li))
                for _i in range(len(run) - 1):
                    _wseg = width
                    if width > 0.5 and \
                            pad_owner[(wc_rt, li)][run[_i][1] * GW + run[_i][0]] == ni0 and \
                            pad_owner[(wc_rt, li)][run[_i + 1][1] * GW + run[_i + 1][0]] == ni0:
                        _wseg = 0.5  # taper in own apron (neighbour pitch)
                    add_track(wp[_i], wp[_i + 1], net_name, _wseg, lay)
            # stubs pad-centre <-> first/last cell; SMD pads need an F.Cu
            # final approach (via at the cell if the path ends on B.Cu)
            for pad_pt, cell in ((a_pt, path[0]), (b_pt, path[-1])):
                cp = centre_of(cell[0], cell[1])
                tht = pad_tht.get(pad_pt, False)
                if cell[2] == 1 and not tht:
                    via(cp, net_name)
                    cells_all.append((cell[0], cell[1], 0))
                    cells_all.append((cell[0], cell[1], 1))
                lay = pcbnew.B_Cu if (cell[2] == 1 and tht) else pcbnew.F_Cu
                if abs(cp[0] - pad_pt[0]) > 0.01 or abs(cp[1] - pad_pt[1]) > 0.01:
                    _wstub = width
                    if width > 0.5 and pad_owner[(wc_rt, cell[2])][cell[1] * GW + cell[0]] == ni0:
                        _wstub = 0.5
                    add_track(pad_pt, cp, net_name, _wstub, lay)
            # vias at layer changes
            for c0, c1 in zip(path, path[1:]):
                if c0[2] != c1[2]:
                    via(centre_of(c0[0], c0[1]), net_name)
                    cells_all.append((c0[0], c0[1], 0))
                    cells_all.append((c0[0], c0[1], 1))
            stamp_cells(cells_all, width, net_name, (0, 1))
            comp_sets[si] = comp_sets[si] + comp_sets[sj]
            del comp_sets[sj]

    for nn, w in [("VIN_P", 0.5), ("VIN_RAW", 0.8), ("VBUS_IN", 0.8),
                  ("USB_VBUS", 0.8), ("+5V", 0.8), ("+3V3", 0.5),
                  ("SEPIC_SW", 0.8), ("SEPIC_CP", 0.5), ("TPS_PH", 0.5)]:
        route_net(nn, w)
    for nn in sorted(net_pads):
        if nn in ("GND", "VIN_RAW", "VIN_P", "VBUS_IN", "USB_VBUS", "+5V",
                  "+3V3", "SEPIC_SW", "SEPIC_CP", "TPS_PH", "K1_COM",
                  "K1_NO", "K1_NC", "\x00NC"):
            continue
        route_net(nn, 0.3)

    gnd_vias()

    # ---- GND pour B.Cu
    zone = pcbnew.ZONE(board)
    zone.SetLayer(pcbnew.B_Cu)
    zone.SetNetCode(net("GND").GetNetCode())
    zone.SetNet(net("GND"))
    zone.SetMinThickness(FromMM(0.25))
    outline = pcbnew.SHAPE_POLY_SET()
    outline.NewOutline()
    for x, y in ((X0 + 1.0, Y0 + 1.0), (X1 - 1.0, Y0 + 1.0),
                 (X1 - 1.0, Y1 - 1.0), (X0 + 1.0, Y1 - 1.0)):
        outline.Append(V(x, y))
    zone.SetOutline(outline)
    board.Add(zone)
    if not pcbnew.ZONE_FILLER(board).Fill([zone]):
        raise SystemExit("GND zone fill failed")

    # ---- silkscreen
    def silk_text(text, bx, by, size=1.4):
        t = pcbnew.PCB_TEXT(board)
        t.SetText(text)
        t.SetPosition(V(*BK(bx, by)))
        t.SetTextSize(V(size, size))
        t.SetLayer(pcbnew.F_SilkS)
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

    silk_text("thread-2relay-2input T02 tracer", 40, 76, 1.8)
    silk_text("VIN 5-24V", 13, 13.2, 1.1)
    silk_text("230V MAINS", 94, 14.2, 1.5)
    silk_text("COM", 87, 13.2, 1.1)
    silk_text("NO", 94.08, 13.2, 1.1)
    silk_text("NC", 99.16, 13.2, 1.1)
    silk_text("CH1", 87, 33.5, 1.4)
    silk_text("ANT KEEP-OUT", 79, 78.6, 1.2)
    silk_rect(57, 2, 79, 34)
    silk_text("CH2 T03", 68, 18, 1.4)
    silk_rect(27, 14, 44, 37)
    silk_text("FIELD T04", 35.5, 25, 1.2)

    out = os.path.join(HERE, "thread-2relay-2input.kicad_pcb")
    board.Save(out)
    print(f"saved {out}")


if __name__ == "__main__":
    main()
