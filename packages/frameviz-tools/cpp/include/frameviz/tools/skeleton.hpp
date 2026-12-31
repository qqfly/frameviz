#pragma once
#include <frameviz/viz.hpp>
#include <map>
#include <set>

namespace frameviz::tools {
using Edges = std::vector<std::pair<std::string,std::string>>;
using Poses = std::map<std::string,RigidPose>;
using Batch = std::vector<TransformItem>;
class Skeleton {
public:
    std::map<std::string,Handle> links;
    bool preview;
    Skeleton(Viz&, const Edges&, std::set<std::string> names = {}, bool preview = true);
    void setPoses(const Poses&, TransformSpace);
    Batch poseItems(const Poses&, TransformSpace) const;
    void claim(Viz&);
protected:
    Viz* view;
    void submit(const Batch&);
    Batch items(const Poses&) const;
private:
    std::map<std::string,std::string> parents;
    std::map<std::string,Handle> bars;
    std::shared_ptr<bool> bound = std::make_shared<bool>(false);
};
inline Skeleton skeleton(Viz& viz, const Edges& edges) { return Skeleton(viz, edges); }
}
