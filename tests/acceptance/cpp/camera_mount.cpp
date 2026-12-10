#include <frameviz/viz.hpp>
#include <iostream>

int main(int argc, char **argv) {
  if (argc != 4) return 1;
  try {
    auto scene = frameviz::Viz::connect(argv[1], argv[2]);
    frameviz::CameraViewOptions camera;
    camera.pose = frameviz::RigidPose{{0, 0, 2}, {0, 0, 0, 1}};
    camera.reference_frame = frameviz::Handle(argv[3]);
    camera.projection = frameviz::Pinhole{600, 605, 318, 236, {640, 480}};
    camera.clipping = frameviz::ClipPlanes{0.02, 20};
    frameviz::InitialViewOptions initial;
    initial.camera_view = camera;
    auto view = frameviz::Viz::open(argv[1], "Mounted C++ camera", 640, 480, true,
                                    scene->sceneId(), 0, false, initial);
    const auto mounted = view->getCameraView(frameviz::CameraFrame::Reference);
    view->setCameraView(frameviz::CameraViewOptions::fromSnapshot(mounted));
    if (view->getCameraView(frameviz::CameraFrame::Reference) != mounted) return 2;
    const auto world = view->getCameraView();
    view->setCameraView(frameviz::CameraViewOptions::fromSnapshot(world));
    if (view->getCameraView() != world) return 3;
    if (!view->getCameraView(frameviz::CameraFrame::Reference)["reference_frame"].is_null()) return 4;
    std::cout << mounted.dump() << '\n';
    view->close();
  } catch (const std::exception &error) {
    std::cerr << error.what() << '\n';
    return 5;
  }
}
