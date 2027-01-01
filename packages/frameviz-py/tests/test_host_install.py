"""Installation must preserve the version, source and offline startup boundaries."""

import io
import json
from random import Random
import sys
import tarfile
from hashlib import sha256
from http.client import HTTPResponse
from urllib.error import URLError

import pytest

import frameviz as fv
from frameviz import host


@pytest.mark.usefixtures("desktop_platform")
def test_bundled_standalone_fallback_preserves_native_preference(tmp_path, monkeypatch):
    from frameviz import _host_install as installer

    monkeypatch.setenv('FRAMEVIZ_HOME', str(tmp_path / 'state'))
    monkeypatch.setattr(host, '_RUNTIME_DIRECTORY', tmp_path)
    monkeypatch.setattr(host, '_desktop_available', lambda: True)
    monkeypatch.setattr(host, '_get_repo_root', lambda: None)
    monkeypatch.setattr(host, '_get_tauri_app_candidates', lambda _: [])
    monkeypatch.setattr(host, '_get_tauri_exec_candidates', lambda _: [])
    monkeypatch.setattr(host, '_get_appimage_candidates', lambda _: [])
    monkeypatch.setattr(host, '_standalone_candidates', lambda _: [])
    monkeypatch.setattr(installer, '_sdk_release', lambda: '0.7.1')
    binary = tmp_path / 'frameviz-server'
    binary.write_text('#!/bin/sh\necho \'{"role":"standalone","release":"0.7.1","protocol":"0.7.0"}\'\n')
    binary.chmod(0o755)
    if sys.platform == 'linux':
        # This is a simulated x86-64 wheel. Never execute a fixture as a native binary.
        import struct
        header = bytearray(64)
        header[:7] = b'\x7fELF\x02\x01\x01'
        struct.pack_into('<HHI', header, 16, 3, 62, 1)
        struct.pack_into('<H', header, 52, 64)
        binary.write_bytes(header)
        probe = installer._read_build_info
        monkeypatch.setattr(installer, '_read_build_info', lambda p:
            dict(role='standalone', release='0.7.1', protocol='0.7.0') if p == binary else probe(p))
    assert host.find_host_executable() == binary
    assert host.find_host_executable(native_only=True) is None
    assert host.find_host_executable(prefer_browser=True) == binary

    desktop = tmp_path / 'frameviz'
    desktop.write_text('#!/bin/sh\necho \'{"role":"desktop","release":"0.7.1","protocol":"0.7.0"}\'\n')
    desktop.chmod(0o755)
    monkeypatch.setattr(host, '_get_tauri_exec_candidates', lambda _: [desktop])
    assert host.find_host_executable() == desktop
    assert host.find_host_executable(prefer_browser=True) == binary


def test_bundled_host_is_shared_at_the_versioned_discovery_path(tmp_path, monkeypatch):
    from frameviz import _host_install as installer

    state = tmp_path / 'user state'
    monkeypatch.setenv('FRAMEVIZ_DISCOVERY_PATH', str(state / 'custom-host.json'))
    monkeypatch.setattr(installer, '_sdk_release', lambda: '0.7.1')
    monkeypatch.setattr(installer, '_ASSET_MANIFEST', tmp_path / 'absent.json')
    binary = tmp_path / 'frameviz-server'
    binary.write_bytes(b'candidate runtime')
    binary.chmod(0o755)
    receipt = binary.with_name('build.json')
    receipt.write_text(json.dumps({
        'sdk_release': '0.7.1',
        'runtimes': [{'role': 'standalone', 'sha256': sha256(binary.read_bytes()).hexdigest()}],
    }))

    shared = installer.share_bundled_standalone(binary)
    assert shared == state / 'runtimes' / '0.7.1' / 'frameviz-server'
    assert list(installer.installed_runtimes('standalone')) == [(shared, 'shared standalone runtime')]
    assert installer.share_bundled_standalone(binary) == shared
    shared.unlink()
    binary.write_bytes(b'corrupt copy')
    with pytest.raises(RuntimeError, match='SHA-256'):
        installer.share_bundled_standalone(binary)
    assert not shared.exists()


