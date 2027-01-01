#!/usr/bin/env bash
# Run outside the checkout, on the exact Jammy-built batch. No desktop launches.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
dist=${1:?absolute release directory}
root=${2:?new absolute scratch directory}
[[ "$dist" = /* && "$root" = /* && ! -e "$root" && "$(uname -m)" =~ ^(aarch64|arm64)$ ]]
unset DISPLAY WAYLAND_DISPLAY BROWSER PWDEBUG DEBUG FRAMEVIZ_HOST_PATH FRAMEVIZ_TAURI_APP FRAMEVIZ_WS_SERVER_CMD FRAMEVIZ_DISCOVERY_PATH FRAMEVIZ_HOST PYTHONPATH
source /etc/os-release
[[ "$ID" == ubuntu && "$VERSION_ID" =~ ^(22|24)\.04$ ]]
echo "Ubuntu $VERSION_ID $(uname -m) $(getconf GNU_LIBC_VERSION) GCC $(g++ -dumpfullversion)"
(cd "$dist"; sha256sum -c SHA256SUMS)
mkdir "$root"
cd "$root"
export HOME="$root/home" FRAMEVIZ_HOME="$root/state" FRAMEVIZ_TOOLS_BROWSER="$root/receive"
mkdir -m 700 "$HOME" "$FRAMEVIZ_HOME"
printf '%s\n' '#!/bin/sh' 'umask 077' 'printf "%s\n" "$1" >"$FRAMEVIZ_HOME/uri"' >receive
chmod 700 receive
if [[ -n "${OFFLINE_PIP_WHEEL:-}" ]]; then
    python3 -m venv --without-pip env
    PYTHONPATH="$OFFLINE_PIP_WHEEL" env/bin/python -m pip install pip
else
    python3 -m venv env
fi
env/bin/python -m pip install "$dist"/frameviz-*-manylinux_2_35_aarch64.whl
env/bin/python -m pip check
env/bin/python -m zipfile -e "$dist"/FrameViz-*-examples.zip examples-zip
mkdir one "moved sdk" standalone
tar xzf "$dist"/FrameViz-*-cpp-sdk-linux-arm64.tar.gz -C one --strip-components=1
tar xzf "$dist"/FrameViz-*-cpp-sdk-linux-arm64.tar.gz -C "moved sdk" --strip-components=1
env/bin/python -m tarfile -e "$dist"/FrameViz-*-linux-arm64-standalone.tar.xz standalone
cmp standalone/frameviz-server one/bin/frameviz-server
standalone/frameviz-server --build-info --version
cat >CMakeLists.txt <<'END'
cmake_minimum_required(VERSION 3.18)
project(consumer LANGUAGES CXX)
find_package(frameviz REQUIRED CONFIG)
if(TARGET frameviz::urdf OR TARGET frameviz::timeline OR TARGET LibXml2::LibXml2)
  message(FATAL_ERROR "Core consumer imported Tools or XML")
endif()
add_executable(core main.cpp)
target_link_libraries(core PRIVATE frameviz::cpp)
END
cat >main.cpp <<'END'
#include <frameviz/viz.hpp>
#include <iostream>
int main() {
    using namespace frameviz;
    auto v = Viz::open("", "ARM64", 960, 640, true, std::nullopt, WindowMode::Manual);
    auto h = v->addBox({1,1,1},{0,0,.5f});
    std::cout << "READY " << v->viewId() << " " << v->sceneId() << " " << h << std::endl;
    std::cin.get();
    auto p = v->getTransform(h,TransformSpace::World).pos;
    if (p[0] != 1 || p[1] != 0 || p[2] != .5f) return 11;
    std::cout << "C++ world readback 1 0 0.5" << std::endl;
    v->close();
}
END
for sdk in one 'moved sdk'; do
    cmake -G "Unix Makefiles" -S . -B build -Dframeviz_DIR="$root/$sdk/lib/cmake/frameviz" \
        -DIXWEBSOCKET_LIBRARY:FILEPATH="$root/one/lib/libixwebsocket.a" \
        -DCMAKE_DISABLE_FIND_PACKAGE_LibXml2=ON -DCMAKE_BUILD_TYPE=Release
    cmake --build build -j2
    env/bin/python - "$sdk" <<'PYTEST'
from pathlib import Path
import shlex
import sys
cmd = Path("build/CMakeFiles/core.dir/link.txt").read_text()
print(cmd)
libs = {(Path("build")/p).resolve() for p in shlex.split(cmd) if p.endswith(".a")}
assert libs == {(Path(sys.argv[1])/"lib"/p).resolve() for p in ("libframeviz-cpp.a", "libixwebsocket.a")}
PYTEST
done
if grep -q "/one/lib/" build/CMakeFiles/core.dir/link.txt; then exit 1; fi
cmake -S examples-zip/examples/tools/cpp -B tools -DCMAKE_PREFIX_PATH="$root/moved sdk" -DCMAKE_BUILD_TYPE=Release
cmake --build tools --target urdf_pose timeline_points -j2
for exe in standalone/frameviz-server build/core tools/bin/urdf_pose tools/bin/timeline_points; do
    readelf -h "$exe" | grep 'AArch64'
    ldd "$exe"
    readelf --version-info "$exe" | grep -oE 'GLIBC(XX)?_[.0-9]+' | sort -Vu | paste -sd ' '
done
env/bin/python -I -m frameviz runtime-info
env/bin/python -I "$here/check_arm_install.py" python
env/bin/python -I -m frameviz install-host --path "$dist"/FrameViz-*-linux-arm64-standalone.tar.xz
# Use a new state: C++ must cold-start without Python's shared copy.
export FRAMEVIZ_HOME="$root/cpp-state"
"moved sdk/install-runtime.sh"
"moved sdk/install-runtime.sh"
env/bin/python -I "$here/check_arm_install.py" cpp
printf '\n' | tools/bin/urdf_pose --no-window
printf '\n' | env/bin/python -I examples-zip/examples/tools/python/urdf_pose.py --no-window
echo "Verified ARM64 $VERSION_ID"
