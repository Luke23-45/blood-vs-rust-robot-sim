"""Shared definitions for the benchmark harness.

Defines the implementations under test for verify, bench, and chart.
The headline output below is also recorded in tests/expected.json and the
README; the parity gate checks the binaries against expected.json, so a
drift between the copies fails loudly instead of silently.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BIN_DIR = ROOT / "build"

# Robot simulation: name -> binary file name in build/
IMPLEMENTATIONS = {
    "blood-naive": "robot-blood-naive",
    "rust-naive": "robot-rust-naive",
    "cpp-naive": "robot-cpp-naive",
    "blood-optimized": "robot-blood-optimized",
    "rust-optimized": "robot-rust-optimized",
    "cpp-optimized": "robot-cpp-optimized",
}

# Trig microbenchmark (ablation): same trig pattern, no simulation.
TRIG_IMPLEMENTATIONS = {
    "blood": "trig-blood",
    "rust": "trig-rust",
    "cpp": "trig-cpp",
}

# Trig-free control: optimized simulation with polynomial trig replacement.
CONTROL_IMPLEMENTATIONS = {
    "blood": "control-blood",
    "rust": "control-rust",
}

CHAIN_IMPLEMENTATIONS = {
    "blood": "chain-blood",
    "rust": "chain-rust",
    "cpp": "chain-cpp",
}

SUITES = {
    "robot": IMPLEMENTATIONS,
    "trig": TRIG_IMPLEMENTATIONS,
    "control": CONTROL_IMPLEMENTATIONS,
    "chain": CHAIN_IMPLEMENTATIONS,
}

LABELS = {
    "blood-naive": "Blood naive",
    "rust-naive": "Rust naive",
    "cpp-naive": "C++ naive",
    "blood-optimized": "Blood optimized",
    "rust-optimized": "Rust optimized",
    "cpp-optimized": "C++ optimized",
    "blood": "Blood",
    "rust": "Rust",
    "cpp": "C++",
    "rust-aa": "Rust (A/A copy)",
    "rust-optimized-aa": "Rust optimized (A/A copy)",
}

# The headline workload. Every robot implementation must print this line.
HEADLINE_ARMS = 128
HEADLINE_STEPS = 10000
HEADLINE_OUTPUT = (
    "arms=128 steps=10000 checksum=1291680375058 collisions=68041"
)
TRIG_ITERATIONS = 10000000
