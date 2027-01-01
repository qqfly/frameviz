# 从源码构建

需要 Node.js 20+、pnpm 10、Python 3.9+、Rust、CMake 与 C++17 编译器。依赖缓存不完整时需要网络。

```sh
pnpm install --frozen-lockfile
python3 -m venv .venv
.venv/bin/python -m pip install -e 'packages/frameviz-py[dev]' build playwright websockets
node scripts/prepare_web_viewer_dist.mjs
pnpm --filter @frameviz/vue build
cargo build --locked --manifest-path packages/frameviz-server/Cargo.toml
```

Windows 将 `.venv/bin/python` 替换为 `.venv/Scripts/python.exe`。运行隔离演示可使用 `.venv/bin/python tests/acceptance/demo.py`。若包含 Vue，先执行 `pnpm --filter @frameviz/vue exec vite build --config vite.acceptance.config.mjs`，再给演示传入 `--vue-dist packages/frameviz-vue/dist-acceptance`。Ctrl+C 结束。

源码开发也可用 `cargo run --manifest-path packages/frameviz-server/Cargo.toml -- 9527` 启动服务；服务绑定回环地址，需要匹配发现记录中的会话凭据。SDK 与运行时的区别见[安装说明](INSTALLATION.md)。
