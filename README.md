# blood-robot-sim

A six-joint robot arm simulation written in [Blood](https://blood-lang.org),
Anomaly's new systems language, benchmarked against the same simulation in
Rust and C++. Blood's pitch includes speed in Rust's class. People had
posted B-trees, games, and hashing; I had not seen a robot simulation, so
this repository builds one and measures it honestly, including the loss.

## Result

Measured 2026-12-25 (UTC), Blood 0.0.23, rustc 1.101.0, g++ 13.3, on a
shared Ubuntu 24.04 VM (AMD EPYC). 128 arms, 10,000 physics steps each,
7.68 million joint-steps. Every implementation prints the identical
checksum, so all of them do the same work:

```text
arms=128 steps=10000 checksum=1291680375058 collisions=68041
```

| Implementation | CPU median | vs Rust optimized |
|---|---:|---:|
| Blood naive | 0.819s | 1.50x |
| Rust naive | 0.539s | 0.99x |
| Blood optimized | 0.651s | 1.20x |
| Rust optimized | 0.544s | 1.00x |
| C++ naive | 0.537s | 0.99x |

![Bar chart of CPU time by implementation: Blood naive 0.819s, Rust naive 0.539s, Blood optimized 0.651s, Rust optimized 0.544s, C++ naive 0.537s](results/chart.png)

**Blood is not faster than Rust at this, yet.** Like-for-like, the naive
port is 52% slower (0.819s vs 0.539s). Optimizing both sides (`sin_cos`,
per-arm state in fixed arrays, arm-major loop) closes it to 20% slower
(0.651s vs 0.544s). The optimization cut Blood's time by 21% and changed
Rust's median by less than the noise, which suggests Rust's compiler was
already doing equivalent work, though this benchmark does not isolate
which change mattered. See [METHODOLOGY.md](METHODOLOGY.md).

Why the gap, most likely: this workload is mostly trigonometry. Rust and
C++ call glibc `sincos`; the Blood binary does not link libm, so its trig
is built in. The checksum agreement shows the implementations produce the
same result at the reported resolution; it does not by itself prove trig
accuracy in general.

Binary size, stripped, from the same receipt: Blood optimized 135 KB,
Rust optimized 346 KB, C++ naive 15 KB. Blood 0.0.23 is an early
pre-alpha, first released 2026-12-22. Within 20% of Rust on a trig-heavy
simulation at this stage is a strong starting point. Raw timings,
environment, binary hashes, and build flags are in
[results/2026-12-25/receipt.json](results/2026-12-25/receipt.json); the
table above is transcribed from it and the chart is generated from it.

## The workload

Per arm, per 1 ms step, for each of six joints: sinusoidal target
trajectory, PD controller, gravity torque, viscous damping, joint
inertia, semi-implicit Euler integration with joint limits, forward
kinematics, and an obstacle collision check on the end effector. The
checksum accumulates end-effector position over every step, which makes
it a parity gate: an implementation that skips work cannot match it.
Equations, constants, and the CLI contract are specified in
[SPEC.md](SPEC.md). The model is robot-shaped math for benchmarking, not
validated dynamics for a physical robot.

Two variants for Blood and Rust, so the comparison is not one lucky or
unlucky code shape:

- **naive**: state in flat vectors, step-major loop, separate `sin`/`cos`.
  This is the direct port. C++ is included in this variant only, as the
  reference point.
- **optimized**: per-arm state in fixed `[f64; 6]` arrays, arm-major loop,
  `sin_cos`.

## Quickstart

Prerequisites: Blood (version in [.blood-version](.blood-version),
install from [anomalyco/blood](https://github.com/anomalyco/blood)), Rust
(version in [rust-toolchain.toml](rust-toolchain.toml)), g++, Python
3.11+, Clang 16+ on Linux for Blood builds, and matplotlib for the chart
(`pip install -r requirements.txt`). `blood`, `rustc`, and `g++` must be
on `PATH`; `make check-versions` enforces the pins and runs as part of
`make build`.

```sh
make reproduce   # test + bench + chart, end to end
```

Or step by step:

```sh
make build       # check pins, five binaries into build/
make verify      # parity gate: identical output, invalid input rejected
make test        # Blood and Rust unit tests, then the parity gate
make bench       # interleaved benchmark, writes a dated receipt
make chart       # regenerate results/chart.png from that receipt
./build/robot-blood-optimized 512 20000   # any size you like
```

`make bench` writes `results/<today-utc>/receipt.json` and never
overwrites an older receipt. Compare your receipt against the committed
one; do not expect identical seconds on different hardware.

## Layout

```text
blood-robot-sim/
├── SPEC.md                 equations, constants, CLI contract
├── implementations/
│   ├── blood-naive/        Blood, direct port (package.blood + main.blood)
│   ├── blood-optimized/    Blood, sin_cos + fixed arrays
│   ├── rust-naive/         Rust, direct port (single file, zero deps)
│   ├── rust-optimized/     Rust, sin_cos + fixed arrays
│   └── cpp/                C++ naive reference
├── harness/
│   ├── common.py           implementation registry for the harness
│   ├── verify.py           parity gate
│   ├── bench.py            interleaved benchmark, writes the receipt
│   └── chart.py            chart from the receipt, no hardcoded numbers
├── tests/expected.json     exact expected output per workload size
├── results/
│   ├── chart.png
│   └── 2026-12-25/receipt.json   environment, raw timings, hashes, sizes
├── METHODOLOGY.md          fairness decisions and threats to validity
├── Makefile                one entry point: make help
├── requirements.txt        matplotlib, for the chart only
├── .blood-version          Blood version pin (enforced by make)
└── rust-toolchain.toml     Rust version pin (enforced by make)
```

Rust is built with `rustc` directly, not Cargo: zero dependencies, one
file per implementation, and the exact flags stay visible in the Makefile
instead of hiding in a profile. Blood packages are self-contained for the
same reason, mirroring how `anomalyco/blood-benchmarks` structures its
suites.

## Limitations

- One workload, trig-heavy by design. It says nothing about Blood on
  allocation, I/O, parsing, or compile-time speed.
- Measured on a shared cloud VM, not bare metal. CPU time and interleaving
  control for that, but small gaps are noise: Rust naive, Rust optimized,
  and C++ naive medians are within about 1% of each other here and should
  be read as tied. The 20% and 52% Blood gaps are far above that floor.
- Blood is early pre-alpha with no backward compatibility before 1.0. This
  code pins 0.0.23 and may not compile on the next release.
- The physics model is a benchmark workload, not a validated robot
  dynamics library. See SPEC.md for the simplifications.

## License

MIT. See [LICENSE](LICENSE).
