#!/usr/bin/env python3
"""Parity gate: every implementation must produce identical output.

Runs each built binary on the cases in tests/expected.json and checks the
exact stdout line, plus that invalid input is rejected. Exits non-zero on
the first mismatch. This is the anti-cheat check for the benchmark: a
faster binary that does less work fails here.
"""

import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import BIN_DIR, IMPLEMENTATIONS, ROOT  # noqa: E402


def run(binary: Path, arms: int, steps: int) -> subprocess.CompletedProcess:
    return subprocess.run(
        [str(binary), str(arms), str(steps)],
        capture_output=True,
        text=True,
        timeout=120,
    )


def main() -> int:
    cases = json.loads((ROOT / "tests" / "expected.json").read_text())["cases"]
    failures = 0
    for name, filename in IMPLEMENTATIONS.items():
        binary = BIN_DIR / filename
        if not binary.exists():
            print(f"FAIL {name}: missing binary {binary} (run: make build)")
            failures += 1
            continue
        for case in cases:
            result = run(binary, case["arms"], case["steps"])
            got = result.stdout.strip()
            if result.returncode != 0 or got != case["output"]:
                print(f"FAIL {name} arms={case['arms']} steps={case['steps']}")
                print(f"  expected: {case['output']}")
                print(f"  got:      {got} (exit {result.returncode})")
                failures += 1
            else:
                print(f"ok   {name} arms={case['arms']} steps={case['steps']}")
        for label, argv in [
            ("arms=0", ["0", "100"]),
            ("steps=0", ["4", "0"]),
            ("negative", ["-1", "100"]),
            ("non-numeric", ["abc", "100"]),
            ("trailing junk", ["12abc", "100"]),
            ("extra argument", ["4", "100", "extra"]),
        ]:
            bad = subprocess.run([str(binary), *argv],
                                 capture_output=True, text=True, timeout=30)
            if bad.returncode == 0:
                print(f"FAIL {name}: {label} was not rejected")
                failures += 1
            else:
                print(f"ok   {name} rejects {label} (exit {bad.returncode})")
    if failures:
        print(f"\n{failures} failure(s)")
        return 1
    print("\nAll implementations agree.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
