"""Phase 1 (USB-powered variant): rail voltages and ripple with the scope, plus optional DMM values.

    python -m bench.tests.p1_rails --state usb_only --probes-ok --go --dmm "+3V3=3.297,+4.096V=4.0951"
"""
from __future__ import annotations

from .. import probes
from ..safety import Bench
from .common import parser, plan_and_go, start_run, load_cols, settle

MAP = "rails"


def main():
    p = parser(__doc__)
    p.add_argument("--state", required=True, help="power state label, e.g. usb_only, 12v_only, 12v_plus_usb")
    p.add_argument("--dmm", default="", help="comma list net=value (V) measured with the DMM")
    args = p.parse_args()
    plan_and_go(f"Phase 1 rails, state={args.state}. Probe map '{MAP}'. Load DISARMED, DAC 0. PSU not touched.", args.go)

    need_load = args.state != "12v_only"
    with Bench(need_load=need_load, need_psu=False, psu_on_dut=False) as b:
        dmm = dict(kv.split("=") for kv in args.dmm.split(",") if "=" in kv)
        run = start_run(b, f"p1_rails_{args.state}", MAP, args, {"power_state": args.state, "dmm": dmm})
        sc = b.scope
        sc.timebase(2e-3)          # 20 ms window for DC averages
        sc.run_auto()
        settle(b, 1.5)
        dc = sc.dc(items=("VAVG", "VMAX", "VMIN", "VPP"))
        cols = {**load_cols(b), **dc} if need_load else dc
        run.row(phase="1", step=args.state, note="DC, 20 MHz BW", **cols)
        sc.screenshot(run.path(f"rails_{args.state}_dc.png"))

        # Ripple view: full bandwidth, AC coupled, 20 mV/div, no offset.
        for ch in (1, 2, 3, 4):
            sc.w(f":CHANnel{ch}:COUPling AC")
            sc.w(f":CHANnel{ch}:BWLimit OFF")
            sc.w(f":CHANnel{ch}:SCALe 0.02")
            sc.w(f":CHANnel{ch}:OFFSet 0")
        sc.timebase(2e-6)          # TPS5430 runs at ~500 kHz
        settle(b, 8.0)             # AC coupling needs seconds to bleed off a 5 V step
        rip = {f"{k}_fullbw": v for k, v in sc.dc(items=("VPP", "VRMS")).items()}
        run.row(phase="1", step=args.state + "_ripple", note="full BW, 20 mV/div", **rip)
        sc.screenshot(run.path(f"rails_{args.state}_ripple.png"))
        sc.w(":STOP")
        for ch in (1, 2, 3, 4):
            t, v, _ = sc.waveform(ch)
            run.waveform(f"ripple_ch{ch}_{probes.net(MAP, ch).replace('+', 'p').replace(' ', '_')}", t, {"v": v})
        for ch in (1, 2, 3, 4):
            sc.w(f":CHANnel{ch}:COUPling DC")
        sc.run_auto()

        print("\nRail       scope VAVG    VPP(full BW)   DMM")
        for ch in (1, 2, 3, 4):
            n = probes.net(MAP, ch)
            print(f"  CH{ch} {n:22s} {dc[f'ch{ch}_vavg']:.5f} V  {rip[f'ch{ch}_vpp_fullbw'] * 1e3:7.2f} mV   {dmm.get(n, '')}")
        run.close(result={"dc": dc, "ripple": rip})


if __name__ == "__main__":
    main()
