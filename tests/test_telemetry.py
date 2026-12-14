"""Tests for the telemetry stream module."""

from hitl_device_validation.device_sim import DeviceConfig, DeviceSimulator
from hitl_device_validation.telemetry import TelemetryStream


def test_capture_and_report_no_loss():
    dev = DeviceSimulator(DeviceConfig(name="so101"))
    dev.boot()
    frames = dev.emit(50)
    stream = TelemetryStream(dev)
    stream.start()
    stream.capture(frames, expected=50)
    rep = stream.report()
    assert rep.frames_received == 50
    assert rep.loss_pct == 0.0
    assert rep.uptime_s >= 0


def test_loss_accounting_when_frames_dropped():
    dev = DeviceSimulator(DeviceConfig(name="so101", drop_rate=0.5))
    dev.boot()
    frames = dev.emit(200)  # ~50% dropped, so we receive well under 200
    stream = TelemetryStream(dev)
    stream.start()
    stream.capture(frames, expected=200)
    rep = stream.report()
    assert rep.loss_count > 0
    assert rep.loss_pct > 0.0
    assert rep.frames_expected == 200
    assert rep.frames_received < 200


def test_run_for_pulls_from_device():
    dev = DeviceSimulator(DeviceConfig(name="so101", telemetry_hz=50.0))
    dev.boot()
    stream = TelemetryStream(dev)
    got = stream.run_for(0.1, hz=50.0)  # 100 ms window at 50 Hz -> ~5 frames
    assert got >= 3
    rep = stream.report()
    assert rep.frames_received == got


def test_ring_buffer_bounded():
    dev = DeviceSimulator(DeviceConfig(name="so101"))
    dev.boot()
    stream = TelemetryStream(dev, maxlen=10)
    stream.start()
    stream.capture(dev.emit(30))
    assert len(stream.last(30)) == 10  # deque capped at maxlen
