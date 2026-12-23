Design the smallest practical ESPHome-compatible Thread controller PCB. Prioritise electrical safety, reliability and thermal performance over board size.

### 1. MCU & connectivity

- Single Thread-capable SoC with native ESPHome OpenThread support and native USB. Prefer ESP32-H2 or ESP32-C6; compact RF modules are acceptable.
- External Thread border router assumed. Wi-Fi is nice to have. Ethernet or external UART interface required.
- Edge-mounted USB-C with data, CC resistors and ESD protection.
- Programming and recovery via USB-C (or Wifi if available), including BOOT/RESET controls where required.
- Follow the manufacturer's RF layout and antenna keep-out requirements.

### 2. Power supply

- 5–24 V DC input via a 2-position VIN/GND screw terminal.
- Reverse-polarity and transient protection.
- Efficient, regulated logic and relay supplies across the entire input voltage range, including 5 V.
- Support USB-only power for programming and recovery, without requiring relay operation.
- Prevent back-feeding between USB and external power.

### 3. Relay outputs (×2)

- SPDT relays with individual COM/NO/NC screw terminals.
- Minimum contact ratings: 10 A at 250 VAC and 10 A at 24 VDC, resistive loads, verified against exact datasheets.
- Both channels must support 10 A continuously and simultaneously.
- GPIO-controlled transistor/MOSFET drivers with flyback protection.
- Relays must remain de-energised during boot, reset and programming.
- One status LED per relay, illuminated when energised.
- Reinforced insulation between 230 VAC circuits and all SELV circuits, including relay components, PCB copper and terminals.
- Size PCB traces, copper weight and terminals for the specified current. Use isolation slots where beneficial.
- Mark mains terminals with "230V MAINS".

### 4. Opto-isolated digital inputs (×2)

- Exactly three screw terminals: IN1 / COM / IN2.
- Shared field-side COM, galvanically isolated from MCU ground.
- One shared hardware jumper selects the operating mode for both inputs:
  - **VOLT (jumper removed, default):** detect 3–24 V DC between IN and COM, with input impedance ≥100 kΩ.
  - **DRY (jumper fitted):** detect dry-contact closure between IN and COM using an internally powered, isolated field-side wetting supply.
- Identical GPIO behaviour in both modes: active = HIGH, inactive = LOW.
- Define activation/deactivation thresholds, hysteresis and wetting current.
- Protect against reverse polarity and overvoltage. Accidental external voltage from −24 V to +30 V DC in DRY mode must not cause damage or back-feed the wetting supply, including when the board is unpowered.
- One independent green status LED per input, powered from the field-side circuit without additional loading of the external signal.
- Clearly label terminals, polarity and jumper modes.

### 5. PCB & mechanical

- Smallest practical rectangular PCB; prefer 2 layers.
- Group screw terminals by function: power, relay 1, relay 2 and digital inputs.
- Physically separate mains terminals from low-voltage terminals and USB-C.
- Use terminals rated for the specified voltage, current and wire gauge.
- Keep USB-C accessible from the board edge.
- Include mounting holes only if they do not increase the PCB footprint.
- No enclosure or DIN-rail design required.

### 6. Deliverables & validation

- Design notes documenting:
  - Applicable electrical safety standards, creepage, clearance, material group, overvoltage category, altitude and pollution degree 2 assumptions.
  - Relay contact ratings, PCB current capacity and thermal calculations.
  - Power budget at 5 V and 24 V with both relays energised.
  - Opto input impedance, thresholds, wetting current, isolation and protection calculations, including worst-case component tolerances.
- Hardware only; no application firmware.