#!/usr/bin/env bash
# Native build. Requires the locked Viewer dist (scripts/prepare_web_viewer_dist.mjs).
set -euo pipefail
cd "$(dirname "$0")/../.."
out=${1:?new absolute output directory}
revision=${2:-$(git rev-parse HEAD)}
source /etc/os-release
[[ "$ID:$VERSION_ID" == ubuntu:22.04 && "$(uname -m)" =~ ^(aarch64|arm64)$ ]] || exit 2
[[ "$out" = /* && ! -e "$out" && -s packages/frameviz-web-viewer/dist/index.html ]]
stage=$(mktemp -d "${out}.build.XXXXXXXX")
echo "Stage $stage"
export CARGO_TARGET_DIR=${CARGO_TARGET_DIR:-$stage/target}
cargo build --locked --release --manifest-path packages/frameviz-server/Cargo.toml
install -m 755 "$CARGO_TARGET_DIR/release/frameviz-server" "$stage/frameviz-server"
cargo metadata --locked --format-version 1 --filter-platform aarch64-unknown-linux-gnu --manifest-path packages/frameviz-server/Cargo.toml >"$stage/metadata.json"
python3 scripts/release/collect_macos_licenses.py --metadata "$stage/metadata.json" --resources "$stage/notices"
ix=()
if [[ -n "${FETCHCONTENT_SOURCE_DIR_IXWEBSOCKET:-}" ]]; then
    ix+=("-DFETCHCONTENT_SOURCE_DIR_IXWEBSOCKET=$FETCHCONTENT_SOURCE_DIR_IXWEBSOCKET")
fi
cmake -S packages/frameviz-cpp -B "$stage/build" -DCMAKE_INSTALL_PREFIX="$stage/sdk" \
    -DCMAKE_BUILD_TYPE=Release -DFRAMEVIZ_BUILD_TESTS=OFF -DFRAMEVIZ_BUILD_TOOLS=ON \
    -DCMAKE_POLICY_VERSION_MINIMUM=3.5 -DCMAKE_DISABLE_FIND_PACKAGE_IXWebSocket=ON "${ix[@]}"
cmake --build "$stage/build" --parallel "${CMAKE_BUILD_PARALLEL_LEVEL:-2}"
cmake --install "$stage/build"
bash scripts/release/package-linux-arm64.sh "$stage" "$out" "$revision" "${3:-}"
