"""Plots for 3.3 (linearity / calibration) and 3.4 (dropout). Imported by report.py."""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .report import CH_COLOR, INK, INK2, CFG, meta

SAT_COLOR = "#e34948"     # reference palette slot 8 (red), used only as a marker accent with a text label


def _sat(df: pd.DataFrame) -> pd.Series:
    return df["gate_saturated"].fillna("").astype(str) != "" if "gate_saturated" in df else pd.Series(False, index=df.index)


def plot_p33(run: Path) -> list[Path]:
    df = pd.read_csv(run / "data.csv")
    sat = _sat(df)
    reg = df[~sat]
    code, i = reg["dac_code"].to_numpy(float), reg["psu_iout"].to_numpy(float)
    lo, hi = code <= 40, code >= 75
    p_lo = np.polyfit(code[lo], i[lo], 1)
    p_hi = np.polyfit(code[hi], i[hi], 1)
    p_all = np.polyfit(code, i, 1)
    p_q = np.polyfit(code, i, 2)
    outs = []

    # 1) transfer + residual against a single straight line
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(7.5, 6), sharex=True, gridspec_kw={"height_ratios": [2, 1.2]})
    a1.plot(df["dac_code"], df["psu_iout"], "o", color=CH_COLOR[1], ms=4, label="delivered (KA3005P)")
    if sat.any():
        a1.plot(df.loc[sat, "dac_code"], df.loc[sat, "psu_iout"], "o", ms=8, mfc="none", mec=SAT_COLOR, mew=1.5,
                label="gate saturated")
    x = np.linspace(0, code.max(), 200)
    a1.plot(x, np.polyval(p_q, x), color=INK2, lw=1, ls="--", label="quadratic fit (regulating)")
    a1.set_ylabel("current (A)")
    a1.set_title("Setpoint transfer, PSU 3.0 V")
    a1.legend(loc="upper left")
    res = (i - np.polyval(p_all, code)) * 1e3
    a2.plot(code, res, "o-", color=CH_COLOR[1], ms=4)
    a2.axhline(0, color=INK2, lw=0.8)
    a2.set_ylabel("residual vs line (mA)")
    a2.set_xlabel("MCP4725 code")
    a2.set_title(f"Incremental gain {p_lo[0] * 1e3:.3f} mA/code (codes 0-40) vs {p_hi[0] * 1e3:.3f} mA/code "
                 f"(75+); nominal {CFG['board']['ma_per_code']}", fontsize=9, fontweight="normal", loc="left")
    fig.tight_layout()
    outs.append(run / "plot_3_3_transfer.png"); fig.savefig(outs[-1]); plt.close(fig)

    # 2) ISEN calibration against the PSU ammeter
    ok = reg[reg["psu_iout"] > 0]
    c = np.polyfit(ok["psu_iout"], ok["isen_raw"], 1)
    fig, ax = plt.subplots(figsize=(7.5, 3.6))
    r = ok["isen_raw"] - np.polyval(c, ok["psu_iout"])
    ax.plot(ok["psu_iout"], r / c[0] * 1e3, "o", color=CH_COLOR[2], ms=4)
    ax.axhline(0, color=INK2, lw=0.8)
    ax.set_xlabel("current, KA3005P (A)")
    ax.set_ylabel("ISEN residual (mA)")
    ax.set_title(f"ISEN calibration: counts = {c[0]:.2f} x I + {c[1]:.2f}  (design {4095 / 3.311 * 0.25:.1f} counts/A)")
    fig.tight_layout()
    outs.append(run / "plot_3_3_isen_cal.png"); fig.savefig(outs[-1]); plt.close(fig)

    cal = {"gain_low_mA_per_code": p_lo[0] * 1e3, "offset_low_mA": p_lo[1] * 1e3,
           "gain_high_mA_per_code": p_hi[0] * 1e3, "offset_high_mA": p_hi[1] * 1e3,
           "line_all_mA_per_code": p_all[0] * 1e3, "line_all_offset_mA": p_all[1] * 1e3,
           "quad_coeffs_A_per_code": list(p_q), "isen_counts_per_A": c[0], "isen_zero_counts": c[1],
           "zero_code_current_mA": float(df.loc[df["dac_code"] == 0, "psu_iout"].iloc[0] * 1e3),
           "max_residual_vs_line_mA": float(np.abs(res).max())}
    (run / "calibration.json").write_text(json.dumps(cal, indent=2))
    return outs


