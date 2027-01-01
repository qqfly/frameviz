"""User-facing startup decisions and error boundaries, without a real desktop."""
import json
import os
from pathlib import Path
from unittest.mock import MagicMock

import pytest
import frameviz.viz as implementation
import frameviz.host as host
import frameviz._internal as internal
from frameviz.exceptions import ProtocolError, ConnectionError


@pytest.fixture
def context(monkeypatch,tmp_path):
    for key in ['FRAMEVIZ_HOST_PATH','FRAMEVIZ_TAURI_APP','FRAMEVIZ_BROWSER','FRAMEVIZ_HOST']:
        monkeypatch.delenv(key,raising=False)
    monkeypatch.setenv('FRAMEVIZ_DISCOVERY_PATH',str(tmp_path/'host.json'))
    monkeypatch.setattr(host._host_install, '_runtime_root', lambda: tmp_path / 'installed')
    monkeypatch.setattr(host,'_desktop_available',lambda:True)
    monkeypatch.setattr(host,'_is_port_open',lambda *a,**k:False)
    monkeypatch.setattr(implementation, '_BROWSER_SESSIONS', {})
    client=MagicMock()
    client.url='ws://127.0.0.1:9527'
    client._auth_token = 'temporary-test-token'
    client._active_session.return_value = (client.url, client._auth_token)
    def endpoint():
        from urllib.parse import urlsplit
        record = json.loads((tmp_path/'host.json').read_text())
        if record.get('ws_url') != client.url:
            raise RuntimeError("Viewer unavailable")
        return urlsplit(record['viewer_url']), 9527
    client._local_viewer_endpoint.side_effect = endpoint
    client.send_command.side_effect=lambda name,args: {'scene_id':'s'} if name=='create_scene' else {'view_id':'v','binding':{'scene_id':'s','view_id':'v','epoch':'test'}}
    monkeypatch.setattr(implementation,'FrameVizClient',lambda **kwargs:client)
    monkeypatch.setattr(implementation,'_wait_for_viewer',lambda *a,**k:True)
    monkeypatch.setattr(implementation,'_try_open_tauri_window',lambda *a,**k:False)
    monkeypatch.setattr(implementation,'_try_open_tauri',lambda *a,**k:False)
    monkeypatch.setattr(implementation,'_maybe_auto_start_ws',lambda *a,**k:pytest.fail('Legacy fallback unexpectedly called'))
    monkeypatch.setattr(host,'start_host',lambda *a,**k:'ws://127.0.0.1:9527')
    return client,tmp_path/'host.json'


def test_running_host_does_not_start_another(context,monkeypatch):
    client,_=context
    monkeypatch.setattr(host,'start_host',lambda *a,**k:pytest.fail('Started a second Host'))
    viz=implementation.open(window_mode=0)
    assert viz.scene_id=='s'


def test_incompatible_handshake_is_not_retried_or_replaced(context,monkeypatch):
    client,_=context
    client.connect.side_effect=ProtocolError('Upgrade the FrameViz runtime',code='ERR_PROTOCOL_VERSION')
    monkeypatch.setattr(host,'start_host',lambda *a,**k:pytest.fail('Incompatible Host replaced'))
    with pytest.raises(ProtocolError,match='Upgrade'):implementation.open(window_mode=0)
    assert client.connect.call_count==1


def test_auth_failure_does_not_start_a_runtime(context,monkeypatch):
    client,_=context
    client.connect.side_effect=ProtocolError('Authentication failed',code='AUTH_FAILED')
    monkeypatch.setattr(host,'start_host',lambda *a,**k:pytest.fail('Auth failure replaced Host'))
    with pytest.raises(ProtocolError,match='Authentication failed'):implementation.open(window_mode=0)


