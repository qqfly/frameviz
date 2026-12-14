"""A pick belongs to the rendered batch, metadata to the current tree."""
import numpy as np
import pytest

from test_inspect import lab, send
from test_browser_reuse import browser_runtime
from test_standalone_viewer import standalone
from test_scene_tree_browser import wait_drawable, screen
import frameviz as fv


def test_update_points(lab):
    v = lab()
    root = v.add_node(position=[2, 0, 0])
    h = v.add_points([[1, 0, 0]], size=6, parent=root, name="Scan")
    def state():
        return v.get_display_state(include_bounds=True)["objects"][-1]
    def count():
        return lab.cmd('get_resource_counts', {})['buffers']
    assert state()['data_seq'] == 1
    points = np.zeros((500001, 3), dtype=np.float32)
    points[-1, 0] = 4
    assert v.update_points(h, points, colors=points * .1) == 2
    before = state()
    assert before['handle'] == h and before['parent'] == root and before['name'] == 'Scan'
    assert before['world_bounds']['max'] == [6, 0, 0] and before['data']['size'] == 6
    assert len(before['data']['chunks']) == 2 and count() == 4
    for invalid in (dict(positions=[[np.nan, 1, 2]]), dict(positions=points, colors=[[0, 1, 0]])):
        with pytest.raises(ValueError):
            v.update_points(h, **invalid)
    with pytest.raises(RuntimeError, match='ERR_INVALID_TYPE'):
        v.update_points(root, points)
    with pytest.raises(RuntimeError, match='ERR_INVALID_ARGS'):
        lab.cmd('update_points', dict(scene_id=v.scene_id, handle=h, positions=before['data']['chunks'][0]['colors']))
    assert state() == before and count() == 4
    clone = v.clone_object(h)
    assert v.update_points(h, []) == 3
    assert count() == 5
    v.remove(clone)
    assert count() == 1 and state()['world_bounds'] is None
    assert v.update_points(h, [[2, 0, 0]]) == 4
    assert state()['world_bounds']['min'] == [4, 0, 0] and count() == 1


def test_instances(lab):
    v = lab()
    h = v.add_instances('sphere', [[0, 0, 0]], params={'radius': .1})
    assert v.update_instances(h, color='red') == 1
    assert v.update_instances(h, colors=[[0, 1, 0]]) == 1
    assert v.update_instances(h, quats=[[0, 0, 1, 0]]) == 2
    assert v.update_instances(h, scales=[[2, 2, 2]]) == 3
    assert v.update_instances(h, positions=[[1, 0, 0]]) == 4
    with pytest.raises(RuntimeError, match='ERR_INVALID_ARGS'):
        v.update_instances(h, scales=[[1, 1, 1], [2, 2, 2]])
    assert v.get_display_state()['objects'][0]['data_seq'] == 4


def test_snapshot_queries(lab, monkeypatch):
    v = lab()
    q = .5**.5
    root = v.add_node(position=[2, 1, 0], quaternion=[0, 0, q, q])
    h = v.add_box(parent=root, position=[1, 2, 3], tags={'kind': 'probe'})
    v.add_box(tags={'kind': 'probe'})
    v.add_widget('number', 'Speed', 1)
    v.add_text_2d('Paused')
    text = v.describe_scene()
    assert 'Speed' in text and 'Paused' in text and 'bounds=' not in text
    assert 'bounds=' in v.describe_scene(include_bounds=True)
    state = v.get_display_state()
    v.clear()
    monkeypatch.setattr(v, 'get_display_state', lambda **kw: pytest.fail('second read'))
    assert [r['handle'] for r in v.filter_objects(tags={'kind':'probe'}, root=root, state=state)] == [h]
    pose = v.relative_pose(h, root, state=state)
    assert pose['position'] == pytest.approx([1, 2, 3])
    assert pose['quaternion'] == pytest.approx([0, 0, 0, 1])
    with pytest.raises(ValueError):
        v.relative_pose(h, 'missing', state=state)


