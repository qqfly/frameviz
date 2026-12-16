# macOS Apple Silicon

## Install and verify

Use the [Python installation guide](INSTALLATION.md#python-on-macos-and-ubuntu) for the matching Apple Silicon wheel. It includes the standalone Host and browser Viewer. For a native window, run `python -m frameviz install-host` in the same environment after the matching desktop archive is published. For offline installation use `python -m frameviz install-host --path /path/to/archive.tar.xz` with the matching archive and its SDK.

Quit an older App after saving your work. Use `python -m frameviz runtime-info` to check the selected executable, release and protocol. If you use C++, follow the [CMake instructions](INSTALLATION.md#c-sdk) and recompile against the matching SDK. Run the [wrist camera example](../examples/README.md#机械臂末端相机) to check that both windows open.

For a downloaded App, verify the release checksum, signature and notarization ticket as described below. Keep the download quarantine attribute intact during first-launch testing. A local development build and the final installed App require separate validation.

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

The builder records the candidate commit and the signed App and submission archive hashes. For the separate desktop archive, use `--prepare-app` to create the signed App, then use `--resume-app` in the same output directory to submit it, retain the submission UUID and log, staple and validate the ticket, and check Gatekeeper. Re-running the resume step waits for the saved submission. The default invocation also builds and notarizes the DMG. Both modes preserve existing installations.

Record the source commit, Apple submission ID, status, log and installed-App checks for this exact archive. A DMG and second-machine installation each require separate evidence.

Verify `codesign --verify --deep --strict`, `xcrun stapler validate` and `spctl --assess --type execute` against the actual App installed from the final desktop archive. Test the first launch with quarantine preserved in a clean destination. Record a simulated quarantine marker separately from a download through a real browser or a second-Mac launch.