def test_viewer_address_is_read_after_cold_start(context,monkeypatch):
    client,discovery=context
    client.connect.side_effect=[ConnectionError('not running'),None]
    def start(*args,**kwargs):
        discovery.write_text(json.dumps({'viewer_url':'http://127.0.0.1:18182/','ws_url':client.url,'token':'temporary-test-token'}))
        return client.url
    monkeypatch.setattr(host,'start_host',start)
    opened=[]
    monkeypatch.setattr(implementation.webbrowser,'open',lambda url:opened.append(url) or True)
    implementation.open(window_mode=1)
    assert opened and opened[0].startswith('http://127.0.0.1:18182/')
    assert '#token=temporary-test-token' in opened[0]


@pytest.mark.parametrize('app_release', [None, '0.7.0'])
@pytest.mark.usefixtures("desktop_platform")
def test_omitted_mode_warns_and_opens_browser_without_matching_app(
    context, monkeypatch, tmp_path, app_release,
):
    client, discovery = context
    discovery.write_text(json.dumps({'viewer_url': 'http://127.0.0.1:18182/', 'ws_url': client.url}))
    app = tmp_path / 'frameviz'
    if app_release:
        app.touch(mode=0o755)
    monkeypatch.setattr(host._host_install, '_sdk_release', lambda: '0.7.1')
    monkeypatch.setattr(host._host_install, '_read_build_info', lambda _: {
        'role': 'desktop', 'release': app_release, 'protocol': '0.7.0',
    })
    monkeypatch.setattr(host._host_install, '_ASSET_MANIFEST', tmp_path / 'no-manifest.json')
    monkeypatch.setattr(host, '_get_repo_root', lambda: None)
    monkeypatch.setattr(host, '_get_tauri_app_candidates', lambda _: [])
    monkeypatch.setattr(host, '_get_tauri_exec_candidates', lambda _: [app])
    monkeypatch.setattr(host, '_get_appimage_candidates', lambda _: [])
    monkeypatch.setattr(host, '_bundled_runtime', lambda **_: None)
    monkeypatch.setattr(implementation, '_try_open_tauri_window', lambda *a, **k: pytest.fail('Native window attempted'))
    browser = MagicMock(return_value=True)
    monkeypatch.setattr(implementation.webbrowser, 'open', browser)
    with pytest.warns(RuntimeWarning, match='0.7.1.*browser.*install-host') as warnings:
        implementation.open()
    if app_release:
        assert f'App {app_release} differs' in str(warnings[0].message)
    browser.assert_called_once()


@pytest.mark.usefixtures("desktop_platform")
def test_automatic_native_skips_older_app_and_starts_matching_release(context, monkeypatch, tmp_path):
    client, _ = context
    older = tmp_path / 'old-frameviz'
    matching = tmp_path / 'new-frameviz'
    for app in (older, matching):
        app.touch(mode=0o755)
    monkeypatch.setattr(host._host_install, '_sdk_release', lambda: '0.7.1')
    monkeypatch.setattr(host._host_install, 'installed_runtimes', lambda _: iter(()))
    monkeypatch.setattr(host._host_install, '_read_build_info', lambda path: {
        'role': 'desktop', 'release': '0.7.0' if path == older else '0.7.1', 'protocol': '0.7.0',
    })
    monkeypatch.setattr(host, '_get_repo_root', lambda: None)
    monkeypatch.setattr(host, '_get_tauri_app_candidates', lambda _: [])
    monkeypatch.setattr(host, '_get_tauri_exec_candidates', lambda _: [older, matching])
    monkeypatch.setattr(host, '_get_appimage_candidates', lambda _: [])
    monkeypatch.setattr(host, '_bundled_runtime', lambda **_: None)
    client.connect.side_effect = [ConnectionError('not running'), None]
    start = MagicMock(return_value=client.url)
    monkeypatch.setattr(host, 'start_host', start)
    monkeypatch.setattr(implementation, '_wait_for_viewer', MagicMock(side_effect=[False, True]))
    native = MagicMock(return_value=True)
    monkeypatch.setattr(implementation, '_try_open_tauri_window', native)
    monkeypatch.setattr(implementation, '_open_browser_view', lambda *a: pytest.fail('Browser opened'))
    implementation.open()
    assert start.call_args.kwargs['runtime_path'] == matching
    native.assert_called_once()


