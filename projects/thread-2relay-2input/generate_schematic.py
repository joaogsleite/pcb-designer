#!/usr/bin/env python3
"""Generate thread-2relay-2input.kicad_sch (tickets 02-04).

Run with the system python3:  python3 generate_schematic.py
(Uses only the stdlib; official KiCad symbol definitions are extracted from
the installed KiCad share dir at generation time.)

Design: single sheet, label-wired (short stubs + local labels per pin).
Symbols with an official KiCad definition (R, C, L, LED, D, D_Schottky,
D_Zener, SW_Push, Screw_Terminal_01x02/03, PWR_FLAG) are extracted verbatim
from the installed libraries. Custom project symbols are defined here only
where no suitable official symbol exists (TPS55340PWPR, TPS54331DR,
LTC4412HVIS6, PRTR5V0U2X, USB4085-GF-A 16P, SRD-05VDC-SL-C, MSD1260-223MLD,
IRF4905PBF / IRLML6244TRPBF whose official symbols' legacy pin numbering
does not match the official footprints' pad numbering (TO-220 fp:
G=1,D=2,S=3; SOT-23 fp: G=1,S=2,D=3), SMAJ24A, test points, and from
ticket 04: MEJ2S0505SC, LM393N, CD74HC4053, K817P8, BAT54LT1G, the
VOLT/DRY jumper header). The
ESP32-H2-WROOM-02C symbol is Espressif's official definition, vendored in
thread_lib/Espressif.kicad_sym (extracted from
github.com/espressif/kicad-libraries). Pin numbers in custom symbols match
the footprints used on the board. See README.md for the full netlist
rationale and power budget.
"""
import copy
import glob
import os
import sys
import uuid

NS = uuid.uuid5(uuid.NAMESPACE_URL, "thread-2relay-2input")
ROOT_UUID = str(uuid.uuid5(NS, "sheet-root"))
PROJ = "thread-2relay-2input"
LOCAL_LIB = "thread-2relay-2input"   # project-local .pretty / .kicad_sym name


def uid(key):
    return str(uuid.uuid5(NS, key))


# ---------------------------------------------------------------- S-expr ---
def tokenize(text):
    toks, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if c in " \t\r\n":
            i += 1
        elif c == "(":
            toks.append("(")
            i += 1
        elif c == ")":
            toks.append(")")
            i += 1
        elif c == '"':
            j = i + 1
            buf = []
            while j < n:
                if text[j] == "\\" and j + 1 < n:
                    buf.append(text[j])
                    buf.append(text[j + 1])
                    j += 2
                elif text[j] == '"':
                    break
                else:
                    buf.append(text[j])
                    j += 1
            toks.append(("str", "".join(buf)))
            i = j + 1
        else:
            j = i
            while j < n and text[j] not in " \t\r\n()\"":
                j += 1
            toks.append(("atom", text[i:j]))
            i = j
    return toks


def parse(text):
    toks = tokenize(text)
    pos = [0]

    def parse_one():
        t = toks[pos[0]]
        pos[0] += 1
        if t == "(":
            out = []
            while toks[pos[0]] != ")":
                out.append(parse_one())
            pos[0] += 1
            return out
        return t

    return parse_one()


def ser(node):
    """Serialize an S-expr tree (lists; ('str',s)/('atom',s) leaves)."""
    if isinstance(node, tuple):
        kind, val = node
        if kind == "str":
            return '"' + val.replace('"', '\\"') + '"'
        return val
    return "(" + " ".join(ser(x) for x in node) + ")"


def A(s):
    return ("atom", str(s))


def S(s):
    return ("str", str(s))


def find_child(node, head):
    for ch in node:
        if isinstance(ch, list) and ch and ch[0] == A(head):
            return ch
    return None


def symbol_pins(node):
    """[(number, name, type, x, y, rot)] for every pin in a symbol node."""
    out = []

    def walk(n):
        if isinstance(n, list):
            if n and n[0] == A("pin"):
                at = find_child(n, "at")
                nm = find_child(n, "name")
                nu = find_child(n, "number")
                out.append((nu[1][1], nm[1][1], n[1][1],
                            float(at[1][1]), float(at[2][1]), float(at[3][1])))
            for ch in n:
                walk(ch)

    walk(node)
    return out


def find_symbol_root(libpath, name):
    with open(libpath) as f:
        root = parse(f.read())
    for ch in root:
        if isinstance(ch, list) and len(ch) > 1 and ch[0] == A("symbol") \
                and ch[1] == S(name):
            return ch
    raise SystemExit(f"symbol {name} not found in {libpath}")


def share_dirs():
    cands = []
    env = os.environ.get("KICAD_SHARE")
    if env:
        cands.append(env)
    interp = sys.executable
    marker = "/Contents/Frameworks/"
    if marker in interp:
        cands.append(os.path.join(interp.split(marker)[0],
                                  "Contents", "SharedSupport"))
    cands += ["/Applications/KiCad/KiCad.app/Contents/SharedSupport",
              "/usr/share/kicad", "/usr/local/share/kicad"]
    for d in cands:
        if os.path.isdir(os.path.join(d, "symbols")):
            return d
    for pat in ("/Volumes/*/KiCad/KiCad.app/Contents/SharedSupport",):
        hits = glob.glob(pat)
        if hits:
            return hits[0]
    raise SystemExit("KiCad share dir not found (symbols)")


SHARE = share_dirs()
LOCAL_DIR = os.path.dirname(os.path.abspath(__file__))


def official_symbol(libfile, name, lib_id):
    path = os.path.join(SHARE, "symbols", libfile)
    node = copy.deepcopy(find_symbol_root(path, name))
    node[1] = S(lib_id)
    return node


def espressif_symbol(name):
    path = os.path.join(LOCAL_DIR, "thread_lib", "Espressif.kicad_sym")
    node = copy.deepcopy(find_symbol_root(path, name))
    node[1] = S(f"Espressif:{name}")
    return node


# ------------------------------------------------------- custom symbols ----
def pin_node(num, name, ptype, x, y, rot):
    return [A("pin"), A(ptype), A("line"),
            [A("at"), A(f"{x:.2f}"), A(f"{y:.2f}"), A(int(rot))],
            [A("length"), A("2.54")],
            [A("name"), S(name),
             [A("effects"), [A("font"), [A("size"), A("1.27"), A("1.27")]]]],
            [A("number"), S(num),
             [A("effects"), [A("font"), [A("size"), A("1.27"), A("1.27")]]]]]


def custom_symbol(lib_id, ref_prefix, pins, body, desc=""):
    """pins: [(num,name,type,x,y,rot)] symbol coords (y up).
    body: (x1,y1,x2,y2) rectangle in symbol coords."""
    short = lib_id.split(":", 1)[1]
    x1, y1, x2, y2 = body

    def prop(name, val, px, py, hide=False):
        eff = [A("effects"), [A("font"), [A("size"), A("1.27"), A("1.27")]]]
        if hide:
            eff.append([A("hide"), A("yes")])
        return [A("property"), S(name), S(val),
                [A("at"), A(f"{px:.2f}"), A(f"{py:.2f}"), A("0")],
                eff]

    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    top = [A("symbol"), S(lib_id),
           [A("pin_names"), [A("offset"), A("1.016")]],
           [A("exclude_from_sim"), A("no")],
           [A("in_bom"), A("yes")],
           [A("on_board"), A("yes")],
           [A("in_pos_files"), A("yes")],
           [A("duplicate_pin_numbers_are_jumpers"), A("no")],
           prop("Reference", ref_prefix, cx, y2 + 1.27),
           prop("Value", short, cx, y1 - 1.27),
           prop("Footprint", "", cx, cy, hide=True),
           prop("Datasheet", "", cx, cy, hide=True),
           prop("Description", desc, cx, cy, hide=True),
           [A("symbol"), S(short + "_0_1"),
            [A("rectangle"),
             [A("start"), A(f"{x1:.2f}"), A(f"{y1:.2f}")],
             [A("end"), A(f"{x2:.2f}"), A(f"{y2:.2f}")],
             [A("stroke"), [A("width"), A("0.254")], [A("type"), A("default")]],
             [A("fill"), [A("type"), A("background")]]]],
           [A("symbol"), S(short + "_1_1")] +
           [pin_node(*p) for p in pins]]
    return top


