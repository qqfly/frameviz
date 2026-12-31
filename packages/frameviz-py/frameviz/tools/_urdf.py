"""Small visual-only URDF loader for trusted local models."""
import math
import warnings
from pathlib import Path
from typing import Mapping, Optional, Sequence, Union

import xml.etree.ElementTree as ET

import numpy as np
from frameviz import Viz
from ._skeleton import Skeleton, _pose


def _vec(text, size=3):
    values = np.array([float(v) for v in text.split()])
    if values.shape != (size,) or not np.isfinite(values).all():
        raise ValueError(f"Expected {size} finite values: {text}")
    return values


def _rotation(axis, angle):
    x, y, z = axis
    cross = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return np.eye(3) + math.sin(angle)*cross + (1-math.cos(angle))*cross@cross


def _origin(node):
    x = np.eye(4)
    if node is not None:
        x[:3, 3] = _vec(node.get("xyz", "0 0 0"))
        for axis, angle in zip(np.eye(3), _vec(node.get("rpy", "0 0 0"))):
            x[:3, :3] = _rotation(axis, angle) @ x[:3, :3]
    return x


def _attr(node, key):
    if node is None or not node.get(key):
        raise ValueError(f"Missing {key} in URDF")
    return node.get(key)


def _material(node):
    if node is None:
        return None
    if len(node.findall("color")) + len(node.findall("texture")) > 1:
        raise ValueError("Conflicting material color/texture")
    if node.find("texture") is not None:
        return "texture " + node.find("texture").get("filename", "")
    if node.find("color") is not None:
        rgba = tuple(_vec(_attr(node.find("color"), "rgba"), 4))
        if not all(0 <= v <= 1 for v in rgba):
            raise ValueError("Expected RGBA in [0,1]")
        return rgba


def _mesh(directory, ref, packages):
    if not ref.startswith("package://"):
        return (directory/ref).resolve()
    key, _, tail = ref[10:].partition("/")
    if key in ("", ".", "..") or key not in packages or not tail or Path(tail).is_absolute():
        raise ValueError(f"Missing package mapping or invalid path: {ref}")
    root = Path(packages[key]).resolve()
    path = (root/tail).resolve()
    if not root.is_dir() or root not in path.parents or ".." in Path(tail).parts:
        raise ValueError(f"{ref} -> {path} outside {root}")
    here = root
    for part in Path(tail).parts:
        if not here.is_dir() or not any(e.name == part for e in here.iterdir()):
            raise ValueError(f"Missing exact filename {ref} -> {path}")
        here /= part
    return path


def _visual(link, node, directory, packages, palette, notes, index):
    for key in ("origin", "geometry", "material", "material/color"):
        if len(node.findall(key)) > 1:
            raise ValueError(f"Duplicate URDF {key}")
    geom = node.find("geometry")
    if geom is None or len(geom) != 1:
        raise ValueError(f"{link}: expected one visual geometry")
    shape = geom[0]
    fields = dict(name=link+" visual", **_pose(_origin(node.find("origin"))))
    material = node.find("material")
    rgba = _material(material)
    if rgba is None and material is not None:
        name = material.get("name")
        if name:
            rgba = palette.get(name) or "undefined " + name
    if shape.tag == "mesh":
        ref = _attr(shape, "filename")
        path = _mesh(directory, ref, packages)
    dae = shape.tag == "mesh" and path.suffix.lower() == ".dae"
    if isinstance(rgba, str):
        notes.append(f"{link} visual {index}: {rgba} -> {'file' if dae else 'neutral'}")
        rgba = None
    if rgba:
        fields["color"] = rgba[:3]
    elif not dae:
        fields["color"] = (.68, .72, .76)
    if shape.tag == "mesh":
        context = f"mesh {ref} -> {path}"
        if not path.is_file() or not 0 < path.stat().st_size <= 4194304:
            raise ValueError("Missing or invalid size " + context)
        if path.suffix.lower() not in (".stl", ".dae"):
            raise ValueError("Unsupported format " + context)
        try:
            with path.open("rb"):
                pass
            scale = _vec(shape.get("scale", "1 1 1"))
            if np.any(scale <= 0):
                raise ValueError("nonpositive scale")
        except (OSError, ValueError) as exc:
            raise ValueError(f"{context}: {exc}") from exc
        fields.update(source=path, scale=scale)
        keys = ["scale"]
    elif shape.tag in ("box", "cylinder", "sphere"):
        keys = {"box": ["size"], "cylinder": ["radius", "length"], "sphere": ["radius"]}[shape.tag]
        for key in keys:
            val = _vec(_attr(shape, key), 3 if key == "size" else 1)
            fields[key] = val if key == "size" else float(val[0])
    else:
        raise ValueError(f"{link}: unsupported geometry {shape.tag}")
    if any(np.any(np.asarray(fields[k]) <= 0) for k in keys):
        raise ValueError(f"{link}: nonpositive dimension")
    if "length" in fields:
        fields["height"] = fields.pop("length")
    return link, shape.tag, fields, rgba


_JOINT_FIELDS = {"origin", "axis", "parent", "child", "limit", "dynamics",
                 "calibration", "safety_controller", "mimic"}


