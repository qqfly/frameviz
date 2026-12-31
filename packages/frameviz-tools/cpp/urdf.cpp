#include <frameviz/tools/urdf.hpp>
#include "rigid.h"
#include <libxml/parser.h>
#include <fstream>
#include <iostream>
#include <sstream>
#include <limits>

namespace frameviz::tools {
namespace {
using Node = xmlNode*;
using Error = std::invalid_argument;
namespace fs = std::filesystem;
std::string tag(Node n) { return reinterpret_cast<const char*>(n->name); }
std::vector<Node> children(Node n, const std::string& name="") {
    std::vector<Node> result;
    if (n) for (auto i=n->children; i; i=i->next)
        if (i->type==XML_ELEMENT_NODE && (name.empty() || name==tag(i))) result.push_back(i);
    return result;
}
Node child(Node n,const std::string& key) {
    auto matches=children(n,key);
    if (matches.size()>1) throw Error("Duplicate "+key);
    return matches.empty()?nullptr:matches.front();
}
std::string attr(Node n, const char* key, const std::string& fallback="") {
    auto value = n ? xmlGetNoNsProp(n,BAD_CAST key) : nullptr;
    if (!value) {
        if (fallback.empty()) throw Error(std::string("Missing URDF ")+key);
        return fallback;
    }
    std::string s(reinterpret_cast<const char*>(value));
    xmlFree(value);
    if (s.empty()) throw Error(std::string("Empty URDF ")+key);
    return s;
}
template<size_t N, class Scalar = float> std::array<Scalar,N> parse(const std::string& s) {
    std::istringstream stream(s);
    stream.imbue(std::locale::classic());
    std::array<Scalar,N> result;
    for (auto& v : result)
        if (!(stream>>v) || !std::isfinite(v)) throw Error("Invalid URDF number: "+s);
    std::string extra;
    if (stream>>extra) throw Error("Extra URDF values: "+s);
    return result;
}
RigidPose origin(Node n) {
    RigidPose x;
    x.position=parse<3>(attr(n,"xyz","0 0 0"));
    auto rpy=parse<3>(attr(n,"rpy","0 0 0"));
    for (int i=0;i<3;++i) {
        Vec3 axis{};
        axis[i]=1;
        x.quaternion=rigid::multiply(rigid::turn(axis,rpy[i]),x.quaternion);
    }
    return x;
}
// Opaque extensions can use empty names. They provide diagnostic context
// only. The model parser still requires a name on each actual joint.
std::string optionalName(Node n) {
    auto value=xmlGetNoNsProp(n,BAD_CAST "name");
    std::string name=value?reinterpret_cast<const char*>(value):"";
    if (value) xmlFree(value);
    return name;
}
std::string diagnosticName(Node n) {
    auto name=optionalName(n);
    return name.empty()?"?":name;
}
void check(Node n, std::string joint="?", int depth=0, bool structural=false) {
    static const std::set<std::string> fields{"parent","child","origin","axis","limit",
                                               "dynamics","calibration","safety_controller","mimic"};
    const auto name = tag(n);
    if (name=="joint") {
        joint = diagnosticName(n);
        // Plugin parameter lists are not kinematic joints.
        if (depth==1) {
            for (auto key : {"parent","child","origin","axis","limit","mimic"})
                if (children(n,key).size()>1)
                    throw Error("Joint "+joint+": Duplicate URDF "+key);
        }
    }
    auto reject = [&](const std::string& marker) {
        throw Error("Joint "+joint+": unsupported "+marker+
                    ". Use skeleton + setPoses(poses, TransformSpace::World) with external FK");
    };
    auto inspect = [&](const std::string& key) {
        auto lower = key;
        for (char& c : lower) c=std::tolower(static_cast<unsigned char>(c));
        for (auto prefix : {"mimic","coupl","gearbox"})
            if (lower.rfind(prefix,0)==0) reject(key);
        if (lower=="transmission") reject(key);
    };
    if (!(structural && name=="mimic") && !(depth==1 && name=="transmission")) inspect(name);
    for (auto a=n->properties; a; a=a->next) inspect(reinterpret_cast<const char*>(a->name));
    if (name=="param") inspect(diagnosticName(n));
    if (n->ns) reject(name);
    for (auto c : children(n)) {
        if (depth==1 && name=="joint" && !fields.count(tag(c))) reject(tag(c));
        check(c,joint,depth+1,depth==1 && name=="joint");
    }
}
// Compare definitions before converting to SDK colors. Textures stay local metadata.
using Tint = std::optional<std::array<double,4>>;
using Palette = std::map<std::string,std::pair<Tint,std::string>>;
Tint material(Node m) {
    auto c=child(m,"color");
    if (child(m,"texture") && c) throw Error("Conflicting material color/texture");
    if (!c) return {};
    auto rgba=parse<4,double>(attr(c,"rgba"));
    for (auto x:rgba) if (x<0 || x>1) throw Error("Expected RGBA in [0,1]");
    return rgba;
}

fs::path resolve(const fs::path& dir,const std::string& ref,const Packages& packages) {
    if (ref.rfind("package://",0)!=0) return fs::weakly_canonical(fs::absolute(dir/fs::u8path(ref)));
    auto split=ref.find('/',10);
    auto key=ref.substr(10,split-10);
    if (key.empty() || key=="." || key==".." || split==std::string::npos || !packages.count(key))
        throw Error("Missing package mapping: "+ref);
    if (!fs::is_directory(packages.at(key))) throw Error(ref+" -> missing root "+packages.at(key).string());
    auto root=fs::canonical(packages.at(key));
    auto tail=fs::u8path(ref.substr(split+1));
    auto path=fs::weakly_canonical(root/tail);
    auto relative=path.lexically_relative(root);
    if (tail.has_root_path() || relative.empty() || *relative.begin()=="..")
        throw Error(ref+" -> "+path.string()+" outside "+root.string());
    for (const auto& part:tail) {
        if (part==".") continue;
        bool found=false;
        for (auto& e:fs::directory_iterator(root)) if (e.path().filename()==part) found=true;
        if (!found) throw Error("Missing exact filename "+ref+" -> "+path.string());
        root/=part;
    }
    return path;
}
struct Visual {
    std::string link, kind;
    fs::path path;
    std::string resource;
    Vec3 dims{1,1,1};
    RigidPose pose;
    Color color{.68f,.72f,.76f};
    std::optional<float> alpha;
    bool fileColor=false;
    Visual(const std::string& name, Node v, const fs::path& dir,const Packages& packages,
           const Palette& palette,std::ostringstream& notes,size_t index) : link(name) {
        pose=origin(child(v,"origin"));
        auto m=child(v,"material");
        auto rgba=material(m);
        std::string missing;
        if (child(m,"texture")) missing="texture";
        else if (m && !rgba && !optionalName(m).empty()) {
            auto key=optionalName(m);
            if (!palette.count(key)) missing="undefined "+key;
            else if (!(rgba=palette.at(key).first)) missing="texture "+key;
        }
        if (rgba) {
            color.assign(rgba->begin(),rgba->begin()+3);
            alpha=rgba->back();
        }
        auto shapes=children(child(v,"geometry"));
        if (shapes.size()!=1) throw Error(link+": expected one visual geometry");
        auto g=shapes.front();
        kind=tag(g);
        if (kind=="box") dims=parse<3>(attr(g,"size"));
        else if (kind=="cylinder" || kind=="sphere") {
            dims[0]=parse<1>(attr(g,"radius"))[0];
            if (kind=="cylinder") dims[1]=parse<1>(attr(g,"length"))[0];
        } else if (kind=="mesh") {
            auto ref=attr(g,"filename");
            path=resolve(dir,ref,packages);
            resource="mesh "+ref+" -> "+path.string();
            auto ext=path.extension().string();
            for (char& c : ext) c=std::tolower(static_cast<unsigned char>(c));
            fileColor=ext==".dae" && !rgba;
            if (!fs::is_regular_file(path)) throw Error("Missing "+resource);
            if (!fs::file_size(path) || fs::file_size(path)>4194304) throw Error("Invalid size "+resource);
            if (ext!=".stl" && ext!=".dae") throw Error("Unsupported format "+resource);
            if (!std::ifstream(path,std::ios::binary)) throw Error("Cannot read "+resource);
            try {
                dims=parse<3>(attr(g,"scale","1 1 1"));
                for (auto x : dims) if (x<=0) throw Error("nonpositive scale");
            } catch (const Error& e) { throw Error(resource+": "+e.what()); }
        } else throw Error(link+": unsupported geometry "+kind);
        if (!missing.empty()) notes<<link<<" visual "<<index<<": "<<missing
                                  <<(fileColor?" -> file | ":" -> neutral | ");
        for (auto x : dims) if (x<=0) throw Error(link+": nonpositive dimension");
    }
    void add(Viz& v, const Handle& parent) const {
        SceneNodeOptions node;
        node.parent=parent;
        node.name=link+" visual";
        auto p=pose.position;
        auto q=pose.quaternion;
        Handle handle;
        if (kind=="box") handle=v.addBox(dims,p,q,color,node);
        else if (kind=="sphere") handle=v.addSphere(dims[0],p,q,color,node);
        else if (kind=="cylinder") handle=v.addCylinder(dims[0],dims[1],p,q,color,node);
        else try { handle=v.loadMesh(path,p,q,dims,fileColor?std::nullopt:std::optional<Color>(color),node); }
        catch (const std::exception& e) { throw Error(link+" "+resource+": "+e.what()); }
        if (alpha) v.setAlpha(handle,*alpha);
    }
};
std::string content(Node);
struct Joint {
    std::string name,kind,target;
    RigidPose base;
    Vec3 axis{1,0,0};
    std::string source;
    double multiplier=1,offset=0;
    double lower=-INFINITY,upper=INFINITY;
    explicit Joint(Node j) : name(attr(j,"name")),kind(attr(j,"type")),
        target(attr(child(j,"child"),"link")),base(origin(child(j,"origin"))) {
        if (auto m=child(j,"mimic")) {
            if (kind=="fixed" || !content(m).empty() || !children(m).empty()) throw Error(name+": invalid mimic");
            for (auto a=m->properties;a;a=a->next) {
                std::string k(reinterpret_cast<const char*>(a->name));
                if (a->ns || (k!="joint" && k!="multiplier" && k!="offset")) throw Error(name+": mimic "+k);
            }
            try {
                source=attr(m,"joint");
                auto number=[&](const std::string& text) {
                    std::istringstream in(text);
                    in.imbue(std::locale::classic());
                    double x;
                    std::string extra;
                    if (!(in>>x) || !std::isfinite(x) || in>>extra) throw Error("invalid number "+text);
                    return x;
                };
                multiplier=number(attr(m,"multiplier","1"));
                offset=number(attr(m,"offset","0"));
            } catch (const Error& e) { throw Error(name+": mimic "+e.what()); }
        }
        if (kind=="fixed") return;
        if (kind!="continuous" && kind!="revolute" && kind!="prismatic")
            throw Error(name+": unsupported joint "+kind+". Use external FK");
        try {
            if (auto a=child(j,"axis")) axis=parse<3>(attr(a,"xyz"));
        } catch (const Error& e) { throw Error(name+": axis "+e.what()); }
        auto len=std::hypot(axis[0],axis[1],axis[2]);
        if (!len || !std::isfinite(len)) throw Error(name+": invalid axis");
        for (auto& x : axis) x/=len;
        auto lim=child(j,"limit");
        if (lim && kind!="continuous") try {
            if (xmlHasNsProp(lim,BAD_CAST "lower",nullptr)) lower=parse<1,double>(attr(lim,"lower"))[0];
            if (xmlHasNsProp(lim,BAD_CAST "upper",nullptr)) upper=parse<1,double>(attr(lim,"upper"))[0];
            if (lower>upper) throw Error(name+": reversed limits");
        } catch (const Error& e) { throw Error(name+": limit "+e.what()); }
    }
    RigidPose pose(double value,bool warn) const {
        if (warn && (value<lower || value>upper))
            std::cerr<<name<<": "<<value<<" exceeds limits, kept unchanged\n";
        RigidPose x;
        if (kind=="prismatic") {
            for (int i=0;i<3;++i) x.position[i]=axis[i]*value;
        } else if (kind!="fixed") x.quaternion=rigid::turn(axis,value);
        return rigid::compose(base,x);
    }
};
}

namespace {
std::string content(Node n) {
    if (!n) return {};
    auto text=xmlNodeGetContent(n);
    std::string s(text?reinterpret_cast<const char*>(text):"");
    xmlFree(text);
    auto begin=s.find_first_not_of(" \n\t\r");
    return begin==s.npos?"":s.substr(begin,s.find_last_not_of(" \n\t\r")-begin+1);
}
void transmissions(Node root,const std::set<std::string>& active,std::ostringstream& notes) {
    std::set<std::string> joints,actuators;
    for (auto t:children(root,"transmission")) {
        auto j=child(t,"joint"),a=child(t,"actuator");
        auto type=content(child(t,"type"));
        auto name=attr(j,"name");
        if (children(t).size()!=3 || (type!="SimpleTransmission" && type!="transmission_interface/SimpleTransmission")
            || !active.count(name) || !joints.insert(name).second || !actuators.insert(attr(a,"name")).second)
            throw Error(name+": invalid transmission type or reference");
        auto attributes=[&](Node node,bool named) {
            for (auto p=node->properties;p;p=p->next)
                if (!named || p->ns || !xmlStrEqual(p->name,BAD_CAST "name"))
                    throw Error(name+": unknown transmission attribute");
        };
        attributes(t,true);
        for (auto c:children(t)) attributes(c,c==a || c==j);
        for (auto c:children(t)) for (auto field:children(c)) {
            attributes(field,false);
            if (!children(field).empty() || !(c==a && tag(field)=="mechanicalReduction")
                    && !((c==a || c==j) && tag(field)=="hardwareInterface"))
                throw Error(name+": unknown transmission field "+tag(field));
        }
        if (auto ratio=child(a,"mechanicalReduction"))
            if (!parse<1>(content(ratio))[0]) throw Error(name+": zero mechanicalReduction");
    }
    if (!joints.empty()) {
        notes<<"SimpleTransmission x"<<joints.size()<<" rad/m joint positions only, no motor conversion:";
        for (auto& n:joints) notes<<" "<<n;
    }
}
}
struct Robot::Model {
    std::vector<Joint> joints;
    std::vector<Visual> visuals;
    Edges edges;
    std::set<std::string> links;
    std::vector<size_t> followers;
    std::set<std::string> dependent;
    void expand(std::map<std::string,double>& values) const {
        for (auto i:followers) {
            auto& j=joints[i];
            auto x=j.multiplier*values.at(j.source)+j.offset;
            if (!std::isfinite(x) || std::abs(x)>std::numeric_limits<float>::max())
                throw Error(j.name+": mimic overflow from "+j.source);
            values[j.name]=x;
        }
    }
    Model(const fs::path& file,const Packages& packages) try {
        std::ifstream input(file,std::ios::binary);
        if (!input) throw Error("Cannot read URDF "+file.string());
        std::string s(std::istreambuf_iterator<char>(input),{});
        std::unique_ptr<xmlDoc,decltype(&xmlFreeDoc)> doc(
            xmlReadMemory(s.data(),int(s.size()),nullptr,nullptr,XML_PARSE_NONET),xmlFreeDoc);
        if (!doc || doc->intSubset || doc->extSubset) throw Error("Invalid URDF or unsupported DTD "+file.string());
        auto root=xmlDocGetRootElement(doc.get());
        if (!root || tag(root)!="robot") throw Error("Expected robot root");
        check(root);
        std::ostringstream notes;
        Palette palette;
        for (auto m:children(root,"material")) {
            auto key=optionalName(m);
            auto tint=material(m);
            if (!key.empty() && (tint || child(m,"texture"))) {
                std::string ref;
                if (auto texture=child(m,"texture")) {
                    if (auto file=xmlGetNoNsProp(texture,BAD_CAST "filename")) {
                        ref=reinterpret_cast<const char*>(file);
                        xmlFree(file);
                    }
                }
                auto definition=std::make_pair(tint,ref);
                auto [it,added]=palette.emplace(key,definition);
                if (!added && it->second!=definition) throw Error("Conflicting material "+key);
            }
        }
        for (auto link : children(root,"link")) {
            auto name=attr(link,"name");
            if (!links.insert(name).second) throw Error("Duplicate link "+name);
            size_t index=0;
            for (auto v : children(link,"visual")) {
                try { visuals.emplace_back(name,v,file.parent_path(),packages,palette,notes,index++); }
                catch (const std::exception& e) { throw Error(name+" visual: "+e.what()); }
            }
        }
        if (links.empty()) throw Error("No links");
        std::set<std::string> seen;
        for (auto j : children(root,"joint")) {
            try {
                Joint joint(j);
                if (!seen.insert(joint.name).second) throw Error("Duplicate joint "+joint.name);
                edges.emplace_back(attr(child(j,"parent"),"link"),joint.target);
                joints.push_back(joint);
            } catch (const Error& e) { throw Error("Joint "+diagnosticName(j)+": "+e.what()); }
        }
        std::map<std::string,double> zero;
        std::set<std::string> active;
        std::map<std::string,std::string> kinds;
        for (auto& j:joints) if (j.kind!="fixed") {
            kinds[j.name]=j.kind;
            if (!j.source.empty()) dependent.insert(j.name);
            else { active.insert(j.name); zero[j.name]=0; }
        }
        while (followers.size()<dependent.size()) {
            auto last=followers.size();
            for (size_t i=0;i<joints.size();++i) {
                auto& j=joints[i];
                if (j.source.empty() || zero.count(j.name)) continue;
                if (!kinds.count(j.source) || (j.kind=="prismatic")!=(kinds.at(j.source)=="prismatic"))
                    throw Error(j.name+": invalid mimic source or units "+j.source);
                if (zero.count(j.source)) { followers.push_back(i); zero[j.name]=0; }
            }
            if (last==followers.size()) {
                for (auto& n:dependent) if (!zero.count(n)) throw Error(n+": mimic cycle");
            }
        }
        expand(zero);
        if (!children(root,"transmission").empty()) {
            try { transmissions(root,active,notes); }
            catch (const Error& e) { throw Error(std::string("transmission: ")+e.what()); }
        }
        if (!notes.str().empty()) std::cerr<<notes.str()<<std::endl;
    } catch (const std::exception& e) {
        throw Error(file.string()+": "+e.what()+". Alternative: Skeleton with external FK");
    }
};
Robot::Robot(Viz& v,const fs::path& path) : Robot(v,path,Packages{}) {}
Robot::Robot(Viz& v,const fs::path& path,const Packages& packages)
    : Robot(v,std::make_shared<Model>(path,packages)) {}
Robot::Robot(Viz& v,std::shared_ptr<Model> m)
    : Skeleton(v,m->edges,m->links,m->visuals.empty()),model(m) {
    for (auto& j : m->joints) if (j.kind!="fixed" && j.source.empty()) names.push_back(j.name);
    for (auto& shape : m->visuals) shape.add(v,links.at(shape.link));
    submit(solve(std::vector<double>(names.size()),names,false));
}
Batch Robot::jointItems(const std::vector<double>& q,const std::vector<std::string>& order) const {
    return solve(q,order,true);
}
Batch Robot::solve(const std::vector<double>& q,const std::vector<std::string>& order,bool warn) const {
    std::map<std::string,double> values;
    for (size_t i=0;i<order.size();++i) {
        auto where = order[i]+" at column "+std::to_string(i);
        if (model->dependent.count(order[i])) throw Error("Extra mimic follower "+where);
        if (std::find(names.begin(),names.end(),order[i])==names.end()) throw Error("Unknown joint "+where);
        if (i>=q.size()) throw Error("Missing value for joint "+where);
        if (!values.emplace(order[i],q[i]).second) throw Error("Duplicate joint "+where);
        if (!std::isfinite(q[i]) || std::abs(q[i])>std::numeric_limits<float>::max()) throw Error("Nonfinite joint "+where);
    }
    if (q.size()>order.size()) throw Error("Extra joint value at column "+std::to_string(order.size()));
    for (auto& name:names) if (!values.count(name)) throw Error("Missing joint "+name);
    model->expand(values);
    Poses local;
    for (auto& j : model->joints) {
        if (j.kind!="fixed" && !values.count(j.name)) throw Error("Missing joint "+j.name);
        local[j.target]=j.pose(j.kind=="fixed" ? 0 : values.at(j.name),warn);
    }
    return items(local);
}
void Robot::setJoints(const std::vector<double>& q,const std::vector<std::string>& order) {
    submit(jointItems(q,order));
}
}
