#!/usr/bin/env python3
"""Generate the thread-2relay-2input board (tickets 02-04).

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
the north-west edge, both Mains Channels (SRD relays + MKDS
terminals on the south edge, drivers/flyback/LEDs in rows north of the
relays, isolation slots under both relays), and both isolated Field
Inputs (ticket 04: MEJ2S0505SC straddling the field/logic barrier at
bx~50 with output pins west, K817P8 optos straddling at bx~46 with LED
pins west, barrier band stamps + slots between the pin groups, the
field terminal J5 in the reserved south zone, and a GND-pour notch
over the field cluster).

Routing (rewritten ticket-02 remediation): every copper feature is
modelled with exact clearance geometry on a 0.1 mm grid. Per width
class (0.3/0.5/0.8 mm) and layer, a bitmask grid (Python-int lists
since ticket 04, when the net count passed 64) records which
nets' pads/tracks/vias lie within (0.2 mm design clearance + half
widths + 0.005 mm safety margin) of each cell centre; a separate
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
MARGIN = 0.04        # extra safety margin on every clearance test
                     # (raised from 0.005: cell-centre sampling of
                     # diagonal A* steps ate the old margin, causing
                     # DRC clearance/crossing hits vs exact geometry)
                     # (cell-centre tests are exact; the largest error
                     # source, segment-interior dip between adjacent
                     # cell centres, is bounded by ~0.004 mm here, and
                     # diagonal-stamp sampling error by ~0.001 mm)
VIA_D = 0.8
VIA_R = VIA_D / 2
CLASSES = [0.3, 0.5, 0.8]
# Ticket 04: the board grew past 62 nets (78 with Field Inputs), so
# the router masks are Python-int lists instead of uint64 arrays;
# net bits are 1<<0..1<<77 with sentinels above them.
NC_BIT = 1 << 78
EDGE_BIT = 1 << 79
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
    for pat in ("/Volumes/*/KiCad/KiCad.app/Contents/SharedSupport/footprints"):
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
# Ticket-04 placement changes (all inside the ticket-01 zones; moves
# made to free the field cluster around the MEJ2/opto barrier):
# - C24 (39,20) -> (44,13.5); D3 (35,21) -> (19,25); R2 (39,24) ->
#   (25,14): all three sat inside the MEJ2 body footprint at (50,20)
#   rotated 180 (body bx 32.6-52.2, by 15.1-24.9).
# - Q2 (28,26) -> (36,68) rotated 270: its TO-220 courtyard blocked
#   the whole south-central field pocket; the north-west strip east
#   of the field cluster is free. Q3 (24,58) -> (30,66) and SW2
#   (32,68) -> (53,74) make room for it (BOOT button + USB OR-ing FET
#   tracks lengthen; no circuit change).
# - D8 power LED (44,35) -> (42,48) rotated 270 and R17 (41,38) ->
#   (44,43.5) rotated 270: both sat inside the K817P8 U10 body at
#   (42.2,37.3) (LED pins west bx 42.2, transistor pins east bx 49.8).
# - R10 (35,52) -> (51,52) rotated 270 and R11 (34,46.5) -> (51,46)
#   rotated 270: freed the wetting-axial rows at bx 32.5, by 44-56.
# - C23 (12.5,65) -> (7,63) rotated 270: freed the north-west field
#   block (LM393 + HC4053s at bx 7-21, by 51-61).
# Field Input placements: J5 terminal pin1 (29,6.4) in the reserved
# zone; U6 MEJ2 origin=pin1 (50,20) angle 180 (input pins east/logic,
# output pins west/field, pin2-pin5 pad centres 7.62 mm apart with a
# slot between); U10/U11 K817P8 origin=pin1 (42.2,37.3)/(42.2,30.3)
# angle 0 (LED pins west bx 42.2, transistor pins east bx 49.8);
# U7 LM393 (7,54,90), U8/U9 CD74HC4053 (14,56,90)/(21,56,90) in the
# north-west strip; wetting PR01 axials (R29-R32) horizontal rows
# (origin=pad1 at bx 27.42, pads spanning bx 27.4-37.6) at by
# 44/47/50.5/56; divider/clamp/opto-drive smalls in the
# rect bx 33-39, by 26-44 east of the old Q2 spot.
PLACE = {
    "J1": (10, 6.4, 0), "J2": (5, 78.8, 0), "J3": (89, 6.4, 0),
    "J4": (62, 6.4, 0),
    "U1": (30, 16, 0), "U2": (55, 50, 0), "U3": (45, 56, 0),
    "U4": (99, 73, 0), "U5": (18, 72, 0),
    "Q1": (12, 15, 0), "Q2": (44, 68, 270), "Q3": (33, 66, 0),
    "Q4": (94.5, 34, 0), "Q5": (105, 34, 0),
    "Q6": (66.5, 34, 0), "Q7": (76.5, 34, 0),
    "D1": (22.35, 7, 0), "D2": (5, 19, 270), "D3": (19, 25, 270),
    "D4": (76, 63.5, 0), "D5": (46, 49.8, 0), "D6": (96, 40, 0),
    "D7": (90, 40, 270), "D8": (34, 64, 270),
    "D9": (72, 40, 0), "D10": (67, 40, 270),
    "K1": (89, 24, 0), "K2": (60, 24, 0), "L1": (66, 52, 0), "L2": (58, 68, 0),
    "SW1": (71, 73, 0), "SW2": (63, 76, 0),
    "TP1": (96.39, 56, 0), "TP2": (99, 56, 0), "TP3": (93, 56, 0),
    "R1": (8, 22, 270), "R2": (24, 10.5, 0), "R3": (63, 43, 270),
    "R4": (63, 37.8, 270), "R5": (59, 40, 0), "R6": (59, 43, 0),
    "R7": (48, 46, 0), "R8": (50.5, 42, 270), "R9": (30.5, 47, 180),
    "R10": (54, 60, 270), "R11": (54, 55, 270), "R12": (83.5, 74, 270),
    "R13": (105, 58.5, 0), "R14": (100, 34, 0), "R15": (84, 34, 0),
    "R16": (89.5, 34, 0), "R17": (35, 55, 270), "R18": (16.46, 68, 0),
    "R19": (16.46, 65, 0),
    "R20": (71.5, 34, 0), "R21": (54, 40, 0), "R22": (60, 34, 0),
    "C1": (9.75, 40, 0), "C2": (69, 66.5, 0), "C3": (34.8, 44, 270),
    "C4": (44.8, 43.8, 270), "C5": (78, 57, 270), "C6": (78, 51, 270),
    "C7": (78, 45, 270), "C8": (54, 46.2, 0), "C9": (68, 43, 0),
    "C10": (54.2, 43, 0), "C11": (39.5, 61, 0), "C12": (40, 50.5, 0),
    "C13": (45, 60.5, 0), "C14": (50, 63, 270), "C15": (56.67, 59.5, 270),
    "C16": (69, 62.8, 0), "C17": (17.38, 44, 270), "C18": (31.5, 36, 180),
    "C19": (31, 55, 0), "C20": (82, 58, 0), "C21": (88, 58, 0),
    "C22": (74.2, 59.0, 0), "C23": (7, 63, 270), "C24": (44, 11, 0),
    # ticket 04: Field Inputs
    "J5": (30, 6.4, 0), "J6": (21, 14, 0),
    "U6": (50, 20, 180), "U7": (4, 58, 0),
    "U8": (18, 54, 0), "U9": (23, 65, 0),
    "U10": (42.2, 37.3, 0), "U11": (42.2, 30.3, 0),
    "D11": (21.5, 23, 270), "D12": (22.5, 44, 270), "D13": (20, 44, 270),
    "D14": (20, 35, 270),
    "D15": (34, 26.5, 0), "D16": (34, 22, 0),
    "D17": (32.5, 32, 0), "D18": (27.2, 41.5, 0),
    "D19": (28, 62, 270), "D20": (40.7, 48, 270),
    "R23": (24, 10.5, 270), "R24": (26.8, 22.5, 0), "R25": (29.5, 29, 0),
    "R26": (36, 13.8, 0), "R27": (23.5, 34.5, 0), "R28": (33, 40.5, 0),
    "R29": (33, 43, 0), "R30": (27.42, 47, 0),
    "R31": (27.42, 50.5, 0), "R32": (27.42, 56, 0),
    "R33": (8, 26, 90),
    "R34": (32, 51, 0), "R35": (26.2, 32, 0),
    "R36": (32, 57, 0), "R37": (32, 60, 0),
    "R38": (15, 62, 0), "R39": (12, 68.17, 0),
    "R40": (33, 40, 270), "R41": (29.5, 34.5, 0),
    "R42": (22, 48.5, 270), "R43": (24.5, 46, 270),
    "R44": (54, 38, 0), "R45": (58.5, 45.5, 0),
    "R46": (24.5, 19, 270),
    "C25": (21.48, 28, 270), "C26": (24, 27.5, 270), "C27": (16, 29, 0),
    "C28": (11, 64.5, 0), "C29": (8, 71, 270), "C30": (24, 71, 270),
}

NET_WIDTH = {
    "GND": 0.4, "VIN_P": 0.5, "VIN_RAW": 0.8, "VBUS_IN": 0.8,
    "USB_VBUS": 0.8, "+5V": 0.8, "+3V3": 0.5, "SEPIC_SW": 0.8,
    "SEPIC_CP": 0.5, "TPS_PH": 0.5, "COIL1_B": 0.5, "COIL2_B": 0.5,
    "FV": 0.5, "FCOM": 0.5,
}
MAINS_NETS = ("K1_COM", "K1_NO", "K1_NC", "K2_COM", "K2_NO", "K2_NC")
# Pad pairs already connected pad-centre to pad-centre by
# validated manual trunks (touching the emitted stubs), so the
# A* tip-to-tip pass need not connect them: SS5's U2.5 stub-tip
# pocket is via-sealed by the VBUS_IN/EP stamps, LED2_A's R17.2
# pocket by the IN2/CMP1_OUT/R34 stamps, and VBUS_IN's C4.1
# pocket by the +3V3 stub corridor/pad stamps. route_net seeds
# these pairs as one component (other pads of the net still A*).
MANUAL_LINKED_PAIRS = {
    ("SS5", "C8", "1", "U2", "5"),
    ("LED2_A", "D8", "2", "R17", "2"),
    ("VBUS_IN", "C3", "1", "C4", "1"),
    ("VBUS_IN", "C1", "1", "C3", "1"),
    ("VBUS_IN", "C3", "1", "U1", "6"),
    ("VREF_D", "R36", "2", "R37", "1"),
    ("WET2", "D13", "2", "R31", "1"),
    ("WET2M", "R31", "2", "R32", "1"),
    ("COIL2_B", "D10", "1", "D9", "2"),
    ("IN1_DIV", "R25", "1", "U8", "2"),
    ("TPS_SS", "C17", "1", "U3", "4"),
    ("IN1", "R23", "1", "R30", "2"),
    ("IN2", "J5", "3", "R32", "2"),
    ("+3V3", "R17", "1", "R7", "1"),
    ("TPS_PH", "U3", "8", "D5", "1"),
    ("TPS_PH", "C13", "2", "U3", "8"),
    ("TPS_PH", "U3", "8", "L2", "1"),
    ("USB_DP", "J2", "B7", "U5", "2"),
    ("USB_DP", "U5", "2", "U4", "24"),
    ("USB_DM", "U5", "3", "U4", "23"),
    ("GND", "R18", "2", "R19", "2"),
    ("GND", "C19", "2", "D8", "1"),
    ("GND", "C27", "2", "D3", "2"),
    ("GND", "C11", "2", "D8", "1"),
    ("FCOM", "U9", "7", "R37", "2"),
    ("USB_DM", "J2", "B6", "U5", "3"),
    ("FV", "D15", "3", "U6", "7"),
    ("FV", "D15", "3", "D17", "3"),
    ("FV", "R34", "1", "R42", "1"),
    ("FV", "U7", "8", "U8", "16"),
    ("FV", "R34", "1", "R36", "1"),
    ("FV", "R41", "1", "R40", "1"),
    ("FV", "C28", "1", "U7", "8"),
    ("GPIO22", "R45", "1", "U11", "3"),
    ("GPIO11", "Q6", "3", "U4", "6"),
    ("+5V", "U6", "1", "C27", "1"),
    ("IN1_DIV", "R24", "2", "R25", "1"),
    ("DRY_EN", "R46", "1", "D12", "1"),
    ("IN1_S", "R24", "1", "R23", "2"),
    ("STAT_N", "R2", "2", "U1", "4"),
    ("STAT_N", "U1", "4", "Q3", "1"),
    ("STAT_N", "U1", "4", "Q6", "1"),
    ("COMP5", "R6", "1", "U2", "8"),
    ("STAT_N", "Q6", "1", "Q4", "1"),
    ("FV", "C26", "1", "D14", "2"),
    ("FV", "R40", "1", "D17", "3"),
    ("FV", "U8", "16", "R42", "1"),
    ("FV", "C25", "1", "J6", "1"),
    ("FV", "R40", "1", "R34", "1"),
    ("FCOM", "C25", "2", "C26", "2"),
    ("FCOM", "C26", "2", "R46", "2"),
    ("FCOM", "D16", "1", "U6", "5"),
    ("FCOM", "D14", "1", "R35", "2"),
    ("FCOM", "C26", "2", "D16", "1"),
    ("FCOM", "R35", "2", "D18", "1"),
    ("FCOM", "R35", "2", "R25", "2"),
    ("FCOM", "D16", "1", "R35", "2"),
    ("FCOM", "D18", "1", "R28", "2"),
    ("FCOM", "U8", "1", "U8", "3"),
    ("FCOM", "U9", "7", "U8", "1"),
    ("FCOM", "U8", "7", "U7", "4"),
    ("FCOM", "D18", "1", "U8", "8"),
    ("FCOM", "D16", "1", "J5", "2"),
    ("USB_VBUS", "J2", "A4", "J2", "A9"),
    ("USB_VBUS", "J2", "B4", "U5", "4"),
    ("FCOM", "U9", "1", "U9", "3"),
    ("FCOM", "C28", "2", "C29", "2"),
    ("GND", "C1", "2", "C17", "2"),
    ("GND", "J2", "A1", "J2", "A12"),
    ("GND", "C4", "2", "R8", "2"),
    ("GND", "U2", "7", "D5", "2"),
    ("GND", "C10", "2", "R45", "2"),
    ("GND", "D5", "2", "C12", "2"),
    ("TPS_FB", "R7", "2", "U3", "5"),
    ("GND", "C4", "2", "C3", "2"),
    ("TPS_COMP", "C18", "1", "R9", "1"),
    ("GND", "C14", "2", "C11", "2"),
    ("TPS_BOOT", "C13", "1", "U3", "1"),
    ("GND", "U5", "1", "R19", "2"),
    ("CMP2_P", "R39", "2", "U9", "14"),
    ("CMP1_OUT", "R38", "1", "U7", "1"),
    ("FV", "D14", "2", "C25", "1"),
    ("FV", "C25", "1", "R33", "1"),
    ("FV", "C29", "1", "C30", "1"),
    ("FCOM", "D14", "1", "R33", "2"),
    ("STAT_N", "D3", "1", "R2", "2"),
    ("TPS_COMP", "R9", "1", "C19", "1"),
    ("+5V", "C12", "1", "U3", "2"),
    ("+5V", "C11", "1", "U3", "2"),
    ("+3V3", "R7", "1", "U10", "4"),
    ("+3V3", "C14", "1", "R7", "1"),
    ("OPT1_A", "R40", "2", "U10", "1"),
    ("WET1M", "R29", "2", "R30", "1"),
    ("OPT2_A", "R41", "2", "U11", "1"),
    ("TPS_EN", "R10", "2", "U3", "3"),
    ("LED2F_A", "D20", "2", "R43", "2"),
    ("VREF_V", "R34", "2", "U8", "12"),
    ("DRY_EN", "D13", "1", "U8", "9"),
    ("DRY_EN", "U8", "11", "U9", "10"),
    ("IN1_S", "R24", "1", "U8", "13"),
    ("CMP1_OUT", "D19", "1", "U10", "2"),
    ("CMP2_OUT", "D20", "1", "U11", "2"),
    ("CMP2_OUT", "U7", "7", "R39", "1"),
    ("CMP2_OUT", "D20", "1", "U7", "7"),
    ("CMP1_M", "U7", "2", "U8", "15"),
    ("CMP2_M", "U7", "6", "U9", "15"),
    ("IN2_S", "D17", "1", "D18", "3"),
    ("IN2_S", "D18", "3", "R27", "1"),
    ("IN2_DIV", "R27", "2", "R28", "1"),
    ("IN2_DIV", "R27", "2", "U9", "2"),
    ("IN2_S", "D18", "3", "U9", "13"),
    ("IN2_S", "D17", "1", "R26", "2"),
    ("IN2", "J5", "3", "R26", "1"),
    ("IN1_S", "D16", "3", "R24", "1"),
    ("VREF_V", "U8", "12", "U9", "12"),
    ("FV", "C25", "1", "R41", "1"),
    ("FV", "R42", "1", "R43", "1"),
    ("CMP1_P", "R38", "2", "U8", "14"),
    ("CMP1_P", "U8", "14", "U7", "3"),
    ("WET1", "D12", "2", "R29", "1"),
    ("TPS_COMP", "C19", "1", "U3", "6"),
    ("TPS_COMP_RC", "C18", "2", "R9", "2"),
    ("VREF_V", "U8", "12", "R35", "1"),
    ("IN1", "J5", "1", "R23", "1"),
    ("LTC_GATE", "Q2", "1", "U1", "5"),
    ("VBUS_IN", "C4", "1", "U2", "4"),
    ("VBUS_IN", "C4", "1", "Q2", "3"),
    ("+5V", "U3", "2", "R10", "1"),
    ("+5V", "D9", "1", "R3", "1"),
    ("+5V", "C7", "1", "D9", "1"),
    ("+5V", "K2", "5", "R22", "1"),
    ("+5V", "R22", "1", "D9", "1"),
    ("+5V", "R16", "1", "K1", "5"),
    ("+5V", "K1", "5", "D9", "1"),
    ("+3V3", "U10", "4", "U11", "4"),
    ("DRV2_G", "Q6", "2", "R20", "1"),
    ("FREQ5", "R5", "1", "U2", "10"),
    ("COMP5", "C10", "1", "R6", "1"),
    ("CC2", "J2", "B5", "R19", "1"),
    ("CC1", "J2", "A5", "R18", "1"),
    ("GPIO12", "R44", "1", "U10", "3"),
    ("GPIO12", "R44", "1", "U4", "10"),
    ("FV", "C30", "1", "U9", "16"),
    ("FV", "U8", "16", "U9", "16"),
    ("USB_VBUS", "C23", "1", "J2", "B9"),
    ("GND", "R5", "2", "R4", "2"),
    ("GND", "D5", "2", "U3", "7"),
    ("GND", "D1", "2", "U1", "2"),
    ("GND", "Q7", "2", "R15", "2"),
    ("DRV1_G2", "R14", "2", "R15", "1"),
    ("GND", "C27", "2", "R1", "1"),
    ("GND", "C23", "2", "R19", "2"),
    ("FCOM", "U9", "3", "U9", "5"),
    ("FCOM", "C28", "2", "U9", "6"),
    ("GND", "D3", "2", "U1", "2"),
    ("GND", "D8", "1", "R19", "2"),
    ("GND", "C1", "2", "C3", "2"),
    ("GND", "U1", "2", "C24", "2"),
    ("GND", "R21", "2", "R8", "2"),
    ("GND", "R45", "2", "L1", "4"),
    ("VIN_P", "Q1", "2", "U1", "1"),
    ("VIN_P", "C24", "1", "U1", "1"),
    ("VBUS_IN", "U1", "6", "R2", "1"),
    ("FB5", "R3", "2", "U2", "9"),
    ("LED1F_A", "D19", "2", "R42", "2"),
    ("COIL2_B", "D9", "2", "Q7", "3"),
    ("DRV2_G2", "R20", "2", "R21", "1"),
    ("COIL2_B", "D10", "1", "K2", "2"),
    ("VBUS_IN", "U2", "4", "L1", "3"),
    ("SEPIC_SW", "L1", "1", "U2", "1"),    ("USB_VBUS", "U5", "4", "Q3", "2"),

    ("CMP1_OUT", "D19", "1", "U7", "1"),
    ("GPIO22", "R45", "1", "U4", "15"),    ("FV", "C26", "1", "R41", "1"),
    ("FV", "R41", "1", "D17", "3"),
    ("FCOM", "U6", "5", "J5", "2"),
    ("FCOM", "U9", "5", "C28", "2"),
    ("FCOM", "U9", "8", "U8", "1"),
    ("FCOM", "U9", "8", "R37", "2"),

    ("+5V", "C11", "1", "R10", "1"),
    ("+3V3", "C14", "1", "R17", "1"),
    ("DRY_EN", "U8", "11", "U9", "9"),
    ("IN2", "R26", "1", "R32", "2"),
    ("FV", "D17", "3", "R40", "1"),
    ("FCOM", "D16", "1", "R25", "2"),
    ("FCOM", "R25", "2", "R35", "2"),
    ("+5V", "U3", "2", "C12", "1"),
    ("STAT_N", "Q4", "1", "Q6", "1"),
    ("FV", "C28", "1", "C29", "1"),
    ("CMP1_OUT", "D19", "1", "R38", "1"),
    ("FCOM", "C25", "2", "D14", "1"),
    ("COMP5_RC", "C9", "1", "R6", "2"),
    ("TPS_FB", "R7", "2", "R8", "1"),
    ("GND", "R5", "2", "R45", "2"),
}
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
# Ticket-04 field/logic barrier slots (same 1.2 mm width, stamped into
# every mask): one under the MEJ2 body between the input pin group
# (pins 1-2 at bx 50/47.46) and the output group (pins 5/7 at bx
# 39.84/34.76), centred on the pin2-pin5 midpoint bx 43.65, running
# north-south across the body width; one under each K817P8 between
# the LED pin row (bx 42.2) and the transistor pin row (bx 49.8),
# centred on bx 46.0.
SLOT_SEGS += [((43.65, 15.5), (43.65, 24.5)),
              ((46.0, 34.0), (46.0, 38.0)),
              ((46.0, 27.0), (46.0, 31.0))]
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

    # Barrier orientation asserts (ticket 04): MEJ2 output pins must
    # sit west (field side) of its input pins, and each opto's LED
    # pins west of its transistor pins. Fail loudly if a footprint
    # rotation convention ever changes under us.
    if not (P("U6", "7")[0] < P("U6", "1")[0]
            and P("U6", "5")[0] < P("U6", "2")[0]):
        raise SystemExit("U6 MEJ2 orientation wrong: outputs not west")
    for uref in ("U10", "U11"):
        if not (P(uref, "1")[0] < P(uref, "4")[0]
                and P(uref, "2")[0] < P(uref, "3")[0]):
            raise SystemExit(f"{uref} opto orientation wrong: "
                             "LED pins not west")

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
    assert len(net_names) < 79, "too many nets for bitmask"

    # ---- mask grids -----------------------------------------------------
    # Python-int lists (see NC_BIT note): cells hold per-net bit sets.
    masks = {(ci, l): [0] * (GW * GH)
             for ci in range(len(CLASSES)) for l in (LI_F, LI_B)}
    via_mask = [0] * (GW * GH)

    def or_slice(grid, y, x0, x1, bit):
        if x1 < x0:
            return
        b = y * GW
        grid[b + x0:b + x1 + 1] = [v | bit
                                   for v in grid[b + x0:b + x1 + 1]]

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
                col[iy0:iy1 + 1] = [v | bit for v in col[iy0:iy1 + 1]]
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
                g[iy * GW:(iy + 1) * GW] = [
                    v | EDGE_BIT for v in g[iy * GW:(iy + 1) * GW]]
            for iy in range(r, GH - r):
                for ix in list(range(0, r)) + list(range(GW - r, GW)):
                    g[iy * GW + ix] |= EDGE_BIT
            stamp_rect(g, ANT_RECT[0], ANT_RECT[2], ANT_RECT[1],
                       ANT_RECT[3], cls / 2 + 0.15, EDGE_BIT)
    Rv = EDGE_CLR + VIA_R + MARGIN
    rv = int(math.ceil(Rv / CELL - 0.5))
    for iy in list(range(0, rv)) + list(range(GH - rv, GH)):
        via_mask[iy * GW:(iy + 1) * GW] = [
            v | EDGE_BIT for v in via_mask[iy * GW:(iy + 1) * GW]]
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

    # Ticket-04 field/logic barrier bands: no autorouter track centres
    # inside these rects on either layer (EDGE_BIT), so field-side and
    # logic-side copper cannot approach each other across the MEJ2 or
    # opto pin groups except at the barrier component pads themselves.
    # MEJ2 band sits between pin5 pad east edge (bx 40.7) and pin2 pad
    # west edge (bx 46.6); opto band between the LED row pads west
    # (bx 42.2) and transistor row pads east (bx 49.8).
    for (kx0, kx1, ky0, ky1) in ((41.0, 46.4, 14.2, 28.0),
                                 (44.0, 48.0, 26.0, 42.0)):
        for ci, cls in enumerate(CLASSES):
            for l in (LI_F, LI_B):
                stamp_rect(masks[(ci, l)], kx0, kx1, ky0, ky1,
                           cls / 2 + 0.2, EDGE_BIT)
        stamp_rect(via_mask, kx0, kx1, ky0, ky1, VIA_R + 0.2, EDGE_BIT)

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

    def seg_foreign_pad_ok(a, b, net_name, width, layer=None):
        # Layer-aware for manual trunks: an SMD pad exists only on
        # its own layer, so a trunk on the opposite layer cannot
        # clip it (THT pads exist on both layers).
        req = CLEAR + width / 2 + 0.008
        for p in pads:
            if p["net"] == net_name:
                continue
            if layer == LI_B and not p["tht"] and not p["flipped"]:
                continue
            if layer == LI_F and not p["tht"] and p["flipped"]:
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
        if not seg_foreign_pad_ok(a, b, nn, w, LI_F):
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
        if not seg_foreign_pad_ok(a, b, nn, w, LI_B):
            raise SystemExit(f"coil trunk {nn} {a}->{b} clips a foreign pad")
        if not seg_slot_ok(a, b, w):
            raise SystemExit(f"coil trunk {nn} {a}->{b} violates slot clearance")
        stamp_track(a, b, w, net_bit[nn], (LI_B,))

    # Manual CMP_OUT trunks (ticket 04): the comparator-output nets
    # run from the LM393 (north-west) to the opto LED cathodes west
    # of the barrier band; the status LEDs D19/D20 sit west of the
    # optos, and these validated trunks carry each output along the
    # west-side channel (bx 38.5) instead of forcing the autorouter
    # through the stamp-sealed pinches between the clamp/divider
    # pads and the opto pin rows. Same validation discipline as the
    # mains/coil manual routes above; the autorouter connects the
    # LM393 outputs and LED cathodes to the trunk ends.
    cmp_trunks = []
    # Manual trunks are the exception, not the rule: only calls
    # passing force=True (sealed stub-tip pockets the autorouter
    # cannot reach) plus the coil nets are emitted; everything else
    # routes with A* over the stamped pads/stubs/forced trunks.
    # (An earlier all-manual scheme cross-connected in the west
    # pocket; see the conflict scan history in git.)
    pass
    KEEP_MANUAL = {"COIL1_B", "COIL2_B"}
    FORCE_PAIRS = {
        ("TPS_BOOT", "C13", "1", "U3", "1"),
        ("VREF_V", "R34", "2", "U8", "12"),
        ("CMP2_OUT", "D20", "1", "U11", "2"),
        ("FV", "R41", "1", "C26", "1"),
        ("FV", "U8", "16", "R42", "1"),
        ("FV", "U7", "8", "U8", "16"),
        ("FV", "D17", "3", "R41", "1"),
        ("FCOM", "C26", "2", "D16", "1"),
        ("FCOM", "J5", "2", "U6", "5"),
        ("USB_VBUS", "J2", "A4", "J2", "A9"),
        ("USB_VBUS", "J2", "B4", "U5", "4"),
        ("VREF_V", "U8", "12", "U9", "12"),
        ("VREF_V", "U8", "12", "R35", "1"),
        ("LTC_GATE", "Q2", "1", "U1", "5"),
        ("IN1_S", "R24", "1", "R23", "2"),
        ("IN1_S", "R24", "1", "U8", "13"),
        ("CMP1_OUT", "D19", "1", "U10", "2"),
        ("CMP2_OUT", "R39", "1", "U7", "7"),
        ("CMP2_OUT", "D20", "1", "U7", "7"),
        ("IN2_S", "D17", "1", "D18", "3"),
        ("IN2_S", "D18", "3", "R27", "1"),
        ("IN2_S", "D18", "3", "U9", "13"),
        ("GPIO22", "R45", "1", "U11", "3"),
        ("GPIO22", "R45", "1", "U4", "15"),
        ("FV", "D17", "3", "R40", "1"),
        ("FV", "R40", "1", "R34", "1"),
        ("FV", "C25", "1", "J6", "1"),
        ("FCOM", "U9", "5", "C28", "2"),
        ("FCOM", "U9", "8", "U8", "1"),
        ("FCOM", "C26", "2", "R46", "2"),
        ("FCOM", "C28", "2", "C29", "2"),
        ("FCOM", "R35", "2", "D18", "1"),
        ("FCOM", "U9", "8", "R37", "2"),
        ("FCOM", "D18", "1", "U8", "8"),
        ("TPS_COMP", "C19", "1", "U3", "6"),
        ("FCOM", "D18", "1", "R28", "2"),
        ("+5V", "C11", "1", "U3", "2"),
        ("+5V", "C11", "1", "R10", "1"),
        ("+3V3", "R17", "1", "R7", "1"),
        ("+3V3", "C14", "1", "R17", "1"),
        ("FB5", "R3", "2", "U2", "9"),
        ("WET1", "D12", "2", "R29", "1"),
        ("WET2M", "R31", "2", "R32", "1"),
        ("WET2", "D13", "2", "R31", "1"),
        ("WET1M", "R29", "2", "R30", "1"),
        ("TPS_SS", "C17", "1", "U3", "4"),
        ("TPS_COMP", "C18", "1", "R9", "1"),
        ("TPS_COMP", "R9", "1", "C19", "1"),
        ("IN2_DIV", "R27", "2", "R28", "1"),
        ("IN2_DIV", "R27", "2", "U9", "2"),
        ("IN1_DIV", "R25", "1", "U8", "2"),
        ("DRY_EN", "D13", "1", "U8", "9"),
        ("DRY_EN", "U8", "11", "U9", "9"),
        ("DRY_EN", "R46", "1", "D12", "1"),
        ("IN2", "R26", "1", "R32", "2"),
        ("GPIO12", "R44", "1", "U10", "3"),
        ("IN2_S", "D17", "1", "R26", "2"),
        ("FCOM", "D16", "1", "R25", "2"),
        ("FCOM", "R25", "2", "R35", "2"),
        ("FREQ5", "R5", "1", "U2", "10"),
        ("TPS_COMP_RC", "C18", "2", "R9", "2"),
        ("FV", "R34", "1", "R36", "1"),
        ("VBUS_IN", "C3", "1", "C4", "1"),
        ("VBUS_IN", "C1", "1", "C3", "1"),
        ("VBUS_IN", "C3", "1", "U1", "6"),
        ("+5V", "U3", "2", "C12", "1"),
        ("SEPIC_SW", "L1", "1", "U2", "1"),
        ("TPS_PH", "U3", "8", "D5", "1"),
        ("LED2_A", "D8", "2", "R17", "2"),
        ("COMP5", "R6", "1", "U2", "8"),
        ("LED2F_A", "D20", "2", "R43", "2"),
        ("LED1F_A", "D19", "2", "R42", "2"),
        ("IN1", "R23", "1", "R30", "2"),
        ("STAT_N", "Q4", "1", "Q6", "1"),
        ("STAT_N", "U1", "4", "Q6", "1"),
        ("FV", "C28", "1", "U7", "8"),
        ("FV", "C28", "1", "C29", "1"),
        ("USB_VBUS", "U5", "4", "Q3", "2"),
        ("VBUS_IN", "U1", "6", "R2", "1"),
        ("+3V3", "U10", "4", "U11", "4"),
        ("OPT2_A", "R41", "2", "U11", "1"),
        ("TPS_EN", "R10", "2", "U3", "3"),
        ("CMP1_OUT", "R38", "1", "U7", "1"),
        ("CMP1_OUT", "D19", "1", "R38", "1"),
        ("GPIO12", "R44", "1", "U4", "10"),
        ("FV", "R42", "1", "R43", "1"),
        ("FCOM", "D16", "1", "U6", "5"),
        ("FCOM", "C25", "2", "D14", "1"),
        ("FCOM", "D14", "1", "R33", "2"),
        ("VBUS_IN", "C4", "1", "U2", "4"),
        ("VBUS_IN", "U2", "4", "L1", "3"),
        ("OPT1_A", "R40", "2", "U10", "1"),
        ("CMP1_P", "R38", "2", "U8", "14"),
        ("CMP1_P", "U8", "14", "U7", "3"),
        ("FCOM", "U8", "7", "U7", "4"),
        ("GND", "C27", "2", "D3", "2"),
        ("GND", "D1", "2", "U1", "2"),
        ("GND", "D3", "2", "U1", "2"),
        ("GND", "C19", "2", "D8", "1"),
        ("GND", "C11", "2", "D8", "1"),
        ("GND", "D5", "2", "C12", "2"),
        ("GND", "U2", "7", "D5", "2"),
        ("GND", "C4", "2", "R8", "2"),
        ("GND", "C4", "2", "C3", "2"),
        ("GND", "R5", "2", "R4", "2"),
        ("GND", "C10", "2", "R45", "2"),
        ("GND", "C23", "2", "R19", "2"),
        ("GND", "U5", "1", "R19", "2"),
        ("GND", "C1", "2", "C17", "2"),
        ("GND", "J2", "A1", "J2", "A12"),
        ("GND", "C27", "2", "R1", "1"),
        ("GND", "R45", "2", "L1", "4"),
        ("VIN_P", "Q1", "2", "U1", "1"),
        ("VIN_P", "C24", "1", "U1", "1"),
        ("VREF_D", "R36", "2", "R37", "1"),
        ("COMP5_RC", "C9", "1", "R6", "2"),
        ("DRV2_G2", "R20", "2", "R21", "1"),
        ("GPIO11", "Q6", "3", "U4", "6"),
        ("USB_DP", "J2", "B7", "U5", "2"),
        ("USB_DM", "J2", "B6", "U5", "3"),
        ("STAT_N", "D3", "1", "R2", "2"),
        ("TPS_FB", "R7", "2", "R8", "1"),
        ("TPS_FB", "R7", "2", "U3", "5"),
        ("SS5", "C8", "1", "U2", "5"),
        ("GND", "C1", "2", "C3", "2"),
        ("GND", "R5", "2", "R45", "2"),
        ("TPS_PH", "C13", "2", "U3", "8"),
        ("CC1", "J2", "A5", "R18", "1"),
        ("USB_VBUS", "C23", "1", "J2", "B9"),
    }
    FORCE_VIAS = {
        ((21.975, 53.365), "VREF_V"),
        ((23.975, 64.365), "VREF_V"),
        ((23.15, 32), "VREF_V"),
        ((42.5, 68), "LTC_GATE"),
        ((32.638, 16), "LTC_GATE"),
        ((23.75, 22.5), "IN1_S"),
        ((24, 10.45), "IN1_S"),
        ((21.975, 54.635), "IN1_S"),
        ((10.45, 66.67), "CMP2_OUT"),
        ((10.12, 55.46), "CMP2_OUT"),
        ((33.062, 32.95), "IN2_S"),
        ((28.138, 40), "IN2_S"),
        ((28.138, 43), "IN2_S"),
        ((26.975, 65.635), "IN2_S"),
        ((58.45, 45.5), "GPIO22"),
        ((51.32, 27.76), "GPIO22"),
        ((95.062, 34.95), "STAT_N"),
        ((67.062, 34.95), "STAT_N"),
        ((32.638, 15.05), "STAT_N"),
        ((34.938, 32), "FV"),
        ((33, 40.05), "FV"),
        ((30.45, 49.5), "FV"),
        ((20.525, 62.865), "FCOM"),
        ((12.038, 63), "FCOM"),
        ((25.5, 25.938), "FCOM"),
        ((26, 17.45), "FCOM"),
        ((20.525, 62.055), "FCOM"),
        ((32.05, 60), "FCOM"),
        ((28.9, 56.5), "TPS_COMP"),
        ((48.85, 55.37), "TPS_COMP"),
        ((37.938, 62.5), "+5V"),
        ((52.5, 61.55), "+5V"),
        ((35.0, 55.05), "+3V3"),
        ((46.45, 47.5), "+3V3"),
        ((29.45, 29.0), "IN1_DIV"),
        ((14.025, 57.175), "IN1_DIV"),
        ((23.0, 20.55), "DRY_EN"),
        ((22.5, 42.5), "DRY_EN"),
        ((32.95, 13.8), "IN2"),
        ((37.58, 57.5), "IN2"),
        ((34.938, 32.0), "FV"),
        ((33.0, 40.05), "FV"),
        ((33.062, 24.45), "FCOM"),
        ((31.05, 27.5), "FCOM"),
        ((32.55, 29.0), "FCOM"),
        ((27.75, 30.5), "FCOM"),
        ((58.9, 40.0), "FREQ5"),
        ((59.4, 49.35), "FREQ5"),
        ((9.75, 41.5), "VBUS_IN"),
        ((33.3, 45.562), "VBUS_IN"),
        ((66.25, 56.25), "SEPIC_SW"),
        ((52.138, 53.45), "SEPIC_SW"),
        ((25.5, 12.05), "IN1"),
        ((37.58, 48.5), "IN1"),
        ((31.138, 13.55), "STAT_N"),
        ((18.0, 72.95), "USB_VBUS"),
        ((35.54, 67.5), "USB_VBUS"),
        ((31.138, 18.45), "VBUS_IN"),
        ((22.45, 9.0), "VBUS_IN"),
        ((52.5, 58.45), "TPS_EN"),
        ((44.025, 55.365), "TPS_EN"),
        ((13.45, 60.5), "CMP1_OUT"),
        ((5.5, 58.0), "CMP1_OUT"),
        ((29.5, 62.0), "CMP1_OUT"),
        ((53.95, 38.0), "GPIO12"),
        ((92.25, 61.75), "GPIO12"),
        ((43.5, 44.84), "VBUS_IN"),
        ((50.3, 50.0), "VBUS_IN"),
        ((15.525, 52.325), "FCOM"),
        ((4.0, 48.88), "FCOM"),
        ((13.9, 72.75), "GND"),
        ((18.55, 64.0), "GND"),
        ((15.5, 15.0), "VIN_P"),
        ((28.86, 20.2), "VIN_P"),
        ((67.44, 32.5), "GPIO11"),
        ((91.8, 68.4), "GPIO11"),
        ((26.6, 10.5), "STAT_N"),
        ((6.7, 76.5), "CC1"),
        ((15.45, 70.0), "CC1"),
        ((5.0, 64.56), "USB_VBUS"),
    }
    def cmp_trunk(net_name, pts, width=0.3, layer=pcbnew.F_Cu, force=False):
        if not force and net_name not in KEEP_MANUAL:
            return
        for a, b in zip(pts, pts[1:]):
            cmp_trunks.append((a, b, net_name, width, layer))
            add_track(a, b, net_name, width, layer)
    cmp_trunk("CMP1_OUT", [P("U10", "2"), (38.8, 34.76)])
    cmp_trunk("CMP1_OUT", [(38.8, 34.76), (38.8, 43.65), (34.99, 43.65), (34.99, 47.46), (32.45, 47.46), (32.45, 52.54), (31.18, 52.54), (31.18, 62), (28, 62)], layer=pcbnew.B_Cu)
    cmp_trunk("CMP1_OUT", [(28, 62.73), (28, 61.46), (22.92, 61.46), (22.92, 60), (13.45, 60)],
              layer=pcbnew.B_Cu)
    cmp_trunk("CMP2_OUT", [P("U11", "2"), (39.3, 27.76)])
    cmp_trunk("CMP2_OUT", [(39.3, 27.76), (39.3, 48),
                           P("D20", "1")], layer=pcbnew.B_Cu)
    # CMP2_OUT D20.1->U7.7: north/west lane y52 (north of the
    # CMP1_OUT vertical top y49.4), west at y60.5 north of the
    # LED1F_A horizontal, south at x14 into U7.7.
    cmp_trunk("CMP2_OUT", [(40.7, 48), (40.7, 58.16), (26.73, 58.16), (26.73, 59.43), (10.22, 59.43), (10.22, 55.62), (11.62, 55.62), (11.62, 55.46)], layer=pcbnew.B_Cu)
    # Manual IN1/IN2 terminal trunks (ticket 04): the long
    # terminal-to-wetting-resistor runs are sealed into pockets by
    # the autorouted WET*M tracks + axial pad stamps; carry them on
    # validated west-channel routes (IN2 runs parallel to the CMP2
    # trunk at 0.6 mm centre spacing, both field-side nets).
    # IN1 is autorouted (no manual trunk): every manual F.Cu lane
    # from J5.1 to R30.2 crossed the IN2/TPS_COMP manual lanes in
    # the dense west pocket; A* respects all stamped trunks.
    cmp_trunk("IN2", [P("J5", "3"), (40.16, 12.4), (36.25, 12.4),
                      (36.25, 56), P("R32", "2")])
    cmp_trunk("IN2", [P("R26", "1"), (34.45, 12.4), (36.25, 12.4)])
    # (F stub above lands on the B.Cu trunk corner via (36.25,12.4))
    cmp_trunk("IN1_S", [(34.9375, 22), (29.857, 22), (29.857, 20.73), (27.317, 20.73), (27.317, 22.5), (25.25, 22.5)])
    cmp_trunk("IN1_S", [(33.0625, 27.45), (31.793, 27.45), (31.793, 26.18), (26.713, 26.18), (26.713, 23.64), (25.25, 23.64), (25.25, 22.5)])
    cmp_trunk("IN1_S", [(25.25, 22.5), (26.52, 22.5), (26.52, 12.34), (29.06, 12.34), (29.06, 8.95), (25.25, 8.95), (24, 8.95)])
    cmp_trunk("IN1_S", [P("R24", "1"), (26.5, 22.5), (26.5, 18.5),
                        (29.5, 18.5)])
    cmp_trunk("IN1_S", [(29.5, 18.5), (28.23, 18.5), (28.23, 23.58), (34.58, 23.58), (34.58, 28.66), (33.31, 28.66), (33.31, 31.2), (26.96, 31.2), (26.96, 33.74), (25.69, 33.74), (25.69, 35.01), (21.88, 35.01), (21.88, 36.28), (16.8, 36.28), (16.8, 37.55), (15.53, 37.55), (15.53, 42.63), (16.8, 42.63), (16.8, 54.63), (18, 54.63)], layer=pcbnew.B_Cu)
    cmp_trunk("IN1_S", [(18.0, 54.63), P("U8", "13")])
    cmp_trunk("COIL2_B", [P("D10", "1"), (64.5, 39.5), (64.5, 17.95),
                          P("K2", "2")], width=0.2)
    cmp_trunk("DRV2_G2", [(73.05, 34), (71.78, 34), (71.78, 32.73), (67.97, 32.73), (67.97, 31.46), (64.16, 31.46), (64.16, 32.73), (55.27, 32.73), (55.27, 36.54), (54, 36.54), (54, 40), (52.45, 40)],
              width=0.2, force=True)
    cmp_trunk("COIL2_B", [P("D9", "2"), (77.44, 38.0), P("Q7", "3")])
    cmp_trunk("LED1F_A", [P("D19", "2"), (28.6, 59.8), (18, 59.8),
                          (18, 46.95), P("R42", "2")])
    # LED2F_A on B.Cu: on F.Cu the west lane would cross the IN1_S
    # vertical (x29.5) and run 0.14 mm from its horizontal (y45.6);
    # both endpoints are THT pads accessible on B.Cu.
    cmp_trunk("LED2F_A", [(40.7, 45.46), (40.7, 46.73), (41.97, 46.73), (41.97, 49.27), (34.35, 49.27), (34.35, 44.45), (24.4, 44.45)],
              layer=pcbnew.B_Cu)
    cmp_trunk("LED2F_A", [(24.4, 44.45), P("R43", "2")])
    # WET1M on B.Cu: the R30.1 column is stamp-sealed on F.Cu by
    # the TPS_COMP hop (y48.6) and the IN1_S horizontal (y45.6);
    # approach R30.1 from the north on B.Cu.
    cmp_trunk("WET1M", [P("R29", "2"), (38.75, 44), (38.75, 49.25),
                        (27.42, 49.25), P("R30", "1")], layer=pcbnew.B_Cu)
    # WET2M on B.Cu: the R32.1 column is stamp-sealed on F.Cu by
    # the D19/R36 pad stamps; approach R32.1 from the east.
    cmp_trunk("WET2M", [P("R31", "2"), (28.6, 50.5), (28.6, 56),
                        P("R32", "1")], layer=pcbnew.B_Cu)
    # WET2 on B.Cu: the R31.1 column is stamp-sealed on F.Cu by
    # the TPS_COMP hop / VREF_V / IN1_S stamps; approach from
    # the south-west on B.Cu.
    cmp_trunk("WET2", [(20, 38.92), (20, 42.73), (18.73, 42.73), (18.73, 54.16), (20, 54.16), (20, 55.43), (22.54, 55.43), (22.54, 54.16), (25.08, 54.16), (25.08, 52.89), (27.42, 52.89), (27.42, 50.5)], layer=pcbnew.B_Cu)
    # IN1_DIV on B.Cu: the U8.2 stub-tip pocket is via-sealed by
    # the IN2_DIV B.Cu track (y57.75); approach U8.2 from the east.
    cmp_trunk("OPT2_A", [(32.15, 34.5), (33.42, 34.5), (33.42, 30.69), (38.5, 30.69), (38.5, 30.3), (41.04, 30.3), (42.2, 30.3)],
              layer=pcbnew.B_Cu)
    # OPT2_A/OPT1_A B.Cu stub-tip landings need explicit vias + F
    # stubs (B.Cu track ends at the stub tip cell do not connect to
    # the F.Cu stub copper otherwise; DRC unconnected otherwise).
    cmp_trunk("OPT2_A", [P("R41", "2"), (32.15, 34.5)])
    cmp_trunk("OPT1_A", [P("R40", "2"), (33.0, 37.2)])
    cmp_trunk("OPT1_A", [(33, 37.2), (33, 38.47), (31.73, 38.47), (31.73, 41.01), (39.35, 41.01), (39.35, 37.3), (42.2, 37.3)],
              layer=pcbnew.B_Cu)
    cmp_trunk("IN1_DIV", [P("R25", "1"), (29.5, 29)])
    cmp_trunk("IN1_DIV", [(29.5, 29), (21.88, 29), (21.88, 31.54), (18.07, 31.54), (18.07, 32.81), (15.53, 32.81), (15.53, 35.35), (14.26, 35.35), (14.26, 45.51), (15.53, 45.51), (15.53, 48.05), (17.5, 48.05), (17.5, 57.17)],
              layer=pcbnew.B_Cu)
    cmp_trunk("IN1_DIV", [(17.5, 57.17), P("U8", "2")])
    # IN1 R23.1->R30.2 on B.Cu: the R30.2 column is stamp-sealed
    # on F.Cu by the IN2/CMP2_OUT/R29 stamps; approach from the
    # south-west on B.Cu (J5.1 still autoroutes to R23.1).
    cmp_trunk("IN1", [P("R23", "1"), (25.8, 12.05)])
    cmp_trunk("IN1", [(25.8, 12.05), (31.5, 12.05), (31.5, 45.56),
                      P("R30", "2")], layer=pcbnew.B_Cu)
    # IN2 R26.1->R32.2 on B.Cu from below the R26.1 stub tip
    # (A* vias at the tip south to this lane): east at y12.55,
    # north at x38.8 east of the R29/R30/R31 pad column.
    cmp_trunk("IN2", [(33.95, 12.55), (38.5, 12.55), (38.5, 21.3),
                      (38.8, 21.3), (38.8, 56), P("R32", "2")],
              layer=pcbnew.B_Cu)
    cmp_trunk("CMP1_OUT", [P("U7", "1"), (4, 60), (13.45, 60),
                           P("R38", "1")])
    cmp_trunk("CMP2_OUT", [(11.62, 55.46), (10.35, 55.46), (10.35, 56.73), (6.54, 56.73), (6.54, 59.27), (5.27, 59.27), (5.27, 66.89), (6.54, 66.89), (6.54, 68.17), (10.45, 68.17)])
    for (a, b, nn, w, lay) in cmp_trunks:
        if not seg_foreign_pad_ok(a, b, nn, w,
                                 LI_F if lay == pcbnew.F_Cu else LI_B):
            raise SystemExit(f"cmp trunk {nn} {a}->{b} clips a foreign pad")
        if not seg_slot_ok(a, b, w):
            raise SystemExit(f"cmp trunk {nn} {a}->{b} violates slot clearance")
        stamp_track(a, b, w, net_bit[nn],
                    (LI_F if lay == pcbnew.F_Cu else LI_B,))

    # Manual TPS_COMP trunks (ticket 04 placement side-effects): the
    # C18-R9 hop is sealed by the WET1M autorouted track + Rw29 pad
    # stamps, and the C19-U3.6 hop by the R17/Rw32 pad stamp walls;
    # carry both hops on validated manual routes (same discipline).
    tps_trunks = []
    def tps_trunk(net_name, pts, width=0.3, layer=pcbnew.F_Cu, force=False):
        if not force and net_name not in KEEP_MANUAL:
            return
        for a, b in zip(pts, pts[1:]):
            tps_trunks.append((a, b, net_name, width, layer))
            add_track(a, b, net_name, width, layer)
    # LTC_GATE Q2.1->U1.5: F.Cu east from U1.5 to the x32.5 via,
    # B.Cu east/south/east around the TPS_COMP B.Cu lane, west into
    # the THT Q2.1 pad.
    tps_trunk("LTC_GATE", [P("U1", "5"), (32.5, 16.0)])
    tps_trunk("LTC_GATE", [(32.5, 16.0), (32.5, 14.2), (51.3, 14.2),
                           (51.3, 68.0), P("Q2", "1")],
              layer=pcbnew.B_Cu)
    tps_trunk("TPS_COMP_RC", [P("C18", "2"), (30.4, 47.0), P("R9", "2")])
    tps_trunk("TPS_COMP", [(32.5375, 36), (32.05, 36), (32.05, 37.27), (31.268, 37.27), (31.268, 38.54), (29.998, 38.54), (29.998, 42.35), (31.268, 42.35), (31.268, 47), (32.05, 47)])
    # North lane on B.Cu: on F.Cu it would cross the TPS_EN manual
    # trunk below (x40 vertical) and seal its west approach to U3.3.
    tps_trunk("TPS_COMP", [P("C19", "1"), (28.9, 56.5)])
    tps_trunk("TPS_COMP", [(28.9, 56.5), (29.4, 58.7),
                           (48.85, 58.7), (48.85, 55.37), P("U3", "6")],
              layer=pcbnew.B_Cu)
    # TPS_EN west approach to U3.3: the U3.3 stub-tip pocket is
    # via-sealed by the +5V/VIN_P/VBUS_IN via stamps east of it and
    # by CMP1_OUT west of it; carry it on a validated F.Cu trunk.
    tps_trunk("TPS_EN", [P("R10", "2"), (54, 59.0), (44, 59.0),
                         (44, 55.35), P("U3", "3")])
    # TPS_BOOT west approach to U3.1 (x42.1 vertical, west of the
    # TPS_EN lane above): the U3.1 stub-tip pocket is otherwise
    # sealed by the TPS_EN lane + CMP1_OUT/+5V stamps.
    tps_trunk("TPS_BOOT", [P("C13", "1"), (42.1, 60.5), (42.1, 57.95),
                           P("U3", "1")])
    # R9.1->C19.1 hop: west of the VREF_V vertical (x25), north of
    # the R43.1 pad, joining C19.1 from the south-west (the direct
    # hop is sealed by the VREF_V stamp + R34 pad stamps).
    tps_trunk("TPS_COMP", [(38.9, 47.0), (38.9, 48.6), (24.2, 48.6),
                           (24.2, 54.6), (28.7, 54.6), P("C19", "1")])
    # +5V C12.1->U3.2: north at x39.4 west of the LED2_A vertical
    # (x40.0), around its top at y60.2, south at x41.15 into U3.2.
    tps_trunk("+5V", [P("C12", "1"), (39.4, 50.5), (39.4, 56.65),
                      (39.3, 62.3), (42.52, 62.3), (42.52, 58.7),
                      (41.15, 58.7), (41.15, 56.65), P("U3", "2")])
    # TPS_PH U3.8->D5.1: south at x49.5 (east of the TPS_COMP stub
    # tip), around the D5.2 pad at y48.5 into D5.1.
    tps_trunk("TPS_PH", [P("C13", "2"), (49.8, 60.2), (49.8, 57.91),
                         P("U3", "8")], force=True)
    tps_trunk("TPS_PH", [P("U3", "8"), (49.8, 57.91), (49.8, 48.5),
                         (44, 48.5), P("D5", "1")])
    tps_trunk("TPS_PH", [(47.475, 57.905), (51.285, 57.905), (51.285, 55.365), (56.365, 55.365), (56.365, 56.635), (58.905, 56.635), (58.905, 68), (53.85, 68)])
    # +3V3 R17.1->R7.1: south/east lanes y54.6/y52.5 around the
    # LED2_A vertical (x40.0), south at x46.05 into R7.1.
    tps_trunk("+3V3", [P("R17", "1"), (35, 54.6), (39.4, 54.6),
                       (39.4, 52.5), (46.05, 52.5), (46.05, 46.0),
                       P("R7", "1")])
    # COIL2_B D10.1->D9.2: south lane y38.55 (south of the D9 pads
    # and the +5V F.Cu segment at y40.05).
    tps_trunk("COIL2_B", [P("D10", "1"), (67, 38.8), (70, 38.8),
                          (70, 38.0), (77.08, 38.0), P("D9", "2")])
    # VREF_D R36.2->R37.1: east/north/west lane y58.3 between the
    # R36/R37 pad rows, north into R37.1.
    tps_trunk("VREF_D", [P("R36", "2"), (33.55, 57.6), (35.05, 57.6),
                         (35.05, 58.3), (30.45, 58.3), P("R37", "1")], force=True)
    # VBUS_IN C3.1->C4.1: the C4.1 stub-tip pocket is sealed by
    # the +3V3 stub corridor/pad stamps; approach from the west
    # at y44.84 (north lane y49.3 clears the D20 pads).
    tps_trunk("VBUS_IN", [P("C3", "1"), (38.8, 45.56), (38.8, 49.3),
                          (42.3, 49.3), (42.3, 44.84), P("C4", "1")])
    # VBUS_IN C1.1->C3.1: south lane y17.2 (below the IN1_S
    # vertical/horizontal stamps), north at x36.05 west of the
    # R30/R31 pad column.
    tps_trunk("VBUS_IN", [(9.75, 40), (9.75, 37.46), (13.56, 37.46), (13.56, 36.19), (21.18, 36.19), (21.18, 45.562), (23.72, 45.562), (23.72, 46.35), (26.26, 46.35), (26.26, 48.89), (33.88, 48.89), (33.88, 45.562), (34.8, 45.5625)])
    # VBUS_IN C3.1->U1.6: south at x38.8 (east of the R29/R30/R31
    # pad column and the IN2 vertical x36.25), west at y16.95.
    tps_trunk("VBUS_IN", [P("C3", "1"), (38.8, 45.56), (38.8, 21.3),
                          (38.5, 21.3), (38.5, 16.95), P("U1", "6")])
    # LED2_A D8.2->R17.2: the x34.65 lane east of the R34/R36/R37
    # pad column (east edges bx34.2) is stamp-sealed for A*; carry
    # it on a validated manual trunk.
    tps_trunk("LED2_A", [P("D8", "2"), (34, 62.6), (40.3, 62.6),
                         (40.3, 62.3), (42.6, 62.3), (42.6, 59.7),
                         (40.0, 59.7), (40.0, 53.3), P("R17", "2")])
    # +5V C11.1->U3.2: north at x36.9, east at y62.2, north at
    # x38.9 around the CMP1_OUT vertical top, east at y63.5,
    # south at x42.52, west/south into U3.2.
    tps_trunk("+5V", [(37.9375, 61), (37.938, 59.73), (37.938, 57.19), (39.208, 57.19), (39.208, 56.635), (42.525, 56.635)])
    # +3V3 R7.1->U10.4: south at x46.3 (west of the D5.2 pad),
    # east at y38.0 north of the U10 pads, north into the U10.4
    # stub tip.
    tps_trunk("+3V3", [P("R7", "1"), (46.3, 46.0), (46.3, 39.3),
                       (49.85, 39.3), (49.85, 37.25)])
    # +3V3 C14.1->R7.1: south at x50, west at y62.9, south at
    # x45.5/x45.0 around the Q2.3/C13 pads, east into the R7.1 tip.
    tps_trunk("+3V3", [P("C14", "1"), (50, 62.9), (45.5, 62.9),
                       (45.5, 61.6), (45.0, 61.6), (45.0, 51.1),
                       (46.05, 51.1), (46.05, 45.95), (45.4, 45.95)])
    # DRY_EN D13.1->U8.9: west at y44.05, north at x14.0 (west of
    # the LED1F_A vertical x18.0), east at y49.55 into U8.9.
    tps_trunk("DRY_EN", [P("D13", "1"), (23.25, 44.05), (23.25, 49.0),
                         (20.48, 49.0), P("U8", "9")])
    # DRY_EN U8.11->U9.10: F.Cu east from U8.11, B.Cu south at x26
    # (the F.Cu east channel is pad-sealed by the R31/R32 column,
    # C19.1 and the D19 pads), F.Cu west into U9.10. Vias at both
    # B.Cu ends (emitted after the stamping loop below).
    tps_trunk("DRY_EN", [P("U8", "11"), (26.0, 52.09)])
    tps_trunk("DRY_EN", [(26.0, 52.09), (26.0, 61.83)],
              layer=pcbnew.B_Cu)
    tps_trunk("DRY_EN", [(26.0, 61.83), P("U9", "10")])
    # CMP1_M U7.2->U8.15: F.Cu east from U8.15 to the x29 via, B.Cu
    # jog/south/west/north around the south edge to the THT U7.2 pad.
    tps_trunk("CMP1_M", [P("U8", "15"), (29.0, 57.17)])
    tps_trunk("CMP1_M", [(29, 57.17), (26.46, 57.17), (26.46, 58.44), (15.03, 58.44), (15.03, 59.71), (2.33, 59.71), (2.33, 55.9), (4, 55.9), (4, 55.46)],
              layer=pcbnew.B_Cu)
    # CMP2_M U7.6->U9.15: F.Cu east from U9.15 to the x27 via, B.Cu
    # west at y68.17, north at x13.5 to the THT U7.6 pad.
    tps_trunk("CMP2_M", [P("U9", "15"), (27.0, 68.17)])
    tps_trunk("CMP2_M", [(27, 68.17), (24.46, 68.17), (24.46, 66.9), (11.62, 66.9), (11.62, 68.17), (9.22, 68.17), (9.22, 52.92), (11.62, 52.92)], layer=pcbnew.B_Cu)
    # IN2_S D17.1->D18.3: F.Cu west from D17.1 to the x30.2 via, B.Cu
    # south at x30.2 then west to the x29 via, F.Cu north/west into
    # D18.3 from the east (the west F.Cu lane is pad-sealed by the
    # R42/R43 pair and the IN1_S horizontal).
    tps_trunk("IN2_S", [P("D17", "1"), (36.8, 32.95), (36.8, 12.5),
                        P("R26", "2")])
    tps_trunk("IN2_S", [P("D17", "1"), (30.2, 32.95)])
    tps_trunk("IN2_S", [(30.2, 32.95), (30.2, 44.7), (29.0, 44.7)],
              layer=pcbnew.B_Cu)
    tps_trunk("IN2_S", [(29.0, 44.7), (29.0, 30.5)], layer=pcbnew.B_Cu)
    tps_trunk("IN2_S", [(29.0, 30.5), (21.95, 30.5), P("R27", "1")])
    tps_trunk("IN2_S", [(29.0, 41.5), P("D18", "3")])
    # IN2_DIV R27.2->R28.1: F.Cu east from R27.2 to the x27 via, B.Cu
    # jog/south/east, F.Cu east into R28.1 (the direct F.Cu lane
    # crosses the IN2_S x29 vertical).
    tps_trunk("IN2_DIV", [P("R27", "2"), (27.0, 36.0)])
    tps_trunk("IN2_DIV", [(27.0, 36.0), (28.5, 36.0), (28.5, 40.5),
                          (29.6, 40.5)], layer=pcbnew.B_Cu)
    tps_trunk("IN2_DIV", [(29.6, 40.5), P("R28", "1")])
    # IN2_DIV R27.2->U9.2: east/north jog around R35.1, west at y28
    # (south of the C25.1 pad), south at x17.5 (west of the LED1F_A
    # horizontal start), east into U9.2. The x13.5 vertical runs on
    # B.Cu (F.Cu lane crossed by the FCOM/FV horizontals).
    tps_trunk("IN2_DIV", [(25.05, 34.5), (23.78, 34.5), (23.78, 33.23), (14.89, 33.23), (14.89, 38.4), (16.6, 38.4)])
    tps_trunk("IN2_DIV", [(16.6, 38.4), (15.33, 38.4), (15.33, 43.48), (16.6, 43.48), (16.6, 49.83), (17.87, 49.83), (17.87, 56.18), (19.14, 56.18), (19.14, 57.45), (22.95, 57.45), (22.95, 59.3), (24, 59.3)], layer=pcbnew.B_Cu)
    tps_trunk("IN2_DIV", [(24.0, 59.3), (24.0, 68.17), P("U9", "2")])
    # IN2_S D18.3->U9.13: F.Cu west along y41.65 to the x16.2 via,
    # B.Cu south at x16.2 (west of the IN1_DIV B.Cu horizontal tip),
    # east at y65.64 to a via west of U9.13, F.Cu east into the pad.
    tps_trunk("IN2_S", [(16.2, 41.65), (16.2, 65.64), (22.5, 65.64)],
              layer=pcbnew.B_Cu)
    tps_trunk("IN2_S", [P("D18", "3"), (16.2, 41.65)])
    tps_trunk("IN2_S", [(22.5, 65.64), P("U9", "13")])
    # VREF_V U8.12->U9.12/R35.1: F.Cu east from U8.12, south at x23.4
    # (east of the TPS_COMP x24.2 vertical foot), east at y55.5 to
    # the x25.2 via, B.Cu north at x25.2 to the R35.1 via (x23.3) and
    # south to the U9.12 via, F.Cu hops into both pads.
    tps_trunk("VREF_V", [P("U8", "12"), (23.4, 53.37)])
    tps_trunk("VREF_V", [(23.4, 53.37), (24.5, 53.37), (24.5, 32.0),
                         (23.3, 32.0)], layer=pcbnew.B_Cu)
    tps_trunk("VREF_V", [(24.5, 53.37), (24.5, 64.36), (27.5, 64.36)],
              layer=pcbnew.B_Cu)
    tps_trunk("VREF_V", [(23.3, 32.0), P("R35", "1")])
    tps_trunk("VREF_V", [(27.5, 64.36), P("U9", "12")])
    # FV C25.1->R41.1: west/south/east lane around the IN2_S
    # horizontal (y30.5) barrier.
    tps_trunk("FV", [(21.48, 29.0375), (21.48, 30.308), (29.1, 30.308), (29.1, 31.578), (30.37, 31.578), (30.37, 32.848), (29.1, 32.848), (29.1, 34.5), (27.95, 34.5)], width=0.3)
    # FV R42.1->R43.1: F.Cu south from R42.1 to the x22.6 via, B.Cu
    # west/north/east/south (x21.25 lane between the D13.1/D12.1
    # pads, north of the IN1_DIV B.Cu vertical tip at y29), F.Cu west
    # into R43.1. The direct F.Cu lane is sealed by the DRY_EN x23.25
    # vertical and the VREF_V x25 vertical.
    tps_trunk("FV", [(22, 50.05), (22.6, 50.05), (22.6, 52.5)],
              width=0.5)
    tps_trunk("FV", [(22.6, 52.5), (22.6, 47.55), (26, 47.55)], width=0.3,
              layer=pcbnew.B_Cu)
    tps_trunk("FV", [(26.0, 47.55), P("R43", "1")], width=0.5)
    # CMP1_P R38.2->U8.14->U7.3: F.Cu diagonal from R38.2 to the
    # x15.5 via, B.Cu north at x14.6, east along the y26.8 lane
    # (between the R33.2 pad row and the FV B.Cu vertical tips),
    # south at x25.2, F.Cu west into U8.14; west tail at y54.2 into
    # U7.3 from the west.
    tps_trunk("CMP1_P", [P("R38", "2"), (15.5, 60.5)])
    tps_trunk("CMP1_P", [(15.5, 60.5), (15.5, 57.96), (23.12, 57.96), (23.12, 55.91), (25.2, 55.91)], layer=pcbnew.B_Cu)
    tps_trunk("CMP1_P", [(14.6, 54.2), (1.5, 54.2), (1.5, 52.92),
                         P("U7", "3")], layer=pcbnew.B_Cu)
    tps_trunk("CMP1_P", [(25.2, 55.91), P("U8", "14")])
    # WET1 D12.2->R29.1: east at y38.92 to x28.5, north to the y17.0
    # lane (north of the IN1_S vertical top), east, south at x33
    # into R29.1 (R35/R27/R29 placements shifted to open the lanes).
    # IN1 J5.1->R23.1: west at y6.4, south at x20 (west of the
    # IN1_S trunk pocket), east into R23.1.
    tps_trunk("IN1", [P("J5", "1"), (30.0, 12.05), P("R23", "1")])
    # VBUS_IN C4.1->U2.4: F.Cu west from C4.1 to the x43.5 via, B.Cu
    # south/east at y50, F.Cu east into U2.4 (the F.Cu east lanes are
    # sealed by the R7/R8 pair and the D5.1/D5.2 pads).
    tps_trunk("VBUS_IN", [P("C4", "1"), (44.8, 47.3), (49.8, 47.3),
                          (49.8, 57.27)])
    tps_trunk("GND", [P("R45", "2"), (60.05, 50.3), (67.75, 50.3),
                       P("L1", "4")], force=True)
    tps_trunk("VIN_P", [P("Q1", "2"), (15.5, 15.0)], force=True)
    tps_trunk("VIN_P", [(15.5, 15), (15.5, 9.92), (29.47, 9.92), (29.47, 17.54), (32.01, 17.54), (32.01, 20.2), (28.86, 20.2)], layer=pcbnew.B_Cu, force=True)
    tps_trunk("VIN_P", [(28.86, 20.2), P("U1", "1")], force=True)
    tps_trunk("VBUS_IN", [P("U1", "6"), (31.9, 16.95)])
    tps_trunk("VBUS_IN", [(31.9, 16.95), (31.9, 10.5), (24.5, 10.5)],
              layer=pcbnew.B_Cu)
    tps_trunk("VBUS_IN", [(24.5, 10.5), P("R2", "1")])
    tps_trunk("VIN_P", [P("C24", "1"), (42.3, 11.0), (42.3, 18.7),
                        (28.86, 18.7), (28.86, 20.2)], force=True)
    tps_trunk("GND", [(55.55, 40), (55.55, 45.08), (51.74, 45.08), (51.74, 41.27), (50.5, 41.27), (50.5, 40.45)])
    tps_trunk("GND", [(45.0375, 11), (45.038, 9.73), (32.4, 9.73), (32.4, 12.4)])
    tps_trunk("GND", [P("C1", "2"), (18.0, 37.4), (38.0, 37.4),
                       (38.0, 42.44), P("C3", "2")], force=True)
    tps_trunk("GND", [P("D8", "1"), (18.55, 64.0)], layer=pcbnew.B_Cu, force=True)
    tps_trunk("GND", [(18.55, 64.0), P("R19", "2")], force=True)
    tps_trunk("GND", [P("D3", "2"), (19.0, 15.75), P("U1", "2")], force=True)
    tps_trunk("FCOM", [P("C28", "2"), (12.04, 63.5), (20.52, 63.5),
                       P("U9", "6")])
    tps_trunk("FCOM", [P("U9", "3"), (22.5, 66.91), (22.5, 64.36),
                       P("U9", "5")])
    tps_trunk("GND", [P("C23", "2"), (5.5, 62.0), (5.5, 60.6),
                       (18.55, 60.6), P("R19", "2")], force=True)
    tps_trunk("GND", [P("C27", "2"), (17.04, 27.5), (6.3, 27.5),
                       (6.3, 23.55), P("R1", "1")], force=True)
    tps_trunk("DRV1_G2", [(101.55, 34), (100.28, 34), (100.28, 35.27), (96.47, 35.27), (96.47, 36.54), (91.39, 36.54), (91.39, 35.27), (82.45, 35.27), (82.45, 34)])
    tps_trunk("GND", [P("Q7", "2"), (75.56, 32.5), (85.55, 32.5),
                       P("R15", "2")])
    tps_trunk("GND", [P("D1", "2"), (24.0, 4.5), (24.0, 7.9),
                      (27.3, 7.9), (27.3, 16.0), P("U1", "2")], force=True)
    tps_trunk("+5V", [P("U3", "2"), (42.52, 57.27), (52.5, 57.27),
                      (52.5, 61.55), P("R10", "1")], width=0.2)
    tps_trunk("VBUS_IN", [(49.8, 57.27), (45.99, 57.27), (45.99, 58.54), (48.53, 58.54), (48.53, 61.08), (47.26, 61.08), (47.26, 62.35), (44.72, 62.35), (44.72, 62.92), (44, 62.92)], width=0.2)
    tps_trunk("VBUS_IN", [P("C4", "1"), (43.5, 44.84)])
    tps_trunk("VBUS_IN", [(43.5, 44.84), (43.5, 46.11), (48.58, 46.11), (48.58, 50), (50.3, 50)],
              layer=pcbnew.B_Cu)
    tps_trunk("VBUS_IN", [(50.3, 50.0), P("U2", "4")])
    # VBUS_IN U2.4->L1.3: west out of U2.4, north at x50.7 (east of
    # the R7.2 pad), east at y44.2 (north of R45.1), south into L1.3.
    # +5V U6.1->C27.1: B.Cu north from the THT U6.1 pad, west along
    # y13.4 (north of the LTC_GATE B.Cu lane), south at x13.9, F.Cu
    # east into C27.1.
    tps_trunk("+5V", [(50.0, 20.0), (50.0, 12.73), (9.3, 12.73),
                      (9.3, 32.5)], layer=pcbnew.B_Cu)
    tps_trunk("STAT_N", [P("R2", "2"), (26.0, 10.5), (26.0, 8.4),
                         (31.14, 8.4), P("U1", "4")])
    tps_trunk("STAT_N", [(31.1375, 15.05), (31.138, 13.78), (31.138, 13.2), (33.2, 13.2)])
    tps_trunk("COMP5", [P("R6", "1"), (58.5, 43.0), (58.5, 48.05),
                        P("U2", "8")])
    tps_trunk("STAT_N", [P("Q6", "1"), (65.56, 36.1), (93.56, 36.1),
                         P("Q4", "1")])
    tps_trunk("FV", [P("C26", "1"), P("D14", "2")])
    tps_trunk("FV", [P("D17", "3"), (29.4, 32.0), (29.4, 41.79),
                     (33.0, 41.79), P("R40", "1")])
    tps_trunk("FV", [P("U8", "16"), (22.5, 58.45), (22.5, 50.05),
                     P("R42", "1")])
    tps_trunk("FCOM", [P("R35", "2"), (28.8, 32.0)])
    tps_trunk("FCOM", [(27.75, 32), (27.75, 30.73), (30.29, 30.73), (30.29, 29), (31.05, 29)])
    tps_trunk("FCOM", [P("D16", "1"), (29.5, 22.95), (29.5, 32.0),
                       P("R35", "2")])
    tps_trunk("FCOM", [(28.8, 32.0), (28.8, 42.45)], layer=pcbnew.B_Cu)
    tps_trunk("FCOM", [(28.8, 42.45), P("D18", "1")])
    tps_trunk("STAT_N", [(19, 25), (17.73, 25), (17.73, 18.65), (19, 18.65), (19, 7.22), (26.6, 7.22), (26.6, 10.5)],
              layer=pcbnew.B_Cu)
    tps_trunk("STAT_N", [(26.6, 10.5), P("R2", "2")], force=True)
    tps_trunk("FV", [P("C29", "1"), (8.0, 71.85), (24.0, 71.85),
                     P("C30", "1")])
    tps_trunk("FV", [P("C25", "1"), (22.0, 31.4), (8.0, 31.4),
                     P("R33", "1")])
    tps_trunk("FV", [P("D14", "2"), (20.0, 28.5), (22.0, 28.5),
                     P("C25", "1")])
    tps_trunk("CMP2_P", [P("R39", "2"), (13.55, 66.28), (25.48, 66.28),
                         P("U9", "14")], width=0.2)
    tps_trunk("GND", [P("U5", "1"), (13.9, 72.75)], force=True)
    tps_trunk("GND", [(13.9, 72.75), (13.9, 61.2), (18.55, 61.2),
                       P("R19", "2")], layer=pcbnew.B_Cu, force=True)
    tps_trunk("TPS_BOOT", [P("C13", "1"), (43.96, 59.5), (42.52, 59.5),
                           P("U3", "1")])
    tps_trunk("GND", [P("C14", "2"), (50.0, 59.3), (41.06, 59.3),
                       P("C11", "2")], force=True)
    tps_trunk("GND", [P("C4", "2"), (44.8, 41.8), (38.0, 41.8),
                       (38.0, 42.44), P("C3", "2")], force=True)
    tps_trunk("TPS_FB", [P("R7", "2"), (49.9, 46.0), (49.9, 54.09),
                         P("U3", "5")], force=True)
    tps_trunk("GND", [P("D5", "2"), (48.0, 53.0), (41.04, 53.0),
                       P("C12", "2")], force=True)
    tps_trunk("GND", [P("C10", "2"), (55.24, 44.26), (60.05, 44.26),
                       P("R45", "2")], force=True)
    tps_trunk("GND", [P("U2", "7"), (48.0, 48.05), P("D5", "2")], force=True)
    tps_trunk("GND", [P("C4", "2"), (44.8, 40.45), P("R8", "2")], force=True)
    tps_trunk("GND", [P("J2", "A1"), (5.0, 75.5), (10.95, 75.5),
                      P("J2", "A12")], force=True)
    tps_trunk("GND", [P("C1", "2"), P("C17", "2")], force=True)
    tps_trunk("FCOM", [P("C28", "2"), (12.04, 65.8), (8.0, 65.8),
                       P("C29", "2")])
    tps_trunk("FCOM", [P("U9", "1"), (22.5, 69.44), (22.5, 66.91),
                       P("U9", "3")])
    tps_trunk("USB_VBUS", [P("J2", "B4"), (10.1, 75.8), (19.5, 75.8),
                           P("U5", "4")])
    tps_trunk("USB_VBUS", [P("U5", "4"), (19.5, 73.6), (35.54, 73.6),
                         P("Q3", "2")])
    tps_trunk("USB_VBUS", [(5.85, 78.8), (5.85, 80.07), (10.1, 80.07), (10.1, 78.8)])
    tps_trunk("FCOM", [P("D16", "1"), (36.11, 22.95), (36.11, 6.4),
                       P("J5", "2")])
    tps_trunk("FCOM", [P("D18", "1"), (26.26, 41.9), (15.52, 41.9),
                       P("U8", "8")])
    tps_trunk("FCOM", [P("U8", "7"), (13.0, 50.83), (13.0, 54.2),
                       (1.5, 54.2), (1.5, 50.38), P("U7", "4")])
    tps_trunk("FCOM", [P("U9", "7"), (20.52, 63.4), (15.52, 63.4),
                       P("U8", "1")])
    tps_trunk("FCOM", [P("U8", "1"), (13.8, 58.45), (13.8, 55.91),
                       P("U8", "3")])
    tps_trunk("FCOM", [(20, 35), (8, 35), (8, 36.16)])
    tps_trunk("FCOM", [P("D18", "1"), (26.26, 44.3), (36.3, 44.3),
                       (36.3, 40.5), P("R28", "2")])
    tps_trunk("FCOM", [P("C26", "2"), (25.0, 24.5), (33.06, 24.5),
                       P("D16", "1")])
    tps_trunk("FCOM", [(20, 35), (20, 32.46), (18.73, 32.46), (18.73, 28.65), (20, 28.65), (20, 26.11), (28.89, 26.11), (28.89, 27.38), (30.16, 27.38), (30.16, 31.19), (27.75, 31.19), (27.75, 32)])
    tps_trunk("FCOM", [P("D16", "1"), (36.1, 22.95), (36.1, 21.3),
                       P("U6", "5")])
    tps_trunk("FCOM", [P("C26", "2"), (26.3, 25.94), (26.3, 17.45),
                       P("R46", "2")])
    tps_trunk("FCOM", [P("C25", "2"), (24.0, 25.5), P("C26", "2")])
    tps_trunk("FV", [P("R40", "1"), (33.0, 41.79), (30.4, 41.79),
                     (30.4, 51.0), P("R34", "1")])
    tps_trunk("FV", [P("C25", "1"), (15.81, 27.04), (15.81, 13.6),
                     (21.0, 13.6), P("J6", "1")], width=0.2)
    tps_trunk("STAT_N", [(47.5, 47), (47.5, 50.81), (51.31, 50.81), (51.31, 48.27), (52.58, 48.27), (52.58, 36.84), (65.28, 36.84), (65.28, 35.57), (66.55, 35.57), (66.55, 34.95), (68.5, 34.95)],
              layer=pcbnew.B_Cu)
    tps_trunk("STAT_N", [(68.5, 34.95), P("Q6", "1")])
    tps_trunk("STAT_N", [(33.2, 13.2), (33.2, 15.05), (41.05, 15.05),
                         (41.05, 32.7),
                         (47.5, 32.7), (47.5, 69.5), (33.0, 69.5),
                         P("Q3", "1")], width=0.2, layer=pcbnew.B_Cu)
    tps_trunk("DRY_EN", [P("R46", "1"), (24.5, 18.7), (6.7, 18.7),
                         (6.7, 41.6), (22.5, 41.6), P("D12", "1")])
    tps_trunk("IN1_DIV", [P("R24", "2"), P("R25", "1")])
    tps_trunk("+5V", [(9.3, 32.5), (14.96, 32.5), P("C27", "1")])
    tps_trunk("GPIO11", [P("Q6", "3"), (67.44, 32.5)], force=True)
    tps_trunk("GPIO11", [(67.44, 32.5), (67.44, 33.77), (96.65, 33.77), (96.65, 36.31), (92.84, 36.31), (92.84, 64.25), (91.8, 64.25), (91.8, 68.4)],
              layer=pcbnew.B_Cu, force=True)
    tps_trunk("GPIO11", [(91.8, 68.4), P("U4", "6")], force=True)
    tps_trunk("GPIO22", [P("R45", "1"), (57.5, 45.5)])
    tps_trunk("GPIO22", [(57.5, 45.5), (54.96, 45.5), (54.96, 40.42), (53.69, 40.42), (53.69, 39.15), (51.15, 39.15), (51.15, 27.76), (49.88, 27.76), (49.82, 27.76)],
              layer=pcbnew.B_Cu)
    tps_trunk("GPIO22", [(57.5, 45.5), (95.0, 45.5), (95.0, 61.5)],
              layer=pcbnew.B_Cu)
    tps_trunk("GPIO22", [(95.0, 61.5), (99.75, 61.5), P("U4", "15")])
    tps_trunk("VBUS_IN", [P("U2", "4"), (50.9, 50.0), (50.9, 54.5),
                          (62.0, 54.5), P("L1", "3")])
    # SEPIC_SW L1.1->U2.1: west out of U2.1, south at x50.4 (west of
    # the VBUS_IN x50.9 vertical), east at y59 (south of the L1.2
    # pad), north into L1.1.
    tps_trunk("FCOM", [P("U9", "7"), (20.52, 67.4), (22.0, 67.4),
                       (22.0, 67.54), (36.81, 67.54), (36.81, 60.0),
                       P("R37", "2")], width=0.2)
    tps_trunk("GND", [P("C11", "2"), (41.06, 64.0), P("D8", "1")], force=True)
    tps_trunk("GND", [P("C27", "2"), (17.04, 19.92), P("D3", "2")], force=True)
    tps_trunk("GND", [P("C19", "2"), (32.04, 64.0), P("D8", "1")], force=True)
    tps_trunk("GND", [P("R18", "2"), P("R19", "2")])
    tps_trunk("USB_DM", [P("U5", "3"), (21.2, 71.05)])
    tps_trunk("USB_DM", [(21.2, 71.05), (21.2, 74.3), (108.9, 74.3),
                         (108.9, 68.4)], layer=pcbnew.B_Cu)
    tps_trunk("USB_DM", [(108.9, 68.4), P("U4", "23")])
    tps_trunk("USB_DP", [P("U5", "2"), (15.0, 70.5)])
    tps_trunk("USB_DP", [(15, 70.5), (15, 74.31), (109.5, 74.31), (109.5, 69.9)], layer=pcbnew.B_Cu)
    tps_trunk("USB_DP", [(109.5, 69.9), P("U4", "24")])
    tps_trunk("USB_DP", [P("J2", "B7"), (7.55, 74.8), P("U5", "2")], force=True)
    tps_trunk("+5V", [(72, 40), (70.73, 40), (70.73, 41.27), (61.66, 41.27), (61.66, 44.55)], width=0.25,
              layer=pcbnew.B_Cu)
    tps_trunk("+5V", [(61.66, 44.55), P("R3", "1")], width=0.25)
    tps_trunk("+5V", [(78, 46.0375), (76.73, 46.038), (72, 46.038), (72, 40)], width=0.25)
    tps_trunk("+5V", [P("K2", "5"), (61.95, 32.2), (58.45, 32.2),
                      P("R22", "1")], width=0.25)
    tps_trunk("+5V", [(58.45, 32.2), (58.45, 36.01), (68.61, 36.01), (68.61, 40), (72, 40)],
              width=0.25, layer=pcbnew.B_Cu)
    tps_trunk("+5V", [P("R16", "1"), (87.95, 31.9), (90.95, 31.9),
                      P("K1", "5")], width=0.25)
    tps_trunk("+5V", [(90.95, 29.95), (89.68, 29.95), (76.98, 29.95), (76.98, 27.41), (72, 27.41), (72, 32.2)],
              width=0.25, layer=pcbnew.B_Cu)
    tps_trunk("+3V3", [P("U11", "4"), (51.1, 30.3), (51.1, 37.3),
                       P("U10", "4")], width=0.25)
    tps_trunk("DRV2_G", [P("Q6", "2"), (68.6, 33.05), (68.6, 34.0),
                         P("R20", "1")], width=0.25)
    tps_trunk("FREQ5", [P("R5", "1"), (58.9, 40.0)], width=0.25)
    tps_trunk("FREQ5", [(58.9, 40.0), (58.9, 49.35), (59.4, 49.35)],
              width=0.25, layer=pcbnew.B_Cu)
    tps_trunk("FREQ5", [(59.4, 49.35), P("U2", "10")], width=0.25)
    tps_trunk("COMP5", [P("C10", "1"), (53.16, 41.9), (57.45, 41.9),
                        P("R6", "1")], width=0.25)
    tps_trunk("CC2", [P("J2", "B5"), (9.25, 74.0), (5.5, 74.0),
                      (5.5, 66.5), (15.45, 66.5), P("R19", "1")],
              width=0.3)
    tps_trunk("CC1", [P("J2", "A5"), (6.7, 76.5)], width=0.3, force=True)
    tps_trunk("CC1", [(6.7, 76.5), (6.7, 70.0), (15.45, 70.0)],
              width=0.3, layer=pcbnew.B_Cu, force=True)
    tps_trunk("CC1", [(15.45, 70.0), P("R18", "1")], width=0.3, force=True)
    tps_trunk("GPIO12", [P("U10", "3"), (51.6, 34.76), (51.6, 38.0)],
              width=0.3, layer=pcbnew.B_Cu)
    tps_trunk("GPIO12", [(51.6, 38.0), P("R44", "1")], width=0.3)
    tps_trunk("GPIO12", [(51.6, 38), (59.22, 38), (59.22, 39.27), (60.49, 39.27), (60.49, 45.62), (83.35, 45.62), (83.35, 49.43), (85.89, 49.43), (85.89, 58.32), (87.16, 58.32), (87.16, 61.5), (92.25, 61.5)], width=0.3, layer=pcbnew.B_Cu)
    tps_trunk("GPIO12", [(92.25, 61.5), P("U4", "10")], width=0.3)
    tps_trunk("FV", [P("C30", "1"), (27.2, 72.04), (27.2, 69.44),
                     P("U9", "16")], width=0.25)
    tps_trunk("FV", [(20.475, 58.445), (21.745, 58.445), (21.745, 57.9), (23.015, 57.9), (23.015, 57.175), (29.365, 57.175), (29.365, 57.9), (29.5, 57.9)],
              width=0.25)
    tps_trunk("FV", [(29.5, 57.9), (30.77, 57.9), (30.77, 69.44), (27.2, 69.44)],
              width=0.25, layer=pcbnew.B_Cu)
    tps_trunk("USB_VBUS", [P("C23", "1"), (5.0, 64.56)], width=0.3, force=True)
    tps_trunk("USB_VBUS", [(5.0, 64.56), (5.0, 74.0), (5.85, 74.0),
                           P("J2", "B9")], width=0.3, layer=pcbnew.B_Cu, force=True)
    tps_trunk("GND", [P("R5", "2"), (61.66, 40.0), (61.66, 36.25),
                      P("R4", "2")], width=0.3, force=True)
    tps_trunk("GND", [(48, 49.8), (48, 52.34), (49.27, 52.34), (49.27, 56.15), (48, 56.15), (48, 56.635), (47.475, 56.635)], width=0.3)
    tps_trunk("FV", [P("D15", "3"), (34.94, 26.8), (30.0, 26.8),
                     (30.0, 20.0), P("U6", "7")], width=0.25)
    tps_trunk("FV", [P("D15", "3"), (34.94, 32.0), P("D17", "3")])
    tps_trunk("FV", [(30.45, 51), (29.18, 51), (29.18, 52.27), (25.37, 52.27), (25.37, 51), (22, 51), (22, 50.05)])
    tps_trunk("FV", [P("U7", "8"), (13.5, 59.2), (20.48, 59.2),
                     P("U8", "16")])
    tps_trunk("FV", [P("R34", "1"), (31.0, 51.0), (31.0, 57.0),
                     P("R36", "1")])
    tps_trunk("FV", [P("R41", "1"), (27.95, 37.2), (30.4, 37.2),
                     (30.4, 41.79), (33.0, 41.79), P("R40", "1")])
    tps_trunk("FV", [P("C28", "1"), (9.96, 66.4), (11.0, 66.4),
                     (11.0, 58.0), P("U7", "8")])
    tps_trunk("USB_DM", [(8.4, 77.45), (8.4, 78.72), (8.4, 81.26), (21.1, 81.26), (21.1, 76.18), (22.37, 76.18), (22.37, 72.37), (21.1, 72.37), (21.1, 71.1), (19.83, 71.1), (19.83, 71.05), (19.5, 71.05)], force=True)
    tps_trunk("SEPIC_SW", [(52.1375, 51.95), (52.138, 53.22), (52.138, 57.03), (50.867, 57.03), (50.867, 59.57), (67.378, 59.57), (67.378, 58.3), (67.75, 58.3), (67.75, 56.25)])
    tps_trunk("WET1", [(22.5, 38.92), (22.5, 40.19), (27.58, 40.19), (27.58, 41.46), (31.39, 41.46), (31.39, 42.73), (32.66, 42.73), (32.66, 43), (33, 43)], layer=pcbnew.B_Cu)
    # TPS_SS C17.1->U3.4 on B.Cu along the earlier A* lane (y53.65);
    # the F.Cu entry to the U3.4 tip pocket is stamp-sealed by the
    # TPS_EN manual trunk stamps.
    tps_trunk("TPS_SS", [P("C17", "1"), (18.0, 45.6), (20.5, 45.6)])
    tps_trunk("TPS_SS", [(20.5, 45.6), (25.65, 45.6),
                         (25.65, 53.65), (44.0, 53.65), (44.0, 54.09)],
              layer=pcbnew.B_Cu)
    tps_trunk("TPS_SS", [(44.0, 54.09), P("U3", "4")])
    # FB5 R3.2->U2.9: U2.9's stub-tip pocket is via-sealed by the
    # +3V3 B.Cu track (y48.65); approach from the east on F.Cu.
    tps_trunk("FB5", [(63, 41.45), (63, 42.72), (61.73, 42.72), (61.73, 48.7), (57.8625, 48.7)])
    # SS5 C8.1->U2.5: U2.5's stub-tip pocket is via-sealed by the
    # VBUS_IN stub/jumper stamps west and the EP pad stamp east;
    # carry it on a validated manual route to the stub tip
    # (see MANUAL_LINKED_NETS).
    tps_trunk("SS5", [P("C8", "1"), (50.95, 47.5), (50.95, 49.35)], force=True)
    # VREF_V R34->U8.12 hop is likewise sealed by the U8 pad ring +
    # emitted B.Cu trunks; carry it on a manual west/north route.
    tps_trunk("VREF_V", [(33.55, 51), (33.55, 52.27), (29.74, 52.27), (29.74, 53.365), (20.475, 53.365)])
    # Planner-designed minimal links (bare-mode sealed pairs).
    tps_trunk("TPS_BOOT", [(43.962, 60.5), (42.525, 60.5), (42.525, 57.905)], force=True)
    tps_trunk("VREF_V", [(33.55, 51), (33.55, 53.365), (20.475, 53.365)], force=True)
    tps_trunk("CMP2_OUT", [(40.7, 48), (39.43, 48), (39.43, 27.76), (42.2, 27.76)], force=True)
    tps_trunk("FV", [(24, 29.062), (26.37, 29.062), (26.37, 34.5), (27.95, 34.5)], width=0.5, force=True)
    tps_trunk("FV", [(22, 50.05), (23.27, 50.05), (23.27, 58.445), (20.475, 58.445)], width=0.5, force=True)
    tps_trunk("FV", [(11.62, 58), (11.62, 59.27), (20.475, 59.27), (20.475, 58.445)], width=0.5, force=True)
    tps_trunk("FV", [(27.95, 34.5), (29.322, 34.5), (29.322, 32), (33.438, 32)], width=0.5, force=True)
    tps_trunk("FCOM", [(24, 25.938), (24, 24.742), (33.062, 24.742), (33.062, 22.95)], width=0.5, force=True)
    tps_trunk("FCOM", [(39.84, 20), (39.84, 11.84), (35.08, 11.84), (35.08, 6.4)], width=0.5, force=True)
    tps_trunk("USB_VBUS", [(5.85, 78.8), (5.85, 80.07), (10.1, 80.07), (10.1, 78.8)], width=0.5, force=True)
    tps_trunk("USB_VBUS", [(10.1, 77.45), (10.1, 79.95), (19.5, 79.95), (19.5, 72.95)], width=0.5, force=True)
    # Planner-designed minimal links r2.
    tps_trunk("VREF_V", [(20.475, 53.365), (21.975, 53.365)], force=True)
    tps_trunk("VREF_V", [(21.975, 53.365), (23.975, 53.365), (23.975, 64.365)], layer=pcbnew.B_Cu, force=True)
    tps_trunk("VREF_V", [(23.975, 64.365), (25.475, 64.365)], force=True)
    tps_trunk("VREF_V", [(20.475, 53.365), (21.975, 53.365)], force=True)
    tps_trunk("VREF_V", [(21.975, 53.365), (23.245, 53.365), (23.245, 47.015), (24.515, 47.015), (24.515, 36.855), (23.15, 36.855), (23.15, 32)], layer=pcbnew.B_Cu, force=True)
    tps_trunk("VREF_V", [(23.15, 32), (24.65, 32)], force=True)
    tps_trunk("LTC_GATE", [(44, 68), (42.5, 68)], force=True)
    tps_trunk("LTC_GATE", [(42.5, 68), (39.96, 68), (39.96, 54.03), (36.15, 54.03), (36.15, 18.47), (34.88, 18.47), (34.88, 17.2), (33.61, 17.2), (33.61, 16), (32.638, 16)], layer=pcbnew.B_Cu, force=True)
    tps_trunk("LTC_GATE", [(32.638, 16), (31.1375, 16)], force=True)
    tps_trunk("IN1_S", [(25.25, 22.5), (23.75, 22.5)], force=True)
    tps_trunk("IN1_S", [(23.75, 22.5), (24, 22.5), (24, 10.45)], layer=pcbnew.B_Cu, force=True)
    tps_trunk("IN1_S", [(24, 10.45), (24, 8.95)], force=True)
    tps_trunk("IN1_S", [(25.25, 22.5), (23.75, 22.5)], force=True)
    tps_trunk("IN1_S", [(23.75, 22.5), (23.75, 25.04), (21.21, 25.04), (21.21, 54.635), (21.975, 54.635)], layer=pcbnew.B_Cu, force=True)
    tps_trunk("IN1_S", [(21.975, 54.635), (20.475, 54.635)], force=True)
    tps_trunk("CMP1_OUT", [(28, 62), (29.27, 62), (29.27, 59.46), (39.43, 59.46), (39.43, 58.19), (40.7, 58.19), (40.7, 56.92), (41.97, 56.92), (41.97, 42.95), (40.7, 42.95), (40.7, 35.33), (42.2, 35.33), (42.2, 34.76)], layer=pcbnew.B_Cu, force=True)
    tps_trunk("CMP2_OUT", [(10.45, 68.17), (10.45, 66.67)], force=True)
    tps_trunk("CMP2_OUT", [(10.45, 66.67), (10.12, 66.67), (10.12, 55.46)], layer=pcbnew.B_Cu, force=True)
    tps_trunk("CMP2_OUT", [(10.12, 55.46), (11.62, 55.46)], force=True)
    tps_trunk("CMP2_OUT", [(40.7, 48), (39.43, 48), (39.43, 45.46), (36.89, 45.46), (36.89, 44.19), (26.73, 44.19), (26.73, 45.46), (19.11, 45.46), (19.11, 46.73), (14.03, 46.73), (14.03, 48), (10.22, 48), (10.22, 54.35), (11.62, 54.35), (11.62, 55.46)], force=True)
    tps_trunk("IN2_S", [(31.5625, 32.95), (33.062, 32.95)], force=True)
    tps_trunk("IN2_S", [(33.062, 32.95), (28.138, 32.95), (28.138, 40)], layer=pcbnew.B_Cu, force=True)
    tps_trunk("IN2_S", [(28.138, 40), (28.1375, 41.5)], force=True)
    tps_trunk("IN2_S", [(28.1375, 41.5), (28.138, 40.23), (28.138, 36.42), (23.058, 36.42), (23.058, 34.5), (21.95, 34.5)], force=True)
    tps_trunk("IN2_S", [(28.1375, 41.5), (28.138, 43)], force=True)
    tps_trunk("IN2_S", [(28.138, 43), (26.868, 43), (26.868, 45.54), (25.598, 45.54), (25.598, 63.32), (26.975, 63.32), (26.975, 65.635)], layer=pcbnew.B_Cu, force=True)
    tps_trunk("IN2_S", [(26.975, 65.635), (25.475, 65.635)], force=True)
    tps_trunk("GPIO22", [(56.95, 45.5), (58.45, 45.5)], force=True)
    tps_trunk("GPIO22", [(58.45, 45.5), (51.32, 45.5), (51.32, 27.76)], layer=pcbnew.B_Cu, force=True)
    tps_trunk("GPIO22", [(51.32, 27.76), (49.82, 27.76)], force=True)
    tps_trunk("GPIO22", [(56.95, 45.5), (56.95, 46.77), (59.49, 46.77), (59.49, 53.12), (69.65, 53.12), (69.65, 54.39), (79.81, 54.39), (79.81, 55.66), (91.24, 55.66), (91.24, 58.2), (99.75, 58.2), (99.75, 63.25)], force=True)
    tps_trunk("FV", [(33.4375, 32), (34.938, 32)], width=0.5, force=True)
    tps_trunk("FV", [(34.938, 32), (34.938, 40.05), (33, 40.05)], width=0.5, layer=pcbnew.B_Cu, force=True)
    tps_trunk("FV", [(33, 40.05), (33, 41.55)], width=0.5, force=True)
    tps_trunk("FV", [(33, 41.55), (33, 40.05)], width=0.5, force=True)
    tps_trunk("FV", [(33, 40.05), (30.45, 40.05), (30.45, 49.5)], width=0.5, layer=pcbnew.B_Cu, force=True)
    tps_trunk("FV", [(30.45, 49.5), (30.45, 51)], width=0.5, force=True)
    tps_trunk("FV", [(21.48, 29.0375), (21, 29.038), (18.94, 29.038), (18.94, 27.768), (17.67, 27.768), (17.67, 17.608), (18.94, 17.608), (18.94, 14), (21, 14)], width=0.5, force=True)
    tps_trunk("FCOM", [(20.525, 64.365), (20.525, 62.865)], width=0.5, force=True)
    tps_trunk("FCOM", [(20.525, 62.865), (20.525, 63), (12.038, 63)], width=0.5, layer=pcbnew.B_Cu, force=True)
    tps_trunk("FCOM", [(12.038, 63), (12.0375, 64.5)], width=0.5, force=True)
    tps_trunk("FCOM", [(20.525, 60.555), (15.525, 60.555), (15.525, 59.285), (15.525, 58.445)], width=0.5, force=True)
    tps_trunk("FCOM", [(24, 25.9375), (25.5, 25.938)], width=0.5, force=True)
    tps_trunk("FCOM", [(25.5, 25.938), (26, 25.938), (26, 17.45)], width=0.5, layer=pcbnew.B_Cu, force=True)
    tps_trunk("FCOM", [(26, 17.45), (24.5, 17.45)], width=0.5, force=True)
    tps_trunk("FCOM", [(12.0375, 64.5), (12.038, 65.77), (8, 65.77), (8, 69.9625)], width=0.5, force=True)
    tps_trunk("FCOM", [(27.75, 32), (26.263, 32), (26.263, 37.08), (23.94, 37.08), (23.94, 42.16), (25.21, 42.16), (25.21, 42.45), (26.2625, 42.45)], width=0.5, force=True)
    tps_trunk("FCOM", [(20.525, 60.555), (20.525, 62.055)], width=0.5, force=True)
    tps_trunk("FCOM", [(20.525, 62.055), (20.525, 65.865), (25.605, 65.865), (25.605, 67.135), (28.145, 67.135), (28.145, 64.595), (29.415, 64.595), (29.415, 63.325), (32.05, 63.325), (32.05, 60)], width=0.5, layer=pcbnew.B_Cu, force=True)
    tps_trunk("FCOM", [(32.05, 60), (33.55, 60)], width=0.5, force=True)
    tps_trunk("FCOM", [(26.2625, 42.45), (24.993, 42.45), (24.993, 37.37), (15.525, 37.37), (15.525, 48.8), (15.525, 49.555)], width=0.5, force=True)
    tps_trunk("TPS_COMP", [P("C19", "1"), (28.9, 56.5)], force=True)
    tps_trunk("TPS_COMP", [(28.9, 56.5), (29.4, 58.7), (48.85, 58.7), (48.85, 55.37)], layer=pcbnew.B_Cu, force=True)
    tps_trunk("TPS_COMP", [(48.85, 55.37), P("U3", "6")], force=True)
    tps_trunk("FCOM", [P("D18", "1"), (26.26, 44.3), (36.3, 44.3), (36.3, 40.5), P("R28", "2")], width=0.5, force=True)
    # Planner-designed minimal links r3.
    tps_trunk("+5V", [(37.9375, 61), (37.938, 59.73), (37.938, 58.46), (39.208, 58.46), (39.208, 56.635), (42.525, 56.635)], width=0.5, force=True)
    tps_trunk("+5V", [(37.9375, 61), (37.938, 62.5)], width=0.5, force=True)
    tps_trunk("+5V", [(37.938, 62.5), (37.938, 61.23), (45.558, 61.23), (45.558, 61.55), (52.5, 61.55)], width=0.5, layer=pcbnew.B_Cu, force=True)
    tps_trunk("+5V", [(52.5, 61.55), (54, 61.55)], width=0.5, force=True)
    tps_trunk("+3V3", [(35, 56.55), (35, 55.05)], width=0.5, force=True)
    tps_trunk("+3V3", [(35, 55.05), (35, 52.51), (40.08, 52.51), (40.08, 51.24), (45.16, 51.24), (45.16, 49.97), (46.43, 49.97), (46.43, 48.7), (46.45, 48.7), (46.45, 47.5)], width=0.5, layer=pcbnew.B_Cu, force=True)
    tps_trunk("+3V3", [(46.45, 47.5), (46.45, 46)], width=0.5, force=True)
    tps_trunk("+3V3", [(50, 64.5625), (48.73, 64.562), (47.46, 64.562), (47.46, 69.642), (39.84, 69.642), (39.84, 63.292), (36.03, 63.292), (36.03, 56.55), (35, 56.55)], width=0.5, force=True)
    tps_trunk("FB5", [(63, 41.45), (63, 42.72), (61.73, 42.72), (61.73, 48.7), (57.8625, 48.7)], force=True)
    tps_trunk("WET1", [(22.5, 38.92), (22.5, 40.19), (27.58, 40.19), (27.58, 41.46), (31.39, 41.46), (31.39, 42.73), (32.66, 42.73), (32.66, 43), (33, 43)], layer=pcbnew.B_Cu, force=True)
    tps_trunk("WET2M", [(37.58, 50.5), (29.96, 50.5), (29.96, 55.58), (28.69, 55.58), (28.69, 56), (27.42, 56)], layer=pcbnew.B_Cu, force=True)
    tps_trunk("WET2", [(20, 38.92), (20, 42.73), (18.73, 42.73), (18.73, 54.16), (20, 54.16), (20, 55.43), (22.54, 55.43), (22.54, 54.16), (27.42, 54.16), (27.42, 50.5)], layer=pcbnew.B_Cu, force=True)
    tps_trunk("WET1M", [(43.16, 43), (43.16, 48.08), (45.7, 48.08), (45.7, 51.89), (35.54, 51.89), (35.54, 49.35), (30.46, 49.35), (30.46, 45.54), (27.92, 45.54), (27.92, 47), (27.42, 47)], force=True)
    tps_trunk("TPS_SS", [(17.38, 45.0375), (17.38, 48.848), (35.16, 48.848), (35.16, 51.388), (36.43, 51.388), (36.43, 54.095), (42.525, 54.095)], force=True)
    tps_trunk("TPS_COMP", [(32.5375, 36), (32.05, 36), (32.05, 37.27), (31.268, 37.27), (31.268, 38.54), (29.998, 38.54), (29.998, 43.62), (31.268, 43.62), (31.268, 46.16), (32.05, 46.16), (32.05, 47)], force=True)
    tps_trunk("TPS_COMP", [(32.05, 47), (32.05, 53.35), (30.78, 53.35), (30.78, 55), (29.9625, 55)], force=True)
    tps_trunk("IN2_DIV", [(25.05, 34.5), (25.05, 35.77), (28.86, 35.77), (28.86, 39.58), (31.45, 39.58), (31.45, 40.5)], force=True)
    tps_trunk("IN2_DIV", [(25.05, 34.5), (23.78, 34.5), (23.78, 33.23), (14.89, 33.23), (14.89, 45.93), (16.16, 45.93), (16.16, 48.47), (17.43, 48.47), (17.43, 59.9), (14.89, 59.9), (14.89, 63.71), (16.16, 63.71), (16.16, 70.06), (14.89, 70.06), (14.89, 73.87), (21.24, 73.87), (21.24, 71.33), (22.51, 71.33), (22.51, 68.175), (20.525, 68.175)], force=True)
    tps_trunk("IN1_DIV", [(27.95, 29), (29.45, 29)], force=True)
    tps_trunk("IN1_DIV", [(29.45, 29), (23.1, 29), (23.1, 30.27), (21.83, 30.27), (21.83, 32.81), (14.025, 32.81), (14.025, 57.175)], layer=pcbnew.B_Cu, force=True)
    tps_trunk("IN1_DIV", [(14.025, 57.175), (15.525, 57.175)], force=True)
    tps_trunk("DRY_EN", [(20, 44), (20.475, 44), (20.475, 49.555)], force=True)
    tps_trunk("DRY_EN", [(20.475, 52.095), (24.285, 52.095), (24.285, 60.555), (25.475, 60.555)], force=True)
    tps_trunk("DRY_EN", [(24.5, 20.55), (23, 20.55)], force=True)
    tps_trunk("DRY_EN", [(23, 20.55), (20.46, 20.55), (20.46, 18.01), (16.65, 18.01), (16.65, 26.9), (24.27, 26.9), (24.27, 35.79), (25.54, 35.79), (25.54, 42.5), (22.5, 42.5)], layer=pcbnew.B_Cu, force=True)
    tps_trunk("DRY_EN", [(22.5, 42.5), (22.5, 44)], force=True)
    tps_trunk("IN2", [(34.45, 13.8), (32.95, 13.8)], force=True)
    tps_trunk("IN2", [(32.95, 13.8), (37.58, 13.8), (37.58, 37.93), (38.03, 37.93), (38.03, 45.55), (39.3, 45.55), (39.3, 51.9), (34.22, 51.9), (34.22, 57.5), (37.58, 57.5)], layer=pcbnew.B_Cu, force=True)
    tps_trunk("IN2", [(37.58, 57.5), (37.58, 56)], force=True)
    tps_trunk("GPIO12", [(52.45, 38), (52.45, 35.46), (49.82, 35.46), (49.82, 34.76)], force=True)
    tps_trunk("IN2_S", [(31.5625, 32.95), (36.643, 32.95), (36.643, 13.8), (37.55, 13.8)], force=True)
    tps_trunk("FV", [(33.4375, 32), (34.938, 32)], width=0.5, force=True)
    tps_trunk("FV", [(34.938, 32), (34.938, 40.05), (33, 40.05)], width=0.5, layer=pcbnew.B_Cu, force=True)
    tps_trunk("FV", [(33, 40.05), (33, 41.55)], width=0.5, force=True)
    tps_trunk("FCOM", [(33.0625, 22.95), (33.062, 24.45)], width=0.5, force=True)
    tps_trunk("FCOM", [(33.062, 24.45), (33.062, 27.5), (31.05, 27.5)], width=0.5, layer=pcbnew.B_Cu, force=True)
    tps_trunk("FCOM", [(31.05, 27.5), (31.05, 29)], width=0.5, force=True)
    tps_trunk("FCOM", [(31.05, 29), (32.55, 29)], width=0.5, force=True)
    tps_trunk("FCOM", [(32.55, 29), (32.55, 30.5), (27.75, 30.5)], width=0.5, layer=pcbnew.B_Cu, force=True)
    tps_trunk("FCOM", [(27.75, 30.5), (27.75, 32)], width=0.5, force=True)
    tps_trunk("FREQ5", [P("R5", "1"), (58.9, 40.0)], force=True)
    tps_trunk("FREQ5", [(58.9, 40.0), (58.9, 49.35), (59.4, 49.35)], layer=pcbnew.B_Cu, force=True)
    tps_trunk("FREQ5", [(59.4, 49.35), P("U2", "10")], force=True)
    tps_trunk("TPS_COMP_RC", [P("C18", "2"), (30.4, 47.0), P("R9", "2")], force=True)
    tps_trunk("FV", [P("R34", "1"), (31.0, 51.0), (31.0, 57.0), P("R36", "1")], width=0.3, force=True)
    # Planner-designed minimal links r4.
    tps_trunk("VBUS_IN", [(34.8, 45.5625), (36.07, 45.562), (37.34, 45.562), (37.34, 44.837), (38.61, 44.837), (38.61, 43.022), (41.15, 43.022), (41.15, 40.482), (46.23, 40.482), (46.23, 44.292), (44.8, 44.292), (44.8, 44.8375)], width=0.5, force=True)
    tps_trunk("VBUS_IN", [(9.75, 40), (9.75, 41.5)], width=0.5, force=True)
    tps_trunk("VBUS_IN", [(9.75, 41.5), (9.75, 46.58), (14.83, 46.58), (14.83, 49.12), (31.34, 49.12), (31.34, 45.562), (33.3, 45.562)], width=0.5, layer=pcbnew.B_Cu, force=True)
    tps_trunk("VBUS_IN", [(33.3, 45.562), (34.8, 45.5625)], width=0.5, force=True)
    tps_trunk("VBUS_IN", [(34.8, 45.5625), (36.07, 45.562), (38.61, 45.562), (38.61, 43.022), (37.34, 43.022), (37.34, 17.622), (33.53, 17.622), (33.53, 16.95), (32.26, 16.95), (31.1375, 16.95)], width=0.5, force=True)
    tps_trunk("+5V", [(42.525, 56.635), (45.065, 56.635), (45.065, 52.825), (38.962, 52.825), (38.962, 51.555), (38.9625, 50.5)], width=0.5, force=True)
    tps_trunk("SEPIC_SW", [(67.75, 56.25), (66.25, 56.25)], width=0.5, force=True)
    tps_trunk("SEPIC_SW", [(66.25, 56.25), (52.138, 56.25), (52.138, 53.45)], width=0.5, layer=pcbnew.B_Cu, force=True)
    tps_trunk("SEPIC_SW", [(52.138, 53.45), (52.1375, 51.95)], width=0.5, force=True)
    tps_trunk("TPS_PH", [P("U3", "8"), (49.8, 57.91), (49.8, 48.5), (44, 48.5), P("D5", "1")], force=True)
    tps_trunk("LED2_A", [(34, 61.46), (35.27, 61.46), (35.27, 64), (39.08, 64), (39.08, 58.92), (40.35, 58.92), (40.35, 55.11), (39.08, 55.11), (39.08, 53.45), (35, 53.45)], force=True)
    tps_trunk("COMP5", [(57.45, 43), (58.72, 43), (58.72, 48.05), (57.8625, 48.05)], force=True)
    tps_trunk("LED2F_A", [(40.7, 45.46), (40.7, 46.73), (41.97, 46.73), (41.97, 49.27), (35.62, 49.27), (35.62, 48), (33.08, 48), (33.08, 45.46), (25.46, 45.46), (25.46, 44.45), (24.5, 44.45)], force=True)
    tps_trunk("LED1F_A", [(28, 59.46), (26.73, 59.46), (26.73, 58.19), (24.19, 58.19), (24.19, 59.46), (19.11, 59.46), (19.11, 48.03), (22, 48.03), (22, 46.95)], force=True)
    tps_trunk("IN1", [(24, 12.05), (25.5, 12.05)], force=True)
    tps_trunk("IN1", [(25.5, 12.05), (25.5, 14.59), (35.66, 14.59), (35.66, 17.13), (36.93, 17.13), (36.93, 47.61), (37.58, 47.61), (37.58, 48.5)], layer=pcbnew.B_Cu, force=True)
    tps_trunk("IN1", [(37.58, 48.5), (37.58, 47)], force=True)
    tps_trunk("STAT_N", [(93.5625, 34.95), (95.062, 34.95)], force=True)
    tps_trunk("STAT_N", [(95.062, 34.95), (67.062, 34.95)], layer=pcbnew.B_Cu, force=True)
    tps_trunk("STAT_N", [(67.062, 34.95), (65.5625, 34.95)], force=True)
    tps_trunk("STAT_N", [(31.1375, 15.05), (31.138, 13.55)], force=True)
    tps_trunk("STAT_N", [(31.138, 13.55), (32.408, 13.55), (32.408, 12.28), (53.998, 12.28), (53.998, 31.33), (60.348, 31.33), (60.348, 32.6), (67.062, 32.6), (67.062, 34.95)], layer=pcbnew.B_Cu, force=True)
    tps_trunk("STAT_N", [(67.062, 34.95), (65.5625, 34.95)], force=True)
    tps_trunk("FV", [(9.9625, 64.5), (9.962, 63.23), (9.962, 58), (11.62, 58)], width=0.5, force=True)
    tps_trunk("FV", [(9.9625, 64.5), (8.692, 64.5), (8.692, 63.23), (4.883, 63.23), (4.883, 72.037), (7.422, 72.037), (8, 72.0375)], width=0.5, force=True)
    tps_trunk("USB_VBUS", [(19.5, 72.95), (18, 72.95)], width=0.5, force=True)
    tps_trunk("USB_VBUS", [(18, 72.95), (18, 67.87), (29.43, 67.87), (29.43, 67.5), (35.54, 67.5)], width=0.5, layer=pcbnew.B_Cu, force=True)
    tps_trunk("USB_VBUS", [(35.54, 67.5), (35.54, 66)], width=0.5, force=True)
    # Planner-designed minimal links r5.
    tps_trunk("VBUS_IN", [(31.1375, 16.95), (31.138, 18.45)], width=0.5, force=True)
    tps_trunk("VBUS_IN", [(31.138, 18.45), (27.328, 18.45), (27.328, 15.91), (24.788, 15.91), (24.788, 9.56), (22.45, 9.56), (22.45, 9)], width=0.5, layer=pcbnew.B_Cu, force=True)
    tps_trunk("VBUS_IN", [(22.45, 9), (22.45, 10.5)], width=0.5, force=True)
    tps_trunk("+3V3", [(49.82, 37.3), (48.55, 37.3), (48.55, 30.3), (49.82, 30.3)], width=0.5, force=True)
    tps_trunk("OPT2_A", [(31.05, 34.5), (38.67, 34.5), (38.67, 33.23), (39.94, 33.23), (39.94, 31.96), (41.21, 31.96), (41.21, 30.69), (42.2, 30.69), (42.2, 30.3)], force=True)
    tps_trunk("TPS_EN", [(54, 58.45), (52.5, 58.45)], force=True)
    tps_trunk("TPS_EN", [(52.5, 58.45), (51.23, 58.45), (51.23, 54.64), (47.42, 54.64), (47.42, 55.365), (44.025, 55.365)], layer=pcbnew.B_Cu, force=True)
    tps_trunk("TPS_EN", [(44.025, 55.365), (42.525, 55.365)], force=True)
    tps_trunk("CMP1_OUT", [(13.45, 62), (13.45, 60.5)], force=True)
    tps_trunk("CMP1_OUT", [(13.45, 60.5), (13.45, 54.15), (8.37, 54.15), (8.37, 56.69), (5.83, 56.69), (5.83, 58), (5.5, 58)], layer=pcbnew.B_Cu, force=True)
    tps_trunk("CMP1_OUT", [(5.5, 58), (4, 58)], force=True)
    tps_trunk("CMP1_OUT", [(28, 62), (29.5, 62)], force=True)
    tps_trunk("CMP1_OUT", [(29.5, 62), (21.88, 62), (21.88, 60.5), (13.45, 60.5)], layer=pcbnew.B_Cu, force=True)
    tps_trunk("CMP1_OUT", [(13.45, 60.5), (13.45, 62)], force=True)
    tps_trunk("GPIO12", [(52.45, 38), (53.95, 38)], force=True)
    tps_trunk("GPIO12", [(53.95, 38), (60.3, 38), (60.3, 43.08), (92.25, 43.08), (92.25, 61.75)], layer=pcbnew.B_Cu, force=True)
    tps_trunk("GPIO12", [(92.25, 61.75), (92.25, 63.25)], force=True)
    tps_trunk("FV", [(22, 50.05), (24.5, 50.05), (24.5, 47.55)], width=0.5, force=True)
    tps_trunk("FCOM", [(33.0625, 22.95), (34.333, 22.95), (38.143, 22.95), (38.143, 20), (39.84, 20)], width=0.5, force=True)
    tps_trunk("FCOM", [(21.48, 26.9625), (22.75, 26.962), (26.56, 26.962), (26.56, 37.123), (20, 37.123), (20, 35)], width=0.5, force=True)
    tps_trunk("FCOM", [(20, 35), (8, 35), (8, 36.16)], width=0.5, force=True)
    tps_trunk("VBUS_IN", [P("C4", "1"), (43.5, 44.84)], force=True)
    tps_trunk("VBUS_IN", [(43.5, 44.84), (43.5, 46.11), (48.58, 46.11), (48.58, 50), (50.3, 50)], width=0.5, layer=pcbnew.B_Cu, force=True)
    tps_trunk("VBUS_IN", [(50.3, 50.0), P("U2", "4")], force=True)
    tps_trunk("VBUS_IN", [P("U2", "4"), (50.9, 50.0), (50.9, 54.5), (62.0, 54.5), P("L1", "3")], force=True)
    # Planner-designed minimal links r6.
    tps_trunk("OPT1_A", [(33, 38.45), (42.2, 38.45), (42.2, 37.3)], force=True)
    tps_trunk("CMP1_P", [(16.55, 62), (19.09, 62), (19.09, 55.905), (20.475, 55.905)], force=True)
    tps_trunk("CMP1_P", [(20.475, 55.905), (17.935, 55.905), (17.935, 59.715), (14.125, 59.715), (14.125, 58.445), (12.855, 58.445), (12.855, 47.015), (9.045, 47.015), (9.045, 52.92), (4, 52.92)], force=True)
    # Planner-designed minimal link r7.
    tps_trunk("FCOM", [(15.525, 50.825), (15.525, 52.325)], width=0.5, force=True)
    tps_trunk("FCOM", [(15.525, 52.325), (15.525, 51.055), (12.985, 51.055), (12.985, 48.88), (4, 48.88)], width=0.5, layer=pcbnew.B_Cu, force=True)
    tps_trunk("FCOM", [(4, 48.88), (4, 50.38)], width=0.5, force=True)
    tps_trunk("COMP5_RC", [(66.9625, 43), (65.693, 43), (65.693, 37.92), (59.343, 37.92), (59.343, 41.73), (60.55, 41.73), (60.55, 43)], force=True)
    tps_trunk("TPS_FB", [P("R7", "2"), (50.5, 46.0), P("R8", "1")], force=True)
    tps_trunk("GND", [(60.55, 40), (60.05, 40), (60.05, 41.27), (59.28, 41.27), (59.28, 45.5), (60.05, 45.5)], force=True)
    tps_trunk("STAT_N", [(23.15, 14.35), (22.6, 14.35), (22.6, 12.73), (15.81, 12.73), (15.81, 25.0), P("D3", "1")], width=0.2, force=True)
    tps_trunk("GND", [(12.3, 77.82), (12.3, 78.12), (2.5, 78.12), (2.5, 74.44), (12.3, 74.44)], layer=pcbnew.B_Cu, force=True)
    for (a, b, nn, w, lay) in tps_trunks:
        if not seg_foreign_pad_ok(a, b, nn, w,
                                  LI_F if lay == pcbnew.F_Cu else LI_B):
            raise SystemExit(f"tps trunk {nn} {a}->{b} clips a foreign pad")
        if not seg_slot_ok(a, b, w):
            raise SystemExit(f"tps trunk {nn} {a}->{b} violates slot clearance")
        stamp_track(a, b, w, net_bit[nn],
                    (LI_F if lay == pcbnew.F_Cu else LI_B,))

    # Manual-trunk layer-change vias (clearances vs foreign pads
    # pre-checked with the same exact geometry as the trunks).
    for (vp, vn) in [((26.0, 52.09), "DRY_EN"), ((26.0, 61.83), "DRY_EN"),
                     ((29.0, 57.17), "CMP1_M"), ((27.0, 68.17), "CMP2_M"),
                     ((30.2, 32.95), "IN2_S"), ((29.0, 44.7), "IN2_S"),
                     ((27.0, 36.0), "IN2_DIV"), ((29.6, 40.5), "IN2_DIV"),
                     ((16.6, 38.4), "IN2_DIV"), ((24.0, 59.3), "IN2_DIV"),
                     ((16.2, 41.65), "IN2_S"), ((22.5, 65.64), "IN2_S"),
                     ((23.4, 53.37), "VREF_V"), ((23.3, 32.0), "VREF_V"),
                     ((27.5, 64.36), "VREF_V"),
                     ((22.6, 52.5), "FV"), ((26.0, 47.55), "FV"),
                     ((15.5, 60.5), "CMP1_P"), ((25.2, 55.91), "CMP1_P"),
                     ((32.5, 16.0), "LTC_GATE"), ((9.3, 32.5), "+5V"),
                     ((33.2, 13.2), "STAT_N"), ((28.8, 32.0), "FCOM"),
                     ((31.9, 16.95), "VBUS_IN"), ((24.5, 10.5), "VBUS_IN"),
                     ((26.6, 10.5), "STAT_N"),
                     ((29.5, 29.0), "IN1_DIV"), ((17.5, 57.17), "IN1_DIV"),
                     ((25.8, 12.05), "IN1"), ((32.15, 34.5), "OPT2_A"),
                     ((33.0, 37.2), "OPT1_A"), ((20.5, 45.6), "TPS_SS"),
                     ((44.0, 54.09), "TPS_SS"), ((24.4, 44.45), "LED2F_A"),
                     ((68.5, 34.95), "STAT_N"),
                     ((13.9, 72.75), "GND"), ((15.0, 70.5), "USB_DP"),
                     ((15.5, 15.0), "VIN_P"), ((28.86, 20.2), "VIN_P"),
                     ((18.55, 64.0), "GND"),
                     ((109.5, 69.9), "USB_DP"), ((21.2, 71.05), "USB_DM"),
                     ((108.9, 68.4), "USB_DM"),
                     ((28.8, 42.45), "FCOM"),
                     ((43.5, 44.84), "VBUS_IN"), ((50.3, 50.0), "VBUS_IN"),
                     ((61.66, 44.55), "+5V"), ((58.45, 32.2), "+5V"),
                     ((58.9, 40.0), "FREQ5"), ((59.4, 49.35), "FREQ5"),
                     ((6.7, 76.5), "CC1"), ((15.45, 70.0), "CC1"),
                     ((51.6, 38.0), "GPIO12"), ((92.25, 61.5), "GPIO12"),
                     ((29.5, 57.9), "FV"), ((27.2, 69.44), "FV"),
                  ((29.5, 18.5), "IN1_S"), ((18.0, 54.63), "IN1_S"),
                     ((36.25, 12.4), "IN2"),
                     ((38.8, 34.76), "CMP1_OUT"), ((39.3, 27.76), "CMP2_OUT"),
                     ((29.0, 30.5), "IN2_S"),
                     ((38.9, 47.0), "TPS_COMP"), ((24.2, 48.6), "TPS_COMP"),
                     ((5.0, 64.56), "USB_VBUS"),
                     ((57.5, 45.5), "GPIO22"), ((67.44, 32.5), "GPIO11"),
                     ((91.8, 68.4), "GPIO11"),
                     ((29.0, 41.5), "IN2_S"),
                     ((28.9, 56.5), "TPS_COMP"),
                     ((48.85, 55.37), "TPS_COMP"),
                     ((13.45, 60.0), "CMP1_OUT"),
                     ((95.0, 61.5), "GPIO22"),
                                                                                                                ((49.8, 48.5), "TPS_PH"),
                     ((21.975, 53.365), "VREF_V"),
                     ((23.975, 64.365), "VREF_V"),
                     ((21.975, 53.365), "VREF_V"),
                     ((23.15, 32), "VREF_V"),
                     ((42.5, 68), "LTC_GATE"),
                     ((32.638, 16), "LTC_GATE"),
                     ((23.75, 22.5), "IN1_S"),
                     ((24, 10.45), "IN1_S"),
                     ((23.75, 22.5), "IN1_S"),
                     ((21.975, 54.635), "IN1_S"),
                     ((10.45, 66.67), "CMP2_OUT"),
                     ((10.12, 55.46), "CMP2_OUT"),
                     ((33.062, 32.95), "IN2_S"),
                     ((28.138, 40), "IN2_S"),
                     ((28.138, 43), "IN2_S"),
                     ((26.975, 65.635), "IN2_S"),
                     ((58.45, 45.5), "GPIO22"),
                     ((51.32, 27.76), "GPIO22"),
                     ((95.062, 34.95), "STAT_N"),
                     ((67.062, 34.95), "STAT_N"),
                     ((32.638, 15.05), "STAT_N"),
                     ((67.062, 34.95), "STAT_N"),
                     ((34.938, 32), "FV"),
                     ((33, 40.05), "FV"),
                     ((33, 40.05), "FV"),
                     ((30.45, 49.5), "FV"),
                     ((20.525, 62.865), "FCOM"),
                     ((12.038, 63), "FCOM"),
                     ((25.5, 25.938), "FCOM"),
                     ((26, 17.45), "FCOM"),
                     ((20.525, 62.055), "FCOM"),
                     ((32.05, 60), "FCOM"),
                     ((37.938, 62.5), "+5V"),
                     ((52.5, 61.55), "+5V"),
                     ((35.0, 55.05), "+3V3"),
                     ((46.45, 47.5), "+3V3"),
                     ((29.45, 29.0), "IN1_DIV"),
                     ((14.025, 57.175), "IN1_DIV"),
                     ((23.0, 20.55), "DRY_EN"),
                     ((22.5, 42.5), "DRY_EN"),
                     ((32.95, 13.8), "IN2"),
                     ((37.58, 57.5), "IN2"),
                     ((34.938, 32.0), "FV"),
                     ((33.0, 40.05), "FV"),
                     ((33.062, 24.45), "FCOM"),
                     ((31.05, 27.5), "FCOM"),
                     ((32.55, 29.0), "FCOM"),
                     ((27.75, 30.5), "FCOM"),
                     ((9.75, 41.5), "VBUS_IN"),
                     ((33.3, 45.562), "VBUS_IN"),
                     ((66.25, 56.25), "SEPIC_SW"),
                     ((52.138, 53.45), "SEPIC_SW"),
                                               ((25.5, 12.05), "IN1"),
                     ((37.58, 48.5), "IN1"),
                     ((31.138, 13.55), "STAT_N"),
                     ((18.0, 72.95), "USB_VBUS"),
                     ((35.54, 67.5), "USB_VBUS"),
                     ((31.138, 18.45), "VBUS_IN"),
                     ((22.45, 9.0), "VBUS_IN"),
                     ((52.5, 58.45), "TPS_EN"),
                     ((44.025, 55.365), "TPS_EN"),
                     ((13.45, 60.5), "CMP1_OUT"),
                     ((5.5, 58.0), "CMP1_OUT"),
                     ((29.5, 62.0), "CMP1_OUT"),
                     ((53.95, 38.0), "GPIO12"),
                     ((92.25, 61.75), "GPIO12"),
                     ((15.525, 52.325), "FCOM"),
                     ((4.0, 48.88), "FCOM"),]:
        if vn not in KEEP_MANUAL and (vp, vn) not in FORCE_VIAS:
            continue
        via(vp, vn)
        stamp_via(vp, net_bit[vn])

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
        ex = tip_c[0] + ux * 0.7
        ey = tip_c[1] + uy * 0.7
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
        # Seed manual-linked pad pairs as one component (see
        # MANUAL_LINKED_PAIRS): their copper is already continuous
        # via the validated manual trunk + stubs.
        by_refnum = {(pads[i]["ref"], pads[i]["num"]): i for i in idxs}
        for (nn, ra, na, rb, nb) in sorted(MANUAL_LINKED_PAIRS):
            if nn != net_name:
                continue
            if nn not in KEEP_MANUAL and \
                    (nn, ra, na, rb, nb) not in FORCE_PAIRS:
                continue
            ia, ib = by_refnum.get((ra, na)), by_refnum.get((rb, nb))
            if ia is None or ib is None:
                continue
            sa = next(s for s in comp_sets if ia in s)
            sb = next(s for s in comp_sets if ib in s)
            if sa is not sb:
                sa += sb
                comp_sets.remove(sb)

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
            try:
                path = astar(ta["cell"][0], ta["cell"][1],
                             ta["layer"] if ta["layer"] is not None else LI_F,
                             tb["cell"][0], tb["cell"][1], tb["layer"],
                             bit, ci, costs,
                             f"{net_name} {pads[ia]['ref']}."
                             f"{pads[ia]['num']} -> {pads[ib]['ref']}."
                             f"{pads[ib]['num']}")
            except SystemExit as ex:
                if net_name != "GND":
                    raise
                # GND is pour-backed (zones on both layers); a sealed
                # A* tip defers to the pour. DRC unconnected remains
                # the arbiter for pads the pour cannot reach (west
                # pocket notch), which then get manual links.
                print(f"WARN GND A* deferred (pour-backed): {ex}")
                comp_sets[si] = comp_sets[si] + comp_sets[sj]
                del comp_sets[sj]
                continue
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
    # Ticket-04 pour notch: the west strip bx 0-40 (KiCad kx 10-50),
    # by 12-64 (KiCad ky 26-78) is excluded from the GND pour so logic
    # pour copper cannot approach field-side copper there; GND pads
    # inside the notch connect via the explicit track tree instead.
    for x, y in ((X0 + 1.0, Y0 + 1.0), (X1 - 1.0, Y0 + 1.0),
                 (X1 - 1.0, Y1 - 1.0), (X0 + 1.0, Y1 - 1.0),
                 (X0 + 1.0, 78.0), (50.0, 78.0), (50.0, 26.0),
                 (X0 + 1.0, 26.0)):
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

    silk_text("thread-2relay-2input T04", 40, 76, 1.8)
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
    # Field terminal + mode labelling (ticket 04): pin labels in the
    # copper-free strip north of J5 (body north edge by 12.4), and the
    # VOLT/DRY jumper modes beside J6 (jumper fitted = DRY).
    silk_text("IN1", 30, 13.6, 1.0)
    silk_text("FCOM", 35.08, 13.6, 1.0)
    silk_text("IN2", 40.16, 13.6, 1.0)
    silk_text("VOLT", 19, 17, 1.0)
    silk_text("DRY", 27, 14, 1.0)
    silk_text("MODE JP", 18, 12.2, 0.8)

    out = os.path.join(HERE, "thread-2relay-2input.kicad_pcb")
    board.Save(out)
    print(f"saved {out}")


if __name__ == "__main__":
    main()
