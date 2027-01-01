"""Only local standalone hosts. Never launch an App or a system browser."""
import hashlib
import json
import math
import os
from pathlib import Path as P
import re
import socket
import subprocess as sp
import sys
import tempfile
import time
import psutil
from playwright.sync_api import sync_playwright

lang = sys.argv[1]
root, src = map(P, sys.argv[2:])
win = sys.platform == 'win32'
exe = '.exe' if win else ''
lib = root / ('venv/Lib/site-packages' if win else 'venv/lib/python3.11/site-packages')
sys.path.insert(0, str(lib))
import frameviz as fv
assert P(fv.__file__).is_relative_to(lib)
pkg = lib / 'frameviz'
sdk = root / 'relocated sdk'
py = root / ('venv/Scripts/python.exe' if win else 'venv/bin/python')
assets = src / 'packages/frameviz-web-viewer/dist/assets'
host = (pkg / '_binaries' if lang == 'py' else sdk / 'bin') / ('frameviz-server' + exe)
receipt = json.loads((pkg / '_binaries/build.json').read_text())
assert receipt['source_revision'] == os.environ['PRODUCT']
sha = lambda b: hashlib.sha256(b).hexdigest()
expected = receipt['runtimes'][0]['sha256']
assert sha(host.read_bytes()) == expected
print(lang, 'installed host', host, expected)
if win:
    sink = root / 'UrlSink.exe'
    csc = P(os.environ['WINDIR']) / 'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    if not sink.exists():
        sp.run([csc, '/nologo', '/target:winexe', '/out:' + str(sink),
                P(__file__).with_name('UrlSink.cs')], check=True)
else:
    sink = root / 'sink'
    sink.write_text('#!/bin/sh\nprintf "%s" "$1" > "$FV_RETURN"\n')
    sink.chmod(0o700)


def until(check, process, what, timeout=45):
    limit = time.monotonic() + timeout
    while time.monotonic() < limit:
        if process.poll() is not None:
            raise RuntimeError(f'{what}: process exited {process.returncode}')
        if check():
            return
        time.sleep(.1)
    raise TimeoutError(what)


def stop(process):
    if process and process.poll() is None:
        process.terminate()
        try:
            process.wait(5)
        except sp.TimeoutExpired:
            process.kill()
            process.wait(5)


