# 01: Foundations & component selection

**What to build:** The project foundation that makes every later slice straightforward: a scaffolded KiCad project, a fully verified component shortlist, an allocated GPIO map, and a placement-zone plan from which the provisional board outline is derived. A later ticket should never discover that a chosen part does not exist, does not fit, or cannot be hand-soldered.

**Blocked by:** None (can start immediately).

**Status:** ready-for-agent

- [x] KiCad project scaffold exists and passes ERC/DRC clean as an empty starter project
- [x] Every subsystem has a baseline exact manufacturer part number verified against its datasheet: radio module, isolated DC-DC converter, comparators, isolators, voltage converters, USB-C connector, ESD/TVS devices, MOSFETs, relays, LEDs, screw terminals, and passives (passives: verified series baselines + example exact MPNs; value-specific suffixes and converter inductors assigned in ticket 02 — see README)
- [x] Relay baseline (Songle SRD-05VDC-SL-C class) exact variant availability and footprint confirmed, or a documented pin-compatible equivalent recorded (availability + body/pin-grid dimensions recorded from datasheet-derived sources; official-drawing + physical-sample verification flagged in README for tickets 02/03)
- [x] Footprint dimensions for all major parts recorded so the provisional outline and placement zones can be sized
- [x] GPIO allocation recorded, respecting USB pins, UART0 pads, and BOOT strapping (GPIO9 not used as a general-purpose output)
- [x] Placement-zone plan shows mains, low-voltage, field-side, and antenna areas with the settled edge topology (terminals on one long edge, USB-C and antenna on the opposite edge)
- [x] Calculation checklist recorded covering power budget, thermal, creepage basis, Field Input thresholds/hysteresis, wetting current, loop resistance, and miswire survival
- [x] Glossary terms from the spec are used unchanged in all foundation artefacts
