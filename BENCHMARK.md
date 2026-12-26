# Blood vs Rust vs C++: Robot Arm Simulation Benchmark

**Date:** 2026-12-26 (UTC)
**Author:** Krishna Subedi
**Blood:** 0.0.23 · **Rust:** 1.101.0 · **C++:** g++ 13.3
**Machine:** Shared Ubuntu 24.04 VM, Linux x86-64 (AMD EPYC 9D25 for robot, trig, control; AMD EPYC 7D13 for chain, A/A)

## Summary

Blood is not faster than Rust on this workload yet. Optimized Blood is
18% slower than optimized Rust. Three ablation experiments isolate the
weakness precisely:

- Without trigonometry, Blood is at parity with Rust (paired ratio
  0.98x). Blood's code generation is not the problem.
- Isolated trigonometry throughput is only 3% slower in Blood (1.03x).
- Trig latency in a serial dependency chain is 39% slower in Blood
  (1.39x). The full simulation gap (1.19x paired) sits between the two
  extremes because each joint's forward kinematics feeds the next joint,
  exposing part of its trig latency on the critical path.

## Workload

128 six-joint robot arms, 10,000 physics steps each, 1 ms timestep,
7.68 million joint-steps. Per joint per step: sinusoidal target
trajectory, PD control, gravity torque, viscous damping, joint inertia,
semi-implicit Euler integration, joint limits, forward kinematics, and
an obstacle collision check on the end effector.

Every implementation prints the identical result, so all of them do the
same work:

```text
arms=128 steps=10000 checksum=1291680375058 collisions=68041
```

Full equations, constants, CLI grammar, and caps are in
[SPEC.md](SPEC.md). The model is robot-shaped math for benchmarking, not
validated dynamics for a physical robot.

## Results: robot simulation

CPU time, median of 10 rounds, bootstrap 95% confidence intervals.
Ratios compare the same variant.

| Implementation | CPU median | 95% CI | vs Rust, same variant |
|---|---:|---|---:|
| Blood naive | 0.816s | 0.814-0.834 | 1.48x |
| Rust naive | 0.550s | 0.546-0.585 | 1.00x |
| C++ naive | 0.571s | 0.561-0.579 | 1.04x |
| Blood optimized | 0.652s | 0.644-0.666 | 1.18x |
| Rust optimized | 0.552s | 0.542-0.564 | 1.00x |
| C++ optimized | 0.547s | 0.535-0.555 | 0.99x |

Paired per-round ratios vs Rust optimized: Blood naive 1.49x
(1.45-1.52), Blood optimized 1.19x (1.15-1.20), C++ optimized 0.99x
(0.96-1.01).

Naive variant: flat state vectors, step-major loop, separate `sin`/`cos`.
Optimized variant: per-arm fixed arrays, arm-major loop, `sin_cos`.
Optimization cut Blood's time by 20%; Rust's median barely moved,
suggesting its compiler was already doing equivalent work.

![Benchmark chart](assets/benchmark-chart.png)

## Ablation 1: trigonometry only

The optimized variant's trig pattern in isolation: two `sin_cos` calls
and one `cos` per iteration, 10,000,000 iterations, angles in [0, 20).
No simulation logic. All three print the identical checksum
`2425266972635`.

| Implementation | CPU median | 95% CI | Paired ratio vs Rust |
|---|---:|---|---:|
| Blood | 0.678s | 0.663-0.703 | 1.03x (1.02-1.05) |
| Rust | 0.657s | 0.643-0.675 | 1.00x |
| C++ | 0.649s | 0.642-0.682 | 0.99x (0.96-1.03) |

Blood's raw trig throughput is close to Rust/glibc. This ruled out the
first explanation for the simulation gap.

## Ablation 2: trig-free control simulation

The optimized simulation with every trig call replaced by an identical
cheap polynomial approximation in Blood and Rust. Same structure, same
dependency chain, no trig. Both print the identical checksum
`1291791763378`, collisions `68230`.

| Implementation | CPU median | 95% CI | Paired ratio vs Rust |
|---|---:|---|---:|
| Blood | 0.385s | 0.382-0.403 | 0.98x (0.95-1.03) |
| Rust | 0.394s | 0.386-0.416 | 1.00x |

Blood is at parity. Its compiler generates simulation code as fast as
Rust's.

## Ablation 3: dependent-chain trig latency

Same trig pattern, but each iteration's angle depends on the previous
iteration's trig result, like joint-by-joint forward kinematics.
10,000,000 iterations, identical checksum `2052016218996` in all three
languages. Measured in a separate session on AMD EPYC 7D13 (higher load;
see receipt), so compare the within-receipt paired ratio rather than raw
seconds against the 9D25 runs.

| Implementation | CPU median | 95% CI | Paired ratio vs Rust |
|---|---:|---|---:|
| Blood | 1.328s | 1.316-1.354 | 1.39x (1.37-1.41) |
| Rust | 0.963s | 0.931-0.987 | 1.00x |
| C++ | 0.950s | 0.942-1.002 | 1.01x (0.99-1.02) |

This is the mechanism, measured directly: Blood trig latency in a
serial chain is about 39% higher, while throughput is only 3% behind.
The robot simulation sits between the two extremes (1.19x) because
only part of its trig is on the critical path.

