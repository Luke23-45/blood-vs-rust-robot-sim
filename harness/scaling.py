#!/usr/bin/env python3
"""Scaling sweep: does the Blood/Rust ratio hold at other workload sizes?

Times Blood optimized and Rust optimized at several arm counts (10,000
steps each), plus a 1x1 startup baseline, using the same CPU-time,
affinity-pinned runner as bench.py. Writes a JSON receipt.
"""

import argparse
import datetime
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bench import chosen_cpu, run_once  # noqa: E402
from common import BIN_DIR, ROOT  # noqa: E402

SIZES = [(1, 1), (32, 10000), (128, 10000), (512, 10000)]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()

    cpu = chosen_cpu()
    rows = []
    print("| Arms | Steps | Blood median | Rust median | Ratio |")
    print("|---:|---:|---:|---:|---:|")
    for arms, steps in SIZES:
        medians = {}
        for name in ("blood-optimized", "rust-optimized"):
            binary = BIN_DIR / f"robot-{name}"
            run_once(binary, [str(arms), str(steps)], cpu)  # warmup
            times = [run_once(binary, [str(arms), str(steps)], cpu)[0]
                     for _ in range(args.rounds)]
            medians[name] = statistics.median(times)
        ratio = medians["blood-optimized"] / medians["rust-optimized"]
        rows.append({"arms": arms, "steps": steps,
                     "blood_median_s": round(medians["blood-optimized"], 4),
                     "rust_median_s": round(medians["rust-optimized"], 4),
                     "ratio": round(ratio, 3)})
        print(f"| {arms} | {steps} | {medians['blood-optimized']:.3f}s "
              f"| {medians['rust-optimized']:.3f}s | {ratio:.2f}x |")
    receipt = {
        "schema": 1,
        "suite": "scaling",
        "date_utc": datetime.datetime.now(datetime.timezone.utc)
        .strftime("%Y-%m-%dT%H:%M:%SZ"),
        "rounds": args.rounds,
        "metric": "CPU time (wait4 rusage), median of rounds",
        "cpu_affinity": cpu,
        "rows": rows,
    }
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(receipt, indent=2) + "\n")
        print(f"\nReceipt written to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
