#!/usr/bin/env python3
"""Benchmark harness: interleaved runs, CPU time, parity-checked.

Suites: robot (the simulation), trig (trig throughput), chain
(dependent-chain trig latency), control (trig-free simulation). Method, see METHODOLOGY.md:
- one warmup run per implementation, output checked for parity
- measured rounds rotate the implementation order (Latin-square style)
  so position in the round is balanced across implementations
- each run is pinned to one CPU from the allowed affinity set, and the
  chosen CPU is recorded in the receipt
- reported time is CPU time from wait4 rusage, not wall time
- every run's stdout must match the warmup line for that implementation,
  and every suite must agree across implementations exactly
- the receipt records environment, provenance (git commit and dirty
  flag, binary hashes, stripped sizes, actual build flags from the
  Makefile via environment, dynamic trig imports), raw timings, and
  bootstrap confidence intervals, so README numbers trace to this file

Linux only: uses os.fork, wait4, and sched_setaffinity.
"""

import argparse
import datetime
import hashlib
import json
import os
import platform
import random
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (  # noqa: E402
    BIN_DIR,
    HEADLINE_ARMS,
    HEADLINE_OUTPUT,
    HEADLINE_STEPS,
    LABELS,
    ROOT,
    SUITES,
    TRIG_ITERATIONS,
)

RUN_TIMEOUT_S = 120


def chosen_cpu() -> int | None:
    try:
        allowed = sorted(os.sched_getaffinity(0))
        # Prefer a non-zero CPU: CPU 0 often carries interrupt load.
        return allowed[-1] if allowed else None
    except (AttributeError, OSError):
        return None


def run_once(binary: Path, argv: list[str],
             cpu: int | None) -> tuple[float, float, str]:
    """Run once; return (cpu_seconds, wall_seconds, stdout)."""
    tmp = tempfile.NamedTemporaryFile(delete=False)
    out_path = Path(tmp.name)
    tmp.close()
    start = time.perf_counter()
    pid = os.fork()
    if pid == 0:  # child
        try:
            if cpu is not None:
                os.sched_setaffinity(0, {cpu})
            fd = os.open(out_path, os.O_WRONLY | os.O_TRUNC)
            os.dup2(fd, 1)
            os.execv(str(binary), [str(binary), *argv])
        except OSError:
            os._exit(127)
    deadline = start + RUN_TIMEOUT_S
    while True:
        done, status, rusage = os.wait4(pid, os.WNOHANG)
        if done:
            break
        if time.perf_counter() > deadline:
            os.kill(pid, 9)
            os.wait4(pid, 0)
            out_path.unlink(missing_ok=True)
            raise RuntimeError(f"{binary.name} timed out after "
                               f"{RUN_TIMEOUT_S}s")
        time.sleep(0.005)
    wall = time.perf_counter() - start
    if not os.WIFEXITED(status) or os.WEXITSTATUS(status) != 0:
        out_path.unlink(missing_ok=True)
        raise RuntimeError(f"{binary.name} exited with status {status}")
    cpu_time = rusage.ru_utime + rusage.ru_stime
    output = out_path.read_text().strip()
    out_path.unlink(missing_ok=True)
    return cpu_time, wall, output


def tool_version(command: list[str]) -> str | None:
    try:
        out = subprocess.run(command, capture_output=True, text=True,
                             timeout=30, cwd=ROOT)
        if out.returncode != 0:
            return None
        line = (out.stdout or out.stderr).strip().splitlines()
        return line[0] if line else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def stripped_size(binary: Path) -> int | None:
    """Size after strip, measured on a temp copy; None if strip fails."""
    path = None
    try:
        with tempfile.NamedTemporaryFile(delete=False) as tmp:
            tmp.write(binary.read_bytes())
            path = Path(tmp.name)
        subprocess.run(["strip", str(path)], check=True,
                       capture_output=True, timeout=30)
        return path.stat().st_size
    except (OSError, subprocess.SubprocessError):
        return None
    finally:
        if path is not None:
            path.unlink(missing_ok=True)


def trig_imports(binary: Path) -> list[str] | None:
    """Dynamic symbols for trig functions, so libm claims are checkable."""
    try:
        out = subprocess.run(["nm", "-D", str(binary)], capture_output=True,
                             text=True, timeout=30)
        found = []
        for line in out.stdout.splitlines():
            for symbol in ("sincos", "sin", "cos"):
                if line.strip().endswith(f" {symbol}") or \
                        f" {symbol}@" in line:
                    found.append(symbol)
        return sorted(set(found))
    except (OSError, subprocess.TimeoutExpired):
        return None  # unknown, distinct from "no trig imports"


