"""Benchmark reporting: flash time, boot success, packet loss, uptime.

`run_benchmark` drives one full HITL cycle (flash -> boot verify -> telemetry
window -> gates) and returns a `Benchmark` that knows how to render itself
as a human table and a JSON object (for CI dashboards).
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Optional

from .device_sim import DeviceSimulator
from .flash import FlashSession, Firmware
from .gates import HITLReport, GateThresholds, evaluate
from .telemetry import TelemetryStream


@dataclass
class Benchmark:
    """One benchmark run, plus the verdict of the gates it produced."""

    device_name: str
    firmware: str
    version: str
    flash_s: float
    boot_success: bool
    packets_received: int
    packets_expected: int
    packet_loss_pct: float
    uptime_s: float
    gates_passed: int
    gates_total: int
    passed: bool
    wall_s: float
    gate_lines: Optional[list[str]] = None  # human-readable gate verdicts

    def to_json(self) -> str:
        obj = self.__dict__.copy()
        obj.pop("gate_lines", None)
        return json.dumps(obj, indent=2, sort_keys=True)

    def table(self) -> str:
        def _line(label: str, value: str) -> str:
            return f"  {label:<18} {value}"

        lines = [
            f"Benchmark: {self.device_name}  (firmware {self.firmware} v{self.version})",
            "  " + "-" * 44,
            _line("flash time", f"{self.flash_s:.3f} s"),
            _line("boot success", "yes" if self.boot_success else "no"),
            _line("packets rx/exp", f"{self.packets_received}/{self.packets_expected}"),
            _line("packet loss", f"{self.packet_loss_pct:.2f} %"),
            _line("uptime", f"{self.uptime_s:.2f} s"),
            _line("gates passed", f"{self.gates_passed}/{self.gates_total}"),
            _line("verdict", "PASS" if self.passed else "FAIL"),
            _line("wall time", f"{self.wall_s:.2f} s"),
        ]
        return "\n".join(lines)


def run_benchmark(
    fixture,
    real_time: bool = False,
    speed_scale: float = 1.0,
) -> Benchmark:
    """Run the full HITL cycle against a fixture and report the numbers.

    ``real_time=False`` (the default, "fast mode"): the telemetry window's
    frames are generated in bulk and flash/settle time is *modeled*, not
    slept, so the benchmark runs in milliseconds while still reporting a
    believable 1:1 link time. Uptime is reported as the modeled window
    length so the uptime gate grades the scenario, not the test's wall clock.

    ``real_time=True``: actually sleep for the flash link time and the
    telemetry window (1:1 with a real device, much slower).
    """
    t0 = time.monotonic()
    device = DeviceSimulator(fixture.device)
    flash = FlashSession(device).flash_and_verify(
        fixture.firmware, real_time=real_time, speed_scale=speed_scale
    )

    # Boot the device so the telemetry window starts at a clean boot. The flash
    # stage already drove a boot attempt; this re-arms the clock so uptime is
    # measured over the window. A failed boot leaves the device unable to
    # stream, which is exactly what we want the gate to catch.
    booted = flash.boot_status == "BOOT_OK"
    device.boot()

    stream = TelemetryStream(device)
    rate = fixture.telemetry_hz
    expected = int(fixture.telemetry_duration_s * rate)

    if booted and real_time:
        frames = device.stream(fixture.telemetry_duration_s, hz=rate)
        stream.start()
        stream.capture(frames, expected=expected)
        report = stream.report()  # measured uptime
    elif booted:
        frames = device.emit(expected)  # bulk-generate the scheduled frames
        stream.start()
        stream.capture(frames, expected=expected)
        # Model the window length as uptime so the gate sees a stable window.
        report = stream.report(uptime_override=fixture.telemetry_duration_s)
    else:
        # Device did not boot: no telemetry, full loss, negative uptime.
        stream.start()
        stream.capture([], expected=expected)
        report = stream.report()

    hitl = evaluate(flash, report, fixture.name, fixture.thresholds)
    wall = time.monotonic() - t0

    return Benchmark(
        device_name=fixture.name,
        firmware=fixture.firmware.name,
        version=fixture.firmware.version,
        flash_s=round(flash.duration_s, 3),
        boot_success=flash.boot_status == "BOOT_OK",
        packets_received=report.frames_received,
        packets_expected=report.frames_expected,
        packet_loss_pct=report.loss_pct,
        uptime_s=report.uptime_s,
        gates_passed=sum(g.passed for g in hitl.gates),
        gates_total=len(hitl.gates),
        passed=hitl.passed,
        wall_s=round(wall, 3),
        gate_lines=[g.line() for g in hitl.gates],
    )
