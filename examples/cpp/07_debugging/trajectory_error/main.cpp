// Compare planned and measured heights at the same sample time.
#include "../run.hpp"
#include <cmath>
#include <iomanip>
#include <sstream>

using namespace frameviz;
using Track = std::vector<Vec3>;

Handle drawTrack(Viz &viz, const Track &track, const std::string &name, Color color) {
    std::vector<float> positions;
    for (const auto &p : track) positions.insert(positions.end(), p.begin(), p.end());
    SceneNodeOptions node;
    node.name = name;
    viz.addInstances(InstanceType::SPHERE, positions, {}, {}, {}, color,
                     std::nullopt, Vec3{0.016f,0,0}, node);
    node.name = name + " sample";
    return viz.addSphere(0.032f, {0,0,0}, {0,0,0,1}, color, node);
}

void build(Viz &viz) {
    // Only pair samples by index after aligning frames, units and clocks.
    Track plan, measured;
    int peak = 0;
    for (int i = 0; i <= 80; ++i) {
        const float t = i/80.f, lift = 4*t*(1-t);
        Vec3 p{2*t-1, 0.25f*std::sin(6.2831853f*t), 0.2f + 0.25f*lift};
        plan.push_back(p);
        p[2] += 0.16f * lift*lift*lift*lift;
        measured.push_back(p);
        if (std::abs(p[2]-plan[i][2]) > std::abs(measured[peak][2]-plan[peak][2])) peak = i;
    }

    viz.setEnvironment("minimal");
    viz.setViewConfig({{"show_axes", false}});
    CameraViewOptions camera;
    camera.look_at = CameraPose{{0.65f,-3.4f,1.25f}, {0,0,0.37f}, {0,0,1}};
    viz.setCameraView(camera);
    const auto blue = drawTrack(viz, plan, "Planned", {0.15f,0.39f,0.92f});
    const auto orange = drawTrack(viz, measured, "Measured", {0.92f,0.35f,0.05f});
    SceneNodeOptions node;
    node.name = "Height error";
    const auto bar = viz.addBox({0.012f,0.012f,1}, {0,0,0}, {0,0,0,1}, {0.86f,0.15f,0.15f}, node);
    const auto slider = viz.addWidget("number", "Sample", peak, {
        {"minimum",0}, {"maximum",plan.size()-1}, {"step",1}, {"update_mode","continuous"}});
    const auto result = viz.addWidget("text", "Blue planned / orange measured", "");

    auto inspect = [=, &viz](double value) {
        // Direct text entry may produce a fractional value.
        const int i = static_cast<int>(value + 0.5);
        const Vec3 p = plan.at(i), q = measured.at(i);
        const float dz = q[2] - p[2];
        std::vector<TransformItem> updates{{blue,{p}}, {orange,{q}}};
        if (std::abs(dz) > 1e-6f) {
            const Vec3 midpoint{p[0],p[1],(p[2]+q[2])/2};
            updates.push_back({bar,{midpoint, {0,0,0,1}, {1,1,std::abs(dz)}}});
        }
        viz.setObjectTransforms(updates);
        viz.setVisible(bar, std::abs(dz) > 1e-6f);
        std::ostringstream text;
        text << "#" << i << "   dz " << std::showpos << std::fixed << std::setprecision(1)
             << dz*1000 << std::noshowpos << " mm   |   peak #" << peak;
        viz.setWidgetValue(result, text.str());
    };
    inspect(peak);
    viz.onWidgetChange(slider, [inspect](const json &e) { inspect(e.at("value").get<double>()); });
}

int main(int argc, char **argv) {
    return example::run(argc, argv, "Trajectory error", build);
}
