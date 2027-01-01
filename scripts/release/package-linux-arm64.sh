#!/usr/bin/env bash
# Assemble a native Jammy build. All outputs are private until both OS checks pass.
set -euo pipefail
cd "$(dirname "$0")/../.."
stage=${1:?absolute build stage}
out=${2:?new absolute output directory}
revision=${3:?full source revision}
[[ "$stage" = /* && "$out" = /* && ! -e "$out" ]]
source /etc/os-release
[[ "$ID:$VERSION_ID" == ubuntu:22.04 && "$(uname -m)" =~ ^(aarch64|arm64)$ ]] || exit 2
host="$stage/frameviz-server"
readelf -hW "$host" | grep -E 'Machine:.*AArch64'
readelf -lW "$host" | grep -F '/lib/ld-linux-aarch64.so.1]'
readelf -dW "$host" | grep NEEDED
ldd "$host"
python3 -m build --no-isolation --wheel --outdir "$stage/python" packages/frameviz-py
python3 scripts/release/fix_cpp_sdk_metadata.py "$stage/sdk" --ix-version 11.4.5
args=(--standalone-host "$host" --standalone-notices "$stage/notices" --source-revision "$revision")
if [[ -n "${4:-}" ]]; then args+=(--candidate-source-sha256 "$4"); fi
mkdir "$out"
python3 scripts/release/build_runtime_wheel.py "$stage"/python/frameviz-*-none-any.whl "$out" "${args[@]}"
python3 scripts/release/build_cpp_sdk.py "$stage/sdk" "$out" "${args[@]}"
version=$(python3 -c 'from packaging.utils import parse_wheel_filename; import os,sys; print(parse_wheel_filename(os.path.basename(sys.argv[1]))[1])' "$out"/*.whl)
python3 scripts/release/build_examples_zip.py "$out/FrameViz-$version-examples.zip" --source-ref "$revision"
(cd "$out"; sha256sum FrameViz-* frameviz-*.whl >SHA256SUMS; sha256sum -c SHA256SUMS)
