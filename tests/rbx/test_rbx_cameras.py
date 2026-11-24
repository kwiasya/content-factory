import json
import math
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
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view
from cf.rbx.blender.shots import _blocked_at, cast_points, frame_wide

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.resolution_x, scene.render.resolution_y = 1080, 1290
walls = set()
for index, (location, scale) in enumerate(BOXES):
    bpy.ops.mesh.primitive_cube_add(size=1, location=location, scale=scale)
    bpy.context.object.name = f"wall_{index}"
    walls.add(bpy.context.object.name)
for index, frame, location in KEYS:
    wall = bpy.data.objects[f"wall_{index}"]
    wall.location = location
    wall.keyframe_insert("location", frame=frame)
rigs, faces = {}, []
for index, (x, y, height, arms) in enumerate(CAST):
    rig = bpy.data.objects.new(f"rig_{index}", bpy.data.armatures.new(f"rig_{index}"))
    scene.collection.objects.link(rig)
    for z, scale in ((height * 0.45, (0.5, 0.3, height * 0.6)), (height * 0.88, (0.4, 0.4, height * 0.24)),
                     (height * 0.66, (arms, 0.15, 0.15))):
        bpy.ops.mesh.primitive_cube_add(size=1, location=(x, y, z), scale=scale)
        bpy.context.object.parent = rig
    rigs[f"rig_{index}"] = rig
    faces.append((x, y - 0.21, height * 0.88))
room = {"location": (0.0, -4.0, 1.8), "target": (0.0, 1.0, 0.4), "lens": 20.9}
points = cast_points(scene, rigs, 0, 10)
scene.frame_set(5)
plan = frame_wide(scene, room, points, 1080 / 1290, walls, name="s99",
                  sights=[(frame, face) for frame in (1, 10) for face in faces])
left_at = scene.frame_current
scene.frame_set(1)
camera = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
scene.collection.objects.link(camera)
scene.camera = camera
camera.data.sensor_fit, camera.data.sensor_height, camera.data.lens = "VERTICAL", 36, plan["lens"]
camera.location = plan["location"]
camera.rotation_euler = (Vector(plan["target"]) - Vector(plan["location"])).to_track_quat("-Z", "Y").to_euler()
bpy.context.view_layer.update()
seen = [world_to_camera_view(scene, camera, child.matrix_world @ v.co) for rig in rigs.values()
        for child in rig.children for v in child.data.vertices]
depsgraph = bpy.context.evaluated_depsgraph_get()
centre = Vector(plan["target"]) - camera.location
print("RESULT" + json.dumps({"location": list(plan["location"]), "lens": plan["lens"], "frame": left_at,
                             "across": 2 * centre.length * 18.0 / plan["lens"] * 1080 / 1290,
                             "extent": max(max(abs(2 * p.x - 1), abs(2 * p.y - 1)) for p in seen),
                             "hidden": [_blocked_at(scene, depsgraph, Vector(f), camera.location, walls) is not None
                                        for f in faces]}))
