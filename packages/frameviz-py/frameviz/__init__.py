from enum import IntEnum
from typing import TYPE_CHECKING
from importlib.metadata import version as _get_version

from ._camera import Orthographic, Pinhole
from ._host_install import install_host  # noqa: F401
from .client import DEFAULT_WS_URL, FrameVizClient  # noqa: F401
from .host import ensure_host_running, is_host_running, start_host, stop_host  # noqa: F401
from .viz import (  # noqa: F401
    DEFAULT_VIEWER_URL,
    Invitation,
    Viz,
    connect,
    destroy_scene,
    destroy_view,
    list_hosts,
    list_scenes,
    list_views,
    open,
)

if TYPE_CHECKING:
    from . import tools as tools

try:
    __version__ = _get_version("frameviz")
except Exception:
    __version__ = "0.0.0"  # Fallback for editable installs without metadata


class WindowMode(IntEnum):
    Manual = 0
    Browser = 1
    PreferDesktop = 2


__all__ = [
    "WindowMode",
    "Invitation",
    "FrameVizClient",
    "Viz",
    "Pinhole",
    "Orthographic",
    "open",
    "connect",
    "list_hosts",
    "list_scenes",
    "list_views",
    "destroy_scene",
    "destroy_view",
    "DEFAULT_WS_URL",
    "DEFAULT_VIEWER_URL",
    "ensure_host_running",
    "is_host_running",
    "install_host",
    "start_host",
    "stop_host",
]
