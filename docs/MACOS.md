# macOS Apple Silicon

For current Apple Silicon Python use, follow the [0.5.2 installation guide](INSTALLATION.md#python-052-on-macos-and-ubuntu). The wheel includes the local Host and browser Viewer. Run [the optional desktop installer](INSTALLATION.md#optional-desktop-app) for the signed, notarized App.

## Archived 0.4 DMG

The published 0.4 private preview targets Apple Silicon (M-series) Macs. Its executable and bundle declare macOS 11.0 as the minimum deployment target; runtime acceptance has been executed on the maintainer's macOS 27.2 machine. That declaration is not independent testing on every older macOS version. The other Mac remains a separate acceptance environment.

## Install and start

1. Verify the downloaded DMG's SHA-256 against the accompanying checksums.
2. Open the DMG and drag FrameViz.app to Applications. If an installation already exists, preserve it separately before replacing it.
3. Open FrameViz once to complete macOS's first-open approval. The welcome window appears on the first manual launch. Closing it leaves the App waiting in the background; later manual launches stay in the background. Help → 使用指南 reopens the guide. The standalone App embeds its viewer and does not require Node, Rust, Python or the source checkout just to run.
4. Python discovers a verified FrameViz bundle in `~/Applications/FrameViz.app` or `/Applications/FrameViz.app`, starts it silently if needed, and opens a scene window. An already running Host is reused. Use the App menu to quit; scenes belong to the current Host session and are not persisted across Host restart.

The published 0.4 private preview uses an ad-hoc local signature and has not been submitted for Apple notarization. Downloaded copies can be blocked by Gatekeeper. After checking the source and checksum, if you choose to allow this preview, first attempt to open the App, then use System Settings → Privacy & Security → Open Anyway for this App. Managed Macs may not permit this exception. See [Apple's instructions](https://support.apple.com/en-us/102445).

## Python

The commands below apply to the 0.4 private preview. The 0.5 development tree requires a matching 0.5 App or standalone Host and a 0.5 SDK built from the same candidate.

Python development requires Python 3.9 or newer and the two third-party dependencies declared by the wheel. Installation can require internet access; the SDK folder is not a complete offline Python distribution.

Create a dedicated environment in your own project, then install the explicit wheel from the SDK/Python folder:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install /path/to/SDK/Python/frameviz-0.4.0-py3-none-any.whl
```

When upgrading from the 2026-11-08 private preview, explicitly replace its SDK with the wheel from this new preview. Both previews use protocol/package version 0.4.0; the preview date and SHA-256 identify the exact build:

```sh
.venv/bin/python -m pip install --force-reinstall --no-deps /path/to/new/SDK/Python/frameviz-0.4.0-py3-none-any.whl
```

After App installation and first-open approval, run Python directly; no App-path variable is needed:

```python
import frameviz as fv

viz = fv.open(title="My scene")
viz.add_box(color=(0.2, 0.7, 0.9))
viz.keep_running()
```

The SDK reads the current user's matching discovery record. Automatic installation lookup checks the bundle identifier, declared executable and executable location; it does not launch unrelated apps by name. `FRAMEVIZ_TAURI_APP` remains an optional override for custom locations. Protocol versions with the same major and minor number accept different patches; incompatible versions report which side needs upgrading. A Host started by Python stays available to connected SDKs and Viewers when its launcher exits. It removes its discovery record and quits once the launcher has exited and the last client has disconnected. A manually started App is managed by the user. SDK background starts do not consume the first manual welcome. The welcome preference is separate from host.json and retained across Host shutdown.

## C++ and Vue

The current 0.5 C++ SDK automatically locates and starts a compatible App
in `~/Applications` or `/Applications` when `Viz::open()` needs one. An App
it starts quits after the launching process and the last connected client
leave. The interactive C++ examples close their own views on Ctrl+C. An App
started manually remains available until you quit it.

Copy SDK/Cpp out of the mounted image before unmounting it. Configure a C++17 project with CMAKE_PREFIX_PATH pointing to that copied directory, use `find_package(frameviz 0.4.0 EXACT CONFIG REQUIRED)`, and link `frameviz::cpp`. The preview SDK bundles its pinned IXWebSocket static transport without TLS/zlib; it is for this local WS deployment and requires no Homebrew runtime libraries. A compiler/Xcode Command Line Tools and CMake are development prerequisites.

SDK/JavaScript contains the local protocol/core/Vue tarballs. Vue embedding still requires its third-party dependencies and a backend to provide the Host session credential; never hardcode credentials in source. See the Vue README and external app template.

## Reproduce the native App

Install source development dependencies as described in the root README. The preview builder intentionally uses ad-hoc signing and does not read a personal signing identity or submit anything to Apple:

```sh
bash scripts/release/build-macos-preview.sh /new/absolute/output
```

It builds the native App, collects the Cargo normal dependency graph for Apple Silicon, copies license notices and complete MPL component source, and verifies the local signature. Missing packaged license texts are read from the exact upstream commits recorded in published crates, using public GitHub endpoints. This can require network access even when compilation caches are complete. A notice inventory is not a vulnerability scan or legal approval.

C++ SDK builders that bundle IXWebSocket v11.4.5 can run `scripts/release/fix_cpp_sdk_metadata.py --ix-version 11.4.5 <sdk-prefix>` after installation. This removes the upstream generated absolute prefix and records the actual dependency tag rather than an inherited parent-project version. SDK versions must match the actual selected source.

Native startup acceptance requires an explicit bundle and a logged-in desktop:

```sh
FRAMEVIZ_APP_EXECUTABLE=/path/to/FrameViz.app/Contents/MacOS/frameviz \
python3 -m pytest tests/acceptance/test_macos_app.py -q
```

The observer uses public CoreGraphics window metadata filtered by the launched PID. With existing Accessibility permission it presses that process's native close button; no permission prompt is requested. It does not attach to installed apps by name. Startup checks cover welcome-once, headless startup and continued service after closing the welcome. Use a temporary HOME/discovery/log path for every additional runtime check. `native_acceptance.py` accepts FRAMEVIZ_NATIVE_APP_EXECUTABLE; `browser_acceptance.py` accepts FRAMEVIZ_ACCEPTANCE_APP_EXECUTABLE to exercise the packaged Host and embedded HTTP viewer with Node absent from its PATH. Full native pointer/keyboard use and the other Mac's installation remain separate manual checks.

## Open source and signing

MIT controls reuse of the project's first-party source; it does not bypass macOS distribution checks. Users can build from source without owning the maintainer's Developer ID certificate. Local/ad-hoc signatures provide code integrity without a verified developer identity.

Developer ID signing identifies the developer and exposes the certificate's registered identity. Apple notarization is a separate check; Developer ID signing alone does not ensure Gatekeeper will accept a downloaded App. An organization can sign with its own identity, while an individual's certificate can reveal their legal name. Keep all private keys, signing configuration and notarization credentials outside the repository.

For ordinary end-user distribution, use Developer ID signing plus notarization after the maintainer selects that workflow. See [Tauri signing](https://v2.tauri.app/distribute/sign/macos/) and [Apple notarization](https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution). The local preview remains an explicitly unnotarized test build.


## Developer ID build

The separate `scripts/release/build-macos-signed.sh /new/absolute/output` builder uses an installed **Developer ID Application** certificate selected through `FRAMEVIZ_SIGNING_IDENTITY`. Set `FRAMEVIZ_NOTARY_PROFILE=qqfly-apple-notary`, the default profile. Run `xcrun notarytool history --keychain-profile qqfly-apple-notary` to verify credentials. An empty history is valid. Keep the account's App-specific password in Keychain. [Apple notarization credentials](https://developer.apple.com/documentation/security/customizing-the-notarization-workflow).

The builder records the candidate commit and the signed App and submission archive hashes. For a wheel, use `--prepare-app` to create the signed App, then use `--resume-app` in the same output directory to submit it, retain the submission UUID and log, staple and validate the ticket, and check Gatekeeper. Re-running the resume step waits for the saved submission. The default invocation also builds and notarizes the DMG. Both modes preserve existing installations.

Record the exact source, Apple submission results and installed-App checks for each artifact. The 0.5.0rc1 App has completed signing, notarization and local installed-wheel validation. Any new DMG or second-machine validation needs its own acceptance record.

Verify `codesign --verify --deep --strict`, `xcrun stapler validate` and `spctl --assess --type execute` against the actual App installed from the final wheel. Test the first launch with quarantine preserved in a clean destination. Record a simulated quarantine marker separately from a download through a real browser or a second-Mac launch.
