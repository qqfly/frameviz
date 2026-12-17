"""GitHub-hosted x64 Windows acceptance. Build and run from separate checkouts."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
CHECKS = HERE.parents[2]
SRC = CHECKS.parent / 'product'
KIT = CHECKS.parent / 'kit'
WORK = Path(os.environ['RUNNER_TEMP']) / 'FrameViz installed checks'
PY = WORK / 'clean venv/Scripts/python.exe'
PRODUCT = os.environ['PRODUCT_SHA']
DRIVER = os.environ['GITHUB_SHA']


def run(*args, cwd=WORK, **kwargs):
    subprocess.run(args, cwd=cwd, check=True, **kwargs)


def sha(path):
    with path.open('rb') as file:
        return hashlib.file_digest(file, 'sha256').hexdigest()


def verify():
    for name, folder, expected in [('driver', CHECKS, DRIVER), ('product', SRC, PRODUCT)]:
        actual = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=folder, text=True).strip()
        print(name, actual)
        assert actual == expected and re.fullmatch('[0-9a-f]{40}', actual)
    manifest = json.loads((SRC / 'source-manifest.json').read_text())
    for path, digest in manifest['files'].items():
        file = (SRC / path).resolve()
        assert file.is_relative_to(SRC) and sha(file) == digest, path
    print('Verified', len(manifest['files']), 'files', sha(SRC / 'source-manifest.json'))
    rust = subprocess.check_output(['rustc', '-Vv'], text=True)
    print(rust)
    assert 'host: x86_64-pc-windows-msvc' in rust


def receipt(part, **extra):
    for name in ('LICENSE', 'NOTICE'):
        shutil.copy2(SRC / name, KIT / (part + '-' + name + '.txt'))
    data = dict(product=PRODUCT, driver=DRIVER, **extra,
                files={p.name: sha(p) for p in KIT.iterdir() if p.is_file()})
    print(json.dumps(data, indent=2))
    (KIT / (part + '.json')).write_text(json.dumps(data, indent=2) + '\n')


def check(part):
    data = json.loads((KIT / (part + '.json')).read_text())
    assert data['product'] == PRODUCT and data['driver'] == DRIVER and data['files']
    for name, digest in data['files'].items():
        assert Path(name).name == name and sha(KIT / name) == digest, name
    print('Verified', part, 'product', PRODUCT, 'driver', DRIVER)
    return data


def build(project, target, *options):
    run('cmake', '-S', project, '-B', target, '-A', 'x64',
        '-DCMAKE_POLICY_VERSION_MINIMUM=3.5', *options)
    run('cmake', '--build', target, '--config', 'Release', '--parallel', '4')


def probe_cases(executables):
    # Run before packaging, on the SDK runner, separate from the MSI machine.
    root = WORK / 'probe cases'
    target = root / 'packages/frameviz-host-tauri/src-tauri/target'
    for mode in ('release', 'debug', 'legacy', 'role', 'timeout', 'limit'):
        directory = target / mode
        directory.mkdir(parents=True)
        shutil.copy2(executables / 'probe_fixture.exe', directory / 'frameviz.exe')
    (root / 'pnpm-workspace.yaml').write_text('packages: []')
    (root / 'version.json').write_text(json.dumps(
        dict(project_id='qqfly.frameviz', protocol_version='0.6.0')))
    find = executables / 'find_host.exe'
    clean = {k: v for k, v in os.environ.items() if not k.upper().startswith('FRAMEVIZ_')}
    selected = subprocess.check_output([find], cwd=root, env=clean, text=True, timeout=8)
    assert Path(selected.strip()).samefile(target / 'debug/frameviz.exe'), selected
    print('PASS automatic search skipped incompatible first candidate')
    for mode, reason in [('release', 'Host protocol 0.4.8 is older'),
                         ('legacy', 'Cannot determine'), ('role', 'role'),
                         ('timeout', 'timed out'), ('limit', 'output limit')]:
        bad = target / mode / 'frameviz.exe'
        result = subprocess.run([find], cwd=root, text=True, timeout=6, capture_output=True,
                                env=dict(clean, FRAMEVIZ_HOST_PATH=str(bad)))
        assert result.returncode == 1 and reason in result.stderr, (mode, result)
        print('PASS explicit rejection', mode, reason)


def sdk():
    run('cargo', 'build', '--locked', '--release', '--manifest-path',
        'packages/frameviz-server/Cargo.toml', cwd=SRC)
    server = KIT / 'frameviz-server.exe'
    shutil.copy2(SRC / 'packages/frameviz-server/target/release' / server.name, server)
    run(server, '--build-info')
    run(sys.executable, '-m', 'pip', 'install', 'build')
    run(sys.executable, '-m', 'build', '--wheel', '--outdir', KIT, SRC / 'packages/frameviz-py')
    prefix = WORK / 'installed SDK'
    build(SRC / 'packages/frameviz-cpp', WORK / 'cpp', '-DFRAMEVIZ_BUILD_TESTS=OFF')
    run('cmake', '--install', WORK / 'cpp', '--config', 'Release', '--prefix', prefix)
    detached = WORK / 'out of tree'
    detached.mkdir()
    for src in (HERE / 'CMakeLists.txt', HERE / 'exchange.cpp', HERE / 'probe_fixture.cpp',
                CHECKS / 'tests/acceptance/cpp/inspect.cpp', CHECKS / 'tests/acceptance/cpp/find_host.cpp',
                CHECKS / 'tests/acceptance/cpp/tauri_control.cpp',
                SRC / 'examples/cpp/example_interrupt.hpp'):
        shutil.copy2(src, detached)
    shutil.copy2(SRC / 'examples/cpp/01_basic_primitives/hello_world/main.cpp', detached / 'hello_world.cpp')
    target = WORK / 'consumer build'
    build(detached, target, '-DSDK=' + prefix.as_posix())
    deps = (target / 'paths-Release.txt').read_text().splitlines()
    assert len(deps) == 3
    for path in map(Path, deps):
        print('Resolved installed dependency', path)
        assert path.exists() and path.resolve().is_relative_to(prefix)
    for name in ('inspect', 'find_host', 'hello_world', 'exchange', 'tauri_control'):
        shutil.copy2(target / 'Release' / (name + '.exe'), KIT)
    probe_cases(target / 'Release')
    receipt('sdk', libraries={Path(p).name: sha(Path(p)) for p in deps[:2]})


def desktop():
    release = SRC / 'packages/frameviz-host-tauri/src-tauri/target/release'
    msi, = (release / 'bundle/msi').glob('*.msi')
    shutil.copy2(msi, KIT)
    receipt('desktop', executable=sha(release / 'frameviz.exe'))


def wheel():
    check('sdk')
    whl, = KIT.glob('*.whl')
    run(sys.executable, '-m', 'venv', PY.parents[1])
    run(PY, '-m', 'pip', 'install', whl, 'playwright', 'pytest', 'websockets', 'psutil')
    run(PY, '-c', "import frameviz,sys,pathlib; print(frameviz.__file__); "
        "assert pathlib.Path(frameviz.__file__).resolve().is_relative_to(pathlib.Path(sys.prefix))")
    run(PY, '-m', 'playwright', 'install', 'chromium')
    for exe in KIT.glob('*.exe'):
        shutil.copy2(exe, WORK)


def suite(name, tests):
    # Keep only validation code on the import path. No editable source SDK.
    folder = CHECKS / 'tests/acceptance'
    env = dict(os.environ, PYTHONPATH=str(folder), FRAMEVIZ_HOME=str(WORK / 'state'),
               FRAMEVIZ_CPP_INSPECT=str(WORK / 'inspect.exe'),
               FRAMEVIZ_CPP_TAURI_CONTROL=str(WORK / 'tauri_control.exe'),
               FRAMEVIZ_CPP_EXCHANGE=str(WORK / 'exchange.exe'),
               FRAMEVIZ_TEST_STANDALONE=str(WORK / 'frameviz-server.exe'))
    xml = WORK / (name + '.xml')
    run(PY, '-m', 'pytest', '-q', '-ra', '--tb=short', '--junitxml', xml,
        *(folder / t for t in tests), env=env, timeout=900)
    results = ET.parse(xml).findall('.//testcase')
    assert results and not any(item.find('skipped') is not None for item in results)
    print('Executed', len(results), name, 'tests, no skips')


def exchange():
    suite('exchange', ['windows/exchange_cases.py'])


def inspect():
    suite('inspect', ['test_inspect.py', 'test_inspect_cpp.py', 'test_dynamic_inspect.py',
                      'test_pick_reconnect.py', 'test_cpp_tauri_control.py'])


def installed():
    app = Path(os.environ['ProgramFiles']) / 'FrameViz/frameviz.exe'
    assert app.is_file() and sha(app) == check('desktop')['executable'], app
    print('Installed', app, sha(app))
    info = subprocess.check_output([app, '--build-info', '--version'], text=True, timeout=10)
    print('Installed desktop build info', json.loads(info))
    return app


def install():
    check('desktop')
    msi, = KIT.glob('*.msi')
    run('msiexec.exe', '/i', msi, '/qn', '/norestart', '/L*v', WORK / 'install.log', timeout=240)
    installed()


def discover():
    check('sdk')
    app = installed()
    assert not any(k.startswith('FRAMEVIZ_') for k in os.environ)
    result = subprocess.check_output([WORK / 'find_host.exe'], text=True, cwd=WORK, timeout=10).strip()
    print('C++ automatic selection', result)
    # Probe the two paths independently. An explicit override must never mask a failed search.
    explicit = subprocess.run([WORK / 'find_host.exe'], cwd=WORK, text=True, capture_output=True,
                              env=dict(os.environ, FRAMEVIZ_TAURI_APP=str(app)), timeout=10)
    print('C++ explicit selection', explicit.returncode, explicit.stdout.strip(), explicit.stderr.strip())
    assert Path(result).resolve() == app.resolve(), 'C++ did not discover the installed desktop Host'
    explicit.check_returncode()
    assert Path(explicit.stdout.strip()).resolve() == app.resolve()

    server = WORK / 'frameviz-server.exe'
    override = dict(os.environ, FRAMEVIZ_HOST_PATH=str(server))
    selected = subprocess.check_output([WORK / 'find_host.exe'], text=True, cwd=WORK,
                                       env=override, timeout=10).strip()
    assert Path(selected).samefile(server)
    print('PASS automatic and explicit MSI selection, explicit standalone selection')


def cold():
    data = check('sdk')
    app = installed()
    hello = WORK / 'hello_world.exe'
    assert sha(hello) == data['files'][hello.name]
    run(PY, HERE.parent / 'cpp_native_cold.py', hello, app, timeout=110)


def native():
    app = installed()
    env = dict(os.environ, FRAMEVIZ_TAURI_APP=str(app), FRAMEVIZ_NATIVE_APP_EXECUTABLE=str(app),
               FRAMEVIZ_EVIDENCE=str(WORK / 'native'))
    run(PY, HERE / 'launch.py', env=env, timeout=65)
    run(PY, HERE.parent / 'native_acceptance.py', env=env, timeout=140)


if __name__ == '__main__':
    assert os.name == 'nt' and os.environ.get('GITHUB_ACTIONS') == 'true' and os.environ.get('RUNNER_OS') == 'Windows'
    assert sys.maxsize > 2**32 and sys.flags.optimize == 0
    WORK.mkdir(exist_ok=True)
    KIT.mkdir(exist_ok=True)
    actions = (verify, sdk, desktop, wheel, inspect, exchange, install, native, discover, cold)
    {action.__name__: action for action in actions}[sys.argv[1]]()
