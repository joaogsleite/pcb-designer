# thread-2relay-2input

Thread-connected controller with two relay outputs for mains loads and two
isolated digital inputs, intended for installation inside a user-supplied
enclosure. Hardware only — no firmware (ESPHome configuration is written
against the GPIO map in §6).

**Status: ticket 06 (documentation & fabrication close-out) complete —
handover.** The board regenerates ERC 0 / DRC 0 / 0 unconnected, the fab
export is generated and verified against the final board (§11–§12), and
this document is the consolidated close-out design record: tickets 01–05
sections are merged into single coherent tables (§8), superseded draft
values are collected in Appendix A, and every deviation and assumption is
stated plainly in the deviation register (§4). **DRC-clean is not safety
compliance**, and several board-level spacing targets are *not* met
(§4/D-03, §8.1) — ticket-05 box 2 ("mains spacing meets targets") remains
deliberately unticked.

Original requirement source: `prompt.md`. Domain terms follow `GLOSSARY.md`
(Field Input, Field Common, Mains Channel, Relay Common, Wetting Supply,
VOLT Mode, DRY Mode) and are used unchanged throughout. Architecture
decisions are recorded as ADRs in `adr/` (§13).

## 1. Safety and installation basis (engineering target — not certification)

- The board is designed only for installation, before energisation, inside a
  user-supplied, tamper-resistant enclosure with inaccessible live parts and
  cable strain relief. Indoor use, pollution degree 2, overvoltage
  category II, altitude ≤2000 m, external ambient ≤40 °C.
- Mains design basis: 230 V nominal, **250 VAC** design voltage.
- Creepage/clearance follow IEC 62368-1 reinforced-insulation principles for
  the assumptions above, as an engineering target only. **No certification
  is claimed**, and ERC/DRC-clean is never evidence of safety compliance.
  No hi-pot, thermal-soak, EMC or certification testing is performed or
  implied by the ERC/DRC results; §10 lists recommended builder bench tests.
- FR-4 material group basis: **Group III worst case** (PTI/CTI not certified
  by the fabricator), unless the fabricator certifies a better group in
  writing. See §8.1 for the resulting numbers.
- VIN is 5–24 V DC from benign regulated SELV sources only (vehicle systems
  and long-line surge exposure excluded), with no on-board VIN fuse: external
  supply short-circuit protection is a documented installation assumption
  (D-06).

## 2. How to regenerate and verify

```sh
source scripts/lib.sh
python3 projects/thread-2relay-2input/generate_schematic.py   # system python3
"$(find_bundled_python)" projects/thread-2relay-2input/generate_board.py
./scripts/check.sh projects/thread-2relay-2input   # ERC + DRC
./scripts/export.sh projects/thread-2relay-2input  # fab/ incl. gerbers.zip
```

Current verified state (2026-12-24, ticket 06): schematic generator emits
129 components; board is 110.0 × 80.0 mm, 2 layers, explicit 2 oz / 1.6 mm
stackup; **ERC Found 0 violations; DRC Found 0 violations, 0 unconnected
items** (3631 track segments / 675 vias, unchanged since ticket 04).
Ticket 05 sustained this across three consecutive regenerate + check cycles;
ticket 06 regenerated both files and re-ran `check.sh` clean before export,
then restored the committed board file (regeneration reorders footprint
records with the process hash seed; track/via geometry is identical —
ticket 04 verified this by extracted-geometry hash).

Environment note: in an agent session `kicad-cli` can block at startup trying
to read macOS TCC-protected folders (~/Documents, ~/Desktop, ~/Downloads).
Checks/exports were therefore run through the repo's supported `KICAD_CLI`
override (`scripts/lib.sh: find_kicad_cli`) pointing at a wrapper running the
real `kicad-cli` under a `sandbox-exec` profile denying those three folders,
so the opens fail fast instead of hanging. This changes nothing about the
design or results; in a normal desktop shell run the scripts directly.

## 3. Board summary (as built)

- **Outline:** 110.0 × 80.0 mm rectangle (Edge.Cuts x 10–120, y 10–90 in
  KiCad coords), no outline slots. Terminal board coordinates below use
  bx/by from the south-west corner (x east 0–110, y north 0–80).
