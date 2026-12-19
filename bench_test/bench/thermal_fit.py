"""Two-pole thermal fit of the TC reading against the load power: T = Ta + R1*lp(P,tau1) + R2*lp(P,tau2).
Power comes from the logged PSU V x I (thermal run) plus estimates for the step tests before it."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd


def power_series(run: Path, t0: pd.Timestamp, t_end: pd.Timestamp) -> tuple[np.ndarray, np.ndarray]:
    df = pd.read_csv(run / "data.csv", parse_dates=["wall"])
    df = df.dropna(subset=["wall"])
    df["P"] = df["psu_vout"] * df["psu_iout"]
    t = np.arange(0, int((t_end - t0).total_seconds()) + 1, 1.0)
    p = np.zeros_like(t)
    tw = (df["wall"] - t0).dt.total_seconds().to_numpy()
    p_log = np.interp(t, tw, df["P"].to_numpy(), left=np.nan, right=np.nan)
    first, last = tw.min(), tw.max()
    p[(t >= first) & (t <= last)] = p_log[(t >= first) & (t <= last)]
    # Step tests before the thermal run (video 0..54 s), estimated from the PSU display: 5 V test then 12 V test
    p[(t < 27)] = 2.5
    p[(t >= 27) & (t < first)] = 6.0
    p[t > last] = 0.0                          # load off after the cool-down logging
    return t, p


def lowpass(p: np.ndarray, tau: float, dt: float = 1.0) -> np.ndarray:
    a = dt / tau
    y = np.zeros_like(p)
    for i in range(1, len(p)):
        y[i] = y[i - 1] + a * (p[i - 1] - y[i - 1])
    return y


def fit(t, p, tm, Tm):
    best = None
    idx = np.clip(np.round(tm).astype(int), 0, len(t) - 1)
    for tau1 in np.geomspace(5, 400, 40):
        y1 = lowpass(p, tau1)[idx]
        for tau2 in np.geomspace(300, 6000, 40):
            if tau2 <= tau1 * 2:
                continue
            y2 = lowpass(p, tau2)[idx]
            A = np.column_stack([np.ones_like(y1), y1, y2])
            c, *_ = np.linalg.lstsq(A, Tm, rcond=None)
            if c[1] < 0 or c[2] < 0:
                continue
            r = np.sqrt(np.mean((A @ c - Tm) ** 2))
            if best is None or r < best[0]:
                best = (r, tau1, tau2, *c)
    return best


def main(run: Path):
    v = pd.read_csv(run / "tc_video_readings.csv", parse_dates=["wall"])
    c = pd.read_csv(run / "tc_cooldown_manual.csv", parse_dates=["wall"])
    tcs = pd.concat([v[["wall", "tc_C"]], c[["wall", "tc_C"]]]).sort_values("wall")
    t0 = v["wall"].iloc[0]
    t_end = tcs["wall"].iloc[-1]
    t, p = power_series(run, t0, t_end)
    tm = (tcs["wall"] - t0).dt.total_seconds().to_numpy()
    Tm = tcs["tc_C"].to_numpy()
    r, tau1, tau2, Ta, R1, R2 = fit(t, p, tm, Tm)
    res = {"rms_K": r, "tau1_s": tau1, "tau2_s": tau2, "Ta_C": Ta, "R1_K_per_W": R1, "R2_K_per_W": R2,
           "R_total_K_per_W": R1 + R2, "n_points": int(len(Tm))}
    for P in (10, 20, 30, 40):
        res[f"Tss_at_{P}W_C"] = Ta + (R1 + R2) * P
    idx = np.clip(np.round(tm).astype(int), 0, len(t) - 1)
    model = Ta + R1 * lowpass(p, tau1) + R2 * lowpass(p, tau2)
    pd.DataFrame({"t_s": t, "P_W": p, "T_model_C": model}).to_csv(run / "thermal_model.csv", index=False)
    pd.DataFrame({"t_s": tm, "tc_C": Tm, "model_C": model[idx]}).to_csv(run / "thermal_points.csv", index=False)
    (run / "thermal_fit.json").write_text(json.dumps(res, indent=2))
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
