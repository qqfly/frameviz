# Remote development and live sharing

[Ubuntu ARM64](UBUNTU_ARM64.md) is supported on 22.04 and 24.04 starting with 0.7.1. The standalone Host serves a browser Viewer over SSH. This package has no ARM Linux desktop app.

In the standard Viewer, press **H** to open or close shortcut help when shortcuts are enabled.

[Working with a coding agent](../README.md#working-with-a-coding-agent) · [Inspect and copy](VIEWER_INSPECTION.md)

[中文](REMOTE.zh-CN.md) · Protocol 0.7. Use the matching SDK, Host and Viewer. Published 0.6.0 packages predate these additions.

**Check the combination first.** An old SDK on a new Host may fetch a bare filename from the web and load a different model with the same name. A new SDK on an old Host cannot register local files or confirm sharing policy. Even if both report protocol 0.7.0, verify the imported wheel, linked C++ library, running process and served Viewer. If uncertain stop the affected operation. Do not switch sources or start a substitute Host.

## See the original drawing

On the workstation start the algorithm in Manual mode. Keep its Viz alive. In a private terminal on that same workstation check the intended Host and View with `fv.list_hosts()` and `fv.list_views()`. If there are several, use the selected Host's explicit loopback endpoint and its own discovery record.

```cpp
auto v = frameviz::Viz::open("ws://127.0.0.1:9527", "Station", 900, 600, true,
                             std::nullopt, frameviz::WindowMode::Manual);
v->addBox();
auto personal = v->getViewerUrl();
```

```python
import frameviz as fv
v = fv.connect(url="ws://127.0.0.1:9527", view_id=selected_view)
personal = v.get_viewer_url()
robot = v.load_mesh("robot/arm.dae", name="Robot")
```

The personal address grants full Host access. Display it only in private UI. Both SDKs and the standalone Host omit credentials from headless logs. On the client run `ssh -N -L 18080:127.0.0.1:8080 -L 19527:127.0.0.1:9527 user@station`, replacing 8080 and 9527 with the remote HTTP and WS ports in the address. Choose unused local ports. Open the personal address locally with the HTTP port changed to 18080 and `ws_port=19527`. Keep the View ID and fragment intact. This leaves another local Host alone.

Python `fv.WindowMode` and C++ `frameviz::WindowMode` accept Manual (0), Browser (1), PreferDesktop (2). Integer calls still work, including the shared-View overload. Python omission or None prefers a matching desktop release and warns before browser fallback. Explicit 2 tries a protocol-compatible desktop. The C++ default is 2. With no graphical session, obtain the URL manually. SSH does not launch an app on your client. A shared Scene View has its own camera. Opening another interactive page of the same View can make model queries ambiguous.

## Move a model

- Bare filenames, relative paths and absolute paths are read once by the calling SDK, relative to its process working directory. Path objects always mean disk. Use native Unicode paths with spaces, e.g. `Path("工作站 A/arm.dae")` or `std::filesystem::path`. On Windows use `r"C:\models\arm.stl"` or a native wide path. A drive letter never requests the web.
- Full HTTP(S) uses each page's network and CORS. Migrate old page paths to `v.load_mesh(url="/assets/arm.stl")` or `v->loadMesh(frameviz::WebUrl{"/assets/arm.stl"})`. Supply one source only. An error never changes the source. A relative URL on a guest origin may be unavailable. URLs with query strings or fragments are withheld from guests. Avoid embedded secrets.
- The SDK follows direct COLLADA image references from the DAE directory. Use UTF-8, simple relative paths and PNG, JPEG or WebP. No DTD, external retrieval, directory scan or implicit parent search. For a sibling texture directory opt in with `v.load_mesh("robot/meshes/arm.dae", asset_root="robot")`. C++ accepts the approved directory after node options, e.g. `v->loadMesh("robot/meshes/arm.dae", {}, {0,0,0,1}, {1,1,1}, std::nullopt, {}, "robot")`. Resolved files including symlink targets must remain inside the approved tree. Use stable, trusted assets.
- Maximum 4 MiB per file, 6 MiB per bundle, 32 textures, 64 MiB of encoded live assets per Host. Immutable copies travel over the authorized connection, including late joins. Reload for changed bytes. Removal drops the live copy. Captures keep their frozen copy. Bundles can add latency on slow links.
- Distinguish SDK read errors, Host rejection and page rendering. Check `v.get_model_status([robot])` or `v->getModelStatus({robot})` with just the original interactive page. A guest, screenshot or offline animation uses a separate renderer. Use `v.screenshot("part.png")` or `v.export_html("lesson.html", animation=tracks)` with capture dependencies.

## Invite trusted colleagues

The recipient obtains raw geometry, hidden hierarchy, labels and future changes. Hiding an object does not protect it. Check file contents, authored metadata and overlays. If these cannot leave the application, keep sharing off. Use a trusted network or VPN. HTTP/WS here provides no transport encryption. Each bearer URL can open multiple tabs. Share it privately.

```python
a = v.share_readonly(address="127.0.0.1", ttl_seconds=1800)
b = v.share_readonly(address="127.0.0.1", ttl_seconds=1800)
# Hand a.url and b.url to different people through an approved channel.
active = v.list_shares()
v.revoke_share(a.id)
```

Open each new invitation in a new tab. If you reuse an existing tab, refresh the page after opening the new link.

For another machine choose one reachable local interface IPv4 address explicitly. Port 0 allocates a single HTTP/WS port, or specify `port=`. A second invitation reuses the listener. A conflicting address or port fails. Limit 128 grants, 16 connected guests, 1–86400 seconds. C++ uses `shareReadonly(address, seconds)`, `listShares()` and `revokeShare(a.id)`. Only issuance returns the URL. A script attached with connect may close without ending the grant. Last expiry or revocation closes this listener. Legacy `--lan-address` and `get_lan_view_link` stay separate, persistent and less restrictive in lifetime. Do not enable them for bounded diagnostics.

A timed guest starts at the original world pose with the source projection and clipping. Orbit, pan, zoom, shortcuts and local focus use the guest browser’s defaults. They leave the application’s camera mount and input restrictions intact. Guests can inspect hidden ancestors and page-local loading.

If the same page completes a fresh sync within 15 seconds using the same valid invitation and binding, it resumes an adjusted pose for an unchanged perspective projection and clipping range. An untouched camera, a reload, a different invitation, orthographic views and calibrated pinhole views use the new snapshot. A disconnect clears inspection selections. Object references are never restored.

Business inputs, widgets, readiness, copy and control stay private. Legacy LAN UI filters hidden entries. During interruption data is stale until a full snapshot arrives. Retry backs off and pauses. Use Reconnect for manual recovery. A definitive denial needs a new invitation. Clear and redraw preserve invitations. Explicit reattachment, even to the same Scene, or destruction of the View, Scene or Host ends them.

## Application-owned diagnostics

Launch a dedicated standalone process with an isolated HOME and discovery file, `--ws-port PORT --sharing off` or `--sharing application`. For the latter give that child alone a random `FRAMEVIZ_SHARE_KEY` of at least 32 bytes. Wait for its PID and endpoint, check `v.get_sharing_policy()` or `v->getSharingPolicy()` before sending data, and stop on mismatch or unsupported runtime. Do not fall back to an automatically discovered development Host. Keep the key in the application backend. Pass it explicitly as `manager_key=` to all three methods (C++ last argument, use port 0 for signing). Never embed it in Vue, discovery or the link.

Before changing work orders stop new grants, revoke and wait for confirmation on every View exposing that Scene. On an unknown result reconcile the active list and retry. Withhold even an update-only batch until confirmed. Previously received or buffered data cannot be recalled. No business undo is implied. Development trusts local SDKs. Use OS separation for untrusted local processes.
