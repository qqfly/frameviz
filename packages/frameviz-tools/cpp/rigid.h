#pragma once
#include <frameviz/types.hpp>
#include <cmath>
#include <stdexcept>

namespace frameviz::tools::rigid {
inline Quat unit(Quat q) {
    double len = std::hypot(std::hypot(q[0],q[1]),std::hypot(q[2],q[3]));
    if (!std::isfinite(len) || !len) throw std::invalid_argument("Invalid quaternion");
    for (auto& x : q) x /= len;
    return q;
}
inline Quat multiply(const Quat& a, const Quat& b) {
    return {a[3]*b[0]+a[0]*b[3]+a[1]*b[2]-a[2]*b[1],
            a[3]*b[1]+a[1]*b[3]+a[2]*b[0]-a[0]*b[2],
            a[3]*b[2]+a[2]*b[3]+a[0]*b[1]-a[1]*b[0],
            a[3]*b[3]-a[0]*b[0]-a[1]*b[1]-a[2]*b[2]};
}
inline Quat conjugate(Quat q) { return {-q[0],-q[1],-q[2],q[3]}; }
inline Vec3 rotate(Quat q, Vec3 p) {
    auto v = multiply(multiply(q,{p[0],p[1],p[2],0}),conjugate(q));
    return {v[0],v[1],v[2]};
}
inline RigidPose compose(RigidPose a, RigidPose b) {
    auto p = rotate(a.quaternion,b.position);
    for (int i=0;i<3;++i) p[i]+=a.position[i];
    return {p,unit(multiply(a.quaternion,b.quaternion))};
}
inline RigidPose inverse(RigidPose x) {
    auto q = conjugate(x.quaternion);
    for (auto& v : x.position) v = -v;
    return {rotate(q,x.position),q};
}
inline Quat turn(Vec3 axis, double angle) {
    const float s = std::sin(angle/2);
    return unit({axis[0]*s,axis[1]*s,axis[2]*s,float(std::cos(angle/2))});
}
}
