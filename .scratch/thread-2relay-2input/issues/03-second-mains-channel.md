# 03: Second Mains Channel

**What to build:** The second mains output mirroring Mains Channel 1, completing the relay side of the board so both loads can be switched independently with the documented 7 A channel rating and mandatory external protection of at most 7 A per channel.

**Blocked by:** 02 Tracer core: power, radio programming, and Mains Channel 1.

**Status:** ready-for-agent

- [ ] Mains Channel 2 is complete: relay, inhibited MOSFET driver with pull-down and flyback protection, per-relay status LED, and fixed 3-position screw-terminal block (Relay Common / NO / NC)
- [ ] Both Mains Channel terminal blocks sit on the terminal edge grouped Relay 2 then Relay 1, with channel-to-channel spacing meeting the design targets
- [ ] Coil-to-contact PCB spacing and any isolation slots under both relays are placed to maximise creepage within the footprints, with the relay-component reinforced-insulation deviation (1500 VAC dielectric, no reinforced claim) carried forward for documentation
- [ ] Traces and terminals for both channels are sized for 10 A continuous as margin above the 7 A relay rating
- [ ] Simultaneous-operation calculations are recorded: power budget at 5 V and 24 V input with both relays energised, and thermal rise at 55 °C local ambient with at most 25 K conductor rise at 7 A per channel
- [ ] The 7 A continuous rating and external-protection requirement are visible in silkscreen labelling and carried into the design-notes deviation register
- [ ] ERC and DRC remain clean with zero unconnected items after adding this channel
