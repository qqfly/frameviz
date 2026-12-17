"""Cold launch from the installed C++ Hello World. The App path is an assertion only."""
import json
import math
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time

import psutil
from frameviz.client import FrameVizClient, PROTOCOL_VERSION
from frameviz.viz import Viz


def wait_until(check, timeout=20):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if check():
            return
        time.sleep(.05)
    raise AssertionError(f"Timed out waiting for {check.__name__}")


def idle(port):
    with socket.socket() as sock:
        sock.settimeout(.3)
        return sock.connect_ex(("127.0.0.1", port)) != 0


def read_scene(info, control):
    client = FrameVizClient(info["ws_url"], token=info["token"])
    client.connect()
    try:
        view, = client.send_command("list_views", {})["views"]
        view_id = view["view_id"]
        viz = Viz(client, view["scene_id"], view_id, owns_view=False)
        assert viz.is_viewer_ready()
        status = client.send_command("get_viewer_status", {"view_id": view_id})
        assert status.get("control_port") == control, "Host advertised a different control port"
        # This operation cannot open a window. It fails if the native View is absent.
        with socket.create_connection(("127.0.0.1", control), timeout=5) as sock:
            sock.sendall(json.dumps(dict(action="configure_view", view_id=view_id,
                                         token=info["token"])).encode() + b"\n")
            reply = json.loads(sock.makefile().readline())
            assert reply.get("ok") and reply.get("status") == "configured", reply.get("error")
        state = viz.get_display_state()
        assert state["scene_id"] == view["scene_id"]
        objects = state["objects"]
        assert len(objects) == 8
        shapes = sorted(obj["data"]["type"] for obj in objects if obj["type"] == "primitive")
        assert shapes == ["arrow", "axes", "box", "cone", "cylinder", "plane", "sphere"], shapes
        label, = [obj for obj in objects if obj["type"] == "text3d"]
        assert label["data"]["text"] == "Hello FrameViz!"
        eye = viz.get_camera_pose()["eye"]  # A correlated reply from the live Viewer.
        assert math.dist(eye, [5, 5, 3]) < .001, eye
        print("Native window present, Viewer ready, read back", shapes, "and text3d, camera", eye)
    finally:
        client.close()


def cold(example, expected, home):
    assert example.is_file() and expected.is_file()
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("FRAMEVIZ_")}
    state = home / "state/host.json"
    with socket.socket() as port:
        port.bind(("127.0.0.1", 0))
        control = port.getsockname()[1]
    env.update(HOME=str(home), CFFIXED_USER_HOME=str(home), FRAMEVIZ_HOME=str(state.parent),
               FRAMEVIZ_DISCOVERY_PATH=str(state), FRAMEVIZ_LOG_DIR=str(home / "logs"),
               FRAMEVIZ_TAURI_CONTROL_PORT=str(control))
    assert not state.exists() and idle(9527) and idle(control)
    assert not any(p.info["exe"] and Path(p.info["exe"]) == expected
                   for p in psutil.process_iter(["exe"]))
    print("No prestarted Host or connection overrides. Launching", example.name, flush=True)
    output_file = home / "example.log"
    with output_file.open("wb") as log, subprocess.Popen(
            [example], cwd=home, env=env, stdin=subprocess.PIPE, stdout=log,
            stderr=subprocess.STDOUT) as child:
        host = None
        try:
            def drawing_complete():
                output = output_file.read_bytes()
                if child.poll() is not None:
                    raise AssertionError(f"Example exited early ({child.returncode})")
                return b"Press Enter to exit" in output

            wait_until(drawing_complete, 40)
            output = output_file.read_bytes()
            assert b"Starting host:" in output and b"Viewer URL:" not in output
            assert b"Viewer not ready" not in output
            info = json.loads(state.read_text())
            assert info["version"] == PROTOCOL_VERSION
            candidate = psutil.Process(info["pid"])
            assert candidate.ppid() == child.pid
            assert Path(candidate.exe()).samefile(expected)
            host = candidate
            print("Verified child and installed image", child.pid, host.pid, host.exe(), info["version"])
            read_scene(info, control)
            child.stdin.write(b"\n")
            child.stdin.flush()
            assert child.wait(timeout=15) == 0
            host.wait(timeout=20)
            assert not state.exists() and idle(info["port"]) and idle(control)
            print("PASS C++ cold launch, native readback, normal exit, Host, record and ports reclaimed")
        except BaseException:
            for line in output_file.read_bytes().decode(errors="replace").splitlines():
                if "token" not in line.lower() and "://" not in line:
                    print(line)
            raise
        finally:
            if child.poll() is None:
                child.kill()
                child.wait(timeout=5)
            if host and host.is_running():
                host.terminate()
                host.wait(timeout=10)


if __name__ == "__main__":
    assert sys.flags.optimize == 0
    example, binary = (Path(arg).resolve() for arg in sys.argv[1:])
    if sys.platform == "darwin":
        home = binary.parents[4]
        assert binary == home / "Applications/FrameViz.app/Contents/MacOS/frameviz"
        assert home == Path(os.environ["HOME"]).resolve()
        cold(example, binary, home)
    else:
        assert sys.platform == "win32"
        with tempfile.TemporaryDirectory(prefix="FrameViz cold start ") as folder:
            cold(example, binary, Path(folder).resolve())
