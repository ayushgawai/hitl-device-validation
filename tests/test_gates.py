"""Tests for the HITL pass/fail gates."""

import pytest

from hitl_device_validation.device_sim import DeviceConfig, DeviceSimulator
from hitl_device_validation.flash import FlashResult, FlashSession, Firmware
from hitl_device_validation.gates import (
    GateThresholds,
    evaluate,
    flash_gate,
    telemetry_gate,
    uptime_gate,
)
from hitl_device_validation.telemetry import TelemetryReport


def _ok_flash() -> FlashResult:
    dev = DeviceSimulator(DeviceConfig(name="so101"))
    res = FlashSession(dev).flash_and_verify(Firmware("fw", "1.0"))
    assert res.ok
    return res


def test_flash_gate_pass():
    res = _ok_flash()
    assert flash_gate(res).passed


def test_flash_gate_fail():
    dev = DeviceSimulator(DeviceConfig(name="so101", boot_fail=True))
    res = FlashSession(dev).flash_and_verify(Firmware("fw", "1.0"))
    assert not flash_gate(res).passed
    assert "BOOT_FAIL" in res.boot_status


def test_telemetry_gate_respects_threshold():
    th = GateThresholds(max_loss_pct=5.0)
    good = TelemetryReport(50, 50, 0.0, 3.0, 0.0, 0.1)
    bad = TelemetryReport(30, 50, 40.0, 3.0, 0.0, 0.1)
    assert telemetry_gate(good, th).passed
    assert not telemetry_gate(bad, th).passed


def test_uptime_gate():
    th = GateThresholds(min_uptime_s=2.0)
    short = TelemetryReport(50, 50, 0.0, 0.5, 0.0, 0.1)
    long_ = TelemetryReport(50, 50, 0.0, 5.0, 0.0, 0.1)
    assert not uptime_gate(short, th).passed
    assert uptime_gate(long_, th).passed


def test_evaluate_all_pass():
    dev = DeviceSimulator(DeviceConfig(name="so101"))
    flash = FlashSession(dev).flash_and_verify(Firmware("fw", "1.0"))
    rep = TelemetryReport(50, 50, 0.0, 5.0, 0.0, 0.1)
    r = evaluate(flash, rep, "so101")
    assert r.passed
    assert not r.failed_gates()


def test_evaluate_any_fail_overall_fails():
    dev = DeviceSimulator(DeviceConfig(name="so101"))
    flash = FlashSession(dev).flash_and_verify(Firmware("fw", "1.0"))
    rep = TelemetryReport(10, 50, 80.0, 5.0, 0.0, 0.1)
    r = evaluate(flash, rep, "so101")
    assert not r.passed
    assert [g.name for g in r.failed_gates()] == ["telemetry"]


def test_invalid_threshold_rejected():
    with pytest.raises(ValueError):
        GateThresholds(max_loss_pct=150.0).validate()
