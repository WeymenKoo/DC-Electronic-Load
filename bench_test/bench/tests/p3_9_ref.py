"""Phase 3.9: +4.096V reference (J10) under load (P4: shared reference). Current swept 0 -> gate ceiling at 3 V;
J10 on CH1 at 5 mV/div around 4.09 V (drift only: CH1's offset error is constant at fixed settings).

    python -m bench.tests.p3_9_ref --probes-ok --go --dmm-idle 4.093
"""
from __future__ import annotations

import time

from ..safety import Bench
from .common import parser, plan_and_go, start_run, load_cols, settle

MAP = "vsen_ref"
CODES = [0, 100, 200, 300, 400, 500, 600, 700, 750, 600, 400, 200, 0]


def main():
    p = parser(__doc__)
    p.add_argument("--dmm-idle", type=float, default=None, help="DMM reading of J10 at idle (V)")
    p.add_argument("--dwell", type=float, default=2.0)
    args = p.parse_args()
    plan_and_go(f"Phase 3.9 reference drift: PSU 3.0 V ILIM 2.2 A, tier 4, codes {CODES}, dwell {args.dwell} s. "
                f"CH1 on J10 at 5 mV/div.", args.go)
    with Bench(psu_on_dut=True) as b:
        ld, ps, sc = b.load, b.psu, b.scope
        run = start_run(b, "p3_9_ref", MAP, args, {"codes": CODES, "dmm_idle": args.dmm_idle})
        sc.timebase(1e-3); sc.run_auto()
        sc.w(":CHANnel1:BWLimit 20M"); sc.w(":CHANnel1:SCALe 0.005"); sc.w(":CHANnel1:OFFSet -4.09")
        ld.dac(0); ld.disarm(); ld.clear()
        ps.output(False); ps.set_i(2.2); ps.set_v(3.0); ps.output(True)
        settle(b, 2.0)
        ld.tier(4); ld.arm()
        for code in CODES:
            ld.dac(code)
            settle(b, args.dwell)
            t_meas = time.time()
            dc = sc.dc(chs=(1,), items=("VAVG",))
            snap = b.wait_fresh(t_meas)
            cols = load_cols(b)
            run.row(phase="3.9", step="sweep", dac_code=code, **cols, **dc)
            print(f"code {code:4d}  I {snap.get('psu_i'):6.3f} A  J10 (CH1, relative) {dc['ch1_vavg'] * 1e3:9.2f} mV  "
                  f"VREFINT {cols['vrefint_raw']:.2f}")
        ld.dac(0); ld.disarm(); ps.output(False)
        sc.w(":CHANnel1:OFFSet 0")
        run.close()
    print("Done:", run.dir.name)


if __name__ == "__main__":
    main()