"""

ROOM_LENS = 20.9
WALL_NEAR = ((1.6, 0.35, 1.5), (0.1, 0.1, 3.0))
PILLAR_OFF_CENTRE = ((1.71, -0.32, 1.5), (0.04, 0.04, 3.0))
ONE = [(1.5, 1.0, 1.8, 1.7)]
TWO = [(0.2, 1.0, 1.8, 1.2), (2.4, 1.6, 1.3, 1.0)]


def _wide(tmp_path, cast, boxes, keys=()):
    return _run(tmp_path, WIDE_SCRIPT.replace("CAST", repr(cast)).replace("BOXES", repr(boxes))
                .replace("KEYS", repr(list(keys))))


@pytest.mark.skipif(not BLENDER.is_file(), reason="Blender is not installed")
def test_frame_wide_moves_in_and_keeps_every_mesh_inside_the_margin(tmp_path):
    result = _wide(tmp_path, TWO, [((-3.0, -6.0, 1.5), (0.2, 0.2, 3.0))])
    assert result["location"][1] > -3.0 and result["location"][2] < 1.8
    assert 0.75 <= result["extent"] <= 0.85 + 1e-3
    assert result["log"] == []


@pytest.mark.skipif(not BLENDER.is_file(), reason="Blender is not installed")
def test_frame_wide_ranks_a_wall_cleared_framing_under_the_lens_floor_when_it_frames_the_cast_biggest(tmp_path):
    result = _wide(tmp_path, ONE, [((1.5, -0.42, 1.5), (0.3, 0.2, 3.0))])
    assert result["location"][1] > -3.0
    assert result["lens"] < ROOM_LENS * 0.8
    assert result["extent"] <= 0.85 + 1e-3 and result["hidden"] == [False]


@pytest.mark.skipif(not BLENDER.is_file(), reason="Blender is not installed")
def test_frame_wide_falls_back_to_the_room_camera_tightened_on_the_cast_behind_a_near_wall(tmp_path):
    result = _wide(tmp_path, ONE, [WALL_NEAR])
    assert result["location"] == pytest.approx([0.0, -4.0, 1.8])
    assert result["lens"] == pytest.approx(ROOM_LENS * 1.5)
    assert result["extent"] <= 0.85 + 1e-3
    assert result["log"] == []


@pytest.mark.skipif(not BLENDER.is_file(), reason="Blender is not installed")
def test_frame_wide_sees_every_cast_member_past_a_pillar_off_the_centre_line(tmp_path):
    result = _wide(tmp_path, TWO, [PILLAR_OFF_CENTRE])
    assert result["hidden"] == [False, False]
    assert result["location"] == pytest.approx([0.0, -4.0, 1.8])
    assert result["extent"] <= 0.85 + 1e-3


@pytest.mark.skipif(not BLENDER.is_file(), reason="Blender is not installed")
@pytest.mark.parametrize("blocking_frame, clear_frame", [(1, 10), (10, 1)], ids=["leaves", "arrives"])
def test_frame_wide_checks_each_face_against_the_room_as_it_stands_at_each_sampled_frame(tmp_path, blocking_frame,
                                                                                          clear_frame):
    away = (10.0, PILLAR_OFF_CENTRE[0][1], PILLAR_OFF_CENTRE[0][2])
    result = _wide(tmp_path, TWO, [PILLAR_OFF_CENTRE],
                   keys=[(0, blocking_frame, PILLAR_OFF_CENTRE[0]), (0, clear_frame, away)])
    assert result["location"] == pytest.approx([0.0, -4.0, 1.8])
    assert result["frame"] == 5


@pytest.mark.skipif(not BLENDER.is_file(), reason="Blender is not installed")
def test_frame_wide_tightens_on_one_child_past_the_starting_span_but_not_past_the_lens_ceiling(tmp_path):
    big = _wide(tmp_path, [(1.0, 1.0, 1.8, 1.4)], [])
    assert big["across"] < 2.4
    assert big["extent"] == pytest.approx(0.85, abs=0.01)
    assert ROOM_LENS < big["lens"] <= ROOM_LENS * 1.5 + 1e-6
    small = _wide(tmp_path, [(1.0, 1.0, 0.5, 0.2)], [])
    assert small["lens"] == pytest.approx(ROOM_LENS * 1.5)
    assert small["extent"] < 0.8


@pytest.mark.skipif(not BLENDER.is_file(), reason="Blender is not installed")
def test_frame_wide_warns_when_no_camera_holds_the_cast(tmp_path):
    result = _wide(tmp_path, [(-5.0, -2.5, 1.8, 0.6), (5.0, -2.5, 1.8, 0.6)], [])
    assert result["extent"] > 1.0
    assert len(result["log"]) == 1 and result["log"][0].startswith("WARN frame_wide s99: the cast reaches ")


CAST_POINTS_SCRIPT = """
import json, math
import bpy
from cf.rbx.blender.shots import cast_points

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
data = bpy.data.armatures.new("rig")
rig = bpy.data.objects.new("rig", data)
scene.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
body = data.edit_bones.new("Body")
body.head, body.tail = (0, 0, 0), (0, 0, 1)
arm = data.edit_bones.new("Arm")
arm.head, arm.tail, arm.parent = (0, 0, 1), (0.6, 0, 1), body
bpy.ops.object.mode_set(mode="OBJECT")
bpy.ops.mesh.primitive_cube_add(size=1, location=(0.35, 0, 1), scale=(0.6, 0.12, 0.12))
sleeve = bpy.context.object
sleeve.parent = rig
sleeve.vertex_groups.new(name="Arm").add(range(len(sleeve.data.vertices)), 1.0, "REPLACE")
sleeve.modifiers.new("rig", "ARMATURE").object = rig
bone = rig.pose.bones["Arm"]
bone.rotation_mode = "XYZ"
for frame, raised in ((1, 0.0), (9, 0.0), (10, math.pi / 2)):
    bone.rotation_euler = (raised, 0.0, 0.0)
    bone.keyframe_insert("rotation_euler", frame=frame)