def plot_p34(run: Path) -> list[Path]:
    m = meta(run)
    df = pd.read_csv(run / "data.csv")
    sat = _sat(df)
    shades = {"0.5A": "#86b6ef", "1.0A": "#2a78d6", "1.9A": "#104281"}
    fig, ax = plt.subplots(figsize=(7.5, 4.4))
    allsat = df[sat & (df["psu_vout"] < 1.0)]
    rfit = np.polyfit(allsat["psu_iout"], allsat["psu_vout"], 1) if len(allsat) > 3 else None
    summ = (m.get("summary") or {})
    for name, d in df.groupby("step", sort=False):
        ax.plot(d["psu_vout"], d["psu_iout"], "o-", color=shades.get(name, CH_COLOR[1]), ms=4, lw=1.5,
                label=f"setpoint {name}" + (
                    f": 98 % down to {summ[name]['dropout_V'] + (0.05 if summ[name]['dropout_V'] < 1.0 else 0.1):.2f} V"
                    + (" (gate-limited)" if name == "1.9A" else "") if name in summ else ""))
    if rfit is not None:
        v = np.linspace(0.04, 1.0, 50)
        ax.plot(v, (v - rfit[1]) / rfit[0], ls="--", color=INK2, lw=1)
        ax.text(0.98, 0.04, f"dashed: gates saturated, V = {rfit[0]:.3f} Ohm x I {rfit[1] * 1e3:+.0f} mV\n"
                "(both FETs at VGS ~4 V + source R + shunt + fuse + leads)", transform=ax.transAxes,
                ha="right", va="bottom", fontsize=8.5, color=INK2)
    ax.set_xscale("log")
    ax.set_xlabel("PSU output voltage, includes lead drop (V, log)")
    ax.set_ylabel("current (A)")
    ax.set_title("Minimum operating voltage (3.4)")
    ax.legend(loc="upper left")
    fig.tight_layout()
    out = run / "plot_3_4_dropout.png"
    fig.savefig(out)
    plt.close(fig)
    if rfit is not None:
        (run / "dropout_fit.json").write_text(json.dumps({"R_full_on_ohm": rfit[0], "V_offset_V": rfit[1]}, indent=2))
    return [out]


def plot_p37(run: Path) -> list[Path]:
    df = pd.read_csv(run / "data.csv")
    g2 = 1.0046
    fig, ax = plt.subplots(figsize=(7.5, 4.0))
    for step, mk, col in (("up", "o", CH_COLOR[2]), ("down", "s", CH_COLOR[1])):
        d = df[df["step"] == step]
        ax.plot(d["psu_vout"], d["ch2_vavg"] * g2, mk + "-", color=col, ms=5, lw=1.2, mfc="none" if step == "down" else col,
                label=f"DUT_VSEN measured, sweep {step}")
    v = np.linspace(0, 20, 50)
    ax.plot(v, 0.1 * v, ls="--", color=INK2, lw=1)
    ax.annotate("working VSEN: 0.1 x V_DUT", (20, 2.0), xytext=(-4, -14), textcoords="offset points", ha="right",
                fontsize=9, color=INK2)
    ax.axhline(3.6, color=SAT_COLOR, lw=1, ls=":")
    ax.annotate("PA2 absolute maximum 3.6 V", (0, 3.6), xytext=(2, -12), textcoords="offset points", fontsize=9, color=INK)
    ax.set_ylim(-0.1, 4.4)
    ax.set_xlabel("DUT voltage, KA3005P (V)")
    ax.set_ylabel("DUT_VSEN (V)")
    ax.set_title("VSEN (P2): latched near the 4.096 V rail at every DUT voltage")
    ax.legend(loc="center right")
    fig.tight_layout()
    out = run / "plot_3_7_vsen.png"
    fig.savefig(out)
    plt.close(fig)
    return [out]


def plot_p39(run: Path) -> list[Path]:
    df = pd.read_csv(run / "data.csv")
    d0 = df["ch1_vavg"].iloc[0]
    dv = (df["ch1_vavg"] - d0) * 1e3
    k = np.polyfit(df["psu_iout"], dv, 1)
    fig, ax = plt.subplots(figsize=(7.5, 3.8))
    n = len(df) // 2 + 1
    ax.plot(df["psu_iout"][:n], dv[:n], "o-", color=CH_COLOR[1], ms=5, label="current rising")
    ax.plot(df["psu_iout"][n - 1:], dv[n - 1:], "s--", color=CH_COLOR[2], ms=5, mfc="none", label="current falling")
    ax.set_xlabel("current, KA3005P (A)")
    ax.set_ylabel("change in J10 vs DUT- (mV)")
    ax.set_title(f"+4.096 V reference under load (P4): {k[0]:+.2f} mV/A, reversible")
    ax.legend(loc="upper left")
    fig.text(0.01, 0.01, "CH1 at 5 mV/div; absolute offset removed (CH1 offset error); measured against the DUT- terminal, "
             "so ground-copper drop is included.", fontsize=8, color=INK2)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    out = run / "plot_3_9_reference.png"
    fig.savefig(out)
    plt.close(fig)
    return [out]


