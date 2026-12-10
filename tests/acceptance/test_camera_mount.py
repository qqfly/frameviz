import base64

import pytest

import frameviz as fv
from test_python_scene_tree import standalone, tree_viz
from test_scene_tree_browser import frames, screen, wait_drawable
from test_widget_browser import widget_pages


def test_mount_follows_ancestors_and_detaches_without_motion(tree_viz):
    viz, _ = tree_viz
    parent = viz.add_node(position=[2, 0, 0])
    mount = viz.add_box(parent=parent, position=[0, 1, 0], geometry_scale=[4, 3, 2])
    viz.set_camera_view(reference_frame=mount, position=[0, 0, 1], quaternion=[0, 0, 0, 1])
    assert viz.get_camera_view()["eye"] == [2, 1, 1]
    local = viz.get_camera_view(frame="reference")
    assert local["reference_frame"] == mount
    assert local["position"] == [0, 0, 1]
    with pytest.raises((RuntimeError, ValueError), match="reference_frame"):
        viz.set_camera_view(position=[0, 0, 2], quaternion=[0, 0, 0, 1])
    viz.set_transform(parent, position=[3, 0, 0], quaternion=[0, 0, 1, 1])
    assert viz.get_camera_view()["eye"] == pytest.approx([2, 0, 1])
    viz.set_camera_view(**local)
    world = viz.get_camera_view()
    viz.remove(parent)
    assert viz.get_camera_view() == world
    assert viz.get_camera_view(frame="reference")["reference_frame"] is None


def test_projection_and_clipping_validate_atomically(tree_viz):
    viz, _ = tree_viz
    pinhole = fv.Pinhole(fx=600, fy=605, cx=318, cy=236, image_size=(640, 480),
                         distortion=(0.12, 0, 0, 0, 0))
    viz.set_camera_view(projection=pinhole, clipping=(0.02, 20))
    saved = viz.get_camera_view()
    assert saved["projection"]["type"] == "pinhole"
    assert saved["clipping"] == [0.02, 20]
    with pytest.raises((RuntimeError, ValueError), match="clipping"):
        viz.set_camera_view(projection=fv.Orthographic(ortho_height=4), clipping=(2, 1))
    with pytest.raises(RuntimeError, match="Unsupported camera projection parameter"):
        viz.set_camera_view(projection={**pinhole, "skew": 0.1})
    with pytest.raises(RuntimeError, match="invertible field"):
        viz.set_camera_view(projection={**pinhole, "distortion": [-1, 0, 0, 0, 0]})
    assert viz.get_camera_view() == saved
    viz.set_camera_view(**saved)
    viz.set_camera_view(projection=fv.Orthographic(ortho_height=4), clipping="auto")
    assert viz.get_camera_view()["projection"] == {"type": "orthographic", "ortho_height": 4}


