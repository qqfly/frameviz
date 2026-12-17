"""Reproductions from the Inspect reviews. Only use a private source-built Host."""
import json
import os
from collections import Counter
import time
from contextlib import ExitStack
from queue import Queue
from threading import Event

import frameviz as fv
import pytest
from websockets.sync.client import connect
from frameviz.client import PROTOCOL_VERSION, FrameVizClient
from test_standalone_viewer import standalone_runtime


@pytest.fixture
def lab(tmp_path, monkeypatch):
    with ExitStack() as stack:
        info, _, _, record = stack.enter_context(standalone_runtime(tmp_path))
        for key, value in dict(HOST=info['ws_url'], AUTH_TOKEN=info['token'],
                               DISCOVERY_PATH=str(record), AUTO_START_WS='0').items():
            monkeypatch.setenv('FRAMEVIZ_' + key, value)
        admin = FrameVizClient(info['ws_url'], token=info['token'])
        admin.connect()
        stack.callback(admin.close)

        def new(share=None, view=None, **kwargs):
            viz = (fv.open(window_mode=0, share_scene=share, **kwargs) if view is None
                   else fv.connect(view_id=view, **kwargs))
            stack.callback(viz._client.close)
            return viz

        def page(view, session='', model_status=False):
            url = info['ws_url'] + '?type=viewer&view_id=' + view
            if session:
                url += '&browser_session=' + session
            ws = stack.enter_context(connect(url, origin='http://localhost:8888'))
            ws.send(json.dumps(dict(type='auth', token=info['token'], camera_view_v2=True, model_status=model_status)))
            assert receive(ws, 'auth_resp')['ok']
            return ws, receive(ws, 'scene_snapshot')

        new.page, new.cmd = page, admin.send_command
        new.info, new.admin = info, admin
        yield new


def receive(ws, kind):
    while True:
        message = json.loads(ws.recv(timeout=3))
        if message['type'] == kind:
            return message


def send(ws, snapshot, name, data, command=False):
    packet = dict(type='cmd' if command else 'event', name=name, protocol_version=PROTOCOL_VERSION,
                  presentation=snapshot.get('presentation'), id='test')
    packet['args' if command else 'data'] = data
    ws.send(json.dumps(packet))
    if command:
        return receive(ws, 'resp')


def eventually(check):
    until = time.monotonic() + 3
    while not check():
        assert time.monotonic() < until
        time.sleep(.01)


def scenes(lab):
    return {s['scene_id']: s['object_count'] for s in lab.cmd('list_scenes', {})['scenes']}


@pytest.mark.parametrize('method', [
    'get_color', 'get_alpha', 'get_visible', 'is_object_alive', 'clone_object',
    'update_text_3d', 'update_instances'])
def test_foreign_object(lab, method):
    a, b = lab(), lab()
    target = b.add_box()
    args = []
    if method == 'update_text_3d':
        target, args = b.add_text_3d('original'), ['changed']
    if method == 'update_instances':
        target = b.add_instances('sphere', [[0, 0, 0]], params={'radius': .04})
        args = [[[7, 8, 9]]]
    before = b.get_display_state()
    with pytest.raises(RuntimeError, match='ERR_INVALID_SCOPE'):
        getattr(a, method)(target, *args)
    assert b.get_display_state() == before


def test_protected(lab):
    a, b = lab(), lab()
    a.add_box()
    a.add_widget('text', 'state', 'initial')
    a.add_text_2d('here')
    other = lab(view=a.view_id)
    socket, snapshot = lab.page(a.view_id)
    before = a.get_display_state()
    with pytest.raises(RuntimeError, match='ERR_VIEW_PROTECTED.*share_scene'):
        other.attach_scene(b.scene_id)
    assert a.get_display_state() == before and a.is_viewer_ready()
    assert other.scene_id == a.scene_id
    send(socket, snapshot, 'key_down', {'key': 'j'})
    assert a._client.wait_for_event('key_down', timeout=2)['key'] == 'j'


