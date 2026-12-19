"""Phase 3.6: hot plug and current-limit recovery (P7: no anti-wind-up, gates sit at the rail with no current).

    python -m bench.tests.p3_6_hotplug --probes-ok --go

(a) Load armed at 1 A requested (code 367) with the PSU output OFF -> gates at the 4.09 V rail. PSU OUT1 (5 V,
    ILIM 2.0 A). Single shots at two timebases.
(b) PSU ILIM 0.5 A with 1 A requested (loops saturate, PSU in CC), then ILIM -> 2.0 A. Single shots.
Trigger: Gate1 (CH3) falling through 3.95 V (between the 4.09 V rail and ~3.73 V regulating at 1 A).
Probe map 'fets'. Source channels are set wide so the peak is not clipped.
Current estimate: I_total ~= Source1 / K_SRC, K_SRC from the 3.1 sweeps (0.0623 V per A total, equal sharing).
"""
from __future__ import annotations

import time

import numpy as np

from .. import probes
from ..safety import Bench
from .common import parser, plan_and_go, start_run, load_cols, settle

MAP = "fets"
K_SRC = 0.0623          # V at Source1 per A total (3.1, regulating, equal sharing)
TRIG_V = 3.95


def setup_transient(sc):
    for ch in (1, 2):                       # sources: -0.1 .. +0.7 V on screen (~11 A total)
        sc.w(f":CHANnel{ch}:BWLimit 20M"); sc.w(f":CHANnel{ch}:SCALe 0.1"); sc.w(f":CHANnel{ch}:OFFSet -0.3")
    for ch in (3, 4):                       # gates: 2.9 .. 4.5 V (0.34 V swing = 1.7 div)
        sc.w(f":CHANnel{ch}:BWLimit 20M"); sc.w(f":CHANnel{ch}:SCALe 0.2"); sc.w(f":CHANnel{ch}:OFFSet -3.7")
    sc.w(":ACQuire:TYPE NORMal")
    # Noise reject OFF: its hysteresis swallowed the 0.7-div gate edge at 0.5 V/div (run 182617, no triggers).
    sc.w(":TRIGger:NREJect 0")
    sc.memdepth(10000)


def capture(b, run, tag: str, tb: float, action, note: str) -> dict:
    sc = b.scope
    sc.timebase(tb, offset=tb * 3)          # trigger 3 div left of centre
    sc.edge_trigger(3, TRIG_V, slope="NEGative", sweep="SINGle")
    sc.single()
    t0 = time.time()
    while sc.q(":TRIGger:STATus?") not in ("WAIT",) and time.time() - t0 < 5:
        time.sleep(0.05)
    action()
    ok = sc.wait_stop(timeout=4.0)
    settle(b, 1.0)
    if not ok:
        sc.w(":STOP")
        print(f"{tag}: no trigger")
        run.row(phase="3.6", step=tag, note="no trigger: " + note, **load_cols(b))
        return {"triggered": False}
    sc.screenshot(run.path(f"hotplug_{tag}.png"))
    chans, t = {}, None
    for ch in (1, 2, 3, 4):
        t, v, _ = sc.waveform(ch)
        chans[f"ch{ch}_{probes.net(MAP, ch)}"] = v
    run.waveform(f"hotplug_{tag}", t, chans)
    s1 = chans[f"ch2_{probes.net(MAP, 2)}"] * 1.0046
    g1 = chans[f"ch3_{probes.net(MAP, 3)}"] * 1.0077
    k = max(1, int(0.2e-6 / float(np.median(np.diff(t)))))          # 0.2 µs smoothing for the peak
    s1s = np.convolve(s1, np.ones(k) / k, mode="same")
    post = s1s[t > t.max() - 0.2 * (t.max() - t.min())]
    res = {"triggered": True, "src1_peak_V": float(s1s.max()), "i_peak_est_A": float(s1s.max() / K_SRC),
           "i_final_est_A": float(np.median(post) / K_SRC), "t_peak_us": float(t[np.argmax(s1s)] * 1e6),
           "gate1_min_V": float(g1.min())}
    run.row(phase="3.6", step=tag, timebase=tb, note=note, **{k_: v for k_, v in res.items() if k_ != "triggered"},
            **load_cols(b))
    print(f"{tag}: peak ~{res['i_peak_est_A']:.2f} A at {res['t_peak_us']:.1f} µs, final ~{res['i_final_est_A']:.2f} A, "
          f"PSU now {b.latest.get('psu_i')} A")
    return res


def main():
    p = parser(__doc__)
    p.add_argument("--vpsu", type=float, default=5.0)
    p.add_argument("--code", type=int, default=367)
    p.add_argument("--timebases", default="50e-6,1e-3")
    args = p.parse_args()
    tbs = [float(x) for x in args.timebases.split(",")]
    plan_and_go(f"""
Phase 3.6 hot plug / recovery. Setpoint code {args.code} ({args.code * 2.7273e-3:.2f} A requested, ~0.94 A actual), tier 2.
(a) PSU {args.vpsu} V ILIM 2.0 A switched OFF->ON with the load armed, at {tbs} s/div.
(b) PSU ILIM 0.5 A (CC, loops saturated) -> 2.0 A, at {tbs} s/div.
Firmware OCP (tier 2) = 1.5 A for 3 ms: if it trips, that is recorded (and the run aborts).""", args.go)

    with Bench(psu_on_dut=True) as b:
        ld, ps, sc = b.load, b.psu, b.scope
        run = start_run(b, "p3_6_hotplug", MAP, args, {"vpsu": args.vpsu, "code": args.code, "timebases": tbs,
                                                        "k_src_V_per_A": K_SRC, "trig_V": TRIG_V})
        ld.dac(0); ld.disarm(); ld.clear()
        ps.output(False); ps.set_v(args.vpsu); ps.set_i(2.0)
        setup_transient(sc)
        ld.tier(2); ld.arm()
        res = {}

        # (a) hot plug
        for tb in tbs:
            ps.output(False)
            settle(b, 2.0)
            ld.dac(args.code)                 # setpoint present, no current -> gates at the rail
            settle(b, 0.5)
            res[f"a_hotplug_{tb * 1e6:g}us"] = capture(b, run, f"a_hotplug_{tb * 1e6:g}us", tb,
                                                       lambda: ps.write("OUT1"), "PSU OUT0->OUT1, load armed at setpoint")
            settle(b, 1.0)

        # (b) current-limit recovery
        for tb in tbs:
            ps.set_i(0.5)
            if not ps.status()["output"]:
                ps.output(True)
            settle(b, 1.5)                    # PSU in CC at 0.5 A, loops saturated
            run.row(phase="3.6", step="b_saturated", note="ILIM 0.5 A, 1 A requested", **load_cols(b))
            res[f"b_recover_{tb * 1e6:g}us"] = capture(b, run, f"b_recover_{tb * 1e6:g}us", tb,
                                                       lambda: ps.write("ISET1:2.000"), "ILIM 0.5 -> 2.0 A")
            settle(b, 1.0)

        ld.dac(0); ld.disarm(); ps.output(False)
        sc.w(":TRIGger:NREJect 0")
        for ch in (1, 2, 3, 4):
            sc.w(f":CHANnel{ch}:OFFSet 0")
        sc.timebase(1e-3, 0)
        sc.run_auto()
        run.close(results=res)
    print("Done:", run.dir.name)


if __name__ == "__main__":
    main()
