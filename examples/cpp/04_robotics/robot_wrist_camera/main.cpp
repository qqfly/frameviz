// Show a robot and its tool-mounted camera in two native FrameViz windows.
#include <frameviz/viz.hpp>
#include "example_interrupt.hpp"
#include <array>
#include <chrono>
#include <cmath>
#include <iostream>
#include <memory>
#include <stdexcept>
#include <thread>

using namespace frameviz;

namespace {

constexpr int windowHeight = 480;
struct Joint {
    const char *name;
    Vec3 offset;
    int limit;
};

const std::array<Joint, 3> jointSpecs{{
    {"Shoulder", {0, 0, 0.8f}, 24},
    {"Elbow", {0.72f, 0, 0}, 35},
    {"Wrist", {0.60f, 0, 0}, 90},
}};

std::array<Handle, 3> buildArm(Viz &viz) {
    viz.addCylinder(0.15f, 0.8f, {0, 0, 0.4f}, {0, 0, 0, 1}, {0.27f, 0.31f, 0.39f});
    std::array<Handle, 3> joints;
    for (size_t i = 0; i < jointSpecs.size(); ++i) {
        SceneNodeOptions joint;
        joint.name = jointSpecs[i].name;
        joint.pose = RigidPose{jointSpecs[i].offset};
        if (i > 0) joint.parent = joints[i - 1];
        joints[i] = viz.addNode(joint);
    }
    const std::array<Color, 2> linkColors{{{0.91f, 0.57f, 0.23f}, {0.93f, 0.73f, 0.36f}}};
    for (size_t i = 0; i < linkColors.size(); ++i) {
        const float length = jointSpecs[i + 1].offset[0];
        SceneNodeOptions link;
        link.parent = joints[i];
        viz.addBox({length, 0.15f, 0.11f}, {length / 2, 0, 0}, {0, 0, 0, 1},
                   linkColors[i], link);
    }

    SceneNodeOptions pivot;
    pivot.parent = joints[1];
    viz.addCylinder(0.09f, 0.13f, {0, 0, 0}, {0, 0, 0, 1}, {0.35f, 0.38f, 0.45f}, pivot);

    SceneNodeOptions camera;
    camera.parent = joints.back();
    camera.name = "Camera body";
    viz.addBox({0.19f, 0.16f, 0.12f}, {0, 0, -0.06f}, {0, 0, 0, 1},
               {0.19f, 0.23f, 0.31f}, camera);
    camera.name = "Camera lens";
    viz.addCylinder(0.060f, 0.045f, {0, 0, -0.139f}, {0, 0, 0, 1},
                    {0.29f, 0.75f, 0.85f}, camera);
    return joints;
}

void buildTargets(Viz &viz) {
    SceneNodeOptions table;
    table.name = "Work surface";
    viz.addBox({1.55f, 1.65f, 0.07f}, {1.02f, 0, 0.035f}, {0, 0, 0, 1},
               {0.86f, 0.89f, 0.91f}, table);
    const std::array<float, 3> rows{-0.49f, 0, 0.49f};
    const std::array<Color, 3> colors{{{0.29f, 0.51f, 0.89f}, {0.91f, 0.31f, 0.27f},
                                       {0.21f, 0.65f, 0.49f}}};
    for (size_t i = 0; i < rows.size(); ++i) {
        viz.addBox({0.27f, 0.22f, 0.045f}, {1.23f, rows[i], 0.093f}, {0, 0, 0, 1}, colors[i]);
        viz.addBox({0.055f, 0.055f, 0.006f}, {1.30f, rows[i] + 0.058f, 0.118f},
                   {0, 0, 0, 1}, {1, 1, 1});
    }
}

void addJointControls(Viz &viz, const std::array<Handle, 3> &joints) {
    const auto panel = viz.addWidget("group", "Joint angles");
    for (size_t i = 0; i < joints.size(); ++i) {
        const auto &spec = jointSpecs[i];
        const auto slider = viz.addWidget("number", std::string(spec.name) + " (°)", 0,
            {{"minimum", -spec.limit}, {"maximum", spec.limit}, {"step", 1},
             {"update_mode", "continuous"}, {"parent", panel}});
        viz.onWidgetChange(slider, [&viz, joint = joints[i], offset = spec.offset](const json &event) {
            constexpr float halfRadiansPerDegree = 3.14159265f / 360;
            const float half = event.at("value").get<float>() * halfRadiansPerDegree;
            viz.setTransform(joint, offset, {0, 0, std::sin(half), std::cos(half)});
        });
    }
}

}  // namespace

int main() {
    try {
        const frameviz::example::Interrupt interrupt;
        InitialViewOptions mainWindow;
        mainWindow.x = 24;
        mainWindow.y = 76;
        auto overview = Viz::open("", "Robot overview", 620, windowHeight, true,
                                  std::nullopt, 2, true, mainWindow);
        auto &robot = *overview;
        // Frame the arm to the left of the slider panel.
        robot.setCameraView({CameraPose{{3.07f, -2.47f, 2.47f}, {1.33f, 0.38f, 0.50f}, {0, 0, 1}}, 42});
        robot.setViewConfig({{"show_grid", false}, {"show_axes", false},
                             {"background", {0.96, 0.97, 0.98}}});
        const auto joints = buildArm(robot);
        buildTargets(robot);

        // The camera sits just past the lens and points along local -Z.
        CameraViewOptions camera;
        camera.reference_frame = joints.back();
        camera.pose = RigidPose{{0, 0, -0.165f}, {0, 0, 0, 1}};
        camera.fov = 64;
        InitialViewOptions initial;
        initial.camera_view = camera;
        initial.view_config = json{{"show_grid", false}, {"show_axes", false}, {"show_widgets", false}};
        initial.x = 658;
        initial.y = 76;
        auto wrist = Viz::open(robot, "Wrist camera", 500, windowHeight, true, 2, true, initial);
        addJointControls(robot, joints);
        std::cout << "Move the joint sliders in Robot overview. Press Enter to close both windows.\n";
        return interrupt.waitForEnter() ? 0 : 130;
    } catch (const std::exception &error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
