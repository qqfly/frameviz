# Interaction

In the standard Viewer, press **H** to open or close shortcut help when shortcuts are enabled.

Cameras, picking settings and Gizmos belong to a View. Moving a 3D object changes it in every View of the same Scene. Clicking or dragging it only triggers that View's input callbacks by default.

To handle picks across Views of the same Scene, use `viz.on_pick(handler, scope="scene")` in Python or `viz->onPick(handler, frameviz::EventScope::Scene)` in C++. The same choice applies to transforms and `key_down`. Two pages showing one View share its inputs. Widget changes are scene-wide.

When replacing a point cloud or moving instances, match the event's `handle` and `data_seq` to the input array before using `point_index` or `instance_index`. A stale index can refer to a different point in the next batch. See [Inspect](INSPECT.md#动态几何).

Instance updates of the same size reuse the current object. Resizing transfers current material, alpha, pose, visibility, buffer references, and the live Gizmo target. A model handle may exist while the Viewer is still loading it. Query `get_model_status` on the original View. A ready model can still be hidden, clipped or covered.

Acceptance must include real pointer interaction and the resulting authoritative Host state. Calling the same callback programmatically is a useful separate check, but does not prove mouse hit testing or native input behavior.
