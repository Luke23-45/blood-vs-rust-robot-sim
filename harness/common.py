"""Shared definitions for the benchmark harness.

Defines the implementations under test for verify, bench, and chart.
The headline output below is also recorded in tests/expected.json and the
README; the parity gate checks the binaries against expected.json, so a
drift between the copies fails loudly instead of silently.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BIN_DIR = ROOT / "build"

# name -> binary file name in build/
IMPLEMENTATIONS = {
    "blood-naive": "robot-blood-naive",
    "rust-naive": "robot-rust-naive",
    "blood-optimized": "robot-blood-optimized",
    "rust-optimized": "robot-rust-optimized",
    "cpp": "robot-cpp",
}

LABELS = {
    "blood-naive": "Blood naive",
    "rust-naive": "Rust naive",
    "blood-optimized": "Blood optimized",
    "rust-optimized": "Rust optimized",
    "cpp": "C++ naive",
}

# The headline workload. Every implementation must print exactly this line.
HEADLINE_ARMS = 128
HEADLINE_STEPS = 10000
HEADLINE_OUTPUT = (
    "arms=128 steps=10000 checksum=1291680375058 collisions=68041"
)
