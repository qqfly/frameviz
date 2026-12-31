# Inspect a scene in the Viewer

In the standard Viewer, press **H** to open or close shortcut help when shortcuts are enabled.

[Working with a coding agent](../README.md#working-with-a-coding-agent) · [Workstation and invitations](REMOTE.md)

[中文](VIEWER_INSPECTION.zh-CN.md) · [Back to the README](../README.md)

The orientation guide is passive. Open the collapsed scene tree and click a row to select. Right-click or use Properties to open the card. Drag its title to move it or double-click to reset. Scroll the parent chain in Technical details by dragging or using arrows, Home and End.

Branch lines connect parents to children. In the FR3 example, search for `fr3_link7 visual` to see two meshes with the same name under one link. Search for `fr3_link7 visual 2/2` to find the second one. Filtering and folding preserve these numbers. Adding, removing or renaming objects can change them. Use handles in code.

## Why can’t I see the robot?

1. Open the scene tree **on the affected page**. Search by name, handle or type. Try `loaded_mesh` for an unnamed model. Right-click its row, or select the row and choose **Properties**. You can also start with **Failed to load**. If several models failed, use the parent path to find the right station.
2. Check **Visibility**. A hidden ancestor can hide an object that is itself set to visible. **Own visibility** appears only when the two states differ. Visibility alone cannot tell you whether the object is in frame. Check **Load status (this page)** independently. Showing the ancestor cannot fix a failed load. A successful load elsewhere does not establish success here.
3. You can diagnose both causes without moving the camera. **Focus on object** fits the visible subtree and may move other ordinary pages of that View. Check the reason below the button if the camera is mounted, restricted or being updated repeatedly, the object is hidden, a visible model is loading, bounds are missing or the item has expired. Leave camera mounts in place. Closing the card does not restore an earlier view.

Lengths in metres and unitless XYZW quaternions display five decimals. Use Show unrounded values for full precision. World AABB covers only the selected geometry and may be conservative after rotation. Focus also includes visible descendants.

## Point out the eighth bin to an agent

1. On your own page, open **Scene tree**, choose **Pick in scene**, and click the bin. If the panel is closed, the click only highlights the selection. Choose **Properties** to open it. Check the handle, selected item and batch at pick. The eighth instance has zero-based index 7.
2. Choose **Copy reference** and paste the full line into your conversation with an agent already authorized for this session. Use your own line. Here is a synthetic example.

   ```text
   view=v_1 scene=s_1 binding=b72618d6af5c4d4e89f71b03d2ab680c handle=h_4 type=instances instance_index=7 data_seq=1
   ```

   > Check whether this bin is still in the original batch. If the batch changed or you cannot verify it, stop and ask me to pick again. Leave the camera and scene unchanged.

3. Keep clicking to inspect other objects. Close the card if it covers your target. Choose **Finish picking (Esc)** or press **Esc** in the inspector to return canvas input to the application. Other controls remain live. Clearing and redrawing the same bound scene clears the selection and keeps inspection active. Reconfirm the object after disconnecting or changing bindings.
4. Pick again when you see **Out of date**. **Copy pick record** gives a separate `historical_reading` with the hit time, batch, index and world point at that time. It cannot locate a current item. A write already sent to the system clipboard cannot be recalled. Previously pasted text can expire too.

### How the recipient verifies the item

Pick on your personal page, copy the line and give it to a separately authorized agent. The agent can connect afterwards. In one `get_display_state()` or `getDisplayState()` result match view, scene, binding exactly against nonempty `binding_epoch`, unique handle and type. Objects and whole groups have these five fields. For an item also verify the kind and zero-based range of `instance_index` or `point_index` and match `data_seq`. The pose and AABB describe the group. Historical readings cannot locate current items. Read the current pose on success. Stop on changed batch, missing object or window mismatch. Confirm the deployment and reselect. Replace legacy four- or six-field text with a new selection. If capability is missing, align versions first. References grant no access and cannot prove origin.



## Embeds and read-only pages

- Vue and Core default all inspection options off per viewport. For example, `:inspection="{ tree: true, axis: true, pick: true, focus: false }"` enables inspection with focus disabled. Picking and focus require the tree. See the [two-viewport Vue example](../tests/acceptance/vue_inspection/index.html). The embedding application handles global shortcuts and device safety. Screenshots and offline lessons omit the inspection UI.
- [Expiring invitations](REMOTE.md) also allow inspecting hidden hierarchy and names. Legacy LAN pages list nodes only when both they and their ancestors are visible. Visitors can search by type or handle, check local load status, pick and use **Focus on this page**. Copying references and historical readings is unavailable. UI filtering does not restrict the underlying network payload.

## Per-view configuration

Scene backgrounds and grids now use `set_environment` and `set_ground`. See [Environment](ENVIRONMENT.md).

[Python](../examples/python/view_controls.py) · [C++](../examples/cpp/view_controls.cpp) · [Vue](../examples/vue/DualInspection.vue)

## View settings

|Group|View config|
|---|---|
|Interface|`scene_tree` `show_orientation_axis` `show_widgets` `ui_theme`|
|World axes|`show_axes` `axes_length` `axes_radius`|

Standard windows start with the tree collapsed, the orientation guide and widgets visible, and a light theme. `show_axes` controls only the world axes. Settings belong to a View. Selection and panel position stay on each page.

[Python](../examples/python/view_controls.py) `open(view_config=…)` · `set_view_config` · `get_view_config`<br>
[C++](../examples/cpp/view_controls.cpp) `InitialViewOptions::view_config` · `setViewConfig` · `getViewConfig`<br>
[Vue](../examples/vue/DualInspection.vue) · [Vue demo](../tests/acceptance/vue_inspection/index.html)
