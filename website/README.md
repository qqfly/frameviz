# FrameViz 网站

产品站从这个仓库构建。英文首页在 `https://frameviz.qqfly.net/`，中文首页在 `/zh/`。qqfly 主站的“开源项目”页面分别链接机器人教程和 FrameViz。这里的工作流只生成静态文件，由主站维护者另行发布。

## 本地运行

在仓库根目录安装 pnpm 工作区依赖，供教程直接使用 FrameViz Core。网站的 VitePress 和 Vue 使用单独的 npm 锁文件。开发和检查使用 Node.js 22、pnpm 10 和 Python 3.14。

```sh
pnpm install --frozen-lockfile
cd website
npm ci --ignore-scripts --no-audit --no-fund
npm run dev
```

修改 `tools/` 或 `content/` 后重新运行生成步骤。静态预览用下面的命令，浏览器打开 `http://127.0.0.1:4173/`。预览页带有 `noindex`。

```sh
npm run build
npm run check
npm run preview
```

## 内容和渲染

- 首次访问时外观跟随系统。点击语言链接旁的太阳或月亮图标可直接切换为浅色或深色，偏好保存在当前站点的 `frameviz-appearance` 键中。`appearance.js` 在首屏显示前设置主题，并向三维视图提供配色。`night.css` 负责页面、控件和媒体预览。新增示例时，检查切换外观后相机和输入值能否保留。
- 主页、教程和 API 的 Vue 组件在 `docs/.vitepress/theme/`。首页和教程共用 `DebugLab.vue` 和 `LiveDemo.vue`。九点示例的实录入口位于 Python 接入 C++ 教程，原 `#reproduce` 链接仍可使用。首页的离线 HTML 随页面滚动自动载入，系统偏好减少动态效果时保留手动播放。Vue 模块使用浏览器端渲染控件示例。教程中的 `LiveDemo.vue` 在读者滚动到示例附近时加载 `live.js` 和仓库里的 FrameViz Core。浏览器在本地渲染和处理交互，不启动 Host，也不执行 Python 或 C++。交互示例直接显示画布，加载失败时自动显示原有截图或分步实录。需要对照不同步骤的静态教程保留切换按钮。
- 教程目录里的“交互示例”列出点云、操作轴、采样、线段、网格、滑条、相机和离线动画等示例。跨语言教程也能直接平移和拾取点云。点选、双视图、实例化、相机投影的入口分别是 `/docs/picking/#live`、`/docs/target_trajectory/#live`、`/docs/instancing/#live`、`/docs/projection/#live`。中文链接在路径前加 `/zh`。
- `/docs/#group-debug` 下的三组案例使用 0.5.2 公开接口。源码快照取自 `5f88283` 的 `07_debugging`，保留两个 SDK 的入口、检查脚本和构建依赖。单独的 `docs/public/downloads/frameviz-debugging-0.5.2.zip` 只构建这三个目标。`tools/prepare.py` 核对 SHA-256，从包里提取源码供两种语言共用。更新时请同时检查 `DebugArticle.vue` 的行号、本地命令、`debugMath.js` 的输入和计算、`debugScene.js` 的视角及三张静态备用图。
- `content/original.json` 关联教程和仓库中的 22 对发行示例。网站专用的运行脚本、结果图、离线 HTML 分别放在 `docs/public/demos/`、`docs/public/results/`、`docs/public/downloads/`。跨语言协作下载包来自 `content/handoff/`，API 小程序来自 `content/snippets/`。
- `tools/reference.py` 提取公开声明，`content/reference.txt`、`content/parameters.txt` 等文件维护使用说明。两种语言的声明共用一份来源。每次升级要复核参数含义、事件字段、重载和代码能否运行。示例按钮用 `tools/api_examples.py` 按语言匹配源码中的名称，相关教程另列。名称匹配不能证明运行行为。
- `tools/prepare.py` 和 `tools/english.py` 生成中英文路由和内容。请修改输入文件，生成页和带 `En.vue` 后缀的组件会被重写。

## 版本升级

网站只展示一个稳定版。每次发布保留一份带版本号、构建提交和 SHA-256 的静态归档，便于回退。

1. 在目标 SDK 对应的提交上，从 `website/` 运行 `npm run api:diff`。它比较 Python 和 C++ 声明、版本号以及 `content/release.json` 中列出的源码摘要。发现变化时会打印差异并以非零状态退出。Vue 等文件只比较文件摘要。
2. 核对发行包和新增、删除、变更的接口。更新版本、提交、源码清单、双语说明、示例范围、实录和下载链接，确认 `package.json`、锁文件与发行版本一致。检查渲染核心的变化是否影响三维交互示例。
3. 审核后运行 `python3 tools/api_diff.py --accept` 更新声明快照和清单中已有文件的摘要，检查版本控制中的差异。切勿将接受变更的命令加入自动构建。
4. 运行下方的构建和浏览器测试。发行包中的示例、新增小程序需要另行编译和运行。

## 发布前检查

以下命令在 `website/` 下运行，Python 环境需要 Playwright。可用 `CHROME` 指定本地 Chrome 路径。

```sh
npm run build:release
python3 -m pip install playwright==1.64.0
export PLAYWRIGHT_BROWSERS_PATH="$HOME/.cache/frameviz-browsers"
python3 -m playwright install chromium
npm run test:browser
```

`build:release` 检查 API、构建正式域名下的页面并验证链接、下载包、语言和源码。浏览器测试在回环地址上启动临时服务，在两种视口中检查路由和实际三维操作。用 `python3 tools/browser.py --theme` 检查外观切换与偏好保存，可为其他浏览器测试加 `--dark` 模拟系统深色。用 `python3 tools/browser.py --debug` 检查算法调试案例，`python3 tools/browser.py --live` 检查基础示例。网站工作流在修改网站文件的拉取请求或手动触发时运行，产物保留 14 天，不执行部署。

只交付正式构建的 `dist/` 内容。将其中的 `index.html` 放在独立站点根目录，支持子目录的 `index.html` 和 `404.html`。保留 `licenses/`、`sitemap.xml`、静态资源和下载文件。预览构建会覆盖相同目录，因此请先归档正式产物。
