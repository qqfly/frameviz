#include <frameviz/tools/timeline.hpp>
#include <frameviz/tools/urdf.hpp>
#include <cmath>
#include <iostream>
namespace ft = frameviz::tools;

template<class Fn> void reject(Fn fn) {
    try { fn(); } catch (const std::logic_error& e) {
        std::cout << "rejected " << e.what() << std::endl;
        return;
    }
    throw std::runtime_error("expected rejection");
}

int main(int argc, char** argv) {
    std::filesystem::path data(argv[1]);
    ft::Timeline tl({0});
    auto& v = tl.viz();
    for (auto file : {"mimic.urdf","cycle.urdf","duplicate.urdf","missing.urdf","bad.urdf"})
        reject([&]{ft::urdf(v,data/file);});
    auto arm = ft::urdf(v,data/"two_link.urdf");
    reject([&]{arm.setJoints({0},{"elbow"});});
    reject([&]{arm.setJoints({0,0},{"elbow","elbow"});});
    reject([&]{arm.setJoints({0,0},{"unknown","shoulder"});});
    v.setTransform(arm.links.at("base"),{1,2,0},{0,0,1,1});
    double half = std::acos(-1.)/2;
    arm.setJoints({-half,half},{"elbow","shoulder"});
    auto slide = ft::urdf(v,data/"slide.urdf");
    if (!slide.preview) return 2;
    slide.setJoints({.3},{"q"});
    ft::urdf(v,data/"mesh.urdf");
    auto sk = ft::skeleton(v,{{"mid","end"},{"root","mid"}});
    frameviz::RigidPose root{{2,1,0},{0,0,1,1}}, end{{2,1.5f,0}};
    ft::Poses sample{{"root",root},{"mid",root},{"end",end}};
    auto world = frameviz::TransformSpace::World;
    reject([&]{sk.setPoses({{"root",root},{"end",end}},world);});
    sk.setPoses(sample,world);
    tl.poses(sk,{sample},world);
    reject([&]{sk.setPoses(sample,world);});
    reject([&]{tl.poses(sk,{sample},world);});
    tl.seek(0);
    std::cout << "Enter to exit." << std::endl;
    std::cin.get();
}