def test_stale_clear_and_observer(lab):
    a, b = lab(), lab()
    a.add_box()
    b.add_box()
    observer = lab(view=a.view_id)
    old = a.scene_id
    a.attach_scene(b.scene_id)
    a.add_text_2d('here')
    before = a.get_display_state()
    with pytest.raises(RuntimeError, match='ERR_VIEW_REBOUND'):
        observer.clear()
    assert scenes(lab)[old] == 1 and a.get_display_state() == before
    a.attach_scene(old)
    with pytest.raises(RuntimeError, match='ERR_VIEW_REBOUND'):
        observer.add_box()
    observer.close()
    observer.close()
    assert scenes(lab)[old] == 1


@pytest.mark.parametrize('order', ['producer', 'shared', 'rebind', 'external'])
def test_lifetime(lab, order):
    a, b = lab(), lab()
    old = a.scene_id
    h = a.add_box()
    shared = lab(share=old)
    if order == 'external':
        a.allow_external_attach(True)
        lab(view=a.view_id).attach_scene(b.scene_id)
    if order == 'rebind':
        a.attach_scene(b.scene_id)
    first, last = (a, shared) if order == 'producer' else (shared, a)
    first.close()
    if order != 'rebind':
        assert scenes(lab)[old] == 1
        last.set_transform(h, position=[1, 0, 0])
    last.close()
    eventually(lambda: old not in scenes(lab))
    assert b.scene_id in scenes(lab)


@pytest.mark.parametrize('recreate', [False, True])
def test_stale_creation(lab, recreate):
    a = lab()
    s, v = a.scene_id, a.view_id
    lab.cmd('destroy_view', {'view_id': v})
    lab.cmd('destroy_scene', {'scene_id': s})
    if recreate:
        lab.cmd('create_scene', {'scene_id': s})
        lab.cmd('create_view', {'scene_id': s, 'view_id': v})
    with pytest.raises(RuntimeError, match='ERR_(NOT_FOUND|VIEW_REBOUND)'):
        a.add_box()
    with pytest.raises(RuntimeError, match='ERR_VIEW_REBOUND'):
        lab(share=a)
    a.close()
    if recreate:
        assert scenes(lab)[s] == 0
        assert any(item['view_id'] == v for item in fv.list_views())
    else:
        assert s not in scenes(lab)


@pytest.mark.parametrize('failure', ['validation', 'rejected', 'interrupted', 'lost', 'disconnect'])
def test_upload(lab, failure, monkeypatch):
    a = lab()
    def buffers():
        return lab.cmd('get_resource_counts', {})['buffers']
    h = a.add_instances('sphere', [[0, 0, 0]], params={'radius': .04})
    if failure == 'rejected':
        a.remove(h)
    baseline = buffers()
    if failure == 'disconnect':
        a._client.send_command('create_buffer', dict(size_bytes=24, dtype='f32', shape=[2, 3]))
        assert buffers() == baseline + 1
        a._client.close()
    elif failure == 'validation':
        with pytest.raises(ValueError):
            a.update_instances(h, [[1, 2, 3]], colors=[[1, 1, 1]] * 2)
    elif failure == 'rejected':
        with pytest.raises(RuntimeError):
            a.update_instances(h, [[1, 2, 3]])
    else:
        send_command = a._client.send_command
        def lose(name, *args, **kwargs):
            result = send_command(name, *args, **kwargs)
            if name == 'update_instances':
                raise TimeoutError('lost reply')
            return result
        def interrupt(*args, **kwargs):
            raise TimeoutError('partial upload')
        if failure == 'lost':
            monkeypatch.setattr(a._client, 'send_command', lose)
        else:
            monkeypatch.setattr(a._client, 'send_command_with_binary', interrupt)
        with pytest.raises(TimeoutError):
            a.update_instances(h, [[1, 2, 3]])
        snap = lab.cmd('get_scene_snapshot', {'scene_id': a.scene_id})
        import base64, struct
        expected = (1, 2, 3) if failure == 'lost' else (0, 0, 0)
        assert struct.unpack('<3f', base64.b64decode(next(iter(snap['buffers'].values()))['data_base64'])) == expected
    eventually(lambda: buffers() == baseline)


