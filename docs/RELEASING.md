# Releasing

[Ubuntu ARM64 build and acceptance](UBUNTU_ARM64.md) is a separate, mandatory Linux release lane for 0.7.1. Build once on Jammy, consume the same SDK and wheel on Jammy and Noble. Desktop/AppDir instructions apply only to existing desktop targets. Include the ARM64 wheel, SDK and standalone archive in the final inventory, and keep one shared examples ZIP.

[FrameViz 0.7.1 安装、曲线回放与迁移 · Installation, Tools and migration](CANDIDATE.md)

## Browser wheel and C++ SDK artifacts

Use a fresh SDK install prefix and CMake 3.18 or newer. The full build needs LibXml2 headers. Check that the chosen IXWebSocket archive matches the target architecture and minimum OS. On macOS the system package lookup can pick up a newer Homebrew build even with a local FetchContent directory. Pin IXWebSocket_DIR to a compatible build and check all archive members before distributing.

Test the installed wheel in a fresh interpreter. Drawing should work without loading frameviz.tools. Import the tools explicitly and compare the served Timeline page to the source in packages/frameviz-py/frameviz/tools/index.html. Configure a core-only consumer, a timeline consumer with XML discovery disabled, then all components from the same relocated prefix.

Build the bundled Web Viewer with `node scripts/prepare_web_viewer_dist.mjs`, then build the standalone Rust binary on the target environment. Use the source commit's version for the SDK and standalone Host. On Apple Silicon, build for the declared macOS deployment target. For x86-64 Ubuntu, use the oldest supported build environment and audit the resulting binary and wheel before assigning any public compatibility tag.

```sh
revision=$(git rev-parse HEAD)
target=$(rustc -vV | sed -n 's/^host: //p')
scratch=$(mktemp -d)
cargo build --locked --release --manifest-path packages/frameviz-server/Cargo.toml
cargo metadata --locked --format-version 1 --filter-platform "$target" \
  --manifest-path packages/frameviz-server/Cargo.toml > "$scratch/server-metadata.json"
python scripts/release/collect_macos_licenses.py \
  --metadata "$scratch/server-metadata.json" --resources "$scratch/notices"
python -m build --wheel --outdir "$scratch/plain" packages/frameviz-py
host=packages/frameviz-server/target/release/frameviz-server
python scripts/release/build_runtime_wheel.py "$scratch"/plain/frameviz-*-py3-none-any.whl dist/browser \
  --standalone-host "$host" --standalone-notices "$scratch/notices" --source-revision "$revision"

cmake -S packages/frameviz-cpp -B .cache/cpp-release -DCMAKE_BUILD_TYPE=Release -DFRAMEVIZ_BUILD_TESTS=OFF
cmake --build .cache/cpp-release --parallel
cmake --install .cache/cpp-release --prefix "$PWD/.cache/cpp-sdk-release"
python scripts/release/build_cpp_sdk.py .cache/cpp-sdk-release dist/cpp \
  --standalone-host "$host" --standalone-notices "$scratch/notices" --source-revision "$revision"
```

The intermediate universal wheel can also be used by the desktop release builder to bind official desktop archives. To ship those assets with the platform wheels, use the manifest-stamped universal wheel produced by that builder as the browser wheel input.

For candidate acceptance, install the final wheel in an isolated environment with no existing App or Host. Disable network access after pulling the Python dependencies, then run the default Python entry point. Verify browser or headless startup, rendering and interactive input. Quit Python and compile an independent CMake project from the extracted C++ SDK. Run it cold against the runtime installed by Python. Repeat with a separate user state provisioned only through the C++ archive. Keep desktop release acceptance separate from browser-wheel acceptance.