props = []
for name, x, hidden in (("prop.burger", 1.6, False), ("prop.spare", -3.0, True)):
    prop = bpy.data.objects.new(name, None)
    scene.collection.objects.link(prop)
    bpy.ops.mesh.primitive_cube_add(size=0.1, location=(x, 0.0, 0.5))
    bpy.context.object.parent = prop
    bpy.context.object.hide_render = hidden
    props.append(prop)
points = cast_points(scene, {"rig": rig}, 0, 10, props=props)
print("RESULT" + json.dumps({"top": max(p[2] for p in points), "right": max(p[0] for p in points),
                             "left": min(p[0] for p in points)}))
"""


@pytest.mark.skipif(not BLENDER.is_file(), reason="Blender is not installed")
def test_cast_points_cover_deformed_meshes_over_the_shot_and_visible_props_only(tmp_path):
    result = _run(tmp_path, CAST_POINTS_SCRIPT)
    assert result["top"] > 1.5
    assert result["right"] == pytest.approx(1.65, abs=0.01)
    assert result["left"] > -0.1


SIGHTS_SCRIPT = """
import json
import bpy
from cf.rbx.blender.shots import rig_heads

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
data = bpy.data.armatures.new("rig")
rig = bpy.data.objects.new("rig", data)
scene.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
for name, head, tail in (("mixamorig:Head", (0, 0, 1.2), (0, 0, 1.4)),
                         ("mixamorig:LeftHand", (0.3, 0, 0.8), (0.3, 0, 0.7)),
                         ("mixamorig:RightHand", (-0.3, 0, 0.8), (-0.3, 0, 0.7))):
    bone = data.edit_bones.new(name)
    bone.head, bone.tail = head, tail
bpy.ops.object.mode_set(mode="OBJECT")
for frame in (1, 7):
    rig.location = (frame * 0.5, 0.0, 0.0)
    rig.keyframe_insert("location", frame=frame)