@pytest.mark.parametrize('auto', [False, True])
def test_callback_race(lab, auto):
    a, b = lab(auto_events=auto), lab()
    old = a.scene_id
    a.add_box()
    target = b.add_box()
    ws, first = lab.page(a.view_id)
    entered, resume, outcomes = Event(), Event(), Queue()
    def handler(event):
        if event['key'] == 'j':
            entered.set()
            assert resume.wait(5)
            try:
                a.clear()
            except RuntimeError as exc:
                outcomes.put(str(exc))
            else:
                outcomes.put('unsafe')
        else:
            outcomes.put(event['key'])
    a.on('key_down', handler)
    send(ws, first, 'key_down', {'key': 'j'})
    try:
        if auto:
            assert entered.wait(3)
        else:
            eventually(lambda: any(e[0] == 'key_down' for e in list(a._client._event_queue.queue)))
        a.attach_scene(b.scene_id)
        current = receive(ws, 'scene_snapshot')
        assert current['scene_id'] == b.scene_id and current['objects'][0]['handle'] == target
    finally:
        resume.set()
    if auto:
        assert 'ERR_VIEW_REBOUND' in outcomes.get(timeout=3)
    send(ws, current, 'key_down', {'key': 'k'})
    if not auto:
        eventually(lambda: any(e[1].get('key') == 'k' for e in list(a._client._event_queue.queue)))
        a.poll_events()
        assert not entered.is_set()
    assert outcomes.get(timeout=3) == 'k' and outcomes.empty()
    assert scenes(lab) == {old: 1, b.scene_id: 1}


@pytest.mark.parametrize('switch', ['attach', 'page'])
@pytest.mark.parametrize('name', ['key_down', 'set_render_mode', 'set_transform', 'set_widget_value', 'pick_info_response'])
def test_old_presentation(lab, switch, name):
    a, b = lab(), lab()
    obj = a.add_box()
    widget = a.add_widget('text', 'state', 'initial')
    view, scene = a.view_id, a.scene_id
    label = 'inspect_test_session'
    ws, first = lab.page(view, label)
    mirror, unchanged = lab.page(view)
    for target in (b, a):
        if switch == 'attach':
            a.attach_scene(b.scene_id if target is b else scene)
            unchanged = receive(mirror, 'scene_snapshot')
        else:
            assert lab.cmd('present_view', dict(view_id=target.view_id, browser_session=label))['viewer_count'] == 1
        current = receive(ws, 'scene_snapshot')
    assert current['scene_id'] == scene
    args = {'set_render_mode': {'mode': 'wireframe'},
            'set_transform': {'handle': obj, 'pose': {'pos': [1, 2, 3]}},
            'set_widget_value': {'widget_id': widget, 'value': 'wrong'}}
    if name in args:
        reply = send(ws, first, name, args[name], True)
        assert not reply['ok'] and reply['error']['code'] == 'ERR_VIEW_REBOUND'
        assert a.get_display_state()['render_mode'] == 'solid'
        assert a.get_transform(obj)['position'] == [0, 0, 0]
        assert a.get_widget_value(widget) == 'initial'
    elif name == 'key_down':
        send(ws, first, name, {'key': 'old'})
    else:
        request = lab.cmd('get_picked_info', {'view_id': view})['request_id']
        send(ws, first, name, {'request_id': request, 'handle': obj, 'point_index': 7})
        assert lab.admin.wait_for_event(name, timeout=.15, filter_fn=lambda d: d.get('request_id') == request) is None
        send(ws, current, name, {'request_id': request, 'handle': obj, 'point_index': 1})
        answer = lab.admin.wait_for_event(name, timeout=2, filter_fn=lambda d: d.get('request_id') == request)
        assert answer['point_index'] == 1
    for socket, snapshot, key in [(ws, current, 'new'), (mirror, unchanged, 'mirror')]:
        send(socket, snapshot, 'key_down', {'key': key})
        assert a._client.wait_for_event('key_down', timeout=2)['key'] == key


