# Blood vs Rust vs C++: Robot Arm Simulation Benchmark

**Date:** 2026-12-26 (UTC)
**Author:** Krishna Subedi
**Blood:** 0.0.23 · **Rust:** 1.101.0 · **C++:** g++ 13.3
**Machine:** Shared Ubuntu 24.04 VM, AMD EPYC 9D25, Linux x86-64

## Summary

Blood is not faster than Rust on this workload yet. Optimized Blood is
18% slower than optimized Rust. Two ablation experiments isolate the
weakness precisely:

- Without trigonometry, Blood is at parity with Rust (paired ratio
  0.98x). Blood's code generation is not the problem.
- Isolated trigonometry throughput is only 3% slower in Blood (1.03x).
- The full simulation gap (1.19x paired) is therefore trig cost inside
  the dependency chain: each joint's forward kinematics feeds the next
  joint, so trig latency cannot pipeline away.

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

## Interpretation

| Experiment | Blood | Rust | Paired ratio |
|---|---:|---:|---:|
| Robot simulation, optimized | 0.652s | 0.552s | 1.19x |
| Trig microbenchmark only | 0.678s | 0.657s | 1.03x |
| Simulation without trig | 0.385s | 0.394s | 0.98x |

The weakness is specific: trig cost inside a dependency chain. In the
simulation, joint *j* cannot start until joint *j-1* finishes its
forward kinematics, so each trig call's latency is exposed. In the
microbenchmark, calls are independent and pipeline. A 3% throughput gap
becoming an 18% simulation gap is consistent with higher trig latency,
call overhead, or lack of inlining in Blood's built-in trig.
Distinguishing those needs profiler or compiler-internals data.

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
make animate          # verified trajectory animation
```

Each run writes a timestamped receipt under `results/<date>/` with raw
timings, environment, git commit, binary hashes, stripped sizes, build
flags, and dynamic trig imports. Committed receipts for this report:

- `results/2026-12-26/receipt-2026-12-26T000555Z.json`
- `results/2026-12-26/trig-receipt-2026-12-26T000704Z.json`
- `results/2026-12-26/control-receipt-2026-12-26T000735Z.json`

## Conclusion

Blood's compiler is already in Rust's class for simulation code, four
days after first release. The one measured weakness is trig latency in
dependency chains. Fix that, and this benchmark flips to parity.
