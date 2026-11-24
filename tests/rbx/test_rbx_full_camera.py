import json
import os
import subprocess
from pathlib import Path

import pytest

BLENDER = Path(os.environ.get("CF_BLENDER", "/Applications/Blender.app/Contents/MacOS/Blender"))
SRC = Path(__file__).resolve().parents[2] / "src"
STYLE = Path(__file__).resolve().parent / "fixtures" / "style-full.json"

SCRIPT = """
import json
import bpy
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view
from cf.rbx.blender import look
from cf.rbx.blender.shots import make_camera

look.STYLE_PATH = STYLE
scene = bpy.context.scene
scene.render.fps = 30
POINTS = [(0.3, 1.2, 1.4), (-0.9, 0.6, 0.4), (1.1, 2.0, 2.1), (0.0, 0.8, 1.0)]
SHOTS = [
    {"id": "s01", "camera": "medium", "frames": 12, "cast": [],
     "camera_override": {"pos": [0.4, -2.6, 1.3], "rot": [84.0, 0.0, 6.0], "lens": 34.0}},
    {"id": "s02", "camera": "wide", "frames": 12, "cast": []},
]
out = {}
for shot in SHOTS:
    seen = {}
    for key, size in (("vertical", (1080, 1290)), ("vertical_full", (1080, 1920))):
        camera = make_camera(scene, shot, target=(0.0, 1.0, 1.0), aspect=key)
        scene.render.resolution_x, scene.render.resolution_y = size
        rows = []
        for f in (1, 7, 12):
            scene.frame_set(f)
            bpy.context.view_layer.update()
            rows.append([list(world_to_camera_view(scene, camera, Vector(p)))[:2] for p in POINTS])
        seen[key] = rows
    out[shot["id"]] = seen
print("RESULT" + json.dumps(out))
"""


@pytest.mark.skipif(not BLENDER.is_file(), reason="Blender is not installed")
def test_a_point_at_window_ndc_lands_on_the_frame_window_pixel(tmp_path):
    path = tmp_path / "probe.py"
    path.write_text(SCRIPT.replace("STYLE_PATH = STYLE", f"STYLE_PATH = {str(STYLE)!r}"), encoding="utf-8")
    run = subprocess.run([str(BLENDER), "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code",
                          "1", "--python", str(path)], capture_output=True, text=True, timeout=120,
                         env={**os.environ, "PYTHONPATH": str(SRC)})
    assert run.returncode == 0, run.stderr[-2000:]
    result = json.loads(next(line for line in run.stdout.splitlines() if line.startswith("RESULT"))[6:])
    for shot_id in ("s01", "s02"):
        letterbox, full = result[shot_id]["vertical"], result[shot_id]["vertical_full"]
        for window_rows, full_rows in zip(letterbox, full):
            for (u, v), (x, y) in zip(window_rows, full_rows):
                assert x * 1080 == pytest.approx(u * 1080, abs=0.5)
                assert (1 - y) * 1920 == pytest.approx(480 + (1 - v) * 1290, abs=0.5)


BOX_SCRIPT = """
import json
import bpy
from cf.rbx.blender import look
from cf.rbx.blender.look import apply_look
from cf.rbx.blender.shots import head_boxes, make_camera

look.STYLE_PATH = STYLE
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
apply_look(scene, "day", 30, "vertical_full")
bpy.ops.mesh.primitive_cube_add(size=0.4, location=(0.0, 1.0, 1.0))
bpy.context.object.name = "head_a"
bpy.ops.mesh.primitive_cube_add(size=0.4, location=(0.0, -9.0, 1.0))
bpy.context.object.name = "head_behind"
shot = {"id": "s01", "camera": "medium", "frames": 12, "cast": [],
        "impulses": [{"kind": "punch_in", "at": 2}],
        "camera_override": {"pos": [0.0, -3.0, 1.0], "rot": [90.0, 0.0, 0.0], "lens": 30.0}}
camera = make_camera(scene, shot, start=5, aspect="vertical_full")
scene.camera = camera
boxes = head_boxes(scene, camera, {"a": "head_a", "behind": "head_behind"}, 5, 12)
print("RESULT" + json.dumps(boxes))
"""


@pytest.mark.skipif(not BLENDER.is_file(), reason="Blender is not installed")
def test_head_boxes_follow_the_camera_moves_in_canvas_pixels(tmp_path):
    path = tmp_path / "probe.py"
    path.write_text(BOX_SCRIPT.replace("STYLE_PATH = STYLE", f"STYLE_PATH = {str(STYLE)!r}"), encoding="utf-8")
    run = subprocess.run([str(BLENDER), "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code",
                          "1", "--python", str(path)], capture_output=True, text=True, timeout=120,
                         env={**os.environ, "PYTHONPATH": str(SRC)})
    assert run.returncode == 0, run.stderr[-2000:]
    boxes = json.loads(next(line for line in run.stdout.splitlines() if line.startswith("RESULT"))[6:])
    assert boxes["behind"] == [None] * 12
    first, last = boxes["a"][0], boxes["a"][11]
    for x0, y0, x1, y1 in (first, last):
        assert (x0 + x1) / 2 == pytest.approx(540, abs=0.5)
        assert (y0 + y1) / 2 == pytest.approx(480 + 645, abs=1.0)
    assert (last[2] - last[0]) / (first[2] - first[0]) == pytest.approx(1.35, rel=0.01)


