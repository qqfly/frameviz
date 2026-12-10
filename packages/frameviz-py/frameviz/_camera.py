"""Camera projection values and the shared SDK-to-Host camera request."""
from collections.abc import Mapping

from ._scene_tree import components


UNSET = object()


def Pinhole(*, fx, fy, cx, cy, image_size, distortion=None):
    """Return calibrated perspective parameters in OpenCV pixel coordinates."""
    width, height = image_size
    projection = {
        "type": "pinhole", "fx": fx, "fy": fy, "cx": cx, "cy": cy,
        "image_size": [width, height],
    }
    if distortion is not None:
        projection["distortion"] = components(distortion, 5, "distortion")
    return projection


def Orthographic(*, ortho_height):
    """Return an orthographic projection with the given height in scene units."""
    return {"type": "orthographic", "ortho_height": ortho_height}


def camera_arguments(
    *, eye=None, target=None, up=None, fov=None, position=None, quaternion=None,
    reference_frame=UNSET, projection=None, clipping=None,
):
    payload = {}
    look_at = any(value is not None for value in (eye, target, up))
    rigid = position is not None or quaternion is not None
    if look_at and rigid:
        raise ValueError("Specify either eye/target/up or position/quaternion")
    if look_at:
        if eye is None or target is None:
            raise ValueError("eye and target must be supplied together")
        payload.update(eye=components(eye, 3, "eye"), target=components(target, 3, "target"),
                       up=components((0, 0, 1) if up is None else up, 3, "up"))
    if rigid:
        if position is None or quaternion is None:
            raise ValueError("position and quaternion must be supplied together")
        payload.update(position=components(position, 3, "position"),
                       quaternion=components(quaternion, 4, "quaternion"))
    if reference_frame is not UNSET:
        if not (look_at or rigid):
            raise ValueError("reference_frame requires a complete pose")
        payload["reference_frame"] = reference_frame
    if fov is not None:
        if projection is not None:
            raise ValueError("fov and projection are mutually exclusive")
        projection = {"type": "perspective", "fov": fov}
    if projection is not None:
        if not isinstance(projection, Mapping):
            raise ValueError("projection must be a FrameViz projection")
        payload["projection"] = dict(projection)
    if clipping is not None:
        payload["clipping"] = clipping if isinstance(clipping, str) else components(clipping, 2, "clipping")
    if not payload:
        raise ValueError("Specify a camera pose, projection or clipping")
    return payload


def require_camera_v2(client):
    """Avoid partially applying new camera options on an older compatible Host."""
    if getattr(client, "_supports_camera_v2", False) is True:
        return
    try:
        capabilities = client.send_command("get_capabilities", {})
    except RuntimeError as exc:
        if not str(exc).startswith(("[ERR_INVALID_ARGS]", "[ERR_UNKNOWN_COMMAND]")):
            raise
        capabilities = {}
    if not capabilities.get("camera_view_v2"):
        raise RuntimeError("This FrameViz Host does not support Camera View settings; update the runtime.")
    client._supports_camera_v2 = True


def uses_camera_v2(camera):
    return (bool({"position", "reference_frame", "clipping"} & camera.keys())
            or camera.get("projection", {}).get("type", "perspective") != "perspective")
