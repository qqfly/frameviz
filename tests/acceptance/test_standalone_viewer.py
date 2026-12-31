"""The shipped standalone binary serves its own Viewer, without a desktop."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import time
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit
from urllib.request import urlopen

import pytest
from frameviz.client import FrameVizClient
from frameviz.viz import Viz

ROOT = Path(__file__).resolve().parents[2]
BINARY = ROOT / 'packages/frameviz-server/target/debug/frameviz-server'
if os.name == 'nt':
    BINARY = Path(os.environ.get('FRAMEVIZ_TEST_STANDALONE', BINARY.with_suffix('.exe')))


def free_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


@contextmanager
def standalone_runtime(tmp_path):
    port = free_port()
    env = {k: v for k, v in os.environ.items() if not k.startswith('FRAMEVIZ_')}
    env.pop('DISPLAY', None)
    env.pop('WAYLAND_DISPLAY', None)
    discovery = tmp_path / 'state/host.json'
    env.update(HOME=str(tmp_path), FRAMEVIZ_HOME=str(tmp_path / 'state'),
               FRAMEVIZ_LOG_DIR=str(tmp_path / 'logs'))
    log_path = tmp_path / 'standalone.log'
    with log_path.open('w') as log:
        process = subprocess.Popen([str(BINARY), str(port)], cwd=tmp_path,
                                   env=env, stdout=log, stderr=log)
        try:
            deadline = time.monotonic() + 8
            while time.monotonic() < deadline:
                assert process.poll() is None, log_path.read_text()
                if discovery.exists():
                    try:
                        info = json.loads(discovery.read_text())
                        if info.get('http_port'):
                            break
                    except json.JSONDecodeError:
                        pass
                time.sleep(.025)
            else:
                pytest.fail('Standalone discovery has no HTTP Viewer endpoint')
            yield info, process, log_path, discovery
        finally:
            if process.poll() is None:
                if os.name == 'nt':
                    # Teardown only. A separate console test exercises CTRL_C_EVENT.
                    process.terminate()
                else:
                    process.send_signal(signal.SIGINT)
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)


@pytest.fixture
def standalone(tmp_path):
    with standalone_runtime(tmp_path) as runtime:
        yield runtime


def test_embedded_viewer_and_authenticated_url_without_source_or_display(standalone):
    info, _, log, discovery = standalone
    assert info['host'] == '127.0.0.1'
    assert info['http_port'] != info['port']
    assert info['version'] == '0.7.0'
    assert not (discovery.stat().st_mode & 0o077)
    with urlopen(info['viewer_url'], timeout=3) as response:
        html = response.read().decode()
        assert 'FrameViz' in html and '<script' in html
    assert info["token"] not in log.read_text() and "#token=" not in log.read_text()
    assert urlsplit(info['viewer_url']).fragment == ''


def test_http_cannot_serve_discovery_or_local_paths(standalone):
    info, *_ = standalone
    for path in ['host.json', '.local/share/qqfly/frameviz/host.json', '../state/host.json', '%2e%2e/state/host.json']:
        with pytest.raises(HTTPError) as error:
            urlopen(info['viewer_url'] + path, timeout=3)
        assert error.value.code == 404


def test_viewer_url_uses_the_authenticated_host(standalone, monkeypatch):
    info, *_ = standalone
    client = FrameVizClient(info['ws_url'], token=info['token'])
    client.connect()
    try:
        view = client.send_command('create_view', {})
        viz = Viz(client, view['scene_id'], view['view_id'], owns_view=False)
        monkeypatch.setenv('FRAMEVIZ_AUTH_TOKEN', 'token-for-a-different-host')
        url = urlsplit(viz.get_viewer_url())
        assert url.netloc == urlsplit(info['viewer_url']).netloc
        assert parse_qs(url.query) == {'view_id': [viz.view_id], 'ws_port': [str(info['port'])]}
        assert parse_qs(url.fragment) == {'token': [info['token']]}
    finally:
        client.close()


def test_occupancy_update_can_clear_and_refill_the_same_handle(standalone):
    import numpy as np
    from playwright.sync_api import sync_playwright

    info, *_ = standalone
    client = FrameVizClient(info['ws_url'], token=info['token'])
    client.connect()
    try:
        view = client.send_command('create_view', {})
        viz = Viz(client, view['scene_id'], view['view_id'], owns_view=False)
        colors = np.array([[0.2, 0.6, 0.1]])
        scales = np.array([[0.1, 0.1, 0.1]])
        handle = viz.add_instances('box', [[0, 0, 0]], colors=colors, scales=scales, name='occupancy')
        count_is = """([handle, count]) =>
            window.__FRAMEVIZ_CORE__?.objects.get(handle)?.count === count"""
        with sync_playwright() as playwright:
            options = {'args': ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader']}
            if chrome := os.environ.get('FRAMEVIZ_TEST_CHROME'):
                options['executable_path'] = chrome
            with playwright.chromium.launch(**options) as browser:
                page = browser.new_page()
                page.goto(viz.get_viewer_url())
                page.wait_for_function(count_is, arg=[handle, 1])
                empty = np.empty((0, 3))
                viz.update_instances(handle, positions=empty, colors=empty, scales=empty)
                page.wait_for_function(count_is, arg=[handle, 0], timeout=3000)
                assert viz.is_object_alive(handle)
                page.reload()
                page.wait_for_function(count_is, arg=[handle, 0])
                viz.update_instances(handle, positions=[[3, 0, 0]], colors=colors, scales=scales)
                page.wait_for_function(count_is, arg=[handle, 1])
                assert page.evaluate(
                    '(h) => window.__FRAMEVIZ_CORE__.objects.get(h).instanceMatrix.array[12]', handle
                ) == 3
                viz.remove(handle)
                page.wait_for_function('(h) => !window.__FRAMEVIZ_CORE__.objects.has(h)', arg=handle)
                assert client.send_command('get_resource_counts', {})['buffers'] == 0
    finally:
        client.close()


def test_real_browser_mouse_picking_dragging_and_authentication(standalone):
    from playwright.sync_api import sync_playwright
    info, *_ = standalone
    client = FrameVizClient(info['ws_url'], token=info['token'])
    client.connect()
    try:
        created = client.send_command('create_view', {})
        viz = Viz(client, created['scene_id'], created['view_id'], owns_view=False)
        handle = viz.add_box()
        url = info['viewer_url'] + f"?view_id={viz.view_id}&ws_port={info['port']}"
        with sync_playwright() as pw:
            options = {'headless': True, 'args': ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader']}
            if os.environ.get('FRAMEVIZ_TEST_CHROME'):
                options['executable_path'] = os.environ['FRAMEVIZ_TEST_CHROME']
            browser = pw.chromium.launch(**options)
            try:
                page = browser.new_page(viewport={'width':1000,'height':720})
                errors = []
                page.on('pageerror', lambda error: errors.append(str(error)))
                page.goto(url + '#token=incorrect')
                page.wait_for_function('window.__FRAMEVIZ_CORE__')
                # A rejected viewer must receive no scene data.
                page.wait_for_timeout(200)
                assert page.evaluate('window.__FRAMEVIZ_CORE__.getObjectCount()') == 0
                page.close()
                page = browser.new_page(viewport={'width':1000,'height':720})
                page.on('pageerror', lambda error: errors.append(str(error)))
                page.goto(url + '#token=' + info['token'])
                page.wait_for_function('(h)=>window.__FRAMEVIZ_CORE__?.objects.has(h)', arg=handle)
                # Keep this startup/interaction test away from OrbitControls'
                # polar singularity; retain the same numerical tolerance.
                viz.set_camera_view(eye=(0,-8,6),target=(0,0,0),up=(0,0,1))
                viz.set_pick_config(enabled=True, mode='object', button=0, ctrl_modifier=False)
                camera = viz.get_camera_pose()
                assert all(abs(actual-expected)<1e-5 for actual,expected in zip(camera['eye'],[0,-8,6])), camera
                assert viz.get_pick_config()['enabled']
                # A command response does not imply the browser has rendered a
                # frame. Wait on actual animation frames, not a longer sleep.
                page.evaluate('()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))')
                center = page.evaluate('''(h)=>{const c=window.__FRAMEVIZ_CORE__,m=c.getSceneManager(),
                  r=m.renderer.domElement.getBoundingClientRect(),o=c.objects.get(h),
                  p=o.getWorldPosition(o.position.clone()).project(m.camera);
                  return {x:r.x+(p.x+1)*r.width/2,y:r.y+(1-p.y)*r.height/2};}''',handle)
                page.mouse.click(center['x'],center['y'])
                picked = client.wait_for_event('picked', timeout=3, filter_fn=lambda data:data.get('handle')==handle)
                assert picked and picked['handle'] == handle
                viz.attach_gizmo(handle, mask=1)
                page.wait_for_function('window.__FRAMEVIZ_CORE__.gizmoManager.controls')
                page.evaluate('()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))')
                picker = page.evaluate('''()=>{const c=window.__FRAMEVIZ_CORE__,controls=c.gizmoManager.controls;
                  const rect=c.getSceneManager().renderer.domElement.getBoundingClientRect(),camera=c.getSceneManager().camera;
                  const points=[];controls._gizmo.picker.traverse(o=>{if(o.name==='TR_X'&&o.geometry){o.geometry.computeBoundingBox();
                  const v=o.geometry.boundingBox.getCenter(o.position.clone()).applyMatrix4(o.matrixWorld).project(camera);
                  points.push({x:rect.x+(v.x+1)*rect.width/2,y:rect.y+(1-v.y)*rect.height/2});}});
                  return points.sort((a,b)=>b.x-a.x)[0];}''')
                assert picker
                page.mouse.move(picker['x'],picker['y'])
                page.mouse.down()
                page.mouse.move(picker['x']+60,picker['y'],steps=12)
                page.mouse.up()
                page.wait_for_function('(h)=>window.__FRAMEVIZ_CORE__.objects.get(h).position.x>.1', arg=handle)
                pose = viz.get_transform(handle)
                assert pose['pos'][0] > .1 and abs(pose['pos'][1]) < 1e-5
                assert not errors
            finally:
                browser.close()
    finally:
        client.close()


@pytest.mark.parametrize('arguments', [['--http-port'], ['--http-port','invalid'], ['--ws-port','0'], ['--unknown']])
def test_invalid_cli_fails_without_creating_discovery(tmp_path, arguments):
    state = tmp_path / 'state'
    env = dict(os.environ, HOME=str(tmp_path), FRAMEVIZ_HOME=str(state),
               FRAMEVIZ_DISCOVERY_PATH=str(state/'host.json'), FRAMEVIZ_LOG_DIR=str(tmp_path/'logs'))
    result = subprocess.run([str(BINARY), *arguments], env=env, cwd=tmp_path,
                            capture_output=True, text=True, timeout=5)
    assert result.returncode != 0 and result.stderr
    assert not (state/'host.json').exists()


def test_explicit_http_port_conflict_fails_without_discovery(tmp_path):
    with socket.socket() as occupied:
        occupied.bind(('127.0.0.1',0))
        occupied.listen()
        state = tmp_path / 'state'
        env = dict(os.environ, HOME=str(tmp_path), FRAMEVIZ_HOME=str(state),
                   FRAMEVIZ_DISCOVERY_PATH=str(state/'host.json'), FRAMEVIZ_LOG_DIR=str(tmp_path/'logs'))
        result = subprocess.run([str(BINARY),'--ws-port',str(free_port()),'--http-port',str(occupied.getsockname()[1])],
                                env=env,cwd=tmp_path,capture_output=True,text=True,timeout=5)
        assert result.returncode != 0
        assert not (state/'host.json').exists()


def test_websocket_port_conflict_does_not_advertise_a_viewer(tmp_path):
    with socket.socket() as occupied:
        occupied.bind(('127.0.0.1',0))
        occupied.listen()
        discovery = tmp_path / 'host.json'
        env = dict(os.environ, HOME=str(tmp_path), FRAMEVIZ_DISCOVERY_PATH=str(discovery),
                   FRAMEVIZ_LOG_DIR=str(tmp_path/'logs'))
        result = subprocess.run([str(BINARY),str(occupied.getsockname()[1])],
                                env=env,cwd=tmp_path,capture_output=True,text=True,timeout=5)
        assert result.returncode != 0
        assert 'Viewer URL:' not in result.stdout
        assert not discovery.exists()


def test_graceful_shutdown_removes_discovery(standalone):
    _, process, _, discovery = standalone
    process.send_signal(signal.SIGINT)
    assert process.wait(timeout=5) == 0
    assert not discovery.exists()


def check_keyboard_shortcuts(info):
    from playwright.sync_api import sync_playwright

    client = FrameVizClient(info['ws_url'], token=info['token'])
    client.connect()
    try:
        def create_view():
            created = client.send_command('create_view', {})
            return Viz(client, created['scene_id'], created['view_id'], owns_view=False)

        disabled, other = create_view(), create_view()
        widget = disabled.add_widget('number', 'Offset', 0, minimum=-1, maximum=1)
        disabled.enable_keyboard_shortcuts(False)

        with sync_playwright() as pw:
            options = {'headless': True, 'args': ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader']}
            if os.environ.get('FRAMEVIZ_TEST_CHROME'):
                options['executable_path'] = os.environ['FRAMEVIZ_TEST_CHROME']
            with pw.chromium.launch(**options) as browser:
                def open_view(viz):
                    page = browser.new_page()
                    page.goto(info['viewer_url'] + f"?view_id={viz.view_id}&ws_port={info['port']}#token={info['token']}")
                    page.wait_for_function("document.documentElement.dataset.sceneReady === 'true'")
                    return page

                first, second = open_view(disabled), open_view(other)
                for page in (first, second):
                    assert page.locator('#info, #objects, #shortcuts-hint').count() == 0
                def wait_enabled(enabled):
                    first.wait_for_function("flag => window.__FRAMEVIZ_CORE__.areKeyboardShortcutsEnabled() === flag", arg=enabled)
                panel = first.locator('#shortcuts')
                wait_enabled(False)
                first.keyboard.press('h')
                first.keyboard.press('w')
                for key in ('h', 'w'):
                    assert client.wait_for_event(
                        'key_down', timeout=3,
                        filter_fn=lambda data: data['view_id'] == disabled.view_id and data['key'] == key,
                    )
                assert not panel.is_visible()
                assert first.evaluate("window.__FRAMEVIZ_CORE__.renderModeManager.getCurrentMode()") == 'solid'
                assert first.locator('#render-mode').inner_text() in ('Display mode · Solid', '显示模式 · 实体')

                second.keyboard.press('h')
                assert second.locator('#shortcuts').is_visible()
                second.keyboard.press('w')
                second.wait_for_function("""()=>window.__FRAMEVIZ_CORE__.renderModeManager.getCurrentMode()==='wireframe' &&
                    ['Display mode · Wireframe','显示模式 · 线框'].includes(document.querySelector('#render-mode').textContent)""", timeout=5000)

                assert second.locator('#render-mode').inner_text() in ('Display mode · Wireframe', '显示模式 · 线框')
                value = first.locator('input[type=number]')
                value.fill('0.25')
                value.press('Enter')
                assert client.wait_for_event('widget_changed', timeout=3)
                assert disabled.get_widget_value(widget) == .25

                disabled.enable_keyboard_shortcuts(True)
                wait_enabled(True)
                first.keyboard.press('h')
                panel.wait_for(state='visible')
                disabled.enable_keyboard_shortcuts(False)
                wait_enabled(False)
                assert not panel.is_visible()

                first.reload()
                first.wait_for_function("document.documentElement.dataset.sceneReady === 'true'")
                wait_enabled(False)
                assert first.locator('#info, #objects, #shortcuts-hint').count() == 0
                first.keyboard.press('h')
                assert not panel.is_visible()
                assert second.locator('#shortcuts').is_visible()

                disabled.enable_keyboard_shortcuts(True)
                wait_enabled(True)
                first.reload()
                first.wait_for_function("document.documentElement.dataset.sceneReady === 'true'")
                first.keyboard.press('h')
                panel.wait_for(state='visible')
                # Direct Core consumers use the same gate as the default Viewer.
                first.evaluate('window.__FRAMEVIZ_CORE__.setKeyboardShortcutsEnabled(false)')
                assert not panel.is_visible()
                first.keyboard.press('h')
                assert not panel.is_visible()
    finally:
        client.close()


def test_keyboard_shortcuts_follow_view_setting(standalone):
    check_keyboard_shortcuts(standalone[0])
