"""Telemetry stream: a timestamped ring buffer with loss accounting.

`TelemetryStream` wraps a device simulator, records every emitted frame in a
ring buffer, and tracks packet loss so the HITL gates can reason about
stream health.
"""

from __future__ import annotations

import collections
import time
from dataclasses import dataclass
from typing import Optional

from .device_sim import DeviceSimulator


@dataclass
class TelemetryReport:
    """Summary of a stream window, as consumed by the gates/benchmark."""

    frames_received: int
    frames_expected: int
    loss_pct: float
    uptime_s: float
    window_start: float
    window_end: float

    @property
    def loss_count(self) -> int:
        return self.frames_expected - self.frames_received


class TelemetryStream:
    """In-process stand-in for the serial telemetry pipe to a real device."""

    def __init__(self, device: DeviceSimulator, maxlen: int = 10_000) -> None:
        self.device = device
        self._buffer: collections.deque[dict] = collections.deque(maxlen=maxlen)
        self._total_received = 0
        self._total_expected = 0
        self._window_start = 0.0

    # -- capture ---------------------------------------------------------
    def start(self) -> None:
        self._window_start = time.monotonic()
        self._total_received = 0
        self._total_expected = 0
        self._buffer.clear()

    def capture(self, frames: list[dict], expected: Optional[int] = None) -> int:
        """Record ``frames``; ``expected`` is how many we asked for (for loss)."""
        for f in frames:
            self._buffer.append(f)
            self._total_received += 1
        self._total_expected += expected if expected is not None else len(frames)
        return len(frames)

    def run_for(self, duration_s: float, hz: Optional[float] = None) -> int:
        """Pull telemetry from the device for ``duration_s`` and capture it.

        Expected frame count is the scheduled count for the window
        (``int(duration * hz)``), so a clean link reports 0% loss and any
        dropped frame shows up as real loss.
        """
        self.start()
        rate = hz or self.device.cfg.telemetry_hz
        frames = self.device.stream(duration_s, hz=hz)
        expected = int(duration_s * rate)
        self.capture(frames, expected=expected)
        return len(frames)

    # -- queries ---------------------------------------------------------
    def last(self, n: int = 1) -> list[dict]:
        return list(self._buffer)[-n:]

    def report(self, uptime_override: Optional[float] = None) -> TelemetryReport:
        now = time.monotonic()
        loss = (
            (1.0 - self._total_received / self._total_expected) * 100.0
            if self._total_expected
            else 0.0
        )
        uptime = uptime_override if uptime_override is not None else self.device.uptime_s()
        return TelemetryReport(
            frames_received=self._total_received,
            frames_expected=self._total_expected,
            loss_pct=round(max(loss, 0.0), 3),
            uptime_s=round(uptime, 3),
            window_start=self._window_start,
            window_end=now,
        )
