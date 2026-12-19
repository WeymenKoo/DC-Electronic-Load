# AI-assisted bench workflow (Claude)

This page records how I used Claude (Anthropic's AI assistant) to characterise the DC load Rev A on the bench, what it actually did, where it was wrong, and how each of its outputs was checked. Claude's role on this board was bench testing only: instrument control (including the locked-down test firmware the board ran during the tests), test scripts, data analysis and the write-up. I designed the PCB without AI; both boards were built in Nov 2024, two years before any of this. Every picture below is made from files already in this repo, and each caption names them.

**Status:** Rev A is built and measured (21 Nov 2026, [BENCH.md](../../BENCH.md)). Voltage readback does not work (finding P2). Not tested: a stiff source such as a battery, and the 12 V control supply. The project is on hiatus.

## Summary

| | |
|---|---|
| What I did | Both PCBs (2024, no AI). The test plan, the order of tests and the hard limits (PSU current limit before every output-on, power and current ceilings). All probing, wiring and DMM measurements. Every decision on what a result means, and every sign-off. |
| What Claude did | Instrument drivers (KORAD KA3005P, RIGOL DHO804, the load), the locked-down TEST firmware, one script per test with a safety monitor, the analysis and plots, the thermal model, labels on every scope capture, and drafts of the write-up |
| What the team did | Nothing; this is a solo project |
| How it saw the bench | Only through files and instrument readings: CSV, `meta.json`, scope screenshots and waveform CSVs, frames from my phone video, and DMM values I typed into the chat |
| What it could not do | Touch the bench. It could not move a probe, read the DMM, see a loose clip, or press the PSU's OUTPUT button. |
| Time | **Measured:** 27 logged runs in 3 h 55 min (21 Nov 2026, 17:22 to 21:17), committed at 21:41 the same day. TEST firmware compiled at 05:09 that morning. |

## The loop

Blue is AI-generated, green is me, grey is a tool or the bench.

```mermaid
flowchart TD
    classDef ai fill:#DCEBFA,stroke:#1F77B4,color:#0B2545
    classDef human fill:#DFF3E1,stroke:#2CA02C,color:#12351A
    classDef tool fill:#EEEEEE,stroke:#888888,color:#222222

    P["Test plan and hard limits<br/>me"]:::human
    F["TEST firmware: DAC 0 at power-up,<br/>ARM, 2 s heartbeat, capped DAC<br/>Claude"]:::ai
    S["One script per test:<br/>prints its plan, sets PSU limit,<br/>3 Hz safety monitor<br/>Claude"]:::ai
    G["I read the printed plan,<br/>wire probes, say go"]:::human
    B["KA3005P, DHO804, the load<br/>run folder: data.csv, meta.json,<br/>scope PNG, waveform CSV"]:::tool
    D["DMM and thermocouple<br/>read by me"]:::tool
    A["Analysis: plots, fits,<br/>thermal model, labelled captures<br/>Claude"]:::ai
    C["Check against DMM and PSU,<br/>decide each finding's status<br/>me"]:::human
    W["Write-up draft<br/>Claude"]:::ai
    R["Edit and claims audit<br/>me"]:::human

    P --> F --> S --> G --> B --> A --> C
    D --> C
    C -. rerun or new test .-> S
    C --> W --> R
    R -. wrong claim .-> W
```

## Rules I kept

1. **Limits live in hardware and firmware, not in the script.** The PSU current limit was set before every output-on and was the hard cap. The firmware switched off after 2 s without a command, on over-current and on watchdog reset. The script's safety monitor was a third layer: it aborted in a fixed order (DAC 0, disarm, PSU off).
2. **DC values come from the DMM and the PSU; the scope gives shapes.** A probe check ran before any test (`results/2026-11-21_173245_p0_probecheck`). It found CH1 reading about 6 % low with an offset error, so CH1 was only used for slopes and relative changes.
3. **Every run gets a folder, and failed runs stay.** Void and superseded runs are kept and marked in their `meta.json`, so the record shows what went wrong as well as what worked.
4. **Raw files are never edited.** Labels go into a new file in `scope_annotated/`; the original screenshot stays in its run folder.
5. **A number that was not measured says so.** The 36 W continuous figure is labelled "from a thermal model". Future targets that I never confirmed were removed.

## 1. Instrument control and the TEST firmware

Claude wrote the drivers in [`bench_test/bench/instruments/`](../../bench_test/bench/instruments): KA3005P over serial, DHO804 over USBTMC/VISA, and the load's own serial protocol. [`config.py`](../../bench_test/bench/config.py) finds the instruments by USB VID:PID and applies the per-channel probe gains from the probe check.

The board ran a TEST build of the firmware ([`firmware/`](../../firmware/README.md), `-DBENCH_BUILD=ON`) written for this session: DAC at 0 on power-up, an `ARM` command, a DAC cap per current tier, and a 2 s heartbeat. Every `meta.json` records the firmware ID, the instruments, the probe map and the conditions.

Each test script printed its plan before touching anything. An excerpt from the thermal run's log:

```
Phase 3.8 thermal, no fan. Constant 1.5 A (code 592), PSU ILIM 1.8 A.
Power steps [10.0, 20.0, 30.0] W -> PSU [6.67, 13.33, 20.0] V, 3 min each (fixed). ...
OPERATOR: film the DMM (TC on the heatsink next to Q2's tab) with the PSU display in frame.
Press the PSU OUTPUT button if the heatsink reaches 80 °C or anything smells / smokes.
...
[abort] end of test: DAC 0, DISARM, OUT0 sent
```

The per-test scripts are not published; only the drivers are.

| Time (21 Nov) | Test | Run folder |
|---|---|---|
| 17:22 to 17:40 | Rails, probe check, DAC chain | `172238` to `173942` |
| 17:56 to 18:11 | Current tiers 1 to 4 (finds the 1.93 A ceiling) | `175607` to `181147` |
| 18:19 to 18:35 | Load steps, hot plug, linearity, dropout | `181936` to `183545` |
| 18:56 to 18:58 | Voltage readback, reference | `185623` to `185831` |
| 20:25 to 20:48 | Large steps, thermal run | `202523` to `202620` |
| 21:11 to 21:17 | Source-path DMM survey (finding N2) | `211155` |

## 2. Scope captures: raw against labelled

Every scope screenshot was saved by the script as it was taken. Afterwards Claude added a title, the conditions, a channel legend (signal, probe point, scale, offset) and call-outs. The 10-90 % time and the overshoot are computed from the logged waveform, not read off the screen.

![Raw scope screenshot next to the labelled version of the same file](img/01-raw-vs-labelled-capture.png)

*Left: `bench_test/results/2026-11-21_182042_p3_5_step_5V/step_rise_20us.png`. Right: `bench_test/scope_annotated/182042_p3_5_step_5V__step_rise_20us.png`. Placed side by side, nothing else changed.*

All 40 labelled captures are in [`bench_test/scope_annotated/`](../../bench_test/scope_annotated). Superseded runs are labelled as superseded on the capture.

## 3. Analysis: the capture against the logged data

The same run, seen two ways: the scope screen, and the waveform CSV the script pulled from the scope, plotted for all four edges at 5 V and 12 V. The two agree: 11 to 13 µs rise and fall (10-90 %), ≤ 1.5 % overshoot, no ringing.

![Labelled scope capture next to the Python plot of the same run](img/02-labelled-capture-vs-plot.png)

*Left: `bench_test/scope_annotated/182042_p3_5_step_5V__step_rise_20us.png`. Right: `bench_test/results/_combined/plot_3_5_step_20us.png`.*

**Prediction against measurement (finding N2).** The setpoint gain was 8 % low. A script held the load at 1.002 A for up to 15 minutes while I measured each segment of the source path with the DMM in mV, I proposed the survey; Claude worked out what the readings meant. Readings are in [`dmm_readings.csv`](../../bench_test/results/2026-11-21_211155_p3_11_shortfall/dmm_readings.csv). The survey found 6.6 mΩ of copper in the shared return, which predicts a 9 % shortfall against the 8 % measured. The current readback (INA240 across R5 alone) is unaffected, which is why it agrees with the PSU.

## 4. Thermal: video frames to a model

No logging thermometer was available. I filmed the DMM (thermocouple on the heatsink at Q2's thermal pad) with the PSU display in the same frame. Claude pulled frames from my video, read 90 of them, synced them to the PC log using four steps visible on the PSU display (±1.5 s), and fitted a two-pole thermal model.

![Video frame contact sheet next to the thermal readings and fitted model](img/03-video-frames-to-thermal-model.png)

*Left: top of `bench_test/results/2026-11-21_202620_p3_8_thermal/video_evidence/sheet_fixed_0.jpg`. Right: `plot_3_8_thermal.png` from the same folder. Readings: `tc_video_readings.csv`; fit: `thermal_fit.json`.*

| | Value | Label |
|---|---|---|
| Heatsink to ambient | 0.12 K/W (τ 17 s) + 0.87 K/W (τ 9.2 min) = 0.99 K/W, fit rms 0.20 K over 96 points | measured, fitted |
| Run | 10, 20 and 30 W for 3 min each, hot ceiling sweep, cool-down; 20:26 to 20:48 | measured |
| Continuous power, no fan | ≈ 36 W for Tj ≤ 125 °C (band 29 to 48 W) | **from the model**; 36 W itself was not run |

The model's limits are stated in BENCH.md: one thermocouple point, and a 23-minute run cannot see a pole slower than about 30 minutes.

## 5. Write-up

Claude drafted [BENCH.md](../../BENCH.md), [`bench_test/README.md`](../../bench_test/README.md) and [`next-revision/`](../../next-revision/README.md) from the run folders; I edited them. Each number in the tables names the run folder it came from.

## Mistakes the AI made

| Mistake | Effect | What caught it |
|---|---|---|
| Current-tier script had no stop rule for gate saturation | Tier 3 run superseded and rerun 2 min later with the rule (`180512` → `180636`) | Me: I asked for a stop rule on gate saturation |
| Step capture triggered on Source1 at full bandwidth | False trigger on noise; run void (`181936`) | The capture itself; rerun at 20 MHz, triggered on Gate1 |
| Hot-plug trigger hysteresis larger than the 0.7-division gate edge | No triggers; run void (`182617`) | Empty capture; rerun 2 min later |
| One low voltage-readback reading at 7.5 V kept as "unexplained" | None in the results | Analysis showed the stage can only latch high; I found the probe clip had lost contact |
| A USB power loss logged as a board event | None | Me: I had not plugged the USB-C back in |
| Next-revision notes asked for an "isolated" power tree | Wrong requirement in the notes | Me, the next morning (commit `bdef23e`) |
| 36 W written without saying it came from a model; next-revision targets (10 A, 150 W) written as a plan | Overclaim on the README | My claims audit, 16 Dec (commit `57074fd`) |

The pattern: its arithmetic and fits on data it had were reliable. Its first guesses about the physical setup (trigger settings, stop conditions, what a strange reading meant) were not, and only the bench or I could catch those. Its first drafts also tended to state targets and model results as facts.

## What I would do the same way next time

1. **Have the script print its plan and limits before the output goes on**, so the run can be checked against the test plan before anything is powered.
2. **Run a probe check first** and write the per-channel gain into the config, so every plot is corrected the same way.
3. **Keep void runs in the record.** Three of the 27 runs failed, and the reason is written in each one's `meta.json`.
4. **Pair every labelled or processed picture with its raw file.**
5. **Label every number as measured, fitted or design** before it reaches a README, and audit the claims against one table.

## Reproducing the pictures

- `img/01` and `img/02` are existing repo files placed side by side, scaled to the same height, unmodified otherwise.
- `img/03` is the top 1220 px of `sheet_fixed_0.jpg` next to `plot_3_8_thermal.png`.
- The composites were saved as new PNG files with no EXIF or text metadata.
