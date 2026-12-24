# thread-2relay-2input

Thread-connected controller with two relay outputs for mains loads and two
isolated digital inputs, intended for installation inside a user-supplied
enclosure. Hardware only — no firmware (ESPHome configuration is written
against the GPIO map below).

**Status: ticket 05 (board completion & routing integration)
complete.** All subsystems (power, radio/programming, both Mains
Channels, both Field Inputs) are placed and routed on the one board
inside the provisional 110 × 80 mm outline with the settled edge
topology; ERC/DRC are clean (see Verification). Ticket 05 closes the
creepage/clearance table basis, records the final dimensions/stackup
(explicit 2 oz / 1.6 mm stackup now in the board file), completes the
silkscreen, excludes the GND pour from the mains zone, and measures
every mains spacing boundary: several meet the reinforced targets
(channel↔channel, pour↔mains), others fall short and are recorded
precisely as deviation-register inputs (see Ticket 05 section) — no
reinforced-compliance claim is made. Ticket 06 (close-out) remains.

Original requirement source: `prompt.md`. Domain terms follow `GLOSSARY.md`
(Field Input, Field Common, Mains Channel, Relay Common, Wetting Supply,
VOLT Mode, DRY Mode) and are used unchanged throughout.

## Safety and installation basis (engineering target — not certification)

- The board is designed only for installation, before energisation, inside a
  user-supplied enclosure with inaccessible live parts and cable strain
  relief. Indoor use, pollution degree 2, overvoltage category II, altitude
  ≤ 2000 m, external ambient ≤ 40 °C.
- Mains design basis: 230 V nominal, **250 VAC** design voltage.
- Creepage/clearance follow IEC 62368-1 reinforced-insulation principles for
  the assumptions above, as an engineering target only. **No certification is
  claimed**, and ERC/DRC-clean is never evidence of safety compliance.
- FR-4 material group basis: **Group III worst case** (PTI/CTI not certified
  by the fabricator), unless the fabricator certifies a better group in
  writing. See the creepage checklist item for the resulting numbers.
- **Documented deviations from `prompt.md`** (accepted in the spec, repeated
  here so they cannot be lost): each Mains Channel continuous rating is
  **7 A** (250 VAC resistive / 28 VDC), not 10 A; external overcurrent
  protection of at most 7 A per channel is mandatory; no reinforced-insulation
  claim is made for the relay component itself (1500 VAC dielectric, no
  reinforced rating). PCB traces and terminals are nevertheless sized for
  10 A continuous as margin, so the relay contact is the sole 7 A limiter.
- VIN is 5–24 V DC from benign regulated SELV sources only (vehicle systems
  and long-line surge exposure excluded), with no on-board VIN fuse: external
  supply short-circuit protection is a documented installation assumption.

## Component shortlist (baseline parts, verified 2026-12-23)

Every part below has an exact manufacturer part number checked against the
manufacturer's datasheet (or, for availability only, a distributor listing).
"Verified" means the ratings in the table were read from that datasheet
during ticket 01; values that still need a worst-case calculation in a later
ticket are listed in the calculation checklist, not assumed here.

| Function | Baseline manufacturer part number | Key verified ratings | Package / body size |
|---|---|---|---|
| Radio module | Espressif **ESP32-H2-WROOM-02C** | Thread/BLE (IEEE 802.15.4), PCB antenna, in-package flash, 29 pads at 1.5 mm pitch (datasheet v1.2) | 18 × 20 × 3.2 mm |
| Isolated DC-DC (field-side supply) | Murata **MEJ2S0505SC** | Single 5 V/400 mA (2 W), input 4.5–5.5 V, load regulation typ 8.5 % / max 11 %, isolation test 5.2 kVDC for 1 s (production hi-pot), continuous barrier withstand 2.4 kVDC | SIP-7, 4 fitted pins (1, 2, 5, 7) at 2.54 mm; body 19.65 × 9.8 × 12.65 mm |
| Field Input comparators (×1 dual chip = both inputs) | TI **LM393N/NOPB** | Dual comparator, supply 2–36 V (30 V recommended max), input offset max ±5 mV, input bias max 250 nA, open-collector output sink 16 mA typ, propagation ≈1.3 µs typ | PDIP-8 through-hole |
| Field isolators (×2) | Vishay **K817P8** | Phototransistor optocoupler, DC isolation test voltage 5000 Vrms, CTR bin 8 = 130–260 % at IF = 5 mA | DIP-4 through-hole |
| Mode muxes (×2, one per Field Input) | TI **CD74HC4053DR** | Triple 2-channel mux, Ron typ 45 Ω (design max 250 Ω used), ON leakage ≤1 µA | SOIC-16 |
| Sense-node clamp diodes (×4, BAT54 pair per input) | onsemi **BAT54LT1G** | Dual series Schottky, 30 V | SOT-23 |
| Wetting branch diodes (×2) | Vishay **1N4148** | 100 V switching diode, VF max 1.0 V at 10 mA, IR ≤25 nA (reverse-blocks miswire on the wetting branch) | DO-35 through-hole |
| Jumper Schottky (FV → DRY_EN) | Vishay **1N5819-E3/54** | 40 V, 1 A Schottky; blocks back-feed into the FV rail when the board is unpowered | DO-41 through-hole |
| Field-rail bleed / wetting resistors | Vishay **PR01000109109FA100** (91 Ω, 1 %) bleed; **PR01000103700FA100** (370 Ω, 1 %) ×4 wetting | PR01 series, 1 W axial; codes re-verified against Vishay datasheet 28729 coding (an earlier draft of the 91 Ω code, PR01000109100FA100, decodes to 910 Ω — corrected; the 370 Ω code verified correct). Re-verify suffixes before ordering | Axial through-hole |
| Field-rail clamp zener | Nexperia **BZX55C6V2** | Vz 5.8–6.6 V bounds abnormal FV rise (MEJ2 outlet) | DO-35 through-hole |
| 5 V bus buck-boost/SEPIC | Analog Devices **ADP3050ARZ-R7** (adjustable; tube-packaging equivalent ADP3050ARZ) | Configurable buck/buck-boost/SEPIC, integrated 1 A switch, input 3.6–30 V, peak input 60 V (100 ms), cycle-by-cycle current limiting | SOIC-8 narrow, 3.90 mm wide |
| 3.3 V logic buck | TI **TPS54331DR** | Input 3.5–28 V, 3 A, 570 kHz, adjustable output from 0.8 V reference, cycle-by-cycle current limit | SOIC-8 (D), 4.90 × 6.0 mm |
| USB-leg OR-ing controller | Analog Devices **LTC4412HVIS6#TRPBF** | PowerPath controller for external P-channel MOSFET, operating range 2.5–36 V (40 V max), STAT pin indicates auxiliary (USB) source present | TSOT-23-6 |
| Reverse-polarity FET + USB OR-ing FET (×2) | Infineon **IRF4905PBF** | P-channel, VDS −55 V, RDS(on) max 20 mΩ at VGS = −10 V, VGS ±20 V (gate clamp mandatory at 24 Vin — see checklist) | TO-220AB through-hole |
| USB-C connector | GCT **USB4085-GF-A** | USB 2.0 Type-C receptacle, 16 signal contacts all through-hole + 4 through-hole shell stakes, 5 A / 48 V, 20 000 mating cycles, gold-flash contacts, tape & reel | Body 8.94 wide × 9.17 deep mm, height 3.16 mm (drawing) / 3.46 mm profile (selection guide); shell opening 8.34 × 2.56 mm |
| USB ESD array | Nexperia **PRTR5V0U2X,215** | Dual rail-to-rail ESD diode array for D+/D− plus VBUS diode, VRWM 5.5 V, line capacitance 1 pF typ / 1.5 pF max, IEC 61000-4-2 8 kV contact | SOT143B (2.9 × 1.3 mm) |
| VIN TVS | Littelfuse **SMAJ26A** | Unidirectional TVS, VRWM 26 V (covers 24 V continuous), breakdown 28.9–31.9 V, clamping 42.1 V at 9.5 A, 400 W (10/1000 µs) | DO-214AC (SMA) |
| Relays (×2) | Songle **SRD-05VDC-SL-C** | See relay subsection below | Body 19.2 × 15.6 × 15.8 mm, 5 through-hole pins |
| Relay driver MOSFETs (×2) + USB-only inhibit switches (×2) | Infineon **IRLML6244TRPBF** | N-channel logic-level, VDS 20 V, RDS(on) max 21 mΩ at VGS = 4.5 V and 27 mΩ at VGS = 2.5 V (covers 3.3 V GPIO drive), VGS(th) max 1.1 V, VGS ±12 V | SOT-23 (Micro3) |
| Relay flyback diodes (×2) | Vishay **1N4007-E3/54** | 1000 V / 1 A rectifier, VF max 1.1 V at 1 A | DO-41 (DO-204AL) through-hole |
| Relay status LEDs (×2, red) | Lite-On **LTL-1CHE** | Red diffused 3 mm LED, VF typ 2.0 V at 20 mA, 60° viewing angle | Radial through-hole, Ø3.1 mm, 2.54 mm lead pitch |
| Field Input LEDs (×2, green) + power LED (×1, green) | Lite-On **LTL-1CHG** | Green diffused 3 mm LED, VF typ 2.1 V at 20 mA, 60° viewing angle | Radial through-hole, Ø3.1 mm, 2.54 mm lead pitch |
| VIN screw terminal (2-position) | Phoenix Contact **MKDS 2,5/2-5,08** (order no. 1730395) | 5.08 mm pitch, conductor 0.14–2.5 mm², IEC nominal 24 A / 400 V (III/2), cULus Recognized 10 A / 300 V | Body length 11.62 mm, height 18 mm, 1 solder pin per potential (1.1 × 0.8 mm in Ø1.4 mm hole) |
| Field Input screw terminal (3-position: IN1 / Field Common / IN2) | Phoenix Contact **MKDS 2,5/3-5,08** (order no. 1730405) | Same ratings as above | Same family; overall width ≈15 mm class (pin span 10.16 mm; verify overall width on the Phoenix drawing at footprint stage) |
| Mains Channel screw terminals (3-position ×2: Relay Common / NO / NC) | Phoenix Contact **MKDS 2,5/3-5,08** (order no. 1730405) | Same ratings as above — 10 A / 300 V class covering 0.5–2.5 mm² as required | Same family; overall width ≈15 mm class (verify as above) |
| BOOT / RESET tactile switches (×2) | Omron (Aratas) **B3F-1000** | SPST-NO tactile, 50 mA / 24 VDC, operating force 0.98 N, 4.3 mm plunger, 1×10⁶ cycles | 6 × 6 mm through-hole |
| VOLT/DRY mode jumper header | Samtec **TSW-102-07-G-S** | 1×2 vertical through-hole pin header, 2.54 mm pitch, gold flash | Body 2.54 × 5.08 mm |
| Mode jumper shunt | Harwin **M7581-05** | Open-top jumper socket (shunt) for 2.54 mm headers, 2 positions | — |
| Resistors (series baseline) | Yageo **RC1206FR-07\*** thick-film 1206, 1 %, 0.25 W (example verified: RC1206FR-0710KL, 10 kΩ) | 200 V working, ±100 ppm/°C (≤10 MΩ) | 1206 (3.2 × 1.6 mm) |
| Ceramic capacitors (decoupling baseline) | Murata **GRM21BR71H104KA01L** | 100 nF, X7R, 50 V, ±10 % | 0805 (2.0 × 1.25 mm) |
| Aluminium electrolytic (input-bulk starting baseline) | Nichicon **UHE1H471MHD3** | 470 µF, 50 V, ±20 %, 10 000 h at 105 °C, ripple 1.69 A (105 °C/100 kHz) | Radial Ø16 × 15 mm, 7.5 mm lead pitch |

