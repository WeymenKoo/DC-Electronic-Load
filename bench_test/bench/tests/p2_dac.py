"""Phase 2: DAC transfer (LOAD_CTRL, Control_Voltage) and the gate-drive ceiling, with NO DUT connected.

    python -m bench.tests.p2_dac --probes-ok --go
"""
from __future__ import annotations

from ..safety import Bench
from .common import parser, plan_and_go, start_run, load_cols, settle

MAP = "dac"
CODES = list(range(0, 1467, 100)) + [1467]


def main():
    p = parser(__doc__)
    p.add_argument("--dwell", type=float, default=0.6)
    args = p.parse_args()
    plan_and_go(f"""
Phase 2 DAC transfer, NO DUT (PSU must be disconnected from DUT+/DUT-).
Tier 5 (cap {CODES[-1]}), codes {CODES[0]}..{CODES[-1]} step 100, dwell {args.dwell} s.
Expected: LOAD_CTRL = 1.000 mV/code, Control_Voltage = 0.150 x LOAD_CTRL, gates rise to the LMV358 high rail.
Probe map '{MAP}'.""", args.go)

    with Bench(psu_on_dut=False) as b:
        st = b.psu.status()
        if st["output"]:
            raise SystemExit("PSU output is ON: this test needs no DUT. Turn it off / disconnect it.")
        run = start_run(b, "p2_dac_transfer", MAP, args, {"codes": CODES})
        sc, ld = b.scope, b.load
        sc.timebase(1e-3)
        sc.run_auto()
        ld.clear(); ld.tier(5); ld.arm()
        for code in CODES:
            ld.dac(code)
            settle(b, args.dwell)
            dc = sc.dc(items=("VAVG", "VPP"))
            run.row(phase="2", step="dac_sweep", dac_code=code, **load_cols(b), **dc)
            print(f"code {code:5d}: LOAD_CTRL {dc['ch1_vavg']:.4f} V  CtrlV {dc['ch2_vavg']:.4f} V  "
                  f"G1 {dc['ch3_vavg']:.3f} V  G2 {dc['ch4_vavg']:.3f} V")
            if code in (0, 700, 1467):
                sc.screenshot(run.path(f"dac_{code:04d}.png"))
        ld.dac(0)
        ld.disarm()
        settle(b, args.dwell)
        dc = sc.dc(items=("VAVG",))
        run.row(phase="2", step="after_disarm", dac_code=0, **load_cols(b), **dc)
        run.close()
    print("Done. Plot with: python -m bench.report", run.dir.name)


if __name__ == "__main__":
    main()
