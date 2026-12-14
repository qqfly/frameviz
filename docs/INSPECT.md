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

## 动态几何

点云每 500000 行分块，替换前校验整批。保持句柄、父子关系、位姿和可见性，省略大小或统一色沿用原值。每点颜色属于当前批次，替换时需要重传。空点云保留对象。实例按提供的数组替换，保留字段必须仍与行数一致。C++ 实例的空向量沿用旧约定，表示该字段不变。C++ 调用方需要重编译，依赖原 void 签名的函数指针和绑定要相应更新。

`point_index` 和 `instance_index` 从零开始，属于点击时渲染的 `(handle, data_seq)`。世界坐标和法线也来自命中时刻。Host 处理时补入当前 name、tags 和 ancestors。geometry_stale 为真时，禁止用索引查当前数组。即使为假，应用也需要核对自己的数据批次。几何替换、删除、清空和切换快照会使相关拾取缓存失效。

校验失败保留旧数据。若写入成功但回复丢失，调用方可能收到超时。先查询当前 data_seq，再决定是否重试。Host 的批次只描述单个对象，应用协调跨对象的一致性。
