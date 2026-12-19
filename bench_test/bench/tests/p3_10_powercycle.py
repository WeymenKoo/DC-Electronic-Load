"""Phase 3.10 (added): control-power loss and return with the DUT live. What does the load do to a DUT when the
USB-C (the load's only supply) is pulled, and when it is plugged back in?

    python -m bench.tests.p3_10_powercycle --probes-ok --go

PSU 5 V, ILIM 0.5 A (caps any pulse), load armed at ~0.3 A. The safety monitor watches the PSU only (the load's
serial link disappears by design). Two single-shot captures, each with an operator window:
  (1) UNPLUG: trigger Gate1 falling through 2.0 V.          Operator pulls the USB-C at J3 within WINDOW_S.
  (2) REPLUG: trigger Gate1 rising through 1.0 V; the current (Source1/2) is read from the same capture.
      Operator plugs it back in within WINDOW_S.
Probe map 'fets'.
"""
from __future__ import annotations

import threading
import time

import numpy as np

from .. import probes
from ..config import find_serial, LOAD_VIDPID
from ..instruments.eload import ELoad
from ..safety import Bench
from .common import parser, plan_and_go, start_run, settle

MAP = "fets"
WINDOW_S = 60
K_SRC = 0.0623            # V at Source1 per A total (3.1)


def heartbeat(ld: ELoad, stop: threading.Event):
    while not stop.is_set():
        try:
            ld.query("MEAS?", lock_timeout=0.5)
        except Exception:
            pass                       # link gone after the unplug: expected
        stop.wait(0.4)


def grab(b, run, tag):
    sc = b.scope
    sc.screenshot(run.path(f"power_{tag}.png"))
    chans, t = {}, None
    for ch in (1, 2, 3, 4):
        t, v, _ = sc.waveform(ch)
        chans[f"ch{ch}_{probes.net(MAP, ch)}"] = v
    run.waveform(f"power_{tag}", t, chans)
    s1 = chans[f"ch2_{probes.net(MAP, 2)}"] * 1.0046
    k = max(1, int(round(20e-6 / float(np.median(np.diff(t))))))
    s1s = np.convolve(np.pad(s1, (k // 2, k - 1 - k // 2), mode="edge"), np.ones(k) / k, mode="valid")
    res = {"i_peak_A_20us": float(s1s.max() / K_SRC), "i_min_A_20us": float(s1s.min() / K_SRC),
           "t_peak_ms": float(t[np.argmax(s1s)] * 1e3), "gate1_max_V": float(chans[f"ch3_{probes.net(MAP, 3)}"].max())}
    run.row(phase="3.10", step=tag, **res, psu_vout=b.latest.get("psu_v"), psu_iout=b.latest.get("psu_i"))
    print(f"{tag}: peak {res['i_peak_A_20us']:.3f} A at {res['t_peak_ms']:.2f} ms, min {res['i_min_A_20us']:.3f} A, "
          f"Gate1 max {res['gate1_max_V']:.2f} V")
    return res


def wait_trigger(sc, seconds):
    t0 = time.time()
    while time.time() - t0 < seconds:
        if sc.q(":TRIGger:STATus?") == "STOP":
            return True
        time.sleep(0.2)
    return False


def main():
    p = parser(__doc__)
    p.add_argument("--code", type=int, default=115, help="~0.30 A")
    args = p.parse_args()
    plan_and_go(f"""
Phase 3.10 power cycle with DUT live: PSU 5.0 V ILIM 0.5 A, load at code {args.code} (~0.3 A).
(1) operator UNPLUGS the USB-C within {WINDOW_S} s; (2) operator PLUGS IT BACK within {WINDOW_S} s.""", args.go)

    with Bench(need_load=False, psu_on_dut=True) as b:
        ps, sc = b.psu, b.scope
        ld = ELoad(find_serial(*LOAD_VIDPID))
        run = start_run(b, "p3_10_powercycle", MAP, args, {"code": args.code, "k_src_V_per_A": K_SRC,
                                                           "load_idn": ld.idn()})
        for ch in (1, 2):
            sc.w(f":CHANnel{ch}:BWLimit 20M"); sc.w(f":CHANnel{ch}:SCALe 0.02"); sc.w(f":CHANnel{ch}:OFFSet -0.06")
        for ch in (3, 4):
            sc.w(f":CHANnel{ch}:BWLimit 20M"); sc.w(f":CHANnel{ch}:SCALe 1"); sc.w(f":CHANnel{ch}:OFFSet -2")
        sc.w(":ACQuire:TYPE NORMal"); sc.w(":TRIGger:NREJect 0"); sc.memdepth(10000)

        ld.query("DAC 0"); ld.query("DISARM"); ld.query("CLEAR")
        ps.output(False); ps.set_i(0.5); ps.set_v(5.0); ps.output(True)
        settle(b, 1.0)
        ld.query("TIER 2"); ld.query("ARM"); ld.query(f"DAC {args.code}")
        stop = threading.Event()
        hb = threading.Thread(target=heartbeat, args=(ld, stop), daemon=True)
        hb.start()
        settle(b, 1.5)
        print(f"steady: PSU {b.latest.get('psu_i')} A")

        # (1) unplug
        sc.timebase(2e-3, offset=6e-3)
        sc.edge_trigger(3, 2.0, slope="NEGative", sweep="SINGle")
        sc.single()
        time.sleep(0.5)
        print(f">>> UNPLUG the USB-C at J3 now (window {WINDOW_S} s)")
        ok = wait_trigger(sc, WINDOW_S)
        stop.set()
        ld.close()
        res = {"unplug": grab(b, run, "unplug") if ok else {"triggered": False}}
        settle(b, 1.0)
        print(f"after unplug: PSU {b.latest.get('psu_i')} A")

        # (2) replug: trigger on Gate1 rising through 1.0 V (always happens at power-up); any current pulse is in
        # the same capture on Source1/Source2 (window -10 ms .. +40 ms).
        sc.timebase(5e-3, offset=15e-3)
        sc.edge_trigger(3, 1.0, slope="POSitive", sweep="SINGle")
        sc.single()
        time.sleep(0.5)
        print(f">>> PLUG the USB-C back in now (window {WINDOW_S} s)")
        res["replug"] = grab(b, run, "replug") if wait_trigger(sc, WINDOW_S) else {"triggered": False}
        settle(b, 3.0)
        print(f"after replug: PSU {b.latest.get('psu_i')} A")
        try:
            ld = ELoad(find_serial(*LOAD_VIDPID))
            st = ld.state()
            print("load after replug:", st, ld.query("I2C?"))
            res["state_after"] = st
            ld.query("DAC 0"); ld.query("DISARM"); ld.close()
        except Exception as e:
            print("load not back yet:", e)
        ps.output(False)
        run.close(results=res)
    print("Done:", run.dir.name)


if __name__ == "__main__":
    main()
