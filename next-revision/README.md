# Next revision: what Rev A's findings point to

Rev A was built and measured ([results](../BENCH.md)). No next revision is designed yet; the project is on hiatus.
These are the directions each Rev A finding points to, not decisions.

## Finding → direction

| Finding (Rev A) | Direction |
|---|---|
| **P1** gate drive capped at the 4.096 V reference → 1.93 A max | Op-amps on a higher rail (≥ 10 V of gate drive); more or larger MOSFETs |
| **P2** VSEN difference amp wired with positive feedback (latches high) | Correct difference-amp topology, true 4-wire sense, into an external ADC |
| **P3** ≈ 36 W continuous without a fan | More MOSFETs on the heat-pipe tower with a blower; NTC on the heatsink read by the ADC |
| **P5 / N2** −8 % setpoint gain from 6.6 mΩ of copper in the shared 5 mΩ shunt return | No shared shunt: each loop senses its own source resistors with Kelvin traces; current readback = mean of the source-resistor voltages |
| **P6** analog outputs drive MCU pins above their absolute maximum | External ADC; series resistor + clamp on anything that reaches the MCU |
| **P7** gates wind up to the rail with no current | Dropout comparator pulls every loop down (anti-wind-up); hardware OFF line, default OFF when USB is absent |
| **P8** loop stable, ≤ 1.5 % overshoot | Keep per-FET loops; re-check compensation for the larger MOSFETs |
| **C1 / C2** fan never turns on; MCU cannot read temperature | Fan driven from the MCU; over-temperature comparator in hardware |
| **C5** DAC powers up at its EEPROM value (found 2048 ≈ 5.6 A) | DAC with volatile registers (powers up at 0) plus the hardware OFF line |
| **N1** +5 V back-fed from USB | Single power tree from USB-C, with no back-feed path |
| **N3** 5 mA at code 0 | Small deliberate offset so code 0 is truly 0 A |
| **N4** 4.096 V reference 3 mV low on USB power | DAC/ADC with their own references, supplied from a regulated rail |
| Hot plug from a stiff source (untested) | Covered by a dropout anti-wind-up; test with a battery |

Measured Rev A numbers behind each row: [`../bench_test/`](../bench_test/README.md).

Requirements, schematic-review items the bench did not cover, and the lessons log: [`revb-context.md`](revb-context.md).
