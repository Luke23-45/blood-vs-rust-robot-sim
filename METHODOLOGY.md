# Methodology

How the numbers in the README were produced, what was controlled, and what
could still be wrong. Written so a skeptical reader can rerun everything
and disagree with evidence, not vibes.

## Question

Blood, Anomaly's systems language, claims speed in Rust's class. Does that
hold on a workload I had not seen posted yet: a robot arm simulation,
dominated by floating-point trigonometry and small fixed-size state?

## Implementations

Five binaries, one algorithm, specified in [SPEC.md](SPEC.md). The Blood
and Rust code are line-for-line ports of each other within each variant;
the C++ reference follows the naive shape. Constants and integration order
are identical. Checksum accumulation order differs between variants
(step-major in naive, arm-major in optimized), and floating-point addition
is not associative, so checksum agreement across variants is agreement at
the truncated resolution, verified by the parity gate on every run rather
than guaranteed by construction.

- **naive**: flat state vectors for all arms, step-major loop, separate
  `sin` and `cos`.
- **optimized**: per-arm `[f64; 6]` state, arm-major loop, `sin_cos`.

Both variants exist because a single code shape can flatter either
compiler. Reporting only the optimized pair would hide that the direct
port, which is what most people write first, is 52% slower in Blood
(0.819s vs Rust naive 0.539s in the committed receipt). Reporting only the
naive pair would hide that Blood responds well to the standard
optimization. C++ is naive-only and labelled as such everywhere; its
median ties Rust naive, which is the sanity check on the baseline.

## Fairness decisions

- **Same optimization level.** Blood `--release --opt 3`, Rust
  `-C opt-level=3`, C++ `-O3`.
- **Overflow checks matched.** Blood release builds keep integer overflow
  checks. Rust therefore builds with `-C overflow-checks=yes`, per Blood's
  own perf guide. Without this, Rust would get a small unfair edge on
  index arithmetic.
- **Native CPU for everyone.** `BLOOD_CPU=native`, Rust
  `-C target-cpu=native`, C++ `-march=native`. Comparing native Rust
  against generic Blood would be rigged, and the reverse would be too.
- **No LTO.** The headline numbers use each toolchain's default release
  linking, the configuration a user gets without extra flags.
- **No unsafe, no FFI, no hand-written intrinsics** in any implementation.
  Calling glibc `sincos` from Blood through FFI would probably close much
  of the gap, but that measures glibc, not Blood.
- **Parity gate before timing.** `make verify` requires byte-identical
  stdout from every binary at two workload sizes, checks that invalid
  input is rejected with exit code 2 in every implementation, and the
  harness aborts if any timed run disagrees. The checksum accumulates
  end-effector position every step, so skipping work changes it.
- **Toolchain pins enforced.** `make build` fails if `blood --version`
  does not match `.blood-version` or `rustc --version` does not match
  `rust-toolchain.toml`.

## Measurement protocol

- Workload: 128 arms x 10,000 steps, chosen so one run takes roughly half
  a second: long enough that process startup is negligible, short enough
  for ten rounds without thermal or quota drift dominating.
- One warmup run per implementation, then ten measured rounds. The harness
  requires an even round count.
- Round order reverses each round (ABBA-style). With an even count, each
  implementation runs the same number of rounds in each position, so a
  machine that gets slower over time does not systematically favour one
  side.
- Each run is pinned to CPU 0 where the OS supports affinity. The
  simulation is single-threaded in every implementation; parallelism
  would measure thread pools, not the language.
- Reported time is **CPU time** from `wait4` rusage, not wall time. The
  measurement machine is a shared VM that throttles; wall time there
  counts scheduler pauses as if they were work. CPU time counts only work
  done. Wall medians are recorded in the receipt for transparency.
- Headline statistic is the median of ten rounds. Min, mean, and sample
  standard deviation are in the receipt. In the committed receipt,
  standard deviations are 0.008-0.017s on 0.54-0.82s medians. The 20% and
  52% Blood gaps are far above that spread; the roughly 1% spread among
  Rust naive, Rust optimized, and C++ naive is not, and those three
  should be read as tied.

## Environment and provenance

The receipt records, at run time: date, OS, CPU model, load average,
Python, Blood, rustc, g++, Clang, and glibc versions, the git commit, the
SHA-256 of each timed binary, stripped binary sizes, build flags, and
every raw CPU and wall timing. The committed receipt
(`results/2026-12-25/receipt.json`) is from a shared Ubuntu 24.04 VM on
AMD EPYC, Blood 0.0.23, rustc 1.101.0, g++ 13.3.

This is an exploratory measurement: good enough to establish a 20% gap on
this workload, not a bare-metal record. It does not meet the stricter
gates of `anomalyco/blood-benchmarks` (load limits, A/A controls), and
does not claim to. Rerunning on quiet hardware is the obvious next step,
and `make bench` makes that one command. Each run writes its own dated
receipt under `results/`; older receipts are never overwritten.

## Why Blood is slower here

What the evidence supports, and where it stops:

1. The Blood binary does not link libm (`ldd` shows no libm; the receipt
   records binary hashes so this can be checked against the exact
   binaries timed). Rust and C++ binaries import `sincos` and `cos` from
   glibc. Blood's trigonometry is implemented in Blood itself.
2. The workload is trig-dominated: the optimized variant makes three trig
   calls per joint-step, roughly 23 million calls in the headline run.
3. The optimized variant changed three things at once (loop order, state
   layout, `sin_cos`) and cut Blood's median time by 21%, while Rust's
   median moved by less than the noise. Without an ablation, which change
   mattered is not established; the pattern is consistent with Rust's
   compiler already performing equivalent transformations.

The most likely explanation is that Blood's built-in trig is slower than
glibc's `sincos`, and the rest of the simulation code is broadly
comparable. That is an inference, not a measurement: this benchmark has no
trig-free control workload to separate code generation from trig
throughput, and no profiler data is committed. The checksum agreement
shows the implementations agree at the reported resolution on this
trajectory; it does not establish trig accuracy in general.

## Threats to validity

- **One workload.** Trig-heavy, allocation-free, single-threaded. Blood
  may win or lose by more elsewhere.
- **Shared VM.** Controlled as described, not eliminated. Absolute seconds
  will differ on your machine; ratios should be similar on x86-64 Linux.
  Medians moved by about 2% between repeat sessions on this VM, which is
  why small gaps are reported as ties.
- **Pre-alpha compiler.** Blood 0.0.23, first released 2026-12-22,
  measured 2026-12-25. These numbers expire quickly and are pinned to
  that version on purpose.
- **Author bias.** The author wanted Blood to be fast; it is the more
  interesting headline. The parity gate, matched flags, enforced pins,
  and committed raw timings exist so that preference cannot move the
  numbers.
- **Model realism.** The arm model is a plausible benchmark workload, not
  identified dynamics for a physical robot. It measures language speed on
  robot-shaped math, not control quality. SPEC.md lists the
  simplifications.

## Reproducing

```sh
pip install -r requirements.txt   # matplotlib, for the chart
make reproduce
```

builds all five binaries (enforcing the toolchain pins), runs unit tests
and the parity gate, benchmarks into a new dated receipt under
`results/`, and regenerates the chart from that receipt. The chart is
generated from receipt data with no hardcoded numbers; the README table
is transcribed from the committed receipt. If your receipt disagrees with
the committed one, your receipt is the truth about your machine.
