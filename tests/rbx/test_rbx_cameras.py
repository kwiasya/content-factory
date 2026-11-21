import json
import os
import subprocess
from pathlib import Path

import pytest

BLENDER = Path(os.environ.get("CF_BLENDER", "/Applications/Blender.app/Contents/MacOS/Blender"))
SRC = Path(__file__).resolve().parents[2] / "src"

FACE_SCRIPT = """
import json, math
import bpy
from cf.rbx.blender.shots import make_camera

scene = bpy.context.scene
bpy.ops.mesh.primitive_cube_add(size=1, location=(0.0, 0.55, 1.5), scale=(0.3, 0.1, 1.0))
bpy.context.object.name = "pillar"
shot = {"id": "s01", "camera": "face_xcu", "subject": "big_bro", "frames": 10,
        "cast": [{"role": "big_bro", "mark": "center"}]}
camera = make_camera(scene, shot, heads={"big_bro": (0.0, 0.0, 1.2)}, facings={"big_bro": 0.0},
                     faces={"big_bro": (0.0, 0.0, 1.5)}, pitches={"big_bro": -0.24}, solid={"pillar"})
x, y = camera.location.x, camera.location.y
print("RESULT" + json.dumps({"yaw": math.degrees(math.atan2(abs(x), y)), "distance": math.hypot(x, y)}))
"""

POV_SCRIPT = """
import json, math
import bpy
from mathutils import Vector
from cf.rbx.blender.shots import pov_framing

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.resolution_x, scene.render.resolution_y = 1080, 1500
joints = JOINTS
data = bpy.data.armatures.new("rig")
rig = bpy.data.objects.new("rig", data)
scene.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
for name, (head, tail) in joints.items():
    bone = data.edit_bones.new(name)
    bone.head, bone.tail = head, tail
bpy.ops.object.mode_set(mode="OBJECT")
for index, (location, scale) in enumerate(BOXES):
    bpy.ops.mesh.primitive_cube_add(size=1, location=location, scale=scale)
    bpy.context.object.name = f"cabinet_{index}"
prop = bpy.data.objects.new("prop.burger", None)
scene.collection.objects.link(prop)
bpy.ops.mesh.primitive_cube_add(size=0.1, location=PROP)
burger = bpy.context.object
burger.parent = prop
eye = {"location": EYE, "target": (0.0, 0.9, 0.38), "lens": 32}
plan = pov_framing(scene, eye, rig, [prop], 0, 6, {f"cabinet_{i}" for i in range(len(BOXES))}, name="s99")
camera = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
scene.collection.objects.link(camera)
camera.data.sensor_fit, camera.data.sensor_height, camera.data.lens = "VERTICAL", 36, plan["lens"]
camera.location, camera.rotation_euler = plan["location"], plan["rotation"]
bpy.context.view_layer.update()
from bpy_extras.object_utils import world_to_camera_view
seen = lambda p: list(world_to_camera_view(scene, camera, Vector(p)))
depsgraph = bpy.context.evaluated_depsgraph_get()
origin = camera.matrix_world.translation
target = Vector(PROP)
hit = scene.ray_cast(depsgraph, origin, (target - origin).normalized(), distance=(target - origin).length - 0.08)
print("RESULT" + json.dumps({"hands": [seen(joints[n][0]) for n in ("mixamorig:LeftHand", "mixamorig:RightHand")],
                             "forearms": [seen(Vector(joints[h][0]).lerp(Vector(joints[a][0]), 0.3)) for a, h in
                                          (("mixamorig:LeftArm", "mixamorig:LeftHand"),
                                           ("mixamorig:RightArm", "mixamorig:RightHand"))],
                             "prop": seen(target), "blocked": hit[0] and hit[4] != burger,
                             "down": math.degrees(math.asin(-(camera.matrix_world.to_3x3() @ Vector((0, 0, -1))).z))}))
"""


