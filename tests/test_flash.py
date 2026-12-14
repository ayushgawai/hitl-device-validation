"""Tests for the flash + boot-verification module."""

from hitl_device_validation.device_sim import DeviceConfig, DeviceSimulator
from hitl_device_validation.flash import FlashSession, Firmware


def test_flash_and_verify_ok():
    dev = DeviceSimulator(DeviceConfig(name="so101"))
    res = FlashSession(dev).flash_and_verify(Firmware("fw", "1.2.3"))
    assert res.ok
    assert res.boot_status == "BOOT_OK"
    assert res.observed_version == "1.2.3"
    assert res.flashed_bytes == res.firmware.size_bytes
    assert res.duration_s > 0


def test_flash_fails_when_boot_fails():
    dev = DeviceSimulator(DeviceConfig(name="so101", boot_fail=True))
    res = FlashSession(dev).flash_and_verify(Firmware("fw", "1.2.3"))
    assert not res.ok
    assert res.boot_status == "BOOT_FAIL"
    assert res.observed_version != "1.2.3"


def test_flash_time_scales_with_image_size():
    dev = DeviceSimulator(DeviceConfig(name="so101"))
    s = FlashSession(dev)
    small = s.flash_and_verify(Firmware("fw", "1", size_bytes=64 * 1024))
    big = s.flash_and_verify(Firmware("fw", "2", size_bytes=4 * 1024 * 1024))
    assert big.duration_s > small.duration_s
    # 64 KB in 64-KB chunks -> 1 chunk; 4 MB -> 64 chunks
    assert small.chunks == 1
    assert big.chunks == 64
