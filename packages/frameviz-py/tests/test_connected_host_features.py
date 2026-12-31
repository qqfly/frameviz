from unittest.mock import Mock
import pytest
from frameviz.viz import Viz


def view():
    v = object.__new__(Viz)
    v._target = lambda: {"scene_id": "s"}
    v._client = Mock()
    v._view_id = "v"
    return v


@pytest.mark.parametrize("name", ["share_readonly", "revoke_share", "list_shares", "get_sharing_policy"])
def test_unsupported_share_has_actionable_hint(name):
    v = view()
    cause = RuntimeError("[ERR_INVALID_ARGS] Command not implemented: " + name)
    v._client.send_command.side_effect = cause
    with pytest.raises(RuntimeError, match="Save your work.*matching version") as exc:
        v._send_command(name)
    assert exc.value.__cause__ is cause
    v._client.send_command.assert_called_once()


@pytest.mark.parametrize("msg", ["[ERR_FORBIDDEN] denied", "[ERR_INVALID_ARGS] bad ttl",
                                  "timed out", "[ERR_VIEW_REBOUND] expired"])
def test_share_errors_preserved(msg):
    v = view()
    cause = RuntimeError(msg)
    v._client.send_command.side_effect = cause
    with pytest.raises(RuntimeError) as exc:
        v.share_readonly(address="127.0.0.1", ttl_seconds=5)
    assert exc.value is cause
    v._client.send_command.assert_called_once()


def test_no_fake_epoch():
    v = view()
    state = {"objects": []}
    v._client.send_command.return_value = state
    with pytest.warns(RuntimeWarning, match="binding_epoch.*Do not use"):
        assert v.get_display_state() is state
    assert "binding_epoch" not in state


def test_local_mesh_never_falls_back(tmp_path):
    v = view()
    path = tmp_path / "part.stl"
    path.write_bytes(b"solid part\nendsolid part\n")
    v._client.send_command.return_value = {}
    with pytest.raises(RuntimeError, match="managed mesh.*Save your work"):
        v.load_mesh(path)
    v._client.send_command.assert_called_once_with("get_capabilities", {})
