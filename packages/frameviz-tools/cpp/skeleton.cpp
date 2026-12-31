#include <frameviz/tools/skeleton.hpp>
#include "rigid.h"

namespace frameviz::tools {
Skeleton::Skeleton(Viz& v, const Edges& edges, std::set<std::string> names, bool show)
    : preview(show), view(&v) {
    if (names.empty()) for (auto& [a,b] : edges) { names.insert(a); names.insert(b); }
    for (auto& [a,b] : edges)
        if (a==b || !names.count(a) || !names.count(b) || !parents.emplace(b,a).second)
            throw std::invalid_argument("Invalid edge or multiple parents: "+a+" -> "+b);
    std::vector<std::string> order;
    for (auto& name : names) if (!parents.count(name)) order.push_back(name);
    if (order.size()!=1 || names.count("")) throw std::invalid_argument("Expected one nonempty root");
    for (size_t i=0; i<order.size(); ++i)
        for (auto& [a,b] : edges) if (order[i]==a) order.push_back(b);
    if (order.size()!=names.size()) throw std::invalid_argument("Disconnected links or cycle");
    for (auto& name : order) {
        SceneNodeOptions node;
        if (parents.count(name)) node.parent = links.at(parents.at(name));
        node.name = name;
        links[name] = v.addNode(node);
        if (!preview) continue;
        node.name.reset();
        if (node.parent) {
            node.geometryScale = Vec3{1,1,1e-7f};
            bars[name] = v.addBox({.009f,.009f,1},{},{0,0,0,1},{.32f,.61f,.76f},node);
        }
        node.geometryScale.reset();
        node.parent = links.at(name);
        v.addAxes(.065f,.002f,{},{0,0,0,1},node);
    }
}
Batch Skeleton::items(const Poses& local) const {
    Batch batch;
    for (auto& [name,x] : local) {
        batch.push_back({links.at(name),Pose{x.position,x.quaternion}});
        if (!bars.count(name)) continue;
        auto p = x.position;
        float len = std::hypot(p[0],p[1],p[2]);
        Quat q{0,0,0,1};
        if (len>0) q = len+p[2]<1e-7f*len ? Quat{1,0,0,0} : rigid::unit({-p[1],p[0],0,len+p[2]});
        for (auto& v : p) v /= 2;
        batch.push_back({bars.at(name),Pose{p,q,{1,1,std::max(1e-7f,len)}}});
    }
    return batch;
}
Batch Skeleton::poseItems(const Poses& poses, TransformSpace space) const {
    std::string mismatch;
    for (const auto& entry : links)
        if (!poses.count(entry.first)) mismatch += " Missing pose "+entry.first;
    for (const auto& entry : poses)
        if (!links.count(entry.first)) mismatch += " Unknown pose "+entry.first;
    if (!mismatch.empty()) throw std::invalid_argument(mismatch);
    auto valid = poses;
    for (auto& [name,x] : valid) {
        for (float v : x.position) if (!std::isfinite(v)) throw std::invalid_argument("Invalid position "+name);
        try { x.quaternion = rigid::unit(x.quaternion); }
        catch (const std::invalid_argument& e) {
            throw std::invalid_argument("Pose "+name+": "+e.what());
        }
    }
    auto local = valid;
    if (space==TransformSpace::World)
        for (auto& [b,a] : parents) local[b] = rigid::compose(rigid::inverse(valid.at(a)),valid.at(b));
    return items(local);
}
void Skeleton::setPoses(const Poses& poses, TransformSpace space) { submit(poseItems(poses,space)); }
void Skeleton::submit(const Batch& batch) {
    if (*bound) throw std::logic_error("Tree already driven by Timeline");
    view->setObjectTransforms(batch);
}
void Skeleton::claim(Viz& v) {
    if (*bound || view != &v) throw std::logic_error("Expected a free tree in this View");
    *bound = true;
}
}
