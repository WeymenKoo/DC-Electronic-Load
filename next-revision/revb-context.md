# Rev B context: design inputs not covered by the bench

`README.md` in this folder maps each **measured** Rev A finding to a direction. This file holds the rest of what
should shape a next revision: the requirements, the schematic-review findings the bench never exercised, the risks
seen in other people's e-loads, and a lessons log. Nothing here is a decision.

## 1. Requirements to start from

The original goal list for this project:

- Modes: constant current, constant voltage, constant resistance, battery characterisation (capacity, DCIR)
- Host control over USB, plus a front panel (buttons and LCD) for standalone use
- Cooling from a standard 12 V PC fan, driven by the MCU
- Hard parts named up front: heatsink design and MOSFET selection

What it is meant to test (Nov 2026):

| Device under test | Load it needs |
|---|---|
| 3.3 V / 5 V / 12 V bucks, up to 10 A | 33 to 120 W; fast load steps with a controlled di/dt |
| 12S (50.4 V) motor drivers, 10 A rms phase | **Not an e-load job.** The bridge is loaded on the phase side (motor or 3-phase L+R star, open-loop). A DC load only tests the supply |

Numbers to settle before any schematic:

- **Continuous power.** 60 V × 10 A is 600 W, which an air-cooled linear load will not sustain. Rev A managed
  ≈ 36 W on its heatsink with no fan. State a continuous rating and a short-time rating separately, and size the
  heatsink and FET count from the DC SOA at the worst operating point (for example 60 V at 1.7 A per FET).
- **Buy vs build.** A commercial 300 W programmable load costs about 300 to 400 USD (Nov 2026). Its dynamic mode is
  too slow for buck transients, so a separate fast step module may be needed either way.

## 2. Schematic-review findings the bench did not cover

From the Aug 2026 review of the Rev A schematic. P1, P2, C1/C2, C5, P6, P9 and the reference supply issue were
confirmed on the bench and are in `README.md`. These were not measured:

| Item | Why it matters | Check for the next schematic |
|---|---|---|
| No 10 kΩ gate-source pull-downs on the FETs | Gates float if the op-amp is unpowered or the boards are unstacked | Pull-down on every gate |
| Fuse (5 A on the schematic, 10 A fitted), DAC scaling (≈ 12 A), VSEN range (≈ 33 V) and FET power (≈ 60 to 80 W) all assume different limits | No single full-scale spec | Write the spec table first; derive every scale, fuse and rating from it |
| Source resistor power: at the drawn 6.1 A per FET, each 0.2 Ω resistor of the pair dissipates ≈ 1.9 W | Needs 2512 3 W parts or larger | Power rating with 50 % derating at full scale |
| DUT voltage divider draws ≈ 1.8 mA at 40 V, bypassing the shunt | Current error at low setpoints | Divider ≥ 10× higher impedance (e.g. 200 k / 20 k) |
| VDDA from an AMS1117 (±2 %) | ADC readback is only as good as the LDO | Ratiometric correction from the precision reference, or an external ADC with its own reference (already a direction) |
| INA240 output can't go below ≈ 20 mV with REF at GND | Low currents unreadable | Bias REF to ≈ 50 mV, or auto-range |
| Missing 100 nF on the FET op-amp and DAC supplies | Noise, possible oscillation | Decoupling on every IC supply pin |
| PB3/PB4 used as keypad columns are JTAG pins | Keypad dead unless JTAG is disabled | Free JTAG, keep SWD, in the pin plan |
| TPS5430 with 33 µH (datasheet ≈ 15 µH) | Moves the LC pole against fixed internal compensation | Inductor per datasheet table |
| No DUT terminals in the schematic | High-current path not in netlist or layout | Binding posts / lugs as schematic parts |
| Q1 (AO3400) appears to short the CH340E regulator output | The CH340 worked on the bench, so likely a PDF-netlist artefact | Confirm in Altium before reusing that block |
| Two USB paths (native PA12 not wired to a connector, plus CH340E) | Unused parts | Pick one path |

## 3. Risks seen in other e-loads (forums, reviews, reference designs)

