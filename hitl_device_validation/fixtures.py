"""Fixtures: named device + firmware presets used by the CLI and tests.

These are the "known-good" starting points: a device config, a firmware
image, and the threshold set a validation run is graded against.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .device_sim import DeviceConfig
from .flash import Firmware
from .gates import GateThresholds


@dataclass
class Fixture:
    """Everything needed to run a validation for one named device."""

    name: str
    device: DeviceConfig
    firmware: Firmware
    thresholds: GateThresholds = field(default_factory=GateThresholds)
    telemetry_duration_s: float = 3.0
    telemetry_hz: float = 10.0


def so101(boot_fail: bool = False, drop_rate: float = 0.0) -> Fixture:
    """Standard-issue 6-DOF arm fixture (SO-101 class)."""
    return Fixture(
        name="so101",
        device=DeviceConfig(
            name="so101",
            board_id="so101",
            joint_count=6,
            boot_fail=boot_fail,
            drop_rate=drop_rate,
        ),
        firmware=Firmware(name="so101-fw", version="0.9.3", size_bytes=512 * 1024),
        thresholds=GateThresholds(max_loss_pct=5.0, min_uptime_s=2.0),
    )


def so100(seed: int = 7) -> Fixture:
    """Smaller 6-DOF arm fixture (SO-100 class) — same rig, smaller frame."""
    return Fixture(
        name="so100",
        device=DeviceConfig(name="so100", board_id="so100", joint_count=6),
        firmware=Firmware(name="so100-fw", version="0.7.1", size_bytes=384 * 1024),
        thresholds=GateThresholds(max_loss_pct=8.0, min_uptime_s=1.5),
    )


def broken_firmware() -> Fixture:
    """Fixture that reproduces the flash/boot failure path (for red-team tests)."""
    fx = so101(boot_fail=True)
    fx.name = "so101-bootfail"
    return fx


def lossy_link(drop_rate: float = 0.2, seed: int = 1337) -> Fixture:
    """Fixture that simulates a flaky serial link (20% default drop rate).

    ``seed`` keeps the injected drops reproducible so the benchmark and the
    tests observe the same loss figure run to run.
    """
    fx = so101(drop_rate=drop_rate)
    fx.name = "so101-lossy"
    fx.device.seed = seed
    return fx


KNOWN = {
    "so101": lambda: so101(),
    "so100": so100,
    "so101-bootfail": broken_firmware,
    "so101-lossy": lossy_link,
}


def load(name: str) -> Fixture:
    """Look up a fixture by name; raise with a helpful hint when unknown."""
    try:
        return KNOWN[name]()
    except KeyError:
        known = ", ".join(sorted(KNOWN))
        raise KeyError(f"unknown device fixture {name!r}; known: {known}") from None
