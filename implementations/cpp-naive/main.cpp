// Six-joint robot arm simulation, C++ reference implementation (naive
// variant: flat state vectors, separate sin/cos calls).
//
// Model, per arm and per 1 ms step: sinusoidal joint targets, PD control,
// gravity torque, viscous damping, semi-implicit Euler integration, joint
// limits, forward kinematics, and an obstacle collision check on the end
// effector. The checksum accumulates end-effector position over every step,
// so two implementations agree only if they do the same work. Constants
// and equations are specified in SPEC.md at the repository root.
//
// Usage: [ARMS] [STEPS]   (defaults: 128 arms, 10000 steps)

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <utility>
#include <vector>

namespace {

constexpr std::size_t kJoints = 6;
constexpr double kDt = 0.001;
constexpr double kGravity = 9.81;
constexpr double kKp = 38.0;
constexpr double kKd = 4.5;
constexpr double kDamping = 0.18;
constexpr double kJointLimit = 2.6;
constexpr double kObstacleX = 1.25;
constexpr double kObstacleY = 0.65;
constexpr double kObstacleR2 = 0.04;
constexpr double kLink[kJoints] = {0.40, 0.35, 0.30, 0.22, 0.16, 0.10};
constexpr double kMass[kJoints] = {2.40, 1.90, 1.45, 0.95, 0.60, 0.35};
constexpr double kInertia[kJoints] = {0.42, 0.31, 0.22, 0.13, 0.07, 0.03};
constexpr double kAmp[kJoints] = {0.90, 0.75, 0.65, 0.55, 0.45, 0.35};
constexpr double kFreq[kJoints] = {0.70, 0.90, 1.10, 1.35, 1.60, 1.90};

std::pair<std::int64_t, std::uint64_t> simulate(std::size_t arms,
                                                std::size_t steps) {
    std::vector<double> q(arms * kJoints, 0.0);
    std::vector<double> qd(arms * kJoints, 0.0);
    for (std::size_t arm = 0; arm < arms; ++arm) {
        for (std::size_t j = 0; j < kJoints; ++j) {
            const std::size_t seed = (arm * 7 + j * 13) % 17;
            q[arm * kJoints + j] = (static_cast<double>(seed) - 8.0) * 0.01;
        }
    }
    double acc = 0.0;
    std::uint64_t collisions = 0;
    for (std::size_t step = 0; step < steps; ++step) {
        const double t = static_cast<double>(step) * kDt;
        for (std::size_t arm = 0; arm < arms; ++arm) {
            const std::size_t base = arm * kJoints;
            const double phase = static_cast<double>(arm) * 0.013;
            double cumulative = 0.0;
            double x = 0.0;
            double y = 0.0;
            for (std::size_t j = 0; j < kJoints; ++j) {
                const std::size_t idx = base + j;
                const double angle =
                    kFreq[j] * t + phase + static_cast<double>(j) * 0.7;
                const double target = kAmp[j] * std::sin(angle);
                const double target_vel = kAmp[j] * kFreq[j] * std::cos(angle);
                const double err = target - q[idx];
                const double torque =
                    kKp * err + kKd * (target_vel - qd[idx]) -
                    kGravity * kMass[j] * kLink[j] * 0.5 *
                        std::cos(cumulative + q[idx]) -
                    kDamping * qd[idx];
                const double qdd = torque / kInertia[j];
                qd[idx] = qd[idx] + qdd * kDt;
                q[idx] = q[idx] + qd[idx] * kDt;
                if (q[idx] > kJointLimit) {
                    q[idx] = kJointLimit;
                    qd[idx] = 0.0;
                }
                if (q[idx] < -kJointLimit) {
                    q[idx] = -kJointLimit;
                    qd[idx] = 0.0;
                }
                cumulative = cumulative + q[idx];
                x = x + kLink[j] * std::cos(cumulative);
                y = y + kLink[j] * std::sin(cumulative);
            }
            const double dx = x - kObstacleX;
            const double dy = y - kObstacleY;
            if (dx * dx + dy * dy < kObstacleR2) {
                collisions = collisions + 1;
            }
            acc = acc + x * 1.0000001 + y * 0.9999999;
        }
    }
    return {static_cast<std::int64_t>(acc * 1000000.0), collisions};
}

// Strict positive-integer parse: rejects signs, trailing junk, and overflow,
// matching the Rust and Blood implementations.
// CLI grammar (SPEC.md): ASCII digits only, value in 1..=max.
bool parse_positive(const char *raw, std::size_t max, std::size_t &value) {
    if (raw[0] == '\0') {
        return false;
    }
    std::size_t parsed = 0;
    for (const char *p = raw; *p != '\0'; ++p) {
        if (*p < '0' || *p > '9') {
            return false;
        }
        parsed = parsed * 10 + static_cast<std::size_t>(*p - '0');
        if (parsed > max) {
            return false;
        }
    }
    if (parsed == 0) {
        return false;
    }
    value = parsed;
    return true;
}

}  // namespace

int main(int argc, char **argv) {
    if (argc > 3) {
        std::fprintf(stderr, "error: expected at most ARMS and STEPS\n");
        return 2;
    }
    std::size_t arms = 128;
    std::size_t steps = 10000;
    if ((argc > 1 && !parse_positive(argv[1], 100000, arms)) ||
        (argc > 2 && !parse_positive(argv[2], 1000000, steps)) ||
        arms > 100000000 / steps) {
        std::fprintf(stderr, "error: ARMS and STEPS must be positive "
                             "integers within range\n");
        return 2;
    }
    const auto [checksum, collisions] = simulate(arms, steps);
    std::printf("arms=%zu steps=%zu checksum=%lld collisions=%llu\n", arms,
                steps, static_cast<long long>(checksum),
                static_cast<unsigned long long>(collisions));
    return 0;
}
