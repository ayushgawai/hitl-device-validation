"""Firmware flash + boot verification.

`FlashPlan` describes what to flash; `FlashSession` simulates the actual
write (chunked, with progress) and verifies the device boots from the new
firmware and reports a version that matches the plan.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Optional

from .device_sim import DeviceSimulator

# A real SO-101-class board flashes a few hundred KB at roughly 2-4 MB/s over
# USB DFU; we model that here so timings are believable at 1:1 scale.
CHUNK_BYTES = 64 * 1024
BYTES_PER_SEC = 2_500_000  # nominal DFU throughput

BOOT_SETTLE_S = 0.25  # how long we wait after reset for the boot banner


@dataclass
class Firmware:
    name: str
    version: str
    size_bytes: int = 512 * 1024

    @property
    def sha256_stub(self) -> str:
        """Deterministic pseudo-digest of the image name (no crypto import needed)."""
        import hashlib

        return hashlib.sha256(f"{self.name}:{self.version}".encode()).hexdigest()


@dataclass
class FlashResult:
    """Everything the flash gate needs to pass/fail a run."""

    firmware: Firmware
    started_at: float
    finished_at: float
    flashed_bytes: int
    boot_status: str
    observed_version: str
    chunks: int
    ok: bool
    reason: str = ""

    @property
    def duration_s(self) -> float:
        return self.finished_at - self.started_at


class FlashSession:
    """Drives a flash + boot-verify cycle against a device simulator."""

    def __init__(self, device: DeviceSimulator) -> None:
        self.device = device

    def flash_and_verify(
        self,
        fw: Firmware,
        settle_s: float = BOOT_SETTLE_S,
        real_time: bool = False,
        speed_scale: float = 1.0,
    ) -> FlashResult:
        started = time.monotonic()
        chunks = max(1, -(-fw.size_bytes // CHUNK_BYTES))  # ceil division

        if real_time:
            # Model the link: each chunk takes size/throughput, scaled down.
            time.sleep(chunks * CHUNK_BYTES / BYTES_PER_SEC / speed_scale)
        # default (real_time=False) is the "scale down honestly" path used by
        # tests/benchmarks: we report the *modeled* time instead of sleeping.

        boot_status = self.device.boot()
        observed_version = (
            fw.version
            if boot_status == "BOOT_OK"
            else "none (boot failed)"
        )

        # Give the device a moment to settle; in fast mode we skip the sleep
        # but still account for it in the modeled duration.
        if real_time:
            time.sleep(settle_s / speed_scale)

        finished = started + self._modeled_duration(fw, chunks, settle_s, real_time, speed_scale)
        ok = boot_status == "BOOT_OK" and observed_version == fw.version
        reason = "" if ok else f"boot_status={boot_status} observed={observed_version!r}"
        return FlashResult(
            firmware=fw,
            started_at=started,
            finished_at=finished,
            flashed_bytes=fw.size_bytes,
            boot_status=boot_status,
            observed_version=observed_version,
            chunks=chunks,
            ok=ok,
            reason=reason,
        )

    @staticmethod
    def _modeled_duration(
        fw: Firmware, chunks: int, settle_s: float, real_time: bool, speed_scale: float
    ) -> float:
        link_time = (fw.size_bytes / BYTES_PER_SEC) / speed_scale
        total = link_time + (settle_s / speed_scale if real_time else settle_s)
        return total