def _check_motion(node, joint="?", depth=0, structural=False):
    tag = node.tag.split("}")[-1]
    if tag == "joint":
        joint = node.get("name") or "?"

    def reject(key):
        raise ValueError(f"Joint {joint}: unsupported {key}. Use skeleton + set_poses(space='world') with external FK")

    attributes = (key.rsplit("}", 1)[-1] for key in node.attrib)
    standard = (tag == "mimic" and structural) or (tag == "transmission" and depth == 1)
    for key in ["" if standard else tag, *attributes, *([node.get("name", "")] if tag == "param" else [])]:
        if key.lower().startswith(("mimic", "coupl", "gearbox")) or key.lower() == "transmission":
            reject(key)
    if "}" in node.tag:
        reject(node.tag)
    for child in node:
        if depth == 1 and tag == "joint" and child.tag not in _JOINT_FIELDS:
            reject(child.tag)
        _check_motion(child, joint, depth + 1, depth == 1 and tag == "joint")


def _transmissions(xml, joints, followers, notes):
    accepted = []
    actuators = set()
    for t in xml.findall("transmission"):
        name = t.find("joint").get("name") if t.find("joint") is not None else "?"
        try:
            if sorted(c.tag for c in t) != ["actuator", "joint", "type"]:
                raise ValueError("expected one actuator, joint and type")
            if (t.findtext("type") or "").strip() not in ("SimpleTransmission", "transmission_interface/SimpleTransmission"):
                raise ValueError("unknown type")
            if not name or name not in joints or joints[name][1] == "fixed" or name in accepted or name in followers:
                raise ValueError("invalid joint reference")
            a = _attr(t.find("actuator"), "name")
            if a in actuators:
                raise ValueError("duplicate actuator")
            if set(t.attrib) - {"name"} or any(set(c.attrib) - ({"name"} if c.tag != "type" else set()) for c in t):
                raise ValueError("unknown transmission attribute")
            for c in t:
                allowed = {"hardwareInterface"} if c.tag != "type" else set()
                if c.tag == "actuator":
                    allowed.add("mechanicalReduction")
                if any(n.tag not in allowed or len(n) or n.attrib for n in c):
                    raise ValueError("unknown relation")
            ratios = t.findall("actuator/mechanicalReduction")
            if len(ratios) > 1 or ratios and not _vec(ratios[0].text or "", 1)[0]:
                raise ValueError("invalid mechanicalReduction")
        except ValueError as exc:
            raise ValueError(f"Joint {name}: transmission {exc}") from exc
        accepted.append(name)
        actuators.add(a)
    if accepted:
        notes.append(f"SimpleTransmission x{len(accepted)} {accepted}: rad/m joint positions only, no motor conversion")


