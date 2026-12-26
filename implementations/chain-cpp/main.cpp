// Dependent-chain trig latency benchmark, C++ implementation.
//
// Ablation for the robot simulation: same trig pattern per iteration as
// the trig microbenchmark, but each iteration's angle depends on the
// previous iteration's trig result, like joint-by-joint forward
// kinematics. This measures latency on the dependency chain.
//
// Usage: [ITERATIONS]   (default: 10000000)

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>

namespace {

std::int64_t run(std::uint64_t iterations) {
    double acc = 0.0;
    double a = 0.5;
    for (std::uint64_t i = 0; i < iterations; ++i) {
        double s = 0.0;
        double c = 0.0;
        ::sincos(a, &s, &c);
        double s2 = 0.0;
        double c2 = 0.0;
        ::sincos(a * 0.7 + s * 0.01, &s2, &c2);
        acc = acc + s * 1.0000001 + c * 0.9999999 + s2 + c2 +
              std::cos(a + 0.3 + s2 * 0.01);
        a = a + 0.001 + s * 0.0001;
        if (a > 20.0) {
            a = a - 20.0;
        }
    }
    return static_cast<std::int64_t>(acc * 1000000.0);
}

}  // namespace

int main(int argc, char **argv) {
    if (argc > 2) {
        std::fprintf(stderr, "error: expected at most ITERATIONS\n");
        return 2;
    }
    std::uint64_t iterations = 10000000;
    if (argc > 1) {
        std::uint64_t parsed = 0;
        bool ok = argv[1][0] != '\0';
        for (const char *p = argv[1]; ok && *p != '\0'; ++p) {
            if (*p < '0' || *p > '9') {
                ok = false;
                break;
            }
            parsed = parsed * 10 + static_cast<std::uint64_t>(*p - '0');
            if (parsed > 1000000000ULL) {
                ok = false;
            }
        }
        if (!ok || parsed == 0) {
            std::fprintf(stderr, "error: ITERATIONS must be a positive "
                                 "integer within range\n");
            return 2;
        }
        iterations = parsed;
    }
    std::printf("iterations=%llu checksum=%lld\n",
                static_cast<unsigned long long>(iterations),
                static_cast<long long>(run(iterations)));
    return 0;
}
