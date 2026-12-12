#include <frameviz/viz.hpp>
#include <iostream>
#include <vector>

int main() {
    auto viz = frameviz::Viz::connect();
    auto state = viz->getDisplayState();
    std::vector<frameviz::Handle> matches;
    for (const auto& item : state.at("objects")) {
        if (item.at("name") == "handoff-box") {
            matches.push_back(item.at("handle").get<frameviz::Handle>());
        }
    }
    if (matches.size() != 1) {
        std::cerr << "Expected exactly one handoff-box.\n";
        return 1;
    }
    auto box = matches.front();
    viz->setTransform(box, {1, 0, 0.25f}, {0, 0, 0, 1});
    viz->setColor(box, {1, 0.42f, 0.04f});
    viz->close();
}