Notes on the shortlist:

- **Rejected candidate:** Infineon IRLML2502 as relay driver — Infineon's
  product page marks it END OF LIFE. IRLML6244TRPBF replaces it (active).
- **ADP3050 availability/margin flags:** distributor stock for
  ADP3050ARZ-R7 was constrained at one distributor on 2026-12-23 (DigiKey
  listing showed 0 with lead time unavailable; other distributors list
  stock, and the tube-packaging ADP3050ARZ is the same device). The 1 A
  switch-current margin in SEPIC operation at 5 Vin is **thin** and must be
  proven by the ticket-02 power budget; the documented escalation path is a
  higher-current SEPIC (e.g. TI TPS55340, HTSSOP-14) or an external-FET
  controller (e.g. ADI LTC1624, SOIC-8). See calculation checklist.
- **Polarity/clamp note (IRF4905PBF):** at 24 Vin, a simple gate-to-GND
  pull gives −24 V VGS, exceeding the ±20 V rating. The reverse-polarity
  circuit must clamp gate-source (e.g. ~12 V zener gate-source plus gate
  resistor) — schematic design in ticket 02.
- **Passives scope:** the table fixes the baseline *series* and one verified
  exact part number per passive family. Value-specific suffixes (resistor
  values, bulk-ceramic values, and the two converter inductors) are assigned
  in the schematic tickets once the surrounding calculations fix the values;
  no alternate part may be substituted without verifying ratings and
  footprint equivalence and recording it here.
- **Hand-soldering:** through-hole or SOIC/SOT-23/0805–1206 packages
  throughout. Smallest joints are the SOT143B ESD array (1.9 mm pitch) and
  the TSOT-23-6 OR-ing controller — fine-tip, flux-assisted hand soldering.

### Relay baseline: Songle SRD-05VDC-SL-C

Verified against the Songle SRD family datasheet (Form C tables) and LCSC /
JLCPCB listings for the exact orderable variant:

- Exact variant **SRD-05VDC-SL-C**: sealed, high-sensitivity "L" coil, Form C
  (SPDT, 5 pins). LCSC part **C35449** (in stock, ~82 000 pcs seen
  2026-12-23) and JLCPCB part C35449 — availability confirmed.
- Coil: 5 VDC, 70 Ω ±10 %, 71.4 mA nominal, ≈0.36 W; pull-in ≤75 % of nominal
  (≤3.75 V), drop-out ≥10 % (≥0.5 V), maximum allowable 120 % (6.0 V).
  Operate/release times ≤10 ms (distributor listings).
- Contacts (Form C, resistive): **7 A at 240 VAC**, 10 A at 125 VAC,
  **7 A at 28 VDC**; inductive (cos φ = 0.4): 3 A at 120 VAC / 28 VDC.
  Maximum contact voltage 250 VAC / 110 VDC; contact resistance ≤100 mΩ.
- Coil-to-contact dielectric strength **1500 VAC for 1 minute**; no
  reinforced-insulation claim is made for this component (see deviations).
- Body 19.2 × 15.6 × 15.8 mm (LCSC/JLCPCB package data).
- Pin grid (from secondary sources measured against the datasheet drawing —
  **to be re-verified against Songle's official outline drawing and a
  physical sample before the footprint is finalised in tickets 02/03**): the
  two coil pins are 12 mm apart in one column; the Relay Common pin sits
  midway between the coil pins, offset 2 mm outside the coil column; the
  NO and NC pins form a second column 12.2 mm from the coil column. The
  Relay Common pad is therefore only ≈3.5 mm (edge-to-edge) from the coil
  pads, so a single straight slot cannot separate mains from the 5 V coil
  copper — two short slots per relay between Relay Common and the coil pins
  are the planned approach (ticket 03).
- No pin-compatible alternate is pre-approved. If SRD-05VDC-SL-C becomes
  unavailable, an alternate may be used only after verifying contact form,
  coil data (5 V, ≈70 Ω, ≤3.75 V pull-in) and the identical pin grid, and
  recording it here.

## GPIO and interface map

ESP32-H2-WROOM-02C module pins (datasheet v1.2, Table 2). Strapping pins on
ESP32-H2 are **GPIO8, GPIO9 and GPIO25** only (ESP32-H2 series datasheet,
Boot Configurations). GPIO9 must not be used as a general-purpose output.

| Module pin | Signal | GPIO / function | Direction / use |
|---|---|---|---|
| 5 (IO10) | RELAY1_DRV | GPIO10 | Output to Mains Channel 1 driver. HIGH = relay energised. Hardware pull-down at the MOSFET gate (de-energised during boot/reset/programming) |
| 6 (IO11) | RELAY2_DRV | GPIO11 | Output to Mains Channel 2 driver. HIGH = relay energised. Hardware pull-down as above |
| 10 (IO12) | FIELD_IN1 | GPIO12 | Input from Field Input 1 opto-isolator. Active HIGH in both VOLT Mode and DRY Mode |
| 15 (IO22) | FIELD_IN2 | GPIO22 | Input from Field Input 2 opto-isolator. Active HIGH in both modes |
| 8 (IO9) | BOOT | GPIO9 (strapping) | Input only: BOOT tactile switch to GND. Internal weak pull-up gives normal SPI boot; held low at reset = download boot. **Not a general-purpose output** |
| 7 (IO8) | — | GPIO8 (strapping) | Not connected (floating default per datasheet; ignored in normal boot, not driven) |
| 20 (IO25) | — | GPIO25 (strapping, JTAG source) | Tied to 3V3 through a 10 kΩ pull-up so the level is defined at reset (pin has no internal pull). Not a GPIO output. Exact JTAG-source level per series datasheet Table 3-6 to confirm in ticket 02 |
| 21 (RXD0) | UART0_RX | GPIO23 / U0RXD | Unpopulated test pads (with TXD0 and GND; no 3V3 pad — decision recorded below) |
| 22 (TXD0) | UART0_TX | GPIO24 / U0TXD | Unpopulated test pads, serial console |
| 23 (IO26) | USB_D− | GPIO26 / USB_D− | To USB-C connector through ESD array. Not a GPIO |
| 24 (IO27) | USB_D+ | GPIO27 / USB_D+ | To USB-C connector through ESD array. Not a GPIO |
| 2 (EN) | RESET | EN | RESET tactile switch to GND (+ RC per Espressif reference design, ticket 02) |
| 1 (3V3) | +3V3 | Module supply from TPS54331DR buck | Bulk + decoupling capacitance at module |
| 14 (VBAT) | +3V3 | Tied to the 3V3 net (datasheet default: connected to internal 3V3 supply) | — |
| 3, 4, 25, 26, 27, 28 (IO4, IO5, IO3, IO2, IO1, IO0); 11, 12 (IO13, IO14) | — | GPIO4, 5, 3, 2, 1, 0; GPIO13/14 (XTAL_32K_P/N) | Not connected. GPIO4/5 are default pad-JTAG (MTCK/MTDI) — left NC; GPIO13/14 would be the 32 kHz crystal pins — no crystal fitted |
| 9, 13, 29 | GND | Ground | — |
| 16–19 | NC | — | Not connected |

