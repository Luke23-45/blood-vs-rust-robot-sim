#!/usr/bin/env python3
"""Benchmark harness: interleaved runs, CPU time, parity-checked.

Method (see METHODOLOGY.md for the reasoning):
- one warmup run per implementation, output checked against the expected line
- measured rounds alternate order (ABBA-style reversal) so slow drift in
  machine load does not systematically favour one implementation
- each run is pinned to one CPU when the OS allows it
- the reported time is CPU time from wait4 rusage, not wall time, so
  scheduler pauses and VM throttling do not count as work
- every run's stdout must match exactly, or the benchmark aborts
- the receipt JSON records environment, compiler versions, and every raw
  timing, so any number in the README traces back to this file
"""

import argparse
import datetime
import json
import os
import platform
import statistics
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (  # noqa: E402
    BIN_DIR,
    HEADLINE_ARMS,
    HEADLINE_OUTPUT,
    HEADLINE_STEPS,
    IMPLEMENTATIONS,
    LABELS,
)


def run_once(binary: Path, arms: int, steps: int) -> tuple[float, float, str]:
    """Run once; return (cpu_seconds, wall_seconds, stdout)."""
    out_path = Path("/tmp") / f"bench-out-{os.getpid()}.txt"
    start = time.perf_counter()
    pid = os.fork()
    if pid == 0:  # child
        try:
            os.sched_setaffinity(0, {0})
        except (AttributeError, OSError):
            pass
        fd = os.open(out_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644)
        os.dup2(fd, 1)
        os.execv(str(binary), [str(binary), str(arms), str(steps)])
    _, status, rusage = os.wait4(pid, 0)
    wall = time.perf_counter() - start
    if not os.WIFEXITED(status) or os.WEXITSTATUS(status) != 0:
        raise RuntimeError(f"{binary.name} exited with status {status}")
    cpu = rusage.ru_utime + rusage.ru_stime
    return cpu, wall, out_path.read_text().strip()


def tool_version(command: list[str]) -> str | None:
    try:
        out = subprocess.run(
            command, capture_output=True, text=True, timeout=30
        )
        line = (out.stdout or out.stderr).strip().splitlines()
        return line[0] if line else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def cpu_model() -> str | None:
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arms", type=int, default=HEADLINE_ARMS)
    parser.add_argument("--steps", type=int, default=HEADLINE_STEPS)
    parser.add_argument("--rounds", type=int, default=9)
    parser.add_argument("--out", type=Path, default=None,
                        help="receipt JSON path (default: print only)")
    parser.add_argument("--only", nargs="*", default=None,
                        help="subset of implementation names")
    args = parser.parse_args()

    names = args.only or list(IMPLEMENTATIONS)
    unknown = [n for n in names if n not in IMPLEMENTATIONS]
    if unknown:
        parser.error(f"unknown implementations: {unknown}")

    expected = HEADLINE_OUTPUT if (
        args.arms == HEADLINE_ARMS and args.steps == HEADLINE_STEPS
    ) else None

    cpu_times: dict[str, list[float]] = {n: [] for n in names}
    wall_times: dict[str, list[float]] = {n: [] for n in names}
    observed = None

    for name in names:  # warmup, also establishes the parity line
        _, _, out = run_once(BIN_DIR / IMPLEMENTATIONS[name],
                             args.arms, args.steps)
        if observed is None:
            observed = out
        if out != observed or (expected and out != expected):
            print(f"PARITY FAIL {name}: {out!r} != {observed!r}")
            return 1
        print(f"warmup {name}: {out}")

    for round_no in range(args.rounds):
        order = names if round_no % 2 == 0 else list(reversed(names))
        for name in order:
            cpu, wall, out = run_once(BIN_DIR / IMPLEMENTATIONS[name],
                                      args.arms, args.steps)
            if out != observed:
                print(f"PARITY FAIL {name}: {out!r} != {observed!r}")
                return 1
            cpu_times[name].append(cpu)
            wall_times[name].append(wall)
            print(f"round {round_no + 1} {name}: cpu {cpu:.3f}s")

    summary = {}
    print(f"\n| Implementation | CPU median | CPU min | vs Rust optimized |")
    print(f"|---|---:|---:|---:|")
    base = statistics.median(cpu_times.get("rust-optimized", [1.0]))
    for name in names:
        values = cpu_times[name]
        median = statistics.median(values)
        summary[name] = {
            "cpu_median_s": round(median, 4),
            "cpu_min_s": round(min(values), 4),
            "cpu_mean_s": round(statistics.mean(values), 4),
            "cpu_stdev_s": round(statistics.pstdev(values), 4),
            "wall_median_s": round(statistics.median(wall_times[name]), 4),
            "ratio_vs_rust_optimized": round(median / base, 3),
        }
        print(f"| {LABELS[name]} | {median:.3f}s | {min(values):.3f}s "
              f"| {median / base:.2f}x |")

    receipt = {
        "schema": 1,
        "date_utc": datetime.datetime.now(datetime.timezone.utc)
        .strftime("%Y-%m-%dT%H:%M:%SZ"),
        "workload": {
            "arms": args.arms,
            "steps": args.steps,
            "joints_per_arm": 6,
            "joint_steps": args.arms * args.steps * 6,
            "output": observed,
        },
        "protocol": {
            "rounds": args.rounds,
            "warmup_runs_per_implementation": 1,
            "order": "alternating reversal (ABBA-style)",
            "metric": "CPU time (wait4 rusage), median of rounds",
            "cpu_affinity": "pinned to CPU 0 where supported",
            "parity": "exact stdout match on every run",
        },
        "environment": {
            "os": platform.platform(),
            "cpu": cpu_model(),
            "python": platform.python_version(),
            "blood": tool_version(["blood", "--version"]),
            "rustc": tool_version(["rustc", "--version"]),
            "g++": tool_version(["g++", "--version"]),
        },
        "summary": summary,
        "raw_cpu_times_s": cpu_times,
        "raw_wall_times_s": wall_times,
    }
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(receipt, indent=2) + "\n")
        print(f"\nReceipt written to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