@pytest.mark.parametrize('command', ['runtime-info', 'install-host'])
def test_explicit_host_rejects_incompatible_build_info(command, tmp_path, monkeypatch, capsys):
    from frameviz.__main__ import main

    binary = tmp_path / 'frameviz'
    binary.write_text("""#!/bin/sh
if [ "$1" = "--build-info" ]; then
    echo '{"role":"desktop","release":"0.7.0","protocol":"0.4.0"}'
else
    echo 'FrameViz Host v0.7.0'
fi
""")
    binary.chmod(0o755)
    monkeypatch.setenv('FRAMEVIZ_HOST_PATH', str(binary))
    monkeypatch.setattr(sys, 'argv', ['frameviz', command])
    with pytest.raises(SystemExit) as failed:
        main()
    assert failed.value.code == 1
    output = capsys.readouterr()
    assert not output.out
    assert str(binary) in output.err and 'Host protocol 0.4.0' in output.err


def test_runtime_info_reports_legacy_release_and_unknown_protocol(tmp_path, monkeypatch):
    from frameviz._host_install import runtime_info

    binary = tmp_path / 'frameviz'
    binary.write_text("#!/bin/sh\necho 'FrameViz Host v0.7.0'\n")
    binary.chmod(0o755)
    monkeypatch.setenv('FRAMEVIZ_HOST_PATH', str(binary))
    report = runtime_info()
    assert 'Release: 0.7.0' in report
    assert 'Protocol: unknown' in report
    assert fv.install_host() == binary


@pytest.mark.usefixtures("desktop_platform")
def test_local_host_can_be_registered_for_later_discovery(tmp_path, monkeypatch):
    monkeypatch.setenv('FRAMEVIZ_HOME', str(tmp_path / 'state'))
    monkeypatch.setenv('DISPLAY', ':8')
    for variable in ('FRAMEVIZ_HOST_PATH', 'FRAMEVIZ_TAURI_APP'):
        monkeypatch.delenv(variable, raising=False)
    monkeypatch.setattr(host, '_get_repo_root', lambda: None)
    binary = tmp_path / 'custom-frameviz'
    binary.write_text('#!/bin/sh\n' "echo '{\"role\":\"desktop\",\"release\":\"0.7.0\",\"protocol\":\"0.7.0\"}'\n")
    binary.chmod(0o755)
    assert fv.install_host(path=binary) == binary
    assert host.find_host_executable(native_only=True) == binary


@pytest.mark.usefixtures("desktop_platform")
def test_editable_sdk_reuses_its_checkout_and_does_not_fetch_same_version(tmp_path, monkeypatch):
    from frameviz import _host_install as installer

    monkeypatch.setenv('FRAMEVIZ_HOME', str(tmp_path / 'state'))
    monkeypatch.setattr(host, '_desktop_available', lambda: True)
    checkout = tmp_path / 'checkout'
    checkout.mkdir()
    monkeypatch.setattr(host, '_get_repo_root', lambda: checkout)
    monkeypatch.setattr(host, '_source_sdk', lambda path: path == checkout)
    monkeypatch.setattr(host, '_get_tauri_app_candidates', lambda _: [])
    monkeypatch.setattr(host, '_get_appimage_candidates', lambda _: [])
    monkeypatch.setattr(host, '_bundled_runtime', lambda **kwargs: None)
    monkeypatch.setattr(installer, '_ASSET_MANIFEST', tmp_path / 'no-public-manifest.json')
    monkeypatch.setattr(installer, 'urlopen', lambda *a, **k: pytest.fail('Source SDK tried a release URL'))
    built = checkout / 'frameviz'
    system = tmp_path / 'system-frameviz'
    for path in (built, system):
        path.write_text("#!/bin/sh\necho 'FrameViz Host v0.7.0'\n")
        path.chmod(0o755)
    monkeypatch.setattr(host, '_get_tauri_exec_candidates', lambda _: [system, built])
    assert fv.install_host() == built
    built.unlink()
    with pytest.raises(RuntimeError, match='Build FrameViz from this source tree'):
        fv.install_host()


