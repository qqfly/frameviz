"""Synthetic PE and window-station controls. The installed desktop is checked separately."""
import hashlib
import importlib
import json
import os
from pathlib import Path
import socket
import struct
import sys
import threading
import time
from unittest.mock import Mock

import pytest
from frameviz import host
from wheel.wheelfile import WheelFile

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/release'))
import build_runtime_wheel as assembler
import runtime_metadata


@pytest.fixture
def windows(tmp_path, monkeypatch):
    for k in list(os.environ):
        if k.startswith(('FRAMEVIZ_', 'SSH_')):
            monkeypatch.delenv(k)
    monkeypatch.setenv('FRAMEVIZ_DISCOVERY_PATH', str(tmp_path / 'state.json'))
    monkeypatch.setattr(host.sys, 'platform', 'win32')
    monkeypatch.setattr(host, '_windows_interactive', lambda: True)
    monkeypatch.setattr(host, '_RUNTIME_DIRECTORY', tmp_path)
    monkeypatch.setattr(host._host_install, '_sdk_release', lambda: '0.7.0')
    monkeypatch.setattr(host._host_install, 'installed_runtimes', lambda role: iter(()))
    monkeypatch.setattr(host, '_get_repo_root', lambda: None)
    monkeypatch.setattr(host, '_get_tauri_exec_candidates', lambda _: [])
    roles = []
    for name, role in [('frameviz.exe','desktop'),('frameviz-server.exe','standalone')]:
        path = tmp_path / name
        path.write_bytes(name.encode())
        path.chmod(0o755)
        roles.append(dict(role=role, protocol=host.PROTOCOL_VERSION, release='0.7.0',
                          sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
    (tmp_path/'build.json').write_text(json.dumps(dict(platform='win_amd64', sdk_release='0.7.0',
                                                      sdk_protocol=host.PROTOCOL_VERSION, runtimes=roles)))
    monkeypatch.setattr(host._host_install, '_read_build_info',
                        lambda p: dict(roles[int(p.name == 'frameviz-server.exe')]))
    return tmp_path


@pytest.mark.parametrize('key',['SSH_CLIENT','SSH_TTY','SSH_CONNECTION'])
def test_ssh_is_noninteractive(monkeypatch, key):
    monkeypatch.setenv(key, 'fixture')
    assert not host._windows_interactive()


@pytest.mark.parametrize('case',['desktop','browser','failed','wrong_hash','missing','version','wrong_role'])
def test_cold_start(windows, case, monkeypatch):
    native, server = windows/'frameviz.exe', windows/'frameviz-server.exe'
    if case=='wrong_hash':
        native.write_bytes(b'different')
    if case=='missing':
        native.unlink()
    if case in ('wrong_role','version'):
        original = host._host_install._read_build_info
        def probe(p):
            r=original(p)
            if p==native:
                if case=='version':r['release']='0.6.0'
                else:r['role']='standalone'
            return r
        monkeypatch.setattr(host._host_install, '_read_build_info', probe)
    calls=[]
    def start(path,*args,**kw):
        calls.append(path)
        if path==native and case=='failed':
            raise host._LaunchFailed("WebView2 missing")
        return 'started'
    monkeypatch.setattr(host,'_start_binary',start)
    if case in ('desktop','browser'):
        host.start_host(prefer_browser=case=='browser')
    else:
        with pytest.warns(RuntimeWarning,match='standalone'):
            host.start_host()
    assert calls==([native] if case=='desktop' else [native,server] if case=='failed' else [server])


def test_explicit_server_never_native(windows,monkeypatch):
    monkeypatch.setenv('FRAMEVIZ_HOST_PATH', str(windows/'frameviz-server.exe'))
    assert host.find_host_executable(native_only=True) is None
    assert host.find_host_executable().name=='frameviz-server.exe'


def test_cold_webview_delay_and_close(monkeypatch):
    viz=importlib.import_module('frameviz.viz')
    monkeypatch.setattr(sys,'platform','win32')
    client=Mock(url='ws://127.0.0.1:9527')
    client._active_session.return_value=(client.url,'test')
    with socket.socket() as server:
        server.bind(('127.0.0.1',0))
        server.listen(1)
        port=server.getsockname()[1]
        def serve():
            for _ in range(2):
                conn,_=server.accept()
                with conn:
                    conn.recv(1024)
                    time.sleep(2.6)
                    conn.sendall(b'{"ok":true}\n')
        worker=threading.Thread(target=serve,daemon=True)
        worker.start()
        assert viz._native_request(client,port,dict(action="open_view"))
        assert not viz._native_request(client,port,dict(action="close_view"))
        worker.join(4)
        assert not worker.is_alive()


@pytest.mark.parametrize('bad',[None,'machine','dll','wrong_role','version','protocol','loader','name'])
def test_pe_wheel(tmp_path,monkeypatch,bad):
    head=bytearray(90)
    head[:2]=b'MZ'
    struct.pack_into('<I',head,60,64)
    head[64:70]=b'PE\0\0\x64\x86'
    head[86]=2
    head[88:90]=b'\x0b\x02'
    server=tmp_path/'frameviz-server.exe'
    server.write_bytes(head)
    app=tmp_path/('other.exe' if bad=='name' else 'frameviz.exe')
    if bad=='machine':head[68]=0
    if bad=='dll':head[87]=32
    if bad=='loader':head+=b'WebView2Loader.dll\0'
    app.write_bytes(head)
    notices=tmp_path/'notices'
    notices.mkdir()
    for n in ['LICENSE','NOTICE','runtime-dependencies.json']:(notices/n).write_text('{}')
    def run(args,**kw):
        role='desktop' if args[0]==app and bad!='wrong_role' else 'standalone'
        return Mock(stdout=json.dumps(dict(role=role,release='0.6.0' if bad=='version' else '0.7.0',
                                           protocol='0.5.0' if bad=='protocol' else '0.6.0')))
    monkeypatch.setattr(runtime_metadata.subprocess,'run',run)
    sdk=tmp_path/'frameviz-0.7.0-py3-none-any.whl'
    with WheelFile(sdk,'w') as w:
        w.writestr('frameviz-0.7.0.dist-info/METADATA','Metadata-Version: 2.1\nName: frameviz\nVersion: 0.7.0\n')
        w.writestr('frameviz-0.7.0.dist-info/WHEEL','Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n')
        w.writestr('frameviz/client.py','PROTOCOL_VERSION = "0.6.0"\n')
        package = Path(__file__).resolve().parents[2] / 'packages/frameviz-py'
        for resource in [package/'frameviz/py.typed', *(package/'frameviz/tools').glob('*.py'),
                         package/'frameviz/tools/index.html']:
            w.writestr(resource.relative_to(package).as_posix(), resource.read_bytes())
    def build():
        return assembler.build_wheel(sdk,tmp_path/'out',*assembler.windows_runtime(app,server,notices,'a'*40),'a'*40)
    if bad:
        with pytest.raises(ValueError):build()
        assert not (tmp_path/'out').exists()
    else:
        with WheelFile(build()) as wheel:
            assert wheel.filename.endswith('py3-none-win_amd64.whl')
            for name in wheel.namelist():wheel.read(name)
