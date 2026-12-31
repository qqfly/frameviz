# 在 Viewer 中检查场景

在标准 Viewer 中，启用快捷键后，按 **H** 可展开或收起快捷键帮助。

[与 Coding Agent 协作](../README.zh-CN.md#与-coding-agent-协作) · [工作站与邀请](REMOTE.zh-CN.md)

[English](VIEWER_INSPECTION.md) · [返回首页](../README.zh-CN.md)

右上方位轴只作指示。左上场景树默认收起，单击只选中。右键或点“属性”开卡。拖动标题移动，双击复位。在技术详情中横拖上级节点，或用方向键、Home 和 End。

分支线连接父节点和子节点。在 FR3 示例中，搜索 `fr3_link7 visual` 可以找到同一连杆下的两个同名网格。输入 `fr3_link7 visual 2/2` 可以直接找到第二个。搜索和折叠不会改变编号，增删或重命名对象后编号可能变化。代码中请继续使用对象句柄。

## 机器人看不见

1. 在**出问题的页面**打开 **场景树**。按名称、句柄或类型搜索，未命名的模型可搜 `loaded_mesh`。右键点模型行，或选中行再点 **属性**。有加载失败时也可以点 **加载失败**，有多个结果就按父路径选对工位。
2. 先看 **显示状态**。如果对象本身设为显示，但某个上级节点已隐藏，面板会列出原因。只有自身设置与最终显示状态不一致时才补充 **自身显示状态**。设为显示也不保证在镜头内。再查 **加载状态（本页）**。显示上级节点后，模型仍可能因资源加载失败而看不到。另一页加载成功也不能证明本页成功。
3. 只查原因时无需移动相机。需要看近些时，**聚焦到对象** 会取可见子树的范围，可能同步移动同一 View 的其他普通页面。相机已挂载、应用限制或持续更新机位、对象隐藏、可见模型还在加载、范围不可用或单项过期时，请看按钮下的原因。不要为检查解除挂载。关掉属性卡不会还原机位。

长度用米，XYZW 四元数无量纲，均显示五位小数。查看原始值可读完整精度。包围盒（全局 AABB）只含自身几何。旋转后的保守跨度可能偏大，分组聚焦包含可见子项。

## 把第八只料箱指给 Agent

1. 在本人页打开 **场景树**，选择 **点击选取**，点中料箱。面板关闭时只高亮，点 **属性** 打开面板。核实句柄、选中项和选取时的批次。第八项零基索引是 7。
2. 点 **复制对象引用**，把整行粘给已获准接入同一运行现场的 Agent。请使用你自己的引用。下面是合成场景中示意的一行。

   ```text
   view=v_1 scene=s_1 binding=b72618d6af5c4d4e89f71b03d2ab680c handle=h_4 type=instances instance_index=7 data_seq=1
   ```

   > 请只读确认这只料箱是否仍在原批次。若已换批或无法核实，请停下让我重选。不要移动相机或修改场景。

3. 检查期间可以连续点选。关掉挡住目标的卡片即可继续。点 **结束选取** 或在检查工具内按 **Esc** 退出，画布恢复业务操作。工具外的控件仍可用。同一绑定清空重画会清掉旧选择，检查继续。断线或换绑后要重新确认对象。
4. 出现 **已失效** 时重新点选。**复制选取记录** 得到的 `historical_reading` 只记录命中时刻、批次、索引和当时的世界坐标，不能用来定位当前项。已交给系统剪贴板的写入无法撤回，先前粘贴的文字也可能过期。

### 接收端怎样核对

在本人页点选，复制整行，再交给另行获准的 Agent。可以复制后才连接。用 `get_display_state()` 或 `getDisplayState()` 一次核对 view、scene、binding 与非空 `binding_epoch` 原串相等、唯一 handle 和 type。普通对象和整组只有这五项。单项还要核对 `instance_index` 或 `point_index` 的类型、零基范围和 `data_seq`。属性卡的位姿与 AABB 属于整组。历史读数不能定位当前项。匹配后重读当前位姿。换批、对象消失或窗口不符就停下，核对现场后重选。旧四项或六项请用新版重选。缺少字段支持时先配齐版本。引用不授予权限，也不证明来源。



## 嵌入与只读页面

- Vue 和 Core 的检查选项按视口启用，默认全关。例如 `:inspection="{ tree: true, axis: true, pick: true, focus: false }"` 启用检查并禁用聚焦。点击选取和聚焦依赖场景树。见 [Vue 双视口示例](../tests/acceptance/vue_inspection/index.html)。嵌入应用负责全局快捷键和设备安全。截图与离线教程不会带上检查界面。
- [限时邀请](REMOTE.zh-CN.md)可查隐藏层级及名称。旧 LAN 访客页只列自身及祖先均显示的节点。可按类型或句柄找对象、查看本页加载状态、点选和**仅在此页聚焦**。不能复制对象引用或历史读数。界面筛选不改变底层传输范围。

## 按视图配置

`open(view_config=…)` 和 `set_view_config` 共用平铺键。`scene_tree` 默认 `collapsed`，可设 `expanded` 或 `hidden`。隐藏会退出检查。`show_orientation_axis`、`show_widgets` 默认开启，`show_axes` 只控制原点坐标轴。`ui_theme` 取 `light`（默认）或 `dark`，独立于 `background`。网格、背景迁入场景环境。查看端按偏好选择简体中文或英文。Vue 可逐视口指定 `locale` 和 `uiTheme`。

[Python](../examples/python/view_controls.py) · [C++](../examples/cpp/view_controls.cpp) · [Vue](../examples/vue/DualInspection.vue)

## 按窗口设置显示

|分组|View config|
|---|---|
|界面工具|`scene_tree` `show_orientation_axis` `show_widgets` `ui_theme`|
|原点坐标轴|`show_axes` `axes_length` `axes_radius`|

标准窗口默认收起树，显示右上方位轴与控件，采用浅色界面。`show_axes` 只控制原点轴。以下选项按 View 保存，选中项与属性面板只在当前页保留。

[Python](../examples/python/view_controls.py) `open(view_config=…)` · `set_view_config` · `get_view_config`<br>
[C++](../examples/cpp/view_controls.cpp) `InitialViewOptions::view_config` · `setViewConfig` · `getViewConfig`<br>
[Vue](../examples/vue/DualInspection.vue) · [Vue demo](../tests/acceptance/vue_inspection/index.html)