def col_pins(left, right):
    """Two-column pin layout. left/right: [(num,name,type)] top-to-bottom
    in schematic view (symbol y down the page = decreasing symbol y)."""
    pins = []
    pitch = 2.54
    n = max(len(left), len(right))

    def ys(count):
        h = (count - 1) * pitch / 2
        return [h - i * pitch for i in range(count)]

    for (num, nm, tp), y in zip(left, ys(len(left))):
        pins.append((num, nm, tp, -7.62, y, 0))
    for (num, nm, tp), y in zip(right, ys(len(right))):
        pins.append((num, nm, tp, 7.62, y, 180))
    h = (n - 1) * pitch / 2 + 2.54
    return pins, (-10.16, -h, 10.16, h)


def sym_tps55340():
    pins, body = col_pins(
        [("1", "SW", "power_out"), ("2", "SW", "passive"),
         ("3", "VIN", "power_in"), ("4", "EN", "input"),
         ("5", "SS", "input"), ("6", "SYNC", "input"),
         ("7", "AGND", "power_in")],
        [("8", "COMP", "output"), ("9", "FB", "input"),
         ("10", "FREQ", "input"), ("11", "NC", "passive"),
         ("12", "PGND", "power_in"), ("13", "PGND", "power_in"),
         ("14", "PGND", "power_in"), ("15", "EP", "power_in")])
    by = (body[0], body[1] - 1.27, body[2], body[3])
    return custom_symbol("thread-2relay-2input:TPS55340PWP", "U",
                         pins, by, "TI TPS55340 SEPIC/buck-boost, HTSSOP-14")


def sym_tps54331():
    pins, body = col_pins(
        [("1", "BOOT", "passive"), ("2", "VIN", "power_in"),
         ("3", "EN", "input"), ("4", "SS", "input")],
        [("8", "PH", "power_out"), ("7", "GND", "power_in"),
         ("6", "COMP", "output"), ("5", "VSENSE", "input")])
    return custom_symbol("thread-2relay-2input:TPS54331DR", "U",
                         pins, body, "TI TPS54331 3A buck, SOIC-8")


def sym_ltc4412():
    pins, body = col_pins(
        [("1", "VIN", "power_in"), ("2", "GND", "power_in"),
         ("3", "CTL", "input")],
        [("6", "SENSE", "power_in"), ("5", "GATE", "output"),
         ("4", "STAT", "passive")])
    return custom_symbol("thread-2relay-2input:LTC4412HVIS6", "U",
                         pins, body, "ADI LTC4412HV PowerPath controller "
                         "(TSOT-23-6), primary=VIN auxiliary=SENSE")


def sym_prtr():
    pins, body = col_pins(
        [("2", "IO1/D+", "bidirectional"), ("1", "GND", "power_in")],
        [("3", "IO2/D-", "bidirectional"), ("4", "VCC", "power_in")])
    return custom_symbol("thread-2relay-2input:PRTR5V0U2X", "U",
                         pins, body, "Nexperia PRTR5V0U2X ESD array (SOT143B)")


def sym_usb4085():
    pins, body = col_pins(
        [("A1", "GND", "power_in"), ("A4", "VBUS", "power_in"),
         ("A5", "CC1", "bidirectional"), ("A6", "D+", "bidirectional"),
         ("A7", "D-", "bidirectional"), ("A8", "SBU1", "passive"),
         ("A9", "VBUS", "power_in"), ("A12", "GND", "power_in")],
        [("B12", "GND", "power_in"), ("B9", "VBUS", "power_in"),
         ("B8", "SBU2", "passive"), ("B7", "D+", "bidirectional"),
         ("B6", "D-", "bidirectional"), ("B5", "CC2", "bidirectional"),
         ("B4", "VBUS", "power_in"), ("B1", "GND", "power_in")])
    pins = pins + [("SH", "SH", "passive", 0, body[1] - 2.54, 270)]
    body = (body[0], body[1] - 5.08, body[2], body[3])
    return custom_symbol("thread-2relay-2input:USB_C_Receptacle_GCT_USB4085",
                         "J", pins, body,
                         "GCT USB4085-GF-A USB-C receptacle (USB 2.0, 16P)")


def sym_srd():
    pins, body = col_pins(
        [("5", "COIL_B", "passive"), ("1", "COM", "passive"),
         ("2", "COIL_A", "passive")],
        [("4", "NO", "passive"), ("3", "NC", "passive")])
    return custom_symbol("thread-2relay-2input:SRD-05VDC-SL-C", "K",
                         pins, body,
                         "Songle SRD-05VDC-SL-C SPDT relay; "
                         "1=COM 2=COIL 3=NC 4=NO 5=COIL")


def sym_msd1260():
    pins, body = col_pins(
        [("1", "L1dot", "passive"), ("3", "L1", "passive")],
        [("2", "L2dot", "passive"), ("4", "L2", "passive")])
    return custom_symbol("thread-2relay-2input:MSD1260-223MLD", "L",
                         pins, body,
                         "Coilcraft MSD1260-223MLD coupled inductor 22uH; "
                         "windings {1,3} {2,4}, dots 1&2")


def sym_irf4905():
    pins = [("1", "G", "input", -7.62, 0, 0),
            ("2", "D", "passive", 0, 5.08, 90),
            ("3", "S", "passive", 7.62, 0, 180)]
    return custom_symbol("thread-2relay-2input:IRF4905PBF", "Q", pins,
                         (-7.62, -3.81, 7.62, 5.08),
                         "Infineon IRF4905PBF P-MOSFET TO-220; "
                         "1=G 2=D 3=S (matches TO-220 footprint)")


def sym_irlml6244():
    pins = [("1", "G", "input", -7.62, 0, 0),
            ("3", "D", "passive", 7.62, 0, 180),
            ("2", "S", "passive", 0, -3.81, 270)]
    return custom_symbol("thread-2relay-2input:IRLML6244TRPBF", "Q", pins,
                         (-7.62, -3.81, 7.62, 3.81),
                         "Infineon IRLML6244TRPBF N-MOSFET SOT-23; "
                         "1=G 2=S 3=D (matches SOT-23 footprint)")


def sym_smaj24a():
    pins = [("1", "K", "passive", -3.81, 0, 0),
            ("2", "A", "passive", 3.81, 0, 180)]
    return custom_symbol("thread-2relay-2input:SMAJ24A", "D", pins,
                         (-2.54, -1.905, 2.54, 1.905),
                         "Littelfuse SMAJ24A TVS 24V 400W DO-214AC; "
                         "1=K 2=A (matches D_SMA footprint)")


def sym_testpoint():
    pins = [("1", "TP", "passive", 0, -3.81, 270)]
    return custom_symbol("thread-2relay-2input:Test_Point", "TP", pins,
                         (-2.54, -2.54, 2.54, 2.54),
                         "UART0 test pad (unpopulated)")