class Robot(Skeleton):
    def __init__(self, viz, path, *, packages=None):
        try:
            self._load(viz, path, packages or {})
        except ValueError as exc:
            raise ValueError(f"{path}: {exc}. Alternative: Skeleton with external FK") from exc

    def _load(self, viz, path, packages):
        path = Path(path).resolve()
        try:
            raw = path.read_bytes()
        except OSError as exc:
            raise ValueError(f"Cannot read URDF {path}: {exc}") from exc
        if b"<!DOCTYPE" in raw or b"\0" in raw:
            raise ValueError("Expected UTF-8 URDF without DTD")
        try:
            xml = ET.fromstring(raw)
        except ET.ParseError as exc:
            raise ValueError(f"Invalid URDF {path}: {exc}") from exc
        if xml.tag != "robot":
            raise ValueError("Expected robot root")
        _check_motion(xml)
        notes, palette, pending = [], {}, {}
        for mat in xml.findall("material"):
            key = mat.get("name")
            value = _material(mat)
            if key and value:
                if palette.setdefault(key, value) != value:
                    raise ValueError(f"Conflicting material {key}")
        names = [_attr(link, "name") for link in xml.findall("link")]
        if len(set(names)) != len(names):
            raise ValueError("Duplicate link")
        edges, self._joints, self.names = [], {}, []
        for j in xml.findall("joint"):
            name, kind = _attr(j, "name"), _attr(j, "type")
            for key in ("parent", "child", "axis", "limit", "origin", "mimic"):
                if len(j.findall(key)) > 1:
                    raise ValueError(f"Joint {name}: Duplicate URDF {key}")
            if name in self._joints or kind not in ("fixed", "revolute", "continuous", "prismatic"):
                raise ValueError(f"{name}: duplicate or unsupported {kind}. Use external FK")
            child = _attr(j.find("child"), "link")
            edges.append((_attr(j.find("parent"), "link"), child))
            axis = np.array([1., 0, 0])
            m = j.find("mimic")
            if m is not None:
                if kind == "fixed" or (m.text or "").strip() or len(m) or not m.get("joint") or set(m.attrib) - {"joint", "multiplier", "offset"}:
                    raise ValueError(f"Joint {name}: invalid mimic")
                try:
                    pending[name] = (m.get("joint"), float(_vec(m.get("multiplier", "1"), 1)[0]),
                                     float(_vec(m.get("offset", "0"), 1)[0]))
                except ValueError as exc:
                    raise ValueError(f"Joint {name}: mimic {exc}") from exc
            if kind != "fixed":
                if m is None:
                    self.names.append(name)
                if j.find("axis") is not None:
                    try:
                        axis = _vec(_attr(j.find("axis"), "xyz"))
                    except ValueError as exc:
                        raise ValueError(f"Joint {name}: axis {exc}") from exc
                if not 0 < np.linalg.norm(axis) < math.inf:
                    raise ValueError(f"{name}: zero axis")
                axis /= np.linalg.norm(axis)
            limit = j.find("limit")
            bounds = [-math.inf, math.inf]
            if kind in ("revolute", "prismatic") and limit is not None:
                for k, key in enumerate(("lower", "upper")):
                    if key in limit.attrib:
                        try:
                            bounds[k] = _vec(limit.get(key), 1)[0]
                        except ValueError as exc:
                            raise ValueError(f"Joint {name}: limit {key} {exc}") from exc
                if bounds[0] > bounds[1]:
                    raise ValueError(f"{name}: reversed limits")
            self._joints[name] = child, kind, _origin(j.find("origin")), axis, bounds
        self._followers = {}
        while pending:
            ready = [k for k, (src, _, _) in pending.items() if src not in pending]
            if not ready:
                raise ValueError(f"mimic cycle: {list(pending)}")
            for k in ready:
                src, mul, offset = pending.pop(k)
                if (src not in self._joints or self._joints[src][1] == "fixed" or
                        (self._joints[src][1] == "prismatic") != (self._joints[k][1] == "prismatic")):
                    raise ValueError(f"Joint {k}: invalid mimic source or units {src}")
                self._followers[k] = src, mul, offset
        _transmissions(xml, self._joints, self._followers, notes)
        initial = self._joint_poses([0]*len(self.names), self.names, warn=False)
        visuals = []
        for link in xml.findall("link"):
            for index, v in enumerate(link.findall("visual")):
                try:
                    visuals.append(_visual(link.get("name"), v, path.parent, packages, palette, notes, index))
                except (ValueError, OSError) as exc:
                    raise ValueError(f"{link.get('name')} visual: {exc}") from exc
        if notes:
            warnings.warn(" | ".join(notes), stacklevel=3)
        self.preview = not visuals
        super().__init__(viz, edges, set(names), self.preview)
        for link, kind, fields, rgba in visuals:
            add = viz.load_mesh if kind == "mesh" else getattr(viz, "add_"+kind)
            try:
                handle = add(parent=self.links[link], **fields)
                if rgba:
                    viz.set_alpha(handle, float(rgba[3]))
            except Exception as exc:
                raise ValueError(f"{link} {fields.get('source', kind)}: {exc}") from exc
        viz.set_object_transforms(self._items(initial))

    def _joint_poses(self, q, names, warn=True):
        names = list(names)
        for i, name in enumerate(names):
            if name in self._followers:
                raise ValueError(f"Extra mimic follower {name} at column {i}")
            if name not in self.names:
                raise ValueError(f"Unknown joint {name} at column {i}")
            if name in names[:i]:
                raise ValueError(f"Duplicate joint {name} at column {i}")
        for name in self.names:
            if name not in names:
                raise ValueError(f"Missing joint {name}")
        values = np.asarray(q, dtype=float)
        if values.shape != (len(names),):
            if values.ndim == 1 and len(values) < len(names):
                raise ValueError(f"Missing value for joint {names[len(values)]}")
            raise ValueError(f"Expected {len(names)} values in order {names}, got {values.shape}")
        for i, value in enumerate(values):
            if not math.isfinite(value) or abs(value) > np.finfo(np.float32).max.item():
                raise ValueError(f"Nonfinite joint {names[i]} at column {i}")
        by_name = dict(zip(names, values))
        for k, (src, mul, offset) in self._followers.items():
            value = mul * float(by_name[src]) + offset
            if not math.isfinite(value) or abs(value) > np.finfo(np.float32).max.item():
                raise ValueError(f"Joint {k}: mimic overflow from {src}")
            by_name[k] = value
        local = {}
        for name, (child, kind, origin, axis, bounds) in self._joints.items():
            value = by_name.get(name, 0)
            if warn and not bounds[0] <= value <= bounds[1]:
                warnings.warn(f"{name}: {value} exceeds limits {bounds}, kept unchanged", stacklevel=3)
            motion = np.eye(4)
            if kind == "prismatic":
                motion[:3, 3] = axis*value
            elif kind != "fixed":
                motion[:3, :3] = _rotation(axis, value)
            local[child] = origin @ motion
        return local

    def set_joints(self, q, *, names: Sequence[str]) -> None:
        if self._bound:
            raise RuntimeError("Tree already driven by Timeline")
        self.viz.set_object_transforms(self._items(self._joint_poses(q, names)))


def urdf(viz: Viz, path: Union[str, Path], *,
         packages: Optional[Mapping[str, Union[str, Path]]] = None) -> Robot:
    """Load a local robot. Map package names to directories for package:// meshes."""
    return Robot(viz, path, packages=packages)
