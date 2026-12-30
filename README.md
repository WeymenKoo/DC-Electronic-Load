# DC Electronic Load · Rev A

Programmable DC load for testing supplies and bucks. STM32F103 control board stacked on a 2 × IRF530 power board, heat-pipe tower, USB-C. Altium. Built Nov 2024, bench-tested Nov 2026. **On hiatus.**

**Measured / not tested:** measured to 1.93 A, and 10, 20 and 30 W in a 23-minute thermal run with no fan (21 Nov 2026); ≈ 36 W continuous comes from the thermal model fitted to that run. Voltage readback does not work. Not tested: a stiff source such as a battery.

**Code:** firmware, GUI and bench scripts written by Claude (Anthropic). Hardware, test plan, bench work and safety limits by me.

<table>
  <tr>
    <td width="33%" align="center"><img src="bench_test/photos/gallery/stack.jpg" alt="The control board stacked on the power board"><br><sub>Rev A on its heat-pipe tower</sub></td>
    <td width="33%" align="center"><img src="bench_test/photos/gallery/boards.jpg" alt="The two Rev A boards side by side"><br><sub>Power board, control board</sub></td>
    <td width="33%" align="center"><img src="bench_test/photos/gallery/probing.jpg" alt="Scope probes on the board, supply and meter behind"><br><sub>Probing, 21 Nov 2026</sub></td>
  </tr>
  <tr>
    <td width="33%" align="center"><img src="bench_test/photos/gallery/layout.jpg" alt="Layout of both boards with numbered call-outs"><br><sub>Layout, called out</sub></td>
    <td width="33%" align="center"><img src="bench_test/photos/gallery/thermocouple.jpg" alt="Thermocouple taped down between the boards"><br><sub>Thermocouple on the heatsink pad</sub></td>
    <td width="33%" align="center"><img src="bench_test/photos/gallery/load-step.jpg" alt="Labelled scope capture of a load step"><br><sub>Load step, 0.1 to 1.8 A</sub></td>
  </tr>
</table>

## Measured

| Parameter | Rev A, measured |
|---|---|
| Current | **0 to 1.93 A** (2.04 A when hot); 1.90 A ceiling in firmware |
| Setpoint | 2.5 mA steps, no dead zone, 5 mA at code 0; −8 % gain uncalibrated, ±7 mA calibrated (0 to 1.83 A) |
| Current readback | 311 counts/A, ±10 mA to 1.9 A |
| Voltage readback | does not work (P2) |
| Minimum DUT voltage | 0.25 V @ 0.5 A, 0.55 V @ 1 A, 1.7 V @ 1.9 A (0.56 Ω full-on) |
| Continuous power, no fan | **≈ 36 W** for Tj ≤ 125 °C (band 29 to 48 W), from a thermal model fitted to the 10/20/30 W run |
| Load steps | 11 to 16 µs (10-90 %), ≤ 1.5 % overshoot, no ringing, 0.1 to 1.8 A |
| Current sharing | +0.1 % between the two MOSFETs |
| Interface | USB-C (CH340, 115200), bus-powered |

## Open issues

| ID | Status | Finding |
|---|---|---|
| P1 | confirmed | Gate drive capped at the 4.096 V reference → 1.93 A maximum |
| P2 | confirmed | VSEN amplifier has positive feedback and latches high |
| P3 | quantified | ≈ 36 W continuous without a fan |
| P6 | confirmed | MCU ADC pin held above its absolute maximum by the latched VSEN |
| P7 | partly | Gates wind up with no current; no spike from a slow source |
| P8 | confirmed | Loop stable, ≤ 1.5 % overshoot |
| C5 | confirmed | DAC EEPROM held 2048 (≈ 5.6 A at power-up) |
| N1 | new | +5 V rail back-fed to 4.12 V from USB |
| N2 | new, root cause | −8 % setpoint gain from 6.6 mΩ of shared return copper |
| N3 | new | 5 mA at DAC code 0 |
| N4 | new | 4.096 V reference 3 mV low on USB power |

## How AI was used

I set the requirements, architecture, parts and limits, and signed off every result. Claude (Anthropic) wrote the instrument drivers, the test scripts with a safety monitor, the analysis, the thermal model and the labels on every scope capture, and I reviewed them; I did all the probing. The boards were designed in 2024, without AI. 27 logged runs took 3 h 55 min on 21 Nov 2026 (measured). What it did, where it was wrong, and what caught it: [docs/ai-workflow](docs/ai-workflow/README.md).

![Raw scope screenshot next to the labelled version](docs/ai-workflow/img/01-raw-vs-labelled-capture.png)

## Files

| Path | What |
|---|---|
| [`hardware/`](hardware/README.md) | Altium projects, schematics (PDF), Gerbers, BOM, netlists |
| [`firmware/`](firmware/README.md) | STM32 firmware (written by Claude) |
| [`gui/`](gui/README.md) | Control GUI, Windows/macOS (written by Claude) |
| [`bench_test/`](bench_test/README.md) | Raw data, scope captures, bench scripts (Python, written by Claude) |
| [`BENCH.md`](BENCH.md) | Full test cases and method |
| [`next-revision/`](next-revision/README.md) | What the Rev A findings mean for a next revision (no design yet) |

## Licence

Hardware design files (`hardware/`, `next-revision/`): [CERN-OHL-S-2.0](LICENSE). Firmware, GUI and bench scripts (`firmware/`, `gui/`, `bench_test/`): [MIT](LICENSE-MIT).