def test_mounted_pinhole_pixels_picking_and_lock(widget_pages):
    viz, other_id, (page, other) = widget_pages
    page.set_viewport_size({"width": 900, "height": 480})
    mount = viz.add_node()
    mark = viz.add_box(position=[0.42, 0, -1], size=[0.006]*3, color="red")
    viz.add_box(position=[0.042, 0, -0.1], size=[0.009]*3, color="blue")
    viz.set_view_config(show_grid=False, show_axes=False, background="white")
    viz.set_camera_view(reference_frame=mount, position=[0, 0, 0], quaternion=[0, 0, 0, 1],
                        projection=fv.Pinhole(fx=600, fy=600, cx=318, cy=236, image_size=(640, 480),
                                              distortion=(0.12, 0, 0, 0, 0)), clipping=(0.2, 4))
    viz.set_pick_config(enabled=True, button=0)
    wait_drawable(page, mark)
    page.wait_for_function("window.__FRAMEVIZ_CORE__?.getCameraView().projection.type === 'pinhole'")
    rect = page.locator('canvas').first.bounding_box()
    scale = min(rect['width']/640, rect['height']/480)
    x = 318 + 600*0.42*(1+0.12*0.42**2)
    u = rect['x'] + (rect['width']-640*scale)/2 + (x+0.5)*scale
    v = rect['y'] + (rect['height']-480*scale)/2 + 236.5*scale
    png = viz.screenshot(width=900, height=480)
    red = page.evaluate("""async ([png,x,y]) => {
      const img = new Image(); img.src='data:image/png;base64,'+png; await img.decode();
      const canvas=document.createElement('canvas'); canvas.width=900; canvas.height=480;
      const ctx=canvas.getContext('2d'); ctx.drawImage(img,0,0);
      const [r,g,b]=ctx.getImageData(x,y,1,1).data; return r>g*2 && r>b*2 && r>80;
    }""", [base64.b64encode(png).decode(), x+130, 236])
    assert red
    page.mouse.click(u, v)
    event = viz._client.wait_for_event("picked", timeout=3)
    assert event and event["handle"] == mark
    page.mouse.click(rect['x']+6, v)
    event = viz._client.wait_for_event("picked", timeout=3)
    assert event and event["hit_type"] == "none"

    # Pull on the X axis at its distorted screen position, with the camera locked.
    viz.set_transform(mark, position=[0, 0, -1])
    viz.attach_gizmo(mark, size=0.18, mask=1)
    page.wait_for_function("window.__FRAMEVIZ_CORE__?.gizmoManager.getAttachedHandle() !== null")
    frames(page)
    tip = page.evaluate("""() => {
      const locations=[];
      window.__FRAMEVIZ_CORE__.gizmoManager.controls._gizmo.picker.traverse(o => {
        if (o.name === 'TR_X' && o.geometry) {
          o.geometry.computeBoundingBox();
          locations.push(o.geometry.boundingBox.getCenter(o.position.clone()).applyMatrix4(o.matrixWorld).toArray());
        }
      });
      return locations.sort((a,b) => b[0]-a[0])[0];
    }""")
    xn, yn = tip[0]/-tip[2], -tip[1]/-tip[2]
    radial = 1+0.12*(xn*xn+yn*yn)
    gx = rect['x']+(rect['width']-640*scale)/2+(318.5+600*xn*radial)*scale
    gy = rect['y']+(rect['height']-480*scale)/2+(236.5+600*yn*radial)*scale
    for clipping in ([2, 4], [0.2, 0.75]):
        viz.set_camera_view(clipping=clipping)
        page.wait_for_function('clip => String(window.__FRAMEVIZ_CORE__.getCameraView().clipping) === String(clip)',
                               arg=clipping)
        page.mouse.move(gx, gy)
        page.mouse.down()
        page.mouse.move(gx+28, gy, steps=8)
        page.mouse.up()
        assert viz.get_transform(mark)['position'] == pytest.approx([0, 0, -1])
    viz.set_camera_view(clipping=(0.2, 4))
    page.wait_for_function("String(window.__FRAMEVIZ_CORE__.getCameraView().clipping) === '0.2,4'")
    page.mouse.move(gx, gy)
    page.mouse.down()
    page.mouse.move(gx+45, gy, steps=12)
    page.mouse.up()
    event = viz._client.wait_for_event(
        "transformed", timeout=3,
        filter_fn=lambda event: event.get("handle") == mark and event["world_transform"]["position"][0] > 0.05,
    )
    assert event and event["world_transform"]["position"][1:] == pytest.approx([0, -1])
    viz.detach_gizmo()
    page.mouse.move(u, v)
    page.mouse.down()
    page.mouse.move(u-140, v+70, steps=10)
    page.mouse.up()
    page.mouse.wheel(0, 175)
    page.keyboard.press("Control+1")
    frames(page)
    assert viz.get_camera_pose()["eye"] == pytest.approx([0, 0, 0])
    viz.set_transform(mount, position=[0.2, 0, 0])
    page.wait_for_function("Math.abs(window.__FRAMEVIZ_CORE__.getCameraView().eye[0] - 0.2) < 0.000001")
    assert other.evaluate("window.__FRAMEVIZ_CORE__.getCameraView().eye") == pytest.approx([1.5]*3)
    page.reload()
    page.wait_for_function("Math.abs(window.__FRAMEVIZ_CORE__?.getCameraView().eye[0] - 0.2) < 0.000001")
    viz.remove(mount)
    page.wait_for_function("!window.__FRAMEVIZ_CORE__.cameraMount")
    page.mouse.move(450, 240)
    page.mouse.down()
    page.mouse.move(500, 240, steps=12)
    page.mouse.up()
    page.wait_for_function("Math.abs(window.__FRAMEVIZ_CORE__.getCameraView().eye[0] - 0.2) > 0.05")


