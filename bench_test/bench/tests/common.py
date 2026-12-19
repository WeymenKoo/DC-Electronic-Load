"""Shared bits for the test scripts."""
from __future__ import annotations

import argparse
import time

from .. import probes
from ..log import Run
from ..safety import Bench, isen_amps


def parser(desc: str) -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=desc)
    p.add_argument("--probes-ok", action="store_true", help="operator already placed the probes (confirmed in chat)")
    p.add_argument("--go", action="store_true", help="skip the 'type go' confirmation (operator confirmed in chat)")
    p.add_argument("--note", default="", help="free text stored in meta.json")
    return p


def plan_and_go(plan: str, go: bool):
    print("=" * 72)
    print(plan.strip())
    print("=" * 72)
    if not go and input("Type 'go' to start: ").strip().lower() != "go":
        raise SystemExit("not started")


def start_run(bench: Bench, test: str, probe_map: str | None, args, extra: dict | None = None) -> Run:
    pm = probes.confirm(probe_map, args.probes_ok) if probe_map else None
    meta = {"probe_map_name": probe_map, "probe_map": pm, "instruments": bench.idns(),
            "session": bench.cfg.get("session"), "board_cfg": bench.cfg.get("board"), "note": args.note}
    meta.update(extra or {})
    run = Run(test, meta)
    if probe_map and bench.scope:
        probes.setup_scope(bench.scope, probe_map)
    return run


def load_cols(bench: Bench) -> dict:
    """Latest monitor snapshot flattened into CSV columns."""
    s = bench.latest
    m = s.get("meas")
    out = {"psu_vout": s.get("psu_v"), "psu_iout": s.get("psu_i"),
           "psu_mode": (("CV" if s["psu_status"]["cv"] else "CC") + ("/ON" if s["psu_status"]["output"] else "/OFF"))
           if "psu_status" in s else None}
    if m is not None:
        out.update({"dac_fw": m.dac, "isen_raw": m.isen, "isen_A": isen_amps(m.isen, bench.cfg), "vsen_raw": m.vsen,
                    "vrefint_raw": m.vrefint, "vdda_est": m.vdda_from_vrefint, "tmcu_raw": m.tmcu,
                    "flags": f"{'A' if m.armed else 'D'}{m.flags:02X}"})
    return out


def settle(bench: Bench, s: float):
    """Sleep, then wait for a monitor reading taken after the sleep."""
    bench.sleep(s)
    bench.wait_fresh(time.time())
