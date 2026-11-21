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

scene = bpy.context.scene
scene.render.resolution_x, scene.render.resolution_y = 1080, 1500
joints = {"mixamorig:Head": ((0, 0, 1.25), (0, 0, 1.45)),
          "mixamorig:LeftArm": ((0.2, 0, 1.0), (0.2, 0.3, 0.7)),
          "mixamorig:RightArm": ((-0.2, 0, 1.0), (-0.2, 0.3, 0.7)),
          "mixamorig:LeftHand": ((0.15, 0.55, 0.38), (0.15, 0.65, 0.38)),
          "mixamorig:RightHand": ((-0.15, 0.55, 0.38), (-0.15, 0.65, 0.38))}
data = bpy.data.armatures.new("rig")
rig = bpy.data.objects.new("rig", data)
scene.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
for name, (head, tail) in joints.items():
    bone = data.edit_bones.new(name)
    bone.head, bone.tail = head, tail
bpy.ops.object.mode_set(mode="OBJECT")
bpy.ops.mesh.primitive_cube_add(size=1, location=(0.0, 0.85, 0.43), scale=(1.0, 0.5, 0.05))
bpy.context.object.name = "cabinet_top"
prop = bpy.data.objects.new("prop.burger", None)
scene.collection.objects.link(prop)
bpy.ops.mesh.primitive_cube_add(size=0.1, location=(0.0, 0.85, 0.25))
bpy.context.object.parent = prop
eye = {"location": (0.0, 0.12, 1.55), "target": (0.0, 0.9, 0.38), "lens": 32}
plan = pov_framing(scene, eye, rig, [prop], 0, 6, {"cabinet_top"})
camera = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
scene.collection.objects.link(camera)
camera.data.sensor_fit, camera.data.sensor_height, camera.data.lens = "VERTICAL", 36, plan["lens"]
camera.location, camera.rotation_euler = plan["location"], plan["rotation"]
bpy.context.view_layer.update()
from bpy_extras.object_utils import world_to_camera_view
seen = lambda p: list(world_to_camera_view(scene, camera, Vector(p)))
depsgraph = bpy.context.evaluated_depsgraph_get()
origin = camera.matrix_world.translation
target = Vector((0.0, 0.85, 0.25))
hit = scene.ray_cast(depsgraph, origin, (target - origin).normalized(), distance=(target - origin).length - 0.08)
print("RESULT" + json.dumps({"hands": [seen(joints[n][0]) for n in ("mixamorig:LeftHand", "mixamorig:RightHand")],
                             "forearms": [seen(Vector(joints[h][0]).lerp(Vector(joints[a][0]), 0.3)) for a, h in
                                          (("mixamorig:LeftArm", "mixamorig:LeftHand"),
                                           ("mixamorig:RightArm", "mixamorig:RightHand"))],
                             "prop": seen(target), "blocked": hit[0] and hit[4].name == "cabinet_top",
                             "down": math.degrees(math.asin(-(camera.matrix_world.to_3x3() @ Vector((0, 0, -1))).z))}))
"""


def _run(tmp_path, script):
    path = tmp_path / "probe.py"
    path.write_text(script, encoding="utf-8")
    run = subprocess.run([str(BLENDER), "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code",
                          "1", "--python", str(path)], capture_output=True, text=True, timeout=120,
                         env={**os.environ, "PYTHONPATH": str(SRC)})
    assert run.returncode == 0, run.stderr[-2000:]
    return json.loads(next(line for line in run.stdout.splitlines() if line.startswith("RESULT"))[6:])


@pytest.mark.skipif(not BLENDER.is_file(), reason="Blender is not installed")
def test_face_xcu_moves_in_past_an_obstacle_but_stays_in_front_of_the_face(tmp_path):
    result = _run(tmp_path, FACE_SCRIPT)
    assert result["yaw"] <= 20.0
    assert result["distance"] < 1.35


@pytest.mark.skipif(not BLENDER.is_file(), reason="Blender is not installed")
def test_pov_framing_brings_the_arms_in_from_the_bottom_onto_a_prop_under_furniture(tmp_path):
    result = _run(tmp_path, POV_SCRIPT)
    for x, y, depth in result["hands"] + [result["prop"]]:
        assert 0.0 <= x <= 1.0 and 0.0 <= y <= 1.0 and depth > 0
    for (_, arm_y, depth), (_, hand_y, _) in zip(result["forearms"], result["hands"]):
        assert depth > 0 and arm_y < hand_y
    assert not result["blocked"]
    assert result["down"] <= 55.0
