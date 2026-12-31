"""Rigid tree preview. A transform maps child coordinates into its parent."""
from typing import Iterable, Literal, Tuple

import numpy as np
from frameviz import Viz


def _rigid(x):
    a = np.asarray(x, dtype=float)
    if (a.shape != (4, 4) or not np.isfinite(a).all() or
            not np.allclose(a[3], [0, 0, 0, 1]) or
            not np.allclose(a[:3, :3].T @ a[:3, :3], np.eye(3), atol=1e-6, rtol=0)
            or np.linalg.det(a[:3, :3]) < 0):
        raise ValueError("Expected a finite rigid 4 × 4 transform")
    return a


def _pose(a):
    # Compute the largest quaternion component first, including half turns.
    r = a[:3, :3]
    q = np.empty(4)
    k = int(np.argmax([*np.diag(r), r.trace()]))
    if k == 3:
        q[3] = np.sqrt(1+r.trace()) / 2
        for i in range(3):
            j, l = (i+1) % 3, (i+2) % 3
            q[i] = (r[l, j]-r[j, l]) / (4*q[3])
    else:
        j, l = (k+1) % 3, (k+2) % 3
        q[k] = np.sqrt(1+2*r[k, k]-r.trace()) / 2
        q[j] = (r[k, j]+r[j, k]) / (4*q[k])
        q[l] = (r[k, l]+r[l, k]) / (4*q[k])
        q[3] = (r[l, j]-r[j, l]) / (4*q[k])
    return dict(position=a[:3, 3], quaternion=q)


def _tree(edges, names):
    parent = {}
    for a, b in edges:
        if not a or not b or a == b or b in parent or a not in names or b not in names:
            raise ValueError(f"Invalid edge or multiple parents: {a} -> {b}")
        parent[b] = a
    roots = names - parent.keys()
    if len(roots) != 1 or not all(names):
        raise ValueError("Expected one nonempty root")
    order = list(roots)
    for node in order:
        order.extend(b for b, a in parent.items() if a == node)
    if len(order) != len(names):
        raise ValueError("Cycle or disconnected links")
    return parent, order


class Skeleton:
    def __init__(self, viz, edges, names, preview=True):
        self.parents, order = _tree(edges, names)
        self.viz, self.links, self._bars = viz, {}, {}
        self.preview = preview
        self._bound = False
        for name in order:
            parent = self.links.get(self.parents.get(name))
            h = self.links[name] = viz.add_node(parent=parent, name=name)
            if preview:
                viz.add_axes(parent=h, length=.065, radius=.002)
                if parent:
                    self._bars[name] = viz.add_box([.009, .009, 1], parent=parent,
                                                   geometry_scale=[1, 1, 1e-7], color="#539cc1")

    def _items(self, local):
        items = []
        for name, x in local.items():
            items.append(dict(handle=self.links[name], **_pose(x)))
            if name in self._bars:
                offset = x[:3, 3]
                length = np.linalg.norm(offset)
                v = offset/length if length else np.array([0., 0., 1.])
                q = np.array([-v[1], v[0], 0, 1+v[2]])
                q = q/np.linalg.norm(q) if np.linalg.norm(q) > 1e-9 else [1, 0, 0, 0]
                items.append(dict(handle=self._bars[name], position=offset/2,
                                  quaternion=q, geometry_scale=[1, 1, max(length, 1e-7)]))
        return items

    def _poses(self, poses, space):
        if space not in ("world", "local"):
            raise ValueError("Expected world or local")
        missing, extra = self.links.keys() - poses.keys(), poses.keys() - self.links.keys()
        if missing or extra:
            raise ValueError(f"Missing poses {sorted(missing)}, unknown poses {sorted(extra)}")
        rigid = {}
        for name, value in poses.items():
            try:
                rigid[name] = _rigid(value)
            except (ValueError, TypeError, OverflowError) as exc:
                raise ValueError(f"Pose {name}: {exc}") from exc
        if space == "world":
            # Always use the parent from this sample, even for unordered inputs.
            return {k: np.linalg.inv(rigid[self.parents[k]]) @ v if k in self.parents else v
                    for k, v in rigid.items()}
        return rigid

    def set_poses(self, poses, *, space: Literal["local", "world"]) -> None:
        if self._bound:
            raise RuntimeError("Tree already driven by Timeline")
        self.viz.set_object_transforms(self._items(self._poses(poses, space)))


def skeleton(viz: Viz, edges: Iterable[Tuple[str, str]]) -> Skeleton:
    """Create a named tree from (parent, child) pairs for external poses."""
    edges = list(edges)
    return Skeleton(viz, edges, {key for edge in edges for key in edge})