@pytest.mark.parametrize('mode', [0, 1, 2])
def test_explicit_window_mode_skips_new_automatic_policy(context, monkeypatch, mode):
    monkeypatch.setattr(host, '_automatic_desktop_runtime', lambda: pytest.fail('Automatic policy used'))
    browser = MagicMock()
    native = MagicMock(return_value=True)
    monkeypatch.setattr(implementation, '_open_browser_view', browser)
    monkeypatch.setattr(implementation, '_try_open_tauri_window', native)
    monkeypatch.setattr(implementation, '_wait_for_viewer', MagicMock(side_effect=[False, True]))
    implementation.open(window_mode=mode)
    assert browser.call_count == (mode == 1)
    assert native.call_count == (mode == 2)


@pytest.mark.usefixtures("desktop_platform")
def test_automatic_browser_starts_next_to_incompatible_host(context, monkeypatch):
    client, discovery = context
    discovery.write_text(json.dumps({'pid': os.getpid(), 'port': 9527, 'version': '0.4.0'}))
    monkeypatch.setattr(host, '_automatic_desktop_runtime', lambda: (None, 'Desktop App is too old.'))
    monkeypatch.setattr(host, '_pid_is_running', lambda _: True)
    monkeypatch.setattr(host, '_is_port_open', lambda *a: True)
    start = MagicMock(return_value='ws://127.0.0.1:18181')
    monkeypatch.setattr(host, 'start_host', start)
    monkeypatch.setattr(implementation, '_open_browser_view', MagicMock())
    with pytest.warns(RuntimeWarning, match='Desktop App is too old'):
        implementation.open()
    assert start.call_args.kwargs['ws_url'] != client.url
    assert start.call_args.kwargs['prefer_browser']
    with pytest.raises(ProtocolError, match='Host protocol 0.4.0'):
        implementation.open(url=client.url, window_mode=1)
    start.assert_called_once()


def test_no_runtime_error_contains_platform_installation_guidance(monkeypatch,tmp_path):
    monkeypatch.setattr(host,'find_host_executable',lambda *a,**k:None)
    monkeypatch.setattr(host,'_maybe_auto_start_ws',lambda *a,**k:(False,'not installed',None))
    monkeypatch.setenv('FRAMEVIZ_DISCOVERY_PATH',str(tmp_path/'none.json'))
    monkeypatch.setattr(host.sys,'platform','linux')
    with pytest.raises(RuntimeError,match='apt install|INSTALLATION.md'):host.start_host(timeout=.1)


@pytest.mark.parametrize('missing_override', [False, True])
def test_windows_runtime_errors_explain_installed_app_path(monkeypatch, tmp_path, missing_override):
    monkeypatch.setattr(host.sys, 'platform', 'win32')
    monkeypatch.setattr(host, '_get_repo_root', lambda: None)
    monkeypatch.setattr(host, '_standalone_candidates', lambda _: [])
    monkeypatch.setenv('FRAMEVIZ_DISCOVERY_PATH', str(tmp_path / 'host.json'))
    for key in ('FRAMEVIZ_HOST_PATH', 'FRAMEVIZ_TAURI_APP', 'FRAMEVIZ_WS_SERVER_CMD'):
        monkeypatch.delenv(key, raising=False)
    if missing_override:
        monkeypatch.setenv('FRAMEVIZ_TAURI_APP', str(tmp_path / 'missing.exe'))
    with pytest.raises(RuntimeError) as error:
        host.start_host(timeout=.1)
    message = str(error.value)
    assert "$env:FRAMEVIZ_TAURI_APP" in message
    assert 'frameviz.exe' in message and 'win_amd64' in message
    if missing_override:
        assert 'missing.exe' in message


def test_source_and_installed_runtime_search_respects_explicit_host_path(tmp_path,monkeypatch):
    binary=tmp_path/'frameviz-server';binary.write_text('#!/bin/sh\nexit 0\n');binary.chmod(0o755)
    monkeypatch.setenv('FRAMEVIZ_HOST_PATH',str(binary))
    monkeypatch.setenv('FRAMEVIZ_TAURI_APP',str(tmp_path/'not-selected'))
    assert host.find_host_executable()==binary