def test_original_scene_reclaimed_after_switch(lab):
    a, b = lab(), lab()
    old = a.scene_id
    a.add_box()
    a.attach_scene(b.scene_id)
    assert scenes(lab)[old] == 1
    a.close()
    eventually(lambda: old not in scenes(lab))


def test_input_scope(lab):
    a, c = lab(), lab()
    b = lab(share=a.scene_id)
    hits = [[], [], []]
    for viz, seen in zip([a, b, c], hits):
        viz.on('key_down', seen.append)
    ws, snapshot = lab.page(b.view_id)
    send(ws, snapshot, 'key_down', {'key': 'k'})
    eventually(lambda: hits[1])
    for v in (a, c):
        v.get_display_state()
    assert list(map(len, hits)) == [0, 1, 0]
    shared = []
    a.on('key_down', shared.append, scope='scene')
    c.on('key_down', hits[2].append, scope='scene')
    send(ws, snapshot, 'key_down', {'key': 'm'})
    eventually(lambda: shared and len(hits[1]) == 2)
    assert shared[0]['view_id'] == b.view_id and list(map(len, hits)) == [0, 2, 0]


def test_browser_close_preserves_orphan_view(lab):
    # native_acceptance.py exercises the actual child-window event in a private app.
    a, b = lab(), lab()
    ws, _ = lab.page(a.view_id)
    ws.close()
    eventually(lambda: not a.is_viewer_ready())
    a._client.close()
    observer = lab(view=a.view_id)
    observer.attach_scene(b.scene_id)
    assert observer.scene_id == b.scene_id


def test_old_sdk_cannot_destroy(lab):
    a = lab()
    with connect(lab.info['ws_url']) as ws:
        ws.send(json.dumps(dict(type='auth', token=lab.info['token'])))
        assert receive(ws, 'auth_resp')['ok']
        for name in ['list_views', 'destroy_scene']:
            ws.send(json.dumps(dict(type='cmd', id='legacy', protocol_version='0.5.0',
                                    name=name, args={'scene_id': a.scene_id})))
            reply = receive(ws, 'resp')
            assert not reply['ok'] and reply['error']['code'] == 'ERR_PROTOCOL_VERSION'
    assert a.scene_id in scenes(lab)


# Only defer one WebSocket.send from this test page. Preserve the original payload and socket.
hold = """
(() => {
  const send = WebSocket.prototype.send;
  window.deferOne = (type,name) => {window.wanted = {type,name};window.saved=null};
  WebSocket.prototype.send = function(data) {
    if (window.wanted && typeof data==='string' && data.startsWith('{')) {
      const m=JSON.parse(data);
      if (m.type===wanted.type && m.name===wanted.name) {
        window.wanted=null;
        window.saved={name:m.name,type:m.type,fields:Object.keys(m.args||m.data),mode:m.args?.mode};
        window.release=()=>send.call(this,data);
        return;
      }
    }
    return send.call(this,data);
  };
})();
"""


def test_real_page_delayed_w(lab):
    from playwright.sync_api import sync_playwright
    a, b = lab(), lab()
    h, target = a.add_box(), b.add_box()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.getenv('FRAMEVIZ_TEST_CHROMIUM'), args=['--use-angle=swiftshader', '--enable-unsafe-swiftshader'])
        page = browser.new_page()
        page.set_default_timeout(8000)
        page.add_init_script(hold)
        page.goto(a.get_viewer_url())
        def visible(handle):
            page.wait_for_function('(h)=>window.__FRAMEVIZ_CORE__?.objects.has(h)', arg=handle)
        visible(h)
        page.evaluate("deferOne('cmd','set_render_mode')")
        page.keyboard.press('w')
        page.wait_for_function('()=>!!window.saved')
        assert a._client.wait_for_event('key_down', timeout=2)['key'] == 'w'
        a.attach_scene(b.scene_id)
        visible(target)
        page.evaluate('window.release()')
        page.keyboard.press('j')
        assert a._client.wait_for_event('key_down', timeout=2)['key'] == 'j'
        assert a.get_display_state()['render_mode'] == 'solid'
        browser.close()


