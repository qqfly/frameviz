#include "../lesson.hpp"
#include <cmath>
#include <iomanip>

int main(int argc, char** argv) try {
    auto data = fs::canonical(argv[0]).parent_path()/"data";
    bool check = argc>1 && std::string(argv[1])=="--check";
    if (check) { --argc; ++argv; }
    auto path = model(argc,argv,data,"g1");
    Samples samples(data/"g1.csv");
    ft::Timeline tl(samples.seconds, ft::Layout::Side);
    tl.viz().setPerformanceMode("quality");
    tl.viz().setEnvironment("studio");
    tl.viz().setViewConfig({{"show_axes",false}, {"scene_tree","hidden"}, {"show_orientation_axis",false}});
    frameviz::GroundOptions ground;
    ground.z=-.77948; // calibrated once with a fixed pelvis
    tl.viz().setGround(ground);
    frameviz::CameraViewOptions camera;
    camera.look_at=frameviz::CameraPose{{2.73f,1.1325f,.63f},{.03f,-.0675f,-.05f}};
    camera.projection=frameviz::Orthographic{1.8};
    tl.viz().setCameraView(camera);
    auto robot = ft::urdf(tl.viz(),path);
    if (samples.names.back()!="hand_z_m") throw std::runtime_error("Expected hand_z_m last");
    samples.names.pop_back();
    const auto shoulder = samples.column("right_shoulder_pitch_joint");
    const double start = samples.q.front().back();
    // Check the imported column once, outside playback. No Python or browser needed.
    if (check) {
        auto hand = robot.links.at("right_rubber_hand");
        for (size_t i=0; i<samples.q.size(); ++i) {
            auto row = samples.q[i];
            double recorded = row.back();
            row.pop_back();
            robot.setJoints(row,samples.names);
            double z = tl.viz().getTransform(hand,frameviz::TransformSpace::World).pos[2];
            if (std::abs(z-recorded)>1e-5) {
                std::cerr << std::setprecision(10) << "Sample #" << i << " hand_z_m=" << recorded
                          << ", FK=" << z << " m\n";
                tl.close();
                return 1;
            }
        }
        std::cout << "Verified " << samples.q.size() << " hand_z_m rows\n";
        tl.close();
        return 0;
    }
    std::vector<double> rise, pitch;
    for (auto& row:samples.q) {
        rise.push_back(1000*(row.back()-start));
        pitch.push_back(row[shoulder]);
        row.pop_back();  // reference point, not a joint
    }
    // Optional two-tone teaching palette. Remove this block for URDF colours.
    std::set<std::string> dark{"pelvis","logo_link","head_link"};
    for (std::string side: {"left_", "right_"})
        for (auto part: {"hip_pitch_link","ankle_roll_link","rubber_hand"}) dark.insert(side+part);
    std::vector<frameviz::Handle> feet;
    for (auto& obj: tl.viz().listObjects()) {
        std::string name=obj.at("name");
        if (name.size()<7 || name.substr(name.size()-7)!=" visual") continue;
        auto link=name.substr(0,name.size()-7);
        auto h=obj.at("handle").get<frameviz::Handle>();
        if (link=="left_ankle_roll_link" || link=="right_ankle_roll_link") feet.push_back(h);
        tl.viz().setColor(h,dark.count(link)?frameviz::Color{.01370f,.02956f,.04817f}:frameviz::Color{.63076f,.68669f,.71569f});
    }
    tl.viz().setEnvironment("studio",{{"projections",feet}});

    frameviz::SceneNodeOptions marker;
    marker.parent=robot.links.at("right_rubber_hand");
    marker.name="右手测点";
    tl.viz().addSphere(.032f,{0,0,0},{0,0,0,1},{1,.14f,.01f},marker);
    tl.viz().addLines({0,0,0,.022f,-.116f,-.036f},{},1.f,{1,.14f,.01f},marker);
    tl.joints(robot,samples.q,samples.names);
    tl.curve("右手测点上升（记录）",rise,"mm");
    tl.curve("右肩俯仰",pitch,"rad");
    tl.event("最高点",std::max_element(rise.begin(),rise.end())-rise.begin());
    tl.show();
} catch (const std::exception& error) {
    std::cerr << error.what() << '\n';
    return 1;
}
