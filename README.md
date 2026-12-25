# blood-robot-sim

A six-joint robot arm simulation written in [Blood](https://blood-lang.org),
Anomaly's new systems language, benchmarked against the same simulation in
Rust and C++. Blood's pitch includes "faster than Rust". People had posted
B-trees, games, and hashing. Nobody had posted a robot simulation, so this
repository builds one and measures it honestly, including the loss.

## Result

128 arms, 10,000 physics steps each, 7.68 million joint-steps. Every
implementation prints the identical checksum, so all of them do the same work:

```text
arms=128 steps=10000 checksum=1291680375058 collisions=68041
```

| Implementation | CPU median | vs Rust optimized |
|---|---:|---:|
| Blood naive | 0.819s | 1.52x |
| Rust naive | 0.559s | 1.04x |
| Blood optimized | 0.652s | 1.21x |
| Rust optimized | 0.538s | 1.00x |
| C++ | 0.561s | 1.04x |

![Results chart](results/chart.png)

**Blood is not faster than Rust at this, yet.** A naive port is 52% slower.
Optimizing both sides (`sin_cos`, per-arm state in fixed arrays) closes it to
21% slower. The optimization helped Blood 21% and Rust almost nothing; Rust's
compiler was already doing it.

Why: this workload is mostly trigonometry. Rust and C++ call glibc `sincos`.
The Blood binary does not link libm at all; its trig is built in, and right
now it is slower. Accuracy is not the issue, the checksum matches exactly.

The good part: the stripped Blood binary is 136 KB against Rust's 345 KB,
and Blood 0.0.23 is an early pre-alpha, four days after its first public
release. Within 21% of Rust on a trig-heavy simulation already is a strong
starting point. Full reasoning, fairness decisions, and limits are in
[METHODOLOGY.md](METHODOLOGY.md). Raw timings and environment are in
[results/2026-12-25/receipt.json](results/2026-12-25/receipt.json).

## The workload

Per arm, per 1 ms step, for each of six joints:

- sinusoidal target trajectory
- PD controller tracking the target
- gravity torque, viscous damping, joint inertia
- semi-implicit Euler integration with joint limits
- forward kinematics for the end effector
- obstacle collision check

The checksum accumulates end-effector position over every step, which makes
it a parity gate: an implementation that skips work cannot match it.

Two variants per language, so the comparison is not one lucky or unlucky
code shape:

- **naive**: state in a flat `Vec<f64>`, separate `sin`/`cos` calls. This is
  the direct port.
- **optimized**: per-arm state in fixed `[f64; 6]` arrays, `sin_cos`. This is
  what a careful engineer writes after profiling.

C++ is the reference point: if Rust and C++ agree, the baseline is sane.

## Quickstart

Prerequisites: Blood (pinned in [.blood-version](.blood-version), install
from [anomalyco/blood](https://github.com/anomalyco/blood)), Rust (pinned in
[rust-toolchain.toml](rust-toolchain.toml)), g++, Python 3.11+, and Clang 16+
on Linux for Blood builds. `blood`, `rustc`, and `g++` must be on `PATH`.

```sh
make reproduce   # build, unit tests, parity gate, benchmark, chart
```

Or step by step:

```sh
make build       # five binaries into build/
make verify      # parity gate: identical output from every binary
make test        # Blood and Rust unit tests, then the parity gate
make bench       # interleaved benchmark, writes the receipt JSON
make chart       # regenerate results/chart.png from the receipt
./build/robot-blood-optimized 512 20000   # any size you like
```

`make bench` overwrites the committed receipt with your machine's numbers.
That is intended: compare your receipt against the committed one, do not
expect identical seconds on different hardware.

## Layout

```text
blood-robot-sim/
├── implementations/
│   ├── blood-naive/        Blood, direct port (package.blood + main.blood)
│   ├── blood-optimized/    Blood, sin_cos + fixed arrays
│   ├── rust-naive/         Rust, direct port (single file, zero deps)
│   ├── rust-optimized/     Rust, sin_cos + fixed arrays
│   └── cpp/                C++ reference
├── harness/
│   ├── common.py           implementations and expected output, defined once
│   ├── verify.py           parity gate
│   ├── bench.py            interleaved benchmark, writes the receipt
│   └── chart.py            chart from the receipt, no hardcoded numbers
├── tests/expected.json     exact expected output per workload size
├── results/
│   ├── chart.png
│   └── 2026-12-25/receipt.json   environment, versions, every raw timing
├── METHODOLOGY.md          fairness decisions and threats to validity
├── Makefile                one entry point: make help
├── .blood-version          pinned Blood release
└── rust-toolchain.toml     pinned Rust release
```

Rust is built with `rustc` directly, not Cargo: zero dependencies, one file
per implementation, and the exact flags stay visible in the Makefile instead
of hiding in a profile. Blood packages are self-contained for the same
reason, mirroring how `anomalyco/blood-benchmarks` structures its suites.

## Limitations

- One workload, trig-heavy by design. It says nothing about Blood on
  allocation, I/O, parsing, or compile-time speed, where its own benchmark
  suite reports wins.
- Measured on a shared cloud VM, not bare metal. CPU time and interleaving
  control for that, but treat the second decimal as noise. The 20% and 52%
  gaps are far above the noise floor; a 1% gap would not be.
- Blood is early pre-alpha with no backward compatibility before 1.0. This
  code pins 0.0.23 and may not compile on the next release.
- The physics model is a benchmark workload, not a validated robot dynamics
  library. Link masses and inertias are plausible constants, not a specific
  arm's identified parameters.

## License

MIT. See [LICENSE](LICENSE).
