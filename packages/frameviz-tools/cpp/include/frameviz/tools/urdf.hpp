#pragma once
#include "skeleton.hpp"

namespace frameviz::tools {
using Packages = std::map<std::string,std::filesystem::path>;
class Robot : public Skeleton {
    struct Model;
    Batch solve(const std::vector<double>&,const std::vector<std::string>&,bool) const;
    std::shared_ptr<Model> model;
    Robot(Viz&, std::shared_ptr<Model>);
public:
    std::vector<std::string> names;
    Robot(Viz&, const std::filesystem::path&);
    Robot(Viz&, const std::filesystem::path&, const Packages&);
    Batch jointItems(const std::vector<double>& q, const std::vector<std::string>& names) const;
    void setJoints(const std::vector<double>& q, const std::vector<std::string>& names);
};
inline Robot urdf(Viz& v, const std::filesystem::path& path) { return Robot(v,path); }
inline Robot urdf(Viz& v, const std::filesystem::path& path, const Packages& packages) {
    return Robot(v,path,packages);
}
}
