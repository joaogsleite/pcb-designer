# 06: Documentation & fabrication close-out

**What to build:** The finished design package a builder receives: complete design notes proving every calculation and rating, the deviation register stated plainly, ADRs recording the hard trade-offs, and verified fabrication outputs ready to order as a bare board for hand assembly.

**Blocked by:** 05 Board completion & routing integration.

**Status:** ready-for-agent

- [ ] Design notes document applicable safety standards and assumptions (enclosure basis, pollution degree 2, overvoltage category II, altitude, ambient temperatures, FR-4 material group basis) as an engineering target with no certification claim
- [ ] Calculations are complete and worst-case: creepage/clearance basis per boundary, relay contact and terminal ratings, PCB current capacity and thermal rise, power budget at 5 V and 24 V with both relays energised, Field Input impedance, thresholds and hysteresis, wetting current, loop/leakage guarantees, and DRY miswire survival
- [ ] Datasheet-verification table covers the relay (including its structured 7 A Form C rating), radio module, terminals, isolation components, and converters, with exact manufacturer part numbers audited against the BOM (alternates only where pre-verified and documented)
- [ ] Deviation register explicitly records: 7 A channel rating instead of 10 A, relay-component reinforced insulation not met, USB-only relay inhibition behaviour, any 4-layer escalation if used, and every remaining assumption (external supply short-circuit protection, stiff VOLT sources, enclosure antenna clearance and local ambient)
- [ ] GPIO and interface mapping, programming/recovery procedure (USB automatic download plus manual BOOT/RESET recovery), and recommended bench commissioning tests (including full-load thermal check) are documented
- [ ] ADRs are written for the ESP32-H2 Thread-only radio choice, the SRD 7 A relay deviation, and the isolated comparator Field Input architecture
- [ ] Fabrication outputs are generated and verified against the final board (layers, thickness, dimensions): manufacturing gerbers, drill files, placement/BOM data, schematic documentation, and the flat JLCPCB-ready archive
- [ ] Final ERC/DRC run is clean (or every exception individually justified in the design notes) and the result is reported with the handover
