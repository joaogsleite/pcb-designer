#!/usr/bin/env python3
"""Generate the project-local custom footprints for thread-2relay-2input.

Run with the system python3:  python3 make_custom_footprints.py
Writes .kicad_mod files into thread-2relay-2input.pretty/ next to this script.

Custom footprints (no suitable official KiCad footprint exists):
- TerminalBlock_Phoenix_MKDS25_2P / _3P: Phoenix MKDS 2,5/<n>-5,08 blocks
  (1730395 / 1730405). The shipped KiCad MKDS-3 family is a different part
  (15.2 x 11.2 mm body, 1.3 mm holes). Dimensions from the Phoenix datasheet
  / drilling plan: pitch 5.08 mm, body width 16.42 mm (3P; 11.34 mm for 2P
  by the same 5.08 mm/position + end-margin pattern), depth 11.92 mm,
  pin row 5.9 mm from the rear edge, hole diameter 1.4 mm, pin 1.1 x 0.8 mm.
  Origin at pin 1; +x along the row, +y toward the front (wire-entry) edge.
- L_Coilcraft_MSD1260-223MLD: Coilcraft MSD1260 coupled inductor.
  Land pattern from Coilcraft document 528-1: pads 2.0 x 4.0 mm, centres
  x = +/-1.75 mm, y = +/-4.25 mm; body 12.3 x 12.3 mm max. Pad numbering
  per the datasheet land pattern (top view): 1 = NE (dotted), 2 = NW
  (dotted), 3 = SW, 4 = SE; windings {1,3} and {2,4} per the datasheet
  schematic. BUILDER CHECK: verify winding pairs and dot pads by
  continuity before assembly (see README).

The ESP32-H2-WROOM-02C footprint in the same .pretty directory is a
verbatim copy of Espressif's official footprint from
github.com/espressif/kicad-libraries (footprints/Espressif.pretty/),
vendored because the shipped KiCad libraries do not contain it.

- MEJ2S0505SC_SIP: Murata MEJ2S0505SC isolated DC-DC (ticket 04). Pinout
  and pitch from the Murata MEJ2 datasheet package drawing: single output,
  pins 1=+Vin, 2=-Vin, 5=-Vout, 7=+Vout (pins 3, 4, 6 not fitted), all
  pins on 2.54 mm pitch, body 19.65 x 9.8 mm. Origin at pin 1, pins along
  +x at positions 1..7 (fitted positions only); body centred on the
  pin-1..pin-7 span. Pad 1.7 mm / drill 1.0 mm for the 0.6 mm pin.
  BUILDER CHECK: verify pin-1 end margin against a physical sample
  before assembly (body end margins are centred on the pin span; the
  datasheet drawing tolerates +-0.25 mm pin position).
"""
import os
import uuid


def u():
    return str(uuid.uuid4())


def prop(name, value, x, y, layer, size=1.0, hide=False):
    h = "\n\t\t(hide yes)" if hide else ""
    return (f'\t(property "{name}" "{value}"\n'
            f'\t\t(at {x} {y} 0)\n'
            f'\t\t(layer "{layer}"){h}\n'
            f'\t\t(effects\n'
            f'\t\t\t(font\n'
            f'\t\t\t\t(size {size} {size})\n'
            f'\t\t\t\t(thickness 0.15)\n'
            f'\t\t\t)\n'
            f'\t\t)\n'
            f'\t)\n')


def rect(x1, y1, x2, y2, layer, width=0.12):
    pts = [(x1, y1), (x2, y1), (x2, y2), (x1, y2), (x1, y1)]
    out = ""
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        out += (f'\t(fp_line\n\t\t(start {ax} {ay})\n\t\t(end {bx} {by})\n'
                f'\t\t(stroke\n\t\t\t(width {width})\n\t\t\t(type solid)\n\t\t)\n'
                f'\t\t(layer "{layer}")\n\t\t(uuid "{u()}")\n\t)\n')
    return out