Interface decisions recorded in ticket 01:

- **Programming/recovery:** native USB Serial/JTAG (GPIO26/27) provides
  automatic download; BOOT (GPIO9) and RESET (EN) tactile buttons are
  retained for manual recovery. Whether any external auto-reset circuit is
  required is to be verified against the Espressif reference design in
  ticket 02 (native-USB parts normally need none).
- **UART0 pads:** TX, RX and GND pads only, unpopulated. No 3V3 pad, to
  avoid back-powering confusion (own decision, ticket 01).
- **LEDs are not GPIOs:** relay status LEDs are driven from each relay coil
  circuit, Field Input LEDs from the field side, and the power LED from the
  3.3 V rail — all through series resistors.
- **Relay outputs idle safe:** GPIO10/11 are high-impedance until firmware
  configures them; external gate pull-downs plus the USB-only hardware
  inhibit (below) keep both relays de-energised during boot, reset and
  programming.
- **USB-only relay inhibition (baseline approach):** relay drivers are
  hardware-gated so they cannot energise on USB-only power. Baseline
  mechanism: the OR-ing controller's STAT indication (auxiliary/USB source
  present = VIN absent) drives IRLML6244TRPBF gate-series switches in each
  relay driver gate line. Final topology in ticket 02.

## Placement zones and provisional outline

Board coordinates below: origin at the south-west corner of the outline,
x east (0–110 mm), y north (0–80 mm). Screw terminals sit along the **south
long edge**, grouped VIN → Field Inputs → Mains Channel 2 → Mains Channel 1
with a physical gap/slot between the field group and the mains groups.
USB-C and the radio module sit on the **north long edge**.

Provisional outline derivation (length, west→east along the south edge):
5 mm end margin + 15 mm VIN (2-position) + 5 mm gap + 20 mm Field Inputs
(3-position) + 12 mm gap/slot (Field/mains separation) + 20 mm Mains Channel 2
+ 5 mm gap + 20 mm Mains Channel 1 + 5 mm end margin = 107 mm → **110 mm**
board length with slack. Terminal planning widths include the Phoenix body
(≈15 mm per 3-position block) plus placement margin.

Depth derivation (south→north): terminal strip 0–14 mm (MKDS length
11.62 mm plus edge margin); relay row directly north of the mains terminals
(19.2 mm deep, y ≈14–34); reinforced-creepage buffer ≥5 mm before
low-voltage copper (from y ≈40); converter/logic zone y ≈40–62; north-edge
strip y ≈62–80 for USB-C (9.17 mm deep) and the radio module (20 mm long).
Total **80 mm**. The outline is rectangular with no slots in the outline
itself; isolation slots are internal copper-free slots (ticket 03/04/05).

| Zone | Area (x × y, mm) | Contents |
|---|---|---|
| South terminal strip | x 5–105, y 0–14 | VIN at x 5–20; Field Inputs (IN1 / Field Common / IN2) at x 25–45; **field/mains gap+slot x 45–57**; Mains Channel 2 at x 57–77; Mains Channel 1 at x 82–102 |
| Mains zone (east) | x 57–110, y 0–42 | Both relays (north of their terminals), relay drivers, flyback diodes, mains copper/pours, isolation slots under/between relays, red status LEDs on the low-voltage side of each relay |
| Field zone (west) | x 0–45, y 14–48 | MEJ2S0505SC isolated DC-DC, LM393N comparator, K817P8 isolators ×2, Field Input protection network, green Field Input LEDs, VOLT/DRY jumper near the Field terminals. A north–south isolation boundary (with slot) at x ≈45–50 separates this zone from the mains zone |
| Power-entry zone (south-west) | x 0–25, y 14–38 | SMAJ26A TVS, IRF4905PBF reverse-polarity FET, LTC4412HV + IRF4905PBF USB OR-ing FET, input bulk electrolytic — all close to the VIN screw terminal |
| Converter zone (centre) | x 25–75, y 38–62 | ADP3050ARZ-R7 SEPIC (5 V bus), TPS54331DR buck (3.3 V), inductors and converter capacitors with compact hot loops |
| Logic zone (north-centre) | x 40–85, y 55–80 | 3.3 V decoupling, BOOT/RESET tactile switches, UART0 pads near the module, green power LED |
| USB-C (north edge) | x ≈10–19, y ≈71–80 | USB4085-GF-A, mouth at the north edge; CC resistors and PRTR5V0U2X ESD array immediately inside |
| Radio zone (north-east) | Module x ≈86–104, y ≈60–80+, antenna end overhanging the north outline by ≈3–5 mm | ESP32-H2-WROOM-02C placed per Espressif guidance; **antenna keep-out: no copper or components in the antenna area** (module keep-out plus margin, approx. x 82–110, y 68–80 and beyond the edge at the antenna tip), and an enclosure assumption of **≥15 mm** clearance inside the housing at the antenna |

Target stackup: **2 oz copper, 1.6 mm FR-4, 2 layers** (escalating to
4 layers only if spacing/slot targets, conductor thermal targets, converter
loops or USB routing cannot be met on 2 layers, with any escalation
documented — ticket 05 owns that decision). Zone rectangles above are
planning envelopes and may overlap at boundaries (e.g. the power-entry zone
sits inside the west part of the field-zone rectangle, and the
MEJ2S0505SC straddles the field/logic boundary); the creepage boundaries in
the calculation checklist govern final placement.

Mounting holes: **omitted in the provisional outline** (own decision,
ticket 01). The south corners are occupied by terminals, the north-west by
USB-C and the north-east by the antenna keep-out, so no corner is free
without eroding creepage or keep-out. Ticket 05 may add holes only if a
position proves free without eroding either.

All screw terminals are fixed (non-pluggable) MKDS blocks. Mains terminals
are silkscreened "230V MAINS"; polarity, VOLT/DRY jumper modes and the
7 A / ≤7 A external-protection marking are labelled in the silkscreen
tickets (03–05).

## Calculation checklist

Status key: **basis recorded** = inputs/method fixed in ticket 01, numbers
to be closed in the ticket named. No item below is claimed "proven" yet
except where a datasheet limit is quoted directly.

1. **Power budget (5 V and 24 V input, both relays energised)** — *closed
   for both relays in ticket 03 (see Ticket 03 section); MEJ2 field-side load closed in ticket 04 (see Ticket 04 section): ≤166 mA input at 4.85 V bus / 70 % efficiency, superseding the ≤45 mA allowance below.*
   Loads on the regulated 5 V bus: relay
   coils 2 × 71.4 mA nominal (Songle; budget at 5 V bus tolerance high
   corner too); MEJ2S0505SC input (field-side load: wetting 2 × 5 mA max
   branch + comparator ≈0.4 mA + opto LEDs 2 × 5 mA + Field LEDs ≈2 × 2 mA
   ≈ 25 mA at 5 V field rail → ≤45 mA at the isolated converter input at
   75 % efficiency); TPS54331DR input (ESP32-H2-WROOM-02C supply current —
   **enter max TX/RX figures from the module datasheet electrical table in
   ticket 02** — plus LED/logic loads, ≈0.5 W class). Convert each rail at
   its converter efficiency at Vin = 5 V (worst case for input current,
   SEPIC) and Vin = 24 V. Include the 5 V-bus tolerance effect on relay
   pull-in (≤3.75 V needed at the coil; bus low corner minus driver drops
   must stay comfortably above it — see item 10) and on max coil voltage
   (6.0 V limit vs bus high corner).
2. **ADP3050ARZ-R7 SEPIC switch-current margin** — *ticket 02 (risk item).*
   Peak switch current in SEPIC ≈ Iout·(Vin+Vout)/Vin plus ripple
   allowance; at Vin = 5 V this is ≈2 × Iout. With the item-1 load
   (≈0.35 A typ, ≤0.5 A design), peak switch current approaches the 1 A
   integrated switch rating. Must be calculated with the chosen inductor
   ripple current; if margin is insufficient, escalate per the shortlist
   note (TPS55340 or LTC1624 + external FET) and record the change here.
3. **Thermal** — *closed as an IPC-2221 estimate in ticket 03; bench
   full-load check recommended at ticket 06.* Basis: 55 °C local board ambient
   (enclosure self-heating over 40 °C external), conductor rise ≤25 K at
   7 A through both Mains Channels simultaneously in still air, additionally
   checked at 10 A (margin). Planning estimate (IPC-2221 external-layer
   formula, 2 oz = ≈70 µm copper): ≈1.3 mm trace width for 7 A at 25 K rise,
   ≈2.1 mm for 10 A — use wide tracks/pours ≥ these widths at current
   necks and verify with a full IPC-2152-style calculation at close-out.
   The enclosure must keep local air ≤55 °C or ratings derate; a full-load
   bench thermal check is a recommended builder test (ticket 06).
