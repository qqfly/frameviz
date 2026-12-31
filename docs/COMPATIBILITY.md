# Compatibility

[0.7.0 本地安装、曲线回放与迁移 · Private kit, Tools and migration](../docs/CANDIDATE.md) · Unreleased. Use the local kit first. Public installation commands apply to released versions only.

Host, SDK and Viewer are compatible within one **major.minor** protocol series: for example, `0.7.0` and `0.7.1` interoperate. Patch releases must preserve commands and their semantics. A different major or minor is rejected before a command can change state. The error identifies which side to upgrade: an older Host requires a runtime upgrade, and an older SDK/Viewer requires a client upgrade.

Wire protocol versions use canonical `major.minor.patch` numeric strings, with each component at most nine digits. Missing values, leading zeroes, prerelease/build suffixes and malformed values are rejected. The discovery record keeps the exact Host protocol version, while discovery reuse and authentication use the same series rule. A live but incompatible Host's discovery file is preserved; it is not stale merely because its version differs.

Package version fields follow `version.json`; the minimum compatible version is the start of the current series (`major.minor.0`). Use the release number to match the downloadable packages and the protocol number to check the connection.

## Using the 0.7.0 candidate

Protocol 0.6 and 0.7 cannot connect. Finish the old session, use matching 0.7.0 components and rebuild C++ consumers. Check the running Host as well as your SDK. A fresh Python environment can still discover an older Host.

- A bare path in `load_mesh` or `loadMesh` now reads the file on the machine running the SDK. HTTP(S) URLs still load in each Viewer. Specify `url="/assets/arm.stl"` or `frameviz::WebUrl{"/assets/arm.stl"}` for a relative web path. See [texture paths and limits](REMOTE.md).
- A current object reference needs the correct Host, View, Scene and binding. Validate the batch and index for an individual point or instance. If a required field is missing or the selection is stale, ask for a fresh reference. See [Viewer inspection](VIEWER_INSPECTION.md).
- For sharing, check the Host policy before sending the scene. Clearing and drawing again can disclose the next job to existing guests. Revoke the affected invitations and wait for confirmation first.

## Before 1.0

Patch releases preserve the public Python/C++ APIs and wire behavior of their
series. Minor releases may change APIs or the protocol. Upgrade the matching
Host, Viewer and SDK together and follow the migration notes.

The 0.5 series introduces rigid scene nodes, whole-cloud IDs and new controls.
Existing geometry dimensions and scale parameters apply to each object's own
geometry. Existing 0.4 runtime packages continue using the matching 0.4 SDK.
A 0.5 SDK requires a 0.5 runtime.

Scenes and views recover across viewer reconnects only while the same Host is alive. The revision is a Host-wide state sequence; equal revisions or gaps across different scenes are not a per-stream loss detector. Host restart persistence and full interaction-state persistence are not implemented.

A single buffer is limited to 256 MiB, total buffer storage to 512 MiB, and upload chunks to 16 MiB. The viewer transport uses self-describing base64 chunks. Shared memory is disabled with an explicit unsupported error. These limits do not provide a complete budget for every model, texture, object, event, and zero-byte allocation.

C++ synchronous Viewer query replies have a separate bounded inbox, consumed by correlation ID. C++ callbacks run serially on a background thread by default. Applications can select manual mode and call `pollEvents()` on their own loop. A disconnected or unavailable viewer must not be replaced by fabricated camera/pick results. Model cancellation prevents resurrection of removed objects; it does not promise that every underlying download is aborted.

Default state is under `~/.local/share/qqfly/frameviz` on macOS/Linux and `%LOCALAPPDATA%/qqfly/FrameViz` on Windows. `FRAMEVIZ_HOME` selects an explicit state root, and `FRAMEVIZ_DISCOVERY_PATH`, `FRAMEVIZ_LOG_DIR`, and `FRAMEVIZ_RUNTIME_MANIFEST` override individual paths. Template Python uses `FRAMEVIZ_PYTHON`, then PATH. No internal interpreter or tool installation is searched.