def mkds_footprint(npos):
    name = f"TerminalBlock_Phoenix_MKDS25_{npos}P_1x0{npos}_P5.08mm_Horizontal"
    span = 5.08 * (npos - 1)
    width = span + 6.26          # 3.13 mm end margin each side
    x0, x1 = -3.13, span + 3.13
    y0, y1 = -5.9, 6.02          # rear edge .. front edge (11.92 deep)
    s = f'(footprint "{name}"\n'
    s += '\t(version 20260206)\n\t(generator "thread-2relay-2input")\n'
    s += '\t(layer "F.Cu")\n'
    s += f'\t(descr "Phoenix Contact MKDS 2,5/{npos}-5,08 PCB terminal block, {npos} positions, pitch 5.08mm, body {width:.2f}x11.92mm, hole 1.4mm; custom from Phoenix datasheet drilling plan")\n'
    s += prop("Reference", "REF**", span / 2, y1 + 1.5, "F.SilkS")
    s += prop("Value", name, span / 2, y0 - 1.5, "F.Fab")
    s += prop("Datasheet", "~", 0, 0, "F.Fab", hide=True)
    s += prop("Description", "", 0, 0, "F.Fab", hide=True)
    s += '\t(attr through_hole)\n\t(duplicate_pad_numbers_are_jumpers no)\n'
    s += rect(x0, y0, x1, y1, "F.SilkS")
    s += rect(x0, y0, x1, y1, "F.Fab")
    s += rect(x0 - 0.25, y0 - 0.25, x1 + 0.25, y1 + 0.25, "F.CrtYd", 0.05)
    # pin-1 marker tick on the front edge
    s += (f'\t(fp_line\n\t\t(start -1.0 {y1})\n\t\t(end 1.0 {y1})\n'
          f'\t\t(stroke\n\t\t\t(width 0.5)\n\t\t\t(type solid)\n\t\t)\n'
          f'\t\t(layer "F.SilkS")\n\t\t(uuid "{u()}")\n\t)\n')
    for i in range(npos):
        x = 5.08 * i
        s += (f'\t(pad "{i + 1}" thru_hole circle\n'
              f'\t\t(at {x} 0)\n'
              f'\t\t(size 2.8 2.8)\n'
              f'\t\t(drill 1.4)\n'
              f'\t\t(layers "*.Cu" "*.Mask")\n'
              f'\t\t(uuid "{u()}")\n'
              f'\t)\n')
    s += '\t(embedded_fonts no)\n)\n'
    return name, s


def msd1260_footprint():
    name = "L_Coilcraft_MSD1260-223MLD"
    s = f'(footprint "{name}"\n'
    s += '\t(version 20260206)\n\t(generator "thread-2relay-2input")\n'
    s += '\t(layer "F.Cu")\n'
    s += '\t(descr "Coilcraft MSD1260 coupled inductor 22uH 1:1 (MSD1260-223MLD), body 12.3x12.3mm; custom from Coilcraft document 528-1 land pattern. Pads top view: 1=NE(dot), 2=NW(dot), 3=SW, 4=SE; windings {1,3} and {2,4}")\n'
    s += prop("Reference", "REF**", 0, 8.5, "F.SilkS")
    s += prop("Value", name, 0, -8.5, "F.Fab")
    s += prop("Datasheet", "~", 0, 0, "F.Fab", hide=True)
    s += prop("Description", "", 0, 0, "F.Fab", hide=True)
    s += '\t(attr smd)\n\t(duplicate_pad_numbers_are_jumpers no)\n'
    s += rect(-6.15, -6.15, 6.15, 6.15, "F.SilkS")
    s += rect(-6.15, -6.15, 6.15, 6.15, "F.Fab")
    s += rect(-6.15, -6.15, 6.15, 6.15, "F.CrtYd", 0.05)
    # pin-1 dot marker (NE corner)
    s += (f'\t(fp_circle\n\t\t(center 4.6 -4.6)\n\t\t(end 5.1 -4.6)\n'
          f'\t\t(stroke\n\t\t\t(width 0.3)\n\t\t\t(type solid)\n\t\t)\n'
          f'\t\t(layer "F.SilkS")\n\t\t(fill solid)\n\t\t(uuid "{u()}")\n\t)\n')
    pads = {"1": (1.75, -4.25), "2": (-1.75, -4.25),
            "3": (-1.75, 4.25), "4": (1.75, 4.25)}
    for num in ("1", "2", "3", "4"):
        x, y = pads[num]
        s += (f'\t(pad "{num}" smd rect\n'
              f'\t\t(at {x} {y})\n'
              f'\t\t(size 2.0 4.0)\n'
              f'\t\t(layers "F.Cu" "F.Mask" "F.Paste")\n'
              f'\t\t(roundrect_rratio 0.1)\n'
              f'\t\t(uuid "{u()}")\n'
              f'\t)\n')
    s += '\t(embedded_fonts no)\n)\n'
    return name, s


