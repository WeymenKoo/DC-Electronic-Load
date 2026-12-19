"""Phase 3.7: VSEN fault demonstration (P2). Load DISARMED (DAC 0); PSU stepped 0..20 V, ILIM 0.1 A.
DUT_VSEN at power TP1 (CH2) and the MCU's PA2 reading (vsen_raw) against PSU VOUT. A working VSEN would read
0.1 x V_DUT.

    python -m bench.tests.p3_7_vsen --probes-ok --go
"""
from __future__ import annotations

from ..safety import Bench
from .common import parser, plan_and_go, start_run, load_cols, settle

MAP = "vsen_ref"
VOLTS = [0.0, 1.0, 2.0, 3.0, 5.0, 7.5, 10.0, 15.0, 20.0]


def main():
    p = parser(__doc__)
    args = p.parse_args()
    plan_and_go(f"Phase 3.7 VSEN: load DISARMED, PSU {VOLTS} V, ILIM 0.1 A (the ~5 mA zero-code current flows: "
                f"{20 * 0.005:.1f} W at 20 V). Probe map '{MAP}'.", args.go)
    with Bench(psu_on_dut=True) as b:
        ld, ps, sc = b.load, b.psu, b.scope
        run = start_run(b, "p3_7_vsen", MAP, args, {"volts": VOLTS})
        sc.timebase(1e-3); sc.run_auto()
        sc.channel(2, True, 0.0, 5.0)
        ld.dac(0); ld.disarm(); ld.clear()
        ps.output(False); ps.set_i(0.1); ps.set_v(0.0); ps.output(True)
        for up in (True, False):                          # up then down: looks for hysteresis / latching
            for v in (VOLTS if up else VOLTS[::-1]):
                ps.set_v(v)
                settle(b, 1.2)
                dc = sc.dc(chs=(2,), items=("VAVG", "VMIN", "VMAX"))
                cols = load_cols(b)
                run.row(phase="3.7", step="up" if up else "down", psu_vset=v, **cols, **dc)
                print(f"{'up  ' if up else 'down'} PSU {cols['psu_vout']:6.2f} V  VSEN(TP1) {dc['ch2_vavg']:.3f} V  "
                      f"PA2 raw {cols['vsen_raw']:7.2f}  expected {0.1 * cols['psu_vout']:.3f} V")
            sc.screenshot(run.path(f"vsen_{'up' if up else 'down'}_20V.png") if up else run.path("vsen_down_0V.png"))
        ps.output(False)
        run.close()
    print("Done:", run.dir.name)


if __name__ == "__main__":
    main()
