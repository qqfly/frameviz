#!/usr/bin/env python3
"""Generate small, synthetic MIT fixtures. They are not a real robot model."""
from pathlib import Path
import math
import struct
ROOT=Path(__file__).resolve().parents[1]

def arm(root):
    # Dimensions in millimetres, in each link's local FK frame.
    # pt converts once to metres. Simplified STL omits trim.
    for d in ('visual', 'collision'):
        (root / d).mkdir(parents=True, exist_ok=True)
    steel = '0.075 0.12 0.21'
    white = '0.72 0.82 0.93'
    blue = '0.015 0.28 0.81'
    amber = '1 0.29 0.035'
    for j in range(7):
        name = 'base_link' if not j else f'link_{j}'

        def make(low):
            parts = {}

            def c(axis, a, b, r, color, R=None, x=0, y=0, z=0, N=None):
                n = N or (10 if low else 40)

                def pt(i, t, s):
                    u = s * math.cos(math.tau * i / n + math.pi / n)
                    v = s * math.sin(math.tau * i / n + math.pi / n)
                    xyz = {'x': (t, u, v), 'y': (v, t, u), 'z': (u, v, t)}[axis]
                    return tuple((round((q + p) * 0.001, 7) for p, q in zip((x, y, z), xyz)))
                part = parts.setdefault(color, [])
                for i in range(n):
                    A, B = (pt(i, a, r), pt(i + 1, a, r))
                    C, D = (pt(i + 1, b, R or r), pt(i, b, R or r))
                    part.extend([(A, B, C), (A, C, D), (pt(0, a, 0), B, A), (pt(0, b, 0), D, C)])

            def cap(z, r):
                c('y', -r, r, r, blue, z=z)
                if not low:
                    for side in (-1, 1):
                        c('y', -10, 10, r * 0.77, steel, y=side * r, z=z)
                        c('y', -11, 11, r * 0.58, white, y=side * r, z=z)
                        c('y', -12, 12, r * 0.26, blue, y=side * r, z=z)
            if j == 0:
                c('z', 0, 45, 184, steel)
                c('z', 45, 212, 155, white, 112)
                c('z', 212, 243, 115, steel)
                if not low:
                    c('z', 178, 190, 126, blue)
                    for k in range(8):
                        c('z', 45, 55, 10, steel, x=167 * math.cos(k * math.pi / 4), y=167 * math.sin(k * math.pi / 4), N=6)
            if j == 1:
                c('z', -156, 0, 113, blue, 85)
                if not low:
                    c('z', -139, -125, 113, amber)
                cap(0, 90)
            if j == 2:
                c('z', 0, 448, 75, white, 60)
                if not low:
                    c('z', 115, 137, 75, blue, 74)
                    c('z', 144, 153, 73, steel)
                    c('z', 292, 355, 67, blue, 65)
            if j == 3:
                cap(0, 78)
                c('x', 0, 95, 55, white, z=42)
            if j == 4:
                c('x', 95, 133, 58, steel, z=0)
                c('x', 133, 451, 57, white, 41)
                if not low:
                    c('x', 149, 174, 58, blue)
                    c('x', 357, 370, 48, blue)
            if j == 5:
                cap(0, 49)
                c('x', 0, 82, 38, steel)
            if j == 6:
                c('x', 0, 36, 46, amber)
                c('x', 36, 60, 45, steel, 40)
                for y in [-25, 25]:
                    c('x', 55, 135, 17, amber, 12, y=y, N=4)
            return parts
        parts = make(False)

        def fmt(x):
            return ' '.join(map(str, x))
        effects = mats = geos = nodes = ''
        for i, (color, tris) in enumerate(parts.items()):
            points = [p for tri in tris for p in tri]
            n = len(points)
            coords = fmt((q for p in points for q in p))
            effects += f'<effect id="e{i}"><profile_COMMON><technique sid="common"><lambert><diffuse><color>{color} 1</color></diffuse></lambert></technique></profile_COMMON></effect>'
            mats += f'<material id="m{i}"><instance_effect url="#e{i}"/></material>'
            geos += f'<geometry id="g{i}"><mesh><source id="p{i}"><float_array id="a{i}" count="{3 * n}">{coords}</float_array><technique_common><accessor source="#a{i}" count="{n}" stride="3"><param name="X" type="float"/><param name="Y" type="float"/><param name="Z" type="float"/></accessor></technique_common></source><vertices id="v{i}"><input semantic="POSITION" source="#p{i}"/></vertices><triangles material="mat" count="{len(tris)}"><input semantic="VERTEX" source="#v{i}" offset="0"/><p>{fmt(range(n))}</p></triangles></mesh></geometry>'
            nodes += f'<node id="l{i}"><instance_geometry url="#g{i}"><bind_material><technique_common><instance_material symbol="mat" target="#m{i}"/></technique_common></bind_material></instance_geometry></node>'
        (root / 'visual' / (name + '.dae')).write_text(f'<COLLADA xmlns="http://www.collada.org/2005/11/COLLADASchema" version="1.4.1"><asset><created>2026-12-23T00:00:00Z</created><modified>2026-12-23T00:00:00Z</modified><unit meter="1" name="meter"/><up_axis>Z_UP</up_axis></asset><library_effects>{effects}</library_effects><library_materials>{mats}</library_materials><library_geometries>{geos}</library_geometries><library_visual_scenes><visual_scene id="scene">{nodes}</visual_scene></library_visual_scenes><scene><instance_visual_scene url="#scene"/></scene></COLLADA>')
        tris = sum(make(True).values(), [])
        with (root / 'collision' / (name + '.stl')).open('wb') as f:
            f.write(bytes(80) + struct.pack('<I', len(tris)))
            for a, b, d in tris:
                u = [i - k for i, k in zip(b, a)]
                v = [i - k for i, k in zip(d, a)]
                norm = [u[t - 2] * v[t - 1] - u[t - 1] * v[t - 2] for t in range(3)]
                f.write(struct.pack('<12fH', *(i / math.hypot(*norm) for i in norm), *a, *b, *d, 0))

def main():
 arm(ROOT / 'data/models/sample_robot/meshes')
 points=ROOT/'data/models/pointcloud/synthetic_cloud.pcd';points.parent.mkdir(parents=True,exist_ok=True)
 points.write_text('''# Synthetic fixture, Copyright (c) 2026 qqfly, MIT
VERSION .7
FIELDS x y z
SIZE 4 4 4
TYPE F F F
COUNT 1 1 1
WIDTH 1000
HEIGHT 1
VIEWPOINT 0 0 0 1 0 0 0
POINTS 1000
DATA ascii
'''+''.join(f'{(i%10)/10:.1f} {((i//10)%10)/10:.1f} {(i//100)/10:.1f}\n' for i in range(1000)))
 (ROOT/'data/README.md').write_text('# Synthetic fixtures\n\nGenerated by `python3 scripts/generate_samples.py`; MIT, copyright 2026 qqfly. No measurements, real point clouds, or manufacturer robot meshes. The sample_robot uses metres, six fixed joint frames and matching visual DAE / simplified STL meshes. It demonstrates forward kinematics only. It does not parse arbitrary URDFs, test collisions or model physical dynamics.\n')
if __name__=='__main__':main()
