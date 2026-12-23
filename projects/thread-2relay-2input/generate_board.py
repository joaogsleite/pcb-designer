#!/usr/bin/env python3
"""Generate the thread-2relay-2input board with KiCad's Python (pcbnew).

Run with the interpreter scripts/lib.sh's find_bundled_python locates:
macOS = KiCad's bundled interpreter (.../KiCad.app/Contents/Frameworks/...
/bin/python3.9); Linux native packages = the distro python3 that imports
pcbnew. On macOS only, do NOT use the system Python (it cannot import pcbnew).

Ticket 01 foundation state: the board contains only the provisional
rectangular outline derived in README.md (110 x 80 mm) plus a title text.
Later tickets extend this script with footprints, nets and tracks inside
the same outline (see .scratch/thread-2relay-2input/issues/).
"""
import os
import sys

# pcbnew requires a wxWidgets app before BOARD() can be used,
# otherwise it aborts with: assert ""traits"" failed in Get(): create wxApp...
import wx

app = wx.App(redirect=False)

import pcbnew
from pcbnew import VECTOR2I_MM as V, FromMM

# Provisional outline (mm), derived in README.md "Provisional outline".
X0, Y0, X1, Y1 = 10.0, 10.0, 120.0, 90.0  # 110 x 80 mm


def add_text(board, text, x_mm, y_mm, size_mm):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(text)
    t.SetPosition(V(x_mm, y_mm))  # default justification is centre/centre
    t.SetTextSize(V(size_mm, size_mm))
    t.SetLayer(pcbnew.F_SilkS)
    board.Add(t)


def main():
    out_dir = os.path.dirname(os.path.abspath(__file__))
    board = pcbnew.BOARD()

    # Provisional rectangular outline on Edge.Cuts. Use PCB_SHAPE segments:
    # PCB_TRACK on Edge_Cuts fails with SystemError on KiCad 10.0.9
    # (same approach as projects/blink-led/generate_board.py).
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

    add_text(board, "thread-2relay-2input T01 provisional outline 110x80",
             (X0 + X1) / 2, Y0 + 45.0, 2.0)

    out = os.path.join(out_dir, "thread-2relay-2input.kicad_pcb")
    board.Save(out)
    print(f"saved {out}")


if __name__ == "__main__":
    main()