def test_pending_capture_keeps_camera_and_objects_at_one_revision(tree_viz):
    from frameviz._capture import _capture_view, _with_page

    viz, _ = tree_viz
    mount = viz.add_node()
    box = viz.add_box(parent=mount)
    viz.set_camera_view(reference_frame=mount, position=[0, 0, 2], quaternion=[0, 0, 0, 1],
                        projection=fv.Orthographic(ortho_height=2))
    with _capture_view(viz, viz.get_camera_view(frame="reference")) as (url, token, width, height):
        viz.set_transform(mount, position=[10, 0, 0])
        camera, position = _with_page(url, token, width, height, lambda page: page.evaluate("""h => {
          const c=window.__FRAMEVIZ_CORE__, object=c.objects.get(h);
          return [c.getCameraView(), object.getWorldPosition(object.position.clone()).toArray()];
        }""", box))
    assert camera['eye'] == pytest.approx([0, 0, 2])
    assert camera['projection'] == {"type": "orthographic", "ortho_height": 2}
    assert position == pytest.approx([0, 0, 0])
    assert viz.get_camera_view()['eye'] == pytest.approx([10, 0, 2])


def test_frozen_capture_survives_scene_destruction_and_reclaims_disconnected_owner(tree_viz):
    import time

    from frameviz._capture import _capture_view, _with_page
    from frameviz.client import FrameVizClient

    viz, info = tree_viz
    mount = viz.add_node()
    box = viz.add_box(parent=mount)
    viz.set_camera_view(reference_frame=mount, position=[0, 0, 2], quaternion=[0, 0, 0, 1])
    owner = FrameVizClient(info['ws_url'], token=info['token'])
    owner.connect()
    try:
        interrupted = owner.send_command('create_view', {'capture_from': viz.view_id})['view_id']
        with _capture_view(viz) as (url, token, width, height):
            viz._client.send_command('destroy_scene', {'scene_id': viz.scene_id})
            result = _with_page(url, token, width, height, lambda page: page.evaluate("""box => {
                const core=window.__FRAMEVIZ_CORE__;
                return [core.getCameraView().eye, core.objects.has(box)];
            }""", box))
            assert result[0] == pytest.approx([0, 0, 2])
            assert result[1] is True
    finally:
        owner.close()
    deadline = time.monotonic() + 3
    while interrupted in {view['view_id'] for view in viz._client.send_command('list_views', {})['views']}:
        assert time.monotonic() < deadline, 'Disconnected owner left a capture View behind'
        time.sleep(.02)


def test_point_tolerance_uses_vertex_depth_at_the_near_plane(widget_pages):
    viz, _, (page, _) = widget_pages
    viz.set_camera_view(eye=[0, 0, 0], target=[0, 0, -1], up=[0, 1, 0], fov=90, clipping=(1, 5))
    viz.set_pick_config(enabled=True, button=0, mode='point', ctrl_modifier=False)
    page.wait_for_function("window.__FRAMEVIZ_CORE__.getCameraView().clipping[0] === 1")
    # Project the click after Three.js has rendered with the new camera matrices.
    frames(page)
    x, y = screen(page, [0.5, 0, -1])
    for position, visible in (([.508, 0, -.999], False), ([.492, 0, -1.001], True)):
        point = viz.add_points([[0, 0, 0]], position=position)
        wait_drawable(page, point)
        page.mouse.click(x, y)
        event = viz._client.wait_for_event('picked', timeout=3)
        assert event is not None, page.evaluate("""([x,y]) => {
            const core=window.__FRAMEVIZ_CORE__;
            return [x, y, document.elementFromPoint(x,y)?.tagName, core.pickingManager.getConfig(), core.getCameraView()];
        }""", [x,y])
        assert event['hit_type'] == ('point' if visible else 'none')
        if visible:
            assert event['handle'] == point
            assert event['point_world'] == pytest.approx(position)
        viz.remove(point)


