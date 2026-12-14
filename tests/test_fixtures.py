"""Tests for fixtures and the benchmark report."""

import pytest

from hitl_device_validation.benchmark import run_benchmark
from hitl_device_validation.fixtures import KNOWN, load, so101


def test_known_fixtures_are_loadable():
    for name in KNOWN:
        fx = load(name)
        assert fx.name == name
        assert fx.device.name
        assert fx.firmware.version
        assert fx.thresholds.validate() is None


def test_unknown_fixture_raises_helpful_error():
    with pytest.raises(KeyError, match="unknown device fixture"):
        load("nope")


def test_benchmark_passes_on_clean_so101():
    bench = run_benchmark(so101())
    assert bench.passed
    assert bench.boot_success
    assert bench.flash_s > 0
    assert bench.packet_loss_pct == 0.0
    assert bench.gates_passed == bench.gates_total


def test_benchmark_fails_on_bootfail_fixture():
    bench = run_benchmark(load("so101-bootfail"))
    assert not bench.passed
    assert not bench.boot_success


def test_benchmark_fails_on_lossy_link():
    bench = run_benchmark(load("so101-lossy"))
    assert not bench.passed
    assert bench.packet_loss_pct > 5.0
    # The flash gate itself should still pass — the failure is the telemetry gate.
    assert bench.boot_success
