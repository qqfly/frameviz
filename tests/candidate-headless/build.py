"""Local-only candidate tests on clean runners. No desktop apps or distribution."""
import hashlib
import json
import os
from pathlib import Path as P
import platform
import shutil
import subprocess
import sys
import tarfile
import zipfile

here = P(__file__).resolve().parent
src = here.parents[2] / "product"
rev = os.environ["PRODUCT"]
tree = os.environ["TREE"]
root = P(os.environ["RUNNER_TEMP"]) / "fv-check"
build = root / "build"
kit = root / "kit"
labs = root / "example files"
prefix = root / "relocated sdk"
win = sys.platform == "win32"
exe = ".exe" if win else ""
host = src / ("packages/frameviz-server/target/release/frameviz-server" + exe)
py = root / ("venv/Scripts/python.exe" if win else "venv/bin/python")
python = sys.executable
sys.path.insert(0, str(src / "scripts/release"))


def run(*args, cwd=root):
    subprocess.run(args, cwd=cwd, check=True)


def digest(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()


def verify():
    print(platform.platform(), platform.machine(), rev, tree)
    assert sys.maxsize > 2**32 and platform.machine().lower() in ("x86_64", "amd64")
    for ref, expected in [("HEAD", rev), ("HEAD^{tree}", tree)]:
        assert subprocess.check_output(["git", "rev-parse", ref], cwd=src, text=True).strip() == expected
    manifest = json.loads((src / "source-manifest.json").read_text())["files"]
    assert len(manifest) == 745
    for path, value in manifest.items():
        assert digest(src / path) == value, path
    print("Verified", len(manifest), "files and exact commit tree")


def standalone():
    from build_runtime_wheel import build_wheel, check_windows_pe
    from runtime_metadata import build_info

    kit.mkdir()
    run("rustc", "-vV")
    run("cargo", "build", "--release", "--locked", cwd=host.parents[2])
    info = build_info(host, "standalone")
    assert info["release"] == info["protocol"] == "0.7.0"
    print("Host", info, digest(host))
    target = "x86_64-pc-windows-msvc" if win else "x86_64-unknown-linux-gnu"
    with (root / "cargo.json").open("wb") as f:
        subprocess.run(["cargo", "metadata", "--locked", "--format-version", "1",
                        "--filter-platform", target], cwd=host.parents[2], stdout=f, check=True)
    notices = root / "notices"
    run(python, "scripts/release/collect_macos_licenses.py", "--metadata", root / "cargo.json",
        "--resources", notices, cwd=src)
    run(python, "-m", "build", "--wheel", "--outdir", root / "plain", src / "packages/frameviz-py")
    wheel, = (root / "plain").glob("*.whl")
    if win:
        # The production Windows packaging path requires a desktop app. Exercise
        # only the standalone runtime via the product's wheel writer, inside CI.
        check_windows_pe(host, dll=False)
        files = {host.name: host}
        for f in notices.rglob("*"):
            if f.is_file():
                files["notices/" + f.relative_to(notices).as_posix()] = f
        build_wheel(wheel, kit, "win_amd64", files,
                    [dict(info, sha256=digest(host), source_revision=rev)], rev)
        print("Windows CI-only standalone layout. No MSI or public wheel qualification.")
    else:
        run(python, "scripts/release/build_runtime_wheel.py", wheel, kit,
            "--standalone-host", host, "--standalone-notices", notices,
            "--source-revision", rev, cwd=src)
        run("ldd", host)
    archive = kit / "examples.zip"
    run(python, "scripts/release/build_examples_zip.py", archive, "--source-ref", tree, cwd=src)
    with zipfile.ZipFile(archive) as z:
        z.extractall(labs)
    manifest = json.loads((labs / "source-manifest.json").read_text())
    assert manifest["documentation_ref"] == tree
    assert len(manifest["files"]) == 119
    for path, expected in manifest["files"].items():
        assert digest(labs / path) == expected, path
    run(python, "-m", "venv", root / "venv")
    whl, = kit.glob("*.whl")
    run(py, "-Im", "pip", "install", whl)
    run(py, "-Im", "pip", "check")
    run(py, "-IBc", "import frameviz as f,sys;assert 'frameviz.tools' not in sys.modules;"
        "from frameviz import tools as t;assert t.Timeline and t.urdf and t.skeleton")
    print("Wheel", whl.name, digest(whl), "examples", digest(archive))


def sdk():
    options = ["-DCMAKE_BUILD_TYPE=Release"]
    if win:
        vcpkg = P(os.environ["VCPKG_INSTALLATION_ROOT"])
        options += ["-A", "x64", "-DCMAKE_TOOLCHAIN_FILE=" + (vcpkg / "scripts/buildsystems/vcpkg.cmake").as_posix(),
                    "-DVCPKG_TARGET_TRIPLET=x64-windows"]

    def compile_project(source, name, *extra):
        target = build / name
        run("cmake", "-S", source, "-B", target, *options, *extra)
        run("cmake", "--build", target, "--config", "Release", "--parallel", "3")
        return target

    ix = root / "ix"
    stage = root / "stage"
    for source, name, dest, opts in [
        (src.parent / "transport", "transport", ix,
         ["-DUSE_TLS=OFF", "-DUSE_ZLIB=ON", "-DBUILD_SHARED_LIBS=OFF"]),
        (src / "packages/frameviz-cpp", "sdk", stage,
         ["-DFRAMEVIZ_BUILD_TESTS=OFF", "-DFRAMEVIZ_BUILD_TOOLS=ON",
          "-DFETCHCONTENT_FULLY_DISCONNECTED=ON", "-DCMAKE_PREFIX_PATH=" + ix.as_posix()])]:
        out = compile_project(source, name, "-DCMAKE_INSTALL_PREFIX=" + dest.as_posix(), *opts)
        run("cmake", "--install", out, "--config", "Release")
    if win:
        # Windows currently has a CMake install tree, no official SDK packer.
        (stage / "bin").mkdir(exist_ok=True)
        shutil.copy2(host, stage / "bin" / host.name)
        shutil.unpack_archive(shutil.make_archive(str(kit / "sdk"), "zip", stage), prefix)
        print("Windows CI transport only, CMake installed prefix")
    else:
        run(python, "scripts/release/build_cpp_sdk.py", stage, kit, "--standalone-host", host,
            "--standalone-notices", root / "notices", "--source-revision", rev, cwd=src)
        archive, = kit.glob("*.tar.gz")
        with tarfile.open(archive) as tar:
            tar.extractall(root / "unpack", filter="data")
        unpacked, = (root / "unpack").iterdir()
        unpacked.rename(prefix)
        print("SDK", digest(archive))
    assert digest(prefix / "bin" / host.name) == digest(host)
    shutil.move(stage, root / "unused")
    for name, source in [("core", here), ("labs", labs / "examples/tools/cpp")]:
        opts = ["-Dframeviz_DIR=" + (prefix / "lib/cmake/frameviz").as_posix(),
                "-DCMAKE_FIND_USE_PACKAGE_REGISTRY=OFF"]
        if name == "core":
            opts += ["-DCMAKE_DISABLE_FIND_PACKAGE_LibXml2=ON", "-DLESSONS=" + labs.as_posix()]
        compile_project(source, name, *opts)
    for lib in (build / "core/linked-Release.txt").read_text().splitlines():
        assert P(lib).resolve().is_relative_to(prefix) and P(lib).is_file(), lib
        print("Resolved installed library", lib, digest(P(lib)))


if __name__ == "__main__":
    root.mkdir(exist_ok=True)
    task = sys.argv[1]
    if task == "verify":
        verify()
    elif task == "host":
        standalone()
    elif task == "sdk":
        sdk()
    elif task in ("py", "cpp"):
        run(python, "-IBu", here / "inspect_installed.py", task, root, src)
    else:
        raise ValueError(task)
