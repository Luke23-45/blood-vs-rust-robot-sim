# Methodology

How the numbers in the README were produced, what was controlled, and what
could still be wrong. Written so a skeptical reader can rerun everything
and disagree with evidence, not vibes.

## Question

Blood, Anomaly's systems language, claims speed in Rust's class. Does that
hold on a workload I had not seen posted yet: a robot arm simulation,
dominated by floating-point trigonometry and small fixed-size state? And
if it does not hold, which part is responsible?

## Protocol at a glance

| Item | Setting |
|---|---|
| Workload | 128 arms x 10,000 steps, 6 joints, 7.68M joint-steps |
| Rounds | 1 warmup + 10 measured per implementation |
| Order | rotating order with alternating reversal |
| Metric | CPU time (wait4 rusage), median, bootstrap 95% CI |
| Comparisons | paired per-round ratios with bootstrap CIs |
| Affinity | pinned to one allowed CPU, recorded in receipt |
| Parity | exact stdout match every run; identical across languages |
| CLI | identical grammar/caps, exit 2 on invalid input, fuzz-tested |
| Pins | Blood and Rust versions enforced by `make build` |
| Receipt | timestamped, raw timings, hashes, sizes, flags, imports |

## Implementations

Six robot binaries, one algorithm, specified in [SPEC.md](SPEC.md):
naive and optimized variants in Blood, Rust, and C++. Code is
line-for-line within each variant. Constants and integration order are
identical. Checksum accumulation order differs between variants
(step-major naive, arm-major optimized), and floating-point addition is
not associative, so checksum agreement across variants is agreement at
the truncated resolution, verified by the parity gate and fuzz parity
over random sizes, not guaranteed by construction.

Three ablations isolate the mechanism:

- **trig**: the optimized variant's trig pattern alone, two `sin_cos`
  and one `cos` per iteration, 10M iterations, angles in [0, 20).
- **chain**: the same trig pattern, with each iteration's angle
  depending on the previous iteration's trig result, isolating serial
  trig latency.
- **control**: the optimized simulation with every trig call replaced by
  an identical polynomial approximation in Blood and Rust.

## Fairness decisions

- **Same optimization level.** Blood `--release --opt 3`, Rust
  `-C opt-level=3`, C++ `-O3`.
- **Overflow checks matched.** Blood release builds keep integer overflow
  checks, so Rust builds with `-C overflow-checks=yes`, per Blood's own
  perf guide.
- **FP contraction off for C++.** g++ defaults to `-ffp-contract=fast`,
  enabling FMA fusion Rust does not get without intrinsics. The Makefile
  passes `-ffp-contract=off` so C++ does not win by a flag.
- **Native CPU for everyone.** `BLOOD_CPU=native`, Rust
  `-C target-cpu=native`, C++ `-march=native`. These may resolve to
  different ISA levels per compiler; that is disclosed, not hidden, and
  the receipt records the CPU model.
- **No LTO, no unsafe, no FFI, no intrinsics.** Default release linking,
  the configuration a user gets. Calling glibc `sincos` from Blood
  through FFI would measure glibc, not Blood.
- **Parity gate before timing.** Byte-identical stdout at fixed sizes,
  identical CLI grammar and caps with exit code 2, empty stdout, and
  stderr on invalid input (a crash fails, it does not count as
  rejection), plus fuzz parity over random sizes. The harness aborts if
  any timed run's output changes.
- **Toolchain pins enforced** with exact version matching in
  `make check-versions`, which `make build` depends on.

## Measurement

Workload size makes one run roughly half a second: startup is a small
fraction, and ten rounds finish before drift dominates. Order rotates
each round with alternating reversal, balancing position across
implementations. Each run is pinned to the highest-numbered allowed CPU
(CPU 0 often carries interrupt load); the chosen CPU is in the receipt.

Reported time is CPU time, not wall time. On a shared VM, wall time
counts scheduler pauses as work; CPU time excludes descheduling, though
frequency scaling and SMT contention can still stretch it. Wall medians
are recorded alongside. Headline statistic is the median of ten rounds
with a deterministic bootstrap 95% CI; comparisons use paired per-round
ratios, which cancel time-varying machine load better than
ratio-of-medians.

## Environment and provenance

