# hitl-device-validation

A **hardware-in-the-loop (HITL) validation rig** for firmware, robot, and
device telemetry — implemented as a **simulated** device so the whole cycle
(flashing, boot verification, streaming, gating, benchmarking) runs offline
and deterministically on any machine with Python 3.9+.

The point of a HITL rig is to catch *integration* problems, not just unit
bugs: does the flashed firmware actually boot and report the right version?
Does the device stay up long enough to stream telemetry? Is packet loss on a
flaky link below the threshold a deployment would tolerate? This project
models that pipeline end to end, with **pass/fail gates a human in the loop
reviews**.

> **Status:** simulated rig, no real hardware. See [Honest limitations](#honest-limitations).
> It is a *test harness and reporting tool*, not a replacement for physical
> device validation.

## Design

```
                         +--------------------------------------------------+
                         |                HITL CLI  (hitl ...)              |
                         |  validate --device so101   benchmark --device ...|
                         +-----------+--------------------------------------+
                                     |
              fixture (device + firmware + thresholds + window)
                                     |
                                     v
        +-------------------+   +------------------+   +---------------------+
        |  DeviceSimulator  |   |  FlashSession    |   |  TelemetryStream    |
        |  (so101-class 6DOF|   |  flash + boot    |   |  ring buffer + loss |
        |   arm, serial link)|   |  verification    |   |  accounting        |
        +--------+----------+   +---------+--------+   +----------+----------+
                 |                        |                        |
        emit telemetry frames  flash_and_verify()   capture() / report()
                 |                  (BOOT_OK / FAIL,    (rx/expected, loss%)
                 |                   version match)
                 |                        |                        |
                 +------------------------+------------------------+
                                              |
                                              v
                              +-----------------------------------+
                              |      HITL gates (gates.py)        |
                              |  flash  ->  telemetry  ->  uptime |
                              +---------------+-----------------+
                                              |
                                              v
                              +-----------------------------------+
                              |  Benchmark (benchmark.py)          |
                              |  flash time, boot, loss, uptime,  |
                              |  gate verdicts, PASS/FAIL         |
                              +-----------------------------------+
```

Each gate inspects exactly one concern and returns a verdict plus evidence.
The overall run passes only when **all** gates pass; a failing gate is what a
human looks at, which is why this is called *HITL*.

### Design table

| Module                | Responsibility                                                            | Key API |
| --------------------- | ------------------------------------------------------------------------- | ------- |
| `device_sim.py`       | Simulates a 6-DOF arm over a serial link; emits JSON telemetry frames; accepts commands; supports fault injection (`boot_fail`, `drop_rate`) and reproducible seeding. | `DeviceSimulator`, `DeviceConfig` |
| `flash.py`            | Simulates a chunked DFU-style flash; verifies the device boots and reports the flashed version. Reports *modeled* link time (no sleep in fast mode). | `FlashSession.flash_and_verify`, `Firmware`, `FlashResult` |
| `telemetry.py`        | Captures frames into a bounded ring buffer; accounts for lost packets vs. expected; summarizes a window. | `TelemetryStream`, `TelemetryReport` |
| `gates.py`            | HITL pass/fail gates: `flash`, `telemetry`, `uptime`. Each has a threshold and a human-readable verdict line. | `evaluate()`, `GateThresholds`, `GateResult` |
| `benchmark.py`        | Drives one full cycle and reports flash time, boot success, packet loss, uptime, and gate verdicts. Renders as table or JSON. | `run_benchmark()`, `Benchmark` |
| `fixtures.py`         | Named presets (device + firmware + thresholds) the CLI and tests load. | `load("so101")`, `so101()`, `so100()`, `broken_firmware()`, `lossy_link()` |
| `cli.py`              | `hitl validate` / `hitl benchmark` subcommands; exit codes 0/1/2. | `main()` |

### Gate semantics

| Gate        | Passes when                                                     | Default threshold |
| ----------- | --------------------------------------------------------------- | ----------------- |
| `flash`     | device reports `BOOT_OK` **and** observed version == flashed ver | `boot OK + version match` |
| `telemetry` | measured packet loss is at or below the limit                   | `loss <= 5.0%`    |
| `uptime`    | device stayed booted for at least the minimum stable window     | `uptime >= 2.0s`  |

## Installation

```bash
# from a source checkout
pip install -e .            # installs the `hitl` console entry point
```

You can also run straight from the checkout without installing:

```bash
python hitl validate --device so101
```

## Run commands

```bash
# Full validation cycle for the standard 6-DOF arm fixture
hitl validate --device so101

# Just the benchmark report (table)
hitl benchmark --device so101

# Machine-readable JSON (for CI dashboards)
hitl benchmark --device so101 --json

# Failure-mode fixtures
hitl benchmark --device so101-lossy       # flaky link -> telemetry gate FAILs
hitl benchmark --device so101-bootfail    # bad boot  -> flash gate FAILs

# Other presets: so100 (smaller arm)
hitl benchmark --device so100
```

Exit codes: `0` all gates passed, `1` at least one gate failed,
`2` usage error (unknown fixture / missing flag).

## Test

```bash
python -m pytest            # 29 tests, all passing
python -m pytest -v
python -m pytest -q
```

## Benchmark (sanity runs)

The numbers below are **real output** captured by running the commands on
this machine (Python 3.12.10, Windows). They are **scaled down honestly**:
the default "fast" mode *models* the DFU link time and the telemetry window
length instead of actually sleeping for them, so a run that would take ~3 s
of wall-clock on real hardware completes in milliseconds. Add `--real-time`
to sleep for the true durations (slower, 1:1). The "wall time" row is the
actual measured duration of that run.

```
$ hitl validate --device so101
Benchmark: so101  (firmware so101-fw v0.9.3)
  --------------------------------------------
  flash time         0.460 s
  boot success       yes
  packets rx/exp     30/30
  packet loss        0.00 %
  uptime             3.00 s
  gates passed       3/3
  verdict            PASS
  wall time          0.00 s

  [PASS] flash (threshold boot OK + version match): so101-fw@0.9.3 flashed 524288 bytes in 0.460s; boot=BOOT_OK
  [PASS] telemetry (threshold loss <= 5.0%): 30/30 frames (loss 0.00%)
  [PASS] uptime (threshold uptime >= 2.0s): uptime 3.00s

overall: PASS (3/3 gates)
```

```
$ hitl benchmark --device so101-lossy
Benchmark: so101-lossy  (firmware so101-fw v0.9.3)
  --------------------------------------------
  flash time         0.460 s
  boot success       yes
  packets rx/exp     25/30
  packet loss        16.67 %
  uptime             3.00 s
  gates passed       2/3
  verdict            FAIL
  wall time          0.00 s
```

```
$ hitl benchmark --device so101-bootfail
Benchmark: so101-bootfail  (firmware so101-fw v0.9.3)
  --------------------------------------------
  flash time         0.460 s
  boot success       no
  packets rx/exp     0/30
  packet loss        100.00 %
  uptime             -1.00 s
  gates passed       0/3
  verdict            FAIL
  wall time          0.00 s
```

```
$ hitl benchmark --device so101 --json
{
  "boot_success": true,
  "device_name": "so101",
  "firmware": "so101-fw",
  "flash_s": 0.46,
  "gates_passed": 3,
  "gates_total": 3,
  "packet_loss_pct": 0.0,
  "packets_expected": 30,
  "packets_received": 30,
  "passed": true,
  "uptime_s": 3.0,
  "version": "0.9.3",
  "wall_s": 0.0
}
```

Reading the numbers:

- **flash time** — the *modeled* DFU link time for a 512 KB image
  (524288 bytes / 2.5 MB/s ≈ 0.21 s link + 0.25 s settle = 0.46 s). This is
  a physical-link estimate, not a measured transfer.
- **packets / packet loss** — for a clean link the expected frame count
  (`int(duration * hz)`) equals frames received, so loss is 0.00%. The
  `so101-lossy` fixture drops 20% of frames deterministically (seeded RNG),
  landing at 16.67% over this window — over the 5% threshold, so the
  telemetry gate fails.
- **uptime** — the modeled window length (3.0 s). A failed boot reports
  `-1.00 s` (not booted).
- **wall time** — real elapsed time of the fast-mode run. It is ~0 s by
  design; use `--real-time` to get a 1:1 wall-clock duration.

## Honest limitations

- **No real hardware.** The "device" is a Python object. Flash time,
  telemetry, and loss are *modeled*, not measured. Nothing here validates
  that a physical arm actually boots or streams.
- **Simulated throughput.** The 2.5 MB/s DFU figure and the joint/temperature
  noise are hardcoded constants chosen to be plausible, not calibrated
  against a real board.
- **Fast mode scales down by design.** In the default mode, flash/settle
  sleeps and the telemetry window are *modeled* rather than waited on, so
  "wall time" in the README numbers is not representative of a real run.
  `--real-time` removes that scaling (it actually sleeps ~3 s for the window).
- **Determinism is by construction.** The lossy-link fixture is seeded so the
  16.67% figure is reproducible run-to-run; an unseeded link would vary.
- **Scope of gates.** Three gates (flash, telemetry, uptime) cover the
  firmware/telemetry concerns named for this rig. It does **not** exercise
  the robot control loop, joint motion commands, or gripper behavior —
  `DeviceSimulator.command()` accepts a control command but no motion-planning
  or joint-tracking gate exists yet.
- **Single process.** Telemetry is an in-process ring buffer, not a real
  serial/USB capture, so there is no genuine packet-loss timing or link
  contention to observe.

## Project layout

```
hitl_device_validation/
├── __init__.py
├── device_sim.py      # DeviceSimulator, DeviceConfig
├── flash.py           # FlashSession, Firmware, FlashResult
├── telemetry.py       # TelemetryStream, TelemetryReport
├── gates.py           # evaluate, GateThresholds, GateResult, HITLReport
├── benchmark.py       # run_benchmark, Benchmark
├── fixtures.py        # load(), so101(), so100(), broken_firmware(), lossy_link()
└── cli.py             # main()  ->  `hitl`
tests/
├── test_device_sim.py
├── test_flash.py
├── test_telemetry.py
├── test_gates.py
├── test_fixtures.py   # includes benchmark-report tests
└── test_cli.py
hitl                   # runnable launcher (no install required)
conftest.py            # makes the package importable from a bare checkout
pyproject.toml
LICENSE                 # MIT
```

## License

MIT — see [LICENSE](LICENSE).
