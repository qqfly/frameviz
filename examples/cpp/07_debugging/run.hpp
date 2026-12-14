#pragma once
#include "example_interrupt.hpp"
#include <frameviz/viz.hpp>
#include <string_view>

namespace frameviz::example {

// Keep the owner alive for another SDK to connect. Only tests and embedded
// viewers need --no-window. Normal runs use the default desktop preference.
template<class Build>
int run(int argc, char **argv, const char *title, Build build) {
    if (argc > 2 || (argc == 2 && std::string_view(argv[1]) != "--no-window")) {
        std::cerr << "Usage: " << argv[0] << " [--no-window]\n";
        return 2;
    }
    const Interrupt interrupt;
    auto viz = Viz::open("", title, 1100, 720, true, std::nullopt, argc == 2 ? 0 : 2);
    build(*viz);
    std::cout << "View " << viz->viewId() << " | Enter or Ctrl+C to exit." << std::endl;
    if (!interrupt.waitForEnter(*viz)) return 130;
    viz->close();
    return 0;
}

}  // namespace frameviz::example
