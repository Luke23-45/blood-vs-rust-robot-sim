//! Dependent-chain trig latency benchmark, Rust implementation.
//!
//! Ablation for the robot simulation: same trig pattern per iteration as
//! the trig microbenchmark, but each iteration's angle depends on the
//! previous iteration's trig result, like joint-by-joint forward
//! kinematics. Independent calls measure throughput; this measures the
//! latency that sits on the robot's dependency chain.
//!
//! Usage: [ITERATIONS]   (default: 10000000)

use std::env;

fn run(iterations: u64) -> i64 {
    let mut acc: f64 = 0.0;
    let mut a: f64 = 0.5;
    for _ in 0..iterations {
        let (s, c) = a.sin_cos();
        let (s2, c2) = (a * 0.7 + s * 0.01).sin_cos();
        acc = acc + s * 1.0000001 + c * 0.9999999 + s2 + c2
            + (a + 0.3 + s2 * 0.01).cos();
        a = a + 0.001 + s * 0.0001;
        if a > 20.0 {
            a = a - 20.0;
        }
    }
    (acc * 1000000.0) as i64
}

/// CLI grammar (SPEC.md): ASCII digits only, value in 1..=max.
fn parse_arg(raw: &std::ffi::OsStr, max: u64) -> Option<u64> {
    let bytes = raw.as_encoded_bytes();
    if bytes.is_empty() {
        return None;
    }
    let mut value: u64 = 0;
    for &b in bytes {
        if !b.is_ascii_digit() {
            return None;
        }
        value = value.checked_mul(10)?.checked_add((b - b'0') as u64)?;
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
    if args.len() > 2 {
        eprintln!("error: expected at most ITERATIONS");
        std::process::exit(2);
    }
    let iterations: u64 = match args.get(1) {
        None => 10000000,
        Some(raw) => match parse_arg(raw, 1_000_000_000) {
            Some(value) => value,
            None => {
                eprintln!(
                    "error: ITERATIONS must be a positive integer within range"
                );
                std::process::exit(2);
            }
        },
    };
    println!("iterations={} checksum={}", iterations, run(iterations));
}

#[cfg(test)]
mod tests {
    use super::run;

    #[test]
    fn deterministic() {
        assert_eq!(run(1000), run(1000));
        assert_ne!(run(1000), 0);
    }
}
