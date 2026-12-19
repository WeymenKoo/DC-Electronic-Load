"""All four probes on one DMM-measured node: per-channel DC error and gain factor at the standard setup.

    python -m bench.tests.p0_probecheck --probes-ok --go --dmm 4.093
"""
from __future__ import annotations

from ..safety import Bench
from .common import parser, plan_and_go, start_run, settle

MAP = "probecheck"


def main():
    p = parser(__doc__)
    p.add_argument("--dmm", type=float, required=True, help="DMM reading of the node (V)")
    args = p.parse_args()
    plan_and_go(f"Probe check: all four tips on CTL J10 (+4.096 V), grounds on GND. DMM = {args.dmm} V.", args.go)
    with Bench(need_psu=False, psu_on_dut=False) as b:
        run = start_run(b, "p0_probecheck", MAP, args, {"dmm_V": args.dmm})
        sc = b.scope
        sc.timebase(2e-3)
        sc.run_auto()
        settle(b, 1.5)
        res = {}
        for n in range(3):
            dc = sc.dc(items=("VAVG", "VPP"))
            run.row(phase="0", step=f"probecheck_{n}", dmm_V=args.dmm, **dc)
            settle(b, 0.5)
        sc.screenshot(run.path("probecheck.png"))
        print(f"\nDMM {args.dmm:.4f} V")
        for c in (1, 2, 3, 4):
            v = dc[f"ch{c}_vavg"]
            g = args.dmm / v if v else float("nan")
            res[f"ch{c}"] = {"vavg": v, "vpp": dc[f"ch{c}_vpp"], "error_pct": (v / args.dmm - 1) * 100, "gain": g}
            print(f"  CH{c}: {v:.4f} V  error {(v / args.dmm - 1) * 100:+6.2f} %  VPP {dc[f'ch{c}_vpp'] * 1e3:6.1f} mV")
        run.close(result=res)


if __name__ == "__main__":
    main()
