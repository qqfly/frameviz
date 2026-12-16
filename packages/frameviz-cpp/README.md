# FrameViz C++ SDK

FrameViz 0.6.0 uses protocol 0.6.0. Recompile your C++17 application against the matching SDK. The SDK includes nlohmann/json and uses IXWebSocket for transport. First-party code is MIT licensed, copyright qqfly. Preserve the third-party notices.

See [prebuilt SDK downloads](../../docs/INSTALLATION.md#c-sdk) and [source installation](../../docs/INSTALLATION.md#source-and-standalone-installations). Configure consumers with `-DCMAKE_PREFIX_PATH=/your/frameviz-sdk`, `find_package(frameviz CONFIG REQUIRED)`, and `target_link_libraries(app PRIVATE frameviz::cpp)`.

The client obtains a token only from explicit configuration or a matching discovery endpoint. `FRAMEVIZ_AUTH_TOKEN` provides a session token and `FRAMEVIZ_DISCOVERY_PATH` selects an explicit discovery record. Use the matching runtime release. Wire compatibility follows the [0.6 protocol series](../../docs/COMPATIBILITY.md). Camera/pick queries require a live viewer and return errors when unavailable. Ordinary event subscriptions need consumption; synchronous query replies do not require a hidden polling loop.

The public headers are under `include/frameviz`. Use a dedicated Host and synthetic data for integration tests; regular gtest counts include skipped and disabled cases, which must be reported separately. See [validation](../../docs/VALIDATION.md) and [API](../../docs/API_Definition.md).


## Scene controls and display queries

`Viz::open` and `Viz::connect` dispatch callbacks serially on a background
thread by default. Pass `false` for their last argument when an application
dispatches callbacks on its own loop with `pollEvents()`. Keep application
state shared between callbacks and other threads synchronized.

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