@pytest.mark.usefixtures("desktop_platform")
def test_release_installer_does_not_reuse_older_desktop_app(tmp_path, monkeypatch):
    from frameviz import _host_install as installer

    older = tmp_path / 'frameviz'
    older.touch(mode=0o755)
    manifest = tmp_path / 'runtime-assets.json'
    manifest.touch()
    monkeypatch.setenv('FRAMEVIZ_HOME', str(tmp_path / 'state'))
    for key in ('FRAMEVIZ_HOST_PATH', 'FRAMEVIZ_TAURI_APP'):
        monkeypatch.delenv(key, raising=False)
    asset = ('0.7.1', 'macos-arm64-desktop', {'sha256': 'a' * 64})
    monkeypatch.setattr(installer, '_ASSET_MANIFEST', manifest)
    monkeypatch.setattr(installer, '_asset', lambda role: asset)
    monkeypatch.setattr(installer, '_sdk_release', lambda: '0.7.1')
    monkeypatch.setattr(installer, '_read_build_info', lambda _: {
        'role': 'desktop', 'release': '0.7.0', 'protocol': '0.7.0',
    })
    monkeypatch.setattr(host, '_desktop_available', lambda: True)
    monkeypatch.setattr(host, '_get_tauri_app_candidates', lambda _: [])
    monkeypatch.setattr(host, '_get_tauri_exec_candidates', lambda _: [older])
    monkeypatch.setattr(host, '_get_appimage_candidates', lambda _: [])
    monkeypatch.setattr(host, '_bundled_runtime', lambda **_: None)
    updated = tmp_path / 'updated' / 'frameviz'
    def install(selected, path):
        assert selected == asset and path is None
        return updated
    monkeypatch.setattr(installer, '_install_asset', install)
    assert fv.install_host() == updated


