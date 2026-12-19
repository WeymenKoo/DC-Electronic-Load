"""Per-run result folders: results/YYYY-MM-DD_HHMM_<test>/ with data.csv, meta.json, *.png, waveforms/*.csv."""
from __future__ import annotations

import csv
import json
import subprocess
import time
from datetime import datetime
from pathlib import Path

import numpy as np

from .config import RESULTS, ROOT


def git_hash() -> str | None:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True,
                              text=True, timeout=5).stdout.strip() or None
    except Exception:
        return None


class Run:
    def __init__(self, test: str, meta: dict | None = None):
        self.dir = RESULTS / f"{datetime.now():%Y-%m-%d_%H%M%S}_{test}"
        self.dir.mkdir(parents=True, exist_ok=False)
        (self.dir / "waveforms").mkdir()
        self.meta = {"test": test, "started": datetime.now().isoformat(timespec="seconds"), "git": git_hash()}
        self.meta.update(meta or {})
        self._rows: list[dict] = []
        self._fields: list[str] = []
        self.save_meta()
        print(f"[run] {self.dir}")

    def save_meta(self):
        (self.dir / "meta.json").write_text(json.dumps(self.meta, indent=2, default=str))

    def row(self, **kw):
        """Append a row; new columns extend the header (the CSV is rewritten, files are small)."""
        kw = {"timestamp": time.time(), **kw}
        self._rows.append(kw)
        self._fields += [k for k in kw if k not in self._fields]
        with open(self.dir / "data.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=self._fields)
            w.writeheader()
            for r in self._rows:
                w.writerow({k: r.get(k, "") for k in self._fields})

    def waveform(self, name: str, t: np.ndarray, chans: dict[str, np.ndarray]):
        path = self.dir / "waveforms" / f"{name}.csv"
        cols = ["t_s"] + list(chans)
        arr = np.column_stack([t] + [chans[k] for k in chans])
        np.savetxt(path, arr, delimiter=",", header=",".join(cols), comments="", fmt="%.9g")
        return path

    def path(self, name: str) -> Path:
        return self.dir / name

    def close(self, **extra):
        self.meta.update(extra)
        self.meta["finished"] = datetime.now().isoformat(timespec="seconds")
        self.save_meta()
