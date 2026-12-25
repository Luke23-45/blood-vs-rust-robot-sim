#!/usr/bin/env python3
"""Regenerate the results chart from a bench receipt.

No numbers are hardcoded here: every bar and label comes from the receipt
JSON written by harness/bench.py. Requires matplotlib.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import LABELS  # noqa: E402

COLORS = {
    "blood-naive": "#c0392b",
    "rust-naive": "#7f8c8d",
    "blood-optimized": "#e74c3c",
    "rust-optimized": "#95a5a6",
    "cpp": "#34495e",
}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("--out", type=Path, default=Path("results/chart.png"))
    args = parser.parse_args()

    receipt = json.loads(args.receipt.read_text())
    summary = receipt["summary"]
    names = [n for n in LABELS if n in summary]
    values = [summary[n]["cpu_median_s"] for n in names]
    workload = receipt["workload"]

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(10, 5.6), dpi=200)
    fig.patch.set_facecolor("#0d1117")
    ax.set_facecolor("#0d1117")
    errors = [summary[n]["cpu_stdev_s"] for n in names]
    bars = ax.bar(
        [LABELS[n].replace(" ", "\n", 1) for n in names],
        values,
        yerr=errors,
        capsize=4,
        error_kw={"ecolor": "#cccccc", "elinewidth": 1.2},
        color=[COLORS[n] for n in names],
        width=0.62,
    )
    for bar, value in zip(bars, values):
        ax.text(bar.get_x() + bar.get_width() / 2, value + 0.02,
                f"{value:.3f}s", ha="center", color="white",
                fontsize=13, weight="bold")
    ax.set_ylim(0, max(values) * 1.2)
    ax.set_ylabel("CPU time, median of rounds (s), error bars = stdev",
                  color="white")
    ax.set_title(
        "6-joint robot arm simulation: Blood vs Rust vs C++\n"
        f"{workload['arms']} arms x {workload['steps']:,} steps, "
        "identical checksum\n"
        f"{receipt['date_utc'][:10]}, {receipt['environment']['blood']}, "
        f"median of {receipt['protocol']['rounds']} rounds",
        color="white", fontsize=15, weight="bold", pad=16,
    )
    ax.tick_params(colors="white", labelsize=12)
    for spine in ax.spines.values():
        spine.set_color("#444444")
    ax.yaxis.grid(True, color="#333333", linewidth=0.6)
    ax.set_axisbelow(True)
    fig.tight_layout()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(args.out, facecolor=fig.get_facecolor())
    print(f"Chart written to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