Receipts record date, distro, OS, CPU model, load average before and
after, tool versions, git commit and dirty flag (tracked changes only),
SHA-256 of each timed binary, stripped sizes, actual build flags passed
from the Makefile, dynamic trig imports per binary, and every raw
timing. Committed receipts under `results/2026-12-26/` are from shared
Ubuntu 24.04 VMs, Blood 0.0.23, rustc 1.101.0, g++ 13.3, measured from
clean trees: robot, trig, and control ran on AMD EPYC 9D25 (commit
`ed10d6cb`); chain and A/A ran in a later session on AMD EPYC 7D13
(commit `009fe5a3`), and scaling ran immediately after A/A (its schema
v1 receipt omits CPU model and git commit).

This is an exploratory measurement, not a bare-metal record. It does not
meet the stricter gates of `anomalyco/blood-benchmarks` (load limits,
A/A controls) and does not claim to. `make bench` reruns it anywhere;
each run writes a timestamped receipt and never overwrites history.

## Why Blood is slower here: measured, not guessed

| Experiment | Blood | Rust | Paired ratio (95% CI) |
|---|---:|---:|---:|
| Robot optimized | 0.652s | 0.552s | 1.19x (1.15-1.20) |
| Trig only | 0.678s | 0.657s | 1.03x (1.02-1.05) |
| Dependent-chain trig* | 1.328s | 0.963s | 1.39x (1.37-1.41) |
| Trig-free control | 0.385s | 0.394s | 0.98x (0.95-1.03) |
| A/A control (Rust vs itself)* | 0.688s | 0.688s | 1.00x (0.98-1.01) |

\*Measured in a separate session on AMD EPYC 7D13 (robot, trig, and
control ran on AMD EPYC 9D25); compare paired ratios within each
receipt rather than raw seconds across sessions.

Three conclusions the data supports:

1. **Code generation is at parity.** Without trig, Blood matches Rust
   (0.98x, CI includes 1). The simulation logic, bounds checks, and
   loops are not the problem.
2. **Trig throughput is close.** Isolated `sin_cos`/`cos` over the
   robot's angle range is 3% slower in Blood, with identical checksums.
3. **Trig latency is the gap, measured directly.** When each trig
   call's angle depends on the previous result, Blood is 1.39x slower.
   The simulation (1.19x) sits between throughput and pure latency
   because only part of its trig is on the critical path. Whether the
   latency is the math algorithm, call overhead, or lack of inlining
   needs profiler data; this benchmark isolates where, not which
   instruction.
4. **The harness does not manufacture gaps.** A/A control is 1.00x,
   startup is equal, and the ratio is stable from 32 to 512 arms
   (1.13-1.17x).

Rust and C++ binaries import `sincos` and `cos` from glibc; Blood
binaries import no trig symbols. That is recorded per binary in the
receipts, not asserted from memory.

## Threats to validity

- **One workload family.** Trig-heavy, allocation-free, single-threaded.
  Blood may win or lose by more elsewhere.
- **Shared VM.** Controlled as described, not eliminated. Absolute
  seconds will differ on your machine; small gaps (Rust vs C++ variants)
  should be read as tied.
- **Pre-alpha compiler.** Blood 0.0.23, first released 2026-12-22,
  measured 2026-12-26. Numbers expire quickly and are pinned on purpose.
- **Author bias.** The author wanted Blood to be fast. Parity gates,
  matched flags, enforced pins, ablations, and committed raw timings
  exist so that preference cannot move the numbers. The first version of
  this analysis blamed trig throughput; the ablation proved that wrong,
  and the correction is in the repo history.
- **Model realism.** Robot-shaped math, not identified dynamics for a
  physical robot. SPEC.md lists the simplifications.
- **Platform.** Linux x86-64. The harness uses fork/wait4/affinity, and
  expected checksums assume glibc-class trig accuracy at the reported
  resolution.

## Reproducing

```sh
pip install -r requirements.txt   # matplotlib/Pillow, chart + animation
make reproduce                    # test + bench + chart
make bench-trig && make bench-control && make bench-chain
make bench-aa && make scaling
```

The chart and animation are generated from receipt/trajectory data with
no hardcoded numbers; README tables are transcribed from the committed
receipts. If your receipt disagrees with the committed one, your receipt
is the truth about your machine.
