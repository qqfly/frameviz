#include <frameviz/viz.hpp>
#include <iostream>

#include <string>

int main(int argc, char** argv) {
    auto viz = frameviz::Viz::open("", "Environment", 960, 640, true, std::nullopt,
                                   frameviz::WindowMode::Manual);
    if (argc == 2 && std::string(argv[1]) == "--compare") {
        viz->addBox({.32f,.22f,.18f}, {0,0,0}, {0,0,0,1}, {.157f,.498f,.667f});
        viz->setCameraView({frameviz::CameraPose{{.45f,-.7f,.35f},{0,0,0},{0,0,1}}});
        std::cout << viz->getViewerUrl() << std::endl;
        for (auto mode : {"technical", "studio", "minimal"}) {
            viz->setEnvironment(mode);
            std::cout << mode << " - Enter to continue." << std::endl;
            std::cin.get();
        }
        return 0;
    }
    viz->addBox({.32f,.22f,.18f},{0,0,.09f});
    viz->setEnvironment("studio");
    frameviz::GroundOptions g;
    g.grid_spacing = .1;
    viz->setGround(g);
    std::cout << viz->getEnvironment().dump() << std::endl;
    viz->clearGround();
    return viz->getEnvironment().at("ground").is_null() ? 0 : 1;
}
