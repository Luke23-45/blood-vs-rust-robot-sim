#!/usr/bin/env python3
"""Regenerate the benchmark chart from a bench receipt.

No numbers are hardcoded: bars, labels, ratios, and provenance all come
from the receipt JSON written by harness/bench.py. Requires matplotlib
(see requirements.txt).
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import LABELS, ROOT  # noqa: E402

# One colour per language; naive is translucent, optimized is solid.
COLORS = {
    "blood-naive": ("#e74c3c", 0.45),
    "blood-optimized": ("#e74c3c", 1.0),
    "rust-naive": ("#f39c12", 0.45),
    "rust-optimized": ("#f39c12", 1.0),
    "cpp-naive": ("#5dade2", 0.45),
    "cpp-optimized": ("#5dade2", 1.0),
}
ORDER = ["blood-naive", "rust-naive", "cpp-naive",
         "blood-optimized", "rust-optimized", "cpp-optimized"]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("--out", type=Path,
                        default=ROOT / "assets" / "benchmark-chart.png")
    args = parser.parse_args()

    receipt = json.loads(args.receipt.read_text())
    summary = receipt.get("summary") or {}
    names = [n for n in ORDER if n in summary]
    if not names:
        print("error: receipt has no known implementations", file=sys.stderr)
        return 1
    values = [summary[n]["cpu_median_s"] for n in names]
    errors = [summary[n].get("cpu_stdev_s", 0.0) for n in names]
    workload = receipt.get("workload", {})
    blood = (receipt.get("environment", {}).get("blood") or "Blood")
    blood_short = " ".join(blood.split()[:2])  # "blood 0.0.23"
    date = str(receipt.get("date_utc", ""))[:10]
    rounds = receipt.get("protocol", {}).get("rounds", "?")

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch

    fig, ax = plt.subplots(figsize=(10, 5.625), dpi=200)
    fig.patch.set_facecolor("#0d1117")
    ax.set_facecolor("#0d1117")
    positions = list(range(len(names)))
    # Visual gap between naive and optimized groups, when both exist.
    if "blood-optimized" in names and "blood-naive" in names:
        split = names.index("blood-optimized")
        positions = [p + (0.6 if i >= split else 0)
                     for i, p in enumerate(positions)]
    for pos, name, value, err in zip(positions, names, values, errors):
        color, alpha = COLORS[name]
        ax.bar(pos, value, yerr=err, capsize=5, width=0.66,
               color=color, alpha=alpha,
               error_kw={"ecolor": "#e6edf3", "elinewidth": 1.4})
        ax.text(pos, value + err + 0.025, f"{value:.2f}s", ha="center",
                color="white", fontsize=13, weight="bold")
    # Like-for-like ratio labels above the Blood bars.
    for blood_name, rust_name in [("blood-naive", "rust-naive"),
                                  ("blood-optimized", "rust-optimized")]:
        if blood_name in summary and rust_name in summary:
            ratio = (summary[blood_name]["cpu_median_s"]
                     / summary[rust_name]["cpu_median_s"])
            pos = positions[names.index(blood_name)]
            top = summary[blood_name]["cpu_median_s"] \
                + summary[blood_name].get("cpu_stdev_s", 0.0)
            ax.text(pos, top + 0.085, f"{ratio:.2f}x Rust", ha="center",
                    color="#e74c3c", fontsize=12, weight="bold")
    ax.set_xticks(positions)
    ax.set_xticklabels([LABELS[n].replace(" ", "\n", 1) for n in names],
                       color="white", fontsize=12)
    ax.set_ylim(0, max(values) * 1.28)
    ax.set_yticks([])
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.yaxis.grid(True, color="#30363d", linewidth=0.6)
    ax.set_axisbelow(True)
    ax.set_title("Blood vs Rust: 6-joint robot arm simulation",
                 color="white", fontsize=17, weight="bold", pad=34,
                 loc="left")
    fig.text(0.07, 0.885,
             f"{workload.get('arms')} arms x "
             f"{workload.get('steps', 0):,} steps, "
             f"{'identical checksum' if len({summary[n].get('output') for n in names}) == 1 else 'see receipt outputs'}, "
             f"CPU seconds, median of {rounds}, whiskers = stdev",
             color="#8b949e", fontsize=11.5)
    fig.text(0.07, 0.03,
             f"{date} · {blood_short} · receipt: {args.receipt.name}",
             color="#8b949e", fontsize=10)
    legend = [Patch(facecolor="#e74c3c", label="Blood"),
              Patch(facecolor="#f39c12", label="Rust"),
              Patch(facecolor="#5dade2", label="C++"),
              Patch(facecolor="#8b949e", alpha=0.45, label="naive"),
              Patch(facecolor="#8b949e", label="optimized")]
    ax.legend(handles=legend, loc="upper right", frameon=False,
              labelcolor="white", fontsize=10, ncols=5,
              bbox_to_anchor=(1.0, 1.14))
    fig.tight_layout(rect=(0, 0.05, 1, 0.88))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(args.out, facecolor=fig.get_facecolor(),
                bbox_inches="tight")
    print(f"Chart written to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