def sym_mej2():
    pins, body = col_pins(
        [("1", "+Vin", "power_in"), ("2", "-Vin", "power_in")],
        [("7", "+Vout", "power_out"), ("5", "-Vout", "power_out")])
    return custom_symbol("thread-2relay-2input:MEJ2S0505SC", "U",
                         pins, body, "Murata MEJ2S0505SC isolated DC-DC "
                         "5V/400mA SIP; 1=+Vin 2=-Vin 5=-Vout 7=+Vout")


def sym_lm393():
    pins, body = col_pins(
        [("1", "OUT1", "output"), ("2", "IN1-", "input"),
         ("3", "IN1+", "input"), ("4", "GND", "power_in")],
        [("8", "VCC", "power_in"), ("7", "OUT2", "output"),
         ("6", "IN2-", "input"), ("5", "IN2+", "input")])
    return custom_symbol("thread-2relay-2input:LM393N", "U",
                         pins, body, "TI LM393N dual comparator PDIP-8; "
                         "1=OUT1 2=IN1- 3=IN1+ 4=GND 5=IN2+ 6=IN2- "
                         "7=OUT2 8=VCC")


def sym_hc4053():
    pins, body = col_pins(
        [("1", "B1", "passive"), ("2", "B0", "passive"),
         ("3", "C1", "passive"), ("4", "COMC", "passive"),
         ("5", "C0", "passive"), ("6", "!E", "input"),
         ("7", "VEE", "power_in"), ("8", "GND", "power_in")],
        [("16", "VCC", "power_in"), ("15", "COMB", "passive"),
         ("14", "COMA", "passive"), ("13", "A1", "passive"),
         ("12", "A0", "passive"), ("11", "S0", "input"),
         ("10", "S1", "input"), ("9", "S2", "input")])
    return custom_symbol("thread-2relay-2input:CD74HC4053", "U",
                         pins, body, "TI CD74HC4053 triple SPDT analog "
                         "mux SOIC-16; Sn=L selects Yn0, Sn=H Yn1 "
                         "(TI Table 7-3)")


def sym_k817():
    pins, body = col_pins(
        [("1", "ANODE", "passive"), ("2", "CATHODE", "passive")],
        [("4", "COLLECTOR", "passive"), ("3", "EMITTER", "passive")])
    return custom_symbol("thread-2relay-2input:K817P8", "U",
                         pins, body, "Vishay K817P8 phototransistor "
                         "optocoupler DIP-4; 1=A 2=K 3=E 4=C, "
                         "CTR bin 8 (130-260% @ IF=5mA)")


def sym_bat54():
    pins = [("1", "A", "passive", -3.81, 0, 0),
            ("3", "K", "passive", 3.81, 0, 180),
            ("2", "NC", "passive", 0, -3.81, 270)]
    return custom_symbol("thread-2relay-2input:BAT54LT1G", "D",
                         pins, (-2.54, -2.54, 2.54, 2.54),
                         "onsemi BAT54LT1G Schottky SOT-23; "
                         "1=A 2=NC 3=K (matches SOT-23 footprint)")


def sym_jumper():
    pins, body = col_pins(
        [("1", "FV", "power_in")],
        [("2", "JMP", "passive")])
    return custom_symbol("thread-2relay-2input:Jumper_1x02", "JP",
                         pins, body, "VOLT/DRY mode jumper header 1x02 "
                         "2.54mm (Samtec TSW-102-07-G-S); fitted=DRY")


CUSTOM = {
    "thread-2relay-2input:TPS55340PWP": sym_tps55340,
    "thread-2relay-2input:TPS54331DR": sym_tps54331,
    "thread-2relay-2input:LTC4412HVIS6": sym_ltc4412,
    "thread-2relay-2input:PRTR5V0U2X": sym_prtr,
    "thread-2relay-2input:USB_C_Receptacle_GCT_USB4085": sym_usb4085,
    "thread-2relay-2input:SRD-05VDC-SL-C": sym_srd,
    "thread-2relay-2input:MSD1260-223MLD": sym_msd1260,
    "thread-2relay-2input:IRF4905PBF": sym_irf4905,
    "thread-2relay-2input:IRLML6244TRPBF": sym_irlml6244,
    "thread-2relay-2input:SMAJ24A": sym_smaj24a,
    "thread-2relay-2input:Test_Point": sym_testpoint,
    "thread-2relay-2input:MEJ2S0505SC": sym_mej2,
    "thread-2relay-2input:LM393N": sym_lm393,
    "thread-2relay-2input:CD74HC4053": sym_hc4053,
    "thread-2relay-2input:K817P8": sym_k817,
    "thread-2relay-2input:BAT54LT1G": sym_bat54,
    "thread-2relay-2input:Jumper_1x02": sym_jumper,
}

OFFICIAL = {
    "Device:R": ("Device.kicad_sym", "R"),
    "Device:C": ("Device.kicad_sym", "C"),
    "Device:L": ("Device.kicad_sym", "L"),
    "Device:LED": ("Device.kicad_sym", "LED"),
    "Device:D": ("Device.kicad_sym", "D"),
    "Device:D_Schottky": ("Device.kicad_sym", "D_Schottky"),
    "Device:D_Zener": ("Device.kicad_sym", "D_Zener"),
    "Switch:SW_Push": ("Switch.kicad_sym", "SW_Push"),
    "Connector:Screw_Terminal_01x02": ("Connector.kicad_sym",
                                      "Screw_Terminal_01x02"),
    "Connector:Screw_Terminal_01x03": ("Connector.kicad_sym",
                                      "Screw_Terminal_01x03"),
    "power:PWR_FLAG": ("power.kicad_sym", "PWR_FLAG"),
}


def lib_symbol(lib_id):
    if lib_id in CUSTOM:
        return CUSTOM[lib_id]()
    if lib_id.startswith("Espressif:"):
        return espressif_symbol(lib_id.split(":", 1)[1])
    libfile, name = OFFICIAL[lib_id]
    return official_symbol(libfile, name, lib_id)


# ------------------------------------------------------------- components ---
R1206 = "Resistor_SMD:R_1206_3216Metric_Pad1.30x1.75mm_HandSolder"
R_AXIAL_0207 = "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal"
C0805 = "Capacitor_SMD:C_0805_2012Metric_Pad1.18x1.45mm_HandSolder"
C1206 = "Capacitor_SMD:C_1206_3216Metric_Pad1.33x1.80mm_HandSolder"
LCL = LOCAL_LIB  # project-local library name

