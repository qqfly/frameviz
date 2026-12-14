# Validation

Run checks from this source tree after dependency installation. Report passing, failing, skipped, disabled, and unrun tests separately. A zero exit code from a script that records failures in JSON is not sufficient evidence.

```sh
node scripts/sync-version.mjs --check
python3 scripts/check_source.py
pnpm test
.venv/bin/python -m pytest packages/frameviz-py/tests tests/acceptance/test_portable.py tests/acceptance/test_standalone.py tests/acceptance/test_host_contracts.py tests/acceptance/test_host_boundaries.py tests/acceptance/test_maintenance.py -q
cargo test --locked --manifest-path packages/frameviz-server/Cargo.toml
ctest --test-dir .cache/cpp-release --output-on-failure
```

Real Host/browser acceptance lives under `tests/acceptance`. It covers SDK-to-Host-to-viewer transport, synthetic model loading, physical mouse camera/pick/Gizmo interaction, refresh, and Vue mounting. Installed consumers must come from independently built wheels, C++ install prefixes, and JS tarballs. A source-linked demo is not a substitute for package consumption.

Use a temporary HOME, independent ports, and an explicit discovery path for every Host/native run. Never attach test tools to an installed app by name. The manual demo and Host fixtures use local synthetic data. A native programmatic window/camera check does not replace visual/interactive native acceptance.

Record source and actual binary hashes, commands, dependency environment, actual execution counts, and necessary failure evidence. Reuse build caches by toolchain, cap ordinary new evidence at 256 MiB and this validation task at 2 GiB, and stop rather than silently discarding failures. Detailed local validation receipts belong outside distributable source. CI definitions are execution entry points; only an actual CI run provides platform evidence.

The optional C++ model HTTP harness is built from `tests/acceptance/cpp`. Set `FRAMEVIZ_ASSET_TEST_BINARY` to `asset_harness` when running `test_cpp_assets.py`; absent harnesses are reported as skips. It checks the explicit model root, hidden and encoded-hidden paths, sibling/symlink escapes, private file types, local CORS, and foreign Origin rejection.

Set `FRAMEVIZ_CPP_FIND_HOST` to the installed SDK `find_host` executable when running `test_cpp_root.py`. This regression checks that missing, unrelated, and legacy project identities cannot be selected for automatic startup; the matching standalone tree remains discoverable. The source scanner allows a newly initialized Git repository; the source exporter always excludes Git metadata and history.

For explicit packaged-App startup/native/embedded-viewer checks on macOS, see [MACOS.md](MACOS.md). A visible startup window and headless behavior are checked separately, and actual native interaction is not inferred from a successful build.


Develop and test on a task branch, then open a pull request targeting `main`. Ubuntu contracts run when that PR opens, receives new commits or reopens. At the candidate stage, dispatch the full **CI** matrix and **Ubuntu runtime preview** for the candidate ref. **Candidate source archive** also calls the full matrix before producing its archive. Compare the run's SHA with the candidate before reviewing the results. Keep the original test failure and any later rerun together.

### Windows x64 and MSVC

For a branch containing the Windows checks, dispatch **CI** with a full product commit. An empty Windows input keeps the ordinary Ubuntu and macOS matrix. The existing CI entry point works before the dedicated workflow is available on the default branch.

```sh
driver=$(git branch --show-current)
product=$(git rev-parse HEAD)
gh workflow run ci.yml --ref "$driver" -f windows_product_sha="$product"
```

Use a pushed driver branch. Set `product` to the full reviewed SHA to test a separate source revision. Once `windows.yml` exists on the default branch, **Windows x64 acceptance** can also be dispatched directly with an optional `product_sha`. Omitting it builds the selected ref. Normal pushes and PRs do not request Windows runners.

The two Windows builds verify the product tree and record both SHAs. One builds the Viewer, standalone Host, wheel and installed C++ libraries with detached consumers. The other builds the Viewer and an unsigned Tauri MSI. A fresh runner checks the artifact hashes, installs the wheel in a clean environment and installs the MSI. The two artifact archives expire after seven days. They contain unsigned test builds. A build can succeed while the installed checks fail.

Read the console event, process exit and explicit close results separately. A forced teardown only cleans up a test process. Chromium covers real rendering and picking. The native check opens WebView2 windows and closes them through the control service. Python passes `FRAMEVIZ_TAURI_APP` explicitly. The C++ probe searches without any FrameViz overrides and separately checks the explicit path. Before the Python launch, the MSI runner starts the installed SDK's Hello World with no connection target or runtime override. It checks the actual App image, parent PID, native window, Viewer readiness, scene objects, live camera reply and shutdown. The SDK runner also tests stale and malformed candidates independently of the installed machine. For manual sign-off, use an isolated Windows desktop to click, orbit and close with the system button in both client exit orders. Confirm the remaining client can still work, verify final resource counts and check browser refresh separately.
