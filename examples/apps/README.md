# Application examples

The [slider](simple_slider/README.md) and [synthetic robot](urdf_robot/README.md) examples combine a Vue UI with Python or C++ backends. Use the Python environment or C++ install prefix for the matching FrameViz release, and start a Host for the application as described in each example. They do not require an installed global FrameViz App.

In browser mode, both require a separate `FRAMEVIZ_BUSINESS_TOKEN` of at least 32 characters. Put the Host token and business token in the UI fragment as described in each example. Use loopback, disposable state, and synthetic assets for acceptance. Use pnpm tauri:dev and pnpm tauri:build in either example directory for the isolated desktop version.

See [installation](../../docs/INSTALLATION.md) and [validation](../../docs/VALIDATION.md) before running. No public package registry or private service is assumed.
