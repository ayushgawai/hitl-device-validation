"""Tests for the device simulator."""

import pytest

from hitl_device_validation.device_sim import DeviceConfig, DeviceSimulator


def test_emitted_frame_shape():
    dev = DeviceSimulator(DeviceConfig(name="so101"))
    frame = dev.emit(1)[0]
    assert set(frame) == {"ts", "board", "uptime_s", "temp_c", "vbat_v", "joints_deg"}
    assert len(frame["joints_deg"]) == 6
    assert frame["board"] == "so101"


def test_frame_round_trips_through_wire_format():
    dev = DeviceSimulator(DeviceConfig(name="so101"))
    line = DeviceSimulator.serialize(dev.emit(1)[0])
    back = DeviceSimulator.deserialize(line)
    assert back["board"] == "so101"
    assert back["joints_deg"]


def test_boot_fail_path():
    dev = DeviceSimulator(DeviceConfig(name="so101", boot_fail=True))
    assert dev.boot() == "BOOT_FAIL"
    assert dev.uptime_s() < 0


def test_drop_rate_reduces_received_frames():
    dev = DeviceSimulator(DeviceConfig(name="so101", drop_rate=0.99))
    got = dev.emit(200)
    assert len(got) < 200


def test_invalid_joint_count_rejected():
    with pytest.raises(ValueError):
        DeviceConfig(name="x", joint_count=0)