sampled = rig_heads(scene, {"a": rig}, 0, 7)
print("RESULT" + json.dumps({"sights": [[frame, list(point)] for frame, point in sampled["sights"]]}))
"""


@pytest.mark.skipif(not BLENDER.is_file(), reason="Blender is not installed")
def test_rig_heads_returns_each_sampled_face_with_its_scene_frame(tmp_path):
    sights = _run(tmp_path, SIGHTS_SCRIPT)["sights"]
    assert [frame for frame, _ in sights] == [1, 4, 7]
    xs = [point[0] for _, point in sights]
    assert xs[0] < xs[1] < xs[2]
    assert xs[2] - xs[0] == pytest.approx(3.0, abs=1e-3)
    assert all(point[2] == pytest.approx(1.5, abs=1e-3) for _, point in sights)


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


def _face_xcu(pitch, facing=60.0):
    from cf.rbx.blender.shots import plan_camera

    shot = {"id": "s01", "camera": "face_xcu", "subject": "big_bro", "frames": 10,
            "cast": [{"role": "big_bro", "mark": "center"}]}
    return plan_camera(shot, heads={"big_bro": (0.0, 0.0, 1.2)}, facings={"big_bro": facing},
                       bodies={"big_bro": 0.0}, faces={"big_bro": (0.0, 0.0, 1.5)}, pitches={"big_bro": pitch})


def test_face_xcu_stays_in_front_of_the_body_when_the_head_turns_aside():
    x, y, _ = _face_xcu(0.0)["location"]
    assert x == pytest.approx(0.0, abs=1e-6) and y > 1.0


@pytest.mark.parametrize("facing", [150.0, 210.0])
def test_face_xcu_follows_the_look_line_when_the_head_looks_back_over_the_shoulder(facing):
    x, y, _ = _face_xcu(0.0, facing)["location"]
    look = math.radians(facing)
    assert x == pytest.approx(-math.sin(look) * 1.35, abs=0.05)
    assert y == pytest.approx(math.cos(look) * 1.35, abs=0.05)


def test_face_xcu_follows_the_look_line_when_the_face_pitches_hard_down():
    x, y, _ = _face_xcu(-0.6)["location"]
    assert x < -1.0 and y > 0.5


def test_the_camera_sensor_comes_from_the_aspect_look_preset(monkeypatch):
    from cf.rbx.blender import look, shots

    assert shots.camera_sensor("landscape") == ("VERTICAL", 36.0)
    monkeypatch.setattr(look, "STYLE_PATH", Path(__file__).resolve().parent / "fixtures" / "style-full.json")
    assert shots.camera_sensor("vertical_full") == ("VERTICAL", pytest.approx(36.0 * 1920 / 1290))
    monkeypatch.setattr(look, "preset", lambda aspect: {"sensor_fit": "HORIZONTAL", "sensor_mm": 24.0,
                                                        "resolution": [1920, 1080]})
    assert shots.camera_sensor("landscape") == ("HORIZONTAL", 24.0)


EXIT_ROOM = {
    "floor_marks": {"rug": {"location": [0.0, 0.0, 0.0]}, "lounge_passage": {"location": [3.8, -0.48, 0.0]},
                    "kitchen_door": {"location": [-2.0, 1.0, 0.0]}},
    "doors": {"lounge_passage": {"rooms": ["living", "hall"], "marks": {"living": "lounge_passage"},
                                 "aperture": {"centre": [4.0, -0.48, 1.24], "width": 1.3, "height": 2.48,
                                              "normal": [-1, 0, 0]}}},
    "objects": {"kitchen_door": {"door": True, "parts": [{"pivot": [-2.2, 1.4, 0.0]}]}},
}


def _exit_shot(mark):
    return {"room": "living", "cast": [{"role": "big_bro", "mark": "rug", "path": [{"mark": mark, "at": 30}]},
                                       {"role": "lil_bro", "mark": "rug"}]}


def test_an_exit_wide_frames_the_door_aperture():
    from cf.rbx.blender.shots import exit_points

    points = sorted(tuple(round(v, 6) for v in p) for p in exit_points(_exit_shot("lounge_passage"), EXIT_ROOM))
    assert points == sorted([(4.0, -1.13, 0.0), (4.0, 0.17, 0.0), (4.0, -1.13, 2.48), (4.0, 0.17, 2.48)])


def test_an_exit_without_an_aperture_frames_the_mark_and_the_door_pivot():
    from cf.rbx.blender.shots import DOOR_HEIGHT_M, exit_points

    points = exit_points(_exit_shot("kitchen_door"), EXIT_ROOM)
    assert sorted(points) == sorted([(-2.0, 1.0, 0.0), (-2.0, 1.0, DOOR_HEIGHT_M),
                                     (-2.2, 1.4, 0.0), (-2.2, 1.4, DOOR_HEIGHT_M)])
    assert exit_points(_exit_shot("rug"), EXIT_ROOM) == []


def test_an_exit_wide_with_frame_keeps_only_the_framed_cast_exits():
    from cf.rbx.blender.shots import exit_points

    assert exit_points(dict(_exit_shot("lounge_passage"), frame=["lil_bro"]), EXIT_ROOM) == []
    assert len(exit_points(dict(_exit_shot("lounge_passage"), frame=["big_bro"]), EXIT_ROOM)) == 4


BODY_SCRIPT = """
import json, math
import bpy
from cf.rbx.blender.shots import rig_heads

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
root = bpy.data.objects.new("kid.root", None)
scene.collection.objects.link(root)
data = bpy.data.armatures.new("rig")
rig = bpy.data.objects.new("rig", data)
scene.collection.objects.link(rig)
rig.parent = root
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
for name, head, tail in (("mixamorig:Head", (0, 1.2, 0), (0, 1.4, 0)),
                         ("mixamorig:LeftHand", (0.3, 0.8, 0), (0.3, 0.7, 0)),
                         ("mixamorig:RightHand", (-0.3, 0.8, 0), (-0.3, 0.7, 0))):
    bone = data.edit_bones.new(name)
    bone.head, bone.tail = head, tail