4. **Creepage/clearance basis** — *ticket 03 records the channel-to-channel
   and coil-to-contact actuals (Ticket 03 section); ticket 05 closes the
   reinforced clearance table value and measures every boundary (Ticket 05
   section): clearance target confirmed at 4.0 mm (conservative envelope,
   see there), creepage 5.0 mm confirmed; several boundaries fall short
   and are deviation-register inputs for ticket 06.* Working voltage
   250 Vrms, pollution degree 2, overvoltage category II, altitude ≤2000 m,
   material Group III worst case (PTI uncertified). IEC 62368-1 Table 17
   (PD2, 250 V, Group IIIa/IIIb) basic creepage = 2.5 mm → **reinforced
   creepage target ≥5.0 mm** (2 × basic) between mains and all SELV/field/
   logic copper, and between mains terminals of different channels as
   applicable. **Clearance: provisional reinforced target ≥4.0 mm** — the
   exact IEC 62368-1 Table 14/15 value for OVC II reinforced at 250 V must
   be verified against the standard before routing (ticket 05). Slots
   ≥1.0 mm wide break the surface path and count toward creepage (verify
   rule at ticket 05). Boundaries: mains↔logic, mains↔field,
   relay coil↔contact (component 1500 VAC test; PCB maximised + slots),
   field↔logic (working voltage ≤≈36 V across the MEJ2S0505SC/K817P8
   barrier; component internal distances and a ≥3 mm layout target govern),
   terminal-to-terminal within/across groups.
5. **Field Input VOLT Mode thresholds/hysteresis** — *closed in ticket 04 (see Ticket 04 section).* Guaranteed
   ON at ≥3.0 V and OFF at ≤1.0 V (stiff source, off-state leakage ≤10 µA
   assumption), divider impedance ≥100 kΩ per input. Worst-case inputs:
   LM393N offset ±5 mV max, bias ≤250 nA max, 1 % divider resistors
   (RC1206FR), and field-rail tolerance (MEJ2S0505SC: input 4.5–5.5 V,
   output load regulation max 11 % — at the light actual load the output
   sits high in range; **record the assumed field-rail window in ticket 04
   and consider a field-side reference (TL431 class) if a rail-derived
   reference cannot guarantee the thresholds**). Hysteresis must keep the
   rising threshold ≤3.0 V guaranteed and the falling threshold ≥1.0 V
   guaranteed, with VOLT-mode loading from the Wetting Supply disconnected
   by the jumper.
6. **Wetting current (DRY Mode)** — *closed in ticket 04 (see Ticket 04 section).* Nominal 5 mA through a
   closed contact, guaranteed ≥3 mA and ≤8 mA over field-rail window and
   component tolerances, **excluding** LED/comparator branch currents
   (separate branches). Derive from the field-rail min/max corners
   (item 5) — the MEJ2 light-load output voltage is a required input
   (datasheet curves or bench measurement, ticket 04).
7. **Loop resistance / leakage guarantees (DRY Mode)** — *closed in ticket 04 (see Ticket 04 section).*
   Guaranteed active at ≤200 Ω loop resistance, guaranteed inactive with
   ≥10 kΩ leakage path. Convert to an input-node voltage window at the
   comparator and prove both corners with the item-5/6 networks.
8. **Miswire survival (DRY Mode)** — *closed in ticket 04 (see Ticket 04 section).* Continuous −24 V to +30 V
   applied to a Field Input in DRY Mode, including with the board
   unpowered, with no damage and no back-feeding of the Wetting Supply.
   Prove worst-case voltage/current/power at every device in the protection
   network (series resistors, clamp diodes, comparator inputs, jumper
   path) in both powered and unpowered states — including clamp current
   flowing into the unpowered field rail / MEJ2S0505SC output stage.
9. **TVS coordination** — *ticket 02.* SMAJ26A clamps at 42.1 V at its full
   9.5 A pulse rating. Downstream limits: ADP3050 peak input 60 V (100 ms)
   — covered; LTC4412HVIS6 abs max supply 40 V — a full-power 10/1000 µs
   pulse would marginally exceed it. Threat model is benign regulated SELV
   (spec excludes vehicle/long-line surges), so expected pulses are far
   below 9.5 A, and trace/series impedance attenuates further; ticket 02
   must re-check this coordination explicitly (options if needed: accept
   with rationale, add series impedance, or re-select). VRWM 26 V covers
   the 24 V maximum continuous input.
10. **Relay drive margins** — *closed in ticket 03 with the assumed
    4.85–5.15 V bus window (divider/ref tolerance; bench verification
    carried).* Coil pull-in ≤3.75 V;
    available = 5 V bus (low corner, ticket-02 budget) minus
    IRLML6244TRPBF drop (71.4 mA × ≤27 mΩ ≈ 2 mV — negligible) minus
    inhibit-switch drop (same device class). Coil maximum 6.0 V vs 5 V bus
    high corner (ADP3050 divider tolerance). Hardware pull-downs keep
    relays de-energised at reset; flyback 1N4007-E3/54 limits drain voltage
    to ≈5 V + 1.1 V ≪ 20 V VDS rating.
11. **Pulse capture** — comparator propagation ≈1.3 µs typ (LM393N) plus
    phototransistor optocoupler switching (µs class) ≪ 1 ms requirement; no
    hardware debounce by design (datasheet-bound, closed).
12. **Isolation component evidence** — *closed in ticket 04 (see Ticket 04 section).* MEJ2S0505SC production hi-pot
    5.2 kVDC/1 s vs continuous barrier withstand 2.4 kVDC (datasheet,
    non-safety barrier application); K817P8 DC isolation test 5000 Vrms.
    Both exceed the ≥1500 V dielectric-withstand evidence requirement with
    the production-test vs continuous-working-voltage distinction recorded;
    actual working voltage across each barrier in service ≤≈36 V
    (requirement: document at ticket 04/06).

## Ticket 04 implementation (Field Inputs, VOLT + DRY)

Topology per input (INi = IN1/IN2 terminal): terminal → Rprot 91 kΩ → sense
tap INi_S → divider Rtop 13 kΩ / Rbot 10 kΩ to FCOM; BAT54 clamp pair at
INi_S to FV/FCOM. One dual LM393N (U7) serves both inputs; one CD74HC4053DR
mux per input (U8/U9) selects the comparator reference side: VOLT (jumper
off, Sn low) compares the divided sense against VREF_V; DRY (jumper on,
Sn high) compares the raw sense tap against VREF_D. Hysteresis Rh = 1 MΩ
from comparator output to the comparator+ mux node. The open-collector
output sinks the K817P8 LED (U10/U11) from FV, and the phototransistor
emitter-follower (collector +3V3, emitter → GPIO node, 10 kΩ pulldown to
GND) presents GPIO12 (IN1) / GPIO22 (IN2) active-HIGH, inactive-LOW in both
modes — identical polarity, no mode-dependent inversion. Status LEDs
(LTL-1CHG) are field-powered branches from FV to the comparator output
(1 kΩ), loading only FV, never the external signal.

Field rail: MEJ2S0505SC output FV (pin 7) / FCOM (pin 5). A 91 Ω PR01 1 W
bleed across FV/FCOM guarantees ≥10 % MEJ2 load (≥40 mA): worst-case minimum
load is 47.9 mA at FV = 4.35 V, so the ticket-01 light-load flag is resolved
by design (bench measurement of the bleed-only output voltage is still
carried to ticket 06). FV design window [4.35, 5.65] V (load regulation
max 11 % + line 1.2 % + ripple); BZX55C6V2 bounds abnormal rise (~5.8–6.6 V).
References derive from FV: VREF_V = 47 kΩ/1.6 kΩ divider (≈0.174 V at
FV = 5 V), VREF_D = 47 kΩ/4.64 kΩ (≈0.449 V at FV = 5 V).

Worst-case calculations (1 % resistors, LM393 Vos ±9 mV over temperature,
Ibias ±250 nA, mux Ron ≤250 Ω, mux leakage ±1 µA, FV corners 4.35/5.65 V;
script iterated to passing margins):

- VOLT: Zin,min = 112.9 kΩ (≥100 kΩ in both modes; the wetting branch is
  jumper-disconnected in VOLT and contributes only PN-diode nA leakage).
  T_rise,max = 2.62 V < 3.0 V guaranteed ON; T_fall,min = 1.36 V at FV low,
  above both 1.0 V guaranteed OFF and the 10 µA × Zin,min = 1.13 V bound.
  At 24 V the divided sense is 1.97–2.14 V against a worst-case common-mode
  limit of 2.35 V at FV = 4.35 V (0.21 V margin).
- Wetting (DRY only, JMP_A → 1N5819 → DRY_EN, 1 kΩ pulldown; per input
  1N4148 → 2 × 370 Ω PR01 in series → terminal): Imin = 3.06 mA (FV low,
  200 Ω loop at max drops), Imax = 6.58 mA (FV high, zero loop), Inom =
  5.27 mA — inside [3, 8] mA excluding LED/comparator branches (separate
  branches from FV).
- DRY guarantees: closed contact at 200 Ω loop stays active with ≥158 mV
  worst-case margin (both FV corners); 10 kΩ leakage stays inactive with
  ≥100 mV margin (FV low) / 267 mV (FV high); open input inactive with
  ≥273 mV margin, all after stacked Vos/Ibias/mux-leakage errors.