def test_late_hit(lab):
    v = lab()
    h = v.add_points([[0, 0, 0]])
    ws, snapshot = lab.page(v.view_id)
    v.update_points(h, [])
    root = v.add_node(name='new root')
    v.set_parent(h, root)
    v.set_object_metadata(h, name='updated', tags={'source': 'current'})
    send(ws, snapshot, 'picked', dict(handle=h, hit_type='point', point_index=0, data_seq=1))
    event = v._client.wait_for_event('picked', timeout=3)
    assert event['data_seq'] == 1 and event['geometry_stale'] is True
    assert event['point_index'] == 0 and event['tags']['source'] == 'current'
    assert event['name'] == 'updated' and event['ancestors'][0]['handle'] == root


def test_batch_pick(browser_runtime):
    _, pages, errors = browser_runtime
    from contextlib import closing
    with closing(fv.open(window_mode=1)) as v:
        page = pages[-1]
        h = v.add_points([[0, 0, 0]], size=9)
        v.set_camera_view(eye=[0, 0, 4], target=[0, 0, 0], up=[0, 1, 0])
        v.set_pick_config(enabled=True, button=0, mode='point')
        wait_drawable(page, h)
        def pick(index, seq):
            # A Host acknowledgement does not mean the Viewer has consumed this batch.
            page.wait_for_function(
                "([h, seq]) => window.__FRAMEVIZ_CORE__.objects.get(h)?.userData.dataSeq === seq",
                arg=[h, seq], timeout=3000,
            )
            page.mouse.click(*screen(page, [0, 0, 0]))
            event = v._client.wait_for_event('picked', timeout=3)
            for r in (event, v.get_picked_info()):
                assert r['handle'] == h and r['point_index'] == index and r['data_seq'] == seq
                assert r['geometry_stale'] is False
        pick(0, 1)
        points = np.ones((500001, 3), dtype=np.float32)
        points[-1] = 0
        assert v.update_points(h, points) == 2
        assert v.get_picked_info()['handle'] is None
        pick(500000, 2)
        page.reload()
        wait_drawable(page, h)
        pick(500000, 2)
        v.update_points(h, [])
        assert v.get_picked_info()['handle'] is None
        v.update_points(h, [[0, 0, 0]])
        pick(0, 4)
        v.remove(h)
        assert v.get_picked_info()['handle'] is None
        h = v.add_points([[0, 0, 0]])
        wait_drawable(page, h)
        pick(0, 1)
        v.clear()
        assert v.get_picked_info()['handle'] is None
        assert not errors


@pytest.mark.parametrize('action', ['remove', 'clear', 'replace'])
def test_clear_instance_pick(browser_runtime, action):
    from contextlib import closing
    _, pages, errors = browser_runtime
    with closing(fv.open(window_mode=1)) as v:
        page = pages[-1]
        h = v.add_instances('box', [[0, 0, 0]], params={'size': [.5, .5, .5]})
        v.set_camera_view(eye=[0, 0, 4], target=[0, 0, 0], up=[0, 1, 0])
        v.set_pick_config(enabled=True, button=0)
        wait_drawable(page, h)
        page.mouse.click(*screen(page, [0, 0, 0]))
        assert v._client.wait_for_event('picked', timeout=3)['handle'] == h
        v.update_instances(h, color='red')
        info = v.get_picked_info()
        assert info['handle'] == h and info['instance_index'] == 0 and info['data_seq'] == 1
        if action == 'clear':
            v.clear()
        elif action == 'remove':
            v.remove(h)
        else:
            v.update_instances(h, positions=[[1, 0, 0]])
        assert v.get_picked_info()['handle'] is None
        assert not errors


def test_instance_appearance(browser_runtime):
    from contextlib import closing
    _, pages, errors = browser_runtime
    with closing(fv.open(window_mode=1)) as v:
        page = pages[-1]
        h = v.add_instances("box", [[0, 0, 0]], color="blue")
        wait_drawable(page, h)
        assert v.update_instances(h, color='red', alpha=.5) == 1
        v.get_picked_info()
        rgba = page.evaluate("""h => {
            const m = window.__FRAMEVIZ_CORE__.objects.get(h).material
            return [...m.color.toArray(), m.opacity]
        }""", h)
        assert rgba == pytest.approx([1, 0, 0, .5])
        assert not errors