def test_lost_allocation_reply(lab, monkeypatch):
    viz = lab()
    before = lab.cmd("get_resource_counts", {})["buffers"]
    original = viz._client.send_command
    def lose(name, *args, **kwargs):
        result = original(name, *args, **kwargs)
        if name == 'create_buffer':
            raise TimeoutError('allocation response lost')
        return result
    monkeypatch.setattr(viz._client, 'send_command', lose)
    with pytest.raises(TimeoutError):
        viz.add_points([[1, 2, 3]])
    assert lab.cmd("get_resource_counts", {})["buffers"] == before


def test_upload_timeout_with_client_still_connected(lab):
    before = lab.cmd("get_resource_counts", {})["buffers"]
    with connect(lab.info['ws_url']) as ws:
        ws.send(json.dumps(dict(type='auth', token=lab.info['token'])))
        assert receive(ws, 'auth_resp')['ok']
        def command(name, **args):
            ws.send(json.dumps(dict(type='cmd', name=name, id=name, protocol_version=PROTOCOL_VERSION, args=args)))
            return receive(ws, 'resp')
        buf = command('create_buffer', size_bytes=24, dtype='f32', shape=[2, 3])['result']['buffer_id']
        timeout = command('upload_buffer_chunk', buffer_id=buf, offset_bytes=0, chunk_bytes=12)
        assert timeout['error']['code'] == 'ERR_BUFFER_UPLOAD_TIMEOUT'
        assert command('get_resource_counts')['result']['buffers'] == before


def test_reentrant_scope_and_exception(lab, capsys):
    a, b = lab(auto_events=False), lab()
    old = a.scene_id
    ws, first = lab.page(a.view_id)
    seen = []
    def callback(data):
        seen.append((data['key'], a.scene_id))
        if data['key'] == 'outer':
            send(ws, first, 'key_down', {'key': 'nested'})
            eventually(lambda: any(e[1].get('key') == 'nested' for e in list(a._client._event_queue.queue)))
            a.poll_events()
            assert a.scene_id == old
            with pytest.raises(RuntimeError, match='ERR_VIEW_REBOUND'):
                a.add_box()
            seen.append(('restored', a.scene_id))
        elif data['key'] == 'nested':
            a.attach_scene(b.scene_id)
            a.add_box()
            b.add_sphere()
            raise RuntimeError('intentional nested exception')
        else:
            a.close()
            seen.append(('closed', a.scene_id))
    a.on('key_down', callback)
    send(ws, first, 'key_down', {'key': 'outer'})
    eventually(lambda: any(e[0] == 'key_down' for e in list(a._client._event_queue.queue)))
    a.poll_events()
    assert seen == [('outer', old), ('nested', old), ('restored', old)]
    assert 'intentional nested exception' in capsys.readouterr().err
    assert a.scene_id == b.scene_id and scenes(lab) == {old: 0, b.scene_id: 2}
    send(ws, receive(ws, 'scene_snapshot'), 'key_down', {'key': 'close'})
    eventually(lambda: any(e[0] == 'key_down' for e in list(a._client._event_queue.queue)))
    a.poll_events()
    assert seen[-1] == ('closed', b.scene_id)


def test_capture_and_handoff(lab):
    a = lab()
    scene, view = a.scene_id, a.view_id
    a.add_box()
    capture = lab.cmd("create_view", {"capture_from": view})['view_id']
    a.close()
    eventually(lambda: scene not in scenes(lab))
    ws, frozen = lab.page(capture)
    assert len(frozen['objects']) == 1
    ws.close()
    lab.cmd('destroy_view', {'view_id': capture})
    producer = lab()
    scene = producer._client.send_command('create_scene', {})['scene_id']
    consumer = lab(share=scene)
    producer.close()
    consumer.add_box()
    assert scenes(lab)[scene] == 1
    consumer.close()
    eventually(lambda: scene not in scenes(lab))

