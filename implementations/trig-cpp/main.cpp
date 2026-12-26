// Trigonometry microbenchmark, C++ implementation.
//
// Ablation for the robot simulation: the same trig pattern per iteration
// (two sincos calls and one cos, angles in the robot's range), with no
// simulation logic around it.
//
// Usage: [ITERATIONS]   (default: 10000000)

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>

namespace {

std::int64_t run(std::uint64_t iterations) {
    double acc = 0.0;
    for (std::uint64_t i = 0; i < iterations; ++i) {
        const double a = static_cast<double>(i % 100000) * 0.0002;
        double s = 0.0;
        double c = 0.0;
        ::sincos(a, &s, &c);
        double s2 = 0.0;
        double c2 = 0.0;
        ::sincos(a * 0.7, &s2, &c2);
        acc = acc + s * 1.0000001 + c * 0.9999999 + s2 + c2 +
              std::cos(a + 0.3);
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
