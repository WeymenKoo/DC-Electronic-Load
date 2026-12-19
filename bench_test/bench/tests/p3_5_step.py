"""Phase 3.5: loop step response (P8). Square wave between two DAC codes; single captures of both edges.

    python -m bench.tests.p3_5_step --vpsu 5 --probes-ok --go
    python -m bench.tests.p3_5_step --vpsu 12 --probes-ok --go

Probe map 'fets' (no moves after 3.1): CH1 Source2, CH2 Source1, CH3 Gate1, CH4 Gate2. Trigger on CH2 (Source1).
Each channel is centred on its own two levels (measured at code a and code b first) with a finer scale; offsets are
only used for display here, levels come from the DC reads. Full bandwidth.
"""
from __future__ import annotations

import time

import numpy as np

from .. import probes
from ..instruments.dho804 import nice_scale
from ..safety import Bench
from .common import parser, plan_and_go, start_run, load_cols, settle

MAP = "fets"


def main():
    p = parser(__doc__)
    p.add_argument("--vpsu", type=float, default=5.0)
    p.add_argument("--ilim", type=float, default=2.0)
    p.add_argument("--a", type=int, default=184, help="low code (0.5 A requested)")
    p.add_argument("--b", type=int, default=551, help="high code (1.5 A requested)")
    p.add_argument("--half-ms", type=int, default=50)
    p.add_argument("--timebases", default="20e-6,200e-6", help="s/div list, one capture pair per timebase")
    p.add_argument("--avg", type=int, default=16, help="scope averages per capture")
    p.add_argument("--cycles", type=int, default=30, help="STEP cycles per capture (>= avg)")
    args = p.parse_args()
    tbs = [float(x) for x in args.timebases.split(",")]
    plan_and_go(f"""
Phase 3.5 step response at {args.vpsu:.1f} V, ILIM {args.ilim:.2f} A, tier 4.
STEP {args.a} <-> {args.b} ({args.a * 2.7273e-3:.2f} <-> {args.b * 2.7273e-3:.2f} A requested), half period {args.half_ms} ms.
Captures: rising + falling edge at each of {tbs} s/div. Peak power {args.vpsu * args.b * 2.7273e-3 * 0.92:.1f} W.
Probe map '{MAP}', 20 MHz BW, {args.avg}x averaged, trigger Gate1.""", args.go)

    with Bench(psu_on_dut=True) as b:
        ld, ps, sc = b.load, b.psu, b.scope
        run = start_run(b, f"p3_5_step_{args.vpsu:g}V", MAP, args,
                        {"vpsu": args.vpsu, "ilim": args.ilim, "code_a": args.a, "code_b": args.b,
                         "half_ms": args.half_ms, "timebases": tbs})
        sc.timebase(1e-3)
        sc.run_auto()
        ld.dac(0); ld.disarm(); ld.clear()
        ps.output(False); ps.set_i(args.ilim); ps.set_v(args.vpsu); ps.output(True)
        settle(b, 1.0)
        ld.tier(4); ld.arm()

        # DC levels at a and b (20 MHz BW, standard scaling) for scaling and for the record
        lv = {}
        for tag, code in (("a", args.a), ("b", args.b)):
            ld.dac(code)
            settle(b, 1.0)
            lv[tag] = sc.dc(items=("VAVG",))
            run.row(phase="3.5", step=f"level_{tag}", dac_code=code, **load_cols(b), **lv[tag])
        ld.dac(args.a)

        # Transient setup: 20 MHz BW (loop is ~1 MHz GBW), each channel centred between its two levels,
        # trigger on Gate1 (0.4 V step, clear of the ~60 mV clip noise), 16-edge averaging.
        for ch in (1, 2, 3, 4):
            va, vb = lv["a"][f"ch{ch}_vavg"], lv["b"][f"ch{ch}_vavg"]
            span = abs(vb - va) * 1.8 + 0.02
            sc.w(f":CHANnel{ch}:BWLimit 20M")
            sc.w(f":CHANnel{ch}:SCALe {nice_scale(span):g}")
            sc.w(f":CHANnel{ch}:OFFSet {-(va + vb) / 2:g}")
        trig = (lv["a"]["ch3_vavg"] + lv["b"]["ch3_vavg"]) / 2
        sc.memdepth(10000)
        sc.w(":ACQuire:TYPE AVERages")
        sc.w(f":ACQuire:AVERages {args.avg}")
        sc.w(":TRIGger:NREJect 1")

        results = {}
        for tb in tbs:
            for slope in ("POSitive", "NEGative"):
                tag = f"{'rise' if slope == 'POSitive' else 'fall'}_{tb * 1e6:g}us"
                sc.timebase(tb, offset=tb * 3)          # trigger 3 div left of centre: more post-edge time
                sc.edge_trigger(3, trig, slope=slope, sweep="NORMal")
                sc.w(":RUN")
                b.sleep(0.4)
                ld.query(f"STEP {args.a} {args.b} {args.half_ms} {args.cycles}")
                t0 = time.time()
                while ld.query("STEP?").startswith("1") and time.time() - t0 < args.cycles * args.half_ms * 2e-3 + 3:
                    b.sleep(0.1)
                sc.w(":STOP")
                ld.dac(args.a)
                b.sleep(0.3)
                sc.screenshot(run.path(f"step_{tag}.png"))
                chans, t = {}, None
                for ch in (1, 2, 3, 4):
                    t, v, _ = sc.waveform(ch)
                    chans[f"ch{ch}_{probes.net(MAP, ch)}"] = v
                run.waveform(f"step_{tag}", t, chans)
                g1 = chans[f"ch3_{probes.net(MAP, 3)}"]
                results[tag] = {"gate1_pp_V": float(np.ptp(g1)), "points": int(len(t))}
                run.row(phase="3.5", step=tag, timebase=tb, trig_level=trig, averages=args.avg, **load_cols(b))
                print(f"{tag}: captured {len(t)} pts, Gate1 pp {np.ptp(g1):.3f} V")

        sc.w(":ACQuire:TYPE NORMal")
        sc.w(":TRIGger:NREJect 0")
        ld.dac(0); ld.disarm(); ps.output(False)
        for ch in (1, 2, 3, 4):
            sc.w(f":CHANnel{ch}:BWLimit 20M")
        sc.timebase(1e-3, 0)
        sc.run_auto()
        run.close(levels=lv, captures=results)
    print("Done:", run.dir.name)


if __name__ == "__main__":
    main()
