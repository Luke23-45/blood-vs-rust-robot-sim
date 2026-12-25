# Methodology

How the numbers in the README were produced, what was controlled, and what
could still be wrong. Written so a skeptical reader can rerun everything and
disagree with evidence, not vibes.

## Question

Blood, Anomaly's systems language, claims speed in Rust's class. Does that
hold on a workload nobody had posted yet: a robot arm simulation, which is
dominated by floating-point trigonometry and small fixed-size state?

## Implementations

Five binaries, one algorithm. The Blood and Rust code are line-for-line
ports of each other in both variants; the C++ reference follows the naive
shape. Constants, integration order, and accumulation order are identical,
which is why the f64 checksum matches to the digit across all five.

- **naive**: flat `Vec<f64>` state for all arms, separate `sin` and `cos`.
- **optimized**: per-arm `[f64; 6]` state, `sin_cos`, arms simulated one at
  a time so state stays in registers/cache.

Both variants exist because a single code shape can flatter either compiler.
Reporting only the optimized pair would hide that the direct port, which is
what most people write first, is 52% slower in Blood. Reporting only the
naive pair would hide that Blood responds well to the standard optimization.

## Fairness decisions

- **Same optimization level.** Blood `--release --opt 3`, Rust
  `-C opt-level=3`, C++ `-O3`. Blood's own guide states release defaults to
  LLVM `-O3`.
- **Overflow checks matched.** Blood release builds keep integer overflow
  checks. Rust therefore builds with `-C overflow-checks=yes`, per Blood's
  own perf guide. Without this, Rust would get a small unfair edge on index
  arithmetic.
- **Native CPU for everyone.** `BLOOD_CPU=native`, Rust
  `-C target-cpu=native`, C++ `-march=native`. Blood's default target is
  x86-64-v3; comparing native Rust against generic Blood would be rigged,
  and the reverse would be too.
- **LTO tested, not used.** Thin LTO on both Blood and Rust changed medians
  by less than the noise (Blood 1.146s vs 1.162s wall in an early run, Rust
  unchanged). The headline numbers use no LTO, the default a user gets.
- **No unsafe, no FFI, no hand-written intrinsics** in any implementation.
  Calling glibc `sincos` from Blood through FFI would probably close much
  of the gap, but that measures glibc, not Blood.
- **Parity gate before timing.** `make verify` requires byte-identical
  stdout from every binary at two workload sizes, and the harness aborts if
  any timed run disagrees. The checksum accumulates end-effector position
  every step, so skipping work changes it.

## Measurement protocol

- Workload: 128 arms x 10,000 steps, chosen so one run takes roughly half a
  second: long enough that process startup is negligible, short enough for
  nine rounds without thermal or quota drift dominating.
- One warmup run per implementation, then nine measured rounds.
- Round order reverses each round (ABBA-style), so a machine that gets
  slower over time penalizes every implementation equally.
- Each run is pinned to one CPU where the OS supports affinity. The
  simulation is single-threaded in every implementation; parallelism would
  measure thread pools, not the language.
- Reported time is **CPU time** from `wait4` rusage, not wall time. The
  measurement machine is a shared VM that throttles; wall time there counts
  scheduler pauses as if they were work. CPU time counts only work done.
  Wall medians are recorded in the receipt for transparency.
- Headline statistic is the median. Min, mean, and standard deviation are
  in the receipt. Observed stdev was 0.02-0.03s on 0.55-0.83s medians, so
  the 21% and 52% gaps are real and a 1% gap would not be claimed.

## Environment

Recorded in the receipt at run time: OS, CPU model, Python, and the first
line of `blood --version`, `rustc --version`, and `g++ --version`. The
committed receipt is from a shared Ubuntu 24.04 VM on AMD EPYC, Blood
0.0.23, rustc 1.101.0, g++ 13. Compiler pins live in `.blood-version` and
`rust-toolchain.toml`.

This is an exploratory-tier measurement, in the same sense
`anomalyco/blood-benchmarks` tags its shared-VM receipts: good enough to
establish a 21% gap and its cause, not a bare-metal record. Rerunning on
quiet hardware is the obvious next step, and `make bench` makes that one
command.

## Why Blood is slower here

Evidence, not speculation:

1. `ldd` on the Blood binary shows no libm. Rust and C++ binaries import
   `sincos` and `cos` from glibc. Blood's trigonometry is implemented in
   Blood itself.
2. The workload calls `sin_cos` twice and `cos` once per joint-step:
   roughly 23 million trig calls in the headline run. Trig dominates.
3. The optimized variant removed Blood's Vec indexing and separate
   `sin`/`cos` calls and gained 21%. Rust gained nothing from the same
   change because LLVM had already fused its `sin`/`cos` pairs into
   `sincos` and kept state in registers.

Conclusion: Blood's code generation for the simulation logic is already in
Rust's class. Its built-in trig is not yet at glibc's level. That is a
fixable, specific gap, and exactly the kind of finding a new language wants
from early users.

## Threats to validity

- **One workload.** Trig-heavy, allocation-free, single-threaded. Blood may
  win or lose by more elsewhere; its own suite reports both.
- **Shared VM.** Controlled as described, not eliminated. Absolute seconds
  will differ on your machine; ratios should be similar on x86-64 Linux.
- **Pre-alpha compiler.** Blood 0.0.23, four days after first release.
  These numbers expire quickly and are pinned to that version on purpose.
- **Author bias.** The author wanted Blood to be fast; it is the more
  interesting headline. The parity gate, matched flags, and committed raw
  timings exist so that preference cannot move the numbers.
- **Model realism.** The arm model is a plausible benchmark workload, not
  identified dynamics for a physical robot. It measures language speed on
  robot-shaped math, not control quality.

## Reproducing

```sh
make reproduce
```

builds all five binaries, runs unit tests and the parity gate, benchmarks,
rewrites `results/2026-12-25/receipt.json` with your environment and raw
timings, and regenerates the chart from that receipt. No number in the
README or chart is typed by hand; if your receipt disagrees with the
committed one, your receipt is the truth about your machine.
