//! Trigonometry microbenchmark, Rust implementation.
//!
//! Ablation for the robot simulation: the same trig pattern per iteration
//! (two `sin_cos` calls and one `cos`, base angles in [0, 20) radians), with
//! no simulation logic around it. If Blood's robot-sim gap is trig, it
//! should show up here in isolation; if it does not, the gap is elsewhere.
//!
//! Usage: [ITERATIONS]   (default: 10000000)

use std::env;

fn run(iterations: u64) -> i64 {
    let mut acc: f64 = 0.0;
    for i in 0..iterations {
        let a: f64 = (i % 100000) as f64 * 0.0002;
        let (s, c) = a.sin_cos();
        let (s2, c2) = (a * 0.7).sin_cos();
        acc = acc + s * 1.0000001 + c * 0.9999999 + s2 + c2 + (a + 0.3).cos();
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
