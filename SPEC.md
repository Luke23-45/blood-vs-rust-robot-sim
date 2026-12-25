# Simulation specification

The single source of truth every implementation follows. Constants are
duplicated in each implementation file because the benchmark compares
self-contained programs, but they must match this table exactly; the parity
gate (`make verify`) fails if any implementation drifts.

## Model

Planar six-joint arm, simulated per arm with a 1 ms timestep (`dt = 0.001`).
This is robot-shaped math for benchmarking, not validated dynamics for a
physical robot: gains are identical across joints, gravity uses the
cumulative angle built from already-updated joints, and collision tests
only the end-effector point against a circle. Every implementation makes
the same simplifications, which is what the comparison requires.

Per joint `j`, per step, with time `t` and per-arm phase `arm * 0.013`:

```text
angle       = freq[j] * t + phase + j * 0.7
target      = amp[j] * sin(angle)
target_vel  = amp[j] * freq[j] * cos(angle)
torque      = kp * (target - q[j]) + kd * (target_vel - qd[j])
              - gravity * mass[j] * link[j] * 0.5 * cos(cumulative + q[j])
              - damping * qd[j]
qd[j]      += (torque / inertia[j]) * dt
q[j]       += qd[j] * dt
q[j]        = clamp(q[j], -joint_limit, joint_limit)  (velocity zeroed on clamp)
cumulative += q[j]
x          += link[j] * cos(cumulative)
y          += link[j] * sin(cumulative)
```

After all joints: a collision is counted when the end effector `(x, y)` is
within the obstacle circle, and the checksum accumulator adds
`x * 1.0000001 + y * 0.9999999`. The near-1 weights keep both coordinates
contributing at full precision while making an x/y swap detectable in the
truncated checksum. The reported checksum is `trunc(acc * 1e6)`.

Initial joint angles are deterministic: `((arm * 7 + j * 13) % 17 - 8) * 0.01`,
velocities zero. No randomness anywhere, so every run is reproducible.

## Constants

| Constant | Value |
|---|---|
| joints | 6 |
| dt | 0.001 s |
| gravity | 9.81 |
| kp / kd | 38.0 / 4.5 |
| damping | 0.18 |
| joint_limit | 2.6 rad |
| obstacle center | (1.25, 0.65) |
| obstacle radius squared | 0.04 |
| link | 0.40, 0.35, 0.30, 0.22, 0.16, 0.10 |
| mass | 2.40, 1.90, 1.45, 0.95, 0.60, 0.35 |
| inertia | 0.42, 0.31, 0.22, 0.13, 0.07, 0.03 |
| amp | 0.90, 0.75, 0.65, 0.55, 0.45, 0.35 |
| freq | 0.70, 0.90, 1.10, 1.35, 1.60, 1.90 |

## Variants

- **naive** (Blood, Rust, C++): flat state vectors for all arms, step-major
  loop, separate `sin`/`cos` calls. Checksum accumulates step-major.
- **optimized** (Blood, Rust): per-arm fixed `[f64; 6]` state, arm-major
  loop, `sin_cos`. Checksum accumulates arm-major.

Accumulation order therefore differs between variants. Floating-point
addition is not associative, so checksum agreement across variants is
agreement at the truncated resolution, verified by the parity gate on
every run, not a structural guarantee.

## CLI contract

```text
[ARMS] [STEPS]        defaults: 128 arms, 10000 steps
```

Output, one line: `arms=<n> steps=<n> checksum=<n> collisions=<n>`.
Invalid input (zero, negative, non-numeric, trailing junk, extra
arguments) exits with code 2 and an error on stderr in every
implementation. `harness/verify.py` tests all of these.
