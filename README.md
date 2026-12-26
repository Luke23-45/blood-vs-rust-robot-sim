# blood-vs-rust-robot-sim

*Is Blood faster than Rust? A 128-arm robot simulation says: not yet,
18% behind optimized, and the ablation shows exactly why.*

A six-joint robot arm simulation written in [Blood](https://blood-lang.org),
Anomaly's new systems language, benchmarked against the same simulation in
Rust and C++. People had posted B-trees, games, and hashing; I had not
seen a robot simulation, so this repository builds one and measures it
honestly, including the loss.

![Animated six-joint robot arm tracking its target, end-effector trail, obstacle circle](assets/robot-arm.gif)

*Actual simulated trajectory (arm 0 of 128), rendered by
`harness/animate.py` and verified against the benchmark binary's
checksum before rendering.*

> [!NOTE]
> **Headline:** Blood optimized 0.65s vs Rust optimized 0.55s (paired
> ratio 1.19x). Remove trig and Blood is at parity (0.98x). Isolated trig
> throughput is only 1.03x slower, so the gap is trig cost inside the
> simulation's dependency chain, not the rest of Blood's code generation.

## Result

Measured 2026-12-26 (UTC), Blood 0.0.23, rustc 1.101.0, g++ 13.3, on a
shared Ubuntu 24.04 VM (AMD EPYC), Linux x86-64. 128 arms, 10,000 physics
steps each, 7.68 million joint-steps. Every implementation prints the
identical checksum:

```text
arms=128 steps=10000 checksum=1291680375058 collisions=68041
```

| Implementation | CPU median | 95% CI | vs Rust, same variant |
|---|---:|---|---:|
| Blood naive | 0.82s | 0.81-0.83 | 1.48x |
| Rust naive | 0.55s | 0.55-0.59 | 1.00x |
| C++ naive | 0.57s | 0.56-0.58 | 1.04x |
| Blood optimized | 0.65s | 0.64-0.67 | 1.18x |
| Rust optimized | 0.55s | 0.54-0.56 | 1.00x |
| C++ optimized | 0.55s | 0.53-0.56 | 0.99x |

![Bar chart: Blood naive 0.82s, Rust naive 0.55s, C++ naive 0.57s, Blood optimized 0.65s, Rust optimized 0.55s, C++ optimized 0.55s](assets/benchmark-chart.png)

**Watch the 12-second benchmark story** (hook, graph, ablations, conclusion):

[![Benchmark video poster: Blood vs Rust vs C++ robot simulation results](assets/social-preview.png)](assets/benchmark-video.mp4)

[▶ assets/benchmark-video.mp4](assets/benchmark-video.mp4)

**Blood is not faster than Rust at this, yet.** Like-for-like, the naive
port is 48% slower and the optimized version 18% slower. The optimization
cut Blood's time by 20%; Rust's median barely moved, suggesting its
compiler was already doing equivalent work.

## Why: the ablation

Three extra experiments isolate the cause, each with its own receipt:

| Experiment | Blood | Rust | Paired ratio |
|---|---:|---:|---:|
| Robot simulation, optimized | 0.652s | 0.552s | 1.19x |
| Trig microbenchmark only | 0.678s | 0.657s | 1.03x |
| Dependent-chain trig latency | 1.328s | 0.963s | 1.39x |
| Simulation with trig replaced by polynomial | 0.385s | 0.394s | 0.98x |

Removing trig collapses the gap to parity, so Blood's code generation
for the simulation logic is already in Rust's class. Isolated trig
throughput is only 3% slower, but trig latency in a serial dependency
chain is 39% slower, measured directly. The simulation sits between
the extremes because only part of its trig is on the critical path.
An A/A control (Rust vs itself) gives 1.00x, and the ratio holds
across workload sizes (1.13-1.17x from 32 to 512 arms). The chain and
A/A runs used a separate session on AMD EPYC 7D13 (robot, trig, and
control used AMD EPYC 9D25), so compare paired ratios within each
receipt rather than raw seconds across sessions. Rust and C++ call glibc
`sincos` and `cos`; the Blood binary imports no trig symbols at all, its
trig is built in. The receipts record the dynamic imports per binary so
this is checkable.

Binary size, stripped: Blood optimized 133 KB, Rust optimized 346 KB,
C++ optimized 14 KB. Blood 0.0.23 is an early pre-alpha, first released
2026-12-22. Full report in [BENCHMARK.md](BENCHMARK.md); methodology in
[METHODOLOGY.md](METHODOLOGY.md); raw timings, environment, binary
hashes, and build flags in the dated receipts under [results/](results/).
Tables here are transcribed from those receipts; the chart is generated
from one.

## The workload

Per arm, per 1 ms step, for each of six joints: sinusoidal target
trajectory, PD controller, gravity torque, viscous damping, joint
inertia, semi-implicit Euler integration with joint limits, forward
kinematics, and an obstacle collision check on the end effector. The
checksum accumulates end-effector position over every step, making it a
parity gate. Equations, constants, CLI grammar, and caps are in
[SPEC.md](SPEC.md). The model is robot-shaped math for benchmarking, not
validated dynamics for a physical robot.

Two variants per language: **naive** (flat state vectors, step-major,
separate `sin`/`cos`) and **optimized** (per-arm fixed arrays, arm-major,
`sin_cos`).

## Quickstart

Linux x86-64. Prerequisites: Blood (version in
[.blood-version](.blood-version), install from
[anomalyco/blood](https://github.com/anomalyco/blood)), Rust (version in
[rust-toolchain.toml](rust-toolchain.toml)), g++, Python 3.11+, Clang 16+
for Blood builds, matplotlib/Pillow for chart and animation
(`pip install -r requirements.txt`), and `ffmpeg` (plus Liberation Sans
fonts on Linux) for `make video`. `blood`, `rustc`, and `g++` must be
on `PATH`; `make check-versions` enforces the pins.

```sh
make reproduce   # test + bench + chart, end to end
```

Or step by step:

```sh
make build          # check pins, build all binaries into build/
make verify         # parity gate: output and CLI behaviour identical
make fuzz           # random-size parity across implementations
make test           # unit tests + parity gate + fuzz
make bench          # robot benchmark, timestamped receipt
make bench-trig     # trig microbenchmark ablation
make bench-control  # trig-free control ablation
make bench-chain    # dependent-chain trig latency
make bench-aa       # A/A noise control
make scaling        # ratio across workload sizes
make chart          # chart from the latest robot receipt
make animate        # verified trajectory animation
make video          # 12s benchmark story video
./build/robot-blood-optimized 512 20000   # any size within SPEC caps
```

Each benchmark writes a timestamped receipt under `results/<date>/` and
never overwrites an older one. Compare your receipt against the
committed ones; do not expect identical seconds on different hardware.

## Layout

```text
blood-vs-rust-robot-sim/
├── SPEC.md                 equations, constants, CLI grammar and caps
├── BENCHMARK.md            full results report and ablation write-up
├── implementations/
│   ├── blood-naive/  blood-optimized/
│   ├── rust-naive/   rust-optimized/
│   ├── cpp-naive/    cpp-optimized/
│   ├── trig-blood/   trig-rust/   trig-cpp/      trig throughput
│   ├── chain-blood/  chain-rust/  chain-cpp/     trig latency
│   └── control-blood/ control-rust/              trig-free control
├── harness/
│   ├── common.py           implementation registry
│   ├── verify.py           parity gate (output + CLI behaviour)
│   ├── fuzz_parity.py      random-size parity
│   ├── bench.py            interleaved benchmark, writes receipts
│   ├── scaling.py          ratio sweep across workload sizes
│   ├── chart.py            chart from a receipt, no hardcoded numbers
│   ├── animate.py          verified trajectory animation
│   └── video.py            12s benchmark story video
├── assets/                 hero animation, chart, video, social preview
├── tests/expected.json     exact expected output per workload size
├── results/                dated receipts: raw timings, hashes, sizes
├── METHODOLOGY.md          fairness, protocol, threats to validity
├── Makefile                one entry point: make help
├── requirements.txt        matplotlib/Pillow, chart and animation only
├── .blood-version          Blood pin, enforced by make
└── rust-toolchain.toml     Rust pin, enforced by make
```

Rust is built with `rustc` directly, not Cargo: zero dependencies, one
file per implementation, exact flags visible in the Makefile. Blood
packages are self-contained for the same reason, mirroring how
`anomalyco/blood-benchmarks` structures its suites.

## Limitations

- One workload family, trig-heavy by design. It says nothing about Blood
  on allocation, I/O, parsing, or compile-time speed.
- Shared cloud VM, not bare metal. CPU time, rotation order, and paired
  ratios control for that; the roughly 1-4% spread among Rust and C++
  variants should be read as tied. The Blood gaps are far above it.
- Blood is early pre-alpha with no backward compatibility before 1.0.
  This code pins 0.0.23 and may not compile on the next release.
- The physics model is a benchmark workload, not validated robot
  dynamics. SPEC.md lists the simplifications.

## License

MIT. See [LICENSE](LICENSE).