- Miswire (continuous, DRY): +30 V powered/unpowered — sense current
  clamped to ≈0 (BAT54 pair), Rprot dissipation ≤9.8 mW, wetting diode
  reverse 24.8 V powered / 30.4 V unpowered (1N4148 100 V rated, ~25 nA).
  −24 V powered — wetting branch forward ≈38.6 mA, ≈0.55 W in each 370 Ω
  PR01 1 W part, ≈52 mW in the diode; sense path clamped (≈6 mW in Rprot).
  −24 V unpowered — ≈13.3 mA via the 1 kΩ DRY_EN pulldown (≈66 mW per
  wetting resistor); the jumper Schottky isolates FV, so no back-feed into
  the MEJ2 output stage. Clamp/FV-rail currents are absorbed by the 91 Ω
  bleed plus the 6.2 V zener.
- FV load budget: max field load ≈100 mA at FV high (bleed 62.7 mA + wetting
  2 × 6.6 mA + opto LEDs + status LEDs + misc); MEJ2 input ≤166 mA at
  4.85 V bus / 70 % efficiency — this supersedes the ticket-01 45 mA MEJ2
  allowance in checklist item 1.

Barrier evidence (measured on the generated board): MEJ2 logic pins 1/2 to
field pins 5/7 pad-edge minimum 5.92 mm, with the 1.2 mm isolation slot
(x 43.05–44.25) on the direct path (creepage pin2→slot 2.36 mm + slot width
1.2 mm + slot→pin5 2.36 mm ≈ 5.9 mm, path around slot ends longer). K817P8
LED-to-phototransistor pad-edge minimum 6.02 mm, slot (x 45.4–46.6) on the
direct path (≈6.0 mm creepage). Dielectric evidence: MEJ2S0505SC production
hi-pot 5.2 kVDC/1 s, continuous barrier withstand 2.4 kVDC (non-safety
barrier); K817P8 DC isolation test 5000 Vrms — both ≥1500 V dielectric
withstanding the requirement, with test withstand distinguished from the
in-service working voltage across each barrier (≤≈36 V: FV window plus
comparator/mux absolute-maximum bounds). Terminals IN1/FCOM/IN2 (J5) sit on
the south edge west of the field/mains gap (x 45–57) with silkscreen
labelling; the VOLT/DRY jumper (J6) is by the field terminals.

Verification status: schematic ERC clean (0 violations). Board DRC clean:
0 violations, 0 unconnected items, sustained across three consecutive
regenerate + check cycles with byte-identical track/via geometry each
cycle (3631 segments, 675 vias; verified by extracted-geometry hash).
Generation is reproducible from `generate_schematic.py` +
`generate_board.py`; routing uses A* over stamped pads/stubs plus
force-flagged manual links for sealed stub-tip pockets (see the
KEEP_MANUAL/FORCE_PAIRS note in the generator).

Remediation summary (the earlier exception list is closed): the board as
first generated carried ~313 DRC violations, root-caused to (a) ~200
planner-forced manual trunks validated only against pads/slots — crossing
and shorting each other — and (b) 61 courtyard overlaps from placement
moves that congested the west field pocket and stamp-sealed A* stub-tip
pockets. Fixes, all in `generate_board.py` (no DRC rule relaxation, no
topology/value/netlist changes): placements re-annealed (0 courtyard
overlaps; all pad pairs ≥0.9 mm checked); forced trunks replaced by
pad-to-pad manual links exact-validated at emission against foreign
pads, isolation slots, board edge and all previously emitted
tracks/vias (a crossing link fails generation loudly), found by
grid search with blocker-deletion rotation for the sealed west-pocket
pairs; U6.2 zone connection set to full (starved-thermal fix). Barrier
geometry unchanged by the re-anneal and re-measured on the final board:
MEJ2 5.92 mm, K817P8 6.02 mm (see above). MEJ2 light-load flag: resolved
by the 91 Ω bleed design (≥47.9 mA worst-case minimum load); bench
measurement still carried to ticket 06.

## Assumptions and decisions taken in ticket 01 (no user input available)

1. **Power architecture:** single OR-ing point at the input rail ahead of
   the SEPIC — USB 5 V enters through the LTC4412HV ideal-diode leg, VIN
   through the reverse-polarity P-FET (whose channel also blocks back-feed
   into the VIN terminal). The SEPIC then regulates the 5 V bus from either
   source, including at exactly 5 Vin. (Ticket 02 owns the final schematic.)
2. **Relay inhibition mechanism:** STAT/power-detect-driven IRLML6244TRPBF
   gate-series switches (baseline; topology ticket 02).
3. **LED colours:** relay status = red (LTL-1CHE), Field Inputs and power =
   green (LTL-1CHG). Only the Field Input colour (green) is spec-mandated.
4. **UART0 pads:** TX/RX/GND only, no 3V3 pad.
5. **GPIO25** tied high via 10 kΩ to 3V3 (defined strapping level);
   **GPIO8** left not-connected.
6. **Terminals:** one Phoenix MKDS 2,5 family for all four groups
   (uniform stocking); planning widths in the outline derivation.
7. **Mounting holes omitted** provisionally (no free corner — see Placement).
8. **Passives:** 1206/0805 SMD resistors/ceramics + through-hole
   electrolytic for hand assembly; value-specific part numbers assigned in
   later tickets.
9. **ADP3050 adjustable version** baselined over the fixed-5 V variant
   (output trim + availability), with the switch-current margin flagged.
10. **Provisional reinforced clearance ≥4.0 mm** labelled provisional until
    the IEC 62368-1 table value is verified in ticket 05 (creepage 5.0 mm
    is table-sourced).

Still unverified (flagged, with owning ticket): SRD pin grid vs official
drawing + physical sample (02/03); ADP3050 switch-current margin (02);
ESP32-H2-WROOM-02C supply-current figures from the datasheet table (02);
converter inductor exact part numbers (02); USB auto-download circuit need
vs Espressif reference design (02); MEJ2 light-load output voltage (04);
reinforced clearance table value (05).

## Ticket 02 implementation (tracer core)

Scripted generation: `generate_schematic.py` emits the single-sheet
schematic (label-wired) and holds the COMP net/pin/footprint table;
`generate_board.py` imports that table, places footprints, and routes
with an exact-geometry A* autorouter (ticket-02 remediation): 0.1 mm
grid, per-width-class uint64 bitmask grids recording which nets' pads,
tracks and vias lie within (0.2 mm design clearance + half widths +
0.005 mm margin) of each cell centre, plus a via-placement mask.
Validated escape stubs (0.3 mm taper) precede routing; there is no
relaxed fallback — generation fails loudly if a net cannot route.
Reproduce with the bundled Python (see Verification below).

Power budget (drafted, close-out ticket to finalise): full-board 5 V bus
design load ≈0.4 A at Vin = 5 V — relay coils 2 × 82.7 mA high corner,
MEJ ≤45 mA, TPS54331 input ≈116 mA at 5 V for the 150 mA 3.3 V radio-peak
design load (ESP32-H2 TX 140 mA @ 20 dBm, RX 26 mA per datasheet v1.2).
Tracer subset (one relay) ≈184 mA. SEPIC (TPS55340) worst-case switch peak
≈1.15 A at Vin = 4.8 V full load vs 5.25 A ILIM minimum (>4× margin).
TPS54331: CDRH103-6R8 inductor (TI example), FB 10 kΩ/3.24 kΩ (3.269 V
typ), compensation per TI Table 7-1 3.3 V row. SEPIC: 500 kHz,
FB 30.9 kΩ/10 kΩ (≈5.03 V typ), MSD1260-223MLD coupled inductor,
COMP network TI-example-scaled (bench loop verification still flagged).

Decisions taken in ticket 02 (no user input available):
- SEPIC escalated ADP3050ARZ-R7 → TI TPS55340PWPR (ADP3050 NRND,
  worst-case switch peak ≈0.9 A vs 1 A nominal at full load/Vin = 5 V
  with unverifiable limit minimum; TPS55340 gives >5× margin).
- TVS reselected SMAJ26A → SMAJ24A (VC 38.9 V @ 10.3 A < LTC4412HV 40 V
  abs-max; residual risk vs TPS55340 VIN 34 V abs-max at full-rated pulse
  documented — benign SELV threat model, pulses far below rating expected).
- OR-ing per LTC4412HV Fig. 2 (VIN primary via IRF4905 Q_P1 + LTC VIN pin;
  USB auxiliary via SENSE + STAT-driven IRF4905), deviating from the
  ticket-01 single-FET baseline which would back-feed via the body diode.
  Separate IRF4905 reverse-polarity FET with BZX55C12 gate clamp (VSG ≈12 V
  at 24 Vin) — actually Q1 with 100 kΩ gate pulldown.
- Relay inhibit: LTC4412HV STAT node drives the auxiliary OR-ing FET gate
  and, via BZX55C5V1 clamp, the gate of a series IRLML6244 in the GPIO10
  path; STAT sink 6–17 µA with 1 MΩ guarantees inhibit-off at USB-only.
- USB auto-download: no external transistors — ESP32-H2 native USB
  Serial/JTAG is host-controllable (datasheet v1.2); GPIO25 tied high via
  10 kΩ selects USB Serial/JTAG with default eFuses; EN pullup + RC +
  RESET button; BOOT = GPIO9 button to GND.
