"""Phase 3.8: thermal limit without a fan (P3). Constant current, PSU voltage stepped for 5, 10, 15 ... W.

    python -m bench.tests.p3_8_thermal --probes-ok --go

Temperature: the operator films a DMM with a K-type thermocouple on the heatsink next to Q2's tab. The script logs
wall-clock time on every row for syncing with the video, and writes `tc_readings.csv` with timestamps to fill in.
The gate voltage at constant current is logged as a junction-temperature proxy (VGS falls as the die heats).

Fixed-length steps (default 3 min): steady state is not awaited; each step's TC curve is fitted with
T = T_inf - dT*exp(-t/tau) to extrapolate the heatsink's steady state and time constant. After the last step, a hot gate-limited-ceiling sweep at 3 V
(codes 650..900) measures the current ceiling while hot, then a cool-down at ~0.1 A is logged.

Stops: operator presses the PSU OUTPUT button (heatsink >= 80 °C), or Ctrl-C, or creates results/STOP
(results/NEXT skips to the next step). Backstop: mean gate drop > GATE_DROP_ABORT V from the first reading.
"""
from __future__ import annotations

import csv
import time
from datetime import datetime

import numpy as np

from ..config import RESULTS
from ..safety import Bench, Aborted
from .common import parser, plan_and_go, start_run, load_cols, settle

MAP = "fets"
MIN_S, MAX_S = 240, 720
SLOPE_MV_MIN = 2.0            # mV/min on the gate ~ 0.4 K/min at about -5 mV/K
GATE_DROP_ABORT = 0.40        # V, ~80 K of die heating at about -5 mV/K (approximate backstop only)
GATE_DROP_WARN = 0.30
SAMPLE_S = 2.0


def code_for(i_a: float) -> int:
    return int(round((i_a - 0.0105) / 2.516e-3))      # 3.3 calibration (run 183314)


def check_files():
    if (RESULTS / "STOP").exists():
        (RESULTS / "STOP").unlink()
        raise Aborted("STOP file")
    if (RESULTS / "NEXT").exists():
        (RESULTS / "NEXT").unlink()
        return True
    return False