bpy.ops.object.mode_set(mode="OBJECT")
rig.rotation_euler = (math.radians(90), 0, 0)
root.rotation_euler = (0, 0, math.radians(90))
print("RESULT" + json.dumps({"body": rig_heads(scene, {"a": rig}, 0, 4)["bodies"]["a"]}))
"""


@pytest.mark.skipif(not BLENDER.is_file(), reason="Blender is not installed")
def test_rig_heads_reads_the_body_heading_from_the_cast_root_not_the_rig_axes(tmp_path):
    assert _run(tmp_path, BODY_SCRIPT)["body"] == pytest.approx(90.0, abs=1e-3)


MOVE_SCRIPT = """
import json
import bpy
from mathutils import Vector
from cf.rbx.blender.shots import make_camera

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.fps = 30
shot = {"id": "s01", "camera": "wide", "frames": 40, "cast": [],
        "camera_override": {"pos": [0.0, -4.0, 1.6], "rot": [80.0, 0.0, 0.0], "lens": 24.0},
        "impulses": [{"kind": "punch_in", "at": 20}]}
camera = make_camera(scene, shot, start=100, aspect="landscape")
out = {}
for f in (100, 119, 123, 139):
    scene.frame_set(f + 1)
    ahead = camera.matrix_world.to_3x3() @ Vector((0.0, 0.0, -1.0))
    out[f] = [camera.data.lens, list(ahead), list(camera.location)]
scene.frame_set(1)
print("RESULT" + json.dumps(out))
"""


@pytest.mark.skipif(not BLENDER.is_file(), reason="Blender is not installed")
def test_make_camera_keys_a_drifting_wide_and_its_punch_in_on_the_episode_frames(tmp_path):
    out = {int(f): v for f, v in _run(tmp_path, MOVE_SCRIPT).items() if f != "log"}
    lens = {f: v[0] for f, v in out.items()}
    turn = {f: math.degrees(math.acos(min(1.0, sum(a * b for a, b in zip(v[1], out[100][1]))))) for f, v in out.items()}
    assert lens[100] == pytest.approx(24.0)
    assert 24.0 < lens[119] < 24.0 * 1.06
    assert lens[123] > 24.0 * 1.3
    assert 0.3 < turn[139] < 3.0
    assert all(v[2] == pytest.approx([0.0, -4.0, 1.6]) for v in out.values())
