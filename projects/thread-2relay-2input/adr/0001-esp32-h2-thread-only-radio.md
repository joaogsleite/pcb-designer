# ESP32-H2 Thread-only radio (no Wi-Fi on the same node)

The board must run ESPHome over Thread with an external border router, and the original prompt only said Wi-Fi was "nice to have". ESPHome rejects simultaneous Wi-Fi + Thread operation on ESP32-C6 in normal ESPHome node mode, so a C6 would either force a mode switch or leave Wi-Fi unusable alongside Thread anyway. We therefore use the Thread/BLE-only **ESP32-H2-WROOM-02C** module (PCB antenna, native USB Serial/JTAG on GPIO26/27, BOOT = GPIO9 strapping input), placed at the north-east edge with its antenna overhanging the north outline and the manufacturer's antenna keep-out stamped into the router; programming/recovery is USB auto-download plus manual BOOT/RESET buttons, with UART0 on unpopulated pads.

## Considered Options

- **ESP32-C6 with Wi-Fi + Thread** — rejected: on ESP32-C6, ESPHome does not support Wi-Fi and Thread running simultaneously in normal node mode, so Wi-Fi would be dead weight in Thread operation while costing range, power, and antenna complexity.
- **ESP32-H2 Thread-only (chosen)** — single-radio Thread/BLE SoC with native USB, matching the ESPHome Thread requirement exactly; Wi-Fi connectivity, if ever needed, must come from other infrastructure (e.g. the border router's host), not this node.

## Consequences

- No Wi-Fi on this board, ever, in this form factor: adding Wi-Fi means a new radio/module decision and likely a board respin.
- GPIO9 (BOOT) is a strapping pin and must never be used as a general-purpose output; GPIO25 is tied high (10 kΩ) to select USB Serial/JTAG.
- The antenna overhangs the north edge by ≈3.6 mm and cannot overhang east (module pads end at bx 108.5); the enclosure must keep ≥15 mm clearance at the antenna (assumption D-08 in the README deviation register).
- **Revisit if:** ESPHome gains supported simultaneous Wi-Fi + Thread on C6-class parts *and* a use case on this board actually needs node-local Wi-Fi.
