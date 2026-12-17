"""Drive the native SDK against the same private Host as the Python SDK."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess

import pytest
from test_inspect import lab, scenes, eventually, send


@contextmanager
def probe(mode, *args):
    binary = os.environ.get("FRAMEVIZ_CPP_INSPECT")
    if not binary:
        pytest.skip("Set FRAMEVIZ_CPP_INSPECT to the compiled inspect harness")
    with subprocess.Popen([binary, mode, *args], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True) as child:
        try:
            line = child.stdout.readline().strip()
            assert line, child.stderr.read()
            yield child, line
            _, error = child.communicate(input="go\n", timeout=8)
            assert child.returncode == 0, error
        finally:
            if child.poll() is None:
                child.kill()


def test_cpp_shares_source_with_own_connection(lab, monkeypatch):
    source = lab()
    monkeypatch.delenv('FRAMEVIZ_AUTH_TOKEN')
    with probe("share", source.view_id) as (_, handle):
        assert source.is_object_alive(handle)


@pytest.mark.parametrize("kind", ["shared", "independent"])
def test_failed_cpp_open_releases_view_and_scene(lab, kind):
    source = lab()
    box = source.add_box()
    before = lab.cmd("list_views", {})
    record = Path(os.environ["FRAMEVIZ_DISCOVERY_PATH"])
    for path in (record, record.with_suffix(".hosts") / f"{lab.info['port']}.json"):
        data = json.loads(path.read_text())
        data.pop("viewer_url")
        path.write_text(json.dumps(data))
    with probe("fail-open", source.view_id, kind) as (_, error):
        assert "ERR_RENDERER_UNAVAILABLE" in error
    assert lab.cmd("list_views", {}) == before
    assert scenes(lab) == {source.scene_id: 1}
    assert source.is_object_alive(box)
    source.close()
    eventually(lambda: not scenes(lab))


def test_failed_browser_launcher_releases_cpp_view(lab, monkeypatch, tmp_path):
    source = lab()
    before = lab.cmd("list_views", {})
    if os.name != "nt":
        for program in ("open", "xdg-open"):
            launcher = tmp_path / program
            launcher.write_text("#!/bin/sh\nexit 1\n")
            launcher.chmod(0o700)
        monkeypatch.setenv("PATH", str(tmp_path) + os.pathsep + os.environ["PATH"])
        monkeypatch.setenv("DISPLAY", ":0")
    # On Windows inspect.exe supplies a failing ShellExecuteA at link time.
    with probe("fail-open", source.view_id, "shared", "launcher") as (_, error):
        assert "Unable to open Viewer" in error
    assert lab.cmd("list_views", {}) == before
    source.close()
    eventually(lambda: not scenes(lab))


def test_cpp_secondary_host_token_from_registry(lab, monkeypatch, tmp_path):
    import frameviz as fv
    from test_standalone_viewer import standalone_runtime
    second = tmp_path / "second"
    second.mkdir()
    with standalone_runtime(second) as (info, _, _, _):
        registry = tmp_path / "state/host.hosts"
        registry.mkdir(exist_ok=True)
        (registry / f"{info['port']}.json").write_text(json.dumps(info))
        monkeypatch.delenv("FRAMEVIZ_AUTH_TOKEN")
        monkeypatch.setenv("FRAMEVIZ_HOST", info["ws_url"])
        source = fv.open(url=info["ws_url"], window_mode=0)
        try:
            with probe("share", source.view_id) as (_, handle):
                assert source.is_object_alive(handle)
        finally:
            source.close()


def test_cpp_rejects_foreign_handles(lab):
    a, b = lab(), lab()
    obj = b.add_box()
    instances = b.add_instances("sphere", [[0, 0, 0]], params={"radius": .1})
    text = b.add_text_3d("before")
    overlay = b.add_text_2d('private')
    before = b.get_display_state()
    count = lab.cmd("get_resource_counts", {})["buffers"]
    with probe("scope", a.view_id, obj, instances, text, overlay) as (_, rejected):
        assert rejected == "11"
        assert lab.cmd("get_resource_counts", {})["buffers"] == count
    assert b.get_display_state() == before


def test_cpp_stale_observer(lab):
    a, b = lab(), lab()
    a.add_box()
    old = a.scene_id
    with probe("observer", a.view_id):
        a.attach_scene(b.scene_id)
        a.add_text_2d("protected")
    assert scenes(lab)[old] == len(a.get_display_state()["overlays"]) == 1


def test_python_producer(lab):
    a, b = lab(), lab()
    obj = a.add_box()
    a.allow_external_attach()
    with probe("shared", a.scene_id):
        lab(view=a.view_id).attach_scene(b.scene_id)
    a.set_transform(obj, position=[5, 0, 0])
    assert a.get_transform(obj)["position"][0] == 5


def test_cpp_producer(lab):
    b = lab()
    with probe("producer") as (_, result):
        scene, view, obj = result.split()
        shared = lab(share=scene)
        lab(view=view).attach_scene(b.scene_id)
        shared.close()
        assert scenes(lab)[scene] == 1
    eventually(lambda: scene not in scenes(lab))


@pytest.mark.parametrize("mode", ["race", "events"])
def test_cpp_callback(lab, mode):
    a, b = lab(), lab()
    a.add_box()
    b.add_box()
    with probe(mode, a.scene_id, b.scene_id) as (_, view):
        socket, snap = lab.page(view)
        if mode == "events":
            for v in (a, b):
                peer, initial = lab.page(v.view_id)
                send(peer, initial, "key_down", {"key": "test"})
                assert v._client.wait_for_event("key_down", filter_fn=lambda d: d["view_id"] == v.view_id)
        send(socket, snap, "key_down", {"key": "end"})
        if mode == "race":
            from test_inspect import receive
            assert receive(socket, "scene_snapshot")["scene_id"] == b.scene_id
    assert scenes(lab) == {a.scene_id: 1, b.scene_id: 1}


def test_cpp_dynamic(lab):
    import json
    a = lab()
    q = .5**.5
    root = a.add_node(position=[2, 1, 0], quaternion=[0, 0, q, q])
    a.add_widget("number", "Gain", 1)
    a.add_text_2d("Monitor")
    with probe("dynamic", a.view_id, root) as (_, output):
        record = json.loads(output)
        assert record["pose"] == pytest.approx([1, 2, 3])
        assert record["rotation"] == pytest.approx([0, 0, 0, 1])
        assert all(word in record['summary'] for word in ('Sample', 'Gain', 'Monitor'))
        assert "bounds=" not in record['summary']
        assert record['summary'].splitlines()[0] == a.describe_scene().splitlines()[0]
        cloud = record['object']
        assert len(cloud['data']['chunks']) == 2 and cloud['data_seq'] == 2
        assert cloud['world_bounds']['max'][2] == 7
        assert a.update_points(cloud['handle'], [[0, 0, 0]]) == 4


def test_cpp_picked_info(lab):
    import json
    from threading import Thread
    from test_inspect import receive
    a = lab()
    cloud = a.add_points([[0, 0, 0]])
    ws, snapshot = lab.page(a.view_id)
    def viewer():
        packet = receive(ws, 'sync')
        assert packet['command'] == 'get_picked_info'
        send(ws, snapshot, 'pick_info_response', dict(
            request_id=packet['args']['request_id'], handle=cloud,
            data_seq=1, point_index=0, hit_type='point'))
    thread = Thread(target=viewer)
    thread.start()
    with probe('pick', a.view_id) as (_, line):
        record = json.loads(line)
        assert record['point_index'] == 0 and record['data_seq'] == 1
        assert record['handle'] == cloud and record['geometry_stale'] is False
    thread.join(timeout=3)
    assert not thread.is_alive()


@pytest.mark.parametrize('mode', ['wait', 'filter', 'stale-wait'])
def test_cpp_wait_event(lab, mode):
    a, b = lab(), lab()
    sibling = lab(share=a.scene_id)
    with probe(mode, a.view_id):
        for v in (b, sibling, a):
            ws, snapshot = lab.page(v.view_id)
            send(ws, snapshot, 'key_down', {'key': 'end' if v is a else 'foreign'})
            assert lab.admin.wait_for_event('key_down', filter_fn=lambda d: d['view_id'] == v.view_id)
        if mode == 'stale-wait':
            original = a.scene_id
            a.attach_scene(b.scene_id)
            a.attach_scene(original)


def test_cpp_scene_wait_and_widgets(lab):
    a, b = lab(), lab()
    sibling = lab(share=a.scene_id)
    with probe('scene-wait', a.view_id, sibling.view_id):
        for v in (b, sibling):
            widget = v.add_widget('number', 'Gain', 1)
            ws, snapshot = lab.page(v.view_id)
            send(ws, snapshot, 'key_down', {'key': 'sibling'})
            assert lab.admin.wait_for_event('key_down', filter_fn=lambda d: d['view_id'] == v.view_id)
            assert send(ws, snapshot, 'set_widget_value', {'widget_id': widget, 'value': 2},
                        command=True)['ok']