def main():
    p = parser(__doc__)
    p.add_argument("--i", type=float, default=1.5, help="constant current (A), below the 1.93 A gate ceiling")
    p.add_argument("--watts", default="10,20,30")
    p.add_argument("--step-min", type=float, default=3.0)
    p.add_argument("--cooldown-min", type=float, default=5.0)
    args = p.parse_args()
    watts = [float(w) for w in args.watts.split(",")]
    code = code_for(args.i)
    volts = [round(w / args.i, 2) for w in watts]
    if max(volts) > 30.0 or max(watts) > 35.0:
        raise SystemExit("plan exceeds the 30 V / 35 W hard limits")
    plan_and_go(f"""
Phase 3.8 thermal, no fan. Constant {args.i} A (code {code}), PSU ILIM {args.i + 0.3:.1f} A.
Power steps {watts} W -> PSU {volts} V, {args.step_min:g} min each (fixed). Then a hot ceiling sweep at 3 V
and {args.cooldown_min:g} min cool-down at ~0.1 A. Total ~{len(watts) * args.step_min + args.cooldown_min + 0.5:.0f} min.
OPERATOR: film the DMM (TC on the heatsink next to Q2's tab) with the PSU display in frame.
Press the PSU OUTPUT button if the heatsink reaches 80 °C or anything smells / smokes.""", args.go)

    with Bench(psu_on_dut=True) as b:
        ld, ps, sc = b.load, b.psu, b.scope
        run = start_run(b, "p3_8_thermal", MAP, args, {"i_set": args.i, "code": code, "watts": watts, "volts": volts,
                                                        "tc_location": "heatsink next to Q2 tab (operator video)"})
        # Fine, fixed scales: drift is what matters (offsets constant at fixed settings)
        sc.timebase(1e-3); sc.run_auto()
        for ch in (3, 4):
            sc.w(f":CHANnel{ch}:BWLimit 20M"); sc.w(f":CHANnel{ch}:SCALe 0.1"); sc.w(f":CHANnel{ch}:OFFSet -3.7")
        for ch in (1, 2):
            sc.w(f":CHANnel{ch}:BWLimit 20M"); sc.w(f":CHANnel{ch}:SCALe 0.02"); sc.w(f":CHANnel{ch}:OFFSet -0.09")
        tc_rows = []
        ld.dac(0); ld.disarm(); ld.clear()
        ps.output(False); ps.set_i(round(args.i + 0.3, 3)); ps.set_v(volts[0]); ps.output(True)
        settle(b, 1.0)
        ld.tier(4); ld.arm(); ld.dac(code)
        t_start = time.time()
        print(f"START {datetime.now():%H:%M:%S}  (PSU output on, {args.i} A)")
        g_ref = None
        aborted = None
        try:
            for w, v in zip(watts, volts):
                ps.set_v(v)
                t_step = time.time()
                hist = []
                last_print = 0.0
                tc_rows.append({"wall": datetime.now().strftime("%H:%M:%S"), "event": f"step {w:g} W start", "tc_C": ""})
                while True:
                    t_meas = time.time()
                    dc = sc.dc(items=("VAVG",))
                    snap = b.wait_fresh(t_meas)
                    cols = load_cols(b)
                    g = (dc["ch3_vavg"] + dc["ch4_vavg"]) / 2
                    g_ref = g if g_ref is None else g_ref
                    el = time.time() - t_step
                    hist.append((el, g))
                    hw = [(t, x) for t, x in hist if t >= el - 120]
                    slope = np.polyfit([t for t, _ in hw], [x for _, x in hw], 1)[0] * 60e3 if len(hw) > 10 else float("nan")
                    pw = snap["psu_v"] * snap["psu_i"]
                    run.row(phase="3.8", step=f"{w:g}W", wall=datetime.now().isoformat(timespec="seconds"),
                            t_run_s=time.time() - t_start, t_step_s=el, p_target_W=w, psu_vset=v, p_meas_W=pw,
                            gate_mean=g, gate_drop_V=g - g_ref, gate_slope_mV_min=slope, **cols, **dc)
                    if time.time() - last_print >= 15:
                        last_print = time.time()
                        print(f"{datetime.now():%H:%M:%S}  {w:4.0f} W  {el / 60:4.1f} min  P {pw:5.2f} W  I {snap['psu_i']:.3f} A  "
                              f"gate drop {(g - g_ref) * 1e3:6.1f} mV  slope {slope:5.2f} mV/min  {cols['psu_mode']}")
                        tc_rows.append({"wall": datetime.now().strftime("%H:%M:%S"), "event": f"{w:g} W {el / 60:.1f} min", "tc_C": ""})
                    if not snap["psu_status"]["output"]:
                        raise Aborted("PSU output switched off (operator)")
                    if snap["psu_status"]["cv"] is False:
                        raise Aborted("PSU went into CC")
                    if g - g_ref < -GATE_DROP_ABORT:
                        raise Aborted(f"gate drop {(g - g_ref):.3f} V exceeds backstop")
                    if g - g_ref < -GATE_DROP_WARN and int(el) % 30 < SAMPLE_S:
                        print("  WARNING: gate drop beyond 0.30 V: die is hot. Watch the heatsink reading.")
                    if check_files():
                        print("  NEXT file: advancing")
                        break
                    if el >= args.step_min * 60:
                        break
                    b.sleep(SAMPLE_S)
                tc_rows.append({"wall": datetime.now().strftime("%H:%M:%S"), "event": f"step {w:g} W end", "tc_C": ""})

            # Hot gate-limited ceiling at 3 V
            ps.set_v(3.0)
            ps.set_i(2.4)                 # above the gate ceiling, so the gates (not the PSU) limit the current
            settle(b, 1.0)
            tc_rows.append({"wall": datetime.now().strftime("%H:%M:%S"), "event": "hot ceiling sweep", "tc_C": ""})
            for c in range(650, 901, 10):
                ld.dac(min(c, 1100))
                settle(b, 0.6)
                t_meas = time.time()
                dc = sc.dc(chs=(3, 4), items=("VAVG",))
                snap = b.wait_fresh(t_meas)
                run.row(phase="3.8", step="hot_ceiling", wall=datetime.now().isoformat(timespec="seconds"),
                        t_run_s=time.time() - t_start, dac_code=c, **load_cols(b), **dc)
            print(f"{datetime.now():%H:%M:%S}  hot ceiling: max {max(r.get('psu_iout') or 0 for r in run._rows if r.get('step') == 'hot_ceiling'):.3f} A")
        except Aborted as e:
            aborted = str(e)
            print(f"ABORT: {e}")
            ld.query("DAC 0")

        # Cool-down at ~0.1 A (0.3 W) so the gate keeps reporting
        # Only after a normal finish or our own STOP / gate backstop; never after a monitor abort or operator OFF.
        if b.abort_reason is None and (aborted is None or "operator" not in aborted):
            try:
                ld.arm(); ps.set_v(3.0); ps.set_i(0.5)
                if not ps.status()["output"]:
                    ps.output(True)
                ld.dac(code_for(0.1))
                tc_rows.append({"wall": datetime.now().strftime("%H:%M:%S"), "event": "cool-down start (0.1 A)", "tc_C": ""})
                t_cd = time.time()
                last_print = 0.0
                while time.time() - t_cd < args.cooldown_min * 60:
                    t_meas = time.time()
                    dc = sc.dc(chs=(3, 4), items=("VAVG",))
                    b.wait_fresh(t_meas)
                    run.row(phase="3.8", step="cooldown", wall=datetime.now().isoformat(timespec="seconds"),
                            t_run_s=time.time() - t_start, t_step_s=time.time() - t_cd, **load_cols(b), **dc)
                    if time.time() - last_print >= 60:
                        last_print = time.time()
                        tc_rows.append({"wall": datetime.now().strftime("%H:%M:%S"),
                                        "event": f"cool-down {(time.time() - t_cd) / 60:.0f} min", "tc_C": ""})
                        print(f"{datetime.now():%H:%M:%S}  cool-down {(time.time() - t_cd) / 60:4.1f} min")
                    if check_files():
                        break
                    b.sleep(5.0)
            except Aborted as e:
                print(f"cool-down stopped: {e}")
        ld.dac(0); ld.disarm(); ps.output(False)
        print(f"END {datetime.now():%H:%M:%S}")
        with open(run.path("tc_readings.csv"), "w", newline="") as f:
            wr = csv.DictWriter(f, fieldnames=["wall", "event", "tc_C"])
            wr.writeheader()
            wr.writerows(tc_rows)
        run.close(aborted=aborted)
    print("Done:", run.dir.name)


if __name__ == "__main__":
    main()
