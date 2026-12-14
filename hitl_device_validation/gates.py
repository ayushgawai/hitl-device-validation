"""HITL pass/fail gates.

Each gate inspects one concern and returns a `GateResult` with a verdict and
evidence. The overall run passes only when every gate passes — the human in
the loop reviews failing gates, which is why the package is called HITL.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from .flash import FlashResult
from .telemetry import TelemetryReport


@dataclass
class GateResult:
    name: str
    passed: bool
    detail: str
    threshold: str = ""

    def line(self) -> str:
        mark = "PASS" if self.passed else "FAIL"
        suffix = f" (threshold {self.threshold})" if self.threshold else ""
        return f"[{mark}] {self.name}{suffix}: {self.detail}"


@dataclass
class GateThresholds:
    """Numeric thresholds for a validation run."""

    max_loss_pct: float = 5.0
    min_uptime_s: float = 2.0
    min_flash_chunks: int = 1

    def validate(self) -> None:
        if self.max_loss_pct < 0 or self.max_loss_pct > 100:
            raise ValueError("max_loss_pct must be in [0, 100]")
        if self.min_uptime_s < 0:
            raise ValueError("min_uptime_s must be >= 0")


@dataclass
class HITLReport:
    gates: list[GateResult] = field(default_factory=list)
    flash: Optional[FlashResult] = None
    telemetry: Optional[TelemetryReport] = None
    device_name: str = ""

    @property
    def passed(self) -> bool:
        return bool(self.gates) and all(g.passed for g in self.gates)

    def failed_gates(self) -> list[GateResult]:
        return [g for g in self.gates if not g.passed]


def flash_gate(flash: FlashResult) -> GateResult:
    """Boot-verification gate: firmware flashed and device reports new version."""
    detail = (
        f"{flash.firmware.name}@{flash.firmware.version} flashed "
        f"{flash.flashed_bytes} bytes in {flash.duration_s:.3f}s; "
        f"boot={flash.boot_status}"
    )
    return GateResult("flash", flash.ok, detail, "boot OK + version match")


def telemetry_gate(report: TelemetryReport, th: GateThresholds) -> GateResult:
    """Stream-health gate: packet loss under threshold."""
    passed = report.loss_pct <= th.max_loss_pct
    detail = (
        f"{report.frames_received}/{report.frames_expected} frames "
        f"(loss {report.loss_pct:.2f}%)"
    )
    return GateResult("telemetry", passed, detail, f"loss <= {th.max_loss_pct}%")


def uptime_gate(report: TelemetryReport, th: GateThresholds) -> GateResult:
    """Uptime gate: device stayed booted long enough for a stable window."""
    passed = report.uptime_s >= th.min_uptime_s
    detail = f"uptime {report.uptime_s:.2f}s"
    return GateResult("uptime", passed, detail, f"uptime >= {th.min_uptime_s}s")


def evaluate(
    flash: FlashResult,
    telemetry: TelemetryReport,
    device_name: str,
    th: Optional[GateThresholds] = None,
) -> HITLReport:
    """Run all gates against one flash + telemetry pair."""
    th = th or GateThresholds()
    th.validate()
    report = HITLReport(device_name=device_name, flash=flash, telemetry=telemetry)
    report.gates = [
        flash_gate(flash),
        telemetry_gate(telemetry, th),
        uptime_gate(telemetry, th),
    ]
    return report