CLIP_SCRIPT = """
import json
import bpy
from cf.rbx.blender import look
from cf.rbx.blender.look import apply_look
from cf.rbx.blender.shots import head_boxes_cut, make_camera

look.STYLE_PATH = STYLE
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
apply_look(scene, "day", 30, "vertical_full")
for name, location, size in (("off_left", (-9.0, 1.0, 1.0), 0.4), ("near", (0.05, -3.0, 0.95), 0.4),
                             ("hair_a", (0.0, 1.0, 1.3), 0.3), ("face_a", (0.0, 1.0, 1.0), 0.3)):
    bpy.ops.mesh.primitive_cube_add(size=size, location=location)
    bpy.context.object.name = name
shot = {"id": "s01", "camera": "wide", "frames": 3, "cast": [],
        "camera_override": {"pos": [0.0, -3.0, 1.0], "rot": [90.0, 0.0, 0.0], "lens": 30.0}}
camera = make_camera(scene, shot, start=0, aspect="vertical_full")
scene.camera = camera
boxes, cut = head_boxes_cut(scene, camera, {"off": "off_left", "near": "near", "a": ("face_a", "hair_a"),
                                           "face": "face_a"}, 0, 3)
print("RESULT" + json.dumps({"boxes": boxes, "cut": cut}))
"""


@pytest.mark.skipif(not BLENDER.is_file(), reason="Blender is not installed")
def test_head_boxes_drop_heads_off_the_canvas_clip_and_mark_cut_heads_and_join_head_parts(tmp_path):
    path = tmp_path / "probe.py"
    path.write_text(CLIP_SCRIPT.replace("STYLE_PATH = STYLE", f"STYLE_PATH = {str(STYLE)!r}"), encoding="utf-8")
    run = subprocess.run([str(BLENDER), "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code",
                          "1", "--python", str(path)], capture_output=True, text=True, timeout=120,
                         env={**os.environ, "PYTHONPATH": str(SRC)})
    assert run.returncode == 0, run.stderr[-2000:]
    result = json.loads(next(line for line in run.stdout.splitlines() if line.startswith("RESULT"))[6:])
    boxes = result["boxes"]
    assert result["cut"] == {"off": [], "near": [0, 1, 2], "a": [], "face": []}
    assert boxes["off"] == [None] * 3
    for x0, y0, x1, y1 in boxes["near"]:
        assert 0 <= x0 < x1 <= 1080 and 0 <= y0 < y1 <= 1920
    joined, face = boxes["a"][0], boxes["face"][0]
    assert joined[1] < face[1] and joined[3] == pytest.approx(face[3])


PARTS_SCRIPT = """
import json
import bpy
from cf.rbx.blender.cast import Character, head_parts

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.object.armature_add()
rig = bpy.context.object
bpy.ops.object.mode_set(mode="EDIT")
rig.data.edit_bones[0].name = "mixamorig:Head"
spine = rig.data.edit_bones.new("mixamorig:Spine2")
spine.head, spine.tail = (0, 0, -1), (0, 0, 0)
bpy.ops.object.mode_set(mode="OBJECT")
names = []
for name, group in (("head", "mixamorig:Head"), ("hair", "mixamorig:Head"), ("torso", "mixamorig:Spine2"),
                    ("bun", None), ("watch", None)):
    bpy.ops.mesh.primitive_cube_add(size=0.2)
    obj = bpy.context.object
    obj.name = name
    names.append(name)
    if group:
        vg = obj.vertex_groups.new(name=group)
        vg.add(range(len(obj.data.vertices)), 1.0, "REPLACE")
    elif name == "bun":
        obj.parent, obj.parent_type, obj.parent_bone = rig, "BONE", "mixamorig:Head"
    else:
        obj.parent, obj.parent_type, obj.parent_bone = rig, "BONE", "mixamorig:Spine2"
character = Character("mom", "mom", "root", rig.name, "head", tuple(names))
print("RESULT" + json.dumps(list(head_parts(character))))
"""


@pytest.mark.skipif(not BLENDER.is_file(), reason="Blender is not installed")
def test_head_parts_are_the_head_and_the_meshes_on_the_head_bone(tmp_path):
    path = tmp_path / "probe.py"
    path.write_text(PARTS_SCRIPT, encoding="utf-8")
    run = subprocess.run([str(BLENDER), "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code",
                          "1", "--python", str(path)], capture_output=True, text=True, timeout=120,
                         env={**os.environ, "PYTHONPATH": str(SRC)})
    assert run.returncode == 0, run.stderr[-2000:]
    parts = json.loads(next(line for line in run.stdout.splitlines() if line.startswith("RESULT"))[6:])
    assert parts == ["head", "hair", "bun"]
