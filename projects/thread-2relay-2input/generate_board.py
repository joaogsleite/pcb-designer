#!/usr/bin/env python3
"""Generate the thread-2relay-2input board (tickets 02-05).

Run with KiCad's bundled Python (see scripts/lib.sh find_bundled_python):
    source scripts/lib.sh
    "$(find_bundled_python)" projects/thread-2relay-2input/generate_board.py
    ./scripts/check.sh projects/thread-2relay-2input

Board: 110 x 80 mm (provisional ticket-01 outline retained), 2 layers,
1.6 mm FR-4 / 2 oz copper stackup (inserted explicitly after Save,
ticket 05), GND pour on B.Cu plus an explicit GND track tree.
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
    "U1": (28.01, 17.3, 0), "U2": (57.04, 50.04, 0), "U3": (47.33, 56.28, 0),
    "U4": (99, 73, 0), "U5": (18.12, 76.42, 0),
    "Q1": (8.57, 14.31, 0), "Q2": (44.26, 69.63, 270), "Q3": (31.79, 72.1, 0),
    "Q4": (94.43, 34.2, 0), "Q5": (105, 34.05, 0),
    "Q6": (66.6, 33.97, 0), "Q7": (76.43, 33.94, 0),
    "D1": (22.14, 3.9, 0), "D2": (1.63, 19.03, 270), "D3": (15.26, 26.32, 270),
    "D4": (76.29, 63.3, 0), "D5": (48.92, 49.7, 0), "D6": (96.23, 40.08, 0),
    "D7": (90.02, 40.33, 270), "D8": (36.05, 67.19, 270),
    "D9": (72.15, 39.93, 0), "D10": (66.92, 39.73, 270),
    "K1": (89, 24, 0), "K2": (60, 24, 0), "L1": (69.18, 52, 0), "L2": (59.98, 65.06, 0),
    "SW1": (71.02, 73.51, 0), "SW2": (58.75, 76.45, 0),
    "TP1": (96.34, 55.92, 0), "TP2": (99.71, 55.92, 0), "TP3": (92.82, 56.12, 0),
    "R1": (10.59, 22.45, 270), "R2": (23.22, 13.68, 0), "R3": (63.32, 41.23, 270),
    "R4": (63.04, 36, 270), "R5": (59.33, 39.76, 0), "R6": (59.15, 42.48, 0),
    "R7": (48.39, 46.49, 0), "R8": (49.81, 41.95, 270), "R9": (36.97, 37.43, 180),
    "R10": (52.56, 60.41, 270), "R11": (54.5, 55.4, 270), "R12": (83.34, 73.97, 270),
    "R13": (105.01, 58.42, 0), "R14": (100.17, 34.11, 0), "R15": (84.13, 33.91, 0),
    "R16": (89.55, 33.73, 0), "R17": (42.1, 54.68, 270), "R18": (16.34, 71.49, 0),
    "R19": (16.58, 61.06, 0),
    "R20": (71.49, 33.94, 0), "R21": (54.02, 39.84, 0), "R22": (59.03, 33.84, 0),
    "C1": (7.05, 39.78, 0), "C2": (69.73, 66.31, 0), "C3": (33.12, 43.72, 0),
    "C4": (47.07, 43.01, 270), "C5": (78.05, 57.12, 270), "C6": (79.01, 51.57, 270),
    "C7": (78.68, 44.89, 270), "C8": (53.93, 46.07, 0), "C9": (67.89, 42.44, 0),
    "C10": (54.22, 42.9, 0), "C11": (38.17, 61.89, 0), "C12": (41.22, 49.13, 0),
    "C13": (44.7, 60.62, 0), "C14": (50.95, 67.48, 270), "C15": (57.32, 56.88, 270),
    "C16": (69.74, 62.24, 0), "C17": (20.38, 46.53, 270), "C18": (31.18, 36.65, 180),
    "C19": (27.97, 58.96, 0), "C20": (82.31, 57.73, 0), "C21": (87.93, 57.99, 0),
    "C22": (74.53, 59.65, 0), "C23": (5.72, 62.64, 270), "C24": (43.85, 13.68, 0),
    # ticket 04: Field Inputs
    "J5": (30, 6.4, 0), "J6": (21.02, 10.47, 0),
    "U6": (50, 20, 180), "U7": (2.9, 57.73, 0),
    "U8": (17.34, 54.1, 0), "U9": (23.27, 66.77, 0),
    "U10": (42.2, 37.3, 0), "U11": (42.2, 30.3, 0),
    "D11": (19.46, 25.1, 270), "D12": (23.17, 42.97, 270), "D13": (20.47, 43.19, 270),
    "D14": (20.47, 35.56, 270),
    "D15": (37.81, 26.94, 0), "D16": (27.52, 25.48, 0),
    "D17": (33.5, 28.98, 0), "D18": (27.09, 42.3, 0),
    "D19": (29.35, 67.16, 270), "D20": (41.51, 46.56, 270),
    "R23": (24.24, 9.52, 270), "R24": (29.51, 20.33, 0), "R25": (28.72, 29.14, 0),
    "R26": (29.7, 14.01, 0), "R27": (24.62, 34.76, 0), "R28": (27.11, 39.22, 0),
    "R29": (32.72, 40.59, 0), "R30": (27.63, 47.43, 0),
    "R31": (29.13, 51.88, 0), "R32": (27.3, 56.14, 0),
    "R33": (6.66, 20.06, 90),
    "R34": (25.22, 52.29, 0), "R35": (26.91, 31.9, 0),
    "R36": (34.44, 59.01, 0), "R37": (31.07, 61.83, 0),
    "R38": (11.5, 65.54, 0), "R39": (6.87, 68.31, 0),
    "R40": (38.89, 33.32, 270), "R41": (32.13, 34.07, 0),
    "R42": (22.84, 58.03, 270), "R43": (24.8, 47.08, 270),
    "R44": (53.95, 37.17, 0), "R45": (58.76, 45.44, 0),
    "R46": (23.8, 17.84, 270),
    "C25": (23.02, 31.31, 270), "C26": (23.76, 24.86, 270), "C27": (15.95, 30.42, 0),
    "C28": (9.99, 61.24, 0), "C29": (17.23, 66.23, 270), "C30": (24.11, 74.24, 270),
}

NET_WIDTH = {
    "GND": 0.4, "VIN_P": 0.5, "VIN_RAW": 0.8, "VBUS_IN": 0.8,
    "USB_VBUS": 0.8, "+5V": 0.8, "+3V3": 0.5, "SEPIC_SW": 0.8,
    "SEPIC_CP": 0.5, "TPS_PH": 0.5, "COIL1_B": 0.5, "COIL2_B": 0.5,
    "FV": 0.5, "FCOM": 0.5,
}
MAINS_NETS = ("K1_COM", "K1_NO", "K1_NC", "K2_COM", "K2_NO", "K2_NC")
# Pad pairs already connected copper-to-copper by the validated
# MANUAL_LINKS further below (pad centre to pad centre, touching
# the emitted stubs), so the A* tip-to-tip pass need not connect
# them: route_net seeds each pair as one component (all other
# pads of the net still A*).
MANUAL_LINKED_PAIRS = {
    ("COIL2_B", "D10", "1", "K2", "2"),
    ("USB_VBUS", "J2", "A4", "J2", "A9"),
    ("USB_VBUS", "J2", "B4", "U5", "4"),
    ("TPS_BOOT", "C13", "1", "U3", "1"),
    ("CMP2_OUT", "R39", "1", "U7", "7"),
    ("CMP2_OUT", "D20", "1", "U7", "7"),
    ("CMP2_OUT", "D20", "1", "U11", "2"),
    ("FCOM", "R25", "2", "R35", "2"),
    ("FCOM", "C25", "2", "D16", "1"),
    ("FCOM", "D16", "1", "C26", "2"),
    ("FCOM", "C25", "2", "D14", "1"),
    ("FCOM", "C25", "2", "R33", "2"),
    ("FCOM", "D18", "1", "U8", "8"),
    ("USB_DM", "J2", "B6", "U5", "3"),
    ("FV", "R34", "1", "R42", "1"),
    ("FV", "U8", "16", "C29", "1"),
    ("FV", "R42", "1", "R36", "1"),
    ("FV", "C25", "1", "R43", "1"),
    ("FCOM", "R35", "2", "R28", "2"),
    ("FCOM", "R28", "2", "D18", "1"),
        ("USB_DP", "J2", "B7", "U5", "2"),
    ("FCOM", "U8", "1", "U8", "3"),
    ("FCOM", "C28", "2", "C29", "2"),
    ("IN1_S", "D16", "3", "U8", "13"),
    ("CC2", "J2", "B5", "R19", "1"),
    ("IN1_DIV", "R25", "1", "U8", "2"),
    ("CMP1_OUT", "R38", "1", "U7", "1"),
    ("CMP1_OUT", "D19", "1", "R38", "1"),
    ("STAT_N", "R2", "2", "U1", "4"),
    ("STAT_N", "U1", "4", "Q6", "1"),
    ("STAT_N", "U1", "4", "Q3", "1"),
    ("FV", "D14", "2", "R33", "1"),
    ("FV", "J6", "1", "R33", "1"),
    ("FCOM", "C26", "2", "R46", "2"),
    ("DRY_EN", "U8", "10", "U8", "11"),
    ("TPS_SS", "C17", "1", "U3", "4"),
    ("IN2_S", "D18", "3", "R27", "1"),
    ("IN2_S", "D18", "3", "U9", "13"),
    ("FV", "D14", "2", "C26", "1"),
    ("FV", "C25", "1", "R41", "1"),
    ("FV", "C29", "1", "U9", "16"),
    ("FCOM", "R25", "2", "U6", "5"),
    ("FCOM", "U6", "5", "J5", "2"),
    ("DRY_EN", "U8", "11", "U9", "9"),
    ("WET2M", "R31", "2", "R32", "1"),
    ("WET1", "D12", "2", "R29", "1"),
    ("DRY_EN", "R46", "1", "D11", "2"),
    ("CMP1_P", "R38", "2", "U8", "14"),
    ("TPS_EN", "R10", "2", "U3", "3"),
    ("GND", "C17", "2", "C3", "2"),
    ("GND", "C19", "2", "R19", "2"),
    ("GND", "R18", "2", "R19", "2"),
    ("LED1F_A", "D19", "2", "R42", "2"),
    ("TPS_COMP", "C19", "1", "U3", "6"),
    ("TPS_COMP", "C18", "1", "C19", "1"),
    ("+3V3", "R17", "1", "R7", "1"),
    ("+3V3", "C15", "1", "R17", "1"),
    ("TPS_COMP_RC", "C18", "2", "R9", "2"),
    ("FV", "U7", "8", "U8", "16"),
    ("GND", "C11", "2", "C19", "2"),
    ("GND", "C27", "2", "D3", "2"),
    ("GND", "C1", "2", "C27", "2"),
    ("CMP2_P", "R39", "2", "U9", "14"),
    ("CMP2_M", "U7", "6", "U9", "15"),
    ("VREF_V", "R34", "2", "U8", "12"),
    ("FV", "R43", "1", "R34", "1"),
    ("FV", "D17", "3", "U6", "7"),
    ("FV", "C25", "1", "D14", "2"),
    ("TPS_PH", "C13", "2", "D5", "1"),
    ("TPS_FB", "R7", "2", "U3", "5"),
    ("SS5", "C8", "1", "U2", "5"),
    ("OPT2_A", "R41", "2", "U11", "1"),
    ("IN2", "R26", "1", "R32", "2"),
    ("IN2", "J5", "3", "R26", "1"),
    ("IN1", "J5", "1", "R30", "2"),
    ("GPIO12", "R44", "1", "U4", "10"),
    ("GPIO12", "R44", "1", "U10", "3"),
    ("FV", "D17", "3", "D15", "3"),
    ("FV", "C30", "1", "U9", "16"),
    ("FCOM", "U9", "7", "R37", "2"),
    ("FCOM", "D16", "1", "R25", "2"),
    ("FB5", "R4", "1", "U2", "9"),
    ("GND", "C4", "2", "C3", "2"),
    ("GND", "U5", "1", "R18", "2"),
    ("GND", "U2", "6", "D5", "2"),
    ("GND", "U1", "3", "C24", "2"),
    ("GND", "R5", "2", "R4", "2"),
    ("GND", "R11", "2", "U3", "7"),
    ("GND", "D3", "2", "U1", "2"),
    ("GND", "D1", "2", "U1", "3"),
    ("VREF_V", "R34", "2", "U9", "12"),
    ("WET1M", "R29", "2", "R30", "1"),
    ("CMP1_M", "U7", "2", "U8", "15"),
    ("FV", "R41", "1", "D17", "3"),
    ("GND", "C1", "2", "C17", "2"),
    ("IN2_DIV", "R28", "1", "U9", "2"),
    ("CMP1_OUT", "D19", "1", "U10", "2"),
    ("IN2_S", "D17", "1", "R26", "2"),
    ("FV", "D15", "3", "R40", "1"),
    ("GND", "R19", "2", "C23", "2"),
    ("WET2", "D13", "2", "R31", "1"),
    ("VREF_V", "R34", "2", "R35", "1"),
    ("LED2F_A", "D20", "2", "R43", "2"),
    ("CMP1_P", "U8", "14", "U7", "3"),
    ("VIN_P", "C24", "1", "U1", "1"),
    ("+5V", "U3", "2", "R10", "1"),
    ("+5V", "C12", "1", "U3", "2"),
    ("USB_VBUS", "U5", "4", "Q3", "2"),
    ("+3V3", "U10", "4", "U11", "4"),
    ("+3V3", "R7", "1", "U10", "4"),
    ("SEPIC_SW", "L1", "1", "U2", "1"),
    ("TPS_PH", "U3", "8", "L2", "1"),
    ("TPS_PH", "C13", "2", "U3", "8"),
    ("TPS_COMP", "C18", "1", "R9", "1"),
    ("LTC_GATE", "Q2", "1", "U1", "5"),
    ("LED2_A", "D8", "2", "R17", "2"),
    ("JMP_A", "D11", "1", "J6", "2"),
    ("IN1_S", "D15", "1", "D16", "3"),
    ("VIN_P", "C24", "1", "Q2", "2"),
    ("VIN_P", "U1", "1", "Q1", "2"),
    ("+5V", "C12", "1", "C27", "1"),
    ("VBUS_IN", "C1", "1", "C3", "1"),
    ("GPIO11", "Q6", "3", "U4", "6"),
    ("IN1_DIV", "R24", "2", "R25", "1"),
    ("FREQ5", "R5", "1", "U2", "10"),
    ("VREF_D", "R36", "2", "R37", "1"),
    ("DRV2_G2", "Q7", "1", "R21", "1"),
    ("COMP5", "C10", "1", "R6", "1"),
    ("COMP5_RC", "C9", "1", "R6", "2"),
    ("COIL2_B", "D10", "1", "D9", "2"),
    ("+5V", "C11", "1", "U3", "2"),
    ("VBUS_IN", "C4", "1", "U2", "4"),
    ("VBUS_IN", "U2", "4", "L1", "3"),
    ("VBUS_IN", "U2", "3", "Q2", "3"),
    ("GPIO22", "R45", "1", "U11", "3"),
    ("GPIO22", "R45", "1", "U4", "15"),
    ("VBUS_IN", "Q2", "3", "Q3", "3"),
    ("VBUS_IN", "U1", "6", "R2", "1"),
    ("VBUS_IN", "U1", "6", "C3", "1"),
    ("+5V", "K2", "5", "R22", "1"),
    ("CC1", "J2", "A5", "R18", "1"),
    ("DRV2_G", "Q6", "2", "R20", "1"),
    ("TPS_EN", "R10", "2", "R11", "1"),
    ("VIN_RAW", "Q1", "3", "D2", "1"),
    ("+3V3", "C15", "1", "C16", "1"),
    ("VIN_RAW", "J1", "1", "Q1", "3"),
    ("RP_G", "Q1", "1", "R1", "2"),
    ("+3V3", "C14", "1", "C15", "1"),
    ("RP_G", "D2", "2", "R1", "2"),
    ("IN1_S", "R24", "1", "R23", "2"),
    ("USB_DM", "U5", "3", "U4", "23"),
    ("STAT_N", "D3", "1", "U1", "4"),
    ("DRY_EN", "D12", "1", "D11", "2"),
    ("IN1", "J5", "1", "R23", "1"),
    ("USB_VBUS", "C23", "1", "J2", "A9"),
    ("FCOM", "U8", "1", "C28", "2"),
    ("GND", "C12", "2", "C11", "2"),
    ("GND", "C24", "2", "U6", "2"),
    ("GND", "C7", "2", "L1", "4"),
    ("GND", "C8", "2", "R45", "2"),
    ("GND", "C9", "2", "L1", "4"),
    ("GND", "D5", "2", "C12", "2"),
    ("GND", "J2", "A1", "J2", "A12"),
    ("GND", "R4", "2", "Q7", "2"),
    ("GND", "R5", "2", "C9", "2"),
    ("GND", "R8", "2", "C4", "2"),
    ("GND", "U3", "7", "C14", "2"),
    ("GND", "J2", "B1", "J2", "A1"),
    ("GND", "R44", "2", "R45", "2"),
    ("+5V", "R3", "1", "K2", "5"),
    ("+5V", "R10", "1", "D4", "1"),
    ("CMP2_P", "U7", "5", "R39", "2"),
    ("GND", "D1", "2", "J1", "2"),
    ("VIN_RAW", "D1", "1", "J1", "1"),
    ("GND", "D8", "1", "C11", "2"),

}
# Isolation slots: 1.2 mm wide, 4.0 mm long (ticket 05 evaluated
# lengthening to 6.0 mm to lift the COM-to-coil-pad surface path
# over the 5.0 mm creepage target; reverted -- the longer slots
# cascade through the bx 54-68 manual-link corridor (IN1/IN2/VIN_P/
# LTC_GATE/COIL2_B links interact within ~1.2 mm windows) and every
# fix regressed another validated link. Measured slot-path creepage
# on the actual 3.0 x 3.0 mm pads is 4.44-4.51 mm; see README
# Ticket 05 spacing table), centred on each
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
                if ref in ("J2", "U6"):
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

    def seg_edge_ok(a, b, width):
        """Exact check vs board outline: copper edge at least
        EDGE_CLR from every board edge."""
        req = EDGE_CLR + width / 2 + 0.008
        for (c, d) in (((0.0, 0.0), (0.0, 80.0)),
                       ((110.0, 0.0), (110.0, 80.0)),
                       ((0.0, 0.0), (110.0, 0.0)),
                       ((0.0, 80.0), (110.0, 80.0))):
            if seg_seg_dist(a, b, c, d) < req:
                return False
        return True

    def via_static_ok(p, net_name):
        """Exact check of a via disc vs foreign pads (both
        layers), isolation slots and the board edge."""
        if min(p[0], 110.0 - p[0], p[1], 80.0 - p[1]) \
                < EDGE_CLR + VIA_R + 0.008:
            return False
        req = EDGE_CLR + VIA_R + SLOT_HALF + 0.008
        for (sa, sb) in SLOT_SEGS:
            if pt_seg_dist(p[0], p[1], sa, sb) < req:
                return False
        req = CLEAR + VIA_R + 0.008
        for q in pads:
            if q["net"] == net_name:
                continue
            if pt_rect_dist(p[0], p[1],
                            q["bx"] - q["sx"] / 2, q["bx"] + q["sx"] / 2,
                            q["by"] - q["sy"] / 2,
                            q["by"] + q["sy"] / 2) < req:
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
        if not seg_edge_ok(a, b, w):
            raise SystemExit(f"mains seg {nn} {a}->{b} violates edge clearance")
        if not seg_dynamic_ok(a, b, nn, w, LI_F):
            raise SystemExit(f"mains seg {nn} {a}->{b} hits an emitted track/via")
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
        if not seg_edge_ok(a, b, w):
            raise SystemExit(f"coil trunk {nn} {a}->{b} violates edge clearance")
        if not seg_dynamic_ok(a, b, nn, w, LI_B):
            raise SystemExit(f"coil trunk {nn} {a}->{b} hits an emitted track/via")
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
    KEEP_MANUAL = {"COIL1_B", "COIL2_B"}
    # Validated manual links (ticket-04 remediation): pad-to-pad
    # links for the pairs whose stub-tip pockets are stamp-sealed
    # against A* (see README Ticket 04 section). Every segment/via
    # below is exact-checked at emission against foreign pads,
    # isolation slots, board edge and all previously emitted
    # tracks/vias (mains, coil trunks, earlier links), then
    # stamped into the router masks -- a crossing/shorting link
    # fails generation loudly instead of reaching DRC.
    # FORCE_PAIRS seeds each linked pair as one component.
    MANUAL_LINKS = [
        ("COIL2_B", 0.2, [(0, [P("D10", "1"), (64.5, 38.8), (64.5, 17.95), (61.95, 17.95)])], []),
        ("USB_VBUS", 0.5, [(0, [P("J2", "A4"), (5.85, 77.45), (5.85, 73.0), (10.1, 73.0), (10.1, 77.45), P("J2", "A9")])], []),
        ("USB_VBUS", 0.5, [(0, [(10.1, 73.0), (21.0, 73.0), (21.0, 77.37), P("U5", "4")])], []),
        ("TPS_BOOT", 0.3, [(0, [P("C13", "1"), P("U3", "1")])], []),
        ("CMP2_OUT", 0.3, [(0, [P("R39", "1"), (7.0, 68.31), (7.0, 60.0), P("U7", "7")])], []),
        ("CMP2_OUT", 0.3, [(1, [P("D20", "1"), (38.45, 46.25), (31.05, 46.35), (26.45, 50.75), (16.45, 52.85), (12.45, 53.25)]), (0, [(12.45, 53.25), P("U7", "7")])], [(12.45, 53.25)]),
        ("CMP2_OUT", 0.3, [(1, [P("D20", "1"), (40.0, 46.56), (40.0, 30.5), P("U11", "2")])], []),
        ("FCOM", 0.3, [(0, [P("R25", "2"), P("R35", "2")])], []),
        ("FCOM", 0.3, [(0, [P("C25", "2"), P("D16", "1")])], []),
        ("FCOM", 0.3, [(0, [P("D16", "1"), P("C26", "2")])], []),
        ("FCOM", 0.3, [(0, [P("C25", "2"), (22.0, 30.27), (22.0, 30.5), P("D14", "1")])], []),
        ("FCOM", 0.3, [(0, [P("C25", "2"), (23.02, 29.0), (17.0, 29.0), P("R33", "2")])], []),
        ("FCOM", 0.3, [(0, [P("D18", "1"), (27.45, 43.25)]), (1, [(27.45, 43.25), (25.85, 35.95), (25.45, 35.55), (24.85, 35.55), (23.65, 36.45)]), (0, [(23.65, 36.45), (19.25, 36.95), (18.95, 37.65)]), (1, [(18.95, 37.65), (18.85, 45.65)]), (0, [(18.85, 45.65), P("U8", "8")])], [(27.45, 43.25), (23.65, 36.45), (18.95, 37.65), (18.85, 45.65)]),
        ("USB_DM", 0.3, [(1, [P("J2", "B6"), (8.4, 73.0), (15.5, 73.0), (15.5, 74.0)]), (0, [(15.5, 74.0), P("U5", "3")])], [(15.5, 74.0)]),
        ("FV", 0.3, [(0, [P("R34", "1"), (24.5, 52.29), (24.5, 56.5), P("R42", "1")])], []),
        ("FV", 0.2, [(0, [P("U8", "16"), (16.16, 58.54), (16.16, 67.27), P("C29", "1")])], []),
        ("FV", 0.3, [(0, [P("R42", "1"), (22.84, 60.5), (28.5, 60.5), P("R36", "1")])], []),
        ("FV", 0.3, [(0, [P("C25", "1"), (23.05, 33.25)]), (1, [(23.05, 33.25), (21.95, 37.25), (21.95, 45.75), (24.55, 48.35)]), (0, [(24.55, 48.35), P("R43", "1")])], [(23.05, 33.25), (24.55, 48.35)]),
        ("FCOM", 0.3, [(0, [P("R35", "2"), P("R28", "2")])], []),
        ("FCOM", 0.3, [(0, [P("R28", "2"), (28.05, 41.35)]), (1, [(28.05, 41.35), (27.45, 43.25)]), (0, [(27.45, 43.25), P("D18", "1")])], [(28.05, 41.35), (27.45, 43.25)]),
        ("USB_DP", 0.3, [(1, [P("J2", "B7"), (7.55, 72.3), (16.4, 72.3), (16.4, 75.2)]), (0, [(16.4, 75.2), P("U5", "2")])], [(16.4, 75.2)]),
        ("FCOM", 0.3, [(0, [P("U8", "1"), (12.8, 58.54)]), (1, [(12.8, 58.54), (12.8, 55.0), (14.3, 55.0)]), (0, [(14.3, 55.0), P("U8", "3")])], [(12.8, 58.54), (14.3, 55.0)]),
        ("FCOM", 0.3, [(0, [P("C28", "2"), (11.03, 68.5), (22.0, 68.5), (22.0, 65.19), P("C29", "2")])], []),
        ("IN1_S", 0.2, [(0, [P("D16", "3"), (28.46, 22.8)]), (1, [(28.46, 22.8), (16.7, 22.8), (16.7, 51.55)]), (0, [(16.7, 51.55), (16.7, 54.73), P("U8", "13")])], [(28.46, 22.8), (16.7, 51.55)]),
        ("CC2", 0.3, [(0, [P("J2", "B5"), (8.35, 75.55), (6.75, 73.95)]), (1, [(6.75, 73.95), (5.85, 66.65), (5.55, 66.35)]), (0, [(5.55, 66.35), (4.35, 64.95), (4.45, 59.95), (6.15, 58.15)]), (1, [(6.15, 58.15), (6.95, 57.35), (7.85, 57.45), (9.65, 58.95), (12.65, 59.55)]), (0, [(12.65, 59.55), P("R19", "1")])], [(6.75, 73.95), (5.55, 66.35), (6.15, 58.15), (12.65, 59.55)]),
        ("IN1_DIV", 0.2, [(0, [P("R25", "1"), (27.17, 27.5)]), (1, [(27.17, 27.5), (17.4, 27.5), (18.2, 47.5)]), (0, [(18.2, 47.5), (16.5, 50.29), (13.2, 50.29), (13.2, 57.27), P("U8", "2")])], [(27.17, 27.5), (18.2, 47.5)]),
        ("CMP1_OUT", 0.3, [(0, [P("R38", "1"), (8.5, 65.54)]), (1, [(8.5, 65.54), (2.9, 65.54), P("U7", "1")])], [(8.5, 65.54)]),
        ("CMP1_OUT", 0.3, [(1, [P("D19", "1"), (9.95, 67.16)]), (0, [(9.95, 67.16), P("R38", "1")])], [(9.95, 67.16)]),
        ("STAT_N", 0.3, [(0, [P("R2", "2"), P("U1", "4")])], []),
        ("STAT_N", 0.3, [(0, [P("U1", "4"), (29.3, 12.4)]), (1, [(29.3, 12.4), (69.8, 12.4), (69.8, 35.8)]), (0, [(69.8, 35.8), (65.66, 35.8), P("Q6", "1")])], [(29.3, 12.4), (69.8, 35.8)]),
        ("STAT_N", 0.2, [(0, [P("U1", "4"), (29.3, 12.4)]), (1, [(29.3, 12.4), (30.9, 12.4), (30.9, 39.5)]), (0, [(30.9, 39.5), (30.9, 42.3), (32.6, 42.3), (32.6, 57.5)]), (1, [(32.6, 57.5), (32.6, 74.5)]), (0, [(32.6, 74.5), P("Q3", "1")])], [(29.3, 12.4), (30.9, 39.5), (32.6, 57.5), (32.6, 74.5)]),
        ("FV", 0.3, [(0, [P("D14", "2"), (20.47, 31.55), (5.0, 31.55), (5.0, 25.14), P("R33", "1")])], []),
        ("FV", 0.2, [(0, [P("J6", "1"), (12.38, 10.47), (12.38, 19.7), (6.66, 19.7), P("R33", "1")])], []),
        ("FCOM", 0.3, [(0, [P("C26", "2"), (22.5, 23.29), (22.5, 18.5), P("R46", "2")])], []),
        ("DRY_EN", 0.3, [(0, [P("U8", "10"), (21.5, 50.93), (21.5, 52.19), P("U8", "11")])], []),
        ("TPS_SS", 0.3, [(0, [P("C17", "1"), (22.5, 50.2), (25.3, 50.1), (25.3, 57.5)]), (1, [(25.3, 57.5), (31.5, 57.5), (31.5, 53.5), (42.5, 53.5), (42.5, 51.0)]), (0, [(42.5, 51.0), P("U3", "4")])], [(25.3, 57.5), (42.5, 51.0)]),
        ("IN2_S", 0.3, [(0, [P("D18", "3"), (28.55, 41.95), (28.85, 41.55), (29.05, 40.75)]), (1, [(29.05, 40.75), (26.25, 35.55), (25.55, 34.95), (23.45, 34.95)]), (0, [(23.45, 34.95), P("R27", "1")])], [(29.05, 40.75), (23.45, 34.95)]),
        ("IN2_S", 0.3, [(0, [P("D18", "3"), (28.55, 41.95), (28.85, 41.55), (29.05, 40.75)]), (1, [(29.05, 40.75), (26.25, 35.55), (25.55, 34.95), (23.45, 34.95)]), (0, [(23.45, 34.95), (22.05, 33.65)]), (1, [(22.05, 33.65), (22.35, 32.85), (22.75, 32.45), (27.05, 31.35), (30.15, 30.95)]), (0, [(30.15, 30.95), (31.65, 32.15)]), (1, [(31.65, 32.15), (34.95, 35.65)]), (0, [(34.95, 35.65), (36.55, 36.35), (37.15, 36.95)]), (1, [(37.15, 36.95), (39.15, 38.95)]), (0, [(39.15, 38.95), (40.85, 40.05)]), (1, [(40.85, 40.05), (42.15, 42.25), (42.85, 43.05), (42.85, 47.75), (33.35, 51.95)]), (0, [(33.35, 51.95), (33.35, 56.75)]), (1, [(33.35, 56.75), (33.45, 59.75), (33.35, 63.85)]), (0, [(33.35, 63.85), (30.45, 68.45), (27.55, 68.45), (26.75, 67.95), P("U9", "13")])], [(29.05, 40.75), (23.45, 34.95), (22.05, 33.65), (30.15, 30.95), (31.65, 32.15), (34.95, 35.65), (37.15, 36.95), (39.15, 38.95), (40.85, 40.05), (33.35, 51.95), (33.35, 56.75), (33.35, 63.85)]),
        ("FV", 0.3, [(1, [P("D14", "2"), (28.0, 30.48), (28.0, 26.42), P("C26", "1")])], [(23.76, 26.42)]),
        ("FV", 0.3, [(0, [P("C25", "1"), (24.0, 33.0)]), (1, [(24.0, 33.0), (30.0, 33.0)]), (0, [(30.0, 33.0), P("R41", "1")])], [(24.0, 33.0), (30.0, 33.0)]),
        ("FV", 0.3, [(0, [P("C29", "1"), (18.65, 66.05)]), (1, [(18.65, 66.05), (18.35, 62.95), (18.85, 62.45), (19.45, 62.45), (22.55, 64.45)]), (0, [(22.55, 64.45), (24.45, 70.65), P("U9", "16")])], [(18.65, 66.05), (22.55, 64.45)]),
        ("FCOM", 0.3, [(0, [P("R25", "2"), (34.0, 24.0)]), (1, [(34.0, 24.0), (34.5, 24.0)]), (0, [(34.5, 24.0), P("U6", "5")])], [(34.0, 24.0), (34.5, 24.0)]),
        ("FCOM", 0.3, [(0, [P("U6", "5"), (37.5, 15.0)]), (1, [(37.5, 15.0), (32.8, 15.0)]), (0, [(32.8, 15.0), (32.8, 11.5)]), (1, [(32.8, 11.5), (28.0, 11.5), (28.0, 9.5), (35.08, 9.5)]), (0, [(35.08, 9.5), P("J5", "2")])], [(37.5, 15.0), (32.8, 15.0), (32.8, 11.5), (35.08, 9.5)]),
        ("DRY_EN", 0.2, [(0, [P("U8", "11"), (21.25, 53.05), (21.65, 58.25)]), (1, [(21.65, 58.25), (25.75, 62.35)]), (0, [P("U9", "9")])], [(21.65, 58.25), (25.75, 62.32)]),
        ("WET2M", 0.2, [(1, [P("R31", "2"), (30.35, 53.15), P("R32", "1")])], []),
        ("WET1", 0.2, [(1, [P("D12", "2"), (25.15, 36.35)]), (0, [(25.15, 36.35), (25.15, 33.55), (26.45, 32.95), (27.05, 32.15)]), (1, [(27.05, 32.15), (29.85, 31.95)]), (0, [(29.85, 31.95), (31.65, 33.05), (31.95, 35.25)]), (1, [(31.95, 35.25), P("R29", "1")])], [(25.15, 36.35), (27.05, 32.15), (29.85, 31.95), (31.95, 35.25)]),
        ("DRY_EN", 0.2, [(0, [P("R46", "1"), (23.35, 19.85)]), (1, [(23.35, 19.85), P("D11", "2")])], [(23.35, 19.85)]),
        ("CMP1_P", 0.2, [(0, [P("R38", "2"), (13.65, 62.25)]), (1, [(13.65, 62.25), (14.45, 59.65), (19.85, 56.05)]), (0, [P("U8", "14")])], [(13.65, 62.25), (19.82, 56.01)]),
        ("TPS_EN", 0.2, [(0, [P("R10", "2"), (48.55, 58.85), (45.95, 56.25), P("U3", "3")])], []),
        ("GND", 0.2, [(0, [P("C17", "2"), (20.35, 46.25)]), (1, [(20.35, 46.25), (19.55, 48.75), (17.65, 50.65)]), (0, [(17.65, 50.65), (18.15, 53.45)]), (1, [(18.15, 53.45), (20.25, 54.05), (26.55, 52.95), (28.85, 49.85), (33.45, 48.25)]), (0, [(33.45, 48.25), P("C3", "2")])], [(20.35, 46.25), (17.65, 50.65), (18.15, 53.45), (33.45, 48.25)]),
        ("GND", 0.2, [(0, [P("C19", "2"), (28.25, 58.95)]), (1, [(28.25, 58.95), (21.45, 57.45), (18.15, 59.35)]), (0, [(18.15, 59.35), P("R19", "2")])], [(28.25, 58.95), (18.15, 59.35)]),
        ("GND", 0.2, [(0, [P("R18", "2"), (13.05, 69.05), (10.75, 68.95), (9.95, 68.25)]), (1, [(9.95, 68.25), (9.15, 67.35), (9.35, 66.65), (16.35, 63.55), (17.05, 63.55)]), (0, [(17.05, 63.55), P("R19", "2")])], [(9.95, 68.25), (17.05, 63.55)]),
        ("LED1F_A", 0.2, [(1, [P("D19", "2"), (25.65, 59.25)]), (0, [(25.65, 59.25), (26.15, 57.45), (26.15, 54.65)]), (1, [(26.15, 54.65), (22.85, 56.45)]), (0, [P("R42", "2")])], [(25.65, 59.25), (26.15, 54.65), (22.84, 56.48)]),
        ("TPS_COMP", 0.2, [(0, [P("C19", "1"), (27.45, 59.65)]), (1, [(27.45, 59.65), (28.15, 61.35)]), (0, [(28.15, 61.35), (28.65, 63.15), (35.25, 63.05)]), (1, [(35.25, 63.05), (49.75, 55.65)]), (0, [P("U3", "6")])], [(27.45, 59.65), (28.15, 61.35), (35.25, 63.05), (49.80, 55.65)]),
        ("TPS_COMP", 0.2, [(0, [P("C18", "1"), (36.45, 40.25), (36.45, 40.75)]), (1, [(36.45, 40.75), (38.45, 45.45)]), (0, [(38.45, 45.45), (36.65, 46.45), (36.05, 54.65), (33.75, 60.25), (31.45, 60.75), (30.35, 63.05), (28.55, 63.05), (28.15, 61.35)]), (1, [(28.15, 61.35), (27.15, 59.45)]), (0, [(27.15, 59.45), P("C19", "1")])], [(36.45, 40.75), (38.45, 45.45), (28.15, 61.35), (27.15, 59.45)]),
        ("+3V3", 0.2, [(0, [P("R17", "1"), (43.15, 54.65)]), (1, [(43.15, 54.65), (46.85, 46.45)]), (0, [P("R7", "1")])], [(43.15, 54.65), (46.84, 46.49)]),
        ("+3V3", 0.2, [(0, [P("C15", "1"), (54.15, 58.45)]), (1, [(54.15, 58.45), (48.15, 57.35)]), (0, [(48.15, 57.35), (46.95, 56.15)]), (1, [(46.95, 56.15), (42.15, 56.25)]), (0, [P("R17", "1")])], [(54.15, 58.45), (48.15, 57.35), (46.95, 56.15), (42.10, 56.23)]),
        ("TPS_COMP_RC", 0.2, [(0, [P("C18", "2"), (31.55, 37.75), (33.35, 38.55)]), (1, [(33.35, 38.55), (35.45, 37.45)]), (0, [P("R9", "2")])], [(33.35, 38.55), (35.42, 37.43)]),
        ("FV", 0.2, [(0, [P("U7", "8"), (12.85, 61.55)]), (1, [(12.85, 61.55), (12.95, 62.65), (13.55, 63.05), (14.85, 62.55), (16.35, 61.05)]), (0, [(16.35, 61.05), (17.65, 58.75), (18.35, 58.55), P("U8", "16")])], [(12.85, 61.55), (16.35, 61.05)]),
        ("GND", 0.2, [(0, [P("C11", "2"), (38.95, 59.95), (37.35, 58.35)]), (1, [(37.35, 58.35), (35.05, 55.35), (35.05, 54.95)]), (0, [(35.05, 54.95), (34.35, 50.75), (33.35, 49.75)]), (1, [(33.35, 49.75), (32.25, 49.35), (31.35, 49.35), (27.95, 50.85), (27.85, 54.45)]), (0, [(27.85, 54.45), (28.45, 55.25), P("C19", "2")])], [(37.35, 58.35), (35.05, 54.95), (33.35, 49.75), (27.85, 54.45)]),
        ("GND", 0.2, [(0, [P("C27", "2"), (18.35, 29.85)]), (1, [(18.35, 29.85), (22.25, 28.35), (23.55, 28.35)]), (0, [(23.55, 28.35), (22.15, 26.75), (22.15, 26.65)]), (1, [(22.15, 26.65), (23.55, 25.65), (29.05, 23.35), (29.25, 22.65), (28.85, 22.05), (23.45, 19.05), (21.05, 18.05), (17.55, 18.05), P("D3", "2")])], [(18.35, 29.85), (23.55, 28.35), (22.15, 26.65)]),
        ("GND", 0.2, [(1, [P("C1", "2"), (14.05, 23.95), (17.65, 18.05), (21.35, 18.05), (28.35, 21.55), (29.25, 22.55), (29.15, 23.25), (28.35, 23.65), (22.75, 26.05), (22.15, 26.65)]), (0, [(22.15, 26.65), (22.95, 27.75), (23.55, 28.35)]), (1, [(23.55, 28.35), (18.55, 29.65), (18.35, 29.85)]), (0, [(18.35, 29.85), P("C27", "2")])], [(22.15, 26.65), (23.55, 28.35), (18.35, 29.85)]),
        ("CMP2_P", 0.2, [(0, [P("R39", "2"), (8.95, 68.65)]), (1, [(8.95, 68.65), (10.05, 69.05), (25.55, 68.55)]), (0, [(25.55, 68.55), P("U9", "14")])], [(8.95, 68.65), (25.55, 68.55)]),
        ("CMP2_M", 0.2, [(0, [P("U7", "6"), (9.35, 54.35), (7.25, 58.15)]), (1, [(7.25, 58.15), (8.15, 59.85)]), (0, [(8.15, 59.85), (7.95, 61.15), (7.75, 65.85), (8.15, 66.75)]), (1, [(8.15, 66.75), (8.25, 69.05), (8.85, 69.45), (21.75, 70.75), (25.55, 70.15)]), (0, [(25.55, 70.15), P("U9", "15")])], [(7.25, 58.15), (8.15, 59.85), (8.15, 66.75), (25.55, 70.15)]),
        ("VREF_V", 0.2, [(0, [P("R34", "2"), (26.15, 52.25)]), (1, [(26.15, 52.25), (20.15, 53.25)]), (0, [(20.15, 53.25), P("U8", "12")])], [(26.15, 52.25), (20.15, 53.25)]),
        ("FV", 0.2, [(0, [P("R43", "1"), (24.15, 49.35)]), (1, [(24.15, 49.35), (21.45, 50.15)]), (0, [(21.45, 50.15), P("R34", "1")])], [(24.15, 49.35), (21.45, 50.15)]),
        ("FV", 0.2, [(0, [P("D17", "3"), (34.65, 25.05)]), (1, [(34.65, 25.05), (35.35, 24.05), P("U6", "7")])], [(34.65, 25.05)]),
        ("FV", 0.2, [(0, [P("C25", "1"), (24.15, 30.85), (24.45, 30.35)]), (1, [(24.45, 30.35), P("D14", "2")])], [(24.45, 30.35)]),
        ("TPS_PH", 0.2, [(0, [P("C13", "2"), (47.85, 59.25)]), (1, [(47.85, 59.25), (54.35, 59.25), (54.85, 58.85), (54.95, 57.75), (46.95, 49.75)]), (0, [P("D5", "1")])], [(47.85, 59.25), (46.92, 49.70)]),
        ("TPS_FB", 0.2, [(0, [P("R7", "2"), (49.25, 49.15), (49.55, 54.15), P("U3", "5")])], []),
        ("SS5", 0.2, [(0, [P("C8", "1"), (53.05, 49.35), P("U2", "5")])], []),
        ("OPT2_A", 0.2, [(0, [P("R41", "2"), (37.95, 30.75), P("U11", "1")])], []),
        ("IN2", 0.2, [(0, [P("R26", "1"), (26.95, 12.75), (26.85, 11.75), (27.05, 11.55)]), (1, [(27.05, 11.55), (24.95, 15.05), (22.25, 15.75)]), (0, [(22.25, 15.75), (15.25, 15.75)]), (1, [(15.25, 15.75), (7.45, 15.75), (7.25, 15.25), (7.25, 13.05), (20.05, 6.75), (28.65, 4.65), (36.75, 4.65), (47.75, 11.55)]), (0, [(47.75, 11.55), (50.75, 15.55)]), (1, [(50.75, 15.55), (52.35, 17.15), (55.55, 26.05)]), (0, [(55.55, 26.05), (58.85, 31.25), (58.85, 32.15)]), (1, [(58.85, 32.15), (58.45, 34.35), (58.55, 35.75)]), (0, [(58.55, 35.75), (56.85, 37.35)]), (1, [(56.85, 37.35), (56.25, 41.35)]), (0, [(56.25, 41.35), (57.95, 41.15), (58.65, 41.35), (59.15, 44.15), (59.35, 46.65), (60.45, 47.25)]), (1, [(60.45, 47.25), (61.15, 47.95), (61.15, 52.15), (59.75, 55.05)]), (0, [(59.75, 55.05), (59.75, 57.25)]), (1, [(59.75, 57.25), (56.65, 67.25), (56.05, 67.85), (47.55, 68.95), (45.35, 70.95), (42.95, 70.95), (42.55, 70.15)]), (0, [(42.55, 70.15), (41.75, 68.95), (40.95, 59.65), P("R32", "2")])], [(27.05, 11.55), (22.25, 15.75), (15.25, 15.75), (47.75, 11.55), (50.75, 15.55), (55.55, 26.05), (58.85, 32.15), (58.55, 35.75), (56.85, 37.35), (56.25, 41.35), (60.45, 47.25), (59.75, 55.05), (59.75, 57.25), (42.55, 70.15)]),
        ("IN2", 0.2, [(0, [P("J5", "3"), (35.15, 10.35), (31.15, 11.05), (28.85, 11.75), (28.45, 12.45), P("R26", "1")])], []),
        ("IN1", 0.2, [(1, [P("J5", "1"), (34.95, 8.75), (40.85, 9.95)]), (0, [(40.85, 9.95), (41.85, 10.05), (46.15, 13.05), (46.45, 13.35)]), (1, [(46.45, 13.35), (51.85, 17.25), (54.45, 25.75)]), (0, [(54.45, 25.75), (58.05, 31.35)]), (1, [(58.05, 31.35), (57.95, 34.85), (57.35, 38.95), (57.35, 40.85), (58.05, 41.45), (59.15, 43.85), (59.15, 47.25), (58.65, 48.05), (58.65, 53.95)]), (0, [(58.65, 53.95), (58.65, 57.15)]), (1, [(58.65, 57.15), (58.65, 58.65), (56.25, 67.05), (55.95, 67.35), (47.35, 67.25), (46.85, 66.95), (45.95, 63.65)]), (0, [(45.95, 63.65), (42.75, 61.55), (40.85, 56.85), (40.35, 53.95), (40.55, 51.25), (40.15, 50.55), (39.25, 50.05), P("R30", "2")])], [(40.85, 9.95), (46.45, 13.35), (54.45, 25.75), (58.05, 31.35), (58.65, 53.95), (58.65, 57.15), (45.95, 63.65)]),
        ("GPIO12", 0.2, [(0, [P("R44", "1"), (54.95, 38.45), (59.55, 38.45)]), (1, [(59.55, 38.45), (92.25, 63.25)]), (0, [P("U4", "10")])], [(59.55, 38.45), (92.25, 63.25)]),
        ("GPIO12", 0.2, [(0, [P("R44", "1"), P("U10", "3")])], []),
        ("FV", 0.2, [(0, [P("D17", "3"), (36.05, 27.15), P("D15", "3")])], []),
        ("FV", 0.2, [(0, [P("C30", "1"), (25.25, 73.75), (25.55, 73.25)]), (1, [(25.55, 73.25), (25.75, 71.25)]), (0, [P("U9", "16")])], [(25.55, 73.25), (25.75, 71.21)]),
        ("FCOM", 0.2, [(0, [P("U9", "7"), (22.25, 70.15), (21.95, 71.45)]), (1, [(21.95, 71.45), (23.65, 71.75)]), (0, [(23.65, 71.75), (26.05, 71.95), (26.95, 71.85), (30.95, 68.65), (31.85, 67.75)]), (1, [(31.85, 67.75), (31.85, 62.35)]), (0, [(31.85, 62.35), P("R37", "2")])], [(21.95, 71.45), (23.65, 71.75), (31.85, 67.75), (31.85, 62.35)]),
        ("FCOM", 0.2, [(0, [P("D16", "1"), (28.35, 27.25), P("R25", "2")])], []),
        ("FB5", 0.2, [(0, [P("R4", "1"), (62.05, 42.45), (60.95, 48.65), P("U2", "9")])], []),
        ("GND", 0.2, [(0, [P("C4", "2"), (48.25, 43.55), (48.55, 48.05)]), (1, [(48.55, 48.05), (53.95, 53.45)]), (0, [(53.95, 53.45), (56.35, 55.85)]), (1, [(56.35, 55.85), (56.45, 58.75), (55.65, 60.15), (54.25, 60.75), (41.05, 61.65), (40.35, 61.45)]), (0, [(40.35, 61.45), (37.35, 58.35)]), (1, [(37.35, 58.35), (36.25, 56.95), (35.35, 54.35)]), (0, [(35.35, 54.35), (33.75, 48.05), P("C3", "2")])], [(48.55, 48.05), (53.95, 53.45), (56.35, 55.85), (40.35, 61.45), (37.35, 58.35), (35.35, 54.35)]),
        ("GND", 0.2, [(0, [P("U5", "1"), (18.05, 77.05)]), (1, [(18.05, 77.05), (21.95, 77.05)]), (0, [(21.95, 77.05), (21.95, 75.35)]), (1, [(21.95, 75.35), (17.85, 71.45)]), (0, [P("R18", "2")])], [(18.05, 77.05), (21.95, 77.05), (21.95, 75.35), (17.89, 71.49)]),
        ("GND", 0.2, [(0, [P("U2", "6"), (53.75, 44.95), (51.85, 45.05), P("D5", "2")])], []),
        ("GND", 0.2, [(0, [P("U1", "3"), (26.85, 15.85)]), (1, [(26.85, 15.85), (26.85, 13.75)]), (0, [(26.85, 13.75), (26.45, 12.55), (25.95, 9.75), (28.35, 4.65), (36.75, 4.65), (38.15, 6.95)]), (1, [(38.15, 6.95), (38.55, 8.15), (41.35, 9.05)]), (0, [(41.35, 9.05), (37.45, 10.25), (37.15, 10.55)]), (1, [(37.15, 10.55), (41.35, 11.45), (42.75, 11.55)]), (0, [(42.75, 11.55), P("C24", "2")])], [(26.85, 15.85), (26.85, 13.75), (38.15, 6.95), (41.35, 9.05), (37.15, 10.55), (42.75, 11.55)]),
        ("GND", 0.2, [(0, [P("R5", "2"), (62.45, 35.05), P("R4", "2")])], []),
        ("GND", 0.2, [(0, [P("R11", "2"), (50.75, 56.35), P("U3", "7")])], []),
        ("GND", 0.2, [(1, [P("D3", "2"), (17.75, 18.05), (22.25, 16.75), (26.75, 17.25)]), (0, [(26.75, 17.25), P("U1", "2")])], [(26.75, 17.25)]),
        ("GND", 0.2, [(0, [P("D1", "2"), (25.55, 7.55), (26.65, 13.85)]), (1, [(26.65, 13.85), (26.85, 16.35)]), (0, [P("U1", "3")])], [(26.65, 13.85), (26.87, 16.35)]),
        ("VREF_V", 0.2, [(0, [P("R34", "2"), (26.65, 53.75)]), (1, [(26.65, 53.75), (25.65, 54.05), (22.45, 55.85), (17.55, 58.85), (17.35, 59.45), (17.65, 59.95), (19.45, 61.35)]), (0, [(19.45, 61.35), (19.15, 63.25)]), (1, [(19.15, 63.25), (24.05, 66.25), (25.75, 66.15)]), (0, [P("U9", "12")])], [(26.65, 53.75), (19.45, 61.35), (19.15, 63.25), (25.75, 66.13)]),
        ("WET1M", 0.3, [(0, [P("R29", "2"), (33.35, 42.05)]), (1, [(33.35, 42.05), (30.25, 44.75)]), (0, [(30.25, 44.75), (29.45, 46.25)]), (1, [(29.45, 46.25), P("R30", "1")])], [(33.35, 42.05), (30.25, 44.75), (29.45, 46.25)]),
        ("CMP1_M", 0.2, [(1, [P("U7", "2"), (8.65, 62.65)]), (0, [(8.65, 62.65), (10.15, 62.65)]), (1, [(10.15, 62.65), (16.65, 57.25)]), (0, [(16.65, 57.25), P("U8", "15")])], [(8.65, 62.65), (10.15, 62.65), (16.65, 57.25)]),
        ("FV", 0.2, [(0, [P("R41", "1"), (29.15, 35.85), (29.25, 37.75), (33.45, 39.35), (34.15, 39.25)]), (1, [(34.15, 39.25), (36.05, 37.85), (36.15, 37.45), (34.45, 29.55)]), (0, [(34.45, 29.55), P("D17", "3")])], [(34.15, 39.25), (34.45, 29.55)]),
        ("GND", 0.2, [(1, [P("C1", "2"), (15.95, 51.85), (16.55, 52.35), (17.15, 52.15), (17.45, 51.75), (20.35, 45.45)]), (0, [P("C17", "2")])], [(20.38, 45.49)]),
        ("IN2_DIV", 0.2, [(0, [P("R28", "1"), (25.55, 40.35)]), (1, [(25.55, 40.35), (27.15, 44.75)]), (0, [(27.15, 44.75), (28.75, 46.45), (30.25, 51.05), (31.05, 58.35)]), (1, [(31.05, 58.35), (31.15, 65.05), (30.55, 68.45), (25.75, 69.25), (20.85, 69.85)]), (0, [(20.85, 69.85), P("U9", "2")])], [(25.55, 40.35), (27.15, 44.75), (31.05, 58.35), (20.85, 69.85)]),
        ("CMP1_OUT", 0.2, [(1, [P("D19", "1"), (29.325, 67.125), (29.075, 66.875), (25.675, 66.875), (25.610, 66.840), (25.475, 66.825), (25.425, 66.775), (18.475, 66.775), (18.425, 66.725), (18.325, 66.725), (17.310, 65.790), (16.375, 64.775), (15.425, 64.775)]), (0, [(15.425, 64.775), (14.225, 63.575)]), (1, [(14.225, 63.575), (14.125, 63.475), (9.180, 63.450), (9.125, 63.425), (8.775, 63.425), (8.725, 63.375), (8.375, 63.375), (8.140, 63.210), (7.975, 62.975), (7.975, 62.875), (7.925, 62.825), (7.910, 62.380), (7.725, 62.175), (7.725, 62.125), (7.575, 61.975), (7.575, 61.925), (7.425, 61.775), (7.410, 61.730), (7.225, 61.525), (7.225, 61.475), (7.075, 61.325), (7.075, 61.275), (6.875, 61.075), (6.875, 61.025), (6.725, 60.875), (6.725, 60.825), (6.575, 60.675), (6.560, 60.620), (6.375, 60.425), (6.375, 60.375), (4.625, 58.625)]), (0, [(4.625, 58.625), (8.825, 54.425), (8.825, 54.375), (8.925, 54.275), (8.925, 54.225), (8.975, 54.175), (8.975, 54.125), (9.025, 54.075), (9.025, 33.075)]), (1, [(9.025, 33.075), (9.025, 32.175), (9.075, 32.125), (9.075, 32.025), (10.510, 30.510), (12.025, 29.075), (12.025, 26.875)]), (0, [(12.025, 26.875), (12.025, 25.975), (12.075, 25.925), (12.075, 25.825), (12.310, 25.510), (12.625, 25.275), (12.625, 25.075), (12.675, 25.025), (12.675, 24.925), (13.360, 24.160), (14.125, 23.475), (14.125, 20.175), (14.175, 20.125), (14.875, 20.125), (15.930, 19.030)]), (1, [(15.930, 19.030), (17.325, 17.675), (17.375, 17.675), (17.425, 17.625), (17.725, 17.625), (17.775, 17.575), (17.930, 17.550), (17.975, 17.525), (18.075, 17.525), (18.125, 17.475), (18.280, 17.460), (18.325, 17.425), (18.425, 17.425), (18.475, 17.375), (18.620, 17.360), (18.675, 17.325), (18.775, 17.325), (18.825, 17.275), (18.925, 17.275), (18.975, 17.225), (19.025, 17.225), (19.425, 16.825)]), (0, [(19.425, 16.825), (21.475, 16.825), (22.175, 17.525)]), (1, [(22.175, 17.525), (23.725, 17.525), (24.190, 18.060), (24.725, 18.525), (24.825, 18.525), (24.875, 18.575), (25.125, 18.575), (25.525, 18.975), (25.575, 18.975), (25.625, 19.025), (25.675, 19.025), (25.725, 19.075), (25.775, 19.075), (25.825, 19.125), (25.875, 19.125), (25.925, 19.175), (25.975, 19.175), (26.025, 19.225), (26.075, 19.225), (26.125, 19.275), (26.175, 19.275), (26.225, 19.325), (26.275, 19.325), (26.325, 19.375), (26.375, 19.375), (26.425, 19.425), (26.475, 19.425), (26.525, 19.475), (26.575, 19.475), (26.625, 19.525), (26.975, 19.525), (30.175, 22.725)]), (0, [(30.175, 22.725), (32.375, 24.925)]), (1, [(32.375, 24.925), (33.840, 26.360), (33.925, 26.375), (33.975, 26.425), (34.025, 26.425), (34.075, 26.475), (34.125, 26.475), (34.175, 26.525), (34.225, 26.525), (34.275, 26.575), (34.375, 26.575), (34.425, 26.625), (34.475, 26.625), (34.525, 26.675), (34.575, 26.675), (34.625, 26.725), (34.675, 26.725), (34.725, 26.775), (34.775, 26.775), (34.840, 26.810), (34.925, 26.825), (34.975, 26.875), (35.025, 26.875), (35.075, 26.925), (35.125, 26.925), (35.175, 26.975), (35.225, 26.975), (35.290, 27.010), (35.375, 27.025), (35.425, 27.075), (35.475, 27.075), (35.525, 27.125), (35.575, 27.125), (35.625, 27.175), (35.675, 27.175), (35.740, 27.210), (36.525, 27.225), (36.575, 27.275), (36.675, 27.275), (36.890, 27.410), (37.025, 27.625), (37.025, 27.725), (37.075, 27.775), (37.075, 29.625), (39.225, 31.775), (39.230, 33.070)]), (0, [(39.230, 33.070), (40.475, 33.025), (42.175, 34.725), P("U10", "2")])], [(15.430, 64.780), (14.230, 63.580), (4.620, 58.620), (9.030, 33.080), (12.030, 26.880), (15.930, 19.030), (19.430, 16.820), (22.180, 17.530), (30.180, 22.730), (32.380, 24.930), (39.230, 33.070)]),
        ("IN2_S", 0.2, [(0, [P("D17", "1"), (34.55, 30.35), (39.45, 27.95)]), (1, [(39.45, 27.95), (35.75, 18.65), (32.15, 15.45), (31.65, 14.45)]), (0, [(31.65, 14.45), P("R26", "2")])], [(39.45, 27.95), (31.65, 14.45)]),
        ("FV", 0.2, [(0, [P("D15", "3"), (35.85, 27.25), (34.45, 29.55)]), (1, [(34.45, 29.55), (38.85, 34.85)]), (0, [P("R40", "1")])], [(34.45, 29.55), (38.89, 34.87)]),
        ("GND", 0.2, [(0, [P("R19", "2"), (16.95, 63.55)]), (1, [(16.95, 63.55), (13.95, 64.45), (8.05, 63.75), (5.75, 61.55)]), (0, [(5.75, 61.55), P("C23", "2")])], [(16.95, 63.55), (5.75, 61.55)]),
        ("VREF_V", 0.2, [(0, [P("R34", "2"), (26.15, 49.95)]), (1, [(26.15, 49.95), (24.05, 45.65), (24.35, 43.25), (24.35, 40.75)]), (0, [(24.35, 40.75), (24.45, 33.65), (24.75, 33.15), P("R35", "1")])], [(26.15, 49.95), (24.35, 40.75)]),
        ("LED2F_A", 0.2, [(0, [P("D20", "2"), (35.05, 45.45)]), (1, [(35.05, 45.45), (24.85, 45.55)]), (0, [P("R43", "2")])], [(35.05, 45.45), (24.80, 45.53)]),
        ("CMP1_P", 0.2, [(0, [P("U8", "14"), (16.55, 56.05)]), (1, [(16.55, 56.05), (14.55, 54.25), (3.35, 53.15), P("U7", "3")])], [(16.55, 56.05)]),
        ("WET2", 0.2, [(0, [P("D13", "2"), (24.35, 42.05), (25.35, 44.15), (26.05, 44.75), (26.65, 49.35), P("R31", "1")])], []),
        ("VIN_P", 0.2, [(0, [P("C24", "1"), (37.45, 12.05), (36.95, 11.55)]), (1, [(36.95, 11.55), (32.65, 10.75), (29.95, 10.65)]), (0, [(29.95, 10.65), (28.55, 11.45), (27.65, 12.45)]), (1, [(27.65, 12.45), (27.65, 17.45), (27.05, 18.25)]), (0, [(27.05, 18.25), P("U1", "1")])], [(36.95, 11.55), (29.95, 10.65), (27.65, 12.45), (27.05, 18.25)]),
        ("+5V", 0.3, [(0, [P("U3", "2"), (43.65, 56.95)]), (1, [(43.65, 56.95), (40.85, 57.05), (40.45, 56.85), (39.95, 56.95), (39.55, 57.35), (38.35, 60.45)]), (0, [(38.35, 60.45), (38.75, 63.45)]), (1, [(38.75, 63.45), (52.55, 61.95)]), (0, [P("R10", "1")])], [(43.65, 56.95), (38.35, 60.45), (38.75, 63.45), (52.56, 61.96)]),
        ("+5V", 0.3, [(0, [P("C12", "1"), (41.05, 50.05)]), (1, [(41.05, 50.05), (42.85, 50.25), (43.25, 50.65), (43.75, 51.35)]), (0, [(43.75, 51.35), (44.85, 52.95)]), (1, [(44.85, 52.95), (43.75, 55.15), (43.35, 55.45), (41.75, 55.45), (41.35, 55.95), (41.25, 56.35), (41.65, 56.95), (42.65, 57.05), (44.85, 56.95)]), (0, [P("U3", "2")])], [(41.05, 50.05), (43.75, 51.35), (44.85, 52.95), (44.85, 56.91)]),
        ("USB_VBUS", 0.3, [(0, [P("U5", "4"), (22.05, 77.85), (33.45, 75.65), (37.85, 74.45)]), (1, [(37.85, 74.45), (38.75, 73.55), (38.55, 65.15)]), (0, [(38.55, 65.15), (36.85, 69.35), P("Q3", "2")])], [(37.85, 74.45), (38.55, 65.15)]),
        ("+3V3", 0.3, [(0, [P("U10", "4"), (48.65, 35.75), (48.65, 31.55), P("U11", "4")])], []),
        ("+3V3", 0.3, [(0, [P("R7", "1"), (46.85, 45.35)]), (1, [(46.85, 45.35), P("U10", "4")])], [(46.85, 45.35)]),
        ("SEPIC_SW", 0.3, [(0, [P("L1", "1"), (69.15, 57.25)]), (1, [(69.15, 57.25), (67.65, 58.75), (61.35, 57.75), (58.45, 54.85), (56.35, 53.15), (54.15, 51.95)]), (0, [P("U2", "1")])], [(69.15, 57.25), (54.18, 51.99)]),
        ("TPS_PH", 0.2, [(0, [P("U3", "8"), (52.85, 57.45)]), (1, [(52.85, 57.45), (54.45, 57.75), (54.75, 57.95), (55.25, 59.25)]), (0, [(55.25, 59.25), (56.85, 60.45)]), (1, [(56.85, 60.45), (55.85, 65.05)]), (0, [P("L2", "1")])], [(52.85, 57.45), (55.25, 59.25), (56.85, 60.45), (55.83, 65.06)]),
        ("TPS_PH", 0.2, [(0, [P("C13", "2"), (53.85, 59.85), (54.15, 59.55)]), (1, [(54.15, 59.55), (54.85, 58.75), (54.95, 58.35), (54.65, 57.85), (53.95, 57.65), (52.85, 57.45)]), (0, [(52.85, 57.45), P("U3", "8")])], [(54.15, 59.55), (52.85, 57.45)]),
        ("TPS_COMP", 0.2, [(0, [P("C18", "1"), (34.65, 38.65), (37.35, 38.65), P("R9", "1")])], []),
        ("LTC_GATE", 0.2, [(0, [P("Q2", "1"), (47.95, 69.65)]), (1, [(47.95, 69.65), (56.25, 68.25), (59.25, 65.25)]), (0, [(59.25, 65.25), (68.85, 49.75), (69.65, 45.35), (73.85, 42.15)]), (1, [(73.85, 42.15), (74.15, 41.35), (74.05, 37.95), (71.25, 35.15)]), (0, [(71.25, 35.15), (70.85, 32.65), (68.05, 30.15), (64.85, 17.65), (63.85, 16.75)]), (1, [(63.85, 16.75), (63.25, 16.35), (51.25, 13.25)]), (0, [(51.25, 13.25), (45.05, 7.15), (42.95, 7.05), (41.65, 8.15), (36.65, 9.95), (33.25, 15.65), P("U1", "5")])], [(47.95, 69.65), (59.25, 65.25), (73.85, 42.15), (71.25, 35.15), (63.85, 16.75), (51.25, 13.25)]),
        ("LED2_A", 0.2, [(1, [P("D8", "2"), (34.65, 63.55), (34.45, 62.85), (38.05, 58.65), (41.05, 54.45), (41.15, 54.35)]), (0, [(41.15, 54.35), P("R17", "2")])], [(41.15, 54.35)]),
        ("JMP_A", 0.2, [(0, [P("D11", "1"), (21.45, 21.65), (21.55, 18.25), (19.05, 17.45), (18.65, 17.05), (18.35, 16.55)]), (1, [(18.35, 16.55), (20.35, 12.85)]), (0, [(20.35, 12.85), (21.45, 12.15), (22.35, 12.15), (22.75, 11.75), (22.95, 7.05), (23.55, 6.65)]), (1, [(23.55, 6.65), P("J6", "2")])], [(18.35, 16.55), (20.35, 12.85), (23.55, 6.65)]),
        ("IN1_S", 0.2, [(0, [P("D15", "1"), (36.35, 27.95)]), (1, [(36.35, 27.95), (31.65, 25.85)]), (0, [(31.65, 25.85), P("D16", "3")])], [(36.35, 27.95), (31.65, 25.85)]),
        ("VIN_P", 0.2, [(0, [P("C24", "1"), (37.75, 12.15), (37.45, 11.55), (37.75, 10.95), (38.45, 10.75), (41.55, 10.75)]), (1, [(41.55, 10.75), (44.75, 10.75)]), (0, [(44.75, 10.75), (46.45, 12.05), (51.25, 19.05), (54.65, 28.75), (58.55, 32.95), (59.25, 33.95)]), (1, [(59.25, 33.95), (65.15, 39.85)]), (0, [(65.15, 39.85), (65.85, 41.25), (65.75, 45.55)]), (1, [(65.75, 45.55), (63.85, 50.05)]), (0, [(63.85, 50.05), (62.95, 54.35), (61.55, 56.95), (57.55, 60.95), (53.45, 62.95), P("Q2", "2")])], [(41.55, 10.75), (44.75, 10.75), (59.25, 33.95), (65.15, 39.85), (65.75, 45.55), (63.85, 50.05)]),
        ("VIN_P", 0.3, [(0, [P("U1", "1"), (27.15, 18.25)]), (1, [(27.15, 18.25), (27.55, 17.35), (27.65, 16.15), (27.65, 12.45)]), (0, [(27.65, 12.45), (28.45, 11.45), (32.05, 8.65)]), (1, [(32.05, 8.65), (16.05, 9.45), P("Q1", "2")])], [(27.15, 18.25), (27.65, 12.45), (32.05, 8.65)]),
        ("+5V", 0.3, [(0, [P("C12", "1"), (41.65, 47.95), (46.95, 47.85), (47.15, 48.05)]), (1, [(47.15, 48.05), (47.65, 46.45), (48.55, 43.15), (51.15, 40.65), (51.25, 32.25)]), (0, [(51.25, 32.25), (51.25, 21.25)]), (1, [(51.25, 21.25), (51.25, 17.75)]), (0, [(51.25, 17.75), (44.75, 8.75), (44.75, 7.85)]), (1, [(44.75, 7.85), (44.75, 5.85)]), (0, [(44.75, 5.85), (42.55, 3.65)]), (1, [(42.55, 3.65), (25.75, 2.75), (15.35, 3.05), (8.15, 4.65), (6.75, 13.25), (6.75, 17.85), (7.85, 19.15), (9.55, 21.45), (11.95, 23.75), (12.75, 26.15)]), (0, [(12.75, 26.15), (14.65, 27.75), (14.95, 27.75)]), (1, [(14.95, 27.75), (15.05, 30.35)]), (0, [(15.05, 30.35), P("C27", "1")])], [(47.15, 48.05), (51.25, 32.25), (51.25, 21.25), (51.25, 17.75), (44.75, 7.85), (44.75, 5.85), (42.55, 3.65), (12.75, 26.15), (14.95, 27.75), (15.05, 30.35)]),
        ("VBUS_IN", 0.2, [(1, [P("C1", "1"), (5.35, 29.95), (5.45, 18.95), (5.65, 16.55), (5.65, 13.35)]), (0, [(5.65, 13.35), (8.55, 10.75), (17.65, 7.75), (19.35, 6.05), (21.75, 5.05), (22.65, 2.65), (25.65, 2.65), (41.85, 4.65), (44.65, 6.65), (45.25, 6.75), (50.55, 11.55)]), (1, [(50.55, 11.55), (69.95, 11.85), (70.35, 12.35), (72.75, 36.05), (74.55, 37.85), (74.65, 42.25), (74.15, 42.95), (73.25, 43.85)]), (0, [(73.25, 43.85), (72.65, 49.35)]), (1, [(72.65, 49.35), (66.55, 54.45), (65.75, 56.15)]), (0, [(65.75, 56.15), (59.75, 65.85), (57.15, 67.25), (55.15, 67.35), (49.75, 66.95), (48.75, 65.95)]), (1, [(48.75, 65.95), (46.95, 64.45)]), (0, [(46.95, 64.45), (45.65, 64.35), (42.45, 61.85), (42.05, 61.15), (38.75, 53.55), (38.15, 52.75), (37.25, 49.35)]), (1, [(37.25, 49.35), (32.85, 47.15), (31.85, 47.15)]), (0, [(31.85, 47.15), P("C3", "1")])], [(5.65, 13.35), (50.55, 11.55), (73.25, 43.85), (72.65, 49.35), (65.75, 56.15), (48.75, 65.95), (46.95, 64.45), (37.25, 49.35), (31.85, 47.15)]),
        ("GPIO11", 0.2, [(0, [P("Q6", "3"), (68.25, 34.95)]), (1, [(68.25, 34.95), (68.75, 35.85), (70.35, 42.05), (85.55, 57.25)]), (0, [(85.55, 57.25), (88.25, 66.45), (89.45, 67.75), P("U4", "6")])], [(68.25, 34.95), (85.55, 57.25)]),
        ("IN1_DIV", 0.2, [(0, [P("R24", "2"), (29.45, 20.45), (29.15, 20.65), (28.95, 21.35), (29.25, 23.25), (29.25, 24.55)]), (1, [(29.25, 24.55), (28.85, 28.85)]), (0, [(28.85, 28.85), P("R25", "1")])], [(29.25, 24.55), (28.85, 28.85)]),
        ("FREQ5", 0.2, [(0, [P("R5", "1"), (59.35, 41.15)]), (1, [(59.35, 41.15), (60.85, 41.15), (61.15, 41.45), (63.95, 47.65)]), (0, [(63.95, 47.65), (65.15, 48.85)]), (1, [(65.15, 48.85), (63.35, 56.85), (62.75, 57.25), (62.15, 57.05), (61.85, 56.45), (61.85, 52.45)]), (0, [(61.85, 52.45), (60.95, 49.45), P("U2", "10")])], [(59.35, 41.15), (63.95, 47.65), (65.15, 48.85), (61.85, 52.45)]),
        ("VREF_D", 0.2, [(0, [P("R36", "2"), (35.93, 58.98), (35.33, 58.38)]), (1, [(35.33, 58.38), (34.18, 57.23), (34.18, 54.28)]), (0, [(34.18, 54.28), (34.16, 52.18), (34.12, 52.12), (34.10, 51.88), (34.08, 51.83), (34.08, 51.68), (33.74, 51.26), (33.33, 50.93)]), (1, [(33.33, 50.93), (32.02, 52.23), (31.78, 52.23)]), (0, [(31.78, 52.23), (31.83, 58.58), (31.64, 58.84), (31.38, 59.03), (31.33, 59.03), (31.26, 59.06), (30.28, 59.08)]), (1, [(30.28, 59.08), (30.33, 61.03), (29.53, 61.83)]), (0, [P("R37", "1")])], [(35.33, 58.38), (34.18, 54.28), (33.33, 50.93), (31.78, 52.23), (30.28, 59.08), (29.52, 61.83)]),
        ("DRV2_G2", 0.2, [(0, [P("Q7", "1"), (75.85, 34.05)]), (1, [(75.85, 34.05), (76.65, 33.15), (76.65, 32.75), (76.05, 28.25), (71.65, 17.95), (70.75, 12.05), (70.05, 11.35), (65.65, 11.05)]), (0, [(65.65, 11.05), (60.35, 16.55), (57.85, 19.95), (57.85, 22.25)]), (1, [(57.85, 22.25), (57.85, 26.05)]), (0, [(57.85, 26.05), (57.85, 28.75), (58.75, 29.65)]), (1, [(58.75, 29.65), (53.75, 34.55)]), (0, [(53.75, 34.55), (52.45, 35.55)]), (1, [(52.45, 35.55), (52.85, 36.25), (52.85, 39.45), (52.45, 39.85)]), (0, [P("R21", "1")])], [(75.85, 34.05), (65.65, 11.05), (57.85, 22.25), (57.85, 26.05), (58.75, 29.65), (53.75, 34.55), (52.45, 35.55), (52.47, 39.84)]),
        ("COMP5", 0.2, [(0, [P("C10", "1"), (54.55, 43.95), (55.35, 44.05), (56.15, 43.95), P("R6", "1")])], []),
        ("COMP5_RC", 0.2, [(0, [P("C9", "1"), (68.15, 40.75), (68.25, 39.55), (68.15, 38.55), (67.05, 38.45), (65.55, 38.45), (65.25, 38.15)]), (1, [(65.25, 38.15), (61.75, 34.65), (61.75, 33.25), (61.85, 33.15)]), (0, [(61.85, 33.15), (61.45, 35.45), (59.55, 37.35)]), (1, [(59.55, 37.35), (58.85, 38.15), (58.55, 41.25), (58.85, 41.75), (60.75, 42.45)]), (0, [P("R6", "2")])], [(65.25, 38.15), (61.85, 33.15), (59.55, 37.35), (60.70, 42.48)]),
        ("COIL2_B", 0.3, [(1, [P("D10", "1"), (68.45, 37.95), (68.45, 37.85)]), (0, [(68.45, 37.85), (75.25, 37.95), P("D9", "2")])], [(68.45, 37.85)]),
        ("+5V", 0.2, [(0, [P("C11", "1"), (36.75, 61.45)]), (1, [(36.75, 61.45), (39.85, 57.05), (40.55, 56.85), (42.25, 56.95), (44.85, 56.95)]), (0, [P("U3", "2")])], [(36.75, 61.45), (44.85, 56.91)]),
        ("VBUS_IN", 0.3, [(0, [P("C4", "1"), (45.75, 45.35), (45.55, 47.05)]), (1, [(45.55, 47.05), (44.95, 48.75)]), (0, [(44.95, 48.75), (45.35, 51.05), (48.65, 52.65)]), (1, [(48.65, 52.65), (52.25, 56.25)]), (0, [(52.25, 56.25), (53.65, 55.35)]), (1, [(53.65, 55.35), (52.95, 53.75)]), (0, [(52.95, 53.75), (52.95, 50.85), P("U2", "4")])], [(45.55, 47.05), (44.95, 48.75), (48.65, 52.65), (52.25, 56.25), (53.65, 55.35), (52.95, 53.75)]),
        ("VBUS_IN", 0.3, [(0, [P("U2", "4"), (54.65, 50.25)]), (1, [(54.65, 50.25), (57.85, 53.25)]), (0, [(57.85, 53.25), (59.15, 53.15), (62.15, 53.25), (62.65, 52.75), (63.05, 49.75), (63.55, 49.25), (64.55, 49.35), (64.95, 49.65), (65.65, 49.55), P("L1", "3")])], [(54.65, 50.25), (57.85, 53.25)]),
        ("VBUS_IN", 0.3, [(0, [P("U2", "3"), (54.35, 50.45)]), (1, [(54.35, 50.45), (57.85, 53.25)]), (0, [(57.85, 53.25), (59.15, 53.15), (62.15, 53.25), (62.65, 52.75), (63.05, 49.75), (63.55, 49.25), (64.15, 49.25), (64.65, 49.75), (64.65, 50.35), (63.25, 54.95), (57.45, 67.25), (49.65, 67.25), (48.45, 66.05)]), (1, [(48.45, 66.05), (46.95, 64.55)]), (0, [(46.95, 64.55), P("Q2", "3")])], [(54.35, 50.45), (57.85, 53.25), (48.45, 66.05), (46.95, 64.55)]),
        ("GPIO22", 0.2, [(0, [P("R45", "1"), (57.25, 44.05)]), (1, [(57.25, 44.05), (55.45, 41.45), (50.65, 28.55), P("U11", "3")])], [(57.25, 44.05)]),
        ("GPIO22", 0.2, [(0, [P("R45", "1"), (57.225, 45.375), (57.225, 43.975)]), (1, [(57.225, 43.975), (57.225, 43.325), (56.390, 42.560), (55.625, 41.725), (55.600, 41.680), (55.575, 41.625), (55.575, 41.575), (55.525, 41.525), (55.525, 41.175), (55.575, 41.125), (55.575, 41.075), (55.610, 41.010), (55.625, 40.975), (55.740, 40.790), (55.925, 40.675), (55.925, 40.525), (55.960, 40.460), (55.975, 40.175), (56.010, 40.110), (56.025, 39.825), (56.060, 39.760), (56.075, 39.525), (56.110, 39.460), (56.125, 37.175), (56.175, 37.125), (56.175, 37.075), (56.210, 37.010), (56.225, 36.975), (56.510, 36.610), (56.875, 36.325)]), (0, [(56.875, 36.325), (56.975, 36.325), (57.540, 35.690), (58.175, 35.125), (58.230, 35.100), (58.275, 35.075), (58.325, 35.075), (58.375, 35.025), (59.325, 35.025), (60.030, 35.770)]), (1, [(60.030, 35.770), (62.390, 38.160), (64.775, 40.475), (64.830, 40.500), (64.875, 40.525), (64.925, 40.525), (64.975, 40.575), (65.325, 40.575), (65.725, 40.975), (68.275, 40.975), (81.420, 54.130)]), (0, [(81.420, 54.130), (88.375, 54.275), (91.525, 57.425), (92.730, 57.480), (93.925, 57.425), (98.675, 62.175), (98.975, 62.175), (99.025, 62.225), (99.025, 62.525), P("U4", "15")])], [(57.230, 43.980), (56.880, 36.330), (60.030, 35.770), (81.420, 54.130)]),
        ("VBUS_IN", 0.3, [(1, [P("Q2", "3"), (39.45, 69.45)]), (0, [(39.45, 69.45), P("Q3", "3")])], [(39.45, 69.45)]),
        ("VBUS_IN", 0.3, [(0, [P("U1", "6"), (28.85, 18.25)]), (1, [(28.85, 18.25), (27.25, 19.05), (26.75, 19.05), (25.75, 18.55), (25.05, 17.85)]), (0, [(25.05, 17.85), (25.15, 16.05), (24.95, 15.25), (22.25, 14.25), P("R2", "1")])], [(28.85, 18.25), (25.05, 17.85)]),
        ("VBUS_IN", 0.3, [(0, [P("U1", "6"), (32.55, 18.25)]), (1, [(32.55, 18.25), (34.15, 18.25)]), (0, [(34.15, 18.25), (35.25, 17.25)]), (1, [(35.25, 17.25), (43.45, 26.85), (44.05, 39.95), (44.05, 41.65), (43.05, 42.05)]), (0, [(43.05, 42.05), (35.95, 42.45)]), (1, [(35.95, 42.45), (31.85, 44.45)]), (0, [(31.85, 44.45), P("C3", "1")])], [(32.55, 18.25), (34.15, 18.25), (35.25, 17.25), (43.05, 42.05), (35.95, 42.45), (31.85, 44.45)]),
        ("+5V", 0.3, [(1, [P("K2", "5"), (58.25, 28.65), (57.85, 28.05), (52.75, 16.45)]), (0, [(52.75, 16.45), (51.25, 17.75)]), (1, [(51.25, 17.75), (51.95, 23.25)]), (0, [(51.95, 23.25), (55.35, 31.75), P("R22", "1")])], [(52.75, 16.45), (51.25, 17.75), (51.95, 23.25)]),
        ("CC1", 0.2, [(1, [P("J2", "A5"), (6.35, 74.65), (5.95, 74.05), (5.65, 71.95)]), (0, [(5.65, 71.95), P("R18", "1")])], [(5.65, 71.95)]),
        ("DRV2_G", 0.2, [(0, [P("Q6", "2"), (66.15, 33.25)]), (1, [(66.15, 33.25), (67.65, 33.45), (68.95, 33.45)]), (0, [(68.95, 33.45), P("R20", "1")])], [(66.15, 33.25), (68.95, 33.45)]),
        ("TPS_EN", 0.2, [(0, [P("R10", "2"), P("R11", "1")])], []),
        ("VIN_RAW", 0.25, [(0, [P("Q1", "3"), (13.62, 14.38), (13.12, 14.88), (13.12, 16.48)]), (1, [(13.12, 16.48), (7.53, 16.48)]), (0, [(7.53, 16.48), (4.17, 16.48), (1.68, 18.98), P("D2", "1")])], [(13.12, 16.48), (7.53, 16.48)]),
        ("+3V3", 0.2, [(0, [P("C15", "1"), (57.28, 58.43), (54.08, 58.43)]), (1, [(54.08, 58.43), (46.03, 58.43), (45.18, 59.28)]), (0, [(45.18, 59.28), (44.83, 59.62), (44.83, 61.62), (44.88, 61.68), (45.18, 61.68), (46.46, 62.89), (47.68, 64.17), (47.68, 64.83), (47.51, 65.06), (47.28, 65.23), (47.18, 65.23), (47.12, 65.28), (46.08, 65.28), (45.53, 65.82), (44.25, 65.82), (42.98, 65.82), (42.93, 65.88), (42.93, 67.48), (42.58, 67.83)]), (1, [(42.58, 67.83), (42.19, 68.14), (41.88, 68.53), (41.88, 68.62), (41.83, 68.67), (41.83, 68.88), (41.23, 69.48)]), (0, [(41.23, 69.48), (41.83, 70.08), (41.83, 70.33), (41.88, 70.38), (41.88, 70.48), (42.01, 70.69), (42.23, 70.83), (42.33, 70.83), (42.38, 70.88), (42.93, 70.88), (42.98, 70.92), (57.48, 70.92), (57.62, 70.78), (60.18, 70.78), (68.67, 62.28), P("C16", "1")])], [(54.08, 58.43), (45.18, 59.28), (42.58, 67.83), (41.23, 69.48)]),
        ("VIN_RAW", 0.25, [(0, [P("J1", "1"), (10.08, 6.43), (11.58, 6.43), (13.38, 4.62), (16.78, 4.62), (17.57, 5.43), (18.98, 5.43)]), (1, [(18.98, 5.43), (22.38, 5.43)]), (0, [(22.38, 5.43), (22.38, 5.62), (22.23, 5.78), (22.23, 11.62), (22.18, 11.68), (16.32, 11.68), (13.73, 14.28), P("Q1", "3")])], [(18.98, 5.43), (22.38, 5.43)]),
        ("RP_G", 0.2, [(0, [P("Q1", "1"), (8.58, 14.38), (8.58, 18.88), (8.68, 18.98)]), (1, [(8.68, 18.98), (10.58, 20.88)]), (0, [P("R1", "2")])], [(8.68, 18.98), (10.59, 20.90)]),
        ("+3V3", 0.2, [(0, [P("C14", "1"), (50.93, 68.98), (49.68, 67.73), (49.48, 67.73), (49.38, 67.62), (49.33, 67.62), (48.73, 67.03), (48.03, 67.03), (47.53, 66.53)]), (1, [(47.53, 66.53), (47.88, 66.53), (47.98, 66.62), (48.03, 66.62), (48.12, 66.73), (48.23, 66.73), (48.28, 66.78), (48.98, 66.78), (49.48, 66.28), (52.73, 66.28), (52.78, 66.23), (52.88, 66.23), (52.98, 66.12), (53.03, 66.12), (53.12, 66.03), (53.12, 65.98), (53.23, 65.88), (53.23, 65.78), (53.28, 65.73), (53.28, 63.12), (56.03, 60.38), (56.03, 60.33), (56.12, 60.23), (56.12, 60.18), (56.18, 60.12), (56.18, 60.08), (56.23, 60.03), (56.23, 59.98), (56.33, 59.88), (56.33, 59.83), (56.38, 59.78), (56.38, 59.73), (56.43, 59.68), (56.43, 59.62), (56.53, 59.53), (56.53, 59.48), (56.58, 59.43), (56.58, 59.38), (56.62, 59.33), (56.62, 59.28), (56.73, 59.18), (56.73, 59.12), (56.78, 59.08), (56.78, 59.03), (56.83, 58.98), (56.83, 58.93), (57.33, 58.43)]), (0, [P("C15", "1")])], [(47.53, 66.53), (57.32, 58.44)]),
        ("RP_G", 0.2, [(1, [P("D2", "2"), (1.68, 13.98), (4.88, 17.18), (4.88, 17.23)]), (0, [(4.88, 17.23), (6.93, 17.23), (8.68, 18.98)]), (1, [(8.68, 18.98), (10.58, 20.88)]), (0, [P("R1", "2")])], [(4.88, 17.23), (8.68, 18.98), (10.59, 20.90)]),
        ("IN1_S", 0.2, [(0, [P("R24", "1"), (23.85, 20.75)]), (1, [(23.85, 20.75), (21.15, 21.95), (17.45, 23.25), (16.35, 27.45), (16.05, 27.75)]), (0, [(16.05, 27.75), (15.25, 28.45), (14.85, 28.55), (11.65, 27.55), (11.25, 27.05), (13.35, 19.15), (15.95, 16.55)]), (1, [(15.95, 16.55), (18.75, 13.45), (19.85, 12.25), (20.55, 12.05), (23.25, 12.35)]), (0, [(23.25, 12.35), (25.35, 12.05), (25.55, 11.25), (25.25, 8.95), P("R23", "2")])], [(23.85, 20.75), (16.05, 27.75), (15.95, 16.55), (23.25, 12.35)]),
        ("USB_DM", 0.3, [(0, [P("U5", "3"), (18.25, 75.45)]), (1, [(18.25, 75.45), (17.65, 75.95), (15.45, 76.75), (15.25, 77.15), (15.35, 77.45), (15.65, 77.65), (18.65, 77.85), (71.85, 77.65), (73.95, 75.55), (104.55, 71.65), (107.75, 68.45)]), (0, [P("U4", "23")])], [(18.25, 75.45), (107.75, 68.40)]),
        ("STAT_N", 0.2, [(1, [P("D3", "1"), (16.25, 22.65), (17.15, 20.95)]), (0, [(17.15, 20.95), (17.35, 16.85)]), (1, [(17.35, 16.85), (18.35, 14.95)]), (0, [(18.35, 14.95), (20.35, 14.95)]), (1, [(20.35, 14.95), (24.55, 14.25)]), (0, [(24.55, 14.25), (28.45, 15.65), P("U1", "4")])], [(17.15, 20.95), (17.35, 16.85), (18.35, 14.95), (20.35, 14.95), (24.55, 14.25)]),
        ("DRY_EN", 0.2, [(0, [P("D12", "1"), (18.25, 37.95), (15.95, 33.75)]), (1, [(15.95, 33.75), (15.05, 32.55)]), (0, [(15.05, 32.55), (13.55, 32.35)]), (1, [(13.55, 32.35), (13.45, 25.35), (13.35, 25.25)]), (0, [(13.35, 25.25), P("D11", "2")])], [(15.95, 33.75), (15.05, 32.55), (13.55, 32.35), (13.35, 25.25)]),
        ("IN1", 0.2, [(0, [P("J5", "1"), (26.75, 9.75)]), (1, [(26.75, 9.75), (24.25, 11.05)]), (0, [P("R23", "1")])], [(26.75, 9.75), (24.24, 11.07)]),
        ("USB_VBUS", 0.3, [(0, [P("C23", "1"), (5.65, 62.65)]), (1, [(5.65, 62.65), (4.35, 61.25), (3.75, 59.55)]), (0, [(3.75, 59.55), (3.95, 71.35), (5.75, 73.15), (7.05, 73.15), (7.55, 73.65), (8.95, 75.45), (10.05, 77.25), P("J2", "A9")])], [(5.65, 62.65), (3.75, 59.55)]),
        ("FCOM", 0.3, [(0, [P("U8", "1"), (12.65, 57.55), (11.95, 56.85)]), (1, [(11.95, 56.85), (11.45, 56.55), (4.95, 56.55)]), (0, [(4.95, 56.55), (1.75, 56.55), (1.65, 58.85), (3.05, 66.35)]), (1, [(3.05, 66.35), (5.45, 69.85)]), (0, [(5.45, 69.85), (8.15, 69.85)]), (1, [(8.15, 69.85), (17.25, 71.95), (21.65, 76.15), (22.25, 76.15), (22.75, 75.65), (22.65, 74.45), (19.45, 71.25)]), (0, [(19.45, 71.25), (18.15, 69.45), (11.95, 66.65), P("C28", "2")])], [(11.95, 56.85), (4.95, 56.55), (3.05, 66.35), (5.45, 69.85), (8.15, 69.85), (19.45, 71.25)]),
        ("GND", 0.3, [(0, [P("C12", "2"), (41.55, 50.85), (41.35, 51.05)]), (1, [(41.35, 51.05), (39.95, 50.65), (38.15, 50.65), (37.05, 51.45)]), (0, [(37.05, 51.45), (36.85, 54.45)]), (1, [(36.85, 54.45), (36.25, 55.25), (36.15, 57.05), (37.35, 58.35)]), (0, [(37.35, 58.35), (39.15, 60.15), P("C11", "2")])], [(41.35, 51.05), (37.05, 51.45), (36.85, 54.45), (37.35, 58.35)]),
        ("GND", 0.3, [(0, [P("C24", "2"), P("U6", "2")])], []),
        ("GND", 0.3, [(0, [P("C7", "2"), (73.65, 47.45)]), (1, [(73.65, 47.45), (72.15, 47.05)]), (0, [(72.15, 47.05), P("L1", "4")])], [(73.65, 47.45), (72.15, 47.05)]),
        ("GND", 0.3, [(0, [P("C8", "2"), (52.15, 43.75), (50.85, 42.45), (47.25, 42.45), (46.95, 42.75)]), (1, [(46.95, 42.75), (45.85, 43.85), (42.95, 49.45)]), (0, [(42.95, 49.45), (41.35, 51.05)]), (1, [(41.35, 51.05), (39.95, 50.65), (37.75, 50.75), (37.05, 51.45)]), (0, [(37.05, 51.45), (36.85, 54.45)]), (1, [(36.85, 54.45), (36.25, 55.25), (36.15, 56.35), (36.35, 57.35), (37.35, 58.35)]), (0, [(37.35, 58.35), (40.45, 61.45), (40.45, 69.95), (41.05, 70.55)]), (1, [(41.05, 70.55), (42.85, 71.45), (45.55, 71.45), (56.55, 68.65), (59.95, 65.65), (62.05, 59.35)]), (0, [(62.05, 59.35), (64.45, 55.25)]), (1, [(64.45, 55.25), (65.95, 48.85), (65.65, 47.95)]), (0, [(65.65, 47.95), (64.15, 46.85), (62.05, 46.85)]), (1, [(62.05, 46.85), (60.35, 45.45)]), (0, [P("R45", "2")])], [(46.95, 42.75), (42.95, 49.45), (41.35, 51.05), (37.05, 51.45), (36.85, 54.45), (37.35, 58.35), (41.05, 70.55), (62.05, 59.35), (64.45, 55.25), (65.65, 47.95), (62.05, 46.85), (60.31, 45.44)]),
        ("GND", 0.3, [(0, [P("C9", "2"), (69.35, 44.55)]), (1, [(69.35, 44.55), (70.95, 46.15)]), (0, [(70.95, 46.15), P("L1", "4")])], [(69.35, 44.55), (70.95, 46.15)]),
        ("GND", 0.3, [(0, [P("D5", "2"), (50.15, 48.95)]), (1, [(50.15, 48.95), (48.35, 46.85)]), (0, [(48.35, 46.85), (48.25, 43.15), (46.95, 42.75)]), (1, [(46.95, 42.75), (45.85, 43.85), (43.15, 48.25), (42.25, 49.15)]), (0, [P("C12", "2")])], [(50.15, 48.95), (48.35, 46.85), (46.95, 42.75), (42.26, 49.13)]),
        ("GND", 0.3, [(1, [P("J2", "A1"), (4.85, 71.45), (5.35, 70.95)]), (0, [(5.35, 70.95), (14.85, 70.05), (15.95, 70.35), (18.65, 72.05)]), (1, [(18.65, 72.05), (21.95, 75.35)]), (0, [(21.95, 75.35), (21.95, 76.95)]), (1, [(21.95, 76.95), (18.15, 76.85), (17.25, 76.95)]), (0, [(17.25, 76.95), P("J2", "A12")])], [(5.35, 70.95), (18.65, 72.05), (21.95, 75.35), (21.95, 76.95), (17.25, 76.95)]),
        ("GND", 0.3, [(0, [P("R4", "2"), (63.75, 33.75)]), (1, [(63.75, 33.75), (65.95, 18.85)]), (0, [(65.95, 18.85), (63.95, 14.75), (63.55, 14.35)]), (1, [(63.55, 14.35), (62.45, 13.25)]), (0, [(62.45, 13.25), (64.55, 10.95)]), (1, [(64.55, 10.95), (65.35, 10.25), (69.55, 10.75), (70.35, 10.95), (71.25, 11.85), (72.05, 15.75)]), (0, [(72.05, 15.75), (72.55, 24.55), (76.15, 28.45), (76.25, 32.15), P("Q7", "2")])], [(63.75, 33.75), (65.95, 18.85), (63.55, 14.35), (62.45, 13.25), (64.55, 10.95), (72.05, 15.75)]),
        ("GND", 0.3, [(0, [P("R5", "2"), (63.35, 31.85), (63.65, 31.05), (63.75, 27.65)]), (1, [(63.75, 27.65), (64.15, 26.55), (65.95, 18.85)]), (0, [(65.95, 18.85), (63.95, 14.75), (63.55, 14.35)]), (1, [(63.55, 14.35), (62.45, 13.25)]), (0, [(62.45, 13.25), (64.55, 10.95)]), (1, [(64.55, 10.95), (65.35, 10.25), (69.55, 10.75), (70.35, 10.95), (71.25, 11.85), (71.75, 13.75)]), (0, [(71.75, 13.75), (72.75, 24.75), (76.15, 28.45), (76.25, 32.35), (74.35, 34.45), (74.25, 35.15), (74.25, 36.45)]), (1, [(74.25, 36.45), (75.05, 37.75), (75.15, 42.45), (75.05, 42.95)]), (0, [(75.05, 42.95), (73.65, 47.45)]), (1, [(73.65, 47.45), (68.95, 42.75)]), (0, [(68.95, 42.75), P("C9", "2")])], [(63.75, 27.65), (65.95, 18.85), (63.55, 14.35), (62.45, 13.25), (64.55, 10.95), (71.75, 13.75), (74.25, 36.45), (75.05, 42.95), (73.65, 47.45), (68.95, 42.75)]),
        ("GND", 0.3, [(0, [P("R8", "2"), P("C4", "2")])], []),
        ("GND", 0.3, [(0, [P("U3", "7"), (48.45, 56.15), (44.25, 50.75), (43.85, 50.55), (42.35, 50.15), (41.95, 50.45), (41.35, 51.05)]), (1, [(41.35, 51.05), (39.95, 50.65), (38.15, 50.65), (37.05, 51.45)]), (0, [(37.05, 51.45), (36.85, 54.45)]), (1, [(36.85, 54.45), (36.25, 55.25), (36.15, 56.35), (36.35, 57.35), (37.35, 58.35)]), (0, [(37.35, 58.35), (40.35, 61.35)]), (1, [(40.35, 61.35), (43.95, 61.85), (46.85, 61.85), (46.95, 61.75)]), (0, [(46.95, 61.75), (49.05, 64.05)]), (1, [(49.05, 64.05), (50.55, 65.55)]), (0, [(50.55, 65.55), P("C14", "2")])], [(41.35, 51.05), (37.05, 51.45), (36.85, 54.45), (37.35, 58.35), (40.35, 61.35), (46.95, 61.75), (49.05, 64.05), (50.55, 65.55)]),
        ("GND", 0.3, [(0, [P("J2", "B1"), (18.05, 76.95)]), (1, [(18.05, 76.95), (19.85, 76.85), (21.95, 76.95)]), (0, [(21.95, 76.95), (21.95, 75.35)]), (1, [(21.95, 75.35), (17.35, 71.35), (16.55, 70.95)]), (0, [(16.55, 70.95), (15.45, 70.15), (13.65, 70.15), (5.35, 70.95)]), (1, [(5.35, 70.95), (4.85, 71.75), P("J2", "A1")])], [(18.05, 76.95), (21.95, 76.95), (21.95, 75.35), (16.55, 70.95), (5.35, 70.95)]),
        ("GND", 0.3, [(0, [P("R44", "2"), (55.525, 37.225), (55.525, 37.575), (55.375, 37.725)]), (1, [(55.375, 37.725), (55.375, 39.225)]), (0, [(55.375, 39.225), (55.375, 40.475), (55.475, 40.575), (55.430, 42.730)]), (1, [(55.430, 42.730), (56.425, 43.675), (56.425, 43.725), (56.475, 43.775), (56.430, 44.000), (56.475, 44.225), (56.525, 44.275), (56.525, 44.375), (56.610, 44.490), (56.625, 44.525), (57.925, 45.825), (57.925, 49.125)]), (0, [(57.925, 49.125), (58.775, 49.975), (59.125, 49.975), (59.375, 50.225)]), (1, [(59.375, 50.225), (59.375, 47.775), (59.425, 47.725), (59.425, 47.675), (59.525, 47.575), (59.525, 47.525), (59.575, 47.475), (59.575, 47.425), (59.625, 47.375), (59.625, 46.125), (60.325, 45.425)]), (0, [P("R45", "2")])], [(55.380, 37.730), (55.380, 39.230), (55.430, 42.730), (57.930, 49.120), (59.380, 50.230), (60.310, 45.440)]),
        ("+5V", 0.2, [(0, [P("R3", "1"), (63.95, 42.75)]), (1, [(63.95, 42.75), (67.75, 45.45), (70.15, 50.45)]), (0, [(70.15, 50.45), (72.95, 50.05), (73.25, 49.85), (76.15, 46.65)]), (1, [(76.15, 46.65), (77.75, 43.25), (79.15, 41.65), (79.25, 39.75), (79.15, 38.05), (75.95, 15.85), (70.55, 10.45), (67.55, 9.95), (65.15, 9.75), (63.95, 10.45), (63.45, 10.95)]), (0, [(63.45, 10.95), (61.75, 12.95), (59.65, 16.25)]), (1, [(59.65, 16.25), (57.85, 20.05), (57.05, 22.35), (57.05, 26.15), (58.05, 28.35), (58.55, 28.75), P("K2", "5")])], [(63.95, 42.75), (70.15, 50.45), (76.15, 46.65), (63.45, 10.95), (59.65, 16.25)]),
        ("+5V", 0.3, [(0, [P("R10", "1"), (48.25, 61.95)]), (1, [(48.25, 61.95), (47.05, 62.55), (42.85, 63.25), (39.45, 67.35)]), (0, [(39.45, 67.35), (37.85, 68.95)]), (1, [(37.85, 68.95), (33.35, 68.95)]), (0, [(33.35, 68.95), (30.45, 70.85), (30.45, 73.45), (31.55, 74.55)]), (1, [(31.55, 74.55), (32.25, 75.25), (36.45, 75.35), (54.55, 73.65), (57.85, 70.65), (66.95, 65.95), (67.95, 64.95), (74.15, 63.25)]), (0, [P("D4", "1")])], [(48.25, 61.95), (39.45, 67.35), (37.85, 68.95), (33.35, 68.95), (31.55, 74.55), (74.14, 63.30)]),
        ("CMP2_P", 0.2, [(1, [P("U7", "5"), (5.45, 40.95), (2.65, 17.15), (2.25, 16.55), (2.25, 15.65)]), (0, [(2.25, 15.65), (2.85, 14.65), (6.65, 4.65), (8.15, 3.75), (12.35, 3.05), (22.05, 1.55), (26.55, 1.55), (43.05, 2.55), (52.75, 9.25)]), (1, [(52.75, 9.25), (66.55, 9.35), (70.75, 10.05), (76.45, 15.75), (79.65, 38.65), (79.75, 40.05), (79.55, 41.85), (77.25, 46.05)]), (0, [(77.25, 46.05), (76.65, 47.25), (70.35, 53.55)]), (1, [(70.35, 53.55), (69.85, 57.55), (69.65, 57.85), (56.75, 69.15), (45.45, 71.95), (39.55, 71.95)]), (0, [(39.55, 71.95), (37.95, 73.45), (32.65, 75.25), (31.25, 75.35), (27.95, 72.05)]), (1, [(27.95, 72.05), (27.35, 70.55)]), (0, [(27.35, 70.55), (26.95, 69.25), (24.65, 68.65)]), (1, [(24.65, 68.65), (9.45, 69.05), (8.95, 68.55)]), (0, [(8.95, 68.55), P("R39", "2")])], [(2.25, 15.65), (52.75, 9.25), (77.25, 46.05), (70.35, 53.55), (39.55, 71.95), (27.95, 72.05), (27.35, 70.55), (24.65, 68.65), (8.95, 68.55)]),
        ("GND", 0.2, [(0, [P("D1", "2"), (27.05, 3.65), (36.75, 4.65), (37.65, 7.35)]), (1, [(37.65, 7.35), (38.65, 8.15), (42.05, 8.85)]), (0, [(42.05, 8.85), (43.75, 8.15)]), (1, [(43.75, 8.15), (44.75, 8.65), (45.35, 8.35), (45.55, 7.65), (45.75, 6.15)]), (0, [(45.75, 6.15), (45.25, 5.25), (42.85, 2.95), (23.45, 2.15), (18.65, 2.65), (8.15, 4.25), (7.25, 5.15)]), (1, [(7.25, 5.15), (6.55, 9.45)]), (0, [(6.55, 9.45), (14.05, 7.45), P("J1", "2")])], [(37.65, 7.35), (42.05, 8.85), (43.75, 8.15), (45.75, 6.15), (7.25, 5.15), (6.55, 9.45)]),
        ("VIN_RAW", 0.5, [(0, [P("D1", "1"), (13.15, 4.55), (13.05, 5.15), (12.45, 5.55), P("J1", "1")])], []),
        ("GND", 0.2, [(1, [P("D8", "1"), (37.6, 67.19), (37.6, 64.4), (40.3, 64.4)]), (0, [(40.3, 64.4), P("C11", "2")])], [(40.3, 64.4)]),
        # J1.2 B.Cu stub (free end into south-band pour): merges the
        # peninsular B island at J1.2 into the main pour (starved
        # thermal spoke fix); not pad-to-pad.
        ("GND", 0.2, [(1, [P("J1", "2"), (17.5, 4.9), (18.98, 4.64), (26.5, 4.64)])], []),
    ]
    FORCE_PAIRS = {
        ("COIL2_B", "D10", "1", "K2", "2"),
        ("USB_VBUS", "J2", "A4", "J2", "A9"),
        ("USB_VBUS", "J2", "B4", "U5", "4"),
        ("TPS_BOOT", "C13", "1", "U3", "1"),
        ("CMP2_OUT", "R39", "1", "U7", "7"),
        ("CMP2_OUT", "D20", "1", "U7", "7"),
        ("CMP2_OUT", "D20", "1", "U11", "2"),
        ("FCOM", "R25", "2", "R35", "2"),
        ("FCOM", "C25", "2", "D16", "1"),
        ("FCOM", "D16", "1", "C26", "2"),
        ("FCOM", "C25", "2", "D14", "1"),
        ("FCOM", "C25", "2", "R33", "2"),
        ("FCOM", "D18", "1", "U8", "8"),
        ("USB_DM", "J2", "B6", "U5", "3"),
        ("FV", "R34", "1", "R42", "1"),
        ("FV", "U8", "16", "C29", "1"),
        ("FV", "R42", "1", "R36", "1"),
        ("FV", "C25", "1", "R43", "1"),
        ("FCOM", "R35", "2", "R28", "2"),
        ("FCOM", "R28", "2", "D18", "1"),
        ("USB_DP", "J2", "B7", "U5", "2"),
        ("FCOM", "U8", "1", "U8", "3"),
        ("FCOM", "C28", "2", "C29", "2"),
        ("IN1_S", "D16", "3", "U8", "13"),
        ("CC2", "J2", "B5", "R19", "1"),
        ("IN1_DIV", "R25", "1", "U8", "2"),
        ("CMP1_OUT", "R38", "1", "U7", "1"),
        ("CMP1_OUT", "D19", "1", "R38", "1"),
        ("STAT_N", "R2", "2", "U1", "4"),
        ("STAT_N", "U1", "4", "Q6", "1"),
        ("STAT_N", "U1", "4", "Q3", "1"),
        ("FV", "D14", "2", "R33", "1"),
        ("FV", "J6", "1", "R33", "1"),
        ("FCOM", "C26", "2", "R46", "2"),
        ("DRY_EN", "U8", "10", "U8", "11"),
        ("TPS_SS", "C17", "1", "U3", "4"),
        ("IN2_S", "D18", "3", "R27", "1"),
        ("IN2_S", "D18", "3", "U9", "13"),
        ("FV", "D14", "2", "C26", "1"),
        ("FV", "C25", "1", "R41", "1"),
        ("FV", "C29", "1", "U9", "16"),
        ("FCOM", "R25", "2", "U6", "5"),
        ("FCOM", "U6", "5", "J5", "2"),
    ("DRY_EN", "U8", "11", "U9", "9"),
    ("WET2M", "R31", "2", "R32", "1"),
    ("WET1", "D12", "2", "R29", "1"),
    ("DRY_EN", "R46", "1", "D11", "2"),
    ("CMP1_P", "R38", "2", "U8", "14"),
    ("TPS_EN", "R10", "2", "U3", "3"),
    ("GND", "C17", "2", "C3", "2"),
    ("GND", "C19", "2", "R19", "2"),
    ("GND", "R18", "2", "R19", "2"),
    ("LED1F_A", "D19", "2", "R42", "2"),
    ("TPS_COMP", "C19", "1", "U3", "6"),
    ("TPS_COMP", "C18", "1", "C19", "1"),
    ("+3V3", "R17", "1", "R7", "1"),
    ("+3V3", "C15", "1", "R17", "1"),
    ("TPS_COMP_RC", "C18", "2", "R9", "2"),
    ("FV", "U7", "8", "U8", "16"),
    ("GND", "C11", "2", "C19", "2"),
    ("GND", "C27", "2", "D3", "2"),
    ("GND", "C1", "2", "C27", "2"),
    ("CMP2_P", "R39", "2", "U9", "14"),
    ("CMP2_M", "U7", "6", "U9", "15"),
    ("VREF_V", "R34", "2", "U8", "12"),
    ("FV", "R43", "1", "R34", "1"),
    ("FV", "D17", "3", "U6", "7"),
    ("FV", "C25", "1", "D14", "2"),
    ("TPS_PH", "C13", "2", "D5", "1"),
    ("TPS_FB", "R7", "2", "U3", "5"),
    ("SS5", "C8", "1", "U2", "5"),
    ("OPT2_A", "R41", "2", "U11", "1"),
    ("IN2", "R26", "1", "R32", "2"),
    ("IN2", "J5", "3", "R26", "1"),
    ("IN1", "J5", "1", "R30", "2"),
    ("GPIO12", "R44", "1", "U4", "10"),
    ("GPIO12", "R44", "1", "U10", "3"),
    ("FV", "D17", "3", "D15", "3"),
    ("FV", "C30", "1", "U9", "16"),
    ("FCOM", "U9", "7", "R37", "2"),
    ("FCOM", "D16", "1", "R25", "2"),
    ("FB5", "R4", "1", "U2", "9"),
    ("GND", "C4", "2", "C3", "2"),
    ("GND", "U5", "1", "R18", "2"),
    ("GND", "U2", "6", "D5", "2"),
    ("GND", "U1", "3", "C24", "2"),
    ("GND", "R5", "2", "R4", "2"),
    ("GND", "R11", "2", "U3", "7"),
    ("GND", "D3", "2", "U1", "2"),
    ("GND", "D1", "2", "U1", "3"),
    ("VREF_V", "R34", "2", "U9", "12"),
    ("WET1M", "R29", "2", "R30", "1"),
    ("CMP1_M", "U7", "2", "U8", "15"),
    ("FV", "R41", "1", "D17", "3"),
    ("GND", "C1", "2", "C17", "2"),
    ("IN2_DIV", "R28", "1", "U9", "2"),
    ("CMP1_OUT", "D19", "1", "U10", "2"),
    ("IN2_S", "D17", "1", "R26", "2"),
    ("FV", "D15", "3", "R40", "1"),
    ("GND", "R19", "2", "C23", "2"),
        ("WET2", "D13", "2", "R31", "1"),
        ("VREF_V", "R34", "2", "R35", "1"),
        ("LED2F_A", "D20", "2", "R43", "2"),
        ("CMP1_P", "U8", "14", "U7", "3"),
        ("VIN_P", "C24", "1", "U1", "1"),
        ("+5V", "U3", "2", "R10", "1"),
        ("+5V", "C12", "1", "U3", "2"),
        ("USB_VBUS", "U5", "4", "Q3", "2"),
        ("+3V3", "U10", "4", "U11", "4"),
        ("+3V3", "R7", "1", "U10", "4"),
        ("SEPIC_SW", "L1", "1", "U2", "1"),
        ("TPS_PH", "U3", "8", "L2", "1"),
        ("TPS_PH", "C13", "2", "U3", "8"),
        ("TPS_COMP", "C18", "1", "R9", "1"),
        ("LTC_GATE", "Q2", "1", "U1", "5"),
        ("LED2_A", "D8", "2", "R17", "2"),
        ("JMP_A", "D11", "1", "J6", "2"),
        ("IN1_S", "D15", "1", "D16", "3"),
        ("VIN_P", "C24", "1", "Q2", "2"),
        ("VIN_P", "U1", "1", "Q1", "2"),
        ("+5V", "C12", "1", "C27", "1"),
        ("VBUS_IN", "C1", "1", "C3", "1"),
        ("GPIO11", "Q6", "3", "U4", "6"),
        ("IN1_DIV", "R24", "2", "R25", "1"),
        ("FREQ5", "R5", "1", "U2", "10"),
        ("VREF_D", "R36", "2", "R37", "1"),
        ("DRV2_G2", "Q7", "1", "R21", "1"),
        ("COMP5", "C10", "1", "R6", "1"),
        ("COMP5_RC", "C9", "1", "R6", "2"),
        ("COIL2_B", "D10", "1", "D9", "2"),
        ("+5V", "C11", "1", "U3", "2"),
        ("VBUS_IN", "C4", "1", "U2", "4"),
        ("VBUS_IN", "U2", "4", "L1", "3"),
        ("VBUS_IN", "U2", "3", "Q2", "3"),
        ("GPIO22", "R45", "1", "U11", "3"),
        ("GPIO22", "R45", "1", "U4", "15"),
        ("VBUS_IN", "Q2", "3", "Q3", "3"),
        ("VBUS_IN", "U1", "6", "R2", "1"),
        ("VBUS_IN", "U1", "6", "C3", "1"),
        ("+5V", "K2", "5", "R22", "1"),
        ("CC1", "J2", "A5", "R18", "1"),
        ("DRV2_G", "Q6", "2", "R20", "1"),
        ("TPS_EN", "R10", "2", "R11", "1"),
        ("VIN_RAW", "Q1", "3", "D2", "1"),
        ("+3V3", "C15", "1", "C16", "1"),
        ("VIN_RAW", "J1", "1", "Q1", "3"),
        ("RP_G", "Q1", "1", "R1", "2"),
        ("+3V3", "C14", "1", "C15", "1"),
        ("RP_G", "D2", "2", "R1", "2"),
        ("IN1_S", "R24", "1", "R23", "2"),
        ("USB_DM", "U5", "3", "U4", "23"),
        ("STAT_N", "D3", "1", "U1", "4"),
        ("DRY_EN", "D12", "1", "D11", "2"),
        ("IN1", "J5", "1", "R23", "1"),
        ("USB_VBUS", "C23", "1", "J2", "A9"),
        ("FCOM", "U8", "1", "C28", "2"),
        ("GND", "C12", "2", "C11", "2"),
        ("GND", "C24", "2", "U6", "2"),
        ("GND", "C7", "2", "L1", "4"),
        ("GND", "C8", "2", "R45", "2"),
        ("GND", "C9", "2", "L1", "4"),
        ("GND", "D5", "2", "C12", "2"),
        ("GND", "J2", "A1", "J2", "A12"),
        ("GND", "R4", "2", "Q7", "2"),
        ("GND", "R5", "2", "C9", "2"),
        ("GND", "R8", "2", "C4", "2"),
        ("GND", "U3", "7", "C14", "2"),
        ("GND", "J2", "B1", "J2", "A1"),
        ("GND", "R44", "2", "R45", "2"),
        ("+5V", "R3", "1", "K2", "5"),
        ("+5V", "R10", "1", "D4", "1"),
        ("CMP2_P", "U7", "5", "R39", "2"),
        ("GND", "D1", "2", "J1", "2"),
        ("VIN_RAW", "D1", "1", "J1", "1"),
        ("GND", "D8", "1", "C11", "2"),

    }
    for (lnet, lw, lruns, lvias) in MANUAL_LINKS:
        for (llayer, lpts) in lruns:
            for a, b in zip(lpts, lpts[1:]):
                if a == b:
                    continue
                if not seg_foreign_pad_ok(a, b, lnet, lw, llayer):
                    raise SystemExit(
                        f"manual link {lnet} {a}->{b} clips a foreign pad")
                if not seg_slot_ok(a, b, lw):
                    raise SystemExit(
                        f"manual link {lnet} {a}->{b} violates slot clearance")
                if not seg_edge_ok(a, b, lw):
                    raise SystemExit(
                        f"manual link {lnet} {a}->{b} violates edge clearance")
                if not seg_dynamic_ok(a, b, lnet, lw, llayer):
                    raise SystemExit(
                        f"manual link {lnet} {a}->{b} hits an emitted track/via")
                add_track(a, b, lnet, lw,
                          pcbnew.F_Cu if llayer == LI_F else pcbnew.B_Cu)
                stamp_track(a, b, lw, net_bit[lnet], (llayer,))
        for vp in lvias:
            if not via_static_ok(vp, lnet):
                raise SystemExit(
                    f"manual link {lnet} via {vp} violates "
                    "pad/slot/edge clearance")
            if not via_dynamic_ok(vp, lnet):
                raise SystemExit(
                    f"manual link {lnet} via {vp} hits an emitted track/via")
            via(vp, lnet)
            stamp_via(vp, net_bit[lnet])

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
    # Ticket-05 mains exclusion: the south-east rectangle bx 53-110,
    # by 0-37 (KiCad kx 63-119, ky 53-89) is also excluded, so the
    # B.Cu GND pour stays >=5 mm (edge-to-edge, measured) from every
    # mains through-hole pad (westmost mains pad edge bx 58.5, north
    # edge by 31.5) instead of sitting at the 0.5 mm zone clearance
    # under the relays/terminals. GND pads inside the exclusion
    # connect via the explicit track tree (routed stubs + vias).
    for x, y in ((X0 + 1.0, Y0 + 1.0), (X1 - 1.0, Y0 + 1.0),
                 (X1 - 1.0, 53.0), (63.0, 53.0), (63.0, Y1 - 1.0),
                 (X0 + 1.0, Y1 - 1.0),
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

    # Ticket-05 silk completion (audited against the T04 render:
    # several labels were hidden under component bodies or sat on
    # pads -- VIN text under Q1, IN1 on R26 pads, DRY on R26.1, title
    # across SW2/C30/Q3). Positions below are in component-free
    # strips verified by bounding-box checks vs pads/courtyards.
    silk_text("thread-2relay-2input T05", 40, 78.6, 1.4)
    # VIN polarity south of the terminal body (pins at bx 10 / 15.08):
    # "+VIN..." leads on the pin-1 side, "-" sits under pin 2 (GND).
    silk_text("+VIN 5-24V", 9.2, 1.6, 1.0)
    silk_text("-", 15.08, 1.6, 1.2)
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
    silk_text("CH1 LED", 90, 44.5, 1.0)
    silk_text("CH2 LED", 67.5, 44.6, 1.0)
    silk_text("ANT KEEP-OUT", 83, 78.5, 1.2)
    # Field terminal labels moved to the strip south of J5 (ticket 05:
    # the ticket-04 north row put IN1 on R26's pads and DRY on R26.1).
    silk_text("IN1", 30, 1.6, 1.0)
    silk_text("FCOM", 35.08, 1.6, 1.0)
    silk_text("IN2", 40.16, 1.6, 1.0)
    # VOLT/DRY mode labelling west of J6 (jumper fitted = DRY), with
    # the jumper state spelled out (a bare VOLT/DRY pair read like a
    # pin selector, which this 2-pin jumper is not).
    silk_text("VOLT-OFF", 19.5, 17.5, 0.9)
    silk_text("DRY-ON", 19.7, 15.9, 0.9)
    # USB-C programming connector + manual-recovery switches + the
    # functional LED identifiers (ticket 05 silk completion; LED
    # and switch labels sit beside the parts, clear of their pads).
    silk_text("USB-C PROG", 7.5, 72.4, 1.1)
    silk_text("BOOT", 68.5, 68.0, 0.8)
    silk_text("RESET", 53.4, 76.45, 1.0)
    silk_text("IN1", 27.2, 67.19, 0.8, rot=90)
    silk_text("PWR", 39.6, 67.19, 0.9)
    silk_text("IN2", 44.4, 46.56, 0.9)

    out = os.path.join(HERE, "thread-2relay-2input.kicad_pcb")
    board.Save(out)
    # Ticket-05 stackup: pcbnew.BOARD() applies KiCad's implicit
    # default stackup and Save writes no (stackup ...) section, so
    # the saved board carried no explicit copper weight (implicit
    # 1 oz default) while every thermal/creepage calculation in the
    # README assumes the 2 oz / 1.6 mm FR-4 design basis. Insert the
    # explicit stackup (F.Cu/B.Cu 0.07 mm = 2 oz, FR-4 core 1.46 mm;
    # copper+core = the 1.6 mm general thickness) into the setup so
    # the board file itself records the fab stackup. Fails loudly if
    # KiCad ever starts emitting a stackup section of its own.
    txt = open(out).read()
    if "(stackup" in txt:
        raise SystemExit("board already has a stackup section; "
                         "reconcile the ticket-05 insertion")
    stackup = (
        '(stackup\n'
        '\t\t\t(layer "F.SilkS" (type "Top Silk Screen"))\n'
        '\t\t\t(layer "F.Mask" (type "Top Solder Mask") (thickness 0.01))\n'
        '\t\t\t(layer "F.Cu" (type "copper") (thickness 0.07))\n'
        '\t\t\t(layer "dielectric 1" (type "core") (thickness 1.46) (material "FR4") (epoxy_fraction 0.5))\n'
        '\t\t\t(layer "B.Cu" (type "copper") (thickness 0.07))\n'
        '\t\t\t(layer "B.Mask" (type "Bottom Solder Mask") (thickness 0.01))\n'
        '\t\t\t(layer "B.SilkS" (type "Bottom Silk Screen"))\n'
        '\t\t)\n'
        '\t\t')
    if "(pcbplotparams" not in txt:
        raise SystemExit("pcbplotparams anchor not found for stackup insertion")
    txt = txt.replace("(pcbplotparams", stackup + "(pcbplotparams", 1)
    open(out, "w").write(txt)
    print(f"saved {out}")


if __name__ == "__main__":
    main()