- **Stackup:** 2 layers (F.Cu/B.Cu), explicit in the `.kicad_pcb` setup
  (inserted by the generator after `board.Save`; before ticket 05 the file
  carried no `(stackup)` section and KiCad's implicit 1 oz default applied):
  F.Cu 0.07 mm + FR-4 core 1.46 mm + B.Cu 0.07 mm = **1.6 mm** (masks
  0.01 mm each) — i.e. **2 oz copper**, as the thermal calculations assume.
  Fab ordering must still specify 2 oz / 1.6 mm / 2 layers at upload (§11).
- **Design rules:** KiCad Default netclass, no `.kicad_pro` overrides —
  pad/track clearance 0.2 mm, min track 0.2 mm, zone clearance 0.5 mm,
  vias 0.8/0.4 mm. No rule was relaxed in any ticket.
- **Edge topology:** south long edge, west→east: VIN (J1) → Field Inputs
  (J5: IN1 / Field Common / IN2) → 12 mm field/mains gap+slot →
  Mains Channel 2 (J4) → Mains Channel 1 (J3). North long edge: USB-C (J2)
  west, ESP32-H2 module (U4) east with antenna overhanging the north edge.
  All screw terminals are fixed (non-pluggable) Phoenix MKDS blocks:
  J1 2-position, J5/J3/J4 3-position.
- **Key placements** (final, inside the ticket-01 planning zones): relays
  K2 at (60,24), K1 shifted east to x≈89 so both COM tracks can run south
  while keeping channel spacing; both MOSFET driver clusters in rows north
  of the relays (coil-side logic kept off the mains copper); input bulk
  electrolytic C1 at (12,40) off the Ch2 approach; module shifted east so
  its courtyard north edge is by 83.6 (antenna overhang ≈3.6 mm past the
  by=80 edge) with east pads ending at bx 108.5 (see D-12). The ticket-01
  zone rectangles were planning envelopes; these as-built placements govern.
- **Isolation slots** (all 1.2 mm wide Edge.Cuts rectangles, stamped into
  every router/join mask): relay slots ×4, 1.2 × 4.0 mm under each relay
  (bx 58.89–63.06 / 87.89–92.06, by 19.79–22.16 and 25.78–28.17, centred on
  a COM-to-coil-pad midpoint, perpendicular to the COM–coil line); MEJ2 slot
  bx 43.05–44.25, by 15.5–24.5; K817P8 slots bx 45.4–46.6, by 27–31 and
  34–38. All seven slot rectangles are present in the exported Edge.Cuts
  gerber (verified §11).
- **GND pour:** B.Cu zone with the south-east mains rectangle excluded
  (ticket 05), island removal ALWAYS; pour↔mains pads measured 5.50 mm
  after the exclusion. Mains copper is 2.2 mm F.Cu on every K1/K2 COM/NO/NC
  segment with 0 vias on any mains net.
- **Antenna:** module keep-out (footprint by 77+ strip, bx 75–110) stamped
  into the router masks; scripted audit found zero non-module copper items
  in bx 75–110/by 77–80 and 0/420 pour sample points inside it.
- **Mounting holes: omitted** (D-13, measured corner candidates in §4).
- **Silkscreen:** every terminal labelled by function/polarity, "230V MAINS"
  + COM/NO/NC + "7A EXT<=7A" at both mains blocks, VOLT/DRY modes explicit
  as "VOLT-OFF"/"DRY-ON" at the jumper, USB-C PROG, BOOT/RESET, and all five
  LED functions identified (IN1, IN2, PWR, CH1 LED, CH2 LED). Two residual
  ≤0.25 mm text-bbox/pad-edge slivers and footprint-internal bbox touches
  are recorded as manufacturing nits (D-14).

## 4. Deviation register

This register is the authoritative list. **Category A** items are design
deviations from `prompt.md` or from the §8.1 spacing targets — they are
*not* ERC/DRC violations (DRC is clean at its 0.2 mm-class functional
rules), and DRC-clean must never be read as closing them. **Category B**
items are installation/operating assumptions the design relies on.

### Category A — deviations (requirements/targets not met)

- **D-01 — 7 A channel rating instead of 10 A.** Each Mains Channel is
  rated **7 A continuous** (250 VAC resistive / 28 VDC, SRD structured
  Form C datasheet), not the 10 A requested in `prompt.md` §3. External
  overcurrent protection of at most 7 A per channel is mandatory and is
  silkscreened "7A EXT<=7A" at both mains terminals. PCB traces (2.2 mm,
  2 oz) and MKDS terminals are nevertheless sized for 10 A continuous as
  margin, so the relay contact is the sole 7 A limiter. See ADR-0002.
- **D-02 — Relay-component reinforced insulation not met.** The
  SRD-05VDC-SL-C coil-to-contact dielectric strength is 1500 VAC for
  1 minute with **no reinforced-insulation rating** for the component.
  No reinforced claim is made for the relay component (or, given D-03,
  for the board). Component internal distances govern this boundary;
  PCB slots/spacing are maximised but cannot create a component rating.
- **D-03 — Board-level spacing shortfalls vs the 5.0 mm creepage /
  4.0 mm clearance reinforced targets** (full measured table in §8.1;
  ticket-05 box 2 unticked for exactly this). Shortfalls: relay COM↔coil
  slot-path creepage **4.44–4.51 mm** (direct 3.25–3.35 mm), coil-net
  copper↔own contacts **2.75 (Ch1) / 2.88 (Ch2) mm**, driver-cluster
  pads↔own NO pad **1.25–1.30 mm**, and mains↔logic / mains↔GND
  tracks-vias / mains↔field / mains↔power-USB proximities at DRC-class
  functional spacing (**0.211 / 0.250 / 0.250 / 0.230 mm**). Maximisation
  evidence (what *does* meet target): channel↔channel **6.75 mm PASS**,
  GND-pour↔mains **5.50 mm PASS** after the ticket-05 SE pour exclusion,
  MEJ2 barrier pads 5.92 mm and K817P8 barrier pads 6.02 mm with slots on
  the direct path (§8.4), relay slots retained in the §3 slot register;
  lengthening the relay slots 4.0→6.0 mm was evaluated to lift the
  slot-path creepage over 5.0 mm and reverted (slot ends cascade through
  the congested bx 54–68 manual-link corridor). These proximities are
  component-placement-inherent, not layer-count-caused (D-05).
- **D-04 — USB-only relay inhibition (behaviour).** On USB-only power the
  relays **cannot energise**, even if firmware drives GPIO10/11: the
  LTC4412HV STAT node drives gate-series IRLML6244 switches (Q4/Q6) in
  each relay-driver gate line. This is deliberate (prevents USB-port
  brown-out and guarantees de-energised relays during programming), but
  it is a behaviour deviation from "relays work on any supply": relay
  operation requires external VIN present. Commissioning test T-02.
- **D-05 — 4-layer escalation: NONE.** The 2-layer target is **met** by
  evidence (ticket 05): the board is 2-layer and DRC-clean sustained with
  compact converter loops and clean USB routing; the D-03 shortfalls are
  not layer-count-caused, so no escalation to 4 layers is justified or used.
- **D-12 — Antenna overhangs north only.** The module antenna end
  overhangs the north outline by ≈3.6 mm (courtyard by 83.6 vs edge by 80).
  East overhang is impossible: the module was already shifted east until
  its pads end at bx 108.5; an ≈8 mm further east shift would put pads at
  bx 110.5, off the board. Pads cannot leave the board; the north-only
  overhang plus the stamped keep-out (zero copper, §3) is the layout.
- **D-13 — Mounting holes omitted.** Measured (Ø3.2 mm hole, edge-to-edge):
  SW (4,4) 1.01 mm to F-tracks → no; SE (106,4) 3.84 mm to J3 pads
  (< 5.0 mm creepage target), 1.84 mm to J3 courtyard, and a single hole
  is not a mounting pattern anyway → no; NW (4,76) inside J2 pads/
  courtyard → no; NE (106,76) inside U4 pads and the antenna keep-out →
  no. No board resize or subsystem move was made to force holes in.
- **D-14 — Silkscreen bounding-box slivers (manufacturing nit).** Two
  residual ≤0.25 mm text-bbox/pad-edge slivers remain (IN1 label vs U9 pad
  edge, VOLT-OFF vs R46.2 pad edge; glyph strokes sit inside their bounding
  boxes, so physical contact is at most tangent), and 29 footprint-internal
  silk bounding boxes touch own pads in vendor-outline cases (bbox upper
  bound, not segment-exact). Recorded as nits, not DRC items.

### Category B — assumptions the design relies on (verify at install/bench)

- **D-06 — External supply short-circuit protection.** No on-board VIN
  fuse; VIN comes from a benign regulated SELV source whose own
  short-circuit protection is the installation's responsibility. Vehicle
  systems and long exposed lines (lightning-class surges) are excluded.
- **D-07 — Stiff VOLT sources, ≤10 µA off-state leakage.** The VOLT Mode
  threshold guarantees (ON ≥3.0 V, OFF ≤1.0 V) are proven for stiff
  sources with off-state leakage ≤10 µA (10 µA × Zin,min = 1.13 V bound
  checked in §8.4). A leaky/high-impedance source can sit in the
  undefined band — that is correct behaviour, not a fault.
- **D-08 — Enclosure antenna clearance ≥15 mm.** The pre-energisation
  enclosure must keep at least 15 mm clearance inside the housing at the
  (north-overhanging) antenna and nothing metallic near the keep-out.
  Commissioning test T-09.
- **D-09 — Local ambient ≤55 °C.** Thermal ratings assume 55 °C local
  board ambient (40 °C external + enclosure self-heating allowance).
  Above 55 °C local air the channel ratings derate — verify with the
  full-load soak (T-07) in the as-installed enclosure/airflow.
- **D-10 — Installation basis.** Indoor use only, PD2 / OVCII /
  ≤2000 m altitude / Group III worst-case FR-4 (§1); tamper-resistant
  enclosure, inaccessible live parts and strain relief fitted before
  energisation; Field Inputs are SELV-only (never mains-referenced, e.g.
  rectified 230 V); each Mains Channel externally protected at ≤7 A (D-01).
- **D-15 — Assumed regulated windows (bench-carried).** The 5 V bus is
  assumed to sit in a **4.85–5.15 V** window (TPS55340 divider/reference
  tolerance) and the FV field rail in **[4.35, 5.65] V** (MEJ2 load
  regulation max 11 % + line 1.2 % + ripple). All §8 worst cases are
  computed at these corners; both windows want bench confirmation
  (T-01) along with the SEPIC/TPS54331 loop behaviour.

## 5. Architecture in one paragraph

VIN (5–24 V) enters J1 → SMAJ24A TVS → reverse-polarity P-FET Q1 (gate
clamped ≈12 V by BZX55C12) → VIN_P. USB_VBUS from the edge USB-C (J2, via
PRTR5V0U2X ESD array) is the auxiliary source. VIN is primary and USB
auxiliary into the common VBUS_IN rail through the LTC4412HV OR-ing leg
(Q2 VIN-primary per the datasheet Fig. 2 topology, Q3 USB-auxiliary gated
by STAT) with back-feed prevention both ways. A TPS55340 SEPIC (U2,
500 kHz, coupled MSD1260-223MLD) regulates the 5 V bus across the whole
input range including exactly 5 V; a TPS54331 buck (U3) makes 3.3 V logic.
STAT also drives the USB-only relay inhibit (D-04). Each Mains Channel is
an SRD relay (K1/K2) with an IRLML6244 coil driver + 100 Ω gate resistor +
10 kΩ hardware pull-down (de-energised through boot/reset/programming),
1N4007 flyback, and a coil-side red status LED. Each Field Input is the
isolated comparator front-end of ADR-0003 (MEJ2 FV rail → LM393N + mux →
K817P8 → GPIO), selected VOLT/DRY by the single shared jumper J6.

## 6. GPIO and interface map (as built)

ESP32-H2-WROOM-02C (U4, module pins per datasheet v1.2 Table 2). Strapping
pins are **GPIO8, GPIO9, GPIO25** only. All assignments below were audited
against the generated netlist (COMP table in `generate_schematic.py`).

| Module pin | Signal | Function | As-built use |
|---|---|---|---|
| 5 (IO10) | RELAY1_DRV | GPIO10 | Output via Q4 inhibit switch → R14 100 Ω → Q5 driver gate; HIGH (with VIN present) = Relay 1 energised. Hardware pull-down R15 10 kΩ |
| 6 (IO11) | RELAY2_DRV | GPIO11 | Output via Q6 → R20 → Q7 driver; HIGH (VIN present) = Relay 2 energised. Pull-down R21 |
| 10 (IO12) | FIELD_IN1 | GPIO12 | Input from U10 (K817P8) phototransistor emitter-follower; active HIGH both modes; R44 10 kΩ pull-down to GND |
| 15 (IO22) | FIELD_IN2 | GPIO22 | Input from U11 as above; R45 pull-down |
| 8 (IO9) | BOOT | GPIO9 strapping | **Input only**: SW2 tactile to GND. Never a GPIO output |
| 7 (IO8) | — | GPIO8 strapping | Not connected (floating default; ignored in normal boot) |
| 20 (IO25) | — | GPIO25 strapping (JTAG source) | Tied to 3V3 via R13 10 kΩ (defined level; selects USB Serial/JTAG with default eFuses). Not a GPIO output |
| 21 (RXD0) | UART0_RX | GPIO23/U0RXD | Unpopulated pad TP1 (with TP2 TX, TP3 GND; **no 3V3 pad** — own decision, ticket 01) |
| 22 (TXD0) | UART0_TX | GPIO24/U0TXD | Unpopulated pad TP2, serial console |
| 23 (IO26) | USB_D− | GPIO26/USB_D− | To J2 via U5 ESD array. Not a GPIO |
| 24 (IO27) | USB_D+ | GPIO27/USB_D+ | To J2 via U5. Not a GPIO |
| 2 (EN) | RESET | EN | SW1 tactile to GND + R12 10 kΩ pull-up + C22 1 µF RC |
| 1 (3V3), 14 (VBAT) | +3V3 | Module supply | From TPS54331 buck; bulk C14/C15/C20 + decoupling at module |
| 3,4,25–28 (IO0–IO5); 11,12 (IO13/14 XTAL) | — | GPIO0–5, 13/14 | Not connected; no 32 kHz crystal fitted |
| 9,13,29 | GND | Ground | — |
| 16–19 | NC | — | Not connected |

Interfaces: twin CC1/CC2 5.1 kΩ pull-downs (R18/R19) for USB-C source
detection; LEDs are **not** GPIOs (relay LEDs from the coil circuits,
Field LEDs from FV, power LED D8/R17 from 3.3 V).

## 7. Component selection, BOM audit and datasheet verification

**Extraction method (ticket 06, scripted — nothing hand-invented):** the
COMP table in `generate_schematic.py` was parsed programmatically
(129 components) and cross-checked against the exported schematic BOM
(`fab/bom.csv`, 129 rows) and placement file (`fab/placement.csv`, 126
rows = 129 minus the three unpopulated UART pads TP1–TP3, all top side).
Key quantities agree everywhere: 2× SRD-05VDC-SL-C, 1× MKDS 2,5/2-5,08
(J1 VIN), 3× MKDS 2,5/3-5,08 (J3+J4 mains, J5 field), 4× IRLML6244TRPBF
(Q4–Q7: 2 drivers + 2 inhibit switches), 3× IRF4905PBF (Q1 reverse, Q2 VIN
primary, Q3 USB auxiliary — the ticket-01 "×2" baseline became ×3 as built,
Appendix A), 1× MEJ2S0505SC, 2× K817P8, 4× BAT54LT1G, 1× ESP32-H2-WROOM-02C,
1× TPS55340PWPR, 1× TPS54331DR, 1× LTC4412HVIS6#TRPBF, 1× SMAJ24A,
2× CD74HC4053DR, 1× LM393N/NOPB, 4× 370 Ω + 1× 91 Ω PR01 axials (corrected
codes below), 2× LTL-1CHE, 3× LTL-1CHG (2 field + 1 power).

**Alternates: none pre-approved.** Every line below is the single
pre-verified part. A substitute may be used only after verifying ratings,
coil data where applicable, and footprint equivalence, and recording the
change here. (The rejected IRLML2502 driver is end-of-life; the rejected
ADP3050 SEPIC and SMAJ26A TVS are superseded — Appendix A.)

### 7.1 Datasheet-verification table (exact MPNs, audited vs the generated BOM)

| Function (refs) | Manufacturer part number | Key verified ratings / limits used in §8 | Verification status |
|---|---|---|---|
| Relays (K1,K2) | Songle **SRD-05VDC-SL-C** (LCSC/JLCPCB C35449) | Form C: **7 A @ 240 VAC / 7 A @ 28 VDC resistive**, 10 A @ 125 VAC, 3 A inductive (cos φ 0.4); max contact 250 VAC/110 VDC; contact R ≤100 mΩ; coil 5 V, 70 Ω ±10 %, 71.4 mA, pull-in ≤3.75 V, max 6.0 V; coil↔contact dielectric **1500 VAC/1 min, no reinforced rating** | Structured datasheet + listings verified (ticket 01). **Pin grid NOT re-verified** vs official Songle outline drawing/physical sample — carried flag (T-08) |
| Radio (U4) | Espressif **ESP32-H2-WROOM-02C** | Thread/BLE (802.15.4), PCB antenna; TX 140 mA @ 20 dBm, RX 26 mA (datasheet v1.2 electrical table, ticket 02) | Verified (tickets 01–02) |
| VIN terminal (J1) | Phoenix **MKDS 2,5/2-5,08** (ord. 1730395) | 10 A/300 V cULus class, IEC 24 A/400 V III/2, 0.14–2.5 mm² | Verified (ticket 01); overall-width drawing check carried |
| Field + mains terminals (J5,J3,J4) | Phoenix **MKDS 2,5/3-5,08** (ord. 1730405) ×3 | Same ratings as J1 — 10 A/300 V class covers 0.5–2.5 mm² | Verified (ticket 01); overall-width drawing check carried |
| Isolated DC-DC (U6) | Murata **MEJ2S0505SC** | 5 V/400 mA, in 4.5–5.5 V, load reg ≤11 %; production hi-pot 5.2 kVDC/1 s, continuous barrier withstand 2.4 kVDC (non-safety) | Verified (tickets 01/04); bleed-only output bench carried (T-01) |
| Opto isolators (U10,U11) | Vishay **K817P8** ×2 | DC isolation test 5000 Vrms; CTR bin 8: 130–260 % @ IF 5 mA | Verified (tickets 01/04) |
| Comparators (U7) | TI **LM393N/NOPB** ×1 dual | 2–36 V supply; Vos max ±5 mV (±9 mV over temp used in §8.4); Ibias ≤250 nA; sink ≈16 mA typ; ≈1.3 µs typ | Verified (tickets 01/04) |
| Mode muxes (U8,U9) | TI **CD74HC4053DR** ×2 | Ron typ 45 Ω (design max 250 Ω); ON leakage ≤1 µA | Verified (tickets 01/04) |
| SEPIC (U2) | TI **TPS55340PWPR** | HTSSOP-14, 500 kHz design; ILIM min 5.25 A; FB divider 30.9 kΩ/10 kΩ (≈5.03 V typ); VIN abs-max 34 V (TVS residual, §8.2) | Verified (ticket 02, supersedes ADP3050). **Loop bench check carried** (T-01) |
| 3.3 V buck (U3) | TI **TPS54331DR** | 3.5–28 V in, 3 A, 570 kHz, 0.8 V ref; FB 10 kΩ/3.24 kΩ → 3.269 V typ per TI Table 7-1 | Verified (tickets 01–02). **Loop bench check carried** (T-01) |
| OR-ing (U1) | ADI **LTC4412HVIS6#TRPBF** | 2.5–36 V operating, 40 V max; STAT sink 6–17 µA (1 MΩ R2 to VBUS_IN guarantees inhibit-off, USB-only) | Verified (ticket 02) |
| P-FETs (Q1–Q3) | Infineon **IRF4905PBF** ×3 | P-ch, −55 V, RDS(on) ≤20 mΩ @ −10 V, VGS ±20 V — gate clamp BZX55C12 mandatory at 24 Vin | Verified (tickets 01–02) |
| N-FETs (Q4–Q7) | Infineon **IRLML6244TRPBF** ×4 | N-ch logic-level, 20 V, RDS(on) ≤21 mΩ @ 4.5 V / ≤27 mΩ @ 2.5 V, Vth ≤1.1 V, VGS ±12 V | Verified (tickets 01/03); IRLML2502 rejected (EOL) |
| USB-C (J2) | GCT **USB4085-GF-A** | USB 2.0 Type-C, 5 A/48 V, 20 000 cycles; vendored footprint: signal pads 0.6 mm (0.25 mm gap, 0.1 mm annular ring), NC SBU2 pad removed (unused, CC track crosses its land) | Verified (tickets 01–02) |
| ESD array (U5) | Nexperia **PRTR5V0U2X,215** | VRWM 5.5 V, Cline 1 pF typ/1.5 pF max, IEC 61000-4-2 8 kV contact | Verified (ticket 01) |
| VIN TVS (D1) | Littelfuse **SMAJ24A** | VRWM 24 V (24 V max continuous input); clamp 38.9 V @ 10.3 A < LTC4412HV 40 V abs-max | Verified (ticket 02, supersedes SMAJ26A) |
| Inductors (L1,L2) | Coilcraft **MSD1260-223MLD** (22 µH coupled SEPIC); **CDRH103-6R8** (6.8 µH, TPS54331 TI example) | SEPIC ripple basis 0.22 A p-p @ 500 kHz used in §8.2 | Exact MPNs in COMP (ticket 02) |
| LEDs | Lite-On **LTL-1CHE** ×2 red (relay); **LTL-1CHG** ×3 green (2 field + PWR) | VF typ 2.0 V red / 2.1 V green @ 20 mA, Ø3 mm radial | Verified (ticket 01) |
| Tactile (SW1,SW2) | Omron **B3F-1000** ×2 | 50 mA/24 VDC, 0.98 N, 4.3 mm plunger, 6×6 mm THT | Verified (ticket 01) |
| Jumper (J6) | Samtec **TSW-102-07-G-S** + Harwin **M7581-05** shunt (accessory, not a PCB component — order 1 with the board) | 1×2 header, gold flash | Verified (ticket 01) |
| Diodes | Vishay **1N4007-E3/54** ×2 (1000 V/1 A flyback); **1N5819-E3/54** ×1 (40 V/1 A jumper Schottky); onsemi **BAT54LT1G** ×4 (30 V dual clamp); Nexperia **BZX55C6V2** ×1 (FV clamp), **BZX55C12** ×1 (Q1 gate clamp), **BZX55C5V1** ×1 (STAT clamp), all DO-35 | As sized per-function in §8 | Verified (tickets 01/02/04); **1N4148 ×2** (D12/D13 wetting diodes, 100 V, VF ≤1.0 V @ 10 mA, IR ≤25 nA) uses the COMP generic value "1N4148" (Vishay baseline) — confirm order suffix at purchase; **B340B** (D4) / **B340A-13-F** (D5) are the COMP values for the SEPIC/TPS54331 diodes — manufacturer suffixes were not recorded in tickets 01–05, confirm at purchase |
| PR01 axials | Vishay **PR01000109109FA100** (91 Ω, 1 %, R33 bleed) ×1; **PR01000103700FA100** (370 Ω, 1 %, R29–R32 wetting) ×4 | PR01 series 1 W axial; codes re-verified vs Vishay datasheet 28729 coding in ticket 04 (earlier draft PR01000109100FA100 decodes to 910 Ω — corrected; 370 Ω code verified correct). Re-verify suffixes before ordering | Verified (ticket 04 remediation) |
| Input bulk (C1) | Nichicon **UHE1H471MHD3** baseline | 470 µF, 50 V, ±20 %, Ø16 mm radial, 7.5 mm lead pitch (matches footprint) | Baseline verified (ticket 01); body height vs enclosure is a fit-at-assembly check |
| Resistors (SMD) | Yageo **RC1206FR-07\*** thick-film 1206, 1 %, 0.25 W (200 V, ±100 ppm/°C ≤10 MΩ) — 41 fitted: 100 Ω×2, 330 Ω×2, 470 Ω, 1 kΩ×5, 1.6 kΩ, 2.2 kΩ, 3.24 kΩ, 4.64 kΩ, 5.1 kΩ×2, 10 kΩ×10, 13 kΩ×2, 29.4 kΩ, 30.9 kΩ, 47 kΩ×2, 56.2 kΩ, 91 kΩ×2, 95.3 kΩ, 100 kΩ, 133 kΩ, 1 MΩ×3 | Value-specific suffix per Yageo coding (verified example: 10 kΩ = RC1206FR-0710KL); 1 % tolerance is the §8.4 design basis | Series + coding verified (ticket 01); confirm each suffix at order |
| Capacitors (SMD) | Murata **GRM21BR71H104KA01L** baseline (100 nF, X7R, 50 V, 0805; 1206 placements use the GRM31-class equivalent) — fitted: 100 nF×13, 47 nF, 10 nF, 1000 pF, 100 pF, 47 pF, 1 µF, 2.2 µF, 10 µF×5, 22 µF×2, 47 µF×2 (0805/1206 per COMP footprint) | 50 V class covers every node voltage on this board (max ≈29 V at the SEPIC coupling cap) | Series baseline verified (ticket 01); confirm value suffix + voltage at order |

**LCSC numbers (BOM `LCSC` column).** Every `COMP` entry in
`generate_schematic.py` now carries an `lcsc` field, emitted as a hidden
schematic property; the exported BOM groups by Value+Footprint+LCSC.
**58 of 65 distinct purchasable parts (114 of 126 fitted refs) have a
verified LCSC `C…` number** — each checked against its LCSC product page
(manufacturer, MPN, package and key specs) on 2026-12-24. Generic passives
resolve to concrete listings in the baseline series above: SMD resistors
are Yageo RC1206FR-07 (±1 %, 250 mW, 1206) per value; SMD capacitors are
Murata GRM21B/GRM31 or Samsung equivalents (0805 50 V X7R/C0G; 1206 bulk
10 µF 50 V X5R, 22 µF/47 µF 25 V X5R, 2.2 µF 50 V X7R); C1 is the Nichicon
UHE1H471MHD3 baseline. Recorded non-identical-but-verified listings:
BZX55C5V1/C6V2/C12 and 1N4148 as the Vishay `-TAP` (ammo-pack) variants of
the same JEDEC parts (Vz, 500 mW, DO-35 verified on the listing), B340B as
DIODES B340B-13-F (SMB), and CDRH103-6R8 as the Sumida full orderable
CDRH103RNP-6R8NC-B. Several verified listings showed low/zero LCSC stock
at verification (e.g. LTC4412HVIS6#TRPBF: 1 pc, UHE1H471MHD3: 8 pc,
LTL-1CHE/LTL-1CHG and MKDS 3P: 0 pc, some Yageo E96 values: 0 pc) —
confirm stock when ordering; the number identifies the part regardless.

Parts **left blank** (no verified exact LCSC listing; source by MPN or
consign — a blank here is a documented exception, never a guess):

- **U4 ESP32-H2-WROOM-02C** — not listed on LCSC (only the footprint-
  incompatible ESP32-H2-MINI-1 modules and the bare ESP32-H2FH4 SoC are).
- **U6 MEJ2S0505SC** — the Murata part is not listed on LCSC (only a
  YLPTEC clone listing under the same name was found; not recorded).
- **U8, U9 CD74HC4053DR** — TI part not listed on LCSC under this MPN
  (only a clone 74HC4053DRG listing found; not recorded).
- **U10, U11 K817P8** — no LCSC listing found; major distributors list
  K817P8 as obsolete — last-time-buy / source by MPN and watch SLS (§10).
- **L1 MSD1260-223MLD** — Coilcraft part not listed on LCSC.
- **R29–R33 PR01 axials (370 Ω ×4, 91 Ω)** — the design-basis 1 % FA100
  codes are not listed on LCSC (PR01 appears only in ±5 % JR500 variants;
  91 Ω found, 370 Ω not). Left blank rather than silently downgrade the
  tolerance; source by MPN, or accept ±5 % only after a design review.
- **TP1–TP3** — unpopulated test pads, not purchasable parts.

An LCSC number only enables JLCPCB matching: it does **not** make a THT
part wave/handsolder-eligible at JLCPCB. This board remains hand-assembled
(next paragraph); consigned/THT parts above are sourced by the exact MPNs
in the table above.

Hand-soldering throughout (THT/SOIC/SOT-23/0805–1206); smallest joints are
the SOT143B ESD array and TSOT-23-6 OR-ing controller — fine-tip,
flux-assisted. All 126 placed components are on the top side (the board
fabricates as a conventional 2-layer hand-assembly board; JLCPCB SMT
assembly is out of scope and would additionally need a BOM/CPL with
supplier part numbers).

## 8. Consolidated worst-case calculations

Inputs are stated with each result. Where ticket drafts conflict with the
finalised tickets, the numbers below are the finalised ones and the
superseded values are listed in Appendix A.

### 8.1 Creepage/clearance basis and measured boundaries

Basis (unchanged since ticket 01, closed in ticket 05): 250 Vrms working
voltage, PD2, OVC II, altitude ≤2000 m (factor 1.00), FR-4 Group III worst
case. IEC 62368-1 Table 17 (Table 18, 2nd ed.): 250 V/PD2/Group III basic
creepage 2.5 mm → **reinforced creepage target ≥5.0 mm**. Clearance: 250 V
OVC II = 2500 Vpk transient; Procedure 2 (Table 14) steps reinforced
impulse to 4000 V → 3.0 mm, Procedure 1 (Table 10) doubles the basic
2.0 mm → **4.0 mm**; conservative envelope **reinforced clearance target
≥4.0 mm** (the ticket-01 provisional target, confirmed — not shrunk).
Creepage (5.0) ≥ clearance (4.0), so creepage governs. Slots: Table O.1
dimension X for PD2 = 1.0 mm; the 1.2 mm slots exceed X, so creepage
follows the slot contour while clearance is line-of-sight. Boundaries:
mains↔logic, mains↔field, relay coil↔contact (component 1500 VAC test;
PCB maximised + slots), field↔logic (working voltage ≤≈36 V across the
MEJ2/K817P8 barrier; component internal distances + layout govern),
terminal-to-terminal within/across groups.

Method (ticket 05, scripted pcbnew read-back of the generated board):
pads modelled circle-aware (MKDS Ø2.8 mm, relay contacts Ø3.0 mm, coil
pins Ø2.5 mm), tracks/vias exact, B.Cu pour from filled-polygon edges,
layer-aware; coil↔COM creepage by 0.05 mm grid shortest path around the
slot rectangles, pad-edge to pad-edge. Copper-edge to copper-edge minima.

| Boundary | Measured (mm) | vs 5.0 creepage / 4.0 clearance |
|---|---|---|
| Mains Ch1 ↔ Mains Ch2 | **6.75** | PASS both |
| GND pour (B.Cu) ↔ mains pads | **5.50** | PASS both (ticket-05 exclusion; was 0.5 zone clearance) |
| MEJ2 barrier pads (logic↔field) | 5.92 | ≥5.0 class (slot on direct path; §8.4) |
| K817P8 barrier pads (LED↔transistor) | 6.02 | ≥5.0 class (slot on direct path; §8.4) |
| Relay COM pad ↔ coil pad, direct | 3.25–3.35 | shortfall (component geometry) |
| Relay COM pad ↔ coil pad, around slot (creepage) | **4.44–4.51** | shortfall ~0.5 vs 5.0 (slots lift path +1.19) |
| Coil-net copper ↔ own relay contacts | 2.75 (Ch1) / 2.88 (Ch2) | shortfall |
| Driver-cluster pads ↔ own NO pad | 1.30 (Ch1) / 1.25 (Ch2) | shortfall (placement proximity) |
| Mains ↔ logic tracks/pads (excl. GND net & pour) | 0.211 | shortfall (DRC-class functional spacing) |
| Mains ↔ GND tracks/vias | 0.250 | shortfall |
| Mains ↔ field copper | 0.250 | shortfall |
| Mains ↔ power-input/USB nets | 0.230 | shortfall |
| GND pour ↔ field copper | 0.50 | zone clearance (field↔logic working ≤36 V; barrier parts govern) |
| Intra-channel COM/NO/NC mutual | 0.58 (Ch1) / 1.43 (Ch2) | same hazardous circuit, not a SELV barrier (recorded for completeness) |

Verdict: **reinforced spacing is not met at board level**, and cannot be
claimed regardless (relay component unrated, D-02). Maximisation evidence
and the reverted 6 mm slot evaluation are in D-03. The ticket-03 slot-path
estimate (5.19–5.26 mm) used smaller assumed pad geometry and is superseded
by the 4.44–4.51 mm grid re-measurement on the actual Ø3.0/2.5 mm pads
(Appendix A). Terminal/pad spacing for context (ticket 03, pad/track
edge-to-edge): terminal pads J4.3→J3.1 = 12.04 mm; relay contact pads
≥10.2 mm; coil-to-contact east column 9.45/9.50 mm — the failing
boundaries are the LV-copper proximities in the table above, not
channel-to-channel.

### 8.2 Power budget (single authoritative table; both relays energised)

Assumed efficiencies are stated so bench measurement can replace them;
the MEJ2 input figure is the ticket-04 worst case, superseding the
ticket-01/02/03 45 mA allowance (Appendix A).

| 5 V bus load | Current | Basis |
|---|---|---|
| Relay coils ×2 | 164 mA | High corner: bus 5.15 V / coil 63 Ω (−10 %) = 81.7 mA each |
| Relay LEDs ×2 | 18 mA | (5.0 − 2.0 V) / 330 Ω ≈ 9 mA each, only when energised |
| MEJ2S0505SC input | ≤166 mA | Ticket-04 worst case (§8.4): ≈100 mA field load at FV high, converter at 4.85 V bus / 70 % |
| TPS54331DR input | ≈120 mA | 3.3 V load 145 mA (ESP32-H2 TX 140 mA design + power LED) = 0.48 W out; buck at assumed 80 % |
| **Total 5 V bus** | **≈467 mA (2.34 W)** | Design-rounded ≈0.47 A |

SEPIC (TPS55340) input current for that bus load: at **Vin = 5 V**
(assumed 75 % efficiency) ≈ **623 mA** (649 mA at the 4.8 V low corner);
at **Vin = 24 V** (assumed 80 %, buck mode) ≈ **122 mA**. Worst-case
switch peak ≈ Iout·(Vin+Vout)/Vin + ripple/2 ≈ 0.96 + 0.11 ≈ **1.07 A**
at Vin = 4.8 V / 0.47 A design load (22 µH at 500 kHz ⇒ ≈0.22 A p-p
ripple) versus the TPS55340 5.25 A minimum current limit — ≈5× margin.
(The ticket-02 draft numbers — ≈0.4 A bus with the 45 mA MEJ2 allowance
and ≈1.15 A peak at 4.8 V — are superseded by this table.)

Relay drive margins: coil voltage at the bus low corner (assumed 4.85 V,
D-15) minus ≈2 mV driver drop (82 mA × 27 mΩ max) ≈ 4.85 V ≫ 3.75 V
pull-in; bus high corner 5.15 V < 6.0 V coil maximum; flyback
1N4007-E3/54 limits drain voltage to ≈5 V + 1.1 V ≪ 20 V VDS.
Hardware pull-downs (R15/R21) keep relays de-energised at reset.

USB-only load (relays inhibited, D-04): coils + relay LEDs off ⇒
166 + 120 = **286 mA bus** ⇒ SEPIC input ≈ **381 mA at 5 V** (75 %) —
within a standard 500 mA USB source (bench-check T-02). No external
auto-reset transistors are fitted: ESP32-H2 native USB Serial/JTAG is
host-controllable with default eFuses and GPIO25 tied high (ticket 02,
verified against datasheet v1.2).

TVS coordination: SMAJ24A clamps at 38.9 V at its full 10.3 A pulse
rating — below the LTC4412HV 40 V abs-max, but above the TPS55340 VIN
34 V abs-max at a full-rated pulse. The threat model is benign regulated
SELV (vehicle/long-line surges excluded, D-06), so expected pulses are far
below 9.5–10.3 A and trace/series impedance attenuates further; this
residual is accepted with that rationale (ticket 02). VRWM 24 V covers
the 24 V maximum continuous input.

### 8.3 Thermal (single statement)

IPC-2221 external-layer estimate, 2 oz (69.6 µm) copper,
I = 0.048·ΔT^0.44·A^0.725: width required for ΔT = 25 K is **1.26 mm at
7 A** and **2.06 mm at 10 A**. The fitted **2.2 mm** mains tracks
(every COM/NO/NC segment, both channels, no necks, 0 vias on mains nets)
give an estimated **≈10 K rise at 7 A** and **≈23 K at 10 A** — both
channels simultaneously at the 7 A rating, at the 55 °C local-ambient
basis (D-09), put conductors at ≈65 °C in this still-air estimate, and
the 10 A margin check also stays within 25 K. Coil tracks (0.5 mm,
≤91 mA) rise <1 K; the 0.8 mm +5 V bus (≤0.47 A) rise is negligible.
This is a planning estimate, not a measurement: relay contact
dissipation at the datasheet 100 mΩ maximum would be ≈4.9 W per relay at
7 A (typical new-contact resistance is far lower), the enclosure must
keep local air ≤55 °C or ratings derate (D-09), and the full-load bench
thermal soak is commissioning test T-07. MKDS terminals are in the
10 A/300 V cULus class, so the relay contact is the sole 7 A limiter.

### 8.4 Field Inputs (VOLT + DRY) — consolidated worst cases

Topology per input (INi terminal): Rprot 91 kΩ → sense tap INi_S →
divider Rtop 13 kΩ / Rbot 10 kΩ to FCOM; BAT54 clamp pair at INi_S to
FV/FCOM. One dual LM393N (U7) serves both inputs; one CD74HC4053DR mux
per input (U8/U9) selects the comparator reference side: VOLT (jumper
off, DRY_EN low) compares the divided sense against VREF_V; DRY (jumper
on, DRY_EN high) compares the raw sense tap against VREF_D. Hysteresis
Rh = 1 MΩ from comparator output to the comparator+ mux node. The
open-collector output sinks the K817P8 LED (U10/U11) from FV; the
phototransistor emitter-follower (collector +3V3, emitter → GPIO node,
10 kΩ pulldown) presents GPIO12 (IN1) / GPIO22 (IN2) active-HIGH,
inactive-LOW in both modes. Status LEDs (LTL-1CHG) are field-powered
branches FV→comparator output (1 kΩ), loading only FV.

Field rail: MEJ2S0505SC output FV / FCOM. A 91 Ω PR01 bleeder across
FV/FCOM guarantees ≥10 % MEJ2 load (≥40 mA): worst-case minimum load is
47.9 mA at FV = 4.35 V, so the light-load question is resolved by design
(bench measurement of the bleed-only output is still carried, T-01).
FV design window **[4.35, 5.65] V** (load regulation max 11 % + line
1.2 % + ripple — D-15); BZX55C6V2 bounds abnormal rise (~5.8–6.6 V).
References derive from FV: VREF_V = 47 kΩ/1.6 kΩ (≈0.174 V at FV = 5 V),
VREF_D = 47 kΩ/4.64 kΩ (≈0.449 V at FV = 5 V).

Worst-case inputs: 1 % resistors, LM393 Vos ±9 mV over temperature,
Ibias ±250 nA, mux Ron ≤250 Ω, mux leakage ±1 µA, FV corners 4.35/5.65 V.

- **VOLT:** Zin,min = **112.9 kΩ** (≥100 kΩ in both modes; wetting branch
  jumper-disconnected in VOLT, contributes only PN-diode nA leakage).
  T_rise,max = **2.62 V < 3.0 V** guaranteed ON; T_fall,min = **1.36 V**
  (FV low), above both 1.0 V guaranteed OFF and the 10 µA × Zin,min =
  1.13 V bound (D-07). At 24 V the divided sense is 1.97–2.14 V against a
  worst-case common-mode limit of 2.35 V at FV = 4.35 V (0.21 V margin).
- **Wetting (DRY only**, JMP_A → 1N5819 → DRY_EN, 1 kΩ pulldown; per input
  1N4148 → 2 × 370 Ω PR01 in series → terminal**):** Imin = **3.06 mA**
  (FV low, 200 Ω loop at max drops), Imax = **6.58 mA** (FV high, zero
  loop), Inom = **5.27 mA** — inside [3, 8] mA excluding LED/comparator
  branches (separate branches from FV).
- **DRY guarantees:** closed contact at 200 Ω loop stays active with
  ≥**158 mV** worst-case margin (both FV corners); 10 kΩ leakage stays
  inactive with ≥**100 mV** (FV low) / **267 mV** (FV high) margin; open
  input inactive with ≥**273 mV** margin — all after stacked
  Vos/Ibias/mux-leakage errors.
- **Miswire (continuous, DRY):** +30 V powered/unpowered — sense current
  clamped to ≈0 (BAT54 pair), Rprot dissipation ≤9.8 mW, wetting diode
  reverse 24.8 V powered / 30.4 V unpowered (1N4148 100 V rated, ~25 nA).
  −24 V powered — wetting branch forward ≈38.6 mA, ≈0.55 W in each 370 Ω
  PR01 1 W part, ≈52 mW in the diode; sense path clamped (≈6 mW in Rprot).
  −24 V unpowered — ≈13.3 mA via the 1 kΩ DRY_EN pulldown (≈66 mW per
  wetting resistor); the jumper Schottky isolates FV, so no back-feed
  into the MEJ2 output stage. Clamp/FV-rail currents are absorbed by the
  91 Ω bleeder plus the 6.2 V zener. Bench sanity with a current-limited
  supply is test T-06. (In VOLT Mode the same clamp network bounds the
  sense tap; the guaranteed survival case specified and proven above is
  DRY Mode.)
- **FV load budget:** max field load ≈100 mA at FV high (bleeder
  62.7 mA + wetting 2 × 6.6 mA + opto LEDs + status LEDs + misc.);
  MEJ2 input ≤166 mA at 4.85 V bus / 70 % efficiency — the figure used in
  §8.2 (0.565 W ÷ (4.85 V × 0.70) = 166 mA).
- **Barrier evidence (measured on the generated board):** MEJ2 logic
  pins 1/2 to field pins 5/7 pad-edge minimum **5.92 mm** with the 1.2 mm
  slot on the direct path (creepage ≈2.36 + 1.2 + 2.36 ≈ 5.9 mm, path
  around slot ends longer); K817P8 LED-to-phototransistor pad-edge
  minimum **6.02 mm**, slot on the direct path (≈6.0 mm creepage).
  Dielectric evidence: MEJ2 production hi-pot 5.2 kVDC/1 s, continuous
  barrier withstand 2.4 kVDC (non-safety barrier); K817P8 DC isolation
  test 5000 Vrms — both exceed the ≥1500 V dielectric-withstand evidence
  requirement, **with production-test withstand distinguished from the
  in-service working voltage across each barrier (≤≈36 V**: FV window
  plus comparator/mux absolute-maximum bounds). Neither part is claimed
  as a certified reinforced-insulation barrier. Field terminals J5 sit on
  the south edge west of the field/mains gap with silkscreen labelling;
  jumper J6 is by the field terminals.
- **Pulse capture:** LM393 ≈1.3 µs typ + phototransistor µs-class ≪ 1 ms
  requirement; no hardware debounce by design (bounce handled in ESPHome).

## 9. Programming and recovery procedure

1. **USB-only bench setup.** Connect USB-C (J2) to the host; leave VIN
   (J1) unconnected. The board powers from USB via the LTC4412 auxiliary
   leg → SEPIC 5 V bus → 3.3 V buck. The green PWR LED lights. Relays are
   hardware-inhibited (D-04) and stay de-energised regardless of firmware.
2. **Automatic download (normal flashing).** The ESP32-H2 native USB
   Serial/JTAG (GPIO26/27) is host-controllable: the flashing host
   (ESPHome dashboard / esptool over the USB CDC port) resets the module
   into download mode automatically — no external auto-reset circuit is
   fitted or needed (verified against datasheet v1.2, ticket 02). GPIO25
   is tied high via R13, selecting USB Serial/JTAG with default eFuses.
3. **Manual recovery (firmware wedged / wrong image).** Hold BOOT (SW2 —
   GPIO9 strapped low), press and release RESET (SW1 — EN), then release
   BOOT. The module boots into USB download mode; flash a known-good
   image over USB-C, then press RESET to run it normally. BOOT is an
   input-only strapping pin — never drive it as a GPIO output in firmware.
4. **UART0 console.** TP1 = RX, TP2 = TX, TP3 = GND (unpopulated pads, no
   3V3 pad by design). Connect a 3.3 V USB-UART adapter crossed TX↔RX
   with GND common; do not back-power the board from the adapter.
5. **First run with loads.** Only after a successful USB flash: connect
   VIN (current-limited bench supply for first power-up, §10), confirm
   relays still idle de-energised through boot/reset, then drive
   GPIO10/GPIO11 per §6 from ESPHome. Remember D-04: with USB only, the
   relays will never pull in — this is correct behaviour, not a fault.

## 10. Recommended bench commissioning tests

Each test names the assumption/flag it verifies. Run T-01…T-06 on the
bench before connecting real loads; T-07/T-09 in the as-installed
enclosure/airflow.

- **T-01 — Supply rails & windows (verifies D-15, SEPIC/TPS loop flags,
  MEJ2 bleed flag).** At Vin = 5 V and 24 V: measure the 5 V bus (expect
  inside the assumed 4.85–5.15 V window), 3.3 V (≈3.27 V typ), and FV with
  fields unloaded/loaded (expect inside [4.35, 5.65] V; specifically
  record the bleed-only FV output). Record ripple under TX load. Any
  out-of-window result invalidates the §8 corners — re-derive before
  proceeding.
- **T-02 — USB-only relay inhibition (verifies D-04, USB budget).** USB
  power only; command both relays on (firmware/test GPIO); both must stay
  de-energised and USB current must stay <500 mA (≈381 mA budgeted).
  Then confirm PWR LED on and USB flashing works (§9.1–9.2).
- **T-03 — Relay function (verifies D-01 wiring, §6 map).** With a
  current-limited, externally fused (≤7 A) bench supply: each GPIO10/11
  HIGH energises only its relay (COM–NO made, COM–NC broken; default
  COM–NC), its red LED lights only while energised, and both relays drop
  out through reset/boot/programming.
- **T-04 — Field VOLT thresholds (verifies D-07, §8.4).** Jumper off.
  Stiff source per input at 0 V, 3.0 V, 24 V (and a 1.0 V point):
  GPIO12/22 must be LOW at ≤1.0 V, HIGH at ≥3.0 V, green LED follows FV
  state. Spot-check Zin ≥100 kΩ (3 V source droop ≤30 µA class) if a
  meter is available.
- **T-05 — Field DRY function (verifies wetting/DRY guarantees).** Jumper
  on. Closed contact (≤200 Ω) → HIGH; 10 kΩ leakage resistor and open
  input → LOW. Measure wetting current through the closed contact
  (expect ≈5.3 mA nominal, inside [3, 8] mA). GPIO polarity must match
  T-04 exactly.
- **T-06 — Miswire sanity (verifies D-06 bench discipline, §8.4 miswire).**
  Current-limited bench supply applied to IN1/IN2 in DRY Mode at −24 V
  and +30 V, board powered **and** unpowered. No damage, no FV back-feed
  (FV stays in its window / MEJ2 stays cool). Current limit is mandatory
  for this test — it is a sanity/A-B check, not a substitute for the §8.4
  proof.
- **T-07 — Full-load thermal soak (verifies D-09, §8.3).** Both channels
  at 7 A continuous resistive (external ≤7 A protection per channel in
  circuit — never exceed 7 A; the 10 A figure is calculation margin only),
  in the as-installed enclosure/airflow, until temperatures stabilise.
  Track/terminal/relay temperatures must be consistent with the §8.3
  estimate (≈10 K conductor rise at 7 A, local air ≤55 °C). If local air
  exceeds 55 °C, derate per D-09.
- **T-08 — SRD sample fit (verifies the carried pin-grid flag, D-02).**
  Before populating, trial-fit one SRD-05VDC-SL-C sample to K1 and K2:
  all five pins must seat in the holes without forcing/bowing. Repeat for
  any second-source relay. Do not solder a part that needs force.
- **T-09 — Antenna/housing clearance (verifies D-08, D-12).** In the
  final enclosure, confirm ≥15 mm clearance inside the housing at the
  north-overhanging antenna and no metal/copper within the keep-out.
- **Not claimed/performed by design verification:** hi-pot, EMC and
  certification testing. ERC/DRC-clean (§12) evidences connectivity and
  the as-drawn design rules only — see §1.

## 11. Fabrication outputs and ordering

Generated 2026-12-24 by `scripts/export.sh projects/thread-2relay-2input`
(TCC wrapper per §2; script exit 0, every step `ok`, including board.png).
`fab/` and `reports/` are git-ignored and intentionally uncommitted; the
verified export in the working tree is the deliverable.

Verification against the final board (scripted, ticket 06):

- **Gerber job file** (`fab/gerbers/thread-2relay-2input-job.gbrjob`):
  `LayerNumber: 2`, `BoardThickness: 1.6`, design rules PadToPad 0.2 /
  TrackToRegion 0.5 mm. `GeneralSpecs.Size` reads 110.1 × 80.1 mm — that
  includes KiCad's plot border; the Edge.Cuts coordinates themselves are
  exact (next bullet).
- **Outline & slots (Edge_Cuts gerber):** outline X 10.000000→120.000000,
  Y −10→−90 mm = **110.0 × 80.0 mm**; all seven 1.2 mm isolation-slot
  rectangles present at the §3 coordinates (MEJ2, 2× K817P8, 4× relay —
  relay slots appear as rotated rectangles spanning bx 58.89–63.06 /
  87.89–92.06).
- **Drill** (`fab/drill/`, Excellon + report): 792 plated holes total
  including **675 × Ø0.4 mm vias** (matching the board via count), and
  4 × Ø0.6 mm routed slots (G85) in the drill file; all seven slot
  rectangles also appear in the Edge.Cuts profile gerber above (the fab
  mills the profile either way). 0 unplated holes.
- **Gerber set** (`fab/gerbers/`): F.Cu, B.Cu, F/B Mask, F/B Paste,
  F/B Silkscreen (B-side silk/paste are empty stubs as built — placement
  is 126 top / 0 bottom), Edge_Cuts, plus non-manufacturing layers
  (Adhesive/Courtyard/Fab/Margin/User_*) that the zip excludes.
- **Flat JLCPCB archive** (`fab/gerbers.zip`, 10 entries, no subdirectories):
  `…-F_Cu.gtl`, `…-B_Cu.gbl`, `…-F_Mask.gts`, `…-B_Mask.gbs`,
  `…-F_Paste.gtp`, `…-B_Paste.gbp`, `…-F_Silkscreen.gto`,
  `…-B_Silkscreen.gbo`, `…-Edge_Cuts.gm1`, `…drl`.
- **Placement/BOM data:** `fab/placement.csv` 126 rows (all top; TP1–TP3
  pads excluded — correct, they are unpopulated test points);
  `fab/bom.csv` 129 rows (see §7 audit); `fab/thread-2relay-2input.netlist`,
  `fab/schematic.pdf`, `fab/schematic-svg/`, `fab/board.png` all present
  and non-empty.

**Ordering:** upload `fab/gerbers.zip` as-is at jlcpcb.com (Instant
Quote) for bare-board fabrication + hand assembly. **Before paying,
verify layers/thickness/dimensions in JLCPCB's viewer against the
`.kicad_pcb` setup: 2 layers, 1.6 mm, 2 oz copper, 110 × 80 mm** — the zip
carries no stackup instruction the fab can obey automatically. JLCPCB SMT
assembly is out of scope; it would additionally need a BOM/CPL with
supplier part numbers (use §7.1 exact MPNs). The exported `bom.csv` now
carries a verified `LCSC` column for 58 of 65 distinct purchasable parts
(grouped by Value+Footprint+LCSC); the 7 distinct parts left blank are
listed with reasons in §7.1 and must be sourced by MPN or consigned. An
LCSC number enables JLCPCB matching only — THT parts additionally need
wave/hand-solder eligibility, so this board stays hand-assembled.

## 12. Verification record (handover gate)

- Final state: **ERC 0 violations; DRC 0 violations, 0 unconnected items**
  (`scripts/check.sh projects/thread-2relay-2input`, wrapper per §2),
  on the regenerated schematic (129 components) and board.
- History: ticket 02 remediation brought the tracer board from 151 DRC +
  13 unconnected to clean; ticket 04 sustained 0/0/0 across three
  regenerate cycles (3631 segments / 675 vias, geometry-hash verified);
  ticket 05 sustained 0/0/0 across three further cycles; ticket 06
  regenerated and re-checked clean, then exported (§11). No ERC/DRC
  exception exists — there is nothing to justify under this heading; the
  spacing items in D-03 are design-target deviations in a *different*
  category (functional DRC rules pass at 0.2 mm class spacing).
- Carried bench-verification flags (not closed by ERC/DRC — see §10):
  SEPIC (TPS55340) and TPS54331 loop behaviour; SRD pin grid vs official
  drawing/physical sample; MEJ2 bleed-only output voltage; the assumed
  4.85–5.15 V bus window (all T-01/T-08).

## 13. ADRs and design-notes completeness

ADRs live in `adr/` (project-local, following the
`.agents/skills/domain-modeling` ADR format — short
context/decision/consequences records; project-scoped so they travel with
the deliverable, rather than the repo-level `docs/adr/`): `0001` ESP32-H2
Thread-only radio, `0002` SRD 7 A relay deviation, `0003` isolated
comparator Field Inputs.

AGENTS.md rule-8 completeness map: manufacturable schematic + routed PCB
under `projects/thread-2relay-2input/` with reproducible generators (§2);
exact-MPN BOM (§7); component selection + datasheet references (§7.1);
power/thermal/current/isolation calculations (§8.1–§8.4); programming/
recovery (§9); GPIO/interface mapping (§6); PCB dimensions + stackup (§3);
safety standards + assumptions (§1, §4); ERC/DRC resolved with zero
exceptions (§12) while unmet requirements and unverified assumptions are
flagged in §4/§12 — never silently downgraded, never claimed as compliance.

## 14. Carried flags — unverified items (explicit)

1. SEPIC (TPS55340PWPR) loop stability/regulation on the bench (T-01).
2. TPS54331 loop behaviour on the bench (T-01).
3. SRD-05VDC-SL-C pin grid vs Songle's official outline drawing and a
   physical sample — footprint currently uses the ticket-01 datasheet-
   measured secondary-source grid (T-08). **Fit a sample before populating.**
4. MEJ2S0505SC bleed-only (91 Ω) output voltage vs the [4.35, 5.65] V FV
   window assumption (T-01).
5. 4.85–5.15 V 5 V-bus window (divider/reference tolerance) (T-01).
6. Order-time confirmations (no electrical impact): MKDS overall body
   widths vs Phoenix drawing; PR01 suffixes; Yageo/Murata value suffixes;
   1N4148/B340B/B340A-13-F manufacturer suffixes; C1 body height vs
   enclosure (§7.1).

## Appendix A — Superseded values register (resolve conflicts in favour of §8)

| Earlier value (source) | Final value (this document) |
|---|---|
| SEPIC = ADI ADP3050ARZ-R7 (§7 shortlist draft, ticket 01) | TI **TPS55340PWPR** (ticket 02: ADP3050 NRND; worst-case switch peak ≈0.9 A vs 1 A nominal at 5 Vin with unverifiable limit minimum — TPS55340 gives >5× margin) |
| VIN TVS = SMAJ26A (ticket 01) | **SMAJ24A** (ticket 02: 38.9 V clamp < LTC4412HV 40 V abs-max; residual vs TPS55340 34 V documented in §8.2) |
| IRF4905PBF "×2" (ticket 01 baseline: reverse + USB OR-ing) | **×3 as built** (Q1 reverse-polarity, Q2 VIN-primary, Q3 USB-auxiliary per LTC4412HV Fig. 2; the single-FET baseline would back-feed via the body diode) |
| MEJ2 input allowance ≤45 mA (tickets 01–03) | **≤166 mA** worst case (ticket 04, §8.4) |
| 5 V bus total ≈350 mA / USB-only ≈165 mA (ticket 03, with 45 mA allowance); ticket-02 draft ≈0.4 A @ Vin 5 (116 mA TPS input, 184 mA tracer) | **≈467 mA bus / 286 mA USB-only** (§8.2, with 166 mA MEJ2; SEPIC input 623 mA @ 5 V, 122 mA @ 24 V, switch peak ≈1.07 A @ 4.8 V) |
| COM↔coil slot-path creepage 5.19–5.26 mm, direct 3.61/3.51 mm (ticket 03 estimate, smaller assumed pads) | **4.44–4.51 mm, direct 3.25–3.35 mm** (ticket 05 grid re-measurement on actual Ø3.0/2.5 mm pads, §8.1) |
| Reinforced clearance "≥4.0 mm provisional" (ticket 01) | **≥4.0 mm confirmed** conservative envelope (ticket 05, §8.1 — confirmed, not shrunk; Procedure 2 alone gives 3.0 mm) |
| Ticket-01 placement zone rectangles / provisional outline derivation | Planning envelopes only; as-built placements in §3 govern (module bx 99 east shift, K1 east shift, C1 relocation, north driver rows) |
| PR01 draft code PR01000109100FA100 (decodes to 910 Ω) | **PR01000109109FA100** = 91 Ω (ticket 04 correction; §7.1). 370 Ω code PR01000103700FA100 verified correct |

## Appendix B — Ticket-by-ticket record (condensed)

- **Ticket 01 (shortlist & basis).** Exact-MPN shortlist verified against
  datasheets (radio, MEJ2, LM393, K817P8, muxes, converters, terminals,
  relays); GPIO map fixed (GPIO10/11 relays, GPIO12/22 field, GPIO9 BOOT
  input-only, GPIO25 strapping, UART0 pads TX/RX/GND, USB GPIO26/27); USB-only
  inhibit baselined via LTC4412 STAT → IRLML6244 gate-series switches;
  provisional 110 × 80 mm outline derived from terminal widths + creepage
  buffer; mounting holes provisionally omitted; calculation checklist
  opened (closed in tickets 02–05, consolidated in §8).
- **Ticket 02 (tracer core).** SEPIC escalated ADP3050 → TPS55340PWPR; TVS
  reselected SMAJ26A → SMAJ24A; OR-ing per LTC4412HV Fig. 2 with separate
  clamped reverse-polarity FET; relay inhibit and USB auto-download
  finalised; USB-C footprint vendored locally at 0.6 mm pads (SBU2 removed);
  module shifted east (antenna north-overhang deviation recorded); exact-
  geometry A* router replaced the rev-A planner (151 DRC + 13 unconnected
  → ERC/DRC clean, no circuit/topology change beyond the J2 footprint ref).
- **Ticket 03 (second Mains Channel).** Channel 2 mirrored exactly
  (K2/Q6/Q7/R20/R21/D9/D10/J4, GPIO11; Ch2 LED anode = LED2R_A to avoid
  shorting the power-LED net); both channels' mains copper upgraded to
  2.2 mm; driver clusters moved to north rows; C1 relocated; two 1.2 ×
  4.0 mm slots per relay; channel↔channel spacing measured 6.75 mm min;
  power budget and IPC-2221 thermal estimate first closed (§8.2/§8.3 basis,
  MEJ2 allowance later superseded).
- **Ticket 04 (Field Inputs).** Isolated comparator front-end implemented
  end-to-end (MEJ2 + bleed, LM393 + per-input mux, K817P8 to GPIO12/22,
  wetting branches, BAT54 clamps, jumper Schottky isolation); worst cases
  in §8.4 iterated to passing margins via scripted calculation; PR01 code
  correction (Appendix A); board brought to DRC-clean by placement
  re-anneal + exact-validated pad-to-pad manual links (no rule relaxation,
  no topology/value change; barrier geometry re-measured 5.92/6.02 mm).
- **Ticket 05 (board completion).** Final integration audit: no circuit,
  placement or routing changes (3631 segments / 675 vias unchanged);
  B.Cu pour excluded from the SE mains rectangle (pour↔mains 5.50 mm);
  explicit 2 oz/1.6 mm stackup inserted (audit finding: file had none);
  IEC clearance closed at 4.0 mm; every spacing boundary measured (§8.1 —
  box 2 deliberately unticked, D-03); silkscreen completed (render + bbox
  verified, D-14 nits recorded); antenna keep-out audited clean; mounting-
  hole omission re-confirmed with measurements (D-13); 2-layer target met
  (D-05).
- **Ticket 06 (this close-out).** Notes consolidated (§8), BOM scripted-
  audited (§7), deviation register completed (§4), ADRs written (§13),
  programming/commissioning procedures documented (§9–§10), fab export
  generated and verified (§11), final ERC/DRC 0/0/0 re-confirmed (§12).
  No circuit topology, value, placement or routing change.

## Files

- `thread-2relay-2input.kicad_pro` — KiCad 10 project (scaffolded by
  `scripts/new-project.sh`).
- `thread-2relay-2input.kicad_sch` — schematic generated by
  `generate_schematic.py` (129 components, ERC-clean).
- `thread-2relay-2input.kicad_pcb` — board generated by `generate_board.py`
  (110 × 80 mm, 2 layers, explicit 2 oz/1.6 mm stackup, both Mains Channels
  and both Field Inputs routed, isolation slots, GND pour excluded from the
  mains zone; ERC/DRC clean).
- `generate_schematic.py` — schematic generator + COMP table (single source
  for nets/pins/footprints/BOM values).
- `generate_board.py` — reproducible board generation (bundled Python via
  `scripts/lib.sh`; manual pre-routes + exact-geometry A* autorouter).
- `make_custom_footprints.py`, `thread_lib/`,
  `thread-2relay-2input.pretty/` — custom/vendored libraries (MKDS/MSD1260/
  USB4085/MEJ2 footprints, Espressif symbol extract).
- `adr/0001…0003` — architecture decision records (§13).
- `prompt.md` — original requirements. `GLOSSARY.md` — domain vocabulary.
- `fab/`, `reports/` — generated outputs (git-ignored; `fab/gerbers.zip`
  is the JLCPCB upload file, §11).
