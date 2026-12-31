#include <frameviz/tools/urdf.hpp>
#include <iostream>
#include <cmath>
namespace ft = frameviz::tools;

int main(int argc, char** argv) try {
    const bool manual = argc==2 && std::string(argv[1])=="--no-window";
    auto viz = frameviz::Viz::open("", "Two links", 960, 640, true, std::nullopt,
        manual ? frameviz::WindowMode::Manual : frameviz::WindowMode::Browser);
    auto data = std::filesystem::canonical(argv[0]).parent_path() / "data";
    viz->setEnvironment("minimal");
    viz->setViewConfig({{"show_axes",false}, {"scene_tree","hidden"}});
    auto arm = ft::urdf(*viz, data / "two_link.urdf");
    double angle = std::acos(-1.)/2;
    arm.setJoints({angle,-angle}, {"shoulder","elbow"});
    frameviz::SceneNodeOptions axes;
    axes.parent = arm.links.at("tool0");
    viz->addAxes(.08f,.002f,{}, {0,0,0,1},axes);
    viz->setCameraView({frameviz::CameraPose{{.55f,-.75f,1.4f}, {.23f,.2f,0}, {0,0,1}}});
    std::cout << "Enter to exit." << std::endl;
    std::cin.get();
    viz->close();
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
