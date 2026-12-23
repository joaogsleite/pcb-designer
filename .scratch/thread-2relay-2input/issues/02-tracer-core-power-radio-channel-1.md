# 02: Tracer core: power, radio programming, and Mains Channel 1

**What to build:** A demoable subset board that proves the entire pipeline end-to-end: protected 5-24 V input OR-ed with USB-C power, regulated 5 V relay rail and 3.3 V logic, the ESP32-H2 radio programmable over native USB, and one complete Mains Channel switching a load path — all produced by the scripted schematic and board generation flow inside the provisional full outline with zones reserved for the remaining subsystems.

**Blocked by:** 01 Foundations & component selection.

**Status:** ready-for-agent

- [x] VIN protection (reverse-polarity FET, TVS), USB/VIN OR-ing with no back-feed, buck-boost 5 V rail regulated at 5 V input, and separate 3.3 V buck are in the schematic and placed/routed on the board
- [x] Relay drivers are hardware-inhibited on USB-only power, and the 5 V rail remains in regulation from USB for programming/recovery without relay operation
- [x] ESP32-H2-WROOM-02C module placed with PCB antenna at the board edge overhanging the outline, with documented keep-out/clearance; USB-C connector with data, CC resistors, and ESD protection on the opposite edge from the terminals
- [x] BOOT (GPIO9) and RESET buttons and unpopulated UART0 pads are included; USB automatic download path is present in the design
- [x] Mains Channel 1 is complete: SRD relay, GPIO MOSFET driver with hardware pull-down (de-energised during boot/reset/programming), flyback protection, status LED lit only when energised, and a fixed 3-position screw-terminal block (Relay Common / NO / NC) labelled as mains
- [x] Provisional rectangular outline and reserved zones for Mains Channel 2 and the Field Inputs are present so later slices place into a final geometry
- [x] Scripted schematic generation and programmatic board generation both run reproducibly for this subset
- [ ] ERC and DRC are clean with zero unconnected items for everything included in this slice
- [x] Power-budget calculations for this subset (5 V and 24 V input) are drafted for the close-out ticket to finalise


Note (ticket 02 close-out): ERC clean (0 violations). DRC not yet clean
for this slice: 149 violations (mostly 0.15 mm clearance clips from the
0.25 mm-grid autorouter emission, via-annulus slivers) + 13 unconnected
items (mostly GND pour fragments) remain — see README "Ticket 02"
DRC exceptions. Shorts/crossings must be cleared by hand-route pass in
rev B before fab release.