Automatic startup uses an explicit executable (`FRAMEVIZ_HOST_PATH` / `FRAMEVIZ_TAURI_APP`), a known platform installation, or a binary built in this source tree. macOS searches validated bundles in the user and system Applications directories. Linux supports the desktop `.deb` and the standalone Host at known installation paths. The C++ SDK on Windows uses the FrameViz installer registry entries and standard installation directories. See [Python installation](INSTALLATION.md#linux-runtime-discovery) and [C++ discovery](INSTALLATION.md#installed-runtime-discovery-for-c).

## Python callback execution

After authentication, Python clients dispatch callbacks serially on a dedicated background thread, separate from WebSocket reception. Callbacks may issue synchronous SDK commands and correlated Viewer queries. `FrameVizClient(auto_events=False)`, `fv.open(auto_events=False)` and `fv.connect(auto_events=False)` select the existing manual polling path. In automatic mode `poll_events()` does not take work away from the callback thread; `spin()` keeps the caller alive. Handler registration/removal is safe across these threads; a handler list is captured for each dispatched event.

`wait_for_event` does not execute callbacks on the receiving thread or steal work from automatic dispatch. Correlated query results remain separate. Automatic mode retains up to the latest 4096 ordinary event observations for synchronous waits; matching waits consume observations, while callback delivery still occurs once through its own bounded queue. Waiting is not a recording API. Filters run in the waiting caller, outside internal locks. Manual mode preserves queue-driven waiting and polling.

Closing stops new callback dispatch and wakes pending waits. Closing within a callback is supported. A callback already executing cannot be forcibly interrupted; a reconnect is refused while a prior callback thread is still running. Application state shared with callbacks needs the application's own synchronization.

A Python callback exception writes its complete traceback to standard error and does not stop later handlers/events. Closing during a callback stops any remaining callbacks for that event and subsequent queued events. Application-requested shutdown takes precedence over continuing dispatch.

`viz.keep_running()` keeps a standalone Python script alive until the connection closes or Ctrl+C is pressed, then closes that Viz and its connection. Automatic callbacks stay on the dispatcher; `auto_events=False` uses manual dispatch in the calling thread. A native window opened for that Viz closes with it. A browser tab can stay open for reuse, clears the former scene and its controls, and reports that the View is closed. Refreshing an active browser View restores its binding from the same Host. A link to a deleted View reports that it is unavailable. Closing a browser tab does not itself terminate the Host session. `spin()` remains available for applications managing their own cleanup.

## Upgrading to 0.6

FrameViz 0.6.0 uses protocol 0.6.0. A 0.5 Host cannot serve a 0.6 SDK or Viewer, and the reverse also fails. Finish any work in live scenes before restarting the Host. Upgrade the Host and SDKs together, reload browser tabs, rebuild embedded Viewers and recompile C++ consumers against the matching headers.

Check non-metre COLLADA assets. The file unit now applies before the caller's geometry scale in C++ and when either SDK specifies a scale. Remove manual unit compensation. Python's omitted scale and STL units are unchanged.

* Input handlers follow their View by default. Opt in to sibling inputs with
  Python `scope="scene"` or C++ `EventScope::Scene`. Widget values follow the Scene.
  Two pages displaying the same View share its inputs.
  Both C++ `Viz::waitForEvent` overloads follow these rules. Pass the scope
  after the timeout, for example `viz->waitForEvent("picked", std::chrono::seconds(2), EventScope::Scene)`.
  The filter and result omit the private binding. Keep wait predicates short
  and free of SDK calls since the client evaluates them on its event queue.
* A 2D overlay belongs to its View, even when another View shares the Scene.
  Use the owning `view_id` for raw overlay operations and supply `scene_id`
  for raw 3D text updates and removal. A camera can fit objects in its
  current Scene. Wrong scopes return `ERR_INVALID_SCOPE` and using a 3D
  text operation on another 3D object type returns `ERR_INVALID_TYPE`.
* For an independent camera on a live connection, use `fv.open(share_scene=viz)`
  or `frameviz::Viz::open(*viz)`. Omit `url` when passing a Python Viz. Shared
  browser Views open separately by default. Both cameras see the same 3D edits.
  Connecting to the same View observes the existing window. Only its creator can rebind it while
  connected, unless it calls `allow_external_attach(True)` or
  `allowExternalAttach(true)`. A rejected change returns `ERR_VIEW_PROTECTED`.
  After another client rebinds it, reconnect on `ERR_VIEW_REBOUND`. A live
  creator can still send pure 3D updates to its original Scene.
* Synchronous callbacks retain their receiving target. A callback that switches
  its own View successfully can continue on its new binding. Work handed to
  another thread needs explicit application coordination. Raw authenticated
  administration (including explicit destruction by name) remains privileged.
* Explicit owner close releases its View. A native child close records intent
  to reclaim the View once the creator, observers and pages have left. Browser
  disconnect and main-window hiding do not record this intent. Create a receiving
  View before releasing the last reference to a Scene. Captures freeze the
  snapshot, including the bytes needed after the producer exits.

## Candidate migration

This source candidate requires 0.7 wire identifiers. Its file-source change requires migration before adoption. Existing page paths require `url=` or `frameviz::WebUrl`. Old runtimes cannot register managed bundles or enforce the new sharing policy. Verify capabilities and deploy matching components together. See [migration](REMOTE.md).

本候选使用 0.7 协议标识，裸字符串路径语义有变化。原网页路径改用 `url=` 或 `frameviz::WebUrl`。旧运行时无法注册受管文件或执行新策略。请配套使用并[核对迁移说明](REMOTE.zh-CN.md)。

## Development 0.7
Rebuild both endpoints and the Viewer. Version 0.6 and old snapshots are incompatible. See [Environment](ENVIRONMENT.md).