def mej2_footprint():
    name = "MEJ2S0505SC_SIP"
    s = f'(footprint "{name}"\n'
    s += '\t(version 20260206)\n\t(generator "thread-2relay-2input")\n'
    s += '\t(layer "F.Cu")\n'
    s += '\t(descr "Murata MEJ2S0505SC isolated DC-DC converter SIP-7 (4 fitted pins: 1=+Vin 2=-Vin 5=-Vout 7=+Vout), body 19.65x9.8mm, pitch 2.54mm; custom from Murata MEJ2 datasheet package drawing. Origin at pin 1 (+x toward pin 7)")\n'
    s += prop("Reference", "REF**", 7.62, 6.4, "F.SilkS")
    s += prop("Value", name, 7.62, -6.4, "F.Fab")
    s += prop("Datasheet", "~", 0, 0, "F.Fab", hide=True)
    s += prop("Description", "", 0, 0, "F.Fab", hide=True)
    s += '\t(attr through_hole)\n\t(duplicate_pad_numbers_are_jumpers no)\n'
    s += rect(-2.2, -4.9, 17.44, 4.9, "F.SilkS")
    s += rect(-2.2, -4.9, 17.44, 4.9, "F.Fab")
    s += rect(-2.45, -5.15, 17.69, 5.15, "F.CrtYd", 0.05)
    # pin-1 marker tick on the west end edge
    s += (f'\t(fp_line\n\t\t(start -2.2 -1.0)\n\t\t(end -2.2 1.0)\n'
          f'\t\t(stroke\n\t\t\t(width 0.5)\n\t\t\t(type solid)\n\t\t)\n'
          f'\t\t(layer "F.SilkS")\n\t\t(uuid "{u()}")\n\t)\n')
    for num, x in (("1", 0.0), ("2", 2.54), ("5", 10.16), ("7", 15.24)):
        s += (f'\t(pad "{num}" thru_hole circle\n'
              f'\t\t(at {x} 0)\n'
              f'\t\t(size 1.7 1.7)\n'
              f'\t\t(drill 1.0)\n'
              f'\t\t(layers "*.Cu" "*.Mask")\n'
              f'\t\t(uuid "{u()}")\n'
              f'\t)\n')
    s += '\t(embedded_fonts no)\n)\n'
    return name, s


def main():
    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "thread-2relay-2input.pretty")
    os.makedirs(out_dir, exist_ok=True)
    for npos in (2, 3):
        name, text = mkds_footprint(npos)
        path = os.path.join(out_dir, name + ".kicad_mod")
        with open(path, "w") as f:
            f.write(text)
        print("wrote", path)
    name, text = msd1260_footprint()
    path = os.path.join(out_dir, name + ".kicad_mod")
    with open(path, "w") as f:
        f.write(text)
    print("wrote", path)
    name, text = mej2_footprint()
    path = os.path.join(out_dir, name + ".kicad_mod")
    with open(path, "w") as f:
        f.write(text)
    print("wrote", path)


if __name__ == "__main__":
    main()