@pytest.mark.parametrize("lost", [False, True])
def test_point_upload_uncertain(lab, monkeypatch, lost):
    v = lab()
    h = v.add_points([[1, 2, 3]])
    other = lab()
    other.add_points([[2, 3, 4]])
    def resources():
        r = lab.cmd("get_resource_counts", {})
        return r["buffers"], r["buffer_bytes"]
    baseline = resources()
    method = "send_command" if lost else "send_command_with_binary"
    original = getattr(v._client, method)
    def inject(*args, **kw):
        result = original(*args, **kw)
        if not lost or args[0] == "update_points":
            raise TimeoutError("reply lost")
        return result
    monkeypatch.setattr(v._client, method, inject)
    with pytest.raises(TimeoutError):
        v.update_points(h, [[7, 8, 9]])
    obj = v.get_display_state(include_bounds=True)["objects"][0]
    assert obj["data_seq"] == (2 if lost else 1)
    assert obj["world_bounds"]["min"] == ([7, 8, 9] if lost else [1, 2, 3])
    assert resources() == baseline


def test_real_late_pick(browser_runtime):
    from contextlib import closing
    from test_inspect import hold
    _, pages, errors = browser_runtime
    with closing(fv.open(window_mode=1)) as v:
        page = pages[-1]
        h = v.add_points([[0, 0, 0]], size=8, name='old')
        v.set_camera_view(eye=[0, 0, 4], target=[0, 0, 0], up=[0, 1, 0])
        v.set_pick_config(enabled=True, button=0, mode='point')
        wait_drawable(page, h)
        page.evaluate(hold)
        page.evaluate("deferOne('event','picked')")
        page.mouse.click(*screen(page, [0, 0, 0]))
        page.wait_for_function('() => window.saved?.name === "picked"')
        v.update_points(h, [[1, 0, 0]])
        v.set_object_metadata(h, name='new')
        assert v.get_picked_info()['handle'] is None
        page.evaluate("window.release()")
        event = v._client.wait_for_event('picked', timeout=3)
        assert event['point_world'] == pytest.approx([0, 0, 0], abs=.01)
        assert event['data_seq'] == 1 and event['geometry_stale'] and event['name'] == 'new'
        assert not errors


def test_invalid_replacement_fields(lab):
    v = lab()
    h = v.add_points([[0, 0, 0]])
    before = v.get_display_state()
    positions = before['objects'][0]['data']['positions']
    with pytest.raises(RuntimeError, match='ERR_INVALID_ARGS'):
        lab.cmd("update_points", dict(scene_id=v.scene_id, handle=h, positions=positions, parent="missing"))
    assert v.get_display_state() == before


@pytest.mark.parametrize('count', [2, 500001])
def test_vertex_color_alpha_live_and_reload(browser_runtime, count):
    from contextlib import closing
    _, pages, errors = browser_runtime
    with closing(fv.open(window_mode=1)) as v:
        page = pages[-1]
        h = v.add_points([[0, 0, 0]], colors=[[1, 0, 0]])
        wait_drawable(page, h)
        v.set_alpha(h, .35)
        pts = np.zeros((count, 3), dtype=np.float32)
        colors = np.zeros_like(pts)
        colors[:, 2] = 1
        assert v.update_points(h, pts, colors=colors) == 2
        assert v.get_alpha(h) == pytest.approx(.35)
        v.get_picked_info()
        for reload in (False, True):
            if reload:
                page.reload()
                wait_drawable(page, h)
            parts = page.evaluate("""h => {
                const root = window.__FRAMEVIZ_CORE__.objects.get(h)
                return (root.isGroup ? root.children : [root]).map(p => [
                    p.material.opacity, p.material.transparent, p.material.vertexColors,
                    p.geometry.attributes.color.getZ(0)
                ])
            }""", h)
            assert len(parts) == (1 if count == 2 else 2)
            for opacity, transparent, vertex, blue in parts:
                assert opacity == pytest.approx(.35)
                assert transparent and vertex and blue == 1
        assert not errors


def test_hidden_overlay_reload(browser_runtime):
    from contextlib import closing
    _, pages, errors = browser_runtime
    with closing(fv.open(window_mode=1)) as v:
        page = pages[-1]
        h = v.add_text_2d('hidden-on-refresh')
        label = page.get_by_text('hidden-on-refresh', exact=True)
        label.wait_for(state='visible', timeout=3000)
        v.set_visible(h, False)
        label.wait_for(state='hidden', timeout=3000)
        page.reload()
        label.wait_for(state='attached', timeout=3000)
        assert not label.is_visible()
        assert not errors
