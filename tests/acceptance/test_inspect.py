"""Reproductions from the Inspect reviews. Only use a private source-built Host."""
import json
import os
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

        def page(view, session=''):
            url = info['ws_url'] + '?type=viewer&view_id=' + view
            if session:
                url += '&browser_session=' + session
            ws = stack.enter_context(connect(url, origin='http://localhost:8888'))
            ws.send(json.dumps(dict(type='auth', token=info['token'], camera_view_v2=True)))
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
    # SDK/native bridge test uses an in-process Rust harness for the actual window event.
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
