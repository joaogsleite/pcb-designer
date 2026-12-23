# 05: Board completion & routing integration

**What to build:** The finished physical board: every subsystem from the earlier slices routed and integrated into one manufacturable PCB with final silkscreen, copper pours, and isolation slots, and the layer-count question settled by evidence rather than preference.

**Blocked by:** 03 Second Mains Channel; 04 Field Inputs (VOLT + DRY).

**Status:** ready-for-agent

- [ ] All subsystems are placed and routed on one rectangular board with the settled edge topology: screw terminals (VIN, Field Inputs, Relay 2, Relay 1) on one long edge, USB-C and antenna module on the opposite edge
- [ ] Mains copper, pours, and slots meet the spacing targets between mains and all SELV/field/logic copper, with slot placements recorded for the design notes
- [ ] 10 A-capable trace/pour sizing for both Mains Channels and compact converter loops are verified in the final layout; the 2-layer target is either met or the documented escalation to 4 layers is applied because spacing, thermal, converter-loop, or USB-routing targets cannot be met on 2 layers
- [ ] Antenna keep-out and ground strategy at the board edge follow the module guidance with no copper or components encroaching the antenna area
- [ ] Silkscreen is complete: every terminal labelled by function and polarity, “230V MAINS” marking on mains terminals, VOLT/DRY jumper modes labelled, power/relay/Field Input LED indicators identified
- [ ] Mounting holes are present only where they fit inside the final outline without eroding creepage or antenna keep-out; otherwise their omission is recorded
- [ ] Final board dimensions and stackup (2 oz copper, 1.6 mm FR-4, layer count) are recorded for the design notes
- [ ] Full-board ERC and DRC are clean with zero unconnected items and no unjustified violations
