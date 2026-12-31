# FrameViz C++ SDK

**0.7.0** · One SDK includes all components. For drawing use `frameviz::cpp`. To play a trajectory and drive a model, include `<frameviz/tools/timeline.hpp>` and `<frameviz/tools/urdf.hpp>`. Types are in `frameviz::tools`.

```cmake
find_package(frameviz CONFIG REQUIRED COMPONENTS timeline urdf)
target_link_libraries(app PRIVATE frameviz::timeline frameviz::urdf)
```

For an external FK tree alone, request `skeleton` and link `frameviz::skeleton`. Only URDF consumers need XML. See [Tools](../frameviz-tools/README.md) for requirements.

[0.7.0 本地安装、曲线回放与迁移 · Private kit, Tools and migration](../../docs/CANDIDATE.md) · Unreleased. Use the local kit first. Public installation commands apply to released versions only.

FrameViz 0.7.0 uses protocol 0.7.0. Recompile your C++17 application against the matching SDK. The SDK includes nlohmann/json and uses IXWebSocket for transport. First-party code is MIT licensed, copyright qqfly. Preserve the third-party notices.

See [prebuilt SDK downloads](../../docs/INSTALLATION.md#c-sdk) and [source installation](../../docs/INSTALLATION.md#source-and-standalone-installations). Configure consumers with `-DCMAKE_PREFIX_PATH=/your/frameviz-sdk`, `find_package(frameviz CONFIG REQUIRED)`, and `target_link_libraries(app PRIVATE frameviz::cpp)`.

The client obtains a token only from explicit configuration or a matching discovery endpoint. `FRAMEVIZ_AUTH_TOKEN` provides a session token and `FRAMEVIZ_DISCOVERY_PATH` selects an explicit discovery record. Use the matching runtime release. Wire compatibility follows the [0.7 protocol series](../../docs/COMPATIBILITY.md). `getCameraView()` reads the Host’s camera settings. `getCameraPose()` and `getPickedInfo()` require a live Viewer. Synchronous replies do not depend on polling ordinary events.

The public headers are under `include/frameviz`. Use a dedicated Host and synthetic data for integration tests; regular gtest counts include skipped and disabled cases, which must be reported separately. See [validation](../../docs/VALIDATION.md) and [API](../../docs/API_Definition.md).

## Inspect a running scene

From your running C++ program, print `viz->viewId()`, `viz->sceneId()` and the handle returned by `addBox()`. A [second Python terminal](../../README.md#inspect-a-running-scene) on the same Host can inspect the box while your program keeps running.

```cpp
auto side = frameviz::Viz::open(*viz, "Inspection");
side->resetCamera("fit_object", box);
```

Keep `side` alive while inspecting. Call `side->close()` when done. Cameras are independent, but edits to 3D objects appear in both Views. For a missing STL or DAE, check `viz->getModelStatus({model}).at(model)` on the original View. Use the handle returned by `loadMesh` and keep only one interactive page open for that View.

## Scene controls and display queries

`Viz::open` and `Viz::connect` dispatch callbacks serially on a background thread by default. Pass `false` for `autoEvents` to dispatch with `pollEvents()` on your own loop. For `open` this argument precedes `initial`. Synchronize state shared with other threads.

Picks, transforms and key presses follow the originating View. Subscribe to other Views of this scene with `viz->onPick(handler, frameviz::EventScope::Scene)`. Widgets belong to the scene. With a changing cloud, keep the sequence returned by `updatePoints` and match it to `data_seq` before using a picked index.

```cpp
auto number = viz->addWidget("number", "X", 0, {{"minimum", -2}, {"maximum", 2}});
viz->onWidgetChange(number, [&, box](const frameviz::json &event) {
  viz->setTransform(box, frameviz::RigidPose{{event.at("value").get<float>(), 0, 0}});
});
viz->setWidgetValue(number, 0);         // Update the views silently.
viz->setCameraView({frameviz::CameraPose{{3, -4, 5}, {0, 0, 0}}, 45.0f});
auto camera = viz->getCameraView();     // Same JSON fields as Python.
auto scene = viz->getDisplayState(true); // Include available bounds.
```

Pass `true` to `setWidgetValue` to emit a program event. Rebinding
`onWidgetChange` replaces the previous handler unless you explicitly append.

## Screenshots and offline HTML

Install the matching Python SDK with its `capture` extra and Chromium.
Set `FRAMEVIZ_PYTHON` to the Python executable in that environment. On
macOS and Linux it defaults to `python3`; on Windows it defaults to `python`.
The C++ SDK connects to its existing View through the same renderer used
by Python. It starts a renderer process per call.

```cpp
auto png = viz->screenshot("scene.png", std::nullopt, 640, 480);
viz->exportHtml("lesson.html");
```

An empty screenshot path returns PNG bytes. A temporary camera can be
supplied as the second argument. HTML optionally takes a JSON mapping
from object handles to pose keyframes. See the runnable [PNG and HTML
examples](../../examples/README.md).

## Remote development

[Personal access and application-owned invitations](../../docs/REMOTE.md) · [个人取址与应用独占分享](../../docs/REMOTE.zh-CN.md)

Keep the management key on the backend. A guest link grants geometry, hidden nodes and subsequent updates. The generic viewer has no sharing controls.

管理密钥仅留在后端。访客获得几何、隐藏节点和后续更新，通用 Viewer 不提供分享管理入口。
