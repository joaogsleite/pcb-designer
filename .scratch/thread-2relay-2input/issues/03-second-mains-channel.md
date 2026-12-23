# 03: Second Mains Channel

**What to build:** The second mains output mirroring Mains Channel 1, completing the relay side of the board so both loads can be switched independently with the documented 7 A channel rating and mandatory external protection of at most 7 A per channel.

**Blocked by:** 02 Tracer core: power, radio programming, and Mains Channel 1.

**Status:** ready-for-agent

- [x] Mains Channel 2 is complete: relay, inhibited MOSFET driver with pull-down and flyback protection, per-relay status LED, and fixed 3-position screw-terminal block (Relay Common / NO / NC)
- [x] Both Mains Channel terminal blocks sit on the terminal edge grouped Relay 2 then Relay 1, with channel-to-channel spacing meeting the design targets
- [x] Coil-to-contact PCB spacing and any isolation slots under both relays are placed to maximise creepage within the footprints, with the relay-component reinforced-insulation deviation (1500 VAC dielectric, no reinforced claim) carried forward for documentation
- [x] Traces and terminals for both channels are sized for 10 A continuous as margin above the 7 A relay rating
- [x] Simultaneous-operation calculations are recorded: power budget at 5 V and 24 V input with both relays energised, and thermal rise at 55 °C local ambient with at most 25 K conductor rise at 7 A per channel
- [x] The 7 A continuous rating and external-protection requirement are visible in silkscreen labelling and carried into the design-notes deviation register
- [x] ERC and DRC remain clean with zero unconnected items after adding this channel

Note (ticket 03 close-out, 2026-12-23): ERC 0 violations, DRC 0
violations, 0 unconnected items on the regenerated board
(`scripts/check.sh projects/thread-2relay-2input`), verified on
consecutive regenerations. Ch2 (K2/J4/Q6/Q7/D9/D10/R20/R21/R22,
GPIO11) mirrors Ch1; both driver clusters moved to rows north of the
relays and C1 relocated (49,21)->(12,40) to free the K2 footprint.
All mains segments on both channels are 2.2 mm (10 A basis: IPC-2221
estimate 23 K rise at 10 A, 10 K at 7 A, 2 oz). Isolation slots are
1.2 x 4.0 mm closed Edge.Cuts rectangles under both relays (two per
relay, COM-coil midpoints), stamped into all router masks; grid
pad-to-pad creepage around slots 5.19-5.26 mm vs 3.51-3.61 mm direct.
Channel-to-channel minimum mains copper spacing 6.75 mm. Power
budget (both relays): 5 V bus ~350 mA high corner; SEPIC input
~460 mA at 5 V / ~90 mA at 24 V (stated efficiency assumptions).
Silk: COM/NO/NC + "7A EXT<=7A" per terminal, vertical "230V MAINS".
Deviation register (7 A not 10 A, external protection mandatory,
1500 VAC relay/no reinforced claim) is in README "Ticket 03
implementation". Carried flags: SEPIC/TPS54331 bench loop, SRD
pin-grid official-drawing/physical-sample check, MEJ2 (ticket 04),
reinforced-clearance table value and mains<->logic pour spacing
(ticket 05). See README "Ticket 03 implementation".