- USB-C footprint: vendored official KiCad USB4085 footprint with signal
  pads reduced 0.70 → 0.6 mm (0.25 mm pad gap at 0.85 pitch, 0.1 mm
  annular ring) and the NC SBU2 (B8) pad removed (CC1 B.Cu track crosses
  its land; SBU unused in this USB2.0-only design). (Remediation note:
  the COMP entry originally referenced the official 0.7 mm-pad footprint
  despite this decision, causing 0.15 mm pad-gap DRC violations; it now
  references the vendored local footprint. Pad size 0.55 mm in the first
  vendored cut gave a 0.075 mm annular ring below the 0.1 mm board-setup
  minimum, hence 0.6 mm.)

Placement (ticket 02 remediation): the ESP32-H2 module was shifted
6 mm east (bx 93 → 99). Its east pad column then ends at bx 108.5,
leaving a 1.5 mm routing channel to the east board edge; the antenna
end overhangs the north outline by ≈3.6 mm (courtyard north edge
by 83.6 vs board edge by 80). The ≈8 mm east shift suggested in the
rev-A close-out is physically impossible: east pads would end at
bx 110.5, off the board. The footprint's own antenna keep-out zone
(fp x −24…24, y −25…−4 → board bx 75–110, by 77+) is stamped into
the router masks and respected (no copper inside; DRC clean).
Other remediation placement changes (all inside the ticket-01 zones):
R12 (80.5,74) → (83.5,74) clears the SW1 courtyard overlap; R13
(106,66) → (105,58.5) avoids overlap with the shifted U4 east column;
D5 (47,49.8) → (46,49.8) opens the C12.2 GND escape pocket.

DRC state (ticket 02 remediation, verified 2026-12-23): ERC 0
violations, DRC 0 violations, 0 unconnected items
(`scripts/check.sh projects/thread-2relay-2input` on the regenerated
board, repeated on a second regeneration). The rev-A baseline was
151 DRC violations + 13 unconnected. Root causes found and fixed in
the generator: (1) manual pre-routes/vias emitted without clearance
checks against pads and each other; (2) 0.25 mm-grid autorouter with
first-wins owner stamps and a relaxed fallback emitting clipping and
crossing tracks; (3) pad-rectangle axis swap double-counting the
footprint rotation (`pad.GetOrientationDegrees()` is already
absolute), transposing every 270° part's pads; (4) J2 COMP entry
pointing at the official 0.7 mm-pad footprint instead of the vendored
local one (0.15 mm pad gaps) — now the local footprint at 0.6 mm pads
(0.25 mm gap, 0.1 mm annular ring); (5) GND stubs skipped on pads
whose only via spots were sealed by unchecked manual routes.
No circuit/netlist changes were needed beyond the J2 footprint
reference. Unverified flags carried forward unchanged:
SEPIC/TPS54331 loop bench verification, SRD pin grid physical-sample
check, MEJ2 light-load output voltage, reinforced-clearance table
value.

## Ticket 03 implementation (second Mains Channel)

Schematic (`generate_schematic.py` COMP table, 81 components): Mains
Channel 2 mirrors Channel 1 exactly — **K2** SRD-05VDC-SL-C, **Q6**
IRLML6244TRPBF STAT-series inhibit switch (gate = STAT_N, drain =
GPIO11, source = DRV2_G), **Q7** IRLML6244TRPBF coil driver (gate =
DRV2_G2 via R20 100 Ω, source = GND, drain = COIL2_B), **R21** 10 kΩ
hardware pull-down on DRV2_G2, **D9** 1N4007-E3/54 flyback (+5V to
COIL2_B), **D10** LTL-1CHE red status LED driven from the coil side
(lit only when energised; R22 330 Ω to +5V), and **J4** MKDS 2,5/3-5,08
3-position terminal (K2_COM / K2_NO / K2_NC). U4 pin 6 changed from NC
to **GPIO11** (HIGH = Relay 2 energised, GPIO map in ticket 01). The
Ch2 LED anode net is named **LED2R_A**, not LED2_A: LED2_A already
exists as the ticket-02 3.3 V power-LED net (D8/R17) and must not be
shorted to a relay LED. All Ch2 parts reuse the Ch1 MPNs; quantities
on the fitted board are now 2 × SRD-05VDC-SL-C, 2 × MKDS 2,5/3-5,08
(mains), 4 × IRLML6244TRPBF (2 drivers + 2 inhibit switches),
2 × 1N4007-E3/54, 2 × LTL-1CHE, and 2 × each of 100 Ω / 10 kΩ / 330 Ω
relay-circuit resistors. No part selection changed.

Placement (all inside the ticket-01 zones): K2 at (60,24), J4 pin 1 at
(62,6.4) on the south terminal edge west of J3 (grouping west→east:
VIN → Field Inputs (T04) → **Ch2 → Ch1** as planned); K1 moved
87 → 89 east so both COM tracks can run 5.5 mm west of their COM pads
while keeping channel-to-channel spacing (below). Both driver clusters
sit in rows **north of the relays** (y 34 south row, west→east per
channel: pull-down, LED resistor, inhibit FET, gate resistor, driver
FET; y 40 north row: vertical LED and horizontal flyback diode).
This relocates the ticket-02 Ch1 cluster off the west side of K1,
where it occupied the K2 relay footprint. C1 (470 µF bulk) moved
(49,21) → (12,40): at its old spot its body/courtyard collided with
K2 and blocked the west approach to the Ch2 zone; the west strip
north of the power-entry zone is free and the field-zone south-east
area is untouched for ticket 04. Courtyard-overlap check on the new
placements: none.

Mains routing (manual pre-routes, validated against pads and slots,
then stamped into the router masks — same discipline as ticket 02):
every COM/NO/NC segment on **both** channels is now **2.2 mm** wide
(Ch1 was 2.0 mm with a 1.6 mm terminal jog; upgraded in this ticket so
both channels share the 10 A sizing basis below). Coil-B current is
carried by manual **0.5 mm B.Cu trunks** from each coil-B pad east
between the coil and contact columns, then north to the driver row;
keepout stamps west and east of each COM pad (between the slots,
y 19.5–28.5) stop the autorouter threading coil branches through the
between-slots corridor next to the COM pad. The +5V bus remains
0.8 mm (≤0.5 A bus load, negligible rise — see thermal note).

Isolation slots: two per relay, **1.2 × 4.0 mm** closed Edge.Cuts
rectangles under each relay body, each centred on a COM-to-coil-pad
midpoint and perpendicular to the COM–coil line, breaking the direct
surface path between Relay Common copper and each coil pad. They are
stamped into every router mask and the via mask with the 0.5 mm
copper-edge clearance (stamp radius = 0.5 + half track width + slot
half width), so stubs, autorouter tracks/vias and the B.Cu GND pour
all keep clear; island removal on the pour stays ALWAYS. Pad-edge to
slot-edge distance is ≈1.0 mm (COM side) to ≈1.9 mm (slot ends) at
the closest points, above the 0.5 mm edge clearance. Creepage
(pad-edge to pad-edge, shortest surface path around the slot
rectangles, 0.05 mm grid estimate): **COM→coil-B 5.26 mm** and
**COM→coil-A 5.19 mm** for both relays, versus direct edge distances
of 3.61 / 3.51 mm without slots — i.e. the slots lift the local
pad-to-pad path above the provisional ≥5.0 mm reinforced-creepage
target. Honest limits, flagged for ticket 05 close-out: the COM
track's west vertical run sits 5.1 mm (edge) from the coil-B pad and
the nearest B.Cu coil-branch segment ≈3.3 mm from the COM pad
annulus; driver-cluster pads sit 1.25 mm+ from the NO pads north of
each relay; and the B.Cu GND pour keeps only its 0.5 mm zone
clearance to mains pads. Those LV-to-mains proximities are **not**
claimed compliant here — ticket 05 owns the reinforced-clearance
table value and final pour/spacing layout. Coil-to-contact direct
pad spacing east column is 9.45 mm (coil-B→NC) / 9.50 mm
(coil-A→NO) edge-to-edge, unaffected by slots.

Channel-to-channel spacing (measured on the generated board,
pad/track copper edge-to-edge): terminal pads J4.3→J3.1 = **12.04 mm**;
relay contact pads ≥10.2 mm; minimum mains-copper distance overall
**6.75 mm** (K2 NC pad to K1 COM track) — above the provisional
≥5.0 mm reinforced-creepage target. Terminal courtyard gap
J4→J3 = 10.0 mm; relay courtyard gap K2→K1 = 8.8 mm.

Power budget, both relays energised (design figures; assumed
efficiencies and the ticket-01 MEJ2 allowance are stated so the
bench loop can replace them):

| 5 V bus load | Current | Basis |
|---|---|---|
| Relay coils ×2 | 164 mA | High corner: bus 5.15 V / coil 63 Ω (−10 %) = 81.7 mA each |
| Relay LEDs ×2 | 18 mA | (5.0 − 2.0 V) / 330 Ω ≈ 9 mA each, only when energised |
| MEJ2S0505SC input (allowance) | ≤45 mA | Ticket-01 allowance; field load closes in ticket 04 |
| TPS54331DR input | ≈120 mA | 3.3 V load 145 mA (ESP32-H2 TX 140 mA design + power LED) = 0.48 W out; buck at assumed 80 % → 0.60 W from the bus |
| **Total 5 V bus** | **≈350 mA (1.73 W)** | Design-rounded to 0.40 A for switch checks below |

