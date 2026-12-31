#include <iostream>
#include <frameviz/tools/timeline.hpp>
#include <cmath>
#include <algorithm>

int main(int argc, char** argv) try {
    const double peak = argc==2 && std::string(argv[1])=="--negative" ? -.16 : .16;
    std::vector<double> t, difference;
    std::vector<frameviz::Vec3> plan, measured;
    for (int i=0; i<=80; ++i) {
        double s = i/80., lift = 4*s*(1-s);
        t.push_back(s);
        frameviz::Vec3 point{float(2*s-1), float(.25*std::sin(6.283185307*s)), float(.2+.25*lift)};
        plan.push_back(point);
        double dz = peak*std::pow(lift,4);
        point[2] += float(dz);
        measured.push_back(point);
    }
    for (size_t i=0; i<t.size(); ++i) {
        difference.push_back(1000.0 * (double(measured[i][2]) - plan[i][2]));
    }
    frameviz::tools::Timeline tl(t);
    tl.viz().setEnvironment("minimal");
    tl.viz().setViewConfig({{"show_axes",false}, {"scene_tree","hidden"}});
    tl.viz().setCameraView({frameviz::CameraPose{{.65f,-3.4f,1.25f}, {0,0,.37f}, {0,0,1}}});
    tl.points("规划", plan);
    tl.points("测量", measured);
    tl.curve("高度误差 Δz · 测量 − 规划", difference, "mm");
    auto first = std::max_element(difference.begin(), difference.end(),
        [](double a, double b) { return std::abs(a) < std::abs(b); });
    tl.event("峰值", first - difference.begin());
    tl.show();
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