def test_three_real_views(lab):
    from playwright.sync_api import sync_playwright
    a, c = lab(), lab()
    handle = a.add_box()
    b = lab(share=a.scene_id)
    c.add_box()
    # Same scene, different binding identities and a real rebind history.
    b.attach_scene(c.scene_id)
    b.attach_scene(a.scene_id)
    clients = [a, b, c]
    local, shared = [Counter() for _ in clients], [Counter() for _ in clients]
    for i, viz in enumerate(clients):
        for name in ("key_down", "picked", "transformed"):
            def record(d, i=i, name=name):
                local[i][name] += 1
            def sibling(d, i=i, name=name):
                assert d["view_id"] == b.view_id
                shared[i][name] += 1
            viz.on(name, record)
            viz.on(name, sibling, scope="scene")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("FRAMEVIZ_TEST_CHROME"),
                                     args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        try:
            # Start every navigation before waiting for the first Viewer to render.
            # Each page still has its own context and one six-second load budget.
            pages = [browser.new_page(viewport={"width": 1000, "height": 720}) for _ in clients]
            deadlines = []
            for page, viz in zip(pages, clients):
                page.set_default_timeout(6000)
                url = viz.get_viewer_url()
                deadlines.append(time.monotonic() + 6)
                page.goto(url, wait_until="commit")
            for page, deadline in zip(pages, deadlines):
                remaining_ms = (deadline - time.monotonic()) * 1000
                assert remaining_ms > 0, "Viewer navigation exceeded six seconds"
                page.wait_for_load_state("load", timeout=remaining_ms)
            for page, viz in zip(pages, clients):
                # Background animation frames can be suspended on Windows. Observe
                # each page while foregrounded and poll independently of rAF.
                page.bring_to_front()
                try:
                    page.wait_for_function('()=>window.__FRAMEVIZ_CORE__?.objects.size>0', polling=100)
                except Exception:
                    print("Viewer readiness", viz.view_id, viz.is_viewer_ready(),
                          page.evaluate("""()=>({core:!!window.__FRAMEVIZ_CORE__,
                              objects:window.__FRAMEVIZ_CORE__?.objects.size,
                              ready:document.documentElement.dataset.sceneReady})"""))
                    raise
            p=pages[1]
            p.bring_to_front()
            b.set_camera_view(eye=[0,-7,4],target=[0,0,0],up=[0,0,1])
            b.set_pick_config(enabled=True,mode='object',button=0,ctrl_modifier=False)
            assert b.get_pick_config()['enabled']
            p.wait_for_timeout(250)
            p.keyboard.press('j')
            p.mouse.click(500,360)
            p.wait_for_timeout(240)
            b.attach_gizmo(handle,mask=1)
            p.wait_for_timeout(250)
            x,y=p.evaluate("""()=>{
                const c=window.__FRAMEVIZ_CORE__,m=c.getSceneManager(),r=m.renderer.domElement.getBoundingClientRect(),tips=[];
                c.gizmoManager.controls._gizmo.picker.traverse(o=>{
                    if(o.name!=='TR_X'||!o.geometry)return;
                    o.geometry.computeBoundingBox();
                    const v=o.geometry.boundingBox.getCenter(o.position.clone()).applyMatrix4(o.matrixWorld).project(m.camera);
                    tips.push([r.x+(v.x+1)*r.width/2,r.y+(1-v.y)*r.height/2])
                });
                return tips.sort((a,b)=>b[0]-a[0])[0]
            }""")
            p.mouse.move(x,y)
            p.mouse.down()
            p.mouse.move(x+55,y,steps=10)
            p.mouse.up()
            p.wait_for_timeout(550)
            eventually(lambda: local[1]["transformed"] > 0 and shared[0] == local[1] == shared[1])
            assert set(local[1]) == {"picked", "transformed", "key_down"}
            assert local[1]["key_down"] == 1
            assert not local[0] and not local[2] and not shared[2]
            x = b.get_transform(handle, "world")["position"][0]
            assert x > .1 and a.get_transform(handle, "world")["position"][0] == x
            pages[0].wait_for_function("(h)=>window.__FRAMEVIZ_CORE__.objects.get(h).position.x>.1", arg=handle)
        finally:
            browser.close()


