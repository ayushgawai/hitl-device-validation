"""Device simulator: models a SO-101-style 6-DOF arm over a serial link.

The simulator emits timestamped JSON telemetry lines (the same wire format a
real device would send) and accepts a small command set, so the flash/boot
gates in this package can run entirely offline.
"""

from __future__ import annotations

import json
import random
import threading
import time
from dataclasses import dataclass, field
from typing import Optional

# Wire format: one JSON object per line, exactly what the serial driver reads.
TELEMETRY_FIELDS = ("ts", "board", "uptime_s", "temp_c", "vbat_v", "joints_deg")

JOINT_NAMES = ("shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll", "gripper")


@dataclass
class DeviceConfig:
    """Static description of a simulated device."""

    name: str
    mcu: str = "stm32f4"
    board_id: str = "so101"
    joint_count: int = 6
    base_temp_c: float = 34.0
    base_vbat_v: float = 7.42
    telemetry_hz: float = 10.0
    # Optional fault injection, used by failure-mode tests:
    boot_fail: bool = False
    drop_rate: float = 0.0  # fraction of telemetry packets dropped
    jitter_ms: int = 0  # extra serial latency per command
    seed: Optional[int] = None  # RNG seed for reproducible telemetry

    def __post_init__(self) -> None:
        if self.joint_count < 1:
            raise ValueError("joint_count must be >= 1")


class DeviceSimulator:
    """A serial-device stand-in with an in-memory ring of telemetry frames."""

    def __init__(self, cfg: Optional[DeviceConfig] = None, seed: Optional[int] = None) -> None:
        self.cfg = cfg or DeviceConfig(name="so101")
        # An explicit ``seed`` arg wins; otherwise fall back to the config's.
        self._rng = random.Random(seed if seed is not None else self.cfg.seed)
        self._booted = False
        self._boot_time = 0.0
        self._lock = threading.Lock()
        self.frames: list[dict] = []
        self.commands: list[dict] = []

    # -- lifecycle -------------------------------------------------------
    def boot(self) -> str:
        """Simulate the firmware boot sequence; returns the boot status line."""
        if self.cfg.boot_fail:
            self._booted = False
            return "BOOT_FAIL"
        self._booted = True
        self._boot_time = time.monotonic()
        return "BOOT_OK"

    def uptime_s(self) -> float:
        """Seconds since successful boot; -1 if not booted."""
        return -1.0 if not self._booted else time.monotonic() - self._boot_time

    # -- telemetry -------------------------------------------------------
    def emit(self, n: int = 1) -> list[dict]:
        """Generate ``n`` telemetry frames (with optional drop-rate injection)."""
        out = []
        for _ in range(n):
            frame = self._make_frame()
            if self._rng.random() >= self.cfg.drop_rate:
                out.append(frame)
                self.frames.append(frame)
        return out

    def _make_frame(self) -> dict:
        with self._lock:
            joints = [self._rng.uniform(-15.0, 15.0) for _ in range(self.cfg.joint_count)]
        return {
            "ts": time.time(),
            "board": self.cfg.board_id,
            "uptime_s": round(self.uptime_s(), 3),
            "temp_c": round(self.cfg.base_temp_c + self._rng.uniform(-0.4, 0.6), 2),
            "vbat_v": round(self.cfg.base_vbat_v + self._rng.uniform(-0.03, 0.03), 3),
            "joints_deg": joints,
        }

    def stream(self, duration_s: float, hz: Optional[float] = None) -> list[dict]:
        """Emit telemetry for ``duration_s`` at the configured rate.

        Returns the frames that survived the link. Sleeps between frames so the
        wall-clock length matches a real device (scaled down via ``hz``).
        """
        rate = hz or self.cfg.telemetry_hz
        interval = 1.0 / rate
        start = time.monotonic()
        emitted: list[dict] = []
        while True:
            remaining = duration_s - (time.monotonic() - start)
            if remaining <= 0:
                break
            emitted.extend(self.emit(1))
            time.sleep(min(interval, max(remaining, 0.0)))
        return emitted

    # -- command channel -------------------------------------------------
    def command(self, cmd: str, payload: Optional[dict] = None) -> dict:
        """Process a control command over the simulated serial link."""
        if self.cfg.jitter_ms:
            time.sleep(self.cfg.jitter_ms / 1000.0)
        reply = {"cmd": cmd, "ok": self._booted, "payload": payload or {}}
        self.commands.append(reply)
        return reply

    @staticmethod
    def serialize(frame: dict) -> str:
        """Encode a frame to the on-the-wire JSON line."""
        return json.dumps(frame, separators=(",", ":"))

    @staticmethod
    def deserialize(line: str) -> dict:
        return json.loads(line)
