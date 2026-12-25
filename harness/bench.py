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
import hashlib
import datetime
import json
import os
import platform
import statistics
import subprocess
import tempfile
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
    tmp = tempfile.NamedTemporaryFile(delete=False)
    out_path = Path(tmp.name)
    tmp.close()
    start = time.perf_counter()
    pid = os.fork()
    if pid == 0:  # child
        try:
            os.sched_setaffinity(0, {0})
        except (AttributeError, OSError):
            pass
        try:
            fd = os.open(out_path, os.O_WRONLY | os.O_TRUNC)
            os.dup2(fd, 1)
            os.execv(str(binary), [str(binary), str(arms), str(steps)])
        except OSError:
            os._exit(127)
    _, status, rusage = os.wait4(pid, 0)
    wall = time.perf_counter() - start
    if not os.WIFEXITED(status) or os.WEXITSTATUS(status) != 0:
        raise RuntimeError(f"{binary.name} exited with status {status}")
    cpu = rusage.ru_utime + rusage.ru_stime
    output = out_path.read_text().strip()
    out_path.unlink(missing_ok=True)
    return cpu, wall, output


def tool_version(command: list[str]) -> str | None:
    try:
        out = subprocess.run(
            command, capture_output=True, text=True, timeout=30
        )
        line = (out.stdout or out.stderr).strip().splitlines()
        return line[0] if line else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def stripped_size(binary: Path) -> int | None:
    """Size after strip, measured on a temp copy; None if strip fails."""
    try:
        with tempfile.NamedTemporaryFile(delete=False) as tmp:
            tmp.write(binary.read_bytes())
            path = Path(tmp.name)
        subprocess.run(["strip", str(path)], check=True,
                       capture_output=True, timeout=30)
        size = path.stat().st_size
        path.unlink(missing_ok=True)
        return size
    except (OSError, subprocess.SubprocessError):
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
    parser.add_argument("--rounds", type=int, default=10)
    parser.add_argument("--out", type=Path, default=None,
                        help="receipt JSON path (default: print only)")
    parser.add_argument("--only", nargs="*", default=None,
                        help="subset of implementation names")
    args = parser.parse_args()

    if args.arms <= 0 or args.steps <= 0:
        parser.error("--arms and --steps must be positive")
    if args.rounds < 2 or args.rounds % 2 != 0:
        parser.error("--rounds must be an even number >= 2 "
                     "(even count balances the ABBA order reversal)")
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
    print("\n| Implementation | CPU median | CPU min | vs Rust optimized |")
    print("|---|---:|---:|---:|")
    base = (statistics.median(cpu_times["rust-optimized"])
            if "rust-optimized" in cpu_times else None)
    for name in names:
        values = cpu_times[name]
        median = statistics.median(values)
        summary[name] = {
            "cpu_median_s": round(median, 4),
            "cpu_min_s": round(min(values), 4),
            "cpu_mean_s": round(statistics.mean(values), 4),
            "cpu_stdev_s": round(statistics.stdev(values), 4),
            "wall_median_s": round(statistics.median(wall_times[name]), 4),
            "ratio_vs_rust_optimized": (round(median / base, 3)
                                        if base else None),
        }
        ratio = f"{median / base:.2f}x" if base else "n/a"
        print(f"| {LABELS[name]} | {median:.3f}s | {min(values):.3f}s "
              f"| {ratio} |")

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
            "clang": tool_version(["clang", "--version"]),
            "glibc": tool_version(["ldd", "--version"]),
            "load_average": [round(x, 2) for x in os.getloadavg()],
        },
        "provenance": {
            "git_commit": tool_version(["git", "rev-parse", "HEAD"]),
            "binary_sha256": {
                name: hashlib.sha256(
                    (BIN_DIR / IMPLEMENTATIONS[name]).read_bytes()
                ).hexdigest()
                for name in names
            },
            "stripped_binary_bytes": {
                name: stripped_size(BIN_DIR / IMPLEMENTATIONS[name])
                for name in names
            },
            "build_flags": {
                "blood": "BLOOD_CPU=native blood build --release --opt 3",
                "rust": "rustc -C opt-level=3 -C overflow-checks=yes "
                        "-C target-cpu=native",
                "cpp": "g++ -O3 -march=native -std=c++17 -Wall -Wextra",
            },
        },
        "summary": summary,
        "raw_cpu_times_s": {k: [round(v, 6) for v in vals]
                            for k, vals in cpu_times.items()},
        "raw_wall_times_s": {k: [round(v, 6) for v in vals]
                             for k, vals in wall_times.items()},
    }
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(receipt, indent=2) + "\n")
        print(f"\nReceipt written to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
