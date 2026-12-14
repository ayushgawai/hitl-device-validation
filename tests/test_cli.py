"""Tests for the command-line interface."""

import json

import pytest

from hitl_device_validation.cli import main


def test_validate_passes_on_so101(capsys):
    rc = main(["validate", "--device", "so101"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "PASS" in out
    assert "[PASS]" in out
    assert "FAIL" not in out


def test_validate_fails_on_bootfail(capsys):
    rc = main(["validate", "--device", "so101-bootfail"])
    out = capsys.readouterr().out
    assert rc == 1
    assert "FAIL" in out


def test_validate_unknown_device_is_usage_error(capsys):
    rc = main(["validate", "--device", "does-not-exist"])
    err = capsys.readouterr().err
    assert rc == 2
    assert "unknown device fixture" in err


def test_benchmark_json(capsys):
    rc = main(["benchmark", "--device", "so101", "--json"])
    out = capsys.readouterr().out
    assert rc == 0
    data = json.loads(out)
    assert data["device_name"] == "so101"
    for key in ("flash_s", "boot_success", "packets_received", "packets_expected",
                "packet_loss_pct", "uptime_s", "gates_passed", "gates_total",
                "passed", "wall_s"):
        assert key in data
    assert data["passed"] is True


def test_missing_device_flag_is_usage_error(capsys):
    with pytest.raises(SystemExit) as excinfo:
        main(["validate"])
    assert excinfo.value.code == 2
    capsys.readouterr()  # argparse printed usage to stderr; swallow it