- **Oscillation** of the op-amp + MOSFET loop, triggered by gate-lead and DUT-lead inductance. Reported on builds of
  widely copied analog front ends. Simulate the loop with 5 to 20 nH of gate inductance and check phase
  margin before layout. Rev A was stable (≤ 1.5 % overshoot) with IRF530s; re-check with any new FET.
- **Advertised power is not sustainable power.** Rate from a measured thermal run, as Rev A did.
- **Switching MOSFETs in linear mode** (IRF530, IRFP260N) can fail by hot-spotting inside the die at low VGS, which
  ballast resistors do not prevent. Prefer FETs with a DC SOA line, or derate hard.
- **Op-amp offset** against a small shunt signal sets the low-current error (Rev A N3: 5 mA at code 0).
- **Undersized terminals and wiring**, no 4-wire sense, no hardware over-temperature or disconnect.
- Fan either always on or switched at the wrong point.

Ideas that would make the next revision stand out: operation down to 0 V (negative bias on the source
rail), auto-ranging current sense, a SCPI subset over USB (`*IDN?`, `CURR`, `MEAS:VOLT?`), SOA and thermal-model
enforcement in firmware (Rev A's SAFE build already has the thermal model), per-FET current telemetry.

## 4. Lessons log

Format: symptom → root cause → fix → check that catches it next time.

| # | Symptom | Root cause | Fix | Check next time |
|---|---|---|---|---|
| L1 | Load tops out at 1.93 A | Op-amps powered from the 4.096 V reference; IRF530 needs ≈ 6 to 7 V VGS | Op-amp rail ≥ 10 V above the source | Spreadsheet row: op-amp max output − source voltage at full scale ≥ VGS for full current at Tj max, from the FET's transfer curve |
| L2 | VSEN latched at 3.98 V | Feedback resistor on the + input | Swap R1/R4 | Simulate every op-amp stage once (DC sweep) before layout |
| L3 | Setpoint gain −8 % | 6.6 mΩ of shared return copper counted as sense resistance | Kelvin sense per loop, no shared return in the loop | DMM mV survey of the source path at 1 A at bring-up; compute expected copper mΩ during layout |
| L4 | DAC asked for ≈ 5.6 A at power-up | MCP4725 EEPROM held 2048 | Volatile DAC or zero at boot, plus hardware OFF | Read DAC power-up value before first power; bring-up step "load must be 0 A with MCU in reset" |
| L5 | MCU ADC pin above its absolute maximum | Analog output with no series R or clamp | Scale ≤ 3.0 V, series R + clamp | ERC-style check: every net into an MCU pin has a max-voltage annotation ≤ VDD |
| L6 | +5 V back-fed to 4.12 V from USB | Body diode in the OR-ing path | One power tree, no back-feed path | Power each input alone at bring-up and measure every rail |
| L7 | Fan never runs, MCU can't read temperature | Open-collector comparator with no pull-up; NTC net not routed to the MCU | NTC to ADC, fan on a PWM FET | Netlist check: every sensor net ends at a reader |
| L8 | Scope readings off by up to 0.24 V on CH1 | Scope offset error at large offsets | DC values from the DMM; per-channel gain from a probe check | Probe check run before every bench session |
| L9 | Two void captures | Trigger on a noisy node at full bandwidth; hysteresis larger than the edge | 20 MHz limit, trigger on the gate | Dry-run each capture setup on a known edge first |
| L10 | Current sweep ran past gate saturation | No stop rule in the script | Stop when a gate reaches its measured ceiling | Every sweep script states its stop rules in the printed plan |
| L11 | Odd low reading kept as "unexplained" | Probe clip lost contact | Re-seat and repeat | Repeat any outlier once before analysing it |
| L12 | 36 W and next-revision targets read as facts | Model results and plans written without labels | Label measured / fitted / design | Claims table audited before every README change |

## 5. Not tested on Rev A

- Hot plug from a stiff source (battery).
- The fan (none fitted).
- The SAFE firmware's limits (software over-current latch, heartbeat, thermal cutoff, power cap) were never tripped on the bench.
  The only hardware protection on Rev A is the blade fuse.
