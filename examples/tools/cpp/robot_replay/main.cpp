#include <iostream>
#include <frameviz/tools/urdf.hpp>
#include <frameviz/tools/timeline.hpp>
#include <fstream>
#include <sstream>
namespace ft = frameviz::tools;

int main(int argc, char** argv) try {
    auto data = std::filesystem::canonical(argv[0]).parent_path() / "data";
    std::ifstream input(data / "arm_motion.csv");
    std::string row;
    if (!std::getline(input,row)) throw std::runtime_error("Missing arm_motion.csv");
    std::vector<double> t;
    ft::Timeline::Rows q, dq;
    while (std::getline(input,row)) {
        std::replace(row.begin(),row.end(),',',' ');
        std::istringstream values(row);
        double time, a, b, da, db;
        if (!(values>>time>>a>>b>>da>>db)) throw std::runtime_error("Invalid motion row");
        t.push_back(time);
        q.push_back({a,b});
        dq.push_back({da,db});
    }
    std::vector<std::string> names{"shoulder","elbow"};
    ft::Timeline tl(t);
    tl.viz().setEnvironment("minimal");
    tl.viz().setViewConfig({{"show_axes",false}, {"scene_tree","hidden"}});
    auto arm = ft::urdf(tl.viz(), data / "two_link.urdf");
    frameviz::SceneNodeOptions axes;
    axes.parent = arm.links.at("tool0");
    tl.viz().addAxes(.08f,.002f,{}, {0,0,0,1},axes);
    bool fitted = false;
    tl.viz().onEvent("viewer_status", [&](const frameviz::json& event) {
        if (!fitted && event.value("ready", false) && event.value("view_id", "") == tl.viz().viewId()) {
            fitted = true;
            tl.viz().resetCamera();
        }
    });
    tl.joints(arm, q, names);
    tl.curve("关节速度", dq, "rad/s", names);
    tl.event("峰值", 50);
    tl.event("停止", 100);
    tl.show();
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