SEPIC (TPS55340) input current for that bus load: at **Vin = 5 V**
(assumed 75 % SEPIC efficiency) ≈ **460 mA** (481 mA at the 4.8 V low
corner); at **Vin = 24 V** (assumed 80 %, buck mode) ≈ **90 mA**.
Worst-case switch peak ≈ Iout·(Vin+Vout)/Vin + ripple/2 ≈ 0.8 +
0.11 ≈ **0.9 A** at Vin = 4.8 V / 0.40 A design load (22 µH at
500 kHz ⇒ ≈0.22 A p-p ripple) versus the TPS55340 5.25 A minimum
current limit — >5× margin, consistent with the ticket-02 draft.
TPS54331 input current (≈120 mA) is drawn from the 5 V bus at any
board Vin. On USB-only power the relays are inhibited, leaving
≈165 mA bus load ⇒ ≈220 mA SEPIC input at 5 V, within a standard
500 mA USB source. Relay drive margin: coil voltage at the bus low
corner (assumed 4.85 V window low) minus ≈2 mV driver drop (82 mA ×
27 mΩ max) ≈ 4.85 V ≫ 3.75 V pull-in; bus high corner 5.15 V <
6.0 V coil maximum. The 4.85–5.15 V bus window is an assumed
divider/reference tolerance pending bench loop verification (carried
flag).

Thermal (IPC-2221 external-layer estimate, 2 oz = 69.6 µm copper,
I = 0.048·ΔT^0.44·A^0.725 with A in mil²): width required for
ΔT = 25 K is **1.26 mm at 7 A** and **2.06 mm at 10 A**. The fitted
2.2 mm mains tracks give an estimated **≈10 K rise at 7 A** and
**≈23 K at 10 A** per track — i.e. both channels simultaneously at
the 7 A rating, at the 55 °C local-ambient basis, put conductors at
≈65 °C in this still-air estimate, and the 10 A margin check also
stays within 25 K. Coil tracks (0.5 mm, ≤91 mA) rise <1 K by the
same formula. This is a planning estimate, not a measurement: the
enclosure must keep local air ≤55 °C or ratings derate, relay
contact dissipation at the datasheet 100 mΩ maximum would be ≈4.9 W
per relay at 7 A (typical new-contact resistance is far lower), and
a full-load bench thermal check is recommended (ticket 06). The
MKDS terminals are in the 10 A / 300 V cULus class (ticket 01), so
the relay contact is the sole 7 A limiter, as specified.

Rating labelling and deviation register: each channel is
silkscreened at its terminal with COM/NO/NC pin labels and
**"7A EXT<=7A"** (1.0 mm text, in the copper-free gap south of each
relay), a vertical **"230V MAINS"** (1.3 mm) at the east edge, and
CH1/CH2 medallion labels north of the driver rows — legible at fab
text sizes per the generated board render. Carried into the
deviation register (Safety basis above, repeated here so ticket 03
cannot lose it): **7 A continuous per channel (not 10 A), external
overcurrent protection ≤7 A per channel mandatory and silkscreened,
relay-component reinforced insulation not claimed (1500 VAC
dielectric, no reinforced rating) while PCB coil-to-contact spacing
and slots are maximised as measured above; traces and terminals are
sized for 10 A continuous as margin so the relay contact is the sole
7 A limiter.** Carried flags unchanged: SEPIC/TPS54331 bench-loop
verification, SRD pin-grid check against the official Songle drawing
and a physical sample (footprint remains the ticket-01/02
datasheet-measured grid), MEJ2 light-load output (ticket 04),
reinforced-clearance table value and mains↔logic pour spacing
(ticket 05).

## Ticket 05 implementation (board completion & routing integration)

Final integration audit of the completed board (tickets 01–04
subsystems on one board, south edge VIN → Field Inputs → Ch2 → Ch1,
north edge USB-C west + ESP32-H2 module east). No circuit,
placement, netlist or routing changes were needed or made: track/via
counts are unchanged (3631 segments, 675 vias) and the generator diff
is pour outline + silkscreen + stackup insertion + comments only.
Board changes in this ticket: (1) the B.Cu GND pour now excludes the
south-east mains rectangle (below); (2) an explicit stackup section
was found missing and inserted (below); (3) silkscreen defects found
in the ticket-04 render were fixed (below). Everything else is
measurement and recording.

### Final dimensions and stackup (recorded for ticket 06)

- Outline: **110.0 × 80.0 mm** rectangle (Edge.Cuts x 10–120,
  y 10–90 in KiCad coords; generator constants), no outline slots.
- Layers: **2** (F.Cu/B.Cu).
- Stackup (now explicit in `thread-2relay-2input.kicad_pcb` setup):
  F.Cu 0.07 mm + FR-4 core 1.46 mm + B.Cu 0.07 mm = **1.6 mm** board
  thickness (solder masks 0.01 mm each). Copper is therefore
  **2 oz** as the thermal calculations assume.
- Audit finding: before this ticket the saved board had **no
  `(stackup)` section at all** — `pcbnew.BOARD()` applies KiCad's
  implicit default stackup (1 oz copper) and `Save` writes none, so
  the board file did not record the 2 oz design basis its own
  thermal/creepage calculations assume. The generator now inserts
  the explicit stackup after `board.Save` (fails loudly if KiCad
  ever emits one itself); verified by load/save round-trip (section
  preserved) and by DRC staying clean. Fab ordering must still
  specify 2 oz / 1.6 mm at upload (ticket 06 verifies the export).
- Design rules in effect (Gerber job file, KiCad Default netclass;
  `.kicad_pro` carries no overrides): pad/track clearance 0.2 mm,
  min track 0.2 mm, zone (pour) clearance 0.5 mm, vias 0.8/0.4 mm.
  No rule was relaxed in this ticket (`.kicad_pro` unchanged).

### IEC 62368-1 spacing basis (ticket-01 provisional values resolved)

Basis (unchanged): 250 VAC design voltage, pollution degree 2,
overvoltage category II, altitude ≤2000 m, FR-4 material **Group III
worst case** (PTI uncertified).

- **Creepage:** IEC 62368-1 Table 17 (Table 18 in the 2nd-edition
  numbering): at 250 Vrms, PD2, Group IIIa/IIIb, basic creepage is
  **2.5 mm**; reinforced = 2 × basic = **5.0 mm**. (Cross-checked
  against a 2nd-edition table reproduction: 250 V / PD2 / Group III
  basic 2.5 mm; the 4.0 mm figure in that table is the PD3 column.)
- **Clearance:** 250 V OVC II gives a 2500 Vpk mains transient.
  Procedure 2 (Table 14) steps reinforced impulse up one tier to
  4000 V → **3.0 mm** (PD2). Procedure 1 (Table 10) doubles the
  basic 2500 V clearance (2.0 mm) → **4.0 mm** reinforced. Taking
  the conservative envelope, the reinforced clearance target is
  **≥4.0 mm** — exactly the ticket-01 provisional target, confirmed
  rather than shrunk. Altitude factor 1.00 at ≤2000 m. Creepage
  (5.0) ≥ clearance (4.0), so creepage governs.
- **Slots:** Table O.1 dimension X for PD2 is 1.0 mm; the 1.2 mm
  slots exceed X, so creepage follows the slot contour (around the
  slot ends) while clearance is the line-of-sight distance.

### Measured spacing (final board, scripted)

Method: pcbnew read-back of the generated board — pads modelled
circle-aware (MKDS Ø2.8 mm, relay contacts Ø3.0 mm, coil pins
Ø2.5 mm circles; other pads as oriented rectangles), tracks/vias
exact, B.Cu pour from its filled-polygon edges, layer-aware
(same-surface pairs only); coil↔COM creepage by 0.05 mm grid
shortest path around the slot rectangles pad-edge to pad-edge.
Values are copper-edge to copper-edge minima per boundary.

| Boundary | Measured (mm) | vs 5.0 creepage / 4.0 clearance |
|---|---|---|
| Mains Ch1 ↔ Mains Ch2 | **6.75** | PASS both |
| GND pour (B.Cu) ↔ mains pads | **5.50** | PASS both (ticket-05 exclusion; was 0.5 zone clearance) |
| MEJ2 barrier pads (logic↔field) | 5.92 | (see ticket 04; ≥5.0 class) |
| K817P8 barrier pads (LED↔transistor) | 6.02 | (see ticket 04) |
| Relay COM pad ↔ coil pad, direct | 3.25–3.35 | shortfall (component geometry) |
| Relay COM pad ↔ coil pad, around slot (creepage) | **4.44–4.51** | shortfall ~0.5 vs 5.0 (slots lift path +1.19) |
| Coil-net copper ↔ own relay contacts | 2.75 (Ch1) / 2.88 (Ch2) | shortfall |
| Driver-cluster pads ↔ own NO pad | 1.30 (Ch1) / 1.25 (Ch2) | shortfall (placement proximity) |
| Mains ↔ logic tracks/pads (excl. GND net & pour) | 0.211 | shortfall (DRC-class functional spacing) |
| Mains ↔ GND tracks/vias | 0.250 | shortfall |
| Mains ↔ field copper | 0.250 | shortfall |
| Mains ↔ power-input/USB nets | 0.230 | shortfall |
| GND pour ↔ field copper | 0.50 | zone clearance (field↔logic working ≤36 V; barrier parts above govern) |
| Intra-channel COM/NO/NC mutual | 0.58 (Ch1) / 1.43 (Ch2) | same hazardous circuit, not a SELV barrier (recorded for completeness) |

