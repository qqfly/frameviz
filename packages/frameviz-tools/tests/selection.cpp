#include <frameviz/tools/timeline.hpp>
#include <fstream>
#include <iostream>
namespace ft = frameviz::tools;
template<class Fn> void reject(Fn fn) {
    try { fn(); } catch (const std::logic_error& e) { std::cout << e.what() << '\n'; return; }
    throw std::runtime_error("late registration");
}
int main(int argc, char** argv) {
    if (argc != 2) return 1;
    auto cases = nlohmann::json::parse(std::ifstream(argv[1]));
    for (auto& test : cases.at("seek")) {
        ft::Timeline t(test.at("t").get<std::vector<double>>());
        int calls=0;
        t.onFrame([&](size_t){ ++calls; });
        for (auto& query : test.at("queries")) {
            t.seekTime(query.at(0));
            std::cout << query << " actual " << *t.index() << '\n';
            if (*t.index()!=query.at(1).get<size_t>()) return 2;
        }
        int n=calls;
        t.seek(*t.index());
        if (calls!=n) return 3;
        auto tree=ft::skeleton(t.viz(),{{"a","b"}});
        ft::Poses pose{{"a",{}},{"b",{}}};
        auto count=t.viz().listObjects().size();
        auto rows=test.at("t").size();
        reject([&]{t.points("late",std::vector<frameviz::Vec3>(rows));});
        reject([&]{t.onFrame([](size_t){});});
        reject([&]{t.poses(tree,std::vector<ft::Poses>(rows,pose),frameviz::TransformSpace::World);});
        tree.setPoses(pose,frameviz::TransformSpace::World);
        if (t.viz().listObjects().size()!=count) return 4;
    }
}