def test_capture_cannot_close_reused_name(lab):
    from frameviz._capture import _capture_view
    from urllib.parse import urlparse, parse_qs
    a = lab()
    with _capture_view(a) as (url, *_):
        view = parse_qs(urlparse(url).query)['view_id'][0]
        lab.cmd('destroy_view', {'view_id': view})
        lab.cmd('create_view', {'view_id': view, 'scene_id': a.scene_id})
    assert any(item['view_id'] == view for item in fv.list_views())


def test_explicit_native_close_identity(lab, monkeypatch):
    import frameviz.viz as api
    a = lab()
    first = a._binding['view_key']
    vid = a.view_id
    calls = []
    def delayed(view, key=None, *_):
        lab.cmd("create_view", dict(view_id=view, scene_id=a.scene_id))
        calls.append((view, key))
        return True
    monkeypatch.setattr(api, '_try_close_tauri_window', delayed)
    fv.destroy_view(vid)
    assert calls == [(vid, first)]
    assert lab(view=vid)._binding['view_key'] != first


def test_shared_source_checks_session_and_binding(lab, monkeypatch):
    owner, other = lab(), lab()
    observer = lab(view=owner.view_id)
    with pytest.raises(ValueError, match='url'):
        lab(share=owner, url=lab.info['ws_url'])
    owner.attach_scene(other.scene_id)
    with pytest.raises(RuntimeError, match='ERR_VIEW_REBOUND'):
        lab(share=observer)
    observer.close()
    current = lab(view=owner.view_id)
    current.close()
    with pytest.raises(RuntimeError, match='active'):
        lab(share=current)
    monkeypatch.setenv('FRAMEVIZ_HOST', 'ws://127.0.0.1:1')
    monkeypatch.setenv('FRAMEVIZ_AUTH_TOKEN', 'invalid')
    sibling = lab(share=owner)
    assert sibling.scene_id == other.scene_id and sibling.view_id != owner.view_id
    owner.close()
    assert other.is_object_alive(sibling.add_box())


@pytest.mark.parametrize("name", ["pick_info_response", "pick_config_response", "camera_pose_response"])
def test_response_handler_binding(lab, name):
    a, b = lab(auto_events=False), lab()
    sibling = lab(share=a.scene_id)
    inbox = []
    a.on(name, inbox.append)
    page, old = lab.page(a.view_id)
    other, peer = lab.page(sibling.view_id)
    send(other, peer, name, {'request_id':'peer'})
    send(page, old, name, {'request_id':'old'})
    eventually(lambda: any(d.get('request_id') == 'old' for _, d, *_ in list(a._client._event_queue.queue)))
    a.attach_scene(b.scene_id)
    send(page, receive(page, 'scene_snapshot'), name, {'request_id':'current'})
    eventually(lambda: any(d.get('request_id') == 'current' for _, d, *_ in list(a._client._event_queue.queue)))
    a.poll_events()
    assert [e['request_id'] for e in inbox] == ['current']
    assert a._client.wait_for_event(name, timeout=.2, filter_fn=lambda d: d['request_id'] == 'current')
    assert not a._client.wait_for_event(name, timeout=.1, filter_fn=lambda d: d['request_id'] == 'current')


@pytest.mark.parametrize('shared', [False, True])
@pytest.mark.parametrize('method', ['set_visible', 'set_color', 'is_object_alive',
                                    'update_text_2d', 'remove_text_2d'])