def plot_p38(run: Path) -> list[Path]:
    """Thermal: power, TC reading + two-pole fit, gate-voltage proxy."""
    from .thermal_fit import power_series, lowpass
    tf = json.loads((run / "thermal_fit.json").read_text())
    gf = json.loads((run / "gate_fit.json").read_text())
    pts = pd.read_csv(run / "thermal_points.csv")
    mod = pd.read_csv(run / "thermal_model.csv")
    df = pd.read_csv(run / "data.csv", parse_dates=["wall"])
    t0 = pd.read_csv(run / "tc_video_readings.csv", parse_dates=["wall"])["wall"].iloc[0]
    st = df[df["step"].isin(["10W", "20W", "30W"])]
    tg = (st["wall"] - t0).dt.total_seconds() / 60
    g = (st["ch3_vavg"] * 1.0077 + st["ch4_vavg"] * 1.0102) / 2
    fig, (a0, a1, a2) = plt.subplots(3, 1, figsize=(8.5, 8.2), sharex=True, gridspec_kw={"height_ratios": [1, 2.2, 1.6]})
    a0.plot(mod["t_s"] / 60, mod["P_W"], color=INK2, lw=1.5, drawstyle="steps-post")
    a0.set_ylabel("load power (W)")
    a0.set_title("Thermal run, no fan, 1.5 A: 10 / 20 / 30 W for 3 min, hot ceiling sweep, cool-down", loc="left")
    a1.plot(pts["t_s"] / 60, pts["tc_C"], "o", color=CH_COLOR[1], ms=3.5, label="TC on heatsink at Q2 thermal pad (video + chat)")
    a1.plot(mod["t_s"] / 60, mod["T_model_C"], color=CH_COLOR[2], lw=1.5,
            label=f"fit: {tf['R1_K_per_W']:.2f} K/W @ {tf['tau1_s']:.0f} s + {tf['R2_K_per_W']:.2f} K/W @ {tf['tau2_s'] / 60:.1f} min "
                  f"(rms {tf['rms_K']:.2f} K)")
    a1.set_ylabel("TC (°C)")
    a1.legend(loc="upper left", fontsize=8.5)
    a2.plot(tg, (g - gf["g0_V"]) * 1e3, color=CH_COLOR[3], lw=1.5)
    a2.set_ylabel("gate drop at 1.5 A (mV)")
    a2.set_xlabel("time (min from video start, 20:25:28)")
    a2.text(0.01, 0.06, f"gate tempco self-calibrated {gf['implied_tempco_mV_per_K']:.1f} mV/K; die to heatsink "
            f"{gf['tempco_-3.7']['die_above_assembly_K_per_W_total'] * 2:.1f} K/W per FET", transform=a2.transAxes,
            fontsize=8.5, color=INK2)
    fig.tight_layout()
    out = [run / "plot_3_8_thermal.png"]
    fig.savefig(out[0]); plt.close(fig)

    # Operating envelope (for using the load on bucks)
    v = np.linspace(0.05, 30, 600)
    r_on, v_off = 0.559, -0.038
    i_r = np.clip((v - v_off) / r_on, 0, None)
    pm_best = gf["tempco_-3.7"]["P_max_W_Tj125_amb25"]
    pm_lo, pm_hi = gf["tempco_-3.0"]["P_max_W_Tj125_amb25"], gf["tempco_-5.0"]["P_max_W_Tj125_amb25"]
    env = np.minimum.reduce([i_r, np.full_like(v, 1.93), pm_best / v])
    fig, ax = plt.subplots(figsize=(8.5, 4.8))
    ax.fill_between(v, 0, env, color="#cde2fb", label="usable (cold, Tj <= 125 °C, 25 °C ambient, no fan)")
    ax.plot(v, i_r, ls="--", color=INK2, lw=1)
    ax.axhline(1.93, color=CH_COLOR[1], lw=1.5)
    ax.axhline(2.04, color=CH_COLOR[1], lw=1, ls=":")
    ax.plot(v, pm_best / v, color=CH_COLOR[2], lw=1.5)
    ax.fill_between(v, pm_lo / v, pm_hi / v, color=CH_COLOR[2], alpha=0.15, lw=0)
    ax.plot(v, 35 / v, color=SAT_COLOR, lw=1, ls=":")
    ax.annotate("gates saturated: 0.56 Ω", (0.7, (0.7 - v_off) / r_on), xytext=(8, 0), textcoords="offset points", fontsize=9, color=INK)
    ax.annotate("gate-drive ceiling 1.93 A cold / 2.04 A hot (P1)", (12, 1.93), xytext=(0, 5), textcoords="offset points", fontsize=9, color=INK)
    ax.annotate(f"thermal: {pm_best:.0f} W (band {pm_lo:.0f}-{pm_hi:.0f} W)", (24, pm_best / 24), xytext=(-6, 8),
                textcoords="offset points", ha="right", fontsize=9, color=INK)
    ax.annotate("35 W software limit", (29, 35 / 29), xytext=(-4, -14), textcoords="offset points", ha="right", fontsize=9, color=INK)
    ax.set_xlim(0, 30); ax.set_ylim(0, 2.4)
    ax.set_xlabel("DUT voltage (V)")
    ax.set_ylabel("load current (A)")
    ax.set_title("Rev A operating envelope (measured)")
    ax.legend(loc="lower left", fontsize=8.5)
    fig.tight_layout()
    out.append(run / "plot_operating_envelope.png")
    fig.savefig(out[1]); plt.close(fig)
    return out
