# Isolated comparator Field Input architecture (field-side powered thresholds)

Each Field Input must guarantee ON at ≥3.0 V from a stiff source with ≥100 kΩ input impedance, and DRY Mode must source ≈5 mA wetting current — but at 3 V into ≥100 kΩ only ≤30 µA is available to drive an optocoupler LED, and no optocoupler manufacturer guarantees switching at currents that low, so a direct opto input at 3 V/100 kΩ cannot guarantee the thresholds. We therefore power the whole front-end from the field side: an isolated **MEJ2S0505SC** DC-DC creates the FV field rail (with a 91 Ω PR01 bleed so the converter never runs unloaded), a dual **LM393N** comparator per the shared chip compares a divided sense tap (VOLT) or the raw tap (DRY, via one **CD74HC4053DR** mux per input selected by the shared VOLT/DRY jumper) against FV-derived references with 1 MΩ hysteresis, and a **K817P8** phototransistor optocoupler (emitter-follower + 10 kΩ pulldown) drives GPIO12/GPIO22 active-HIGH in both modes; the green status LEDs draw only field-rail current, never signal current. Worst-case analysis (1 % resistors, LM393 ±9 mV/250 nA, mux Ron ≤250 Ω/±1 µA, FV window 4.35–5.65 V) guarantees VOLT ON ≤2.62 V rising / OFF ≥1.36 V falling, Zin ≥112.9 kΩ, wetting 3.06–6.58 mA, and DRY active/inactive margins ≥100 mV at 200 Ω / 10 kΩ corners, with −24…+30 V DRY miswiring survived by the BAT54 clamp pair and series networks powered or unpowered.

## Considered Options

- **Direct optocoupler input (LED + series resistor from the external signal)** — rejected: infeasible at the required corner (≤30 µA available at 3 V/100 kΩ, no guaranteed CTR/switching), and thresholds/LED loading would depend on the external source.
- **Isolated comparator + optocoupler (chosen)** — thresholds, hysteresis, wetting, and LEDs all live on the isolated FV rail with calculable worst cases; cost is one isolated DC-DC, one dual comparator, and two muxes.

## Consequences

- The MEJ2S0505SC 5.2 kVDC/1 s hi-pot and the K817P8 5000 Vrms test are **production-test withstand** values, not continuous working-voltage ratings; in service the voltage across each barrier is ≤≈36 V, and that distinction — not the hi-pot headline — is the safety-relevant evidence (README §8.4). Neither part is claimed as a certified reinforced-insulation barrier.
- GPIO polarity is identical in VOLT and DRY (active HIGH), so ESPHome configuration does not change with the jumper; the jumper also hard-disconnects the wetting branch in VOLT Mode.
- The FV rail window is derived from datasheet maxima (load regulation ≤11 % + line + ripple); the bleed-only output voltage still wants a bench measurement (commissioning test T-01).
- **Revisit if:** a future revision needs faster inputs than the LM393/K817P8 µs-class path, reinforced-certified isolation components, or a voltage-mode-only/DRY-only simplification.
