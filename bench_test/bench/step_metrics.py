"""Step-response metrics from an averaged capture (normalised 0..1 between pre- and post-edge levels)."""
from __future__ import annotations

import numpy as np


def normalise(t: np.ndarray, y: np.ndarray, rising: bool = True) -> tuple[np.ndarray, float, float]:
    """Map the pre-edge level to 0 and the post-edge level to 1 (works for either edge direction)."""
    span = t.max() - t.min()
    pre = y[t < t.min() + 0.1 * span]                 # first 10 % of the record (before the edge)
    post = y[t > t.max() - 0.25 * span]               # last 25 %
    y0, y1 = float(np.median(pre)), float(np.median(post))
    return (y - y0) / (y1 - y0), y0, y1


def _smooth(t: np.ndarray, y: np.ndarray, window_s: float) -> np.ndarray:
    dt = float(np.median(np.diff(t)))
    k = max(25, int(round(window_s / dt)))
    yp = np.pad(y, (k // 2, k - 1 - k // 2), mode="edge")      # edge padding: no sag at the record ends
    return np.convolve(yp, np.ones(k) / k, mode="valid")


def metrics(t: np.ndarray, yn: np.ndarray) -> dict:
    """yn goes 0 -> 1. Rise = 10-90 % (0.5 µs smoothing), overshoot = smoothed peak above 1,
    settle = last exit from the +/-5 % band after a >= 2 µs / 25-sample moving average (averaged noise
    is still +/-2-3 % of the step, so a 2 % band is not resolvable here)."""
    span = t.max() - t.min()
    edge_from = t.min() + 0.1 * span
    win = t >= edge_from
    tt = t[win]
    y_fast = _smooth(t, yn, 0.5e-6)[win]
    y_slow = _smooth(t, yn, 2e-6)[win]
    def cross(level):
        i = int(np.argmax(y_fast >= level))
        return float(tt[i]) if y_fast[i] >= level else float("nan")
    t10, t90 = cross(0.1), cross(0.9)
    over = float(max(0.0, np.max(y_slow) - 1.0) * 100)
    out = np.abs(y_slow - 1.0) > 0.05
    out[:int(np.argmax(tt >= t10))] = True                      # before the edge counts as "not settled"
    t_settle = float(tt[np.where(out)[0][-1]]) if out.any() else float("nan")
    edge_ref = 0.0
    return {"t10_us": t10 * 1e6, "t90_us": t90 * 1e6, "rise_10_90_us": (t90 - t10) * 1e6,
            "overshoot_pct": over, "settle_5pct_us": (t_settle - edge_ref) * 1e6}
