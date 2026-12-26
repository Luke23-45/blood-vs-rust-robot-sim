#!/usr/bin/env python3
"""Parity gate: every implementation must behave identically.

Checks, for each built binary:
- exact stdout (including trailing newline) and empty stderr on the
  cases in tests/expected.json
- invalid input is rejected with exit code exactly 2, empty stdout, and
  non-empty stderr. A crash is a failure, not a rejection. Grammar and
  caps are defined in SPEC.md.
Exits non-zero if any check fails. This is the anti-cheat check for the
benchmark: a faster binary that does less work fails here.
"""

import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (BIN_DIR, CHAIN_IMPLEMENTATIONS, CONTROL_IMPLEMENTATIONS,
                    IMPLEMENTATIONS, ROOT, TRIG_IMPLEMENTATIONS)  # noqa: E402

INVALID_CASES = [
    ("arms=0", [b"0", b"100"]),
    ("steps=0", [b"4", b"0"]),
    ("negative", [b"-1", b"100"]),
    ("plus sign", [b"+4", b"100"]),
    ("leading space", [b" 4", b"100"]),
    ("empty", [b"", b"100"]),
    ("non-numeric", [b"abc", b"100"]),
    ("trailing junk", [b"12abc", b"100"]),
    ("overflow string", [b"99999999999999999999999", b"100"]),
    ("arms above cap", [b"100001", b"1"]),
    ("steps above cap", [b"1", b"1000001"]),
    ("product above cap", [b"100000", b"1000000"]),
    ("non-UTF8", [b"\xff\xfe", b"100"]),
    ("extra argument", [b"4", b"100", b"extra"]),
]


def run(binary: Path, argv: list[bytes]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [str(binary).encode(), *argv],
        capture_output=True,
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
            result = run(binary, [str(case["arms"]).encode(),
                                  str(case["steps"]).encode()])
            expected = (case["output"] + "\n").encode()
            if result.returncode != 0 or result.stdout != expected \
                    or result.stderr != b"":
                print(f"FAIL {name} arms={case['arms']} steps={case['steps']}")
                print(f"  expected stdout: {expected!r}")
                print(f"  got stdout:      {result.stdout!r} "
                      f"stderr: {result.stderr!r} exit {result.returncode}")
                failures += 1
            else:
                print(f"ok   {name} arms={case['arms']} steps={case['steps']}")
        for label, argv in INVALID_CASES:
            result = run(binary, argv)
            if result.returncode != 2 or result.stdout != b"" \
                    or result.stderr == b"":
                print(f"FAIL {name}: {label} exit {result.returncode} "
                      f"stdout {result.stdout!r} stderr {result.stderr!r}")
                failures += 1
            else:
                print(f"ok   {name} rejects {label}")
    # Ablation suites: identical CLI grammar and cross-language parity.
    ablation_suites = [
        ("trig", TRIG_IMPLEMENTATIONS, [b"100000"],
         [(b"0",), (b"-1",), (b"+4",), (b"abc",), (b"1000000001",),
          (b"\xff",), (b"10", b"extra")]),
        ("chain", CHAIN_IMPLEMENTATIONS, [b"100000"],
         [(b"0",), (b"-1",), (b"+4",), (b"abc",), (b"1000000001",),
          (b"\xff",), (b"10", b"extra")]),
        ("control", CONTROL_IMPLEMENTATIONS, [b"4", b"100"],
         [tuple(argv) for _, argv in INVALID_CASES]),
    ]
    for suite, implementations, valid_argv, invalid in ablation_suites:
        outputs = set()
        for name, filename in implementations.items():
            binary = BIN_DIR / filename
            if not binary.exists():
                print(f"FAIL {suite}/{name}: missing binary {binary}")
                failures += 1
                continue
            result = run(binary, valid_argv)
            if result.returncode != 0 or result.stderr != b"":
                print(f"FAIL {suite}/{name}: valid run exit "
                      f"{result.returncode} stderr {result.stderr!r}")
                failures += 1
            outputs.add(result.stdout)
            for argv in invalid:
                result = run(binary, list(argv))
                if result.returncode != 2 or result.stdout != b"" \
                        or result.stderr == b"":
                    print(f"FAIL {suite}/{name}: invalid {argv} exit "
                          f"{result.returncode}")
                    failures += 1
        if len(outputs) != 1:
            print(f"FAIL {suite}: outputs disagree {outputs}")
            failures += 1
        else:
            print(f"ok   {suite} suite agrees: "
                  f"{outputs.pop().decode().strip()}")
    if failures:
        print(f"\n{failures} failure(s)")
        return 1
    print("\nAll implementations agree.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