For reference, the [0.5.2 PyPI release](https://pypi.org/project/frameviz/0.5.2/) contains platform wheels with the browser Viewer and standalone Host. The [matching GitHub Release](https://github.com/qqfly/frameviz/releases/tag/v0.5.2) provides the desktop archives, C++ SDKs, and common examples ZIP. Local builds and manual CI prepare and check new artifacts.

1. Review the [changelog](../CHANGELOG.md) for user-facing features, compatibility changes, fixes, and known limitations. Keep candidate changes under Unreleased until publication. For 0.6.0, verify that the packaged examples and external applications build outside the repository against the installed SDK. On macOS repeat background PNG capture and live camera queries with the original window visible, covered and minimized. Record timeouts separately from animation completion. Run source/privacy, license, version, contract, and installed-consumer checks against the exact source manifest.
2. Build source, wheel, JS SDK, and C++ archives into a new output directory. Include LICENSE, NOTICE, dependency license files, source identity, and artifact hashes.
3. Generate a dependency inventory for the exact build. A lockfile-based source SBOM is not a full binary linkage, vulnerability, or redistribution audit; separately identify system libraries and platform/signing assets.
4. Verify every archive's paths, required icons/resources, notices, and absence of caches, credentials, local paths, internal tools, and historical Git data.
5. Install on clean target environments, exercise real Python/C++/Vue consumers, and verify uninstall/upgrade ownership. Native packaging, signing, and platform support require actual target evidence.
6. The maintainer decides the final repository URL, registry namespaces, security contact, platform support, and publication. No links are fabricated before these destinations are configured.

`python3 scripts/release/export_source.py /new/output/source` works without Git and uses an explicit source manifest. The manifest is refreshed by `python3 scripts/update_source_manifest.py` after intentional source changes. `local-release.sh` requires a new output directory and fails on build errors. The repository has no inherited commit history; old project provenance stays in the private transition records, not the new distributable history.

From a clean candidate checkout, run `python3 scripts/release/build_examples_zip.py /new/output/FrameViz-0.7.1-examples.zip` to build the shared Python/C++ examples archive. When building from an exported source tree, pass `--source-ref` with its candidate commit to pin links to repository-only documentation. Extract the produced ZIP to a path with spaces and use the installed SDK to test the documented commands. The [examples guide](../examples/DOWNLOAD.md) lists the required runtime and optional renderer.

To prepare the native download manifest for both platform wheels, build the intermediate SDK-only wheel, the App from the [Developer ID signing workflow](MACOS.md), and the two native Linux runtimes from the [Ubuntu AppDir recipe](PYTHON_LINUX_RELEASE.md). On the Mac with `wheel` installed, run:

```sh
revision=$(git rev-parse HEAD)
python scripts/release/build_host_distribution.py /new/sdk/frameviz-0.6.0-py3-none-any.whl /new/distribution \
  --source-revision "$revision" \
  --mac-app /new/signed/FrameViz.app --mac-source-revision "$revision" \
  --linux-desktop /new/runtime/desktop.tar.xz --linux-host /new/runtime/frameviz-server \
  --linux-host-notices /new/preview/standalone/notices --linux-source-revision "$revision"
```

This step produces the manifest-stamped universal wheel and three runtime archives. Use this wheel as input to both platform wheel builds described above. Install the final platform wheels into fresh environments and test `python -m frameviz install-host --path ARCHIVE`, repeating with the other platform and Linux standalone role. Verify the installed Mac App with `codesign --verify --deep --strict`, `xcrun stapler validate`, and a Gatekeeper assessment. Complete native window checks before making the files available. Include all three archives, the matching Linux corresponding source, the examples ZIP and their checksums in the versioned GitHub Release. With publication approval, confirm that the exact pinned assets are accessible before publishing the platform wheels on PyPI.

When reusing verified native builds, supply their original source revisions with `--mac-source-revision` and `--linux-source-revision`. Record which checks carry forward and rerun installation checks on the new distribution files.

Run `python -m twine check --strict` on the final wheels. Preview the description from the built wheel and check that the demo plays, the example link opens, and the quick start works with the installed package. After publication, verify that PyPI renders the page and plays the demo through its image proxy.

The [Ubuntu AppDir recipe](PYTHON_LINUX_RELEASE.md) also records the bundled Linux wheel experiment and its platform-tag requirements.

For local development run node scripts/sync-version.mjs --check before packaging. Pin the frameviz wheel, seven Tools examples and the CMake numeric base. Rebuild the source manifest with the protocol number. Supply --source-ref to build_examples_zip.py. Ship one wheel and one complete C++ SDK per supported target. The SDK assembler requires all three Tools libraries. A local core-only build is for development. Public workflows require separate validation.
