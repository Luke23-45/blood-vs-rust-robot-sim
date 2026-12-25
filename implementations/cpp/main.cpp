// Six-joint robot arm simulation, C++ reference implementation.
//
// Model, per arm and per 1 ms step: sinusoidal joint targets, PD control,
// gravity torque, viscous damping, semi-implicit Euler integration, joint
// limits, forward kinematics, and an obstacle collision check on the end
// effector. The checksum accumulates end-effector position over every step,
// so two implementations agree only if they do the same work.
//
// Usage: robot-cpp [ARMS] [STEPS]   (defaults: 512 arms, 20000 steps)

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <vector>

static void simulate(std::size_t arms, std::size_t steps, std::int64_t &checksum, std::uint64_t &collisions) {
    const std::size_t joints = 6;
    const double dt = 0.001;
    const double gravity = 9.81;
    const double kp = 38.0;
    const double kd = 4.5;
    const double damping = 0.18;
    const double joint_limit = 2.6;
    const double obstacle_x = 1.25;
    const double obstacle_y = 0.65;
    const double obstacle_r2 = 0.04;
    const double link[6] = {0.40, 0.35, 0.30, 0.22, 0.16, 0.10};
    const double mass[6] = {2.40, 1.90, 1.45, 0.95, 0.60, 0.35};
    const double inertia[6] = {0.42, 0.31, 0.22, 0.13, 0.07, 0.03};
    const double amp[6] = {0.90, 0.75, 0.65, 0.55, 0.45, 0.35};
    const double freq[6] = {0.70, 0.90, 1.10, 1.35, 1.60, 1.90};
    std::vector<double> q(arms * joints, 0.0);
    std::vector<double> qd(arms * joints, 0.0);
    for (std::size_t arm = 0; arm < arms; arm++) {
        for (std::size_t j = 0; j < joints; j++) {
            std::size_t seed = (arm * 7 + j * 13) % 17;
            q[arm * joints + j] = ((double)seed - 8.0) * 0.01;
        }
    }
    double acc = 0.0;
    collisions = 0;
    for (std::size_t step = 0; step < steps; step++) {
        double t = (double)step * dt;
        for (std::size_t arm = 0; arm < arms; arm++) {
            std::size_t base = arm * joints;
            double phase = (double)arm * 0.013;
            double cumulative = 0.0;
            double x = 0.0;
            double y = 0.0;
            for (std::size_t j = 0; j < joints; j++) {
                std::size_t idx = base + j;
                double angle = freq[j] * t + phase + (double)j * 0.7;
                double target = amp[j] * std::sin(angle);
                double target_vel = amp[j] * freq[j] * std::cos(angle);
                double err = target - q[idx];
                double torque = kp * err + kd * (target_vel - qd[idx])
                    - gravity * mass[j] * link[j] * 0.5 * std::cos(cumulative + q[idx])
                    - damping * qd[idx];
                double qdd = torque / inertia[j];
                qd[idx] = qd[idx] + qdd * dt;
                q[idx] = q[idx] + qd[idx] * dt;
                if (q[idx] > joint_limit) { q[idx] = joint_limit; qd[idx] = 0.0; }
                if (q[idx] < -joint_limit) { q[idx] = -joint_limit; qd[idx] = 0.0; }
                cumulative = cumulative + q[idx];
                x = x + link[j] * std::cos(cumulative);
                y = y + link[j] * std::sin(cumulative);
            }
            double dx = x - obstacle_x;
            double dy = y - obstacle_y;
            if (dx * dx + dy * dy < obstacle_r2) collisions = collisions + 1;
            acc = acc + x * 1.0000001 + y * 0.9999999;
        }
    }
    checksum = (std::int64_t)(acc * 1000000.0);
}

int main(int argc, char **argv) {
    std::size_t arms = argc > 1 ? (std::size_t)std::strtoull(argv[1], nullptr, 10) : 512;
    std::size_t steps = argc > 2 ? (std::size_t)std::strtoull(argv[2], nullptr, 10) : 20000;
    if (arms == 0 || steps == 0) {
        std::fprintf(stderr, "error: ARMS and STEPS must be positive integers\n");
        return 2;
    }
    std::int64_t checksum;
    std::uint64_t collisions;
    simulate(arms, steps, checksum, collisions);
    std::printf("arms=%zu steps=%zu checksum=%lld collisions=%llu\n", arms, steps,
                (long long)checksum, (unsigned long long)collisions);
    return 0;
}
