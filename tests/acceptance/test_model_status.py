"""Read an existing page's model state. Never open a replacement renderer."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
import subprocess

import pytest
import frameviz as fv
from test_browser_reuse import browser_runtime, standalone
from test_inspect import lab, receive, send
from test_lan_viewer import lan_host, remote_auth

TRIANGLE = """solid example
facet normal 0 0 1
outer loop
vertex 0 0 0
vertex 1 0 0
vertex 0 1 0
endloop
endfacet
endsolid example
"""


def test_late_observer_original_page_and_model_bounds(browser_runtime, standalone):
    context, opened, errors = browser_runtime
    source = fv.open(window_mode=1, timeout=4)
    page = opened[0]
    routes = []
    page.route('**/example.stl', lambda route: routes.append(route))
    page.route('**/absent.stl*', lambda route: route.fulfill(status=404))
    parent = source.add_node(position=[2, 0, 0])
    source.add_box(position=[10,0,0], parent=parent)
    model = source.load_mesh(url='/example.stl', scale=[2,3,1], parent=parent)
    source.add_box(parent=model, position=[90,0,0])
    bad = source.load_mesh(url='/absent.stl?key=test-credential#private')
    unknown = source.load_mesh(url='/example.obj?signature=test-credential')
    try:
        page.wait_for_function('h=>window.__FRAMEVIZ_CORE__.getRenderStatus().failed.includes(h)', arg=bad)
        assert routes
        late = fv.connect(view_id=source.view_id)
        try:
            rows = late.get_model_status([model, bad, unknown])
            assert rows[model] == dict(load_status='loading', error=None, world_bounds=None)
            assert rows[bad]['load_status'] == 'failed' and rows[bad]['error']
            assert rows[unknown]['error'] == 'Unsupported mesh format'
            assert 'test-credential' not in json.dumps(rows)
            initial = source.get_camera_pose()
            source.reset_camera('fit_object', parent)
            page.wait_for_timeout(450)
            for field, value in source.get_camera_pose().items():
                assert value == pytest.approx(initial[field], abs=1e-10)
            routes.pop().fulfill(body=TRIANGLE, content_type='model/stl')
            page.wait_for_function('h=>window.__FRAMEVIZ_CORE__.objects.has(h)', arg=model)
            page.wait_for_timeout(420)
            for field, value in source.get_camera_pose().items():
                assert value == pytest.approx(initial[field], abs=1e-10)
            ready = late.get_model_status([model])[model]
            assert ready == dict(load_status='ready', error=None,
                                 world_bounds=dict(min=[2,0,0], max=[4,3,0]))
            source.set_visible(model, False)
            source.set_transform(parent, position=[4, 1, 2])
            moved = late.get_model_status([model, bad])
            assert moved[model]['world_bounds'] == dict(min=[4,1,2], max=[6,4,2])
            assert page.evaluate('h=>{const c=window.__FRAMEVIZ_CORE__; return c.modelBounds.has(c.objects.get(h))}',model)
            binary = os.environ.get('FRAMEVIZ_CPP_INSPECT')
            if binary:
                child = subprocess.run([binary, 'models', source.view_id, model, bad],
                    env=dict(os.environ, FRAMEVIZ_HOST=standalone[0]['ws_url']),
                    capture_output=True, text=True, timeout=10, check=True)
                assert json.loads(child.stdout) == moved
            second = context.new_page()
            second.goto(source.get_viewer_url())
            second.wait_for_function('h=>window.__FRAMEVIZ_CORE__.frames.has(h)', arg=model)
            with pytest.raises(RuntimeError, match='ERR_VIEWER_AMBIGUOUS'):
                late.get_model_status([model])
            second.close()
            source.remove(bad)
            page.wait_for_function('h=>!window.__FRAMEVIZ_CORE__.getRenderStatus().failed.includes(h)', arg=bad)
            with pytest.raises(RuntimeError, match='ERR_NOT_FOUND'):
                late.get_model_status([model,bad])
            assert not errors
        finally:
            late.close()
    finally:
        source.close()


TRIANGLE_DAE = """<COLLADA version="1.4.1">
      <asset><unit meter="1"/><up_axis>Y_UP</up_axis></asset>
      <library_geometries><geometry id="triangle"><mesh>
        <source id="xyz"><float_array id="coords" count="9">0 0 0 1 0 0 0 2 0</float_array>
          <technique_common><accessor source="#coords" count="3" stride="3"/></technique_common></source>
        <vertices id="vertices"><input semantic="POSITION" source="#xyz"/></vertices>
        <triangles count="1"><input semantic="VERTEX" source="#vertices" offset="0"/><p>0 1 2</p></triangles>
      </mesh></geometry></library_geometries>
      <library_visual_scenes><visual_scene id="scene"><node id="part">
        <translate>1 2 3</translate><instance_geometry url="#triangle"/>
      </node></visual_scene></library_visual_scenes>
      <scene><instance_visual_scene url="#scene"/></scene>
    </COLLADA>"""


@pytest.mark.parametrize('status', [200, 404])
def test_concurrent_mesh_handles_and_snapshot_replay(browser_runtime, status):
    _, opened, errors = browser_runtime
    viz = fv.open(window_mode=1)
    page = opened[0]
    requests = []
    page.route('**/finger.stl', lambda route: requests.append(route))
    try:
        root = viz.add_node(position=[5, 0, 0])
        fingers = [viz.load_mesh(url='/finger.stl', pos=[x, 0, 0], parent=root) for x in (-1, 1)]
        for replay in (False, True):
            if replay:
                page.reload()
            # Hold the HTTP response until both handles are awaiting this one URL.
            page.wait_for_function("""hs => hs.every(h =>
                window.__FRAMEVIZ_CORE__?.pendingLoads.has(h))""", arg=fingers, timeout=5000)
            assert len(requests) == 1
            requests.pop().fulfill(status=status, body=TRIANGLE, content_type='model/stl')
            page.wait_for_function("""hs => hs.every(h =>
                !window.__FRAMEVIZ_CORE__.pendingLoads.has(h))""", arg=fingers, timeout=5000)
            rows = viz.get_model_status(fingers)
            assert [rows[h]['load_status'] for h in fingers] == ['ready' if status == 200 else 'failed'] * 2
            if status == 200:
                assert [rows[h]['world_bounds']['min'][0] for h in fingers] == [4, 6]
        if status == 200:
            viz.reset_camera('fit_object', root)
            page.wait_for_function("""() => Math.abs(
                window.__FRAMEVIZ_CORE__.cameraController.controls.target.x - 5.5) < 1e-5""",
                timeout=4000)
        assert not errors
    finally:
        viz.close()


def test_coalesced_collada_still_waits_for_texture(browser_runtime):
    _, opened, _ = browser_runtime
    viz = fv.open(window_mode=1)
    page = opened[0]
    # A texture registered during parsing must keep each handle pending even
    # if the two loaders share the top-level FileLoader request.
    dae = TRIANGLE_DAE.replace('<library_geometries>', """
      <library_images><image id="img"><init_from>missing.png</init_from></image></library_images>
      <library_effects><effect id="paint"><profile_COMMON>
        <newparam sid="surface"><surface type="2D"><init_from>img</init_from></surface></newparam>
        <newparam sid="sampler"><sampler2D><source>surface</source></sampler2D></newparam>
        <technique sid="std"><phong><diffuse><texture texture="sampler" texcoord="uv"/>
        </diffuse></phong></technique>
      </profile_COMMON></effect></library_effects>
      <library_materials><material id="coat"><instance_effect url="#paint"/></material></library_materials>
      <library_geometries>""")
    models, textures = [], []
    page.route('**/coated.dae', lambda route: models.append(route))
    page.route('**/missing.png', lambda route: textures.append(route))
    try:
        handles = [viz.load_mesh(url='/coated.dae') for _ in range(2)]
        page.wait_for_function('() => window.__FRAMEVIZ_CORE__.pendingLoads.size === 2', timeout=5000)
        assert len(models) == 1
        with page.expect_request('**/missing.png', timeout=5000):
            models[0].fulfill(body=dae, content_type='model/vnd.collada+xml')
        page.wait_for_function("() => document.readyState === 'complete'")
        assert {row['load_status'] for row in viz.get_model_status(handles).values()} == {'loading'}
        assert textures
        for route in textures:
            route.fulfill(status=404)
        page.wait_for_function('() => window.__FRAMEVIZ_CORE__.pendingLoads.size === 0', timeout=5000)
        assert {row['load_status'] for row in viz.get_model_status(handles).values()} == {'failed'}
    finally:
        viz.close()


def test_dae_internal_transform_and_reloaded_page(browser_runtime):
    _, opened, _ = browser_runtime
    source = fv.open(window_mode=1, timeout=4)
    page = opened[0]
    dae = TRIANGLE_DAE
    page.route('**/triangle.dae', lambda route: route.fulfill(body=dae, content_type='model/vnd.collada+xml'))
    try:
        root = source.add_node(position=[3,0,0])
        h = source.load_mesh(url='/triangle.dae', parent=root)
        for reload in (False, True):
            if reload:
                page.reload()
            page.wait_for_function('h=>window.__FRAMEVIZ_CORE__?.objects.has(h)', arg=h, timeout=4000)
            assert source.get_model_status([h])[h]['world_bounds'] == {'min':[4,2,3], 'max':[5,4,3]}
        half = 0.5 ** 0.5
        source.set_transform(root, position=[0,0,1], quaternion=[0,0,half,half])
        box = source.get_model_status([h])[h]['world_bounds']
        assert box['min'] == pytest.approx([-4,1,4])
        assert box['max'] == pytest.approx([-2,2,4])
        source.clear()
        with pytest.raises(RuntimeError, match='ERR_NOT_FOUND'):
            source.get_model_status([h])
    finally:
        source.close()


@pytest.mark.parametrize('sdk', ['python', 'cpp'])
def test_millimetre_collada_preserves_file_axes_and_applies_scale_once(browser_runtime, standalone, sdk):
    binary = os.environ.get('FRAMEVIZ_CPP_INSPECT')
    if sdk == 'cpp' and not binary:
        pytest.skip('Set FRAMEVIZ_CPP_INSPECT to the compiled inspect harness')
    _, opened, errors = browser_runtime
    viz = fv.open(window_mode=1, timeout=4)
    page = opened[0]
    dae = (TRIANGLE_DAE.replace('meter="1"', 'meter="0.001"').replace('Y_UP', 'Z_UP')
           .replace('0 0 0 1 0 0 0 2 0', '0 0 0 1000 0 0 0 2000 0')
           .replace('<translate>1 2 3', '<translate>100 200 300'))
    url = '/millimetres.dae'
    page.route('**' + url, lambda route: route.fulfill(body=dae, content_type='model/vnd.collada+xml'))

    def check(handle, low, high):
        row = viz.get_model_status([handle])[handle]
        assert row['load_status'] == 'ready'
        assert row['world_bounds']['min'] == pytest.approx(low)
        assert row['world_bounds']['max'] == pytest.approx(high)

    try:
        if sdk == 'cpp':
            result = subprocess.run([binary, 'load-dae', viz.view_id, url],
                env=dict(os.environ, FRAMEVIZ_HOST=standalone[0]['ws_url']),
                text=True, capture_output=True, timeout=10, check=True)
            normal, scaled = json.loads(result.stdout)
        else:
            normal = viz.load_mesh(url=url)
            scaled = viz.load_mesh(url=url, scale=[2, 3, 4])
        child = viz.add_node(parent=scaled, position=[1, 0, 0])
        for reload in (False, True):
            if reload:
                page.reload()
            page.wait_for_function('hs=>hs.every(h=>window.__FRAMEVIZ_CORE__?.objects.has(h))',
                                   arg=[normal, scaled], timeout=5000)
            check(normal, [.1, .2, .3], [1.1, 2.2, .3])
            check(scaled, [.2, .6, 1.2], [2.2, 6.6, 1.2])
            # Cross-check actual transformed vertices independently of the status cache.
            vertices = page.evaluate("""h => {
              const obj = window.__FRAMEVIZ_CORE__.objects.get(h);
              const mesh = obj.getObjectByProperty('isMesh', true);
              const pos = mesh.geometry.getAttribute('position');
              return Array.from({length: pos.count}, (_, i) =>
                mesh.localToWorld(mesh.position.clone().fromBufferAttribute(pos, i)).toArray());
            }""", scaled)
            for vertex, expected in zip(sorted(vertices), [[.2,.6,1.2], [.2,6.6,1.2], [2.2,.6,1.2]]):
                assert vertex == pytest.approx(expected)
            assert len(vertices) == 3
        viz.set_geometry_scale(scaled, [3, 4, 5])
        half = 0.5 ** 0.5
        viz.set_transform(scaled, position=[2, 1, 0], quaternion=[half, 0, 0, half])
        check(scaled, [2.3, -.5, .8], [5.3, -.5, 8.8])
        assert viz.get_transform(child, space='world')['position'] == pytest.approx([3,1,0])
        assert not errors
    finally:
        viz.close()


def test_model_query_errors_are_distinct(lab):
    v = lab()
    m = v.load_mesh(url='/example.stl')
    for invalid in (m, [], [m,m], [None], [''], [str(i) for i in range(129)]):
        with pytest.raises(ValueError):
            v.get_model_status(invalid)
    for h, code in ((m, 'ERR_VIEWER_UNAVAILABLE'), (v.add_box(), 'ERR_INVALID_TYPE'),
                    ('missing', 'ERR_NOT_FOUND'), (lab().load_mesh(url='x.stl'), 'ERR_INVALID_SCOPE')):
        with pytest.raises(RuntimeError, match=code):
            v.get_model_status([h])
    lab.page(v.view_id)
    with pytest.raises(RuntimeError, match='ERR_UNSUPPORTED'):
        v.get_model_status([m])


@pytest.mark.parametrize('change', ['none', 'remove', 'rebind', 'disconnect', 'switch', 'timeout', 'ambiguous', 'invalid'])
def test_correlated_model_reply(lab, change):
    source, other = lab(), lab()
    h = source.load_mesh(url='x.stl')
    viewer, snapshot = lab.page(source.view_id, session='status', model_status=True)
    wrong, wrong_snapshot = lab.page(other.view_id, model_status=True)
    observer = lab(view=source.view_id)
    with ThreadPoolExecutor(1) as pool:
        pending = pool.submit(observer.get_model_status, [h])
        request = receive(viewer, 'sync')
        assert request['command'] == 'get_model_status'
        reply = dict(request_id=request['args']['request_id'], view_id=source.view_id,
                     models={h:dict(load_status='failed',error='https://local/?secret=test')})
        send(wrong, wrong_snapshot, 'model_status_response', reply)
        assert other.is_object_alive(other.add_box())
        assert not pending.done()
        expected = 'ERR_VIEWER_UNAVAILABLE|ERR_VIEW_REBOUND'
        if change == 'remove':
            source.remove(h)
            expected = 'ERR_NOT_FOUND'
        if change == 'rebind':
            source.attach_scene(other.scene_id)
        if change == 'switch':
            for target in (other, source):
                lab.cmd('present_view', dict(view_id=target.view_id, browser_session='status'))
        if change == 'disconnect':
            viewer.close()
        if change == 'timeout':
            expected = 'ERR_VIEWER_TIMEOUT'
        if change == 'ambiguous':
            lab.page(source.view_id, model_status=True)
            expected = 'ERR_VIEWER_AMBIGUOUS'
        if change == 'invalid':
            reply['models'][h] = dict(load_status='ready',world_bounds={'min':[1], 'max':[0]})
            expected = 'ERR_INVALID_RESPONSE'
        if change not in ('timeout','disconnect'):
            send(viewer, snapshot, 'model_status_response', reply)
        if change == 'none':
            assert pending.result(4) == {h:dict(load_status='failed', error='Model loading failed',world_bounds=None)}
            assert source._client.wait_for_event('model_status_response',timeout=.15) is None
        else:
            with pytest.raises(RuntimeError, match=expected):
                pending.result(5)


def test_lan_cannot_answer_model_queries(tmp_path):
    with lan_host(tmp_path) as (viz, _, _):
        h = viz.load_mesh(url='/example.stl')
        ws, auth = remote_auth(viz.get_lan_view_link())
        with ws:
            assert auth['ok']
            receive(ws,'scene_snapshot')
            assert not viz.is_viewer_ready()
            with pytest.raises(RuntimeError, match='ERR_VIEWER_UNAVAILABLE'):
                viz.get_model_status([h])
