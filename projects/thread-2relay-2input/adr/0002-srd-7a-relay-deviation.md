# SRD-05VDC-SL-C 7 A relay deviation (10 A not claimed)

The prompt asked for 10 A at 250 VAC and 24 VDC per channel with reinforced insulation including the relay component. The structured Songle SRD family datasheet rates Form C poles at **7 A at 240 VAC / 28 VDC resistive** (3 A inductive, cos φ = 0.4), and the relay's coil-to-contact dielectric strength is 1500 VAC for 1 minute with no reinforced-insulation rating. We baselined the sealed high-sensitivity **SRD-05VDC-SL-C** (5 V, 70 Ω ±10 %, 71.4 mA coil, LCSC/JLCPCB C35449) at a documented **7 A continuous per Mains Channel** with mandatory external ≤7 A overcurrent protection per channel (silkscreened "7A EXT<=7A"), while sizing PCB copper (2.2 mm, 2 oz) and the MKDS terminals for 10 A so the relay contact is the sole 7 A limiter; PCB coil-to-contact spacing is maximised with two 1.2 × 4.0 mm slots per relay and the GND pour is excluded from the mains zone, but board-level reinforced spacing targets (5.0 mm creepage / 4.0 mm clearance) are still not met at several boundaries (README deviation D-03) and no reinforced claim is made for component or board.

## Considered Options

- **Safety-rated 10 A relay class (HF118F / Finder 40.61 / Panasonic JW)** — rejected for this revision: these parts carry reinforced-insulation ratings and 10 A contacts, but their footprints/coil variants force a board resize and re-verification; identified during research as the resize path if 10 A is ever reinstated, not taken now.
- **SRD-05VDC-SL-C at 7 A (chosen)** — available from LCSC/JLCPCB today, hand-solderable through-hole, exact coil data verified; the 7 A limit and absent reinforced claim are carried prominently in the deviation register rather than papered over.

## Consequences

- The board must never be loaded above 7 A continuous per channel or relied on as overcurrent protection; each channel needs external protection of at most 7 A.
- Reinstating 10 A or a reinforced-insulation claim requires a relay-footprint redesign to the HF118F/Finder 40.61/JW class and a board resize — a new revision, not a part swap (no pin-compatible alternate is pre-approved).
- The SRD pin grid used for the footprint comes from secondary sources measured against the datasheet drawing and still needs verification against Songle's official outline drawing and a physical sample before populating (commissioning test T-08).
- **Revisit if:** the application genuinely needs >7 A per channel, or a certified reinforced-insulation rating becomes a hard requirement.
