"""Hard limits, abort handler and the heartbeat / monitor thread.

Limits are constants on purpose (not config). One abort() sends DAC 0, DISARM, OUT0 in that order, each
wrapped so one failure does not stop the others. It is registered with atexit, SIGINT and every exception path
(through Bench.__exit__). The monitor polls MEAS? (this is also the firmware heartbeat) and the PSU readbacks
at ~3 Hz and aborts on any breach or on a reading older than STALE_S.
"""
from __future__ import annotations

import atexit
import math
import signal
import threading
import time
import traceback

import pyvisa

from .config import load_config, resolve_ports
from .instruments.dho804 import DHO804
from .instruments.eload import ELoad, MAX_DAC_CODE
from .instruments.ka3005p import KA3005P

PSU_V_MAX = 30.0
PSU_I_MAX = 4.2
LOAD_DAC_MAX = MAX_DAC_CODE      # 1467
POWER_MAX_W = 35.0
NTC_MAX_C = 80.0                 # not enforceable this session (no NTC on the MCU)
TJ_MAX_C = 125.0
STALE_S = 1.5
POLL_S = 0.3


class Aborted(RuntimeError):
    pass


class Bench:
    """Opens the instruments, runs the monitor, owns abort(). Use as a context manager."""

    def __init__(self, need_load=True, need_psu=True, need_scope=True, psu_on_dut=True):
        self.cfg = load_config()
        self.rm = pyvisa.ResourceManager() if need_scope else None
        need = tuple(n for n, f in (("load", need_load), ("psu", need_psu), ("scope", need_scope)) if f)
        self.ports = resolve_ports(self.cfg, self.rm, need)
        self.load = ELoad(self.ports["load"]) if need_load else None
        self.psu = KA3005P(self.ports["psu"]) if need_psu else None
        self.scope = DHO804(self.ports["scope"], self.rm) if need_scope else None
        self.psu_on_dut = psu_on_dut
        self.latest: dict = {}
        self.abort_reason: str | None = None
        self._stop = threading.Event()
        self._aborted_once = False
        self._thread: threading.Thread | None = None
        atexit.register(self.abort, "atexit")
        self._old_sigint = signal.signal(signal.SIGINT, self._sigint)

    # ------------------------------------------------------------------ lifecycle
    def __enter__(self):
        if self.load:
            st = self.load.state()
            if not st.startswith("DISARMED"):
                self.load.disarm()
        self.start_monitor()
        return self

    def __exit__(self, et, ev, tb):
        if et is not None:
            traceback.print_exception(et, ev, tb)
        self.abort("end of test" if et is None else f"exception: {et.__name__}: {ev}")
        self._stop.set()
        atexit.unregister(self.abort)
        if self._thread:
            self._thread.join(timeout=2)
        signal.signal(signal.SIGINT, self._old_sigint)
        for i in (self.load, self.psu, self.scope):
            if i:
                i.close()
        return False

    def _sigint(self, *_):
        self.abort("Ctrl-C")
        raise KeyboardInterrupt

    def idns(self) -> dict:
        return {"load": self.load.idn() if self.load else None,
                "psu": self.psu.idn() if self.psu else None,
                "scope": self.scope.idn() if self.scope else None,
                "ports": self.ports}

    # ------------------------------------------------------------------ abort
    def abort(self, reason: str = "abort"):
        first = not self._aborted_once
        self._aborted_once = True
        if reason not in ("end of test", "atexit") and self.abort_reason is None:
            self.abort_reason = reason
        for name, fn in (("DAC 0", lambda: self.load and self.load.query("DAC 0", lock_timeout=1.0)),
                         ("DISARM", lambda: self.load and self.load.query("DISARM", lock_timeout=1.0)),
                         ("OUT0", lambda: self.psu and self.psu.write("OUT0", lock_timeout=1.0))):
            try:
                fn()
            except Exception as e:
                print(f"[abort] {name} failed: {e}")
        if first or reason not in ("atexit",):
            print(f"[abort] {reason}: DAC 0, DISARM, OUT0 sent")

    def check(self):
        """Call often from test loops: raises if the monitor aborted."""
        if self.abort_reason:
            raise Aborted(self.abort_reason)
        snap = self.latest
        if snap and time.time() - snap.get("t", 0) > STALE_S + 1.0:
            self.abort("monitor stalled")
            raise Aborted("monitor stalled")

    # ------------------------------------------------------------------ monitor
    def start_monitor(self):
        self._thread = threading.Thread(target=self._monitor, name="monitor", daemon=True)
        self._thread.start()
        t = time.time()
        while not self.latest and time.time() - t < 3:
            time.sleep(0.05)

    def _monitor(self):
        last_ok = time.time()
        while not self._stop.is_set():
            snap = {"t": time.time()}
            try:
                if self.load:
                    m = self.load.meas()
                    snap["meas"] = m
                if self.psu:
                    snap["psu_v"] = self.psu.vout()
                    snap["psu_i"] = self.psu.iout()
                    snap["psu_status"] = self.psu.status()
                self.latest = snap
                last_ok = snap["t"]
                why = self._limits(snap)
                if why:
                    self.abort(why)
            except Exception as e:
                if time.time() - last_ok > STALE_S:
                    self.abort(f"stale readings ({e})")
            self._stop.wait(POLL_S)

    def _limits(self, s: dict) -> str | None:
        m = s.get("meas")
        if m is not None:
            if m.dac > LOAD_DAC_MAX:
                return f"DAC {m.dac} > {LOAD_DAC_MAX}"
            if m.flags:
                return f"load fault flags 0x{m.flags:02X}"
        if "psu_v" in s:
            v, i = s["psu_v"], s["psu_i"]
            if v > PSU_V_MAX + 0.2:
                return f"PSU V {v} > {PSU_V_MAX}"
            if i > PSU_I_MAX:
                return f"PSU I {i} > {PSU_I_MAX}"
            if self.psu_on_dut and v * i > POWER_MAX_W:
                return f"power {v * i:.1f} W > {POWER_MAX_W}"
        return None

    def wait_fresh(self, after: float | None = None, timeout: float = 2.0) -> dict:
        after = time.time() if after is None else after
        t0 = time.time()
        while time.time() - t0 < timeout:
            self.check()
            if self.latest.get("t", 0) > after:
                return self.latest
            time.sleep(0.02)
        raise Aborted("no fresh reading")

    def sleep(self, s: float):
        end = time.time() + s
        while time.time() < end:
            self.check()
            time.sleep(min(0.05, max(0.0, end - time.time())))


def isen_amps(counts: float, cfg: dict) -> float:
    b = cfg["board"]
    return (counts - b.get("isen_zero_counts", 0.0)) / 4095.0 * b["vdda"] / b["isen_v_per_a"]


def requested_amps(code: int, cfg: dict) -> float:
    return code * cfg["board"]["ma_per_code"] / 1000.0


def finite(x) -> bool:
    return x is not None and not (isinstance(x, float) and math.isnan(x))