def test_pinhole_gizmo_screen_size_is_independent_of_previous_fov(widget_pages):
    viz, _, (page, _) = widget_pages
    box = viz.add_box(position=[0, 0, -1])
    viz.set_camera_view(eye=[0, 0, 0], target=[0, 0, -1], up=[0, 1, 0])
    viz.attach_gizmo(box, mask=1, scale_mode='screen')
    wait_drawable(page, box)
    pinhole = fv.Pinhole(fx=600, fy=600, cx=319.5, cy=239.5, image_size=(640, 480))
    scales = []
    for fov in (30, 90):
        viz.set_camera_view(fov=fov)
        page.wait_for_function('fov => window.__FRAMEVIZ_CORE__.getCameraView().projection.fov === fov', arg=fov)
        viz.set_camera_view(projection=pinhole)
        page.wait_for_function("window.__FRAMEVIZ_CORE__.getCameraView().projection.type === 'pinhole'")
        frames(page)
        scales.append(page.evaluate("""() => {
            const values=[];
            window.__FRAMEVIZ_CORE__.gizmoManager.controls._gizmo.traverse(part => {
                if (part.name==='TR_X' && part.visible && part.material.visible) values.push(part.scale.x);
            });
            return values;
        }"""))
    assert scales[0] and scales[1] == pytest.approx(scales[0])


def test_initial_camera_and_old_viewer_rejection(tree_viz, monkeypatch):
    import json
    from websockets.sync.client import connect

    viz, info = tree_viz
    mount = viz.add_node()
    monkeypatch.setenv('FRAMEVIZ_AUTH_TOKEN', info['token'])
    configs = dict(url=info['ws_url'], share_scene=viz.scene_id, window_mode=0)
    counts = viz._client.send_command('get_resource_counts', {})
    with pytest.raises(RuntimeError, match='reference frame'):
        fv.open(**configs, camera_view=dict(reference_frame='missing', position=[0, 0, 1], quaternion=[0, 0, 0, 1]))
    assert viz._client.send_command('get_resource_counts', {})['views'] == counts['views']
    with connect(info['ws_url']+'?type=viewer&view_id='+viz.view_id, origin='http://localhost:8888') as old:
        old.send(json.dumps({'type': 'auth', 'token': info['token']}))
        assert json.loads(old.recv(timeout=3))['ok']
        assert json.loads(old.recv(timeout=3))['type'] == 'init'
        assert json.loads(old.recv(timeout=3))['type'] == 'scene_snapshot'
        before = viz.get_camera_view()
        with pytest.raises(RuntimeError, match='Update the Viewer'):
            viz.set_camera_view(projection=fv.Orthographic(ortho_height=4))
        assert viz.get_camera_view() == before
    new = fv.open(**configs, view_config=dict(background='white', show_axes=False),
                  camera_view=dict(reference_frame=mount, position=[0, 0, 1], quaternion=[0, 0, 0, 1]))
    try:
        assert new.get_camera_view()['eye'] == [0, 0, 1]
        assert new.get_view_config()['show_axes'] is False
        assert viz.get_camera_view() == before
    finally:
        new.close()


def test_installed_cpp_restores_camera_state(tree_viz):
    import json
    import os
    import subprocess

    executable = os.environ.get('FRAMEVIZ_CPP_CAMERA')
    if not executable:
        pytest.skip('Installed SDK camera_mount executable required')
    viz, info = tree_viz
    mount = viz.add_node()
    env = dict(os.environ, FRAMEVIZ_AUTH_TOKEN=info['token'])
    result = subprocess.run([executable, info['ws_url'], viz.view_id, mount],
                            env=env, capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stderr
    state = json.loads(result.stdout)
    assert state['reference_frame'] == mount
    assert state['position'] == [0, 0, 2]
    assert state['projection'] == fv.Pinhole(fx=600, fy=605, cx=318, cy=236, image_size=(640, 480))
