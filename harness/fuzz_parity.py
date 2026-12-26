#!/usr/bin/env python3
"""Deterministic fuzz parity: random workload sizes, identical output.

The parity gate checks two fixed sizes; this checks many random ones so a
constant or equation drift that happens to preserve those two checksums
still gets caught. Seed is fixed, so failures reproduce exactly.
"""

import argparse
import random
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import BIN_DIR, IMPLEMENTATIONS  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=int, default=25)
    parser.add_argument("--seed", type=int, default=20261225)
    args = parser.parse_args()

    rng = random.Random(args.seed)
    sizes = [(rng.randint(1, 64), rng.randint(1, 2000))
             for _ in range(args.cases)]
    # Edge sizes always included.
    sizes += [(1, 1), (1, 10000), (128, 1), (7, 333)]

    failures = 0
    for arms, steps in sizes:
        outputs = {}
        for name, filename in IMPLEMENTATIONS.items():
            result = subprocess.run(
                [str(BIN_DIR / filename), str(arms), str(steps)],
                capture_output=True, text=True, timeout=120)
            outputs[name] = (result.returncode, result.stdout)
        distinct = set(outputs.values())
        if len(distinct) != 1 or distinct.pop()[0] != 0:
            print(f"FAIL arms={arms} steps={steps}: {outputs}")
            failures += 1
        else:
            print(f"ok   arms={arms} steps={steps} "
                  f"{next(iter(outputs.values()))[1].strip()}")
    if failures:
        print(f"\n{failures} failure(s)")
        return 1
    print(f"\nAll {len(sizes)} sizes agree across "
          f"{len(IMPLEMENTATIONS)} implementations.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
