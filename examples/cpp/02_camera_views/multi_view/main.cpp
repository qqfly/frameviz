// Compare two cameras. Use --mounted to make the second camera follow the box.
#include <frameviz/viz.hpp>
#include "example_interrupt.hpp"
#include <iostream>
#include <string_view>

using namespace frameviz;

int main(int argc, char **argv) {
    bool independent = false;
    bool app = false;
    bool mounted = false;
    const char *usage = "Usage: multi_view [--app] [--independent | --mounted]\n"
                        "  --app          Prefer desktop App windows\n"
                        "  --independent  Use separate scenes\n"
                        "  --mounted      Attach the second camera to the box\n";
    for (int i = 1; i < argc; ++i) {
        const std::string_view argument = argv[i];
        if (argument == "--independent") {
            independent = true;
        } else if (argument == "--mounted") {
            mounted = true;
        } else if (argument == "--help" || argument == "-h") {
            std::cout << usage;
            return 0;
        } else if (argument == "--app") {
            app = true;
        } else {
            std::cerr << usage;
            return 2;
        }
    }
    if (independent && mounted) {
        std::cerr << "--independent and --mounted cannot be used together.\n" << usage;
        return 2;
    }
    const int windowMode = app ? 2 : 1;
    const std::string host = "ws://127.0.0.1:9527";
    const frameviz::example::Interrupt interrupt;
    auto left = Viz::open(host, "Front View", 800, 600, true, std::nullopt, windowMode);
    auto right = Viz::open(host, mounted ? "Mounted View" : "Top View", 800, 600, true,
                           independent ? std::nullopt : std::optional<std::string>(left->sceneId()), windowMode);
    auto box = left->addBox({0.8f, 0.6f, 0.6f}, {0, 0, 0.3f}, {0, 0, 0, 1}, {0.275f, 0.51f, 0.706f});
    if (independent) right->addSphere(0.3f, {0, 0, 0.3f}, {0, 0, 0, 1}, {1, 0.65f, 0});
    left->setCameraView({frameviz::CameraPose{{3, -4, 2}, {0, 0, 0.3f}, {0, 0, 1}}});
    if (mounted) {
        left->addSphere(0.2f, {-0.7f, 0.55f, 0.2f}, {0, 0, 0, 1}, {1, 0.65f, 0});
        // The pose is in the box frame. The camera looks down its local -Z axis.
        CameraViewOptions camera;
        camera.reference_frame = box;
        camera.pose = RigidPose{{0, 0, 3.7f}, {0, 0, 0, 1}};
        right->setCameraView(camera);
    } else {
        right->setCameraView({frameviz::CameraPose{{0, 0, 4}, {0, 0, 0.3f}, {0, 1, 0}}});
    }
    for (auto *view : {left.get(), right.get()}) {
        std::cout << "scene_id=" << view->sceneId() << " view_id=" << view->viewId() << '\n';
    }
    if (mounted) {
        std::cout << "Drag to orbit in Front View. Mounted View follows the box. Enter to move the box.\n";
    } else {
        std::cout << (app ? "Rotate one window and compare the other. Enter to move the box.\n"
                          : "Rotate one View or refresh a tab. Enter to move the box.\n");
    }
    if (!interrupt.waitForEnter(*right, *left)) return 130;
    left->setTransform(box, {0.7f, 0, 0.3f}, {0, 0, 0, 1});
    if (mounted) {
        std::cout << "In Mounted View the box stays centered and the orange sphere shifts. Enter to exit.\n";
    } else {
        std::cout << "Check which Views show the move. Enter to exit.\n";
    }
    if (!interrupt.waitForEnter(*right, *left)) return 130;
    right->close();
    left->close();
}
