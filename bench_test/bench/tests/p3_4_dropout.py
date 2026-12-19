"""Phase 3.4: minimum operating voltage. Fixed setpoint, PSU voltage swept down; dropout = current < 98 % of the
value at the starting voltage. The PSU reads its own terminals: lead drop (I x R_leads) is included.

    python -m bench.tests.p3_4_dropout --probes-ok --go
"""
from __future__ import annotations

import time

import numpy as np

from ..safety import Bench
from .common import parser, plan_and_go, start_run, load_cols, settle
from .p3_1_current import CEIL_RAW, SAT_MARGIN

MAP = "fets"
# Codes for ~0.5 A, ~1.0 A actual and close to the gate-limited ceiling (3.1 fit: I = 2.508 mA/code + 15 mA)
SETPOINTS = {"0.5A": 193, "1.0A": 393, "1.9A": 752}


def main():
    p = parser(__doc__)
    p.add_argument("--dwell", type=float, default=1.0)
    p.add_argument("--only", default="", help="comma list of setpoint names to run")
    args = p.parse_args()
    volts = [round(v, 2) for v in np.arange(3.0, 0.99, -0.1)] + [round(v, 2) for v in np.arange(0.95, 0.04, -0.05)]
    sel = {k: v for k, v in SETPOINTS.items() if not args.only or k in args.only.split(",")}
    plan_and_go(f"""
Phase 3.4 dropout: setpoints {sel}, tier 4. PSU swept {volts[0]} -> {volts[-1]} V ({len(volts)} points each),
ILIM = setpoint + 0.3 A, dwell {args.dwell} s. Max power ~{3.0 * 2.2:.1f} W.""", args.go)
    with Bench(psu_on_dut=True) as b:
        ld, ps, sc = b.load, b.psu, b.scope
        run = start_run(b, "p3_4_dropout", MAP, args, {"setpoints": sel, "volts": volts})
        sc.timebase(1e-3); sc.run_auto()
        ld.dac(0); ld.disarm(); ld.clear()
        ld.tier(4)
        summary = {}
        for name, code in sel.items():
            ilim = round(float(name[:-1]) + 0.3, 3)
            ps.output(False); ps.set_i(ilim); ps.set_v(volts[0]); ps.output(True)
            settle(b, 1.0)
            ld.arm(); ld.dac(code)
            settle(b, 1.5)
            i_ref = None
            for v in volts:
                ps.set_v(v)
                settle(b, args.dwell)
                t_meas = time.time()
                dc = sc.dc(chs=(3, 4), items=("VAVG",))
                snap = b.wait_fresh(t_meas)
                i = snap.get("psu_i", float("nan"))
                i_ref = i if i_ref is None else i_ref
                sat = [ch for ch in (3, 4) if dc[f"ch{ch}_vavg"] > CEIL_RAW[ch] - SAT_MARGIN]
                run.row(phase="3.4", step=name, dac_code=code, psu_vset=v, psu_iset=ilim, i_ref=i_ref,
                        i_frac=i / i_ref if i_ref else float("nan"), gate_saturated=",".join(f"G{c - 2}" for c in sat),
                        **load_cols(b), **dc)
                print(f"{name} V {v:4.2f}  Vout {snap.get('psu_v'):5.2f}  I {i:6.3f} A ({i / i_ref * 100:5.1f} %)  "
                      f"G1 {dc['ch3_vavg']:.3f}{'  SAT' if sat else ''}")
                if name not in summary and i < 0.98 * i_ref:
                    summary[name] = {"dropout_V": v, "i_ref": i_ref, "i_at_dropout": i}
            ld.dac(0); ld.disarm(); ps.output(False)
            settle(b, 1.0)
        run.close(summary=summary)
        print("Dropout (first V with I < 98 %):", summary)
    print("Done:", run.dir.name)


if __name__ == "__main__":
    main()
