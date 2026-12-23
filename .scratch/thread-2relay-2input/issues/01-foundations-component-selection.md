# 01: Foundations & component selection

**What to build:** The project foundation that makes every later slice straightforward: a scaffolded KiCad project, a fully verified component shortlist, an allocated GPIO map, and a placement-zone plan from which the provisional board outline is derived. A later ticket should never discover that a chosen part does not exist, does not fit, or cannot be hand-soldered.

**Blocked by:** None (can start immediately).

**Status:** ready-for-agent

- [ ] KiCad project scaffold exists and passes ERC/DRC clean as an empty starter project
- [ ] Every subsystem has a baseline exact manufacturer part number verified against its datasheet: radio module, isolated DC-DC converter, comparators, isolators, voltage converters, USB-C connector, ESD/TVS devices, MOSFETs, relays, LEDs, screw terminals, and passives
- [ ] Relay baseline (Songle SRD-05VDC-SL-C class) exact variant availability and footprint confirmed, or a documented pin-compatible equivalent recorded
- [ ] Footprint dimensions for all major parts recorded so the provisional outline and placement zones can be sized
- [ ] GPIO allocation recorded, respecting USB pins, UART0 pads, and BOOT strapping (GPIO9 not used as a general-purpose output)
- [ ] Placement-zone plan shows mains, low-voltage, field-side, and antenna areas with the settled edge topology (terminals on one long edge, USB-C and antenna on the opposite edge)
- [ ] Calculation checklist recorded covering power budget, thermal, creepage basis, Field Input thresholds/hysteresis, wetting current, loop resistance, and miswire survival
- [ ] Glossary terms from the spec are used unchanged in all foundation artefacts