# ref, lib_id, value, footprint, pos(x,y), {pin: net|NC}, datasheet, lcsc
# (lcsc = verified LCSC/JLCPCB C-number, "" = no verified LCSC listing; see README §7.1)
COMP = [
    ("J1", "Connector:Screw_Terminal_01x02", "MKDS 2,5/2-5,08",
     f"{LCL}:TerminalBlock_Phoenix_MKDS25_2P_1x02_P5.08mm_Horizontal",
     (40, 70), {"1": "VIN_RAW", "2": "GND"}, "", "C6651914"),
    ("J2", "thread-2relay-2input:USB_C_Receptacle_GCT_USB4085",
     "USB4085-GF-A", f"{LCL}:USB_C_Receptacle_GCT_USB4085", (55, 22),
     {"A1": "GND", "A4": "USB_VBUS", "A5": "CC1", "A6": "USB_DP",
      "A7": "USB_DM", "A8": "NC", "A9": "USB_VBUS", "A12": "GND",
      "B1": "GND", "B4": "USB_VBUS", "B5": "CC2", "B6": "USB_DM",
      "B7": "USB_DP", "B8": "NC", "B9": "USB_VBUS", "B12": "GND",
      "SH": "GND"}, "https://gct.co/Files/Drawings/USB4085.pdf", "C7095263"),
    ("J3", "Connector:Screw_Terminal_01x03", "MKDS 2,5/3-5,08",
     f"{LCL}:TerminalBlock_Phoenix_MKDS25_3P_1x03_P5.08mm_Horizontal",
     (345, 200), {"1": "K1_COM", "2": "K1_NO", "3": "K1_NC"}, "", "C6366039"),
    ("J4", "Connector:Screw_Terminal_01x03", "MKDS 2,5/3-5,08",
     f"{LCL}:TerminalBlock_Phoenix_MKDS25_3P_1x03_P5.08mm_Horizontal",
     (345, 262), {"1": "K2_COM", "2": "K2_NO", "3": "K2_NC"}, "", "C6366039"),
    ("U1", "thread-2relay-2input:LTC4412HVIS6", "LTC4412HVIS6#TRPBF",
     "Package_TO_SOT_SMD:TSOT-23-6", (55, 125),
     {"1": "VIN_P", "2": "GND", "3": "GND", "4": "STAT_N",
      "5": "LTC_GATE", "6": "VBUS_IN"},
     "https://www.analog.com/media/en/technical-documentation/data-sheets/ltc4412hvf.pdf", "C462626"),
    ("U2", "thread-2relay-2input:TPS55340PWP", "TPS55340PWPR",
     "Package_SO:Texas_HTSSOP-14-1EP_4.4x5mm_P0.65mm_EP3.4x5mm_Mask3.155x3.255mm",
     (170, 75),
     {"1": "SEPIC_SW", "2": "SEPIC_SW", "3": "VBUS_IN", "4": "VBUS_IN",
      "5": "SS5", "6": "GND", "7": "GND", "8": "COMP5", "9": "FB5",
      "10": "FREQ5", "11": "GND", "12": "GND", "13": "GND", "14": "GND",
      "15": "GND"},
     "https://www.ti.com/lit/ds/symlink/tps55340.pdf", "C43862"),
    ("U3", "thread-2relay-2input:TPS54331DR", "TPS54331DR",
     "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", (170, 180),
     {"1": "TPS_BOOT", "2": "+5V", "3": "TPS_EN", "4": "TPS_SS",
      "5": "TPS_FB", "6": "TPS_COMP", "7": "GND", "8": "TPS_PH"},
     "https://www.ti.com/lit/ds/symlink/tps54331.pdf", "C9865"),
    ("U4", "Espressif:ESP32-H2-WROOM-02C", "ESP32-H2-WROOM-02C",
     f"{LCL}:ESP32-H2-WROOM-02C", (300, 90),
     {"1": "+3V3", "2": "MOD_EN", "3": "NC", "4": "NC", "5": "GPIO10",
      "6": "GPIO11", "7": "NC", "8": "MOD_BOOT", "9": "GND", "10": "GPIO12",
      "11": "NC", "12": "NC", "13": "GND", "14": "+3V3", "15": "GPIO22",
      "16": "NC", "17": "NC", "18": "NC", "19": "NC", "20": "GPIO25",
      "21": "UART_RX", "22": "UART_TX", "23": "USB_DM", "24": "USB_DP",
      "25": "NC", "26": "NC", "27": "NC", "28": "NC", "29": "GND"},
     "https://www.espressif.com/sites/default/files/documentation/esp32-h2-wroom-02c_datasheet_en.pdf", ""),
    ("U5", "thread-2relay-2input:PRTR5V0U2X", "PRTR5V0U2X,215",
     "Package_TO_SOT_SMD:SOT-143_Handsoldering", (95, 22),
     {"1": "GND", "2": "USB_DP", "3": "USB_DM", "4": "USB_VBUS"},
     "https://assets.nexperia.com/documents/data-sheet/PRTR5V0U2X.pdf", "C12333"),
    ("Q1", "thread-2relay-2input:IRF4905PBF", "IRF4905PBF",
     "Package_TO_SOT_THT:TO-220-3_Vertical", (60, 92),
     {"1": "RP_G", "2": "VIN_P", "3": "VIN_RAW"}, "", "C2564"),
    ("Q2", "thread-2relay-2input:IRF4905PBF", "IRF4905PBF",
     "Package_TO_SOT_THT:TO-220-3_Vertical", (95, 125),
     {"1": "LTC_GATE", "2": "VIN_P", "3": "VBUS_IN"}, "", "C2564"),
    ("Q3", "thread-2relay-2input:IRF4905PBF", "IRF4905PBF",
     "Package_TO_SOT_THT:TO-220-3_Vertical", (95, 100),
     {"1": "STAT_N", "2": "USB_VBUS", "3": "VBUS_IN"}, "", "C2564"),
    ("Q4", "thread-2relay-2input:IRLML6244TRPBF", "IRLML6244TRPBF",
     "Package_TO_SOT_SMD:SOT-23", (265, 185),
     {"1": "STAT_N", "2": "DRV1_G", "3": "GPIO10"}, "", "C143946"),
    ("Q5", "thread-2relay-2input:IRLML6244TRPBF", "IRLML6244TRPBF",
     "Package_TO_SOT_SMD:SOT-23", (265, 210),
     {"1": "DRV1_G2", "2": "GND", "3": "COIL1_B"}, "", "C143946"),
    ("Q6", "thread-2relay-2input:IRLML6244TRPBF", "IRLML6244TRPBF",
     "Package_TO_SOT_SMD:SOT-23", (265, 240),
     {"1": "STAT_N", "2": "DRV2_G", "3": "GPIO11"}, "", "C143946"),
    ("Q7", "thread-2relay-2input:IRLML6244TRPBF", "IRLML6244TRPBF",
     "Package_TO_SOT_SMD:SOT-23", (265, 265),
     {"1": "DRV2_G2", "2": "GND", "3": "COIL2_B"}, "", "C143946"),
    ("D1", "thread-2relay-2input:SMAJ24A", "SMAJ24A",
     "Diode_SMD:D_SMA", (65, 70), {"1": "VIN_RAW", "2": "GND"},
     "https://www.littelfuse.com/products/esd-and-surge-protection/tvs-diodes/smaj", "C148222"),
    ("D2", "Device:D_Zener", "BZX55C12",
     "Diode_THT:D_DO-35_SOD27_P5.08mm_Vertical_CathodeUp", (85, 92),
     {"1": "VIN_RAW", "2": "RP_G"}, "", "C917498"),
    ("D3", "Device:D_Zener", "BZX55C5V1",
     "Diode_THT:D_DO-35_SOD27_P5.08mm_Vertical_CathodeUp", (125, 140),
     {"1": "STAT_N", "2": "GND"}, "", "C917468"),
    ("D4", "Device:D_Schottky", "B340B", "Diode_SMD:D_SMB", (235, 75),
     {"1": "+5V", "2": "SEPIC_CP"}, "", "C85099"),
    ("D5", "Device:D_Schottky", "B340A-13-F", "Diode_SMD:D_SMA", (200, 195),
     {"1": "TPS_PH", "2": "GND"}, "", "C85098"),
    ("D6", "Device:D", "1N4007-E3/54",
     "Diode_THT:D_DO-201AD_P5.08mm_Vertical_CathodeUp", (320, 225),
     {"1": "+5V", "2": "COIL1_B"}, "", "C84643"),
    ("D7", "Device:LED", "LTL-1CHE", "LED_THT:LED_D3.0mm", (295, 245),
     {"1": "COIL1_B", "2": "LED1_A"}, "", "C6290982"),
    ("D8", "Device:LED", "LTL-1CHG", "LED_THT:LED_D3.0mm", (255, 140),
     {"1": "GND", "2": "LED2_A"}, "", "C913113"),
    ("D9", "Device:D", "1N4007-E3/54",
     "Diode_THT:D_DO-201AD_P5.08mm_Vertical_CathodeUp", (320, 270),
     {"1": "+5V", "2": "COIL2_B"}, "", "C84643"),
    ("D10", "Device:LED", "LTL-1CHE", "LED_THT:LED_D3.0mm", (295, 272),
     {"1": "COIL2_B", "2": "LED2R_A"}, "", "C6290982"),
    ("K1", "thread-2relay-2input:SRD-05VDC-SL-C", "SRD-05VDC-SL-C",
     "Relay_THT:Relay_SPDT_SANYOU_SRD_Series_Form_C", (315, 200),
     {"1": "K1_COM", "2": "COIL1_B", "3": "K1_NC", "4": "K1_NO",
      "5": "+5V"}, "", "C35449"),
    ("K2", "thread-2relay-2input:SRD-05VDC-SL-C", "SRD-05VDC-SL-C",
     "Relay_THT:Relay_SPDT_SANYOU_SRD_Series_Form_C", (315, 262),
     {"1": "K2_COM", "2": "COIL2_B", "3": "K2_NC", "4": "K2_NO",
      "5": "+5V"}, "", "C35449"),
    ("L1", "thread-2relay-2input:MSD1260-223MLD", "MSD1260-223MLD",
     f"{LCL}:L_Coilcraft_MSD1260-223MLD", (210, 75),
     {"1": "SEPIC_SW", "2": "SEPIC_CP", "3": "VBUS_IN", "4": "GND"}, "", ""),
    ("L2", "Device:L", "CDRH103-6R8", "Inductor_SMD:L_10.4x10.4_H4.8",
     (200, 180), {"1": "TPS_PH", "2": "+3V3"}, "", "C167253"),
    ("SW1", "Switch:SW_Push", "B3F-1000",
     "Button_Switch_THT:SW_TH_Tactile_Omron_B3F-100x", (255, 55),
     {"1": "MOD_EN", "2": "GND"}, "", "C93157"),
    ("SW2", "Switch:SW_Push", "B3F-1000",
     "Button_Switch_THT:SW_TH_Tactile_Omron_B3F-100x", (255, 80),
     {"1": "MOD_BOOT", "2": "GND"}, "", "C93157"),
    ("TP1", "thread-2relay-2input:Test_Point", "UART0_RX",
     "TestPoint:TestPoint_Pad_D2.0mm", (310, 175), {"1": "UART_RX"}, "", ""),
    ("TP2", "thread-2relay-2input:Test_Point", "UART0_TX",
     "TestPoint:TestPoint_Pad_D2.0mm", (330, 175), {"1": "UART_TX"}, "", ""),
    ("TP3", "thread-2relay-2input:Test_Point", "GND",
     "TestPoint:TestPoint_Pad_D2.0mm", (350, 175), {"1": "GND"}, "", ""),
    ("R1", "Device:R", "100k", R1206, (85, 110),
     {"1": "GND", "2": "RP_G"}, "", "C137393"),
    ("R2", "Device:R", "1M", R1206, (125, 105),
     {"1": "VBUS_IN", "2": "STAT_N"}, "", "C108083"),
    ("R3", "Device:R", "30.9k", R1206, (205, 115),
     {"1": "+5V", "2": "FB5"}, "", "C488793"),
    ("R4", "Device:R", "10k", R1206, (205, 130),
     {"1": "FB5", "2": "GND"}, "", "C132649"),
    ("R5", "Device:R", "95.3k", R1206, (175, 120),
     {"1": "FREQ5", "2": "GND"}, "", "C274048"),
    ("R6", "Device:R", "2.2k", R1206, (190, 140),
     {"1": "COMP5", "2": "COMP5_RC"}, "", "C114933"),
    ("R7", "Device:R", "10k", R1206, (235, 165),
     {"1": "+3V3", "2": "TPS_FB"}, "", "C132649"),
    ("R8", "Device:R", "3.24k", R1206, (235, 180),
     {"1": "TPS_FB", "2": "GND"}, "", "C488775"),
    ("R9", "Device:R", "29.4k", R1206, (190, 215),
     {"1": "TPS_COMP", "2": "TPS_COMP_RC"}, "", "C274038"),
    ("R10", "Device:R", "133k", R1206, (145, 220),
     {"1": "+5V", "2": "TPS_EN"}, "", "C163386"),
    ("R11", "Device:R", "56.2k", R1206, (145, 235),
     {"1": "TPS_EN", "2": "GND"}, "", "C137252"),
    ("R12", "Device:R", "10k", R1206, (270, 40),
     {"1": "+3V3", "2": "MOD_EN"}, "", "C132649"),
    ("R13", "Device:R", "10k", R1206, (335, 55),
     {"1": "+3V3", "2": "GPIO25"}, "", "C132649"),
    ("R14", "Device:R", "100", R1206, (282, 212),
     {"1": "DRV1_G", "2": "DRV1_G2"}, "", "C137392"),
    ("R15", "Device:R", "10k", R1206, (282, 228),
     {"1": "DRV1_G2", "2": "GND"}, "", "C132649"),
    ("R16", "Device:R", "330", R1206, (310, 245),
     {"1": "+5V", "2": "LED1_A"}, "", "C114944"),
    ("R17", "Device:R", "470", R1206, (270, 140),
     {"1": "+3V3", "2": "LED2_A"}, "", "C114945"),
    ("R18", "Device:R", "5.1k", R1206, (115, 40),
     {"1": "CC1", "2": "GND"}, "", "C163372"),
    ("R19", "Device:R", "5.1k", R1206, (115, 55),
     {"1": "CC2", "2": "GND"}, "", "C163372"),
    ("R20", "Device:R", "100", R1206, (282, 247),
     {"1": "DRV2_G", "2": "DRV2_G2"}, "", "C137392"),
    ("R21", "Device:R", "10k", R1206, (282, 269),
     {"1": "DRV2_G2", "2": "GND"}, "", "C132649"),
    ("R22", "Device:R", "330", R1206, (310, 272),
     {"1": "+5V", "2": "LED2R_A"}, "", "C114944"),
    ("C1", "Device:C", "470uF",
     "Capacitor_THT:CP_Radial_D16.0mm_P7.50mm", (135, 65),
     {"1": "VBUS_IN", "2": "GND"}, "", "C1580977"),
    ("C2", "Device:C", "2.2uF", C1206, (210, 100),
     {"1": "SEPIC_SW", "2": "SEPIC_CP"}, "", "C50254"),
    ("C3", "Device:C", "10uF", C1206, (145, 60),
     {"1": "VBUS_IN", "2": "GND"}, "", "C77092"),
    ("C4", "Device:C", "100nF", C0805, (145, 75),
     {"1": "VBUS_IN", "2": "GND"}, "", "C77082"),
    ("C5", "Device:C", "22uF", C1206, (240, 60),
     {"1": "+5V", "2": "GND"}, "", "C77091"),
    ("C6", "Device:C", "22uF", C1206, (240, 75),
     {"1": "+5V", "2": "GND"}, "", "C77091"),
    ("C7", "Device:C", "100nF", C0805, (240, 90),
     {"1": "+5V", "2": "GND"}, "", "C77082"),
    ("C8", "Device:C", "47nF", C0805, (150, 100),
     {"1": "SS5", "2": "GND"}, "", "C97923"),
    ("C9", "Device:C", "100nF", C0805, (205, 140),
     {"1": "COMP5_RC", "2": "GND"}, "", "C77082"),
    ("C10", "Device:C", "100pF", C0805, (190, 155),
     {"1": "COMP5", "2": "GND"}, "", "C1790"),
    ("C11", "Device:C", "10uF", C1206, (140, 170),
     {"1": "+5V", "2": "GND"}, "", "C77092"),
    ("C12", "Device:C", "100nF", C0805, (140, 185),
     {"1": "+5V", "2": "GND"}, "", "C77082"),
    ("C13", "Device:C", "100nF", C0805, (180, 160),
     {"1": "TPS_BOOT", "2": "TPS_PH"}, "", "C77082"),
    ("C14", "Device:C", "47uF", C1206, (210, 160),
     {"1": "+3V3", "2": "GND"}, "", "C403725"),
    ("C15", "Device:C", "47uF", C1206, (210, 175),
     {"1": "+3V3", "2": "GND"}, "", "C403725"),
    ("C16", "Device:C", "100nF", C0805, (210, 190),
     {"1": "+3V3", "2": "GND"}, "", "C77082"),
    ("C17", "Device:C", "10nF", C0805, (155, 205),
     {"1": "TPS_SS", "2": "GND"}, "", "C1710"),
    ("C18", "Device:C", "1000pF", C0805, (205, 215),
     {"1": "TPS_COMP", "2": "TPS_COMP_RC"}, "", "C51210"),
    ("C19", "Device:C", "47pF", C0805, (190, 230),
     {"1": "TPS_COMP", "2": "GND"}, "", "C14857"),
    ("C20", "Device:C", "10uF", C1206, (270, 125),
     {"1": "+3V3", "2": "GND"}, "", "C77092"),
    ("C21", "Device:C", "100nF", C0805, (285, 125),
     {"1": "+3V3", "2": "GND"}, "", "C77082"),
    ("C22", "Device:C", "1uF", C0805, (270, 70),
     {"1": "MOD_EN", "2": "GND"}, "", "C77083"),
    ("C23", "Device:C", "10uF", C1206, (65, 42),
     {"1": "USB_VBUS", "2": "GND"}, "", "C77092"),
    ("C24", "Device:C", "100nF", C0805, (75, 145),
     {"1": "VIN_P", "2": "GND"}, "", "C77082"),
    # ---- ticket 04: Field Inputs (VOLT + DRY) --------------------------
    # Field rail "FV" (MEJ2 output +Vout) / "FCOM" (MEJ2 -Vout = Field
    # Common). Terminal nodes IN1/IN2, sense taps IN1_S/IN2_S (between
    # Rprot and the divider), divided senses IN1_DIV/IN2_DIV. HC4053 mux
    # commons CMPi_P (comparator +) / CMPi_M (comparator -): VOLT mode
    # (DRY_EN low, jumper removed) connects P=VREF_V, M=DIV; DRY mode
    # (DRY_EN high) connects P=S(raw tap), M=VREF_D. See README calcs.
    ("J5", "Connector:Screw_Terminal_01x03", "MKDS 2,5/3-5,08",
     f"{LCL}:TerminalBlock_Phoenix_MKDS25_3P_1x03_P5.08mm_Horizontal",
     (35, 190), {"1": "IN1", "2": "FCOM", "3": "IN2"}, "", "C6366039"),
    ("J6", "thread-2relay-2input:Jumper_1x02", "TSW-102-07-G-S",
     "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical", (60, 205),
     {"1": "FV", "2": "JMP_A"}, "", "C7402729"),
    ("U6", "thread-2relay-2input:MEJ2S0505SC", "MEJ2S0505SC",
     f"{LCL}:MEJ2S0505SC_SIP", (120, 190),
     {"1": "+5V", "2": "GND", "5": "FCOM", "7": "FV"},
     "https://www.murata-ps.com/products/power/mej2", ""),
    ("U7", "thread-2relay-2input:LM393N", "LM393N/NOPB",
     "Package_DIP:DIP-8_W7.62mm", (170, 205),
     {"1": "CMP1_OUT", "2": "CMP1_M", "3": "CMP1_P", "4": "FCOM",
      "5": "CMP2_P", "6": "CMP2_M", "7": "CMP2_OUT", "8": "FV"},
     "https://www.ti.com/lit/ds/symlink/lm393.pdf", "C2873040"),
    ("U8", "thread-2relay-2input:CD74HC4053", "CD74HC4053DR",
     "Package_SO:SOIC-16_3.9x9.9mm_P1.27mm", (170, 245),
     {"1": "FCOM", "2": "IN1_DIV", "3": "FCOM", "4": "FCOM",
      "5": "FCOM", "6": "FCOM", "7": "FCOM", "8": "FCOM",
      "9": "DRY_EN", "10": "DRY_EN", "11": "DRY_EN", "12": "VREF_V",
      "13": "IN1_S", "14": "CMP1_P", "15": "CMP1_M", "16": "FV"},
     "https://www.ti.com/lit/ds/symlink/cd74hc4053.pdf", ""),
    ("U9", "thread-2relay-2input:CD74HC4053", "CD74HC4053DR",
     "Package_SO:SOIC-16_3.9x9.9mm_P1.27mm", (250, 245),
     {"1": "FCOM", "2": "IN2_DIV", "3": "FCOM", "4": "FCOM",
      "5": "FCOM", "6": "FCOM", "7": "FCOM", "8": "FCOM",
      "9": "DRY_EN", "10": "DRY_EN", "11": "DRY_EN", "12": "VREF_V",
      "13": "IN2_S", "14": "CMP2_P", "15": "CMP2_M", "16": "FV"},
     "https://www.ti.com/lit/ds/symlink/cd74hc4053.pdf", ""),
    ("U10", "thread-2relay-2input:K817P8", "K817P8",
     "Package_DIP:DIP-4_W7.62mm", (305, 190),
     {"1": "OPT1_A", "2": "CMP1_OUT", "3": "GPIO12", "4": "+3V3"},
     "https://www.vishay.com/docs/83742/k817p.pdf", ""),
    ("U11", "thread-2relay-2input:K817P8", "K817P8",
     "Package_DIP:DIP-4_W7.62mm", (305, 220),
     {"1": "OPT2_A", "2": "CMP2_OUT", "3": "GPIO22", "4": "+3V3"},
     "https://www.vishay.com/docs/83742/k817p.pdf", ""),
    ("D11", "Device:D", "1N5819-E3/54",
     "Diode_THT:D_DO-201AD_P5.08mm_Vertical_CathodeUp", (80, 205),
     {"1": "JMP_A", "2": "DRY_EN"}, "", "C145202"),
    ("D12", "Device:D", "1N4148",
     "Diode_THT:D_DO-35_SOD27_P5.08mm_Vertical_CathodeUp", (35, 225),
     {"1": "DRY_EN", "2": "WET1"}, "", "C917479"),
    ("D13", "Device:D", "1N4148",
     "Diode_THT:D_DO-35_SOD27_P5.08mm_Vertical_CathodeUp", (35, 255),
     {"1": "DRY_EN", "2": "WET2"}, "", "C917479"),
    ("D14", "Device:D_Zener", "BZX55C6V2",
     "Diode_THT:D_DO-35_SOD27_P5.08mm_Vertical_CathodeUp", (100, 190),
     {"1": "FCOM", "2": "FV"}, "", "C3729061"),
    ("D15", "thread-2relay-2input:BAT54LT1G", "BAT54LT1G",
     "Package_TO_SOT_SMD:SOT-23", (110, 225),
     {"1": "IN1_S", "2": "NC", "3": "FV"}, "", "C94399"),
    ("D16", "thread-2relay-2input:BAT54LT1G", "BAT54LT1G",
     "Package_TO_SOT_SMD:SOT-23", (110, 240),
     {"1": "FCOM", "2": "NC", "3": "IN1_S"}, "", "C94399"),
    ("D17", "thread-2relay-2input:BAT54LT1G", "BAT54LT1G",
     "Package_TO_SOT_SMD:SOT-23", (110, 255),
     {"1": "IN2_S", "2": "NC", "3": "FV"}, "", "C94399"),
    ("D18", "thread-2relay-2input:BAT54LT1G", "BAT54LT1G",
     "Package_TO_SOT_SMD:SOT-23", (110, 270),
     {"1": "FCOM", "2": "NC", "3": "IN2_S"}, "", "C94399"),
    ("D19", "Device:LED", "LTL-1CHG", "LED_THT:LED_D3.0mm", (290, 205),
     {"1": "CMP1_OUT", "2": "LED1F_A"}, "", "C913113"),
    ("D20", "Device:LED", "LTL-1CHG", "LED_THT:LED_D3.0mm", (290, 235),
     {"1": "CMP2_OUT", "2": "LED2F_A"}, "", "C913113"),
    ("R23", "Device:R", "91k", R1206, (60, 225),
     {"1": "IN1", "2": "IN1_S"}, "", "C246059"),
    ("R24", "Device:R", "13k", R1206, (85, 225),
     {"1": "IN1_S", "2": "IN1_DIV"}, "", "C488643"),
    ("R25", "Device:R", "10k", R1206, (85, 240),
     {"1": "IN1_DIV", "2": "FCOM"}, "", "C132649"),
    ("R26", "Device:R", "91k", R1206, (60, 255),
     {"1": "IN2", "2": "IN2_S"}, "", "C246059"),
    ("R27", "Device:R", "13k", R1206, (85, 255),
     {"1": "IN2_S", "2": "IN2_DIV"}, "", "C488643"),
    ("R28", "Device:R", "10k", R1206, (85, 270),
     {"1": "IN2_DIV", "2": "FCOM"}, "", "C132649"),
    ("R29", "Device:R", "370", R_AXIAL_0207, (52, 235),
     {"1": "WET1", "2": "WET1M"}, "", ""),
    ("R30", "Device:R", "370", R_AXIAL_0207, (72, 235),
     {"1": "WET1M", "2": "IN1"}, "", ""),
    ("R31", "Device:R", "370", R_AXIAL_0207, (52, 265),
     {"1": "WET2", "2": "WET2M"}, "", ""),
    ("R32", "Device:R", "370", R_AXIAL_0207, (72, 265),
     {"1": "WET2M", "2": "IN2"}, "", ""),
    ("R33", "Device:R", "91", R_AXIAL_0207, (100, 212),
     {"1": "FV", "2": "FCOM"}, "", ""),
    ("R34", "Device:R", "47k", R1206, (125, 250),
     {"1": "FV", "2": "VREF_V"}, "", "C137270"),
    ("R35", "Device:R", "1.6k", R1206, (125, 262),
     {"1": "VREF_V", "2": "FCOM"}, "", "C246047"),
    ("R36", "Device:R", "47k", R1206, (150, 262),
     {"1": "FV", "2": "VREF_D"}, "", "C137270"),
    ("R37", "Device:R", "4.64k", R1206, (150, 274),
     {"1": "VREF_D", "2": "FCOM"}, "", "C488837"),
    ("R38", "Device:R", "1M", R1206, (200, 215),
     {"1": "CMP1_OUT", "2": "CMP1_P"}, "", "C108083"),
    ("R39", "Device:R", "1M", R1206, (200, 232),
     {"1": "CMP2_OUT", "2": "CMP2_P"}, "", "C108083"),
    ("R40", "Device:R", "1k", R1206, (270, 190),
     {"1": "FV", "2": "OPT1_A"}, "", "C131398"),
    ("R41", "Device:R", "1k", R1206, (270, 220),
     {"1": "FV", "2": "OPT2_A"}, "", "C131398"),
    ("R42", "Device:R", "1k", R1206, (270, 205),
     {"1": "FV", "2": "LED1F_A"}, "", "C131398"),
    ("R43", "Device:R", "1k", R1206, (270, 235),
     {"1": "FV", "2": "LED2F_A"}, "", "C131398"),
    ("R44", "Device:R", "10k", R1206, (325, 190),
     {"1": "GPIO12", "2": "GND"}, "", "C132649"),
    ("R45", "Device:R", "10k", R1206, (325, 220),
     {"1": "GPIO22", "2": "GND"}, "", "C132649"),
    ("R46", "Device:R", "1k", R1206, (95, 205),
     {"1": "DRY_EN", "2": "FCOM"}, "", "C131398"),
    ("C25", "Device:C", "100nF", C0805, (115, 215),
     {"1": "FV", "2": "FCOM"}, "", "C77082"),
    ("C26", "Device:C", "10uF", C1206, (115, 230),
     {"1": "FV", "2": "FCOM"}, "", "C77092"),
    ("C27", "Device:C", "100nF", C0805, (145, 215),
     {"1": "+5V", "2": "GND"}, "", "C77082"),
    ("C28", "Device:C", "100nF", C0805, (190, 260),
     {"1": "FV", "2": "FCOM"}, "", "C77082"),
    ("C29", "Device:C", "100nF", C0805, (205, 278),
     {"1": "FV", "2": "FCOM"}, "", "C77082"),
    ("C30", "Device:C", "100nF", C0805, (265, 278),
     {"1": "FV", "2": "FCOM"}, "", "C77082"),
]