def probe(browser, name, wd):
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        port = s.getsockname()[1]
    ret = wd / 'address'
    env = {k: v for k, v in os.environ.items() if not k.startswith(('FRAMEVIZ_', 'PLAYWRIGHT_'))}
    env.update(HOME=str(wd), FRAMEVIZ_HOME=str(wd), FRAMEVIZ_HOST_PATH=str(host),
               FRAMEVIZ_HOST='ws://127.0.0.1:' + str(port), NO_PROXY='*',
               FRAMEVIZ_DISCOVERY_PATH=str(wd / 'host.json'), FRAMEVIZ_TOOLS_BROWSER=str(sink),
               FV_RETURN=str(ret), BROWSER=str(sink), PYTHONDONTWRITEBYTECODE='1')
    os.environ.update({k: v for k, v in env.items() if k.startswith('FRAMEVIZ_')})
    if win:
        binary_dir = P(env['VCPKG_INSTALLATION_ROOT']) / 'installed/x64-windows/bin'
        env['PATH'] = str(binary_dir) + os.pathsep + env['PATH']
    sp.run([sink, 'ping'], env=env, cwd=wd, check=True)
    assert ret.read_text() == 'ping'
    ret.unlink()
    client = server = viz = context = None
    stderr = wd / 'client.err'
    try:
        server = sp.Popen([host, '--headless', '--ws-port', str(port), '--http-port', '0',
                           '--sharing', 'off'], cwd=wd, env=env, stdout=sp.DEVNULL, stderr=sp.DEVNULL)
        def connections(proc):
            return psutil.Process(proc.pid).net_connections(kind='tcp')
        until(lambda: (wd / 'host.json').is_file() and
              any(c.status == 'LISTEN' and c.laddr.port == port for c in connections(server)), server, 'host')
        assert P(psutil.Process(server.pid).exe()).samefile(host)
        if lang == 'py':
            f = root / 'example files/examples'
            path = f / 'python' if name == 'environment' else f / 'tools/python'
            cmd = [py, '-IBu', path / (name + '.py')]
        else:
            out = root / 'build' / ('core' if name == 'environment' else 'labs/bin')
            cmd = [(out / 'Release' if win else out) / (name + exe)]
        if name == 'environment':
            result = sp.run(cmd, env=env, cwd=wd, capture_output=True, timeout=35, check=True)
            assert b'ground' in result.stdout
            print('PASS', lang, name, server.pid)
            return
        static = name == 'urdf_pose'
        if static:
            cmd.append('--no-window')
        with stderr.open('wb') as err:
            client = sp.Popen(cmd, env=env, cwd=wd, stdin=sp.PIPE, stdout=sp.PIPE, stderr=err)
        def connected():
            # A Windows venv can run its interpreter through a launcher process.
            proc = psutil.Process(client.pid)
            for child in [proc, *proc.children(recursive=True)]:
                if any(c.raddr and c.raddr.port == port and c.status == 'ESTABLISHED'
                       for c in child.net_connections(kind='tcp')):
                    print('Connected client PID', child.pid, 'Host PID', server.pid)
                    return True
            return False
        until(connected, client, 'client')
        viz = fv.connect(url=env['FRAMEVIZ_HOST'], timeout=20)
        if static:
            until(lambda: any(o.get('name') == 'tool0' for o in viz.list_objects()), client, 'tool0')
            url = viz.get_viewer_url()
        else:
            until(lambda: ret.is_file() and ret.stat().st_size, client, 'URL relay')
            url = ret.read_text()
        assert re.match(r'^http://127[.]0[.]0[.]1:[0-9]+/', url)
        context = browser.new_context(viewport={'width': 1240, 'height': 850}, locale='zh-CN')
        page = context.new_page()
        errors, scripts = [], []
        context.on('page', lambda p: (errors.append('popup'), p.close()))
        page.on('dialog', lambda d: (errors.append('dialog'), d.dismiss()))
        page.on('pageerror', lambda e: errors.append(type(e).__name__))
        context.route('**/*', lambda r: r.continue_() if re.match(r'^http://127[.]0[.]0[.]1:\d+/', r.request.url) else r.abort())
        page.on('response', lambda r: scripts.append(r) if '/assets/main-' in r.url and r.url.endswith('.js') else None)
        flags = browser.new_browser_cdp_session().send('Browser.getBrowserCommandLine')['arguments']
        assert any(a in ('--headless', '--headless=new', '--headless=true', '--headless=old') for a in flags)
        print('CDP confirmed headless before navigation', browser.version)
        response = page.goto(url, wait_until='domcontentloaded', timeout=60000)
        assert response.ok, response.status
        if not static:
            assert response.body() == (pkg / 'tools/index.html').read_bytes()
            page.wait_for_function("document.querySelector('#status').dataset.state==='ready'")
        frame = page if static else page.locator('iframe').element_handle().content_frame()
        frame.wait_for_function("()=>{const c=window.__FRAMEVIZ_CORE__;return c&&c.objects.size>0&&!c.pendingLoads.size&&!c.failedModels.size&&c.sceneManager.renderer.info.render.frame>1}", timeout=60000)
        # The sync Playwright event loop must service the iframe's routed requests
        # before entering a blocking SDK wait.
        assert viz.wait_for_viewer(timeout=30)
        assert scripts and all(s.body() == (assets / s.url.split('/')[-1]).read_bytes() for s in scripts)
        def pos(label):
            obj = next(x for x in viz.list_objects() if x.get('name') == label)
            return viz.get_transform(obj['handle'], 'world')['position']
        if static:
            assert math.dist(pos('tool0'), [.3, .4, 0]) < .00001
            print('tool0', pos('tool0'))
            # Add synthetic, identical siblings through the installed SDK.
            parent = viz.add_node(name='fixture')
            a, b = [viz.add_box([.03]*3, pos=[i*.04,0,.02], name='cover', parent=parent) for i in (1,2)]
            viz.set_view_config(scene_tree='expanded')
            for width in (1240, 390):
                page.set_viewport_size({'width': width, 'height': 844})
                tree = frame.locator('[data-testid=inspect-tree]')
                search = tree.locator('input')
                search.fill('cover')
                for i, handle in enumerate([a, b], 1):
                    tree.get_by_role('button', name=f'cover {i}/2', exact=True).click()
                    assert tree.locator('[aria-current=true]').get_attribute('data-handle') == handle
                search.fill('cover 2/2')
                tree.locator('.fv-row').first.wait_for()
                frame.wait_for_function("document.querySelectorAll('.fv-row').length===1")
                assert tree.locator('.fv-row').get_attribute('data-handle') == b
                print('tree', width, a, b, sha(tree.screenshot()))
            client.stdin.write(b'\n')
            client.stdin.flush()
        else:
            print('ready before seek',page.inner_text('#sample'),flush=True)
            page.fill('#idx', '50')
            page.press('#idx', 'Enter')
            for i in (50, 51):
                if i == 51:
                    page.click('#next')
                page.wait_for_function("i=>document.querySelector('#sample').textContent.startsWith('#'+i+' /')", arg=i)
                x = i / 100
                assert math.dist(pos('球心'), [x, 0, 4*x*(1-x)]) < .00001
                assert page.inner_text('#time') == ('0.5000 s' if i == 50 else '0.5202 s')
                print('sample', i, pos('球心'), page.inner_text('#time'))
            page.click('#end')
        assert client.wait(20) == 0 and not errors, errors
        print('PASS', lang, name, 'client', client.pid, 'host', server.pid)
    except Exception:
        if stderr.exists():
            print(re.sub(r'(?:https?|wss?)://\S+', '[local]', stderr.read_text(errors='replace')[-500:]))
        raise
    finally:
        if viz:
            viz.close()
        if context:
            context.close()
        stop(client)
        stop(server)


assert not os.getenv('PWDEBUG') and not os.getenv('DEBUG')
failed = []
with sync_playwright() as pw:
    browser = pw.chromium.launch(headless=True, args=['--enable-automation', '--use-angle=swiftshader',
        '--enable-unsafe-swiftshader', '--disable-background-networking', '--disable-default-apps'])
    try:
        for case in ['environment', 'urdf_pose', 'timeline_points']:
            with tempfile.TemporaryDirectory(dir=root) as td:
                try:
                    probe(browser, case, P(td))
                except Exception as err:
                    import traceback
                    print(re.sub(r'(?:https?|wss?)://\S+', '[local]', traceback.format_exc()[-4200:]))
                    failed.append(case)
    finally:
        browser.close()
assert not failed, failed
