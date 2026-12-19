"""Phase 3.1 (+3.2): current capability per tier, gate voltage and per-FET current (Source1/Source2).

    python -m bench.tests.p3_1_current --tier 1 --probes-ok --go        # 0.5 A tier
Tiers: 1 = 0.5 A, 2 = 1 A, 3 = 2 A, 4 = 3 A, 5 = 4 A. PSU 3.0 V, current limit = tier + 0.2 A.

Step 0 is a zero reference: PSU on, DAC 0. Its scope readings are subtracted from Source1/Source2 in the report
(CH1 has a known offset error), and its PSU current is the "zero-code" current (LMV358 offset, see P1 notes).
Gate-limited = a gate within SAT_MARGIN of its own Phase 2 ceiling (raw scope reading, same channel and scale).
After that, EXTRA_PTS more points are taken to show the knee, then it stops. (The first version compared delivered
with nominal requested current; the -7 % setpoint gain error made it stop early, see run 180512.)
"""
from __future__ import annotations

import time

from ..safety import Bench, requested_amps
from .common import parser, plan_and_go, start_run, load_cols, settle

MAP = "fets"
TIER_CODE = {1: 184, 2: 367, 3: 734, 4: 1100, 5: 1467}
TIER_A = {1: 0.5, 2: 1.0, 3: 2.0, 4: 3.0, 5: 4.0}
CEIL_RAW = {3: 4.063, 4: 4.053}   # Phase 2 run 173942: Gate1 (CH3), Gate2 (CH4) at the LMV358 rail, raw scope VAVG
SAT_MARGIN = 0.030
EXTRA_PTS = 2


def main():
    p = parser(__doc__)
    p.add_argument("--tier", type=int, required=True, choices=sorted(TIER_CODE))
    p.add_argument("--vpsu", type=float, default=3.0)
    p.add_argument("--dwell", type=float, default=1.0, help="seconds per point (<= 10)")
    p.add_argument("--steps", type=int, default=20)
    args = p.parse_args()
    cap = TIER_CODE[args.tier]
    ilim = round(TIER_A[args.tier] + 0.2, 3)
    codes = sorted({round(cap * k / args.steps) for k in range(args.steps + 1)})
    plan_and_go(f"""
Phase 3.1 current capability, tier {args.tier} ({TIER_A[args.tier]} A, cap code {cap}).
PSU {args.vpsu:.2f} V, current limit {ilim:.3f} A, set BEFORE output on. Max PSU power {args.vpsu * ilim:.1f} W.
Codes: {codes[0]}..{codes[-1]} in {len(codes)} points, dwell {args.dwell} s ({len(codes) * args.dwell:.0f} s total).
Probe map '{MAP}'. Abort: PSU OUTPUT button or pull the USB-C.""", args.go)

    with Bench(psu_on_dut=True) as b:
        ld, ps, sc = b.load, b.psu, b.scope
        run = start_run(b, f"p3_1_current_tier{args.tier}", MAP, args,
                        {"tier": args.tier, "tier_A": TIER_A[args.tier], "cap_code": cap, "psu_v": args.vpsu, "psu_ilim": ilim, "codes": codes})
        sc.timebase(1e-3)
        sc.run_auto()

        # Load locked and at 0 before the PSU output goes on
        ld.dac(0); ld.disarm(); ld.clear()
        ps.output(False)
        ps.set_i(ilim)
        ps.set_v(args.vpsu)
        ps.output(True)
        settle(b, 1.5)
        ld.tier(args.tier)
        ld.arm()

        ceiling_hit = None
        extra = 0
        for code in codes:
            ld.dac(code)
            settle(b, args.dwell)
            t_meas = time.time()
            dc = sc.dc(items=("VAVG",))
            snap = b.wait_fresh(t_meas)            # PSU/ISEN reading taken after the scope read began
            req = requested_amps(code, b.cfg)
            cols = load_cols(b)
            sat = [ch for ch in (3, 4) if dc[f"ch{ch}_vavg"] > CEIL_RAW[ch] - SAT_MARGIN]
            run.row(phase="3.1", step="zero_ref" if code == 0 else "sweep", dac_code=code, req_A=req,
                    psu_vset=args.vpsu, psu_iset=ilim, gate_saturated=",".join(f"G{c - 2}" for c in sat), **cols, **dc)
            i_psu = snap.get("psu_i", float("nan"))
            print(f"code {code:5d}  req {req:6.3f} A  PSU {i_psu:6.3f} A {cols['psu_mode']:6s}  ISEN {cols['isen_A']:6.3f} A  "
                  f"S1 {dc['ch2_vavg'] * 1e3:6.1f} mV  S2 {dc['ch1_vavg'] * 1e3:6.1f} mV  G1 {dc['ch3_vavg']:.3f}  "
                  f"G2 {dc['ch4_vavg']:.3f}{'  SAT ' + ','.join(f'G{c - 2}' for c in sat) if sat else ''}")
            if sat and code > 0:
                if ceiling_hit is None:
                    ceiling_hit = {"code": code, "req_A": req, "psu_A": i_psu, "gates_saturated": [f"G{c - 2}" for c in sat],
                                   "gate1_raw": dc["ch3_vavg"], "gate2_raw": dc["ch4_vavg"]}
                    print(f"  -> gate at its ceiling at {i_psu:.3f} A. Taking {EXTRA_PTS} more points for the knee.")
                else:
                    extra += 1
                    if extra >= EXTRA_PTS:
                        print("  -> stopping.")
                        break
            if cols["psu_mode"] and cols["psu_mode"].startswith("CC"):
                print("  -> PSU in CC (current limit reached). Stopping.")
                break

        ld.dac(0)
        settle(b, 1.0)
        dc = sc.dc(items=("VAVG",))
        run.row(phase="3.1", step="back_to_zero", dac_code=0, req_A=0.0, **load_cols(b), **dc)
        ld.disarm()
        ps.output(False)
        run.close(ceiling=ceiling_hit)
    print("Done:", run.dir.name)


if __name__ == "__main__":
    main()
