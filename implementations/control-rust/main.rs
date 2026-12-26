//! Trig-free control simulation, Rust implementation.
//!
//! Identical to the optimized robot simulation except every trig call is
//! replaced by the same cheap polynomial approximation in both languages.
//! If Blood's gap survives without trig, trig was never the cause.
//!
//! Model as the optimized robot simulation, except every trig call
//! (sinusoidal targets, gravity, forward kinematics) uses the polynomial
//! approximation below. Per arm and per 1 ms step: PD control,
//! gravity torque, viscous damping, semi-implicit Euler integration, joint
//! limits, forward kinematics, and an obstacle collision check on the end
//! effector. The checksum accumulates end-effector position over every step,
//! so two implementations agree only if they do the same work.
//!
//! Usage: [ARMS] [STEPS]   (defaults: 128 arms, 10000 steps)

use std::env;

fn sin_approx(a: f64) -> f64 {
    let x = a - 6.283185307179586 * (a / 6.283185307179586 + 0.5).floor();
    let x2 = x * x;
    x * (1.0 + x2 * (-0.16666666666666666
        + x2 * (0.008333333333333333
        + x2 * (-0.0001984126984126984
        + x2 * 0.0000027557319223985893))))
}

fn sin_cos_approx(a: f64) -> (f64, f64) {
    (sin_approx(a), sin_approx(a + 1.5707963267948966))
}

fn cos_approx(a: f64) -> f64 {
    sin_approx(a + 1.5707963267948966)
}

fn simulate(arms: usize, steps: usize) -> (i64, u64) {
    let dt: f64 = 0.001;
    let gravity: f64 = 9.81;
    let kp: f64 = 38.0;
    let kd: f64 = 4.5;
    let damping: f64 = 0.18;
    let joint_limit: f64 = 2.6;
    let obstacle_x: f64 = 1.25;
    let obstacle_y: f64 = 0.65;
    let obstacle_r2: f64 = 0.04;
    let link: [f64; 6] = [0.40, 0.35, 0.30, 0.22, 0.16, 0.10];
    let mass: [f64; 6] = [2.40, 1.90, 1.45, 0.95, 0.60, 0.35];
    let inertia: [f64; 6] = [0.42, 0.31, 0.22, 0.13, 0.07, 0.03];
    let amp: [f64; 6] = [0.90, 0.75, 0.65, 0.55, 0.45, 0.35];
    let freq: [f64; 6] = [0.70, 0.90, 1.10, 1.35, 1.60, 1.90];
    let mut acc: f64 = 0.0;
    let mut collisions: u64 = 0;
    for arm in 0..arms {
        let mut q: [f64; 6] = [0.0; 6];
        let mut qd: [f64; 6] = [0.0; 6];
        for j in 0..6 {
            let seed: usize = (arm * 7 + j * 13) % 17;
            q[j] = (seed as f64 - 8.0) * 0.01;
        }
        let phase: f64 = arm as f64 * 0.013;
        for step in 0..steps {
            let t: f64 = step as f64 * dt;
            let mut cumulative: f64 = 0.0;
            let mut x: f64 = 0.0;
            let mut y: f64 = 0.0;
            for j in 0..6 {
                let angle: f64 = freq[j] * t + phase + j as f64 * 0.7;
                let (s, c) = sin_cos_approx(angle);
                let target: f64 = amp[j] * s;
                let target_vel: f64 = amp[j] * freq[j] * c;
                let err: f64 = target - q[j];
                let torque: f64 = kp * err + kd * (target_vel - qd[j])
                    - gravity * mass[j] * link[j] * 0.5 * cos_approx(cumulative + q[j])
                    - damping * qd[j];
                let qdd: f64 = torque / inertia[j];
                qd[j] = qd[j] + qdd * dt;
                q[j] = q[j] + qd[j] * dt;
                if q[j] > joint_limit {
                    q[j] = joint_limit;
                    qd[j] = 0.0;
                }
                if q[j] < -joint_limit {
                    q[j] = -joint_limit;
                    qd[j] = 0.0;
                }
                cumulative = cumulative + q[j];
                let (cs, cc) = sin_cos_approx(cumulative);
                x = x + link[j] * cc;
                y = y + link[j] * cs;
            }
            let dx: f64 = x - obstacle_x;
            let dy: f64 = y - obstacle_y;
            if dx * dx + dy * dy < obstacle_r2 {
                collisions = collisions + 1;
            }
            acc = acc + x * 1.0000001 + y * 0.9999999;
        }
    }
    let checksum: i64 = (acc * 1000000.0) as i64;
    (checksum, collisions)
}

/// CLI grammar (SPEC.md): ASCII digits only, value in 1..=max.
fn parse_arg(raw: &std::ffi::OsStr, max: usize) -> Option<usize> {
    let bytes = raw.as_encoded_bytes();
    if bytes.is_empty() {
        return None;
    }
    let mut value: usize = 0;
    for &b in bytes {
        if !b.is_ascii_digit() {
            return None;
        }
        value = value.checked_mul(10)?.checked_add((b - b'0') as usize)?;
        if value > max {
            return None;
        }
    }
    if value == 0 {
        None
    } else {
        Some(value)
    }
}

fn main() {
    let args: Vec<std::ffi::OsString> = env::args_os().collect();
    if args.len() > 3 {
        eprintln!("error: expected at most ARMS and STEPS");
        std::process::exit(2);
    }
    let arms = match args.get(1) {
        None => 128,
        Some(raw) => match parse_arg(raw, 100_000) {
            Some(value) => value,
            None => {
                eprintln!(
                    "error: ARMS and STEPS must be positive integers within range"
                );
                std::process::exit(2);
            }
        },
    };
    let steps = match args.get(2) {
        None => 10000,
        Some(raw) => match parse_arg(raw, 1_000_000) {
            Some(value) => value,
            None => {
                eprintln!(
                    "error: ARMS and STEPS must be positive integers within range"
                );
                std::process::exit(2);
            }
        },
    };
    if arms > 100_000_000 / steps {
        eprintln!(
            "error: ARMS and STEPS must be positive integers within range"
        );
        std::process::exit(2);
    }
    let (checksum, collisions) = simulate(arms, steps);
    println!(
        "arms={} steps={} checksum={} collisions={}",
        arms, steps, checksum, collisions
    );
}

#[cfg(test)]
mod tests {
    use super::{parse_arg, simulate};

    #[test]
    fn small_simulation_is_deterministic() {
        assert_eq!(simulate(4, 100), simulate(4, 100));
    }

    #[test]
    fn parse_grammar() {
        use std::ffi::OsStr;
        assert_eq!(parse_arg(OsStr::new("128"), 100_000), Some(128));
        assert_eq!(parse_arg(OsStr::new("007"), 100_000), Some(7));
        assert_eq!(parse_arg(OsStr::new("+4"), 100_000), None);
        assert_eq!(parse_arg(OsStr::new(" 4"), 100_000), None);
        assert_eq!(parse_arg(OsStr::new(""), 100_000), None);
        assert_eq!(parse_arg(OsStr::new("0"), 100_000), None);
        assert_eq!(parse_arg(OsStr::new("100001"), 100_000), None);
    }

    #[test]
    fn known_checksum() {
        // Cross-checked against the Blood control implementation.
        assert_eq!(simulate(4, 100), (665196513, 1));
    }
}