PWR_FLAGS = [("+5V", (245, 45)), ("+3V3", (245, 150)), ("GND", (245, 165)),
             ("VBUS_IN", (125, 55)), ("VIN_P", (125, 125)),
             ("USB_VBUS", (110, 10))]

TEXTS = [
    ("POWER ENTRY + OR-ING (ticket 02)", 25, 30),
    ("SEPIC 5V BUS - TPS55340", 140, 30),
    ("3V3 BUCK - TPS54331", 140, 150),
    ("ESP32-H2 + USB", 250, 25),
    ("CHANNEL 1 (MAINS) + DRIVER", 250, 175),
    ("CHANNEL 2 (MAINS) + DRIVER", 250, 232),
    ("FIELD INPUTS VOLT/DRY (ticket 04)", 25, 168),
    ("label-wired single sheet; see README netlist", 25, 282),
]


def fmt(v):
    r = round(float(v), 2)
    return f"{r:.2f}".rstrip("0").rstrip(".") if "." in f"{r:.2f}" else str(r)


def prop_node(name, val, x, y, hide):
    eff = [A("effects"), [A("font"), [A("size"), A("1.27"), A("1.27")]]]
    if hide:
        eff.append([A("hide"), A("yes")])
    return [A("property"), S(name), S(val),
            [A("at"), A(fmt(x)), A(fmt(y)), A("0")], eff]


