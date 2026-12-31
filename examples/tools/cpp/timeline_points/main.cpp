// Click the curve peak, step to #51, then enter 25 and press Return.
#include <iostream>
#include <frameviz/tools/timeline.hpp>
namespace ft = frameviz::tools;

int main() try {
    std::vector<double> t, height;
    std::vector<frameviz::Vec3> center;
    for (int i = 0; i <= 100; ++i) {
        double u = i / 100.;
        t.push_back(2*u*u);
        height.push_back(4*u*(1-u));
        center.push_back({float(u), 0, float(height.back())});
    }
    ft::Timeline tl(t);
    tl.viz().setEnvironment("minimal");
    tl.viz().setViewConfig({{"show_axes",false}, {"scene_tree","hidden"}});
    tl.viz().addBox({1.12f,.018f,.006f},{.5f,0,-.034f},{0,0,0,1},{.522f,.6f,.678f});
    tl.viz().setCameraView({frameviz::CameraPose{{.5f, -2.4f, .5f}, {.5f, 0, .5f}, {0, 0, 1}}});
    tl.points("球心", center, ft::Trail::On);
    tl.curve("高度", height, "m");
    tl.show();
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
