#pragma once
#include <chrono>

namespace frameviz::tools::detail {
struct Playback {
    using Clock = std::chrono::steady_clock;
    Clock::time_point start{};
    double origin = 0, rate = 1;

    double at(Clock::time_point now) const {
        return origin + std::chrono::duration<double>(now-start).count()*rate;
    }
    void setRate(double next, Clock::time_point now) {
        origin = at(now);
        start = now;
        rate = next;
    }
};
}
