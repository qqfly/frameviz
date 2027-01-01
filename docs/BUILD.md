# Build from source

Use Node.js 20+, pnpm 10, Python 3.9+, Rust, CMake, and a C++17 compiler. Network access is needed unless dependency caches are complete.

```sh
pnpm install --frozen-lockfile
python3 -m venv .venv
.venv/bin/python -m pip install -e 'packages/frameviz-py[dev]' build playwright websockets
node scripts/prepare_web_viewer_dist.mjs
pnpm --filter @frameviz/vue build
cargo build --locked --manifest-path packages/frameviz-server/Cargo.toml
```

On Windows, replace `.venv/bin/python` with `.venv/Scripts/python.exe`. Run `.venv/bin/python tests/acceptance/demo.py` for an isolated scene. To include Vue, first run `pnpm --filter @frameviz/vue exec vite build --config vite.acceptance.config.mjs`, then pass `--vue-dist packages/frameviz-vue/dist-acceptance` to the demo. Stop with Ctrl+C.

For source development, start `cargo run --manifest-path packages/frameviz-server/Cargo.toml -- 9527`. It binds loopback and requires a token from its matching discovery record. [Installation](INSTALLATION.md) describes SDK and runtime paths.