def test_overlay_scope(lab, shared, method):
    a = lab()
    b = lab(share=a.scene_id if shared else None)
    h = b.add_text_2d('owner')
    before = b.get_display_state()
    with pytest.raises(RuntimeError, match='ERR_INVALID_SCOPE'):
        if method.endswith('_2d'):
            a._send_command(method, {'handle': h, 'text': 'wrong'})
        else:
            args = {'set_visible': [False], 'set_color': ['red'], 'is_object_alive': []}
            getattr(a, method)(h, *args[method])
    assert b.get_display_state() == before


def test_overlay_same_view_and_rebound(lab):
    a, b = lab(), lab()
    observer = lab(view=a.view_id)
    h = a.add_text_2d('live')
    assert observer.is_object_alive(h)
    observer.set_visible(h, False)
    assert a.get_display_state()['overlays'][0]['data']['visible'] is False
    observer.remove(h)
    assert not a.is_object_alive(h)
    a.allow_external_attach()
    observer.attach_scene(b.scene_id)
    new = observer.add_text_2d('new')
    with pytest.raises(RuntimeError, match='ERR_VIEW_REBOUND'):
        a.set_visible(new, False)


@pytest.mark.parametrize('name', ['update_text_2d', 'remove_text_2d', 'set_visible',
                                  'is_object_alive', 'update_text_3d', 'remove_text_3d'])
def test_unbound_text_needs_explicit_scope(lab, name):
    v = lab()
    h = v.add_text_3d('test') if name.endswith('3d') else v.add_text_2d('test')
    before = v.get_display_state()
    with pytest.raises(RuntimeError, match='ERR_INVALID_SCOPE'):
        lab.cmd(name, {'handle': h, 'visible': False, 'text': 'wrong'})
    assert v.get_display_state() == before


@pytest.mark.parametrize('name', ['update_text_3d', 'remove_text_3d'])
def test_text_requires_text_object_and_scene(lab, name):
    a, b = lab(), lab()
    foreign = b.add_text_3d('other')
    root = a.add_node()
    a.add_box(parent=root)
    original = a.get_display_state(), b.get_display_state()
    for h, err in [(foreign, 'ERR_INVALID_SCOPE'), (root, 'ERR_INVALID_TYPE')]:
        with pytest.raises(RuntimeError, match=err):
            a._send_command(name, {'handle': h, 'text': 'wrong'})
        assert (a.get_display_state(), b.get_display_state()) == original
    b.update_text_3d(foreign, 'updated')
    b._send_command('remove_text_3d', {'handle': foreign})
    assert not b.is_object_alive(foreign)


def test_camera_fit_scene_scope(lab):
    a, b = lab(), lab()
    box = b.add_box()
    with pytest.raises(RuntimeError, match='ERR_INVALID_SCOPE'):
        a.reset_camera(mode='fit_object', fit_handle=box)
    lab(share=b.scene_id).reset_camera(mode='fit_object', fit_handle=box)


@pytest.mark.parametrize('name,fields', [
    ('set_alpha', {'alpha': .25}),
    ('set_object_metadata', {'name': 'wrong'}),
    ('get_transform', {}),
    ('set_geometry_scale', {'geometry_scale': [2, 3, 4]}),
    ('set_parent', {'parent': None}),
    ('set_transform', {'pose': {'pos': [1, 0, 0]}}),
    ('set_object_transforms', {'pose': {'pos': [1, 0, 0]}}),
    ('set_object_alphas', {'alpha': .25}),
    ('set_object_colors', {'rgba': [1, 0, 0, 1]}),
    ('set_object_visibilities', {'visible': False}),
])
def test_bound_handle_without_explicit_scene(lab, name, fields):
    a, b = lab(), lab()
    local, foreign = a.add_box(), b.add_box()
    before = a.get_display_state(), b.get_display_state()
    args = dict(handle=foreign, **fields)
    if name in ('set_object_transforms', 'set_object_alphas', 'set_object_colors',
                'set_object_visibilities'):
        args = {'items': [dict(handle=local, **fields), args]}
    with pytest.raises(RuntimeError, match='ERR_INVALID_SCOPE'):
        a._send_command(name, args)
    assert (a.get_display_state(), b.get_display_state()) == before
