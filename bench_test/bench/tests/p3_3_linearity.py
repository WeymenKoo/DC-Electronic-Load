"""Phase 3.3: linearity and calibration. PSU 3.0 V, tier 4. Fine steps at the low end (dead zone), 25-code steps
up to the gate ceiling (stops 1 point after a gate saturates).

    python -m bench.tests.p3_3_linearity --probes-ok --go
"""
from __future__ import annotations

import time

from ..safety import Bench, requested_amps
from .common import parser, plan_and_go, start_run, load_cols, settle
from .p3_1_current import CEIL_RAW, SAT_MARGIN

MAP = "fets"


def main():
    p = parser(__doc__)
    p.add_argument("--vpsu", type=float, default=3.0)
    p.add_argument("--ilim", type=float, default=2.2)
    p.add_argument("--dwell", type=float, default=1.0)
    args = p.parse_args()
    codes = list(range(0, 41, 2)) + list(range(50, 851, 25))
    plan_and_go(f"""
Phase 3.3 linearity: PSU {args.vpsu} V, ILIM {args.ilim} A, tier 4 (cap 1100).
{len(codes)} points: 0..40 step 2 (dead zone), 50..850 step 25; stops 1 point after gate saturation (~code 770).
Max PSU power {args.vpsu * args.ilim:.1f} W.""", args.go)
    with Bench(psu_on_dut=True) as b:
        ld, ps, sc = b.load, b.psu, b.scope
        run = start_run(b, "p3_3_linearity", MAP, args, {"vpsu": args.vpsu, "ilim": args.ilim, "codes": codes})
        sc.timebase(1e-3); sc.run_auto()
        ld.dac(0); ld.disarm(); ld.clear()
        ps.output(False); ps.set_i(args.ilim); ps.set_v(args.vpsu); ps.output(True)
        settle(b, 1.5)
        ld.tier(4); ld.arm()
        sat_seen = 0
        for code in codes:
            ld.dac(code)
            settle(b, args.dwell)
            t_meas = time.time()
            dc = sc.dc(items=("VAVG",))
            snap = b.wait_fresh(t_meas)
            sat = [ch for ch in (3, 4) if dc[f"ch{ch}_vavg"] > CEIL_RAW[ch] - SAT_MARGIN]
            cols = load_cols(b)
            run.row(phase="3.3", step="zero_ref" if code == 0 else "sweep", dac_code=code,
                    req_A=requested_amps(code, b.cfg), psu_vset=args.vpsu, psu_iset=args.ilim,
                    gate_saturated=",".join(f"G{c - 2}" for c in sat), **cols, **dc)
            print(f"code {code:4d}  PSU {snap.get('psu_i', float('nan')):6.3f} A  ISEN {cols['isen_A']:6.3f} A  "
                  f"raw {cols['isen_raw']:7.2f}  G1 {dc['ch3_vavg']:.3f}{'  SAT' if sat else ''}")
            if sat:
                sat_seen += 1
                if sat_seen >= 2:
                    break
        ld.dac(0); ld.disarm(); ps.output(False)
        run.close()
    print("Done:", run.dir.name)


if __name__ == "__main__":
    main()
