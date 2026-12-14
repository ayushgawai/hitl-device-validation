"""Command line interface: `hitl validate` and `hitl benchmark`.

The CLI is intentionally thin: it loads a fixture, drives the same
functions the tests and benchmark use, and prints a human-readable report.
Exit code 0 = all gates passed, 1 = at least one gate failed, 2 = usage
error (unknown fixture).
"""

from __future__ import annotations

import argparse
import sys

from .benchmark import run_benchmark
from .fixtures import KNOWN, load


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="hitl",
        description="HITL hardware-in-the-loop validation rig (simulated).",
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    v = sub.add_parser("validate", help="run the HITL validation cycle")
    v.add_argument(
        "--device",
        required=True,
        help=f"device fixture name (one of: {', '.join(sorted(KNOWN))})",
    )
    v.add_argument("--real-time", action="store_true",
                   help="sleep for the real flash time (slower, 1:1)")
    v.add_argument("--json", action="store_true",
                   help="emit the benchmark as JSON instead of a table")
    v.set_defaults(func=cmd_validate)

    b = sub.add_parser("benchmark", help="run the benchmark report")
    b.add_argument("--device",
                   required=True,
                   help=f"device fixture name (one of: {', '.join(sorted(KNOWN))})")
    b.add_argument("--real-time", action="store_true",
                   help="sleep for the real flash time (slower, 1:1)")
    b.add_argument("--json", action="store_true", help="emit JSON")
    b.set_defaults(func=cmd_benchmark)

    return p


def cmd_validate(args) -> int:
    try:
        fixture = load(args.device)
    except KeyError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2

    bench = run_benchmark(fixture, real_time=args.real_time)
    if args.json:
        print(bench.to_json())
    else:
        print(bench.table())
        print()
        for line in bench.gate_lines:
            print("  " + line)
        print()
        print(f"overall: {'PASS' if bench.passed else 'FAIL'} "
              f"({bench.gates_passed}/{bench.gates_total} gates)")
    return 0 if bench.passed else 1


def cmd_benchmark(args) -> int:
    try:
        fixture = load(args.device)
    except KeyError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2

    bench = run_benchmark(fixture, real_time=args.real_time)
    if args.json:
        print(bench.to_json())
    else:
        print(bench.table())
    return 0 if bench.passed else 1


def main(argv=None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