def test_headless_default_protects_link_without_launching_a_window(context,monkeypatch,capsys):
    client,discovery=context
    discovery.write_text(json.dumps({'viewer_url':'http://127.0.0.1:18182/','ws_url':client.url,'token':'temporary-test-token'}))
    monkeypatch.setattr(host,'_desktop_available',lambda:False)
    monkeypatch.setattr(implementation.webbrowser,'open',lambda *a:pytest.fail('Desktop browser launched'))
    implementation.open()
    output = capsys.readouterr().out
    assert 'get_viewer_url' in output and 'temporary-test-token' not in output


def test_disabled_autostart_does_not_start_next_to_an_unknown_default_service(context,monkeypatch):
    monkeypatch.setenv('FRAMEVIZ_AUTO_START_WS','0')
    monkeypatch.setattr(host,'_is_port_open',lambda *a,**k:True)
    monkeypatch.setattr(host,'start_host',lambda *a,**k:pytest.fail('Auto-start was disabled'))
    with pytest.raises(RuntimeError,match='disabled'):implementation.open(window_mode=0)


@pytest.mark.parametrize('record',[{}, {'viewer_url':'http://127.0.0.1:18182/','ws_url':'ws://127.0.0.1:17171','token':'another-test-token'}])
def test_browser_never_guesses_a_viewer_for_an_unmatched_runtime(context,monkeypatch,record):
    _,discovery=context;discovery.write_text(json.dumps(record))
    monkeypatch.setattr(implementation.webbrowser,'open',lambda *a:pytest.fail('Unmatched Viewer opened'))
    with pytest.raises(RuntimeError,match='Viewer'):implementation.open(window_mode=1)


def test_failed_page_open_cleans_up_the_scene_and_view_it_created(context,monkeypatch):
    client,discovery=context
    discovery.write_text(json.dumps({'viewer_url':'http://127.0.0.1:18182/','ws_url':client.url,'token':'temporary-test-token'}))
    def failed(*a,**k):raise RuntimeError('Synthetic page opening failure')
    monkeypatch.setattr(implementation,'_open_browser',failed)
    with pytest.raises(RuntimeError,match='Synthetic'):implementation.open(window_mode=1)
    names=[call.args[0] for call in client.send_command.call_args_list]
    assert names == ['create_scene', 'create_view', 'destroy_view']
    assert client.send_command.call_args.args[1]['_target']['epoch'] == 'test'
    client.close.assert_called()


def test_runtime_exit_explains_the_actual_startup_error(tmp_path,monkeypatch):
    # This is a diagnostic-formatting unit check. An OS scheduler delaying a
    # fresh shell must not turn it into a test of a 200 ms process-start budget.
    # Real runtime process failures are covered by test_standalone_viewer.py.
    binary=tmp_path/'broken-runtime'
    binary.write_text('#!/bin/sh\necho "Synthetic runtime startup failure" >&2\nexit 7\n');binary.chmod(0o755)
    monkeypatch.setenv('FRAMEVIZ_HOST_PATH',str(binary))
    monkeypatch.setenv('FRAMEVIZ_DISCOVERY_PATH',str(tmp_path/'host.json'))
    logfile=tmp_path/'startup.log';logfile.write_text('Synthetic runtime startup failure\n')
    monkeypatch.setattr(host,'_started_host_log_path',logfile)
    exited=MagicMock();exited.poll.return_value=7
    monkeypatch.setattr(host,'_launch_executable',lambda *a,**k:exited)
    with pytest.raises(RuntimeError,match='Synthetic runtime startup failure'):host.start_host(timeout=.2)


def test_public_open_exposes_manual_callback_mode(context,monkeypatch):
    client,_=context
    options=[]
    def factory(**kwargs):
        options.append(kwargs)
        return client
    monkeypatch.setattr(implementation,'FrameVizClient',factory)
    implementation.open(window_mode=0,auto_events=False)
    assert options[0]['auto_events'] is False


