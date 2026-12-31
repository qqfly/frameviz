// Do the same three balls still fit when only the handle proxy changes?
#include "../run.hpp"
#include <algorithm>

using namespace frameviz;

struct Box { std::string name; Vec3 center, size; };
struct Sample { std::string id; Vec3 point; };

// Full sizes in metres. The same boxes drive drawing and testing.
const std::vector<Box> basket{
    {"floor", {0,0,0.04f}, {1.8f,1,0.08f}},
    {"left wall", {-0.86f,0,0.22f}, {0.08f,1,0.44f}},
    {"right wall", {0.86f,0,0.22f}, {0.08f,1,0.44f}},
    {"front wall", {0,-0.46f,0.22f}, {1.64f,0.08f,0.44f}},
    {"back wall", {0,0.46f,0.22f}, {1.64f,0.08f,0.44f}},
    {"front post", {0,-0.46f,0.65f}, {0.09f,0.08f,0.42f}},
    {"back post", {0,0.46f,0.65f}, {0.09f,0.08f,0.42f}},
    {"handle", {0,0,0.90f}, {0.09f,1,0.08f}}
};
const Box plug{"filled opening", {0,0,0.47f}, {0.14f,0.84f,0.78f}};
constexpr float radius = 0.10f;
const std::vector<Sample> samples{
    {"103", {-0.43f,0,0.24f}}, {"18", {0,0,0.24f}}, {"72", {0.78f,0,0.24f}}
};

bool touches(Vec3 point, const Box &box) {
    float squared = 0;
    for (int i = 0; i < 3; ++i) {
        const float half = box.size[i] / 2;
        const float nearest = std::clamp(point[i], box.center[i]-half, box.center[i]+half);
        squared += (point[i] - nearest) * (point[i] - nearest);
    }
    return squared <= radius * radius;
}

std::string reason(Vec3 point, bool filled) {
    for (const auto &box : basket)
        if (touches(point, box)) return box.name;
    if (filled && touches(point, plug)) return plug.name;
    return "clear";
}

void build(Viz &viz) {
    viz.setEnvironment("minimal");
    viz.setViewConfig({{"show_axes", false}});
    CameraViewOptions camera;
    camera.look_at = CameraPose{{1.65f,-3.3f,2.1f}, {0.05f,0,0.43f}, {0,0,1}};
    viz.setCameraView(camera);
    const Quat identity{0,0,0,1};
    SceneNodeOptions root, child;
    root.name = "Basket";
    const auto shell = viz.addNode(root);
    child.parent = shell;
    for (const auto &box : basket) {
        child.name = box.name;
        viz.addBox(box.size, box.center, identity, {0.25f,0.50f,0.68f,0.55f}, child);
    }
    child.name = plug.name;
    const auto proxy = viz.addBox(plug.size, plug.center, identity, {1,0.45f,0.06f,0.55f}, child);
    child.name = "Selected ball";
    const auto ball = viz.addSphere(radius, {0,0,0}, identity, {1,1,1}, child);

    std::vector<std::string> ids;
    std::vector<float> positions;
    for (const auto &sample : samples) {
        ids.push_back(sample.id);
        positions.insert(positions.end(), sample.point.begin(), sample.point.end());
    }
    SceneNodeOptions points;
    points.name = "Samples";
    const auto cloud = viz.addPoints(positions, Color{0.09f,0.14f,0.33f}, 14, points);
    const auto coarse = viz.addWidget("checkbox", "Fill opening", true);
    const auto selection = viz.addWidget("select", "Sample ID", ids[1], {{"choices",ids}});
    const auto inspect = viz.addWidget("checkbox", "Pick points only", false);
    const auto report = viz.addWidget("text", "Collision test", "");

    auto redraw = [=, &viz]() {
        const auto filled = viz.getWidgetValue(coarse).get<bool>();
        const auto selected = viz.getWidgetValue(selection);
        viz.setVisible(proxy, filled);
        std::string text;
        for (const auto &sample : samples) {
            const auto result = reason(sample.point, filled);
            if (!text.empty()) text += " / ";
            text += sample.id + " " + result;
            if (sample.id == selected) {
                viz.setTransform(ball, sample.point, identity);
                viz.setColor(ball, result == "clear" ? Color{0.02f,0.59f,0.41f} : Color{0.86f,0.15f,0.15f});
            }
        }
        viz.setWidgetValue(report, text);
    };
    // Transparent walls can intercept clicks. Hide the group to pick through it.
    auto pickMode = [=, &viz](bool enabled) {
        viz.setVisible(shell, !enabled);
        viz.setPickConfig({{"enabled",enabled}, {"mode","point"}, {"button",0},
                           {"ctrl_modifier",false}, {"point_threshold",0.045}});
    };
    viz.onWidgetChange(inspect, [pickMode](const json &e) { pickMode(e.at("value").get<bool>()); });
    for (const auto &id : {selection, coarse})
        viz.onWidgetChange(id, [redraw](const json &) { redraw(); });
    viz.onEvent("picked", [=, &viz](const json &e) {
        if (e.value("handle", "") != cloud) return;
        // The point index addresses this array, not the original sample ID.
        const auto index = e.at("point_index").get<std::size_t>();
        viz.setWidgetValue(selection, samples.at(index).id);
        viz.setWidgetValue(inspect, false);
        redraw();
        viz.setVisible(shell, true);
        viz.setPickConfig({{"enabled",false}});
    });
    redraw();
}

int main(int argc, char **argv) {
    return example::run(argc, argv, "Collision geometry", build);
}
