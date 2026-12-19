"""Plots per run folder and REPORT.md.

    python -m bench.report                 # every run in results/
    python -m bench.report <run folder>    # one run

Scope values in data.csv are raw; plots apply config.toml [scope_gain] and say so in the axis label.
Colors: validated categorical slots 1-4 (dataviz reference palette, light mode), fixed order per scope channel.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .config import RESULTS, ROOT, load_config

# Channel colors follow the scope channel (the entity), never the rank.
CH_COLOR = {1: "#2a78d6", 2: "#eb6834", 3: "#1baf7a", 4: "#eda100"}
INK, INK2, GRID, SURF = "#0b0b0b", "#52514e", "#e4e3df", "#fcfcfb"

plt.rcParams.update({
    "figure.facecolor": SURF, "axes.facecolor": SURF, "savefig.facecolor": SURF,
    "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "axes.spines.top": False,
    "axes.spines.right": False, "lines.linewidth": 2.0, "lines.markersize": 5, "font.size": 10,
    "axes.titlesize": 11, "axes.titleweight": "bold", "legend.frameon": False, "figure.dpi": 130,
})

CFG = load_config()
GAIN = {int(k[2:]): float(v) for k, v in CFG.get("scope_gain", {}).items()}


def g(ch: int) -> float:
    return GAIN.get(ch, 1.0)


def meta(run: Path) -> dict:
    return json.loads((run / "meta.json").read_text())


def net(m: dict, ch: int) -> str:
    pm = m.get("probe_map") or {}
    e = pm.get(f"ch{ch}", {})
    return f"{e.get('net', f'CH{ch}')} ({e.get('location', '')})".strip()


def label_end(ax, x, y, text, color):
    """Direct label at the right end of a line, in text ink with a colored marker beside it."""
    ax.annotate(text, (x, y), xytext=(6, 0), textcoords="offset points", va="center", fontsize=9, color=INK)
    ax.plot([x], [y], "o", color=color, ms=6, mec=SURF, mew=1.5, zorder=5)


# --------------------------------------------------------------------------------------------- per test
def plot_probecheck(run: Path) -> list[Path]:
    m = meta(run)
    dmm = m["dmm_V"]
    df = pd.read_csv(run / "data.csv")
    err = [(df[f"ch{c}_vavg"].mean() / dmm - 1) * 100 for c in (1, 2, 3, 4)]
    fig, ax = plt.subplots(figsize=(6, 3.2))
    bars = ax.bar([f"CH{c}" for c in (1, 2, 3, 4)], err, color=[CH_COLOR[c] for c in (1, 2, 3, 4)], width=0.55,
                  edgecolor=SURF, linewidth=2)
    for b_, e in zip(bars, err):
        ax.annotate(f"{e:+.2f} %", (b_.get_x() + b_.get_width() / 2, e), xytext=(0, -12 if e < 0 else 4),
                    textcoords="offset points", ha="center", fontsize=9, color=INK)
    ax.axhline(0, color=INK2, lw=1)
    ax.set_ylabel("scope VAVG error vs DMM (%)")
    ax.set_title(f"Probe check: all tips on J10, DMM {dmm:.3f} V")
    fig.tight_layout()
    out = run / "plot_probecheck.png"
    fig.savefig(out)
    plt.close(fig)
    return [out]


def plot_rails(run: Path) -> list[Path]:
    m = meta(run)
    files = sorted((run / "waveforms").glob("ripple_ch*.csv"))
    if not files:
        return []
    fig, axs = plt.subplots(len(files), 1, figsize=(8, 1.7 * len(files)), sharex=True)
    for ax, f in zip(np.atleast_1d(axs), files):
        ch = int(f.name.split("_")[1][2:])
        d = pd.read_csv(f)
        v = (d["v"] - d["v"].mean()) * 1e3 * g(ch)
        ax.plot(d["t_s"] * 1e6, v, color=CH_COLOR[ch], lw=0.8)
        ax.set_ylabel("mV")
        ax.set_title(f"CH{ch} {net(m, ch)}   {np.ptp(v):.1f} mV pp, {v.std():.2f} mV rms", loc="left",
                     fontsize=9, fontweight="normal", color=INK)
    np.atleast_1d(axs)[-1].set_xlabel("time (µs)")
    fig.suptitle(f"Rail noise, AC coupled, full bandwidth, ground clips ({m.get('power_state')})", fontweight="bold")
    fig.tight_layout()
    out = run / "plot_ripple.png"
    fig.savefig(out)
    plt.close(fig)
    return [out]


def plot_dac(run: Path) -> list[Path]:
    m = meta(run)
    df = pd.read_csv(run / "data.csv")
    df = df[df["step"] == "dac_sweep"]
    code = df["dac_code"].to_numpy(float)
    lc = df["ch1_vavg"].to_numpy() * g(1)
    cv = df["ch2_vavg"].to_numpy() * g(2)
    g1 = df["ch3_vavg"].to_numpy() * g(3)
    g2 = df["ch4_vavg"].to_numpy() * g(4)
    p_lc = np.polyfit(code, lc, 1)
    p_cv = np.polyfit(code, cv, 1)
    vref = (m.get("dmm") or {}).get("+4.096V") or CFG["board"].get("vref_dmm")
    lsb = float(vref) / 4096 if vref else 4.096 / 4096
    outs = []

    # 1) DAC chain transfer: two measures on one volt axis, direct-labelled
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.plot(code, lc, "o-", color=CH_COLOR[1], label=f"LOAD_CTRL (CH1, J9)")
    ax.plot(code, cv, "o-", color=CH_COLOR[2], label=f"Control_Voltage (CH2, PWR J3)")
    label_end(ax, code[-1], lc[-1], f"{p_lc[0] * 1e3:.4f} mV/code\nintercept {p_lc[1] * 1e3:+.1f} mV", CH_COLOR[1])
    label_end(ax, code[-1], cv[-1], f"{p_cv[0] * 1e3:.4f} mV/code", CH_COLOR[2])
    ax.set_xlabel("MCP4725 code")
    ax.set_ylabel("V (scope VAVG, gain-corrected CH2)")
    ax.set_title("DAC chain transfer, no DUT")
    ax.set_xlim(right=code[-1] * 1.32)
    ax.legend(loc="upper left")
    fig.tight_layout()
    outs.append(run / "plot_dac_transfer.png")
    fig.savefig(outs[-1])
    plt.close(fig)

    # 2) Divider ratio, pointwise against the ideal DAC output (code x LSB): free of the CH1 offset
    ratio_meas = p_cv[0] / p_lc[0]
    ratio_dac = p_cv[0] / lsb
    ok = code > 0
    r_pt = cv[ok] / (code[ok] * lsb)
    fig, ax = plt.subplots(figsize=(7, 3.4))
    ax.plot(code[ok], r_pt, "o-", color=CH_COLOR[2], label="Control_Voltage / (code x LSB)")
    ax.axhline(0.150, color=INK2, lw=1, ls="--")
    ax.annotate("design 12k/(68k+12k) = 0.150", (code[ok][-1], 0.150), xytext=(0, -13), textcoords="offset points",
                ha="right", fontsize=9, color=INK2)
    label_end(ax, code[ok][-1], r_pt[-1], f"{r_pt[-1]:.4f}", CH_COLOR[2])
    ax.set_ylim(0.145, 0.170)
    ax.set_xlim(right=code[-1] * 1.12)
    ax.set_title(f"Divider ratio: {ratio_dac:.4f} from slopes (CH2 vs ideal LSB)")
    ax.set_xlabel("MCP4725 code")
    ax.set_ylabel("ratio")
    ax.legend(loc="upper right")
    fig.text(0.01, 0.01, f"LSB = DMM(J10) {lsb * 4096:.3f} V / 4096 = {lsb * 1e3:.4f} mV.  Slope ratio vs CH1: {ratio_meas:.4f}.",
             fontsize=8, color=INK2)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    outs.append(run / "plot_divider_ratio.png")
    fig.savefig(outs[-1])
    plt.close(fig)

    # 3) Gate drive vs code: the ceiling (zoomed so both channels are visible)
    fig, ax = plt.subplots(figsize=(7, 3.6))
    ax.plot(code, g1, "o-", color=CH_COLOR[3], label="Gate1 (CH3, PWR J2)")
    ax.plot(code, g2, "s-", color=CH_COLOR[4], label="Gate2 (CH4, PWR J1)")
    if vref:
        ax.axhline(float(vref), color=INK2, lw=1, ls="--")
        ax.annotate(f"+4.096V rail (LMV358 V+), DMM {float(vref):.3f} V", (0, float(vref)), xytext=(0, 5),
                    textcoords="offset points", fontsize=9, color=INK2)
    hi, lo = (g1, g2) if g1.mean() >= g2.mean() else (g2, g1)
    g1_up = g1[-1] >= g2[-1]
    for gg, ch, dy in ((g1, 3, 0.008 if g1_up else -0.008), (g2, 4, -0.008 if g1_up else 0.008)):
        ax.plot([code[-1]], [gg[-1]], "o", color=CH_COLOR[ch], ms=6, mec=SURF, mew=1.5, zorder=5)
        ax.annotate(f"{'Gate1' if ch == 3 else 'Gate2'} mean {np.mean(gg):.3f} V", (code[-1], gg[-1] + dy),
                    xytext=(8, 0), textcoords="offset points", va="center", fontsize=9, color=INK)
    ax.set_ylim(4.00, 4.15)
    ax.set_xlim(right=code[-1] * 1.28)
    ax.set_xlabel("MCP4725 code")
    ax.set_ylabel("V (gain-corrected)")
    ax.set_title("Gate drive, no DUT: pinned at the LMV358 rail at every code (P1)")
    ax.legend(loc="lower left")
    fig.tight_layout()
    outs.append(run / "plot_gate_ceiling.png")
    fig.savefig(outs[-1])
    plt.close(fig)

    summary = {"loadctrl_slope_mV_per_code": p_lc[0] * 1e3, "loadctrl_intercept_mV": p_lc[1] * 1e3,
               "ctrlv_slope_mV_per_code": p_cv[0] * 1e3, "ctrlv_intercept_mV": p_cv[1] * 1e3,
               "divider_ratio_vs_ch1": ratio_meas, "divider_ratio_vs_ideal_lsb": ratio_dac,
               "gate1_ceiling_V": float(np.mean(g1)), "gate2_ceiling_V": float(np.mean(g2)), "ideal_lsb_mV": lsb * 1e3}
    (run / "summary.json").write_text(json.dumps(summary, indent=2))
    return outs


def _p31_frame(run: Path) -> tuple[pd.DataFrame, dict]:
    m = meta(run)
    df = pd.read_csv(run / "data.csv")
    div1 = float(m.get("ch1_divisor", 1.0))
    s2 = df["ch1_vavg"] / div1 * g(1)
    s1 = df["ch2_vavg"] * g(2)
    z = df[df["step"] == "zero_ref"]
    s1 = s1 - (s1[z.index].mean() if len(z) else 0.0)          # zero-referenced at DAC 0 (removes scope offsets)
    s2 = s2 - (s2[z.index].mean() if len(z) else 0.0)
    it = df["psu_iout"]
    df = df.assign(src1=s1, src2=s2, gate1=df["ch3_vavg"] * g(3), gate2=df["ch4_vavg"] * g(4),
                   i1=(s1 - 0.005 * it) / 0.1, i2=(s2 - 0.005 * it) / 0.1)
    return df[df["step"] == "sweep"], m


def plot_p31_all(runs: list[Path], outdir: Path) -> list[Path]:
    """Combined plots across the 3.1 tier runs (each tier a separate run)."""
    frames = [_p31_frame(r) for r in runs]
    outs = []
    tiers = [m["tier"] for _, m in frames]
    shade = {t: c for t, c in zip(sorted(set(tiers)), ["#86b6ef", "#5598e7", "#2a78d6", "#1c5cab", "#104281"])}
    ma = CFG["board"]["ma_per_code"]

    # 1) requested vs delivered
    fig, ax = plt.subplots(figsize=(7, 4.2))
    mx = 0
    for df, m in frames:
        ax.plot(df["req_A"], df["psu_iout"], "o-", color=shade[m["tier"]], ms=4,
                label=f"tier {m['tier']}: {m.get('tier_A', '?')} A cap (code {m['cap_code']})")
        mx = max(mx, df["req_A"].max())
    ax.plot([0, mx], [0, mx], ls="--", color=INK2, lw=1)
    ax.annotate("delivered = requested", (mx, mx), xytext=(-4, 4), textcoords="offset points", ha="right",
                fontsize=9, color=INK2)
    allr = pd.concat([d for d, _ in frames])
    satcol = allr["gate_saturated"].fillna("").astype(str) if "gate_saturated" in allr else pd.Series("", index=allr.index)
    reg = allr[satcol == ""]
    k = np.polyfit(reg["req_A"], reg["psu_iout"], 1)
    sat = allr[satcol != ""]
    if len(sat):
        top = sat.loc[sat["psu_iout"].idxmax()]
        ax.annotate(f"gate-limited ceiling {top['psu_iout']:.3f} A", (top["req_A"], top["psu_iout"]), xytext=(-5, -75),
                    textcoords="offset points", ha="right", fontsize=9, color=INK,
                    arrowprops=dict(arrowstyle="-", color=INK2, lw=0.8))
    ax.set_title(f"Requested ({ma} mA/code) vs delivered (KA3005P)\n"
                 f"regulating region: slope {k[0]:.4f}, offset {k[1] * 1e3:+.1f} mA")
    ax.set_xlabel("requested current (A)")
    ax.set_ylabel("delivered current, KA3005P (A)")
    ax.legend(loc="upper left")
    fig.tight_layout()
    outs.append(outdir / "plot_3_1_req_vs_delivered.png"); fig.savefig(outs[-1]); plt.close(fig)

    # 2) gate voltage vs total current, with the ceiling
    fig, ax = plt.subplots(figsize=(7, 4.2))
    ax.plot(allr["psu_iout"], allr["gate1"], "o", color=CH_COLOR[3], ms=5, label="Gate1 (PWR J2)")
    ax.plot(allr["psu_iout"], allr["gate2"], "s", color=CH_COLOR[4], ms=5, label="Gate2 (PWR J1)", mfc="none", mew=1.5)
    ax.axhline(4.094, color=INK2, ls="--", lw=1)
    ax.annotate("gate-drive ceiling 4.094 V (Phase 2)", (0, 4.094), xytext=(0, 5), textcoords="offset points",
                fontsize=9, color=INK2)
    ax.set_ylim(2.4, 4.3)
    ax.set_xlabel("total current, KA3005P (A)")
    ax.set_ylabel("gate voltage to GND (V)")
    ax.set_title("Gate voltage vs current (P1 headroom)")
    ax.legend(loc="lower right")
    fig.tight_layout()
    outs.append(outdir / "plot_3_1_gate_vs_current.png"); fig.savefig(outs[-1]); plt.close(fig)

    # 3) sharing: per-FET current from the source voltages
    ok = allr[allr["psu_iout"] > 0.05]
    fig, ax = plt.subplots(figsize=(7, 4.2))
    ax.plot(ok["psu_iout"], ok["i1"], "o", color=CH_COLOR[2], ms=5, label="Q1 from Source1 (CH2, J5)")
    ax.plot(ok["psu_iout"], ok["i2"], "s", color=CH_COLOR[1], ms=5, label="Q2 from Source2 (CH1, J4)", mfc="none", mew=1.5)
    ax.plot([0, ok["psu_iout"].max()], [0, ok["psu_iout"].max() / 2], ls="--", color=INK2, lw=1)
    ax.annotate("I_total / 2", (ok["psu_iout"].max(), ok["psu_iout"].max() / 2), xytext=(-4, -12),
                textcoords="offset points", ha="right", fontsize=9, color=INK2)
    imb = ((ok["i1"] - ok["i2"]) / (ok["i1"] + ok["i2"]) * 100)
    ax.set_title(f"Current sharing: imbalance (Q1-Q2)/(Q1+Q2) = {imb.iloc[-1]:+.1f} % at {ok['psu_iout'].iloc[-1]:.2f} A")
    ax.set_xlabel("total current, KA3005P (A)")
    ax.set_ylabel("per-FET current, I = (V_src - 0.005 I_tot)/0.1 (A)")
    ax.legend(loc="upper left")
    fig.text(0.01, 0.01, "Source voltages zero-referenced at DAC 0. Sum exceeding I_total means the source path is "
             "> 0.1 Ohm (see setpoint gain).", fontsize=8, color=INK2)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    outs.append(outdir / "plot_3_1_sharing.png"); fig.savefig(outs[-1]); plt.close(fig)

    # 4) ISEN vs PSU ammeter
    fig, ax = plt.subplots(figsize=(7, 3.6))
    err = (allr["isen_A"] - allr["psu_iout"]) * 1e3
    ax.plot(allr["psu_iout"], err, "o", color=CH_COLOR[1], ms=5)
    ax.axhline(0, color=INK2, lw=1)
    ax.set_xlabel("total current, KA3005P (A)")
    ax.set_ylabel("ISEN - PSU (mA)")
    ax.set_title("MCU ISEN (PA1, INA240A2) vs PSU ammeter, uncalibrated (VDDA = DMM 3V3)")
    fig.tight_layout()
    outs.append(outdir / "plot_3_1_isen_error.png"); fig.savefig(outs[-1]); plt.close(fig)
    return outs


def plot_p35_all(runs: list[Path], outdir: Path) -> list[Path]:
    """Step response, grouped by step size (code_a, code_b): one figure set per group."""
    groups: dict = {}
    for r in runs:
        m = meta(r)
        groups.setdefault((m.get("code_a", 184), m.get("code_b", 551)), []).append(r)
    outs, table = [], []
    for (ca, cb), rs in groups.items():
        o, t = _plot_p35_group(rs, outdir, ca, cb)
        outs += o
        table += t
    pd.DataFrame(table).to_csv(outdir / "step_metrics.csv", index=False)
    return outs


def _plot_p35_group(runs: list[Path], outdir: Path, ca: int, cb: int):
    from .step_metrics import normalise, metrics
    ia, ib = (c * 2.516e-3 + 0.0105 for c in (ca, cb))
    tag_sz = "" if (ca, cb) == (184, 551) else f"_{ca}-{cb}"
    outs, table = [], []
    vcol = {}
    slots = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100"]
    for r in runs:
        v = meta(r)["vpsu"]
        vcol.setdefault(v, slots[len(vcol) % 4])
    for tb in ("20us", "200us"):
        fig, axs = plt.subplots(1, 2, figsize=(10, 3.8), sharey=True)
        for ax, edge in zip(axs, ("rise", "fall")):
            for r in runs:
                f = r / "waveforms" / f"step_{edge}_{tb}.csv"
                if not f.exists():
                    continue
                m = meta(r)
                d = pd.read_csv(f)
                t = d["t_s"].to_numpy()
                src = (d.filter(like="Source1").iloc[:, 0] + d.filter(like="Source2").iloc[:, 0]).to_numpy() / 2
                yn, y0, y1 = normalise(t, src, edge == "rise")
                if edge == "fall":
                    yn = yn                      # normalise() already maps pre->0, post->1 for either direction
                mt = metrics(t, yn)
                table.append({"run": r.name, "vpsu": m["vpsu"], "code_a": ca, "code_b": cb, "edge": edge,
                              "timebase": tb, **mt})
                yplot = yn * 100 if edge == "rise" else (1 - yn) * 100    # falling edge drawn falling
                ax.plot(t * 1e6, yplot, color=vcol[m["vpsu"]], lw=1.2,
                        label=f"{m['vpsu']:g} V: 10-90 % {mt['rise_10_90_us']:.1f} µs, OS {mt['overshoot_pct']:.1f} %, "
                              f"settle(5 %) {mt['settle_5pct_us']:.0f} µs")
            ax.axhline(100, color=INK2, lw=0.8, ls="--")
            ax.axhline(0, color=INK2, lw=0.8, ls="--")
            ax.set_title(f"Rising edge ({ia:.2f} -> {ib:.2f} A)" if edge == "rise" else f"Falling edge ({ib:.2f} -> {ia:.2f} A)")
            ax.set_xlabel("time from trigger (µs)")
            ax.legend(loc="center right", fontsize=8)
        axs[0].set_ylabel(f"current, % of step: 0 = {ia:.2f} A, 100 = {ib:.2f} A")
        fig.suptitle(f"Loop step response, {tb.replace('us', ' µs')}/div, 16x averaged, 20 MHz BW", fontweight="bold")
        fig.tight_layout()
        outs.append(outdir / f"plot_3_5_step{tag_sz}_{tb}.png"); fig.savefig(outs[-1]); plt.close(fig)
    return outs, table


def plot_p36(run: Path) -> list[Path]:
    """Hot plug / recovery: estimated total current (20 µs moving average of Source1) and both gates, per capture."""
    m = meta(run)
    k_src = m.get("k_src_V_per_A", 0.0623)
    outs, rows = [], []
    for tag, title in (("a_hotplug_1000us", "(a) Hot plug: PSU OUT0 -> OUT1, load armed at ~0.94 A"),
                       ("b_recover_1000us", "(b) Recovery: PSU current limit 0.5 -> 2.0 A, ~0.94 A requested"),
                       ("a_hotplug_50us", "(a) Hot plug, 50 µs/div"), ("b_recover_50us", "(b) Recovery, 50 µs/div")):
        f = run / "waveforms" / f"hotplug_{tag}.csv"
        if not f.exists():
            continue
        d = pd.read_csv(f)
        t = d["t_s"].to_numpy()
        dt = float(np.median(np.diff(t)))
        k = max(1, int(round(20e-6 / dt)))
        s1 = d.filter(like="Source1").iloc[:, 0].to_numpy() * g(2)
        sp = np.pad(s1, (k // 2, k - 1 - k // 2), mode="edge")
        i_est = np.convolve(sp, np.ones(k) / k, mode="valid") / k_src
        g1 = d.filter(like="Gate1").iloc[:, 0].to_numpy() * g(3)
        g2 = d.filter(like="Gate2").iloc[:, 0].to_numpy() * g(4)
        final = float(np.median(i_est[t > t.max() - 0.2 * (t.max() - t.min())]))
        rows.append({"capture": tag, "i_peak_A_20us_avg": float(i_est.max()), "i_final_A": final,
                     "overshoot_pct": (i_est.max() / final - 1) * 100, "gate1_min_V": float(g1.min())})
        fig, (a1, a2) = plt.subplots(2, 1, figsize=(8, 5.2), sharex=True)
        a1.plot(t * 1e3, i_est, color=CH_COLOR[2], lw=1.5)
        a1.axhline(final, color=INK2, lw=0.8, ls="--")
        a1.annotate(f"final {final:.2f} A, peak {i_est.max():.2f} A (20 µs avg)", (t[-1] * 1e3, final),
                    xytext=(-4, -14), textcoords="offset points", ha="right", fontsize=9, color=INK)
        a1.set_ylabel("I_total est. (A)\nSource1 / 0.0623 V/A")
        a1.set_title(title, loc="left")
        a2.plot(t * 1e3, g1, color=CH_COLOR[3], lw=1.2, label="Gate1 (J2)")
        a2.plot(t * 1e3, g2, color=CH_COLOR[4], lw=1.2, label="Gate2 (J1)")
        a2.set_ylabel("gate (V)")
        a2.set_xlabel("time from trigger (ms); trigger = Gate1 falling through 3.95 V")
        a2.legend(loc="upper right")
        fig.tight_layout()
        outs.append(run / f"plot_3_6_{tag}.png"); fig.savefig(outs[-1]); plt.close(fig)
    pd.DataFrame(rows).to_csv(run / "hotplug_metrics.csv", index=False)
    return outs


PLOTTERS = {"p0_probecheck": plot_probecheck, "p1_rails": plot_rails, "p2_dac": plot_dac, "p3_6_hotplug": plot_p36}


def plot_run(run: Path) -> list[Path]:
    test = meta(run)["test"]
    from .report_p33_p34 import plot_p33, plot_p34, plot_p37, plot_p39, plot_p38
    if test.startswith("p3_8_thermal"):
        return plot_p38(run)
    if test.startswith("p3_7_vsen"):
        return plot_p37(run)
    if test.startswith("p3_9_ref"):
        return plot_p39(run)
    if test.startswith("p3_3_linearity"):
        return plot_p33(run)
    if test.startswith("p3_4_dropout"):
        return plot_p34(run)
    for prefix, fn in PLOTTERS.items():
        if test.startswith(prefix):
            return fn(run)
    return []


def main():
    runs = [Path(a) if Path(a).is_absolute() else RESULTS / a for a in sys.argv[1:]] or \
        sorted(p for p in RESULTS.iterdir() if (p / "meta.json").exists())
    p31 = [r for r in runs if meta(r)["test"].startswith("p3_1_current")]
    if p31:
        outdir = RESULTS / "_combined"
        outdir.mkdir(exist_ok=True)
        try:
            print("3.1 combined:", ", ".join(o.name for o in plot_p31_all(p31, outdir)))
        except Exception as e:
            print(f"3.1 combined FAILED {type(e).__name__}: {e}")
    p35 = [r for r in runs if meta(r)["test"].startswith("p3_5_step") and not meta(r).get("void")]
    if p35:
        outdir = RESULTS / "_combined"
        outdir.mkdir(exist_ok=True)
        try:
            print("3.5 combined:", ", ".join(o.name for o in plot_p35_all(p35, outdir)))
        except Exception as e:
            import traceback; traceback.print_exc()
    for r in runs:
        try:
            outs = plot_run(r)
            print(f"{r.name}: {', '.join(o.name for o in outs) or '(no plotter)'}")
        except Exception as e:
            print(f"{r.name}: FAILED {type(e).__name__}: {e}")


if __name__ == "__main__":
    main()
