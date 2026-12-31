"""Prepare one pinned robot lab from a local upstream checkout. Python 3.9+, no network."""
import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

import runpy

checked = runpy.run_path(str(Path(__file__).with_name("prepare.py")))["checked"]


def split_mesh(raw, target, stem):
    """Keep whole geometry groups and their bindings under the per-mesh limit."""
    root = ET.fromstring(raw)
    ET.register_namespace("", root.tag[1:].split("}")[0])
    parts = [[], []]
    sizes = [0, 0]
    groups = root.findall(".//{*}geometry")
    for group in sorted(groups, key=lambda g: len(ET.tostring(g)), reverse=True):
        i = sizes.index(min(sizes))
        parts[i].append(group.attrib["id"])
        sizes[i] += len(ET.tostring(group))

    files = []
    for i, ids in enumerate(parts):
        part = deepcopy(root)
        for parent in part.iter():
            for child in list(parent):
                if child.tag.endswith("}geometry") and child.attrib["id"] not in ids:
                    parent.remove(child)
                elif child.tag.endswith("}instance_geometry") and child.attrib["url"][1:] not in ids:
                    parent.remove(child)
        filename = f"{stem}-{i}.dae"
        header = raw[:raw.index(b"<COLLADA")]
        note = b"<!-- Modified: same-frame geometry subset for FrameViz -->\n"
        (target / filename).write_bytes(header + note + ET.tostring(part))
        files.append(filename)
    return files


def fr3(files, target):
    """Generate the fixed, visual-only FR3 and white hand layout used by the lesson."""
    import re

    def numeric_blocks(name):
        # Only these two hash-checked YAML files, never evaluate external xacro.
        data = files[f"robots/fr3/{name}.yaml"].decode("utf-8")
        return [dict(re.findall(r"^    (\w+):\s+([-0-9.]+)", block.split("  position_based")[0], re.M))
                for block in re.split(r"joint[0-9]:", data)[1:]]

    robot = ET.Element("robot", name="fr3")

    def link(name, paths=()):
        node = ET.SubElement(robot, "link", name="fr3_" + name)
        for path in paths:
            visual = ET.SubElement(node, "visual")
            ET.SubElement(ET.SubElement(visual, "geometry"), "mesh", filename=path)

    def joint(name, parent, child, xyz, rpy="0 0 0", kind="fixed", limit=None):
        node = ET.SubElement(robot, "joint", name="fr3_" + name, type=kind)
        ET.SubElement(node, "parent", link="fr3_" + parent)
        ET.SubElement(node, "child", link="fr3_" + child)
        ET.SubElement(node, "origin", xyz=xyz, rpy=rpy)
        if limit:
            ET.SubElement(node, "axis", xyz="0 0 1" if kind == "revolute" else "0 1 0")
            ET.SubElement(node, "limit", **limit)
        return node

    (target / "NOTICE").write_bytes(files["NOTICE"])
    for i in range(8):
        stem = f"link{i}"
        mesh = stem + ".dae"
        raw = files["meshes/robots/fr3/visual/" + mesh]
        if len(raw) > 4 * 1024**2:
            link(stem, split_mesh(raw, target, stem))
        else:
            (target / mesh).write_bytes(raw)
            link(stem, [mesh])
    link("link8")
    limits = numeric_blocks("joint_limits")
    for i, origin in enumerate(numeric_blocks("kinematics")):
        xyz = " ".join(origin[k] for k in ("x", "y", "z"))
        rpy = " ".join(origin[k] for k in ("roll", "pitch", "yaw"))
        joint(f"joint{i+1}", f"link{i}", f"link{i+1}", xyz, rpy,
              "revolute" if i < 7 else "fixed", limits[i] if i < 7 else None)
    ET.indent(robot)
    ET.ElementTree(robot).write(target / "arm.urdf")
    for name in ("hand.dae", "finger.dae"):
        (target / name).write_bytes(files["meshes/robot_ee/franka_hand_white/visual/" + name])
    link("hand", ["hand.dae"])
    link("hand_tcp")
    joint("hand_joint", "link8", "hand", "0 0 0", "0 0 -0.7853981633974483")
    joint("hand_tcp_joint", "hand", "hand_tcp", "0 0 0.1034")
    for i, name in enumerate(("leftfinger", "rightfinger")):
        link(name, ["finger.dae"])
        finger = joint(f"finger_joint{i+1}", "hand", name, "0 0 0.0584",
                       "0 0 3.141592653589793" if i else "0 0 0", "prismatic",
                       dict(lower="0", upper="0.04", velocity="0.2", effort="100"))
        if i:
            ET.SubElement(finger, "mimic", joint="fr3_finger_joint1")
    ET.indent(robot)
    ET.ElementTree(robot).write(target / "fr3.urdf")
    return ("Franka Robotics GmbH, frankarobotics/franka_description. Modified: visual-only fixed FR3 "
            "description, geometry groups split on links 0,6,7. Hand white. See LICENSE and NOTICE.")


def prepare(name, source, cache):
    spec = json.loads(Path(__file__).with_name("models.json").read_text(encoding="utf-8"))[name]
    upstream = spec["upstream"]
    dest = cache / (name + "-" + spec["sha"])
    if dest.exists() or dest.is_symlink():
        return checked(dest, spec).parent

    files = {}
    for rel, digest in upstream["files"].items():
        path = source / rel
        if path.is_symlink() or not path.is_file() or source.resolve() not in path.resolve().parents:
            raise ValueError(f"Missing or invalid input {path}. Use the extracted repository root.")
        raw = path.read_bytes()
        if sha256(raw).hexdigest() != digest:
            raise ValueError(f"Wrong input {path}. Check revision {upstream['revision']} and line endings.")
        files[rel] = raw

    cache.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=cache) as temporary:
        stage = Path(temporary) / "model"
        stage.mkdir()
        (stage / "LICENSE").write_bytes(files["LICENSE"])
        if name == "fr3":
            note = fr3(files, stage)
        else:
            for rel, body in files.items():
                if rel.startswith("robots/g1_description/"):
                    path = stage / rel.removeprefix("robots/g1_description/")
                    path.parent.mkdir(exist_ok=True)
                    path.write_bytes(body)
            note = "Unitree Robotics, unitreerobotics/unitree_ros. Unchanged G1 description and referenced meshes."
        note += "\n" + upstream["revision"] + "\nLocal evaluation only. No endorsement.\n"
        (stage / "SOURCE.txt").write_bytes(note.encode("utf-8"))
        checked(stage, spec)
        try:
            stage.rename(dest)
        except OSError:
            if not dest.exists():
                raise
    return checked(dest, spec).parent


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", choices=["fr3", "g1"])
    parser.add_argument("source", type=Path, help="Extracted upstream repository root")
    parser.add_argument("--cache", type=Path, default=Path.home()/".cache/frameviz-models")
    args = parser.parse_args()
    try:
        print(prepare(args.model, args.source, args.cache))
    except (OSError, ValueError) as error:
        parser.error(str(error))
