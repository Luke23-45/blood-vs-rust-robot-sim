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
from common import BIN_DIR  # noqa: E402

SIZES = [(1, 1), (32, 10000), (128, 10000), (512, 10000)]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    if args.rounds < 1:
        parser.error("--rounds must be at least 1")
    cpu = chosen_cpu()
    rows = []
    print("| Arms | Steps | Blood median | Rust median | Ratio |")
    print("|---:|---:|---:|---:|---:|")
    for arms, steps in SIZES:
        times = {"blood-optimized": [], "rust-optimized": []}
        outputs = set()
        for name in times:  # warmup + parity
            _, _, out = run_once(BIN_DIR / f"robot-{name}",
                                 [str(arms), str(steps)], cpu)
            outputs.add(out)
        if len(outputs) != 1:
            print(f"PARITY FAIL at {arms}x{steps}: {outputs}")
            return 1
        for round_no in range(args.rounds):  # interleaved, alternating
            order = list(times)
            if round_no % 2 == 1:
                order.reverse()
            for name in order:
                elapsed, _, out = run_once(
                    BIN_DIR / f"robot-{name}", [str(arms), str(steps)], cpu)
                if out not in outputs:
                    print(f"PARITY FAIL {name}: {out!r}")
                    return 1
                times[name].append(elapsed)
        medians = {n: statistics.median(v) for n, v in times.items()}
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
        "order": "interleaved with alternating reversal",
        "parity": "identical stdout across implementations, every run",
        "rows": rows,
    }
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(receipt, indent=2) + "\n")
        print(f"\nReceipt written to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
