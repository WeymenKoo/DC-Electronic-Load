"""Named scope probe maps. Each entry: (location, net, vmin, vmax) for the screen scaling.

All probe grounds go to GND (the DUT- terminal). The operator moves probes by hand; scripts either prompt
(interactive) or accept --probes-ok when the operator confirmed the map in chat. The map is logged per run.
"""
from __future__ import annotations

PROBE_MAPS: dict[str, dict[int, tuple[str, str, float, float]]] = {
    "probecheck": {c: ("CTL J10", "+4.096V", 0.0, 5.0) for c in (1, 2, 3, 4)},   # all four tips on one node
    "rails": {
        1: ("CTL TP4", "+3V3", 0.0, 4.0),
        2: ("CTL J10", "+4.096V", 0.0, 5.0),
        3: ("CTL TP1", "+5USB", 0.0, 6.0),
        4: ("CTL TP3", "+5V (TPS5430 out)", 0.0, 6.0),
    },
    "dac": {                                   # Phase 2: DAC transfer and gate-drive ceiling, no DUT
        1: ("CTL J9", "LOAD_CTRL", 0.0, 1.6),
        2: ("PWR J3", "Control_Voltage", 0.0, 0.25),
        3: ("PWR J2", "Gate1", 0.0, 5.0),
        4: ("PWR J1", "Gate2", 0.0, 5.0),
    },
    "fets": {                                  # Phase 3.1/3.2: gate voltage and per-FET current at once
        1: ("PWR J4", "Source2", 0.0, 0.25),   # CH1 has a scope offset error: zero-referenced at DAC 0
        2: ("PWR J5", "Source1", 0.0, 0.25),
        3: ("PWR J2", "Gate1", 0.0, 5.0),
        4: ("PWR J1", "Gate2", 0.0, 5.0),
    },
    "vsen_ref": {                              # 3.7 VSEN fault + 3.9 reference drift
        1: ("CTL J10", "+4.096V", 0.0, 5.0),    # CH1: drift only (constant offset error cancels at fixed settings)
        2: ("CTL P3.10", "DUT_VSEN", 0.0, 5.0),  # same net as PWR TP1 (stacked header, pin 10 connected)
        3: ("PWR J2", "Gate1", 0.0, 5.0),
        4: ("PWR J1", "Gate2", 0.0, 5.0),
    },
    "gates": {
        1: ("PWR J3", "Control_Voltage", 0.0, 0.25),
        2: ("PWR J2", "Gate1", 0.0, 5.0),
        3: ("PWR J1", "Gate2", 0.0, 5.0),
        4: ("PWR J5", "Source1", 0.0, 0.25),
    },
    "loop": {
        1: ("PWR J3", "Control_Voltage", 0.0, 0.25),
        2: ("PWR J2", "Gate1", 0.0, 5.0),
        3: ("PWR J5", "Source1", 0.0, 0.25),
        4: ("PWR J4", "Source2", 0.0, 0.25),
    },
    "vsen": {
        1: ("PWR TP1", "DUT_VSEN", 0.0, 5.0),
        2: ("PWR TP2", "DUT_ISEN", 0.0, 1.5),
        3: ("CTL J9", "LOAD_CTRL", 0.0, 1.6),
        4: ("PWR J3", "Control_Voltage", 0.0, 0.25),
    },
}


def describe(name: str) -> str:
    lines = [f"Probe map '{name}' (all grounds on GND / DUT-, probes at 10x):"]
    for ch, (loc, net, lo, hi) in PROBE_MAPS[name].items():
        lines.append(f"  CH{ch}: {loc:8s} {net}")
    return "\n".join(lines)


def confirm(name: str, probes_ok: bool) -> dict:
    print(describe(name))
    if not probes_ok:
        input("Move the probes as listed, then press Enter...")
    return {f"ch{c}": {"location": l, "net": n} for c, (l, n, _, _) in PROBE_MAPS[name].items()}


def setup_scope(scope, name: str, bw: str = "20M"):
    for ch, (_, _, lo, hi) in PROBE_MAPS[name].items():
        scope.channel(ch, True, lo, hi, probe=10, bw=bw)


def net(name: str, ch: int) -> str:
    return PROBE_MAPS[name][ch][1]