Honest verdict: **reinforced spacing is not met at board level** —
and cannot be claimed regardless, since the relay component itself
carries no reinforced rating (1500 VAC dielectric, ticket 01/03
deviation). Ticket 05 maximises where low-risk (pour exclusion
above; slots retained) and records the rest as deviation-register
inputs for ticket 06. Lengthening the relay slots (4.0 → 6.0 mm)
was evaluated to lift the slot-path creepage over 5.0 mm and
**reverted**: the longer slot ends cascade through the congested
bx 54–68 manual-link corridor (IN1/IN2/VIN_P/LTC_GATE/COIL2_B links
interact within ~1.2 mm windows; every exact-checked fix regressed
another validated link). The ticket-03 slot-path estimate
(5.19–5.26 mm) used smaller assumed pad geometry; on the actual
Ø3.0/2.5 mm pads the grid re-measurement is 4.44–4.51 mm (direct
3.25–3.35 mm). Slot register (all 1.2 mm wide Edge.Cuts rectangles):
relay slots ×4 at bx 58.89–63.06 / 87.89–92.06, by 19.79–22.16 and
25.78–28.17 (4.0 mm long, rotated); MEJ2 slot bx 43.05–44.25,
by 15.5–24.5; K817P8 slots bx 45.4–46.6, by 27–31 and 34–38.

### Copper sizing, converter loops, layer count

- Mains copper verified in the final layout: every K1/K2 COM/NO/NC
  segment is **2.2 mm** wide on F.Cu (manual pad-to-pad runs,
  terminal jogs included — no necks), **0 vias** on any mains net,
  so no layer-transition bottleneck exists. The 2.2 mm sizing basis
  stands (ticket 03 thermal estimate: ~10 K rise at 7 A, ~23 K at
  10 A, 2 oz).
- Converter loops: SEPIC (U2/L1) and TPS54331 (U3/L2) placements and
  loop geometry are unchanged from tickets 02–04 (generator diff
  touches no placements); no regression (DRC clean).
- **2-layer verdict: target MET by evidence.** The board is 2-layer
  and DRC-clean sustained (below) with compact converter loops and
  clean USB routing; remaining spacing shortfalls are
  component-placement-inherent (relay/driver geometry, ticket-03
  honest limits), not layer-count-caused, so no 4-layer escalation
  is justified.

### Antenna keep-out / ground strategy audit

Scripted check on the final board: **zero** non-module copper items
in the keep-out rectangle bx 75–110, by 77–80, and **0/420** pour
sample points inside it (the module footprint's own keepout zone
plus the router stamps exclude tracks, vias and pour there).
Module pads end at bx 108.5 (1.5 mm routing channel to the east
edge, ticket 02); the antenna overhangs the north outline by
3.6 mm (unchanged, documented deviation — pads cannot leave the
board). Ground strategy near the module is the explicit GND track
tree plus B.Cu pour outside the keep-out; nothing encroaches.

### Silkscreen audit (render + bounding-box verified)

Verified by top-view render (`kicad-cli pcb render`) and
text-bounding-box vs pad/courtyard checks. Defects found in the
ticket-04 silk and fixed in the generator: title across SW2/C30/Q3
(→ north strip, "thread-2relay-2input T05"); "VIN 5-24V" hidden
under Q1 (→ "+VIN 5-24V" + "−" south of J1 at the pin columns);
IN1 on R26's pads and FCOM/IN2 north row (→ all three south of J5);
DRY on R26.1 and bare VOLT/DRY pair reading like a pin selector
(→ "VOLT-OFF"/"DRY-ON" west of J6, jumper state explicit);
CH2 text touching L1.4 (→ "CH1 LED"/"CH2 LED"). Added: "USB-C
PROG" at J2, "BOOT"/"RESET" at SW1/SW2, functional LED identifiers
"IN1" (vertical, west of D19), "PWR" (east of D8), "IN2" (east of
D20). Final state: every terminal labelled by function/polarity,
"230V MAINS" + COM/NO/NC + "7A EXT<=7A" at both mains blocks,
VOLT/DRY modes, all five LED functions identified. Two residual
≤0.25 mm text-bbox/pad-edge slivers remain (IN1 label vs U9 pad
edge, VOLT-OFF vs R46.2 pad edge; glyph strokes sit inside their
bounding boxes, so physical contact is at most tangent) and
footprint-internal silk bounding boxes touch own pads in 29
vendor-outline cases (bounding-box upper bound, not segment-exact)
 — recorded as manufacturing nits, not DRC items. Axial-part 3D
models in the render overstate body coverage vs the physical
footprints; pad/courtyard checks govern.

### Mounting holes

Re-assessed with measured corner candidates (Ø3.2 mm hole,
edge-to-edge distances): SW (4,4): 1.01 mm to F-tracks → no.
SE (106,4): 3.84 mm to J3 pads (< 5.0 creepage target), 1.84 mm to
J3 courtyard, and a single corner hole is not a mounting pattern
anyway → no. NW (4,76): inside J2 pads/courtyard → no. NE (106,76):
inside U4 pads and the antenna keep-out → no. **Omission stands**
(ticket-01 decision confirmed with measurements); no board resize
or subsystem move was made to force holes in.

### Verification (ticket 05)

Three consecutive regenerate + check cycles on the final generator,
each: **ERC Found 0 violations; DRC Found 0 violations, 0
unconnected items** (`scripts/check.sh
projects/thread-2relay-2input`, TCC wrapper per Verification note).
Pour refill is deterministic across cycles (identical DRC-clean
result; track/via counts unchanged at 3631/675). Gerber/drill
export smoke-tested to a scratch directory only (rc 0; job file:
2 layers, 1.6 mm, FR4 stackup) — fab export verification itself is
ticket 06. Carried flags unchanged: SEPIC/TPS54331 bench-loop
verification, SRD pin-grid physical-sample check, MEJ2 bleed-only
output bench measurement, 4.85–5.15 V bus-window bench check.

## Files

- `thread-2relay-2input.kicad_pro` — KiCad 10 project (scaffolded by
  `scripts/new-project.sh`).
- `thread-2relay-2input.kicad_sch` — schematic generated by
  `generate_schematic.py` (ERC-clean).
- `thread-2relay-2input.kicad_pcb` — board generated by `generate_board.py`
  (110 × 80 mm, 2 layers, explicit 2 oz/1.6 mm stackup, both Mains
  Channels and both Field Inputs routed, isolation slots, GND pour
  excluded from the mains zone; ERC/DRC clean, see above).
- `generate_schematic.py` — schematic generator + COMP table (single source
  for nets/pins/footprints).
- `generate_board.py` — reproducible board generation (bundled Python via
  `scripts/lib.sh`; manual pre-routes + grid autorouter).
- `make_custom_footprints.py`, `thread_lib/` — custom/vendored libraries
  (MKDS/MSD1260 footprints, Espressif symbol extract).
- `prompt.md` — original requirements. `GLOSSARY.md` — domain vocabulary.
- `fab/`, `reports/` — generated outputs (git-ignored).

## Verification (ticket 01)

```sh
source scripts/lib.sh
"$(find_bundled_python)" projects/thread-2relay-2input/generate_board.py
./scripts/check.sh projects/thread-2relay-2input
# ERC: Found 0 violations — PASS
# DRC: Found 0 violations, 0 unconnected items — PASS
```

Ticket-02 remediation re-verified the same commands after regenerating
both the schematic and the board from a clean state, twice in a row:
ERC 0, DRC 0 violations, 0 unconnected items on both runs (2026-12-23).

Ticket-03 close-out (2026-12-23) regenerated the schematic
(81 components) and board (both Mains Channels, slots, north driver
rows, C1 relocated) and re-ran `scripts/check.sh
projects/thread-2relay-2input` after the final generator edit:
**ERC Found 0 violations; DRC Found 0 violations, 0 unconnected
items.** A second consecutive regeneration + check was run to confirm
reproducibility of the clean result (see ticket-03 note).
Ticket-05 close-out (2026-12-24) regenerated the board from the final
generator (pour mains exclusion, explicit stackup, completed silk)
and ran three consecutive regenerate + check cycles, each: **ERC
Found 0 violations; DRC Found 0 violations, 0 unconnected items**
(3631 segments / 675 vias every cycle). Spacing/silk/antenna audits
were scripted pcbnew read-backs plus a top-view render (methods and
numbers in the Ticket 05 section); gerber/drill export was
smoke-tested to a scratch directory only.

The schematic generator runs with the system python3
(`generate_schematic.py`); the board generator needs the bundled
python3.9 that can import `pcbnew`.

Environment note: in this agent session `kicad-cli` blocks at startup trying
to read macOS TCC-protected folders (~/Documents, ~/Desktop, ~/Downloads
readdir hangs with no user able to answer the prompt). Checks were therefore
run through the repo's supported `KICAD_CLI` override
(`scripts/lib.sh: find_kicad_cli`) pointing at a wrapper that runs the real
`kicad-cli` under a `sandbox-exec` profile denying read access to those
three folders, so the opens fail fast instead of hanging. This changes
nothing about the design or the ERC/DRC results; in a normal desktop shell
run `scripts/check.sh` directly.
