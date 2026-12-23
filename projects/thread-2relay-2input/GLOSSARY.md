# Thread 2-Relay 2-Input Controller

A Thread-connected controller with two relay outputs for mains loads and two isolated digital inputs, intended for installation inside a user-supplied enclosure.

## Language

**Field Input**:
One opto-isolated digital input (IN1 or IN2) sensed relative to the **Field Common**.
_Avoid_: Dry contact input (that is only one operating mode), input channel

**Field Common**:
The shared field-side return terminal for both **Field Inputs**, galvanically isolated from logic ground.
_Avoid_: COM, input COM, ground

**Mains Channel**:
One relay output circuit switching a 230 VAC load, comprising a relay pole with NO and NC contacts.
_Avoid_: Relay output (ambiguous alone), COM output

**Relay Common**:
The moving-pole terminal of the relay in a **Mains Channel**, distinct from the **Field Common**.
_Avoid_: COM alone

**Wetting Supply**:
The isolated field-side supply that sources a defined current through a closed external contact in **DRY Mode**.
_Avoid_: Pull-up supply (implementation wording)

**VOLT Mode**:
The default **Field Input** mode (jumper removed) in which the active state is the presence of an external DC voltage between an input terminal and the **Field Common**.
_Avoid_: Voltage mode input

**DRY Mode**:
The **Field Input** mode (jumper fitted) in which the active state is closure of an external dry contact between an input terminal and the **Field Common**, detected using the **Wetting Supply**.
_Avoid_: Contact mode input
