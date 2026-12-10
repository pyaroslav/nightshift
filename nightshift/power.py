"""GPU power sampling, so a local model call can be given a real cost.

A local model has no price list, so Sentry shows $0 for it. The honest number
is electricity: sample GPU draw with nvidia-smi while the call runs, integrate
to joules, and convert with a $/kWh rate. This is GPU draw only (no CPU, fans
or idle amortisation), so it is a floor, not a full TCO.
"""
from __future__ import annotations

import os
import subprocess
import threading
import time

USD_PER_KWH = float(os.environ.get("NIGHTSHIFT_USD_PER_KWH", "0.17"))


class GpuPower:
    def __init__(self, interval_ms: int = 100):
        self.samples: list[tuple[float, float]] = []  # (monotonic time, watts)
        self._lock = threading.Lock()
        self.available = False
        try:
            self._proc = subprocess.Popen(
                ["nvidia-smi", "--query-gpu=power.draw", "--format=csv,noheader,nounits", f"-lms={interval_ms}"],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        except OSError:
            return
        self.available = True
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for line in self._proc.stdout:
            try:
                w = float(line.strip().split("\n")[0])
            except ValueError:
                continue
            with self._lock:
                self.samples.append((time.monotonic(), w))
                if len(self.samples) > 200_000:
                    del self.samples[:100_000]

    def window(self, t0: float, t1: float) -> dict | None:
        """Average watts, joules and USD for the wall-clock window [t0, t1]."""
        if not self.available:
            return None
        with self._lock:
            ws = [w for t, w in self.samples if t0 <= t <= t1]
            if not ws and self.samples:
                ws = [self.samples[-1][1]]
        if not ws:
            return None
        watts = sum(ws) / len(ws)
        joules = watts * (t1 - t0)
        return {"watts": round(watts, 1), "joules": round(joules, 2),
                "usd": joules / 3.6e6 * USD_PER_KWH, "samples": len(ws)}

    def close(self):
        if self.available:
            self._proc.terminate()
