#include <frameviz/viz.hpp>
#include <iostream>
#include <vector>

int main() {
    auto viz = frameviz::Viz::open();
    viz->addBox({1, 0.4f, 0.6f});
    viz->setView("top");
    auto pose = viz->getCameraPose();
    std::cout << "eye X " << pose.eye[0] << std::endl;
    std::cout << viz->getCameraControls() << std::endl;
    std::cout << viz->getViewConfig() << std::endl;
    std::cin.get();
    viz->close();
}
