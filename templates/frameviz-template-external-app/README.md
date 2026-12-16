# FrameViz external application example

This example uses a Vue UI, a Python or C++ business backend, and FrameViz protocol 0.6.0. It demonstrates a slider-controlled scene. See the root installation guide for source builds and local SDK packages.

The packaged devkit includes the matching JavaScript tarballs. If you generated the app directly from a source checkout, first build the three SDK packages there and run `FRAMEVIZ_REPO=/path/to/FrameViz pnpm run setup:local-sdk` in the generated app. This links the local packages without requiring a public npm release.

Set `FRAMEVIZ_BUSINESS_TOKEN` to a random token of at least 32 characters before starting the backend. Supply it to the UI in the URL fragment as `business_token=<value>`. The Host Viewer credential is separate: `#token=<Host session token>&business_token=<business token>`. Do not write either value into source, build output, or persistent logs.

The backend validates a local Origin and the business token before sending state or accepting commands. The token authorizes this local example, including its configured viewer binding; fine-grained remote-user permissions are not implemented. Missing credentials fail closed.

The Python business service selects `frameviz-business` from the browser's offered WebSocket protocols. Clients supply the separate credential as `token.<business token>`; that credential is not echoed as the selected protocol.

Use `FRAMEVIZ_PYTHON` to select a Python interpreter, `FRAMEVIZ_HOME` for state, `FRAMEVIZ_RUNTIME_MANIFEST` for an explicit runtime manifest, and `CMAKE_PREFIX_PATH` for the C++ SDK. No internal installation directory is searched. The standalone template's packaged desktop credential injection and complete installer still need target-platform acceptance.

Run `python3 scripts/generate_samples.py` from the project root to reproduce the MIT synthetic data. User-supplied model roots must be explicit; model assets are never inferred from another project.

Install the matching FrameViz 0.6.0 Python wheel before the third-party requirements. The generator includes LICENSE, NOTICE and third-party notices. Choose a production identifier before distributing an application.