def cpu_model() -> str | None:
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or None


def distro() -> str | None:
    try:
        for line in Path("/etc/os-release").read_text().splitlines():
            if line.startswith("PRETTY_NAME="):
                return line.split("=", 1)[1].strip().strip('"')
    except OSError:
        pass
    return None


def bootstrap_median_ci(values: list[float],
                        seed: int = 20261225) -> list[float]:
    """Deterministic bootstrap 95% CI for the median."""
    rng = random.Random(seed)
    medians = []
    for _ in range(2000):
        sample = [rng.choice(values) for _ in values]
        medians.append(statistics.median(sample))
    medians.sort()
    return [round(medians[int(0.025 * len(medians))], 4),
            round(medians[int(0.975 * len(medians))], 4)]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", choices=sorted(SUITES), default="robot")
    parser.add_argument("--arms", type=int, default=HEADLINE_ARMS)
    parser.add_argument("--steps", type=int, default=HEADLINE_STEPS)
    parser.add_argument("--iterations", type=int, default=TRIG_ITERATIONS)
    parser.add_argument("--rounds", type=int, default=10)
    parser.add_argument("--out", type=Path, default=None,
                        help="receipt JSON path (default: print only)")
    parser.add_argument("--aa", action="store_true",
                        help="A/A noise control: time the base binary "
                             "against itself under two labels")
    parser.add_argument("--only", nargs="+", default=None,
                        help="subset of implementation names")
    args = parser.parse_args()

    implementations = dict(SUITES[args.suite])
    if args.aa:
        base_key = "rust-optimized" if args.suite == "robot" else "rust"
        implementations = {base_key: implementations[base_key],
                           base_key + "-aa": implementations[base_key]}
    if args.arms <= 0 or args.steps <= 0 or args.iterations <= 0:
        parser.error("workload sizes must be positive")
    if args.rounds < 2:
        parser.error("--rounds must be at least 2")
    names = args.only or list(implementations)
    if len(set(names)) != len(names):
        parser.error("--only contains duplicates")
    unknown = [n for n in names if n not in implementations]
    if unknown:
        parser.error(f"unknown implementations for {args.suite}: {unknown}")
    for name in names:
        if not (BIN_DIR / implementations[name]).exists():
            parser.error(f"missing binary for {name}; run: make build")

    if args.suite in ("trig", "chain"):
        argv = [str(args.iterations)]
        expected = None
        base_name = "rust"
    else:
        argv = [str(args.arms), str(args.steps)]
        expected = HEADLINE_OUTPUT if (
            args.suite == "robot" and args.arms == HEADLINE_ARMS
            and args.steps == HEADLINE_STEPS) else None
        base_name = "rust-optimized" if args.suite == "robot" else "rust"

    cpu = chosen_cpu()
    load_before = [round(x, 2) for x in os.getloadavg()]
    cpu_times: dict[str, list[float]] = {n: [] for n in names}
    wall_times: dict[str, list[float]] = {n: [] for n in names}
    outputs: dict[str, str] = {}

    for name in names:  # warmup, establishes each parity line
        _, _, out = run_once(BIN_DIR / implementations[name], argv, cpu)
        outputs[name] = out
        print(f"warmup {name}: {out}")
    if True:  # every suite must agree across implementations
        distinct = set(outputs.values())
        if len(distinct) != 1:
            print(f"PARITY FAIL across implementations: {outputs}")
            return 1
        if expected and distinct.pop() != expected:
            print(f"PARITY FAIL vs expected headline: {outputs}")
            return 1

    for round_no in range(args.rounds):
        shift = round_no % len(names)
        order = names[shift:] + names[:shift]
        if round_no % 2 == 1:
            order = list(reversed(order))
        for name in order:
            cpu_time, wall, out = run_once(
                BIN_DIR / implementations[name], argv, cpu)
            if out != outputs[name]:
                print(f"PARITY FAIL {name}: {out!r} != {outputs[name]!r}")
                return 1
            cpu_times[name].append(cpu_time)
            wall_times[name].append(wall)
            print(f"round {round_no + 1} {name}: cpu {cpu_time:.3f}s")

    base = (statistics.median(cpu_times[base_name])
            if base_name in cpu_times else None)
    summary = {}
    print(f"\n| Implementation | CPU median | 95% CI | vs {LABELS[base_name]} |")
    print("|---|---:|---|---:|")
    for name in names:
        values = cpu_times[name]
        median = statistics.median(values)
        ci = bootstrap_median_ci(values)
        paired = None
        if base_name in cpu_times and name != base_name:
            ratios = [a / b for a, b in
                      zip(cpu_times[name], cpu_times[base_name])]
            paired = {
                "median_ratio": round(statistics.median(ratios), 3),
                "ci95": bootstrap_median_ci(ratios),
            }
        summary[name] = {
            "cpu_median_s": round(median, 4),
            "cpu_median_ci95_s": ci,
            "cpu_min_s": round(min(values), 4),
            "cpu_mean_s": round(statistics.mean(values), 4),
            "cpu_stdev_s": round(statistics.stdev(values), 4),
            "wall_median_s": round(statistics.median(wall_times[name]), 4),
            "ratio_vs_base": round(median / base, 3) if base else None,
            "paired_vs_base": paired,
            "output": outputs[name],
        }
        ratio = f"{median / base:.2f}x" if base else "n/a"
        print(f"| {LABELS[name]} | {median:.3f}s | "
              f"{ci[0]:.3f}-{ci[1]:.3f} | {ratio} |")

    dirty = tool_version(["git", "status", "--porcelain",
                          "--untracked-files=no"])
    receipt = {
        "schema": 2,
        "suite": args.suite,
        "date_utc": datetime.datetime.now(datetime.timezone.utc)
        .strftime("%Y-%m-%dT%H:%M:%SZ"),
        "workload": {
            "arms": args.arms if args.suite in ("robot", "control") else None,
            "steps": args.steps if args.suite in ("robot", "control") else None,
            "iterations": args.iterations if args.suite in ("trig", "chain") else None,
            "outputs": outputs,
        },
        "protocol": {
            "rounds": args.rounds,
            "warmup_runs_per_implementation": 1,
            "order": "rotating order with alternating reversal",
            "metric": "CPU time (wait4 rusage), median of rounds, "
                      "bootstrap 95% CI (seed 20261225)",
            "cpu_affinity": cpu,
            "parity": "stdout match per implementation on every run; "
                      "identical across implementations",
            "load_average_before": load_before,
            "load_average_after": [round(x, 2) for x in os.getloadavg()],
        },
        "environment": {
            "os": platform.platform(),
            "distro": distro(),
            "cpu": cpu_model(),
            "python": platform.python_version(),
            "blood": tool_version(["blood", "--version"]),
            "rustc": tool_version(["rustc", "--version"]),
            "g++": tool_version(["g++", "--version"]),
            "clang": tool_version(["clang", "--version"]),
            "glibc": tool_version(["ldd", "--version"]),
        },
        "provenance": {
            "git_commit": tool_version(["git", "rev-parse", "HEAD"]),
            "git_dirty": (bool(dirty) if dirty is not None else None),
            "binary_sha256": {
                name: hashlib.sha256(
                    (BIN_DIR / implementations[name]).read_bytes()
                ).hexdigest() for name in names
            },
            "stripped_binary_bytes": {
                name: stripped_size(BIN_DIR / implementations[name])
                for name in names
            },
            "dynamic_trig_imports": {
                name: trig_imports(BIN_DIR / implementations[name])
                for name in names
            },
            "build_flags": {
                "blood": os.environ.get(
                    "BLOOD_FLAGS",
                    "BLOOD_CPU=native blood build --release --opt 3"),
                "rust": os.environ.get("RUSTFLAGS_USED", "unknown"),
                "cpp": os.environ.get("CXXFLAGS_USED", "unknown"),
            },
        },
        "summary": summary,
        "raw_cpu_times_s": {k: [round(v, 6) for v in vals]
                            for k, vals in cpu_times.items()},
        "raw_wall_times_s": {k: [round(v, 6) for v in vals]
                             for k, vals in wall_times.items()},
    }
    if receipt["provenance"]["git_dirty"]:
        print("\nWARNING: working tree is dirty; receipt commit does not "
              "describe the timed source exactly.")
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(receipt, indent=2) + "\n")
        print(f"\nReceipt written to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
