"""Generate small URDF contract cases from repository-owned synthetic shapes."""
from pathlib import Path
import shutil
import sys

root = Path(sys.argv[1])
dest = Path(sys.argv[2])
dest.mkdir(exist_ok=True)
src = root/"data/models/sample_robot/meshes"
for folder, ext in [("visual", "dae"), ("collision", "stl")]:
    shutil.copyfile(src/folder/f"link_1.{ext}", dest/f"link 1.{ext}")
model = (root/"examples/tools/data/two_link.urdf").read_text()
mesh = """<robot name="m"><link name="mesh">
<visual><geometry><mesh filename="link 1.stl" scale="2 1 1"/></geometry></visual>
<visual><origin xyz=".5 0 0"/><geometry><mesh filename="link 1.dae" scale="1 2 1"/></geometry></visual>
</link></robot>"""
cases = {
    "two_link": model,
    "mesh": mesh,
    "missing": mesh.replace("link 1.dae", "absent.dae"),
    "duplicate": model.replace('name="lower"', 'name="upper"'),
    "cycle": model.replace('parent link="base"', 'parent link="tool0"'),
    "mimic": model.replace('<axis xyz="0 0 1"/>', '<mimic joint="elbow"/>'),
    "bad": model.replace("continuous", "floating"),
    "slide": """<robot name="s"><link name="fixture"/><link name="slider"/>
<joint name="q" type="prismatic"><parent link="fixture"/><child link="slider"/>
<origin xyz="0 0 .1" rpy="0 0 1.57079632679"/><axis xyz="2 0 0"/>
<limit lower="0" upper=".2"/></joint></robot>""",
}
for key, value in cases.items():
    (dest/f"{key}.urdf").write_text(value)
