#include <frameviz/viz.hpp>
#include <iostream>
#include <vector>

int main() {
    auto viz = frameviz::Viz::open();
    auto box = viz->addBox();
    viz->setColor(box, {1, 0.65f, 0});
    viz->setAlpha(box, 0.45f);
    if (auto rgb = viz->getColor(box))
        std::cout << frameviz::json(*rgb) << " alpha " << viz->getAlpha(box) << '\n';
    std::cout << frameviz::json(viz->getTransformMatrix(box)) << std::endl;
    std::cin.get();
    viz->removeObjects({box});
    viz->close();
}
