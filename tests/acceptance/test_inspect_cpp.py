"""Drive the native SDK against the same private Host as the Python SDK."""
from contextlib import contextmanager
import os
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


def test_cpp_rejects_foreign_handles(lab):
    a, b = lab(), lab()
    obj = b.add_box()
    instances = b.add_instances("sphere", [[0, 0, 0]], params={"radius": .1})
    text = b.add_text_3d("before")
    before = b.get_display_state()
    count = lab.cmd("get_resource_counts", {})["buffers"]
    with probe("scope", a.view_id, obj, instances, text) as (_, rejected):
        assert rejected == "7"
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
