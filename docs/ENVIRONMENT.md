# Environment and Ground · 场景环境与地面

**地面会挡住几何体吗？ / Does the floor hide geometry?**

只装基础 SDK，在解压根目录给 [Python](../examples/python/environment.py) 或 [C++](../examples/cpp/environment.cpp) 的 environment 程序加 --compare。使用终端私下显示的链接查看，按回车依次切换。方块一半位于 z=0 以下。保持机位，先看 Technical 网格，再看 Studio 实体遮挡，最后用 Minimal 去掉地面。重新运行恢复初始条件。无参数时只打印配置并退出。

Run either environment example with --compare. Open its private address and press Enter for each preset. Half the box lies below z=0. Compare Technical, Studio and Minimal without moving the camera. Lighting and ground are shared by views of the scene. Cameras and quality are per view. Run again to reset. A projected shadow is only a visual cue.

FrameViz 0.7.0 development requires protocol 0.7.0 (0.7.x series). Rebuild both SDKs and the Viewer together. Start a new Host and regenerate offline lessons. There is no 0.6 snapshot conversion.

先用基础 SDK 创建物体。下面两行让同场景的所有观察窗口看到相同的背景、灯光和地面。相机、控件、轴、界面主题和质量档仍由各个 View 决定。

```python
viz.set_environment("studio")
viz.set_ground(z=-0.78, grid_spacing=0.2)
```

```cpp
viz->setEnvironment("studio");
frameviz::GroundOptions g;
g.z = -0.78;
g.grid_spacing = 0.2;
viz->setGround(g);
```

Try the standalone examples in `examples/python/environment.py` and `examples/cpp/environment.cpp`. Neither needs Tools.

|选择|布光与默认地面|
|---|---|
|technical|新场景默认，中性光与可看穿的工程网格|
|studio|暖主光、冷轮廓光、半球补光、浅色地面。STL 平滑并保留明显折角|
|minimal|白底、基础光照，无地面|

- `get_environment()` / `getEnvironment()` returns resolved values and `overrides`. A missing field inherits. `ground: null` in overrides means disabled. `clear()` only clears objects. Set `reset=True` or pass `{{"reset",true}}` to discard all overrides.
- `clear_ground()` / `clearGround()` keeps the floor off across presets. `set_ground()` / `setGround()` explicitly resets it to the standard 10 m square, spacing 0.2 m. A non-empty call patches the last explicit floor or starts from the standard floor. Grid coordinates are world XY, centred at (0,0,z). Size and spacing are in [1e-6,1e6] m, ratio in [1e-5,1e5]. |z| ≤ 1e7 m.
- 从上面看，`surface=True` 写深度，边缘淡入背景但保持遮挡。下方观察时背面剔除。`surface=False, grid=True` 只画网格。关闭两项后没有地面。`fade` 控制边缘，`color` 和 `grid_color` 为线性三分量 RGB，Python 也接受已有 SDK 的颜色写法。`set_environment("minimal", background=[.9,.9,1])` 可定制背景。
- 可选字段 `lighting` 使用同名预设，`smooth` 与 `finish` 分别控制 STL 法线与表面。单件超过 50 万面或多分组保留平面着色。STL 平滑以 36° 为界，角点不跨孤立共点或多重边。DAE 沿用作者外观。`projections` 接受至多四个已加载模型句柄，地面按各模型世界包围盒和不透明度生成淡影。仅用于空间参照，不能判断接触。清空列表即可关闭。
- Set `set_performance_mode("quality")` / `setPerformanceMode("quality")` explicitly for device-resolution antialiasing where supported. Presets do not change sampling.
- 旧 View 的 `background` 移至 Environment。`show_grid`、`show_ground` 改用 Ground 的 `grid`、`surface`。`grid_color` 下移，`grid_sub_color` 删除。Vue 移除 `background` 和 `showGrid`。`add_plane` 仍是可操作几何。
- Wire commands `set_environment` with `{scene_id, patch}` and `get_environment` with `{scene_id}` return the entire resolved state. The Host validates a patch before broadcasting the result. Replay uses `scene_snapshot.environment` and `view_config.performance_mode`. Loaded files with no explicit RGB store an independent `data.alpha_override`. Explicit white remains a colour.
- Tools supports `Timeline(t, layout="side")` / `Timeline(seconds, Layout::Side)`. Narrow or short screens fall back to stacked controls.

## 操作与生命周期

从上方看，不透明地面范围内被遮住的物体不接收标准拾取，也不作为滚轮缩放锚点。边缘渐隐只改变颜色。需要看穿时使用纯网格或关闭地面。地面本身不产生拾取事件，不参与 fit。切换质量档保留当前视图的鼠标映射和灵敏度。

投影列表最多传入四项，重复句柄仅保留首次出现的位置。删除对象或清空场景内容时清除对应投影引用，保留其他环境设置。给物体设置 RGB 或命名色会将透明度设为 1。保留已有透明度请显式指定 RGBA。
