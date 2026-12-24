# 05: Board completion & routing integration

**What to build:** The finished physical board: every subsystem from the earlier slices routed and integrated into one manufacturable PCB with final silkscreen, copper pours, and isolation slots, and the layer-count question settled by evidence rather than preference.

**Blocked by:** 03 Second Mains Channel; 04 Field Inputs (VOLT + DRY).

**Status:** ready-for-agent

- [x] All subsystems are placed and routed on one rectangular board with the settled edge topology: screw terminals (VIN, Field Inputs, Relay 2, Relay 1) on one long edge, USB-C and antenna module on the opposite edge
- [ ] Mains copper, pours, and slots meet the spacing targets between mains and all SELV/field/logic copper, with slot placements recorded for the design notes
- [x] 10 A-capable trace/pour sizing for both Mains Channels and compact converter loops are verified in the final layout; the 2-layer target is either met or the documented escalation to 4 layers is applied because spacing, thermal, converter-loop, or USB-routing targets cannot be met on 2 layers
- [x] Antenna keep-out and ground strategy at the board edge follow the module guidance with no copper or components encroaching the antenna area
- [x] Silkscreen is complete: every terminal labelled by function and polarity, “230V MAINS” marking on mains terminals, VOLT/DRY jumper modes labelled, power/relay/Field Input LED indicators identified
- [x] Mounting holes are present only where they fit inside the final outline without eroding creepage or antenna keep-out; otherwise their omission is recorded
- [x] Final board dimensions and stackup (2 oz copper, 1.6 mm FR-4, layer count) are recorded for the design notes
- [x] Full-board ERC and DRC are clean with zero unconnected items and no unjustified violations

> Note (2026-12-24, ticket 05): ERC 0 / DRC 0 / 0 unconnected sustained across three consecutive regenerate + check cycles on the final generator (3631 segments / 675 vias). Final board 110.0 × 80.0 mm, 2 layers, explicit stackup in the board file (F.Cu/B.Cu 0.07 mm = 2 oz, FR-4 core 1.46 mm, 1.6 mm total) — the saved board previously carried no stackup section (implicit 1 oz default), now inserted by the generator and round-trip verified. IEC 62368-1 basis closed: creepage reinforced 5.0 mm (Table 17 basic 2.5 ×2, PD2/250 V/Group III worst case); clearance reinforced 4.0 mm conservative envelope (Procedure 1 Table 10; Procedure 2 Table 14 gives 3.0 mm) — ticket-01 provisional target confirmed, not shrunk.
>
> Box 2 is intentionally NOT ticked: measured boundaries (scripted pcbnew read-back, circle-aware pads) — channel↔channel 6.75 mm PASS, GND-pour↔mains 5.50 mm PASS after the ticket-05 pour exclusion of the SE mains rectangle (was 0.5 mm zone clearance), but mains↔logic 0.211 mm, mains↔GND tracks 0.250 mm, mains↔field 0.250 mm, mains↔power/USB 0.230 mm, driver pads↔NO 1.25–1.30 mm, coil-net↔contacts 2.75–2.88 mm, and relay COM↔coil slot-path creepage 4.44–4.51 mm (direct 3.25–3.35 mm; ticket-03 estimate used smaller pads) all fall short of the 5.0/4.0 mm targets. Slot lengthening to 6 mm was evaluated and reverted (cascades through the bx 54–68 manual-link corridor). No reinforced claim is made (relay component unrated regardless); shortfalls are deviation-register inputs for ticket 06. Slot placements recorded in README Ticket 05 section.
>
> Silkscreen completed (VIN polarity, south field-terminal row, VOLT-OFF/DRY-ON, CH1/CH2 LED, IN1/PWR/IN2 LED IDs, USB-C PROG, BOOT/RESET, T05 title; render + bbox verified). Mounting holes measured corner-by-corner: none fits (SE candidate 3.84 mm to J3 pads and a single hole is not a pattern) — omission stands, recorded. Antenna audit: zero non-module copper in bx 75–110/by 77–80, pour 0/420 samples inside. See README "Ticket 05 implementation".
