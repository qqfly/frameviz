#include "../lesson.hpp"

int main(int argc, char** argv) try {
    auto data = fs::canonical(argv[0]).parent_path()/"data";
    auto path = model(argc,argv,data,"fr3");
    Samples samples(data/"fr3.csv");
    ft::Timeline tl(samples.seconds, ft::Layout::Side);
    tl.viz().setPerformanceMode("quality");
    tl.viz().setEnvironment("studio");
    tl.viz().setViewConfig({{"show_axes",false}, {"scene_tree","hidden"}, {"show_orientation_axis",false}});
    tl.viz().setCameraView({frameviz::CameraPose{{1.14f,-1.87f,0.83f},{0.22f,0.0f,0.39f}},28.f});
    auto robot = ft::urdf(tl.viz(),path);
    tl.joints(robot,samples.q,samples.names);
    const auto finger = samples.column("fr3_finger_joint1");
    std::vector<double> gap;
    for (auto& row:samples.q) gap.push_back(2000*row[finger]);
    auto closed = std::min_element(gap.begin(),gap.end())-gap.begin();
    size_t opened = 0;
    for (size_t i=0; i<=closed; ++i) if (gap[i]>=gap[opened]) opened=i;
    tl.curve("两指原点间距",gap,"mm");
    tl.event("闭合前",opened);
    tl.event("最小间距",closed);
    tl.show();
} catch (const std::exception& error) {
    std::cerr << error.what() << '\n';
    return 1;
}
