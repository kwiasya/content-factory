"""Run this same file inside factory-startup Blender to build the town and list its coplanar overlaps."""

import json
import os
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

MIN_GAP_M = 0.004
MIN_AREA_M2 = 0.005


def _clip(subject, a, b):
    out = []
    for i, p in enumerate(subject):
        q = subject[(i + 1) % len(subject)]
        side_p = (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])
        side_q = (b[0] - a[0]) * (q[1] - a[1]) - (b[1] - a[1]) * (q[0] - a[0])
        if side_p >= 0:
            out.append(p)
        if (side_p >= 0) != (side_q >= 0):
            t = side_p / (side_p - side_q)
            out.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
    return out


def _area(poly):
    return sum(poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1]
               for i in range(len(poly))) / 2


def _overlap(p, q):
    p = p if _area(p) >= 0 else p[::-1]
    q = q if _area(q) >= 0 else q[::-1]
    for i in range(len(q)):
        p = _clip(p, q[i], q[(i + 1) % len(q)])
        if len(p) < 3:
            return 0.0
    return _area(p)


def _faces(scene):
    layer = scene.view_layers[0]
    layer.update()
    for obj in scene.objects:
        if obj.type != "MESH" or obj.hide_render or not obj.visible_get(view_layer=layer):
            continue
        evaluated = obj.evaluated_get(layer.depsgraph)
        mesh = evaluated.to_mesh()
        matrix = evaluated.matrix_world
        normal_matrix = matrix.to_3x3().inverted().transposed()
        for polygon in mesh.polygons:
            normal = (normal_matrix @ polygon.normal).normalized()
            if normal.z < -0.5:
                continue
            slot = obj.material_slots[polygon.material_index] if obj.material_slots else None
            yield obj.name, slot.material.name if slot and slot.material else None, \
                [matrix @ mesh.vertices[v].co for v in polygon.vertices], normal
        evaluated.to_mesh_clear()


def coplanar_overlaps(scene):
    """Faces of different materials facing the same way closer than MIN_GAP_M and sharing more than MIN_AREA_M2.

    Faces turned down are left out: they rest on what is below them and no camera looks up at them."""
    planes = defaultdict(list)
    for name, material, points, normal in _faces(scene):
        planes[tuple(round(c, 3) for c in normal)].append((normal.dot(points[0]), name, material, points, normal))
    found = []
    for faces in planes.values():
        faces.sort(key=lambda face: face[0])
        u = faces[0][4].orthogonal().normalized()
        w = faces[0][4].cross(u)
        for i, (d, name, material, points, _) in enumerate(faces):
            for d2, name2, material2, points2, _ in faces[i + 1:]:
                if d2 - d >= MIN_GAP_M:
                    break
                if material2 == material:
                    continue
                shared = _overlap([(p.dot(u), p.dot(w)) for p in points], [(p.dot(u), p.dot(w)) for p in points2])
                if shared > MIN_AREA_M2:
                    found.append([name, material, name2, material2, round(d, 4), round(shared, 4)])
    return found


def _build_and_scan(out):
    import bpy
    from tempfile import TemporaryDirectory

    from cf.rbx.blender import town

    with TemporaryDirectory() as folder:
        town.TownBuilder(Path(folder)).package()
        found = {scene.name: coplanar_overlaps(scene) for scene in bpy.data.scenes}
    Path(out).write_text(json.dumps(found))


def test_no_two_town_faces_of_different_paint_share_a_plane(tmp_path):
    import pytest

    from cf.rbx.blender import house, town

    blender = Path(os.environ.get("CF_BLENDER", "/Applications/Blender.app/Contents/MacOS/Blender"))
    if not blender.is_file():
        pytest.skip("Blender is not installed")
    if not (town.SKY.is_file() and house.FURNITURE.is_dir()):
        pytest.skip("asset library downloads not on this machine")
    out = tmp_path / "overlaps.json"
    run = subprocess.run(
        [str(blender), "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code", "1",
         "--python", __file__, "--", str(out)],
        env={**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[2] / "src")},
        capture_output=True, text=True, timeout=900,
    )
    assert run.returncode == 0, run.stdout[-2000:] + run.stderr[-2000:]
    found = json.loads(out.read_text())
    assert set(found) == {f"town.{room}" for room in town.ROOMS}
    assert {scene: pairs for scene, pairs in found.items() if pairs} == {}


if __name__ == "__main__":
    _build_and_scan(sys.argv[-1])