LOW_SHELF = {
    "JOINTS": {"mixamorig:Head": ((0, 0, 1.25), (0, 0, 1.45)),
               "mixamorig:LeftArm": ((0.2, 0, 1.0), (0.2, 0.3, 0.7)),
               "mixamorig:RightArm": ((-0.2, 0, 1.0), (-0.2, 0.3, 0.7)),
               "mixamorig:LeftHand": ((0.15, 0.55, 0.38), (0.15, 0.65, 0.38)),
               "mixamorig:RightHand": ((-0.15, 0.55, 0.38), (-0.15, 0.65, 0.38))},
    "BOXES": [((0.0, 0.85, 0.43), (1.0, 0.5, 0.05))],
    "PROP": (0.0, 0.85, 0.25),
    "EYE": (0.0, 0.12, 1.55),
}

TV_CABINET = {
    "JOINTS": {"mixamorig:Head": ((0.02, 0.07, 1.22), (0.02, 0.07, 1.42)),
               "mixamorig:LeftArm": ((-0.28, 0.1, 1.1), (-0.35, 0.12, 0.85)),
               "mixamorig:RightArm": ((0.3, -0.02, 1.1), (0.36, -0.03, 0.85)),
               "mixamorig:LeftHand": ((-0.42, 0.15, 0.61), (-0.44, 0.2, 0.55)),
               "mixamorig:RightHand": ((0.42, -0.04, 0.63), (0.44, 0.0, 0.57))},
    "BOXES": [((0.0, 1.0, 0.94), (2.5, 0.78, 0.1)), ((0.0, 1.36, 0.5), (2.5, 0.06, 0.98)),
              ((0.0, 1.0, 0.12), (2.5, 0.78, 0.2)), ((-1.22, 1.0, 0.5), (0.06, 0.78, 0.98)),
              ((1.22, 1.0, 0.5), (0.06, 0.78, 0.98))],
    "PROP": (0.0, 1.03, 0.37),
    "EYE": (0.06, 0.22, 1.49),
}


OPEN_TABLE = {
    "JOINTS": {"mixamorig:Head": ((0, 0, 1.25), (0, 0, 1.45)),
               "mixamorig:LeftArm": ((0.2, 0, 1.0), (0.2, 0.3, 0.7)),
               "mixamorig:RightArm": ((-0.2, 0, 1.0), (-0.2, 0.3, 0.7)),
               "mixamorig:LeftHand": ((0.15, 0.5, 0.8), (0.15, 0.6, 0.8)),
               "mixamorig:RightHand": ((-0.15, 0.5, 0.8), (-0.15, 0.6, 0.8))},
    "BOXES": [((0.0, 0.85, 0.775), (1.0, 0.5, 0.05))],
    "PROP": (0.0, 0.75, 0.85),
    "EYE": (0.0, 0.12, 1.55),
}


WIDE_SCRIPT = """
import json
import bpy
from cf.rbx.blender.shots import frame_wide, wide_spread

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
for index, (location, scale) in enumerate(BOXES):
    bpy.ops.mesh.primitive_cube_add(size=1, location=location, scale=scale)
    bpy.context.object.name = f"wall_{index}"
room = {"location": (0.0, -4.0, 1.8), "target": (0.0, 1.0, 0.4), "lens": 20.9}
cast = [(x + dx, 1.0, z) for x in (CAST_X - 0.7, CAST_X + 0.7) for dx, z in ((0, 0), (0, 1.8), (-0.3, 1.1), (0.3, 1.1))]
plan = frame_wide(scene, room, cast, 1080 / 1290, {f"wall_{i}" for i in range(len(BOXES))}, name="s99")
print("RESULT" + json.dumps({"location": list(plan["location"]), "lens": plan["lens"],
                             "spread": list(wide_spread(plan, cast, 1080 / 1290))}))
"""


WALL_FAR = ((1.5, -0.58, 1.5), (0.3, 0.04, 3.0))
WALL_NEAR = ((1.5, -0.3, 1.5), (0.3, 0.2, 3.0))


def _wide(tmp_path, cast_x, boxes):
    return _run(tmp_path, WIDE_SCRIPT.replace("CAST_X", repr(cast_x)).replace("BOXES", repr(boxes)))


