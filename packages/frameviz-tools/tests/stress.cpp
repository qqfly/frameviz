#include <frameviz/tools/timeline.hpp>
#include <thread>
#include <cmath>
using namespace frameviz::tools;
template<class Fn> void reject(Fn fn) {
    try { fn(); } catch (const std::logic_error&) { return; }
    throw std::runtime_error("invalid input accepted");
}
int main() {
    for (auto t : Timeline::Rows{{},{1,1},{NAN},{INFINITY}}) reject([&]{Timeline bad(t);});
    Timeline tl({-1,0,1,2,3});
    reject([&]{tl.curve("bad",std::vector<double>{0});});
    reject([&]{tl.curve("bad",std::vector<double>(5,INFINITY));});
    reject([&]{tl.curve("bad",Timeline::Rows(5,{1}),"",{"x","y"});});
    reject([&]{tl.seekTime(4);});
    reject([&]{tl.play(0);});
    reject([&]{tl.event("bad",5);});
    Timeline::Rows y;
    std::vector<std::vector<frameviz::Vec3>> groups;
    for (int i=0;i<5;++i) {
        y.push_back({double(i),i==1 ? NAN : .000060});
        groups.push_back({{float(i),0,0},{0,float(i),0}});
    }
    tl.curve("test",y,"",{"a","b"});
    tl.points("group",groups);
    tl.event("fault",3);
    tl.onFrame([](size_t i) {
        if (i==4) std::this_thread::sleep_for(std::chrono::milliseconds(400));
        if (i==3) throw std::runtime_error("planned fault");
    });
    tl.seekTime(-.5);
    if (tl.index()!=0) return 1;
    tl.show();
    tl.close();
}
