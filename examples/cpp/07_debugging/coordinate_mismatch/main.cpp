// Which arm received a tabletop in the wrong frame? All lengths are metres.
#include "../run.hpp"
#include <cmath>

using namespace frameviz;

struct Frame {
    float x, y, z, yaw;
    Vec3 position() const { return {x, y, z}; }
    Quat orientation() const { return {0, 0, std::sin(yaw/2), std::cos(yaw/2)}; }
};

constexpr float degree = 3.14159265f / 180;
constexpr Frame table{0, 0.20f, 0.46f, 10 * degree};
constexpr Frame probe{-0.28f, 0.18f, 0.46f, 0};
constexpr Vec3 size{1.12f, 0.62f, 0.08f};

Frame relative(Frame frame, Frame obj) {
    // Express obj in frame by subtracting the origin and undoing the yaw.
    const float c = std::cos(frame.yaw), s = std::sin(frame.yaw);
    const float dx = obj.x - frame.x, dy = obj.y - frame.y;
    return {c*dx + s*dy, -s*dx + c*dy, obj.z - frame.z, obj.yaw - frame.yaw};
}

bool checkProbe(Frame base, Frame input) {
    const Vec3 local = relative(input, relative(base, probe)).position();
    for (int i = 0; i < 3; ++i)
        if (std::abs(local[i]) > size[i]/2) return false;
    return true;
}

struct Arm {
    std::string side;
    Frame base, received;
    Color color;
    Handle input;
};

void build(Viz &viz) {
    // Keep the original inputs. One producer omitted the world-to-base conversion.
    const Frame left{-0.80f, -0.45f, 0, 25 * degree}, right{0.80f, -0.45f, 0, -35 * degree};
    std::vector<Arm> arms{
        {"Left", left, relative(left, table), {0.15f, 0.39f, 0.92f}, {}},
        {"Right", right, table, {0.92f, 0.35f, 0.05f}, {}}
    };
    const Quat identity{0, 0, 0, 1};
    viz.setEnvironment("minimal");
    viz.setViewConfig({{"show_axes", false}});
    CameraViewOptions camera;
    camera.look_at = CameraPose{{1.1f,-3.6f,3}, {0.23f,0,0.32f}, {0,0,1}};
    viz.setCameraView(camera);
    SceneNodeOptions world;
    world.name = "World table";
    world.tags = {{"case","coordinate_mismatch"}, {"source","world"}};
    viz.addBox(size, table.position(), table.orientation(), {0.58f,0.64f,0.72f}, world);
    const Color red{0.86f,0.15f,0.15f};
    viz.addSphere(0.035f, probe.position(), identity, red);
    viz.addArrow({probe.x,probe.y,0.78f}, {probe.x,probe.y,0.51f}, 0.012f, red);

    for (auto &arm : arms) {
        SceneNodeOptions base, child, input, rim;
        base.name = arm.side + " base";
        base.pose = RigidPose{arm.base.position(), arm.base.orientation()};
        child.parent = viz.addNode(base);
        viz.addAxes(0.29f, 0.009f, {0,0,0}, identity, child);
        viz.addBox({0.2f,0.2f,0.1f}, {0,0,0.05f}, identity, arm.color, child);
        // The two simplified arms identify the coordinate frames only.
        const float reach = arm.side == "Left" ? 0.38f : -0.38f;
        const Color joint{0.2f,0.25f,0.33f};
        viz.addBox({0.09f,0.09f,0.54f}, {0,0,0.37f}, identity, arm.color, child);
        viz.addSphere(0.078f, {0,0,0.64f}, identity, joint, child);
        viz.addBox({std::abs(reach),0.08f,0.08f}, {reach/2,0,0.64f}, identity, arm.color, child);
        viz.addSphere(0.055f, {reach,0,0.64f}, identity, joint, child);
        viz.addText3D(arm.side, {0,0,0.85f}, 14, {1,1,1},
                      arm.side == "Left" ? "#2563eb" : "#ea580c", child);
        input.parent = child.parent;
        input.name = arm.side + " input";
        input.tags = {{"case","coordinate_mismatch"}, {"source",arm.side}};
        arm.input = viz.addNode(input);
        // Only the outlines are raised for visibility. The input frames are exact.
        rim.parent = arm.input;
        const float z = size[2]/2 + (arm.side == "Left" ? 0.01f : 0.03f);
        for (float sign : {-1.f, 1.f}) {
            viz.addBox({0.016f,size[1],0.016f}, {sign*size[0]/2,0,z}, identity, arm.color, rim);
            viz.addBox({size[0],0.016f,0.016f}, {0,sign*size[1]/2,z}, identity, arm.color, rim);
        }
    }
    const auto choice = viz.addWidget("select", "Convert from world", "Neither",
                                      {{"choices", {"Neither", "Left", "Right"}}});
    const auto result = viz.addWidget("text", "Probe inside table", "");
    auto evaluate = [&viz, arms, result](const std::string &convert) {
        std::vector<TransformItem> updates;
        std::string answers;
        for (const auto &arm : arms) {
            const Frame sample = arm.side == convert ? relative(arm.base, arm.received) : arm.received;
            if (!answers.empty()) answers += " / ";
            answers += arm.side + (checkProbe(arm.base, sample) ? " HIT" : " MISS");
            updates.push_back({arm.input, {sample.position(), sample.orientation()}});
        }
        viz.setObjectTransforms(updates);
        viz.setWidgetValue(result, answers);
    };
    evaluate("Neither");
    viz.onWidgetChange(choice, [evaluate](const json &event) {
        evaluate(event.at("value").get<std::string>());
    });
    std::cout << "Inspect in terminal B: python examples/python/07_debugging/inspect_coordinates.py "
              << viz.viewId() << std::endl;
}

int main(int argc, char **argv) {
    return example::run(argc, argv, "Which frame?", build);
}