def instance(ref, lib_id, value, fp, ds, lcsc, x, y, pins, symnode, in_bom=True):
    plist = symbol_pins(symnode)
    xs = [p[3] for p in plist]
    ys = [p[4] for p in plist]
    top, bot = min(ys), max(ys)
    node = [A("symbol"),
            [A("lib_id"), S(lib_id)],
            [A("at"), A(fmt(x)), A(fmt(y)), A("0")],
            [A("unit"), A("1")],
            [A("exclude_from_sim"), A("no")],
            [A("in_bom"), A("yes" if in_bom else "no")],
            [A("on_board"), A("yes")],
            [A("dnp"), A("no")],
            [A("uuid"), S(uid(f"sym:{ref}"))],
            # symbol-space pin ymax (bot) maps to schematic y-bot (above);
            # pin ymin (top) maps below. Reference above, Value below.
            prop_node("Reference", ref, x, y - bot - 5.08, False),
            prop_node("Value", value, x, y - top + 5.08, False),
            prop_node("Footprint", fp, x, y, True),
            prop_node("Datasheet", ds, x, y, True),
            prop_node("LCSC", lcsc, x, y, True),
            prop_node("Description", "", x, y, True)]
    for num in sorted({p[0] for p in symbol_pins(symnode)},
                      key=lambda s: (len(s), s)):
        node.append([A("pin"), S(num), [A("uuid"), S(uid(f"pin:{ref}:{num}"))]])
    node.append([A("instances"),
                 [A("project"), S(PROJ),
                  [A("path"), S("/" + ROOT_UUID),
                   [A("reference"), S(ref)],
                   [A("unit"), A("1")]]]])
    return node


