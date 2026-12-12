#include <frameviz/viz.hpp>
#include <iostream>
#include <vector>

int main() {
    auto viz = frameviz::Viz::open();
    std::vector<float> xyz{-0.5f, 0, 0, 0, 0, 0, 0.5f, 0, 0};
    viz->addPoints(xyz, frameviz::Color{0, 0, 1}, 16);
    viz->setPickConfig({{"enabled", true}, {"mode", "point"}, {"button", 0},
                        {"ctrl_modifier", false}, {"point_threshold", 0.1}});
    std::cout << viz->getPickConfig() << std::endl;
    viz->onEvent("picked", [](const frameviz::json &e) {
        std::cout << e << std::endl;
    });
    std::cin.get();
    viz->close();
}