def test_explicit_environment_endpoint_is_not_replaced_by_discovery(context, monkeypatch):
    _, discovery = context
    discovery.write_text(json.dumps({
        "ws_url": "ws://127.0.0.1:18355", "port": 18355, "pid": os.getpid(), "version": "0.7.0",
    }))
    monkeypatch.setattr(internal, "_resolve_discovery_port", lambda _: 18355)
    monkeypatch.setenv("FRAMEVIZ_HOST", "ws://127.0.0.1:9527")
    assert implementation._resolve_connection_url(None) == "ws://127.0.0.1:9527"


@pytest.mark.parametrize("desktop,ssh", [(False, False), (True, False), (True, True)])
@pytest.mark.parametrize("mode", [None, 0, 1, 2, *list(__import__("frameviz").WindowMode)],
                         ids=["auto","0","1","2","manual","browser","prefer"])
@pytest.mark.parametrize("arm_linux", [False, True])
def test_remote_window_policy(context, monkeypatch, capsys, desktop, ssh, mode, arm_linux):
    monkeypatch.setattr(host._host_install, "linux_arm64", lambda: arm_linux)
    if ssh:
        monkeypatch.setenv("SSH_CONNECTION", "local fixture")
        monkeypatch.setenv("DISPLAY", "test:0")
    monkeypatch.setattr(host, "_desktop_available", lambda: desktop)
    mismatch = MagicMock(return_value=(None, "Desktop release mismatch"))
    monkeypatch.setattr(host, "_automatic_desktop_runtime", mismatch)
    browser, native = MagicMock(), MagicMock(return_value=True)
    monkeypatch.setattr(implementation, "_open_browser_view", browser)
    monkeypatch.setattr(implementation, "_try_open_tauri_window", native)
    monkeypatch.setattr(implementation, "_wait_for_viewer", MagicMock(side_effect=[False,True]))
    implementation.open(window_mode=mode)
    assert mismatch.call_count == int(desktop and mode is None and not arm_linux)
    assert browser.call_count == int(desktop and mode in (None,1))
    assert native.call_count == int(desktop and mode == 2)
    output = capsys.readouterr()
    assert "temporary-test-token" not in output.out + output.err


@pytest.mark.parametrize("mode,desktop,standalone", [
    (None, True, False), (2, True, False), (1, True, True), (0, True, True),
    (None, False, True), (2, False, True), (1, False, True), (0, False, True),
])
def test_windows_cold_routing(context, monkeypatch, mode, desktop, standalone):
    client, _ = context
    monkeypatch.setattr(host.sys, 'platform', 'win32')
    monkeypatch.setattr(host, '_desktop_available', lambda: desktop)
    client.connect.side_effect = [ConnectionError("cold"), None]
    launch = MagicMock(return_value=client.url)
    browser, native = MagicMock(), MagicMock(return_value=True)
    monkeypatch.setattr(host, 'start_host', launch)
    monkeypatch.setattr(implementation, '_open_browser_view', browser)
    monkeypatch.setattr(implementation, '_try_open_tauri_window', native)
    monkeypatch.setattr(implementation, '_wait_for_viewer', MagicMock(side_effect=[False, True]))
    implementation.open(window_mode=mode)
    assert launch.call_count == 1 and launch.call_args.kwargs['prefer_browser'] is standalone
    assert browser.call_count == int(desktop and mode == 1)
    assert native.call_count == int(desktop and mode in (None, 2))


@pytest.mark.parametrize("version", ["0.5.0", "0.7.0"])
def test_windows_live_peer_selection(context, monkeypatch, version):
    client, path = context
    monkeypatch.setattr(host.sys, "platform", "win32")
    monkeypatch.setattr(host, "_is_port_open", lambda *a: True)
    monkeypatch.setattr(internal, "_is_port_open", lambda *a: True)
    monkeypatch.setattr(host, "start_host", lambda **kw: pytest.fail("duplicate Host"))
    path.write_text(json.dumps(dict(pid=os.getpid(), port=18460, version=version)))
    if version == "0.5.0":
        with pytest.raises(ProtocolError):
            implementation.open()
    else:
        implementation.open()
        client.connect.assert_called_once()
