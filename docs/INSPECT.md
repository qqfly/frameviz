# Inspect · 调试当前三维场景

先阅读[协议升级和多窗口行为](COMPATIBILITY.md#inspect-development-protocol-06)。调试端通过 View ID 接入同一 Host。需要独立相机时，新建共享场景的 View。接入方拥有写入能力，检查现场时可只调用查询。

| Python | C++ | 返回值与范围 |
|---|---|---|
| `add_points` | `addPoints` | 整云一个句柄，初始 data_seq 为 1 |
| `update_points(h, xyz, colors=None, size=None, color=None)` | `updatePoints(h, xyz, colors, size, uniformColor)` | 新批次。C++ 的 xyz 是扁平 float 数组。两端可传空数组 |
| `update_instances` | `updateInstances` | 位置、四元数、缩放更新批次，纯颜色和透明度返回原批次 |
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

聚焦范围包括节点自身及其可见后代。空树、祖先隐藏或可见模型仍在加载时保持机位，加载完成后可以再次请求聚焦。独立 View 仍共享对象，移动、改色、隐藏、删除或添加三维箭头都会影响其他窗口。获得用户同意后再修改现场，清理时只删除自己记录的句柄。仅供本窗口查看的二维文字可用 `add_text_2d` / `addText2D`。用 `export_html` 交付离线展示，它不提供可编辑的线上副本。

0.5.2 已有 Python 场景列表、摘要、拾取、浏览器复用及 Host 列表。这里的 Viz 共享写法、可见子树聚焦和批次查询需要配套的 0.6 开发版本。

## 动态几何

点云每 500000 行分块，替换前校验整批。保持句柄、父子关系、位姿和可见性，省略大小或统一色沿用原值。每点颜色属于当前批次，替换时需要重传。空点云保留对象。实例按提供的数组替换，保留字段必须仍与行数一致。C++ 实例的空向量沿用旧约定，表示该字段不变。C++ 调用方需要重编译，依赖原 void 签名的函数指针和绑定要相应更新。

`point_index` 和 `instance_index` 从零开始，属于点击时渲染的 `(handle, data_seq)`。世界坐标和法线也来自命中时刻。Host 处理时补入当前 name、tags 和 ancestors。geometry_stale 为真时，禁止用索引查当前数组。即使为假，应用也需要核对自己的数据批次。几何替换、删除、清空和切换快照会使相关拾取缓存失效。

校验失败保留旧数据。若写入成功但回复丢失，调用方可能收到超时。先查询当前 data_seq，再决定是否重试。Host 的批次只描述单个对象，应用协调跨对象的一致性。
