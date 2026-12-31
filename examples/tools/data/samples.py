"""Offline recipe for the supplied synthetic recordings. Python + NumPy, no SDK."""
import csv
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
import numpy as np


def matrix(xyz, angles):
    transform = np.eye(4)
    transform[:3, 3] = xyz
    for k, angle in enumerate(angles):
        i, j = (k+1) % 3, (k+2) % 3
        c, s = np.cos(angle), np.sin(angle)
        transform[[i,j], :3] = np.array([[c,-s],[s,c]]) @ transform[[i,j], :3]
    return transform


def frames(robot, values):
    # These two pinned models use positive basis axes. Compose parent before child.
    world = {link.get("name"): np.eye(4) for link in robot.findall("link")}
    for joint in robot.findall("joint"):
        base = joint.find("origin")
        if base is None: base = ET.Element("origin")
        pose = matrix(*[np.fromstring(base.get(key, "0 0 0"), sep=" ") for key in ("xyz", "rpy")])
        if joint.get("type") != "fixed":
            source = joint.find("mimic")
            q = values[joint.get("name") if source is None else source.get("joint")]
            axis = np.fromstring(joint.find("axis").get("xyz"), sep=" ")
            assert np.count_nonzero(axis) == 1
            motion = matrix(axis*q, [0]*3) if joint.get("type") == "prismatic" else matrix([0]*3, axis*q)
            pose = pose @ motion
        world[joint.find("child").get("link")] = world[joint.find("parent").get("link")] @ pose
    return world


def smooth(x):
    return .5 - .5*np.cos(np.pi*np.clip(x, 0, 1))


def record(key, path):
    robot = ET.parse(path)
    names = [j.get("name") for j in robot.findall("joint") if j.get("type") != "fixed" and j.find("mimic") is None]
    with open(key+".csv", "x", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["time_s", *names] + (["hand_z_m"] if key=="g1" else []))
        for i in range(101):
            if key == "fr3":
                home = np.array([-.13,-.62,.04,-2.1,.06,1.5,1.76])
                stop = np.array([.06,-.37,.05,-2.14,.12,1.78,1.94])
                finger = .03-.02*(smooth((i-35)/25)-smooth((i-70)/25))
                row = [*(home+(stop-home)*smooth(i/30)), finger]
            else:
                reach = smooth(i/50) if i<=50 else smooth((100-i)/50)
                q = dict(hip_pitch=-.21, knee=.4, ankle_pitch=-.19, shoulder_pitch=.16,
                         shoulder_roll=.23, elbow=.32, waist_yaw=-.19*reach)
                values = {n:q.get(n.replace("right_","").replace("left_","").removesuffix("_joint"),0) for n in names}
                values.update(right_shoulder_pitch_joint=.16-1.54*reach,
                              right_shoulder_roll_joint=-.30-.44*reach, right_elbow_joint=.32-.58*reach)
                row = [*values.values(), frames(robot, values)["right_rubber_hand"][2,3]]
            for name,x in zip(names,row):
                lim=robot.find(f"joint[@name='{name}']/limit")
                assert float(lim.get("lower"))<=x<=float(lim.get("upper")), (name,x)
            writer.writerow([i/25, *(round(float(x),9) for x in row)])


if __name__ == "__main__":
    record("fr3", sys.argv[1])
    record("g1", sys.argv[2])