## Controls: A/A noise floor and scaling

- **A/A control:** the Rust optimized binary timed against itself under
  two labels gives paired ratio 1.00x (0.98-1.01) on AMD EPYC 7D13. The
  harness does not manufacture gaps.
- **Scaling:** Blood/Rust optimized ratio is 1.17x at 32 arms, 1.16x at
  128 arms, and 1.13x at 512 arms (10,000 steps each, run immediately
  after the A/A session under higher load; its schema v1 receipt does
  not record CPU model). Startup at 1x1 is equal (0.004s both), so the
  gap is not process startup.

## Interpretation

| Experiment | Blood | Rust | Paired ratio |
|---|---:|---:|---:|
| Robot simulation, optimized | 0.652s | 0.552s | 1.19x |
| Trig microbenchmark only | 0.678s | 0.657s | 1.03x |
| Dependent-chain trig latency | 1.328s | 0.963s | 1.39x |
| Simulation without trig | 0.385s | 0.394s | 0.98x |

The weakness is specific and now measured three ways: trig throughput
1.03x, trig latency in a serial chain 1.39x, simulation 1.19x, and
parity without trig. In the simulation, joint *j* cannot start until
joint *j-1* finishes its forward kinematics, so trig latency is exposed
on the critical path. Whether the latency comes from the math
algorithm, call overhead, or lack of inlining needs profiler or
compiler-internals data; this benchmark isolates where, not which
instruction.

Context: Anomaly's own
[blood-benchmarks](https://github.com/anomalyco/blood-benchmarks)
reports a similar pattern in tight floating-point kernels, including
0.83x vs clang-23 on spectral-norm in its v0.0.17 receipts. Our result
is consistent with that, and adds the trig-specific isolation.

Rust and C++ binaries import `sincos` and `cos` from glibc. Blood
binaries import no trig symbols; the trig is built in. Dynamic imports
are recorded per binary in the receipts.

Binary size, stripped: Blood optimized 133 KB, Rust optimized 346 KB,
C++ optimized 14 KB.

## Method

| Item | Setting |
|---|---|
| Rounds | 1 warmup + 10 measured per implementation |
| Order | rotating order with alternating reversal |
| Metric | CPU time (wait4 rusage), median, bootstrap 95% CI |
| Comparisons | paired per-round ratios with bootstrap CIs |
| Affinity | pinned to one allowed CPU, recorded in receipt |
| Parity | exact stdout match every run; identical across languages |
| CLI | identical grammar/caps, exit 2 on invalid input, fuzz-tested |
| Optimization | Blood `--release --opt 3`, Rust `-C opt-level=3`, C++ `-O3` |
| Fairness | Rust overflow checks on (Blood keeps them); C++ FP contraction off; native CPU for all; no LTO, unsafe, FFI, or intrinsics |
| Pins | Blood and Rust versions enforced by `make build` |

Full reasoning and threats to validity are in
[METHODOLOGY.md](METHODOLOGY.md).

## Checked: does LTO fix it?

No. With `--lto full` for Blood and `-C lto=fat` for Rust (wall median
of 5, same session, identical checksums), chain latency moved from
1.194s to 1.163s for Blood and 0.847s to 0.844s for Rust; the robot
simulation moved from 0.646s to 0.636s for Blood and 0.537s to 0.546s
for Rust. LTO buys Blood about 1.5-2.6%. The gap remains. This was a
spot check, not a receipt-grade run, and headline numbers stay
no-LTO for all languages.

## Limitations

- One workload family, trig-heavy by design. Nothing here measures
  allocation, I/O, parsing, or compile-time speed.
- Shared cloud VM, not bare metal. Small gaps (Rust vs C++ variants)
  should be read as tied. The Blood gaps are far above that floor.
- Blood 0.0.23 is early pre-alpha, first released 2026-12-22, with no
  backward compatibility before 1.0. These numbers expire quickly.
- Linux x86-64 only for reproduction.

## Reproduce

```sh
pip install -r requirements.txt
make reproduce        # test + robot bench + chart
make bench-trig       # trig ablation
make bench-control    # trig-free control ablation
make bench-chain      # dependent-chain trig latency
make bench-aa         # A/A noise control
make scaling          # ratio across workload sizes
make animate          # verified trajectory animation
```

Each run writes a timestamped receipt under `results/<date>/` with raw
timings, environment, git commit, binary hashes, stripped sizes, build
flags, and dynamic trig imports. Committed receipts for this report:

- `results/2026-12-26/receipt-2026-12-26T000555Z.json`
- `results/2026-12-26/trig-receipt-2026-12-26T000704Z.json`
- `results/2026-12-26/control-receipt-2026-12-26T000735Z.json`
- `results/2026-12-26/chain-receipt-2026-12-26T002620Z.json`
- `results/2026-12-26/aa-receipt-2026-12-26T002718Z.json`
- `results/2026-12-26/scaling-receipt-2026-12-26T002734Z.json`

## Conclusion

Blood's compiler is already in Rust's class for simulation code, four
days after first release. The one measured weakness is trig latency in
dependency chains. Fix that, and this benchmark flips to parity.