def main():
    # Portrait A3 (297 x 420): placements authored in landscape coords are
    # transposed here (KiCad 10 rejects landscape paper override nodes).
    def T(pos):
        return (pos[1] + 15, pos[0] + 10)

    COMP_T = [(r, l, v, f, T(p), n, d, c) for r, l, v, f, p, n, d, c in COMP]
    libs = {}
    for ref, lib_id, *_ in COMP:
        if lib_id not in libs:
            libs[lib_id] = lib_symbol(lib_id)
    for net, _ in PWR_FLAGS:
        if "power:PWR_FLAG" not in libs:
            libs["power:PWR_FLAG"] = lib_symbol("power:PWR_FLAG")

    pinmap = {}
    for lib, node in libs.items():
        m = {}
        for p in symbol_pins(node):
            # stacked pins ("9,13,29") share one physical pin point
            for sub in p[0].split(","):
                m[sub.strip().strip("[]")] = p
        pinmap[lib] = m

    # validate pin tables
    for ref, lib_id, value, fp, pos, nets, ds, lcsc in COMP_T:
        have = set(pinmap[lib_id])
        want = set(nets)
        if have != want:
            raise SystemExit(f"{ref} pin mismatch: symbol={sorted(have)} "
                             f"table={sorted(want)} "
                             f"missing={sorted(want-have)} extra={sorted(have-want)}")

    out = []
    out.append([A("paper"), S("A3")])
    out.append([A("title_block"),
                [A("title"), S(PROJ)],
                [A("date"), S("2026-12-23")]])
    out.append([A("lib_symbols")] + [libs[k] for k in sorted(libs)])

    wires, labels, ncs = [], [], []

    def stub_label(ref, num, x, y):
        nx, ny, rot = pinmap_cur[num][3], pinmap_cur[num][4], pinmap_cur[num][5]
        px, py = x + nx, y - ny
        ax, ay = abs(nx), abs(ny)
        if ax >= ay and ax > 0:
            dx, dy = (1 if nx > 0 else -1), 0
        elif ay > 0:
            dx, dy = 0, (-1 if ny > 0 else 1)   # schematic y inverted
        else:
            dx, dy = 0, -1
        ex, ey = px + dx * 2.54, py + dy * 2.54
        wires.append([A("wire"),
                      [A("pts"), [A("xy"), A(fmt(px)), A(fmt(py))],
                       [A("xy"), A(fmt(ex)), A(fmt(ey))]],
                      [A("stroke"), [A("width"), A("0")], [A("type"), A("solid")]],
                      [A("uuid"), S(uid(f"wire:{ref}:{num}"))]])
        return ex, ey, dx

    for ref, lib_id, value, fp, (x, y), nets, ds, lcsc in COMP_T:
        pinmap_cur = pinmap[lib_id]
        out.append(instance(ref, lib_id, value, fp, ds, lcsc, x, y, nets,
                            libs[lib_id]))
        seen_pts = {}
        for num, net in nets.items():
            nx, ny = pinmap_cur[num][3], pinmap_cur[num][4]
            px, py = x + nx, y - ny
            ptkey = (round(px, 2), round(py, 2))
            if ptkey in seen_pts:
                if seen_pts[ptkey] != net:
                    raise SystemExit(f"{ref}: stacked pins {num} net "
                                     f"{net} != {seen_pts[ptkey]}")
                continue
            seen_pts[ptkey] = net
            if net == "NC":
                ncs.append([A("no_connect"),
                            [A("at"), A(fmt(px)), A(fmt(py))],
                            [A("uuid"), S(uid(f"nc:{ref}:{num}"))]])
            else:
                ex, ey, dx = stub_label(ref, num, x, y)
                justify = "left" if dx >= 0 else "right"
                labels.append([A("label"), S(net),
                               [A("at"), A(fmt(ex)), A(fmt(ey)), A("0")],
                               [A("effects"),
                                [A("font"), [A("size"), A("1.27"), A("1.27")]],
                                [A("justify"), A(justify), A("bottom")]],
                               [A("uuid"), S(uid(f"lab:{ref}:{num}"))]])

    pinmap_cur = pinmap["power:PWR_FLAG"]
    for i, (net, pos) in enumerate(PWR_FLAGS):
        x, y = T(pos)
        ref = f"#PWR{i + 1:02d}"
        out.append(instance(ref, "power:PWR_FLAG", net, "", "", "", x, y,
                            {"1": net}, libs["power:PWR_FLAG"], in_bom=False))
        ex, ey, dx = stub_label(ref, "1", x, y)
        labels.append([A("label"), S(net),
                       [A("at"), A(fmt(ex)), A(fmt(ey)), A("0")],
                       [A("effects"),
                        [A("font"), [A("size"), A("1.27"), A("1.27")]],
                        [A("justify"), A("left" if dx >= 0 else "right"),
                         A("bottom")]],
                       [A("uuid"), S(uid(f"lab:{ref}:1"))]])

    texts = []
    for t, ox, oy in TEXTS:
        x, y = T((ox, oy))
        texts.append([A("text"), S(t),
                      [A("exclude_from_sim"), A("no")],
                      [A("at"), A(fmt(x)), A(fmt(y)), A("0")],
                      [A("effects"),
                       [A("font"), [A("size"), A("1.5"), A("1.5")]],
                       [A("justify"), A("left"), A("bottom")]],
                      [A("uuid"), S(uid(f"text:{t}"))]])

    out += wires + labels + ncs + texts
    out.append([A("sheet_instances"),
                [A("path"), S("/"), [A("page"), S("1")]]])
    out.append([A("embedded_fonts"), A("no")])

    text = "(kicad_sch\n"
    text += "\t(version 20250610)\n\t(generator \"eeschema\")\n"
    text += "\t(generator_version \"10.0\")\n"
    text += f'\t(uuid "{ROOT_UUID}")\n'
    for node in out:
        text += "\t" + ser(node) + "\n"
    text += ")\n"

    path = os.path.join(LOCAL_DIR, f"{PROJ}.kicad_sch")
    with open(path, "w") as f:
        f.write(text)
    print(f"saved {path} ({len(COMP)} components, {len(libs)} lib symbols)")


if __name__ == "__main__":
    main()
