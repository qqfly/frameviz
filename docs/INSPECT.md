# Inspect · 调试当前三维场景

先阅读[协议升级和多窗口行为](COMPATIBILITY.md#upgrading-to-06)。调试端通过 View ID 接入同一 Host。需要独立相机时，新建共享场景的 View。接入方拥有写入能力，检查现场时可只调用查询。

| Python | C++ | 返回值与范围 |
|---|---|---|
| `add_points` | `addPoints` | 整云一个句柄，初始 data_seq 为 1 |
| `update_points(h, xyz, colors=None, size=None, color=None)` | `updatePoints(h, xyz, colors, size, uniformColor)` | 新批次。C++ 的 xyz 是扁平 float 数组。两端可传空数组 |
| `update_instances` | `updateInstances` | 位置、四元数、缩放更新批次，纯颜色和透明度返回原批次 |
| `get_model_status([h])` | `getModelStatus({h})` | 查询当前 View 的唯一交互页面，按句柄返回外部模型加载状态及世界包围盒 |
| `get_picked_info()` | `getPickedInfo()` | 请求在线 Viewer 的最近一次命中，离线或超时报错 |
| `list_objects()` | `listObjects()` | 场景对象列表 |
| `describe_scene(include_bounds=False)` | `describeScene(false)` | 文字树、位姿、标签、可见性、批次、相机、控件和本 View 的二维标注 |
| `filter_objects(tags=..., root=..., state=...)` | `filterObjects(tags, root, state)` | 从根节点自身到全部后代，匹配所有给定标签 |
| `relative_pose(h, reference, state=...)` | `relativePose(h, reference, state)` | reference 坐标系中的 h，返回 position 和 xyzw quaternion。C++ 返回 RigidPose |

```python
state = viz.get_display_state()
for obj in viz.filter_objects(tags={"role": "sample"}, root=base, state=state):
    print(obj["handle"], viz.relative_pose(obj["handle"], base, state=state))
```

```cpp
auto state = viz->getDisplayState();
auto samples = viz->filterObjects({{"role", "sample"}}, base, state);
for (const auto &row : samples) {
    auto pose = viz->relativePose(row.at("handle").get<std::string>(), base, state);
}
```

传入 state 时纯本地计算。省略时每次调用获取一份新状态。父节点自身的几何缩放不传给子节点。缺少指定句柄会报错。包围盒可显式开启，位置缓冲的局部极值首次按需计算，世界范围随姿态重算。实例范围考虑每个实例的形状、姿态和缩放。

## 刚加的物体在哪里

先在原 View 做只读检查。用 `get_display_state(include_bounds=True)` 查看句柄、父子关系、有效可见性、世界位姿和可用的包围盒。若一个预计长 1 m 的物体只占 1 mm，回到应用检查模型单位和几何缩放。确认相机深度与裁剪范围后再判断，物体边长本身不决定近裁剪。需要时在独立机位显式指定 `clipping=[near, far]`。

世界轴对齐盒由局部盒变换而来，旋转后可能偏大。Host 记录的窗口尺寸也可能与实时画布不同。它们适合排查数量级以及明显出画的问题，无法证明某个像素可见或物体一定被遮挡。

对于 `load_mesh` 的 STL 或 DAE，在**原页面**上查询加载结果。新开 View 或后台截图会重新请求资源，无法说明原页面当时发生了什么。即使后来才接入、错过了加载事件，也可以查询。

```python
# h 是 load_mesh 返回的句柄。接入已有窗口时可从 list_objects() 中找到它。
row = viz.get_model_status([h])[h]
print(row["load_status"], row["error"], row["world_bounds"])
```

```cpp
auto row = viz->getModelStatus({h}).at(h);
std::cout << row.dump(2) << '\n';
```

- `loading` 表示仍在加载，可稍后重查。`failed` 附带简短的错误分类，浏览器有时无法区分跨域限制、网络故障和资源丢失。`unknown` 表示页面缺少可用的加载记录。
- `ready` 表示资源加载完成。隐藏模型仍可能有包围盒，无有效几何时为 `null`。模型自身的世界包围盒包括文件内部变换，不包括通过场景树挂上的其他对象。模型旋转后，`world_bounds` 是保守的世界轴对齐包围盒，可能比实际几何范围大。
- DAE 中的 `<unit meter="0.001"/>` 先把毫米换成米，`scale` 再乘到模型上。长度为 1000 的边默认显示为 1 m，设置 `scale=[2, 2, 2]` 后为 2 m。若旧代码为补偿单位覆盖而再次乘了 0.001，请去掉这次补偿。STL 没有单位声明，仍由调用方指定换算比例。
- DAE 保留文件坐标轴与内部节点变换。Z_UP 的 Z 轴保持朝上，Y_UP 文件也沿用原有坐标，若需要改成 Z 朝上，请通过对象姿态旋转。对象几何缩放不会改变挂在它下面的场景节点的相对位置。
- 每次查询传 1 到 128 个不同的模型句柄。多个页面打开同一个 View 时，保留希望诊断的那个页面。不同 View 共享同一 Scene 不会产生歧义。离线、超时、不支持或绑定失效时，原页面加载结论仍然未知。
- 记录查询的 View、场景绑定和采样时段。场景运动期间，两次查询可能看到不同姿态。参考[模型与文字案例](../examples/README.md#模型与文字)。

后台截图会在独立页面重新加载模型。若有模型加载失败，`screenshot()` 会报错，不会输出只包含其余对象的 PNG。可先用 `get_display_state(include_bounds=True)` 查层级与位姿，再用原页面的 `get_model_status` 逐项核对。修复资源后重试。不要根据截图失败推断原页面也失败了。

用户想换角度检查时，可在旁边新开一个独立机位。以下假设已取得原来的 `viz` 和目标节点 `root`。

```python
side = fv.open(share_scene=viz, title="Inspect")
side.reset_camera(mode="fit_object", fit_handle=root)
# 检查结束后调用 side.close()
```

```cpp
auto side = frameviz::Viz::open(*viz, "Inspect");
side->resetCamera("fit_object", root);
```

新 View 沿用来源的 Host 和当前场景，拥有独立连接与相机。原窗口可以继续跟随手眼相机。Python 传入 Viz 时省略 url。传场景 ID 仍可用，但需要自己确保连接到正确的 Host。两种共享写法默认新开浏览器页，显式 `reuse_browser=True` 才会替换受管理页面的内容。

聚焦范围包括节点自身及其可见后代。空树、上级节点已隐藏或可见模型仍在加载时保持机位，加载完成后可以再次请求聚焦。等过渡结束后，用 `side.get_camera_pose()["target"]` 核对当前目标与预期区域。若查询超时，当前机位未知，可在窗口恢复响应后重查。目标相同也不能证明物体可见。

独立 View 仍共享对象，移动、改色、隐藏、删除或添加三维箭头都会影响其他窗口。获得用户同意后再修改现场，清理时只删除自己记录的句柄。仅供本窗口查看的二维文字可用 `add_text_2d` / `addText2D`。用 `export_html` 交付离线展示，它不提供可编辑的线上副本。

0.5.2 已有 Python 场景列表、摘要、拾取、浏览器复用及 Host 列表。这里的 Viz 共享写法、可见子树聚焦、模型状态和批次查询需要配套的 0.6 SDK、Host 和 Viewer。

## 动态几何

点云每 500000 行分块，替换前校验整批。保持句柄、父子关系、位姿和可见性，省略大小或统一色沿用原值。每点颜色属于当前批次，替换时需要重传。空点云保留对象。实例按提供的数组替换，保留字段必须仍与行数一致。C++ 实例的空向量沿用旧约定，表示该字段不变。C++ 调用方需要重编译，依赖原 void 签名的函数指针和绑定要相应更新。

`point_index` 和 `instance_index` 从零开始，属于点击时渲染的 `(handle, data_seq)`。世界坐标和法线也来自命中时刻。Host 处理时补入当前 name、tags 和 ancestors。geometry_stale 为真时，禁止用索引查当前数组。即使为假，应用也需要核对自己的数据批次。几何替换、删除、清空和切换快照会使相关拾取缓存失效。

校验失败保留旧数据。若写入成功但回复丢失，调用方可能收到超时。先查询当前 data_seq，再决定是否重试。Host 的批次只描述单个对象，应用协调跨对象的一致性。