@pytest.mark.skipif(not BLENDER.is_file(), reason="Blender is not installed")
def test_frame_wide_moves_in_on_the_cast_when_nothing_is_in_the_way(tmp_path):
    result = _wide(tmp_path, 1.5, [((-3.0, -6.0, 1.5), (0.2, 0.2, 3.0))])
    assert result["location"][1] > -3.0 and result["location"][2] < 1.8
    assert result["lens"] == pytest.approx(20.9)
    assert max(abs(v) for v in result["spread"]) <= 0.85 + 1e-6
    assert result["log"] == []


@pytest.mark.skipif(not BLENDER.is_file(), reason="Blender is not installed")
def test_frame_wide_keeps_a_wall_cleared_framing_that_holds_the_cast(tmp_path):
    result = _wide(tmp_path, 1.5, [WALL_FAR])
    assert result["location"][1] > -3.0
    assert 20.9 * 0.8 <= result["lens"] < 20.9
    assert max(abs(v) for v in result["spread"]) <= 0.85 + 1e-6


@pytest.mark.skipif(not BLENDER.is_file(), reason="Blender is not installed")
def test_frame_wide_falls_back_to_the_room_camera_aimed_at_the_cast_behind_a_near_wall(tmp_path):
    result = _wide(tmp_path, 1.5, [WALL_NEAR])
    assert result["location"] == pytest.approx([0.0, -4.0, 1.8])
    assert result["lens"] >= 20.9 * 0.8
    assert max(abs(v) for v in result["spread"]) <= 1.0
    assert result["log"] == []


def _pov(tmp_path, geometry):
    script = POV_SCRIPT
    for key, value in geometry.items():
        script = script.replace(key, repr(value))
    return _run(tmp_path, script)


def _run(tmp_path, script):
    path = tmp_path / "probe.py"
    path.write_text(script, encoding="utf-8")
    run = subprocess.run([str(BLENDER), "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code",
                          "1", "--python", str(path)], capture_output=True, text=True, timeout=120,
                         env={**os.environ, "PYTHONPATH": str(SRC)})
    assert run.returncode == 0, run.stderr[-2000:]
    result = json.loads(next(line for line in run.stdout.splitlines() if line.startswith("RESULT"))[6:])
    return dict(result, log=[line for line in run.stdout.splitlines() if line.startswith("WARN")])


@pytest.mark.skipif(not BLENDER.is_file(), reason="Blender is not installed")
def test_face_xcu_moves_in_past_an_obstacle_but_stays_in_front_of_the_face(tmp_path):
    result = _run(tmp_path, FACE_SCRIPT)
    assert result["yaw"] <= 20.0
    assert result["distance"] < 1.35


def _framed(result):
    assert not result["blocked"]
    for x, y, depth in result["hands"] + [result["prop"]]:
        assert 0.0 <= x <= 1.0 and 0.0 <= y <= 1.0 and depth > 0
    return [arm_y < hand_y for (_, arm_y, _), (_, hand_y, _) in zip(result["forearms"], result["hands"])]


@pytest.mark.skipif(not BLENDER.is_file(), reason="Blender is not installed")
def test_pov_framing_brings_the_arms_in_from_the_bottom_onto_a_prop_in_the_open(tmp_path):
    result = _pov(tmp_path, OPEN_TABLE)
    assert _framed(result) == [True, True]
    assert result["down"] <= 55.0
    assert result["log"] == []


@pytest.mark.skipif(not BLENDER.is_file(), reason="Blender is not installed")
@pytest.mark.parametrize("geometry", [LOW_SHELF, TV_CABINET], ids=["low_shelf", "tv_cabinet"])
def test_pov_framing_relaxes_in_order_to_see_a_prop_under_furniture_and_says_so(tmp_path, geometry):
    result = _pov(tmp_path, geometry)
    _framed(result)
    assert result["down"] <= 75.0
    assert len(result["log"]) == 1 and result["log"][0].startswith("WARN pov_framing s99: relaxed ")
