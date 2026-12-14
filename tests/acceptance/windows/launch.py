"""Explicit installed path, as required by the Python Windows trial."""
from contextlib import closing
import os
from pathlib import Path
import socket
import tempfile

import frameviz as fv
from frameviz import host
from frameviz.discovery import read_discovery_file


def port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


with tempfile.TemporaryDirectory() as folder:
    os.environ.update(FRAMEVIZ_HOME=folder, FRAMEVIZ_DISCOVERY_PATH=str(Path(folder) / 'host.json'),
                      FRAMEVIZ_LOG_DIR=folder, FRAMEVIZ_TAURI_CONTROL_PORT=str(port()))
    assert host.find_host_executable() == Path(os.environ['FRAMEVIZ_TAURI_APP'])
    try:
        url = host.start_host(ws_port=port(), timeout=25)
        assert read_discovery_file()['pid'] == host._started_host_proc.pid
        with closing(fv.open(url=url, window_mode=0)) as viz:
            assert viz.is_object_alive(viz.add_box())
        print('PASS Python launch via FRAMEVIZ_TAURI_APP and authenticated RPC')
    finally:
        host.stop_host()
