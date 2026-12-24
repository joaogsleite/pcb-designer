# 04: Field Inputs (VOLT + DRY)

**What to build:** Both isolated digital Field Inputs working end-to-end in either jumper-selected mode, so the owner can sense 3-24 V DC signals in VOLT Mode or unpowered dry contacts in DRY Mode with identical active-HIGH GPIO behaviour, without either mode loading or endangering the other.

**Blocked by:** 02 Tracer core: power, radio programming, and Mains Channel 1; 03 Second Mains Channel.

**Status:** ready-for-agent

- [x] Isolated field-side supply generated from the 5 V bus powers one comparator per Field Input; comparator outputs drive opto-isolators to logic-side GPIOs with barrier components evidenced at at least 1500 V dielectric withstand (test withstand vs continuous working voltage distinguished in the calculations)
- [x] VOLT Mode (jumper removed): divider impedance at least 100 kΩ per input, guaranteed ON at 3.0 V and OFF at 1.0 V for stiff sources over worst-case tolerances, with hysteresis defined and the wetting network disconnected so it contributes no loading
- [x] DRY Mode (jumper fitted): Wetting Supply delivers nominal 5 mA through a closed contact, guaranteed at least 3 mA and at most 8 mA over tolerances, excluding LED/comparator branch currents
- [x] DRY guarantees calculated: active at up to 200 Ω loop resistance, inactive at at least 10 kΩ leakage path
- [x] One shared jumper selects the mode for both inputs, and both modes produce identical GPIO polarity (active HIGH, inactive LOW)
- [x] Miswire protection network withstands continuous -24 V to +30 V applied to an input in DRY Mode, including with the board unpowered, with no damage and no back-feeding of the Wetting Supply, proven by calculation
- [x] One green status LED per Field Input is powered from the field side and adds no loading to the external signal in either mode
- [x] Pulses of at least 1 ms are captured with no intentional hardware debounce
- [x] IN1 / Field Common / IN2 fixed screw-terminal block is placed on the terminal edge with a physical gap/slot separating the field group from the mains groups; terminal polarity and VOLT/DRY jumper modes are labelled
- [x] Field-side placement respects the finalised mains zones and barrier spacing targets
- [x] ERC and DRC remain clean with zero unconnected items after adding the Field Inputs

> Note (2026-12-24, remediation): ERC 0 violations; DRC 0 violations / 0 unconnected items, sustained across three consecutive regenerate + check cycles with identical track geometry. Root causes of the earlier ~313 violations (planner-forced manual trunks crossing each other; courtyard-overlap congestion sealing A* pockets) fixed in generate_board.py by placement re-anneal + exact-validated pad-to-pad manual links. See README Ticket 04 section.