@pytest.mark.usefixtures("desktop_platform")
def test_published_host_install_is_explicit_and_reusable(tmp_path, monkeypatch, capsys):
    from frameviz import _host_install as installer
    from frameviz.__main__ import main

    state = tmp_path / 'state'
    state.mkdir()
    alias = tmp_path / 'state-alias'
    alias.symlink_to(state, target_is_directory=True)
    monkeypatch.setenv('FRAMEVIZ_HOME', str(alias))
    monkeypatch.setattr(host, '_desktop_available', lambda: False)
    monkeypatch.setattr(host, '_get_repo_root', lambda: None)
    monkeypatch.setattr(host, '_standalone_candidates', lambda _: [])
    monkeypatch.setattr(host, '_bundled_runtime', lambda **kwargs: None)
    monkeypatch.setattr(installer, '_platform_key', lambda role: 'linux-x86_64-standalone')
    monkeypatch.setattr(installer, '_sdk_release', lambda: '0.7.0')
    for variable in ('FRAMEVIZ_HOST_PATH', 'FRAMEVIZ_TAURI_APP', 'FRAMEVIZ_WS_SERVER_CMD'):
        monkeypatch.delenv(variable, raising=False)

    binary = b'#!/bin/sh\n' b"echo '{\"role\":\"standalone\",\"release\":\"0.7.0\",\"protocol\":\"0.7.0\"}'\n"
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode='w:xz') as archive:
        entry = tarfile.TarInfo('frameviz-server')
        entry.mode, entry.size = 0o755, len(binary)
        archive.addfile(entry, io.BytesIO(binary))
        payload = Random(0).randbytes(2 * 1024 * 1024)
        content = tarfile.TarInfo('runtime-resource')
        content.size = len(payload)
        archive.addfile(content, io.BytesIO(payload))
    data = stream.getvalue()
    manifest = tmp_path / 'runtime-assets.json'
    monkeypatch.setattr(installer, '_ASSET_MANIFEST', manifest)
    manifest.write_text(json.dumps({'release': '0.7.0', 'assets': {'linux-x86_64-standalone': {
        'sha256': sha256(data).hexdigest(), 'size': len(data), 'release': '0.7.0', 'protocol': '0.7.0',
    }}}))
    with pytest.raises(RuntimeError, match='python -m frameviz install-host'):
        host.start_host(timeout=.1, prefer_browser=True)
    bad_archive = tmp_path / 'bad.tar.xz'
    bad_archive.write_bytes(bytes(len(data)))
    with pytest.raises(RuntimeError, match='SHA-256'):
        fv.install_host(path=bad_archive)
    assert host.find_host_executable(prefer_browser=True) is None
    monkeypatch.setattr(sys, 'argv', ['frameviz', 'runtime-info'])
    main()
    report = capsys.readouterr().out
    assert 'Runtime: not installed' in report and 'linux-x86_64-standalone.tar.xz' in report

    def failed_download(url, **kwargs):
        raise URLError('test connection timed out')

    monkeypatch.setattr(installer, 'urlopen', failed_download)
    with pytest.raises(RuntimeError, match=r'https://github.com/.+linux-x86_64-standalone\.tar\.xz'):
        fv.install_host()
    assert host.find_host_executable(prefer_browser=True) is None
    assert '100%' not in capsys.readouterr().err

    class TruncatedResponse:
        def makefile(self, *args, **kwargs):
            return io.BytesIO(f'HTTP/1.1 200 OK\r\nContent-Length: {len(data)}\r\n\r\n'.encode()
                              + data[:1024 * 1024])

    def interrupted_download(url, **kwargs):
        response = HTTPResponse(TruncatedResponse())
        response.begin()
        return response

    monkeypatch.setattr(installer, 'urlopen', interrupted_download)
    with pytest.raises(RuntimeError, match='download ended early') as failed:
        fv.install_host()
    assert 'linux-x86_64-standalone.tar.xz' in str(failed.value)
    assert f'got 1048576 of {len(data)} bytes' in str(failed.value)
    assert host.find_host_executable(prefer_browser=True) is None
    assert '100%' not in capsys.readouterr().err

    monkeypatch.setattr(installer, 'urlopen', lambda *a, **k: io.BytesIO(bytes(len(data))))
    with pytest.raises(RuntimeError, match='SHA-256') as failed:
        fv.install_host()
    assert 'linux-x86_64-standalone.tar.xz' in str(failed.value)
    assert 'download ended early' not in str(failed.value)
    assert host.find_host_executable(prefer_browser=True) is None
    assert '100%' not in capsys.readouterr().err

    calls = []
    monkeypatch.setattr(installer, 'urlopen', lambda url, **kwargs: calls.append(url) or io.BytesIO(data))
    path = fv.install_host()
    progress = capsys.readouterr().err.splitlines()
    assert any('% (' in line and '100%' not in line for line in progress)
    assert progress[-1].strip() == '100% (archive verified)'
    assert path.read_bytes() == binary
    assert host.find_host_executable(prefer_browser=True) == path
    assert fv.install_host() == path
    assert capsys.readouterr().err == ''
    main()
    report = capsys.readouterr().out
    assert str(path) in report and 'Source: cached release archive' in report
    assert 'Release: 0.7.0' in report and 'Protocol: 0.7.0' in report
    with pytest.raises(RuntimeError, match='SHA-256'):
        fv.install_host(path=bad_archive)
    assert calls == ['https://github.com/qqfly/frameviz/releases/download/v0.7.0/FrameViz-0.7.0-linux-x86_64-standalone.tar.xz']
