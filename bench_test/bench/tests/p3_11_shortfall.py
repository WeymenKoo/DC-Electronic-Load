"""Phase 3.11 (added): root cause of the -8 % setpoint gain (N2). Holds a steady current while the operator
measures the source path with a DMM in mV; logs PSU current, ISEN and both source voltages every 2 s.

    python -m bench.tests.p3_11_shortfall --probes-ok --go        # stop: create results/STOP (or --minutes)

Source path (netlist): Q1 S - J5 (Source1, sensed by U3A via R9) - R12 || R13 (0.2 Ω each) - Rshunt - R5 5 mΩ - GND.
At 1.0 A total (0.5 A per FET) the nominal drops are 50 mV across R12/R13 and 5 mV across R5.
"""
from __future__ import annotations

import time
from datetime import datetime

from ..config import RESULTS
from ..safety import Bench
from .common import parser, plan_and_go, start_run, load_cols, settle

MAP = "fets"


def main():
    p = parser(__doc__)
    p.add_argument("--code", type=int, default=393, help="393 = 1.00 A (3.3 calibration)")
    p.add_argument("--vpsu", type=float, default=3.0)
    p.add_argument("--minutes", type=float, default=10.0)
    p.add_argument("--no-scope", action="store_true", help="scope packed away: PSU + ISEN only")
    args = p.parse_args()
    plan_and_go(f"Phase 3.11: hold code {args.code} (~1.0 A) at {args.vpsu} V ({args.vpsu * 1.0:.1f} W) for up to "
                f"{args.minutes} min while the operator measures with the DMM. Stop: results/STOP.", args.go)
    with Bench(psu_on_dut=True, need_scope=not args.no_scope) as b:
        ld, ps, sc = b.load, b.psu, b.scope
        run = start_run(b, "p3_11_shortfall", None if args.no_scope else MAP, args,
                        {"code": args.code, "vpsu": args.vpsu, "scope": not args.no_scope})
        if sc:
            sc.timebase(1e-3); sc.run_auto()
            for ch in (1, 2):
                sc.w(f":CHANnel{ch}:BWLimit 20M"); sc.w(f":CHANnel{ch}:SCALe 0.01"); sc.w(f":CHANnel{ch}:OFFSet -0.05")
        ld.dac(0); ld.disarm(); ld.clear()
        ps.output(False); ps.set_i(1.3); ps.set_v(args.vpsu); ps.output(True)
        settle(b, 1.0)
        ld.tier(3); ld.arm(); ld.dac(args.code)          # tier 3 (cap 734): 393 is above tier 2 cap 367
        settle(b, 2.0)
        t0 = time.time()
        last = 0.0
        print(f"HOLD START {datetime.now():%H:%M:%S}")
        while time.time() - t0 < args.minutes * 60:
            if (RESULTS / "STOP").exists():
                (RESULTS / "STOP").unlink()
                print("STOP file")
                break
            t_meas = time.time()
            dc = sc.dc(chs=(1, 2), items=("VAVG",)) if sc else {"ch1_vavg": float("nan"), "ch2_vavg": float("nan")}
            snap = b.wait_fresh(t_meas)
            cols = load_cols(b)
            run.row(phase="3.11", step="hold", wall=datetime.now().isoformat(timespec="seconds"), dac_code=args.code,
                    **cols, **dc)
            if time.time() - last >= 10:
                last = time.time()
                print(f"{datetime.now():%H:%M:%S}  I {snap['psu_i']:.3f} A  ISEN {cols['isen_A']:.3f} A  "
                      f"Source1 (CH2) {dc['ch2_vavg'] * 1004.6:6.2f} mV  Source2 (CH1, offset err) {dc['ch1_vavg'] * 1e3:6.2f} mV",
                      flush=True)
            b.sleep(2.0)
        ld.dac(0); ld.disarm(); ps.output(False)
        if sc:
            for ch in (1, 2):
                sc.w(f":CHANnel{ch}:OFFSet 0")
        run.close()
    print("Done:", run.dir.name)


if __name__ == "__main__":
    main()
