import json
import os
import subprocess
from pathlib import Path

import pytest

BLENDER = Path(os.environ.get("CF_BLENDER", "/Applications/Blender.app/Contents/MacOS/Blender"))
SRC = Path(__file__).resolve().parents[2] / "src"

KITCHEN_SCRIPT = """
import json
import math
import bpy
from pathlib import Path
from mathutils import Vector
from cf.rbx.actions import load_library
from cf.rbx.blender.build import build_shot, load_faces, shot_camera
from cf.rbx.blender.look import WINDOW_MATERIAL, apply_look
from cf.rbx.blender.sets import append_room
from cf.rbx.cast import FACE_UV, HEAD_BONE
from cf.rbx.props import load_props

library, faces, props = load_library(), load_faces(), load_props()
episode = {"schema": "cf-rbx-episode/3", "fps": 30, "aspect": "landscape", "shots": []}
out = {}


def fresh():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    return bpy.context.scene


def centre(obj):
    corners = [part.matrix_world @ Vector(c) for part in (obj, *obj.children_recursive) if part.type == "MESH"
               for c in part.bound_box]
    return sum(corners, Vector()) / len(corners)


def pov(level):
    shot = {"id": "s1", "set": "family_home", "room": "kitchen", "camera": "pov_hands", "subject": "big_bro",
            "frames": 6, "cast": [{"role": "big_bro", "mark": "sink", "clip": "idle"}]}
    if level:
        shot["pov_level"] = True
    scene = fresh()
    build_shot(scene, episode, shot, 0, library=library, faces=faces, props=props, episode_dir=Path("."))
    scene.frame_set(1)
    rig = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    head = rig.matrix_world @ rig.pose.bones[HEAD_BONE].head
    look = scene.camera.matrix_world.to_3x3() @ Vector((0, 0, -1))
    return {"pitch": math.degrees(math.asin(look.z)), "z": scene.camera.location.z, "head_z": head.z}


out["pov"], out["pov_level"] = pov(False), pov(True)

shot = {"id": "s2", "set": "family_home", "room": "kitchen", "camera": "medium", "subject": "big_bro", "frames": 6,
        "cast": [{"role": "big_bro", "mark": "sink", "clip": "idle"}],
        "props": [{"id": "lane6_glasses", "states": [{"at": 0, "worn_by": "big_bro", "spot": "eyes"},
                                                     {"at": 3, "worn_by": "big_bro", "spot": "eyes",
                                                      "visible": False}]}]}
scene = fresh()
build_shot(scene, episode, shot, 0, library=library, faces=faces, props=props, episode_dir=Path("."))
glasses = bpy.data.objects["prop.lane6_glasses"]
rig = next(o for o in bpy.data.objects if o.type == "ARMATURE")
head = next(o for o in bpy.data.objects if o.type == "MESH" and FACE_UV in o.data.uv_layers)
hidden = []
for f in (4, 1):
    scene.frame_set(f)
    hidden.append(glasses.hide_render)
bone = rig.pose.bones[HEAD_BONE]
before = centre(glasses)
front = max((rig.matrix_world @ bone.matrix @ bone.bone.matrix_local.inverted() @ v.co).y for v in head.data.vertices)
head_z = (rig.matrix_world @ bone.head).z
bone.rotation_mode = "QUATERNION"
bone.rotation_quaternion = (0.7071, 0.0, 0.0, 0.7071)
bpy.context.view_layer.update()
out["eyes"] = {"subtargets": [c.subtarget for c in glasses.constraints if c.type == "CHILD_OF"],
               "front": front - before.y, "above_head_bone": before.z - head_z,
               "turned": (centre(glasses) - before).length, "hidden": hidden}

shot = {"id": "s5", "set": "family_home", "room": "kitchen", "camera": "medium", "subject": "teacher", "frames": 2,
        "cast": [{"role": "teacher", "mark": "sink", "clip": "idle", "faces": [{"key": "neutral", "at": 0}]}],
        "props": [{"id": "teacher_glasses", "worn_by": "teacher", "spot": "eyes"}]}
scene = fresh()
build_shot(scene, episode, shot, 0, library=library, faces=faces, props=props, episode_dir=Path("."))
scene.frame_set(1)
cast = next(o for o in bpy.data.objects if o.name.endswith(".teacher_glasses") and o.parent
            and o.parent.type == "ARMATURE")
worn = [o for o in bpy.data.objects["prop.teacher_glasses"].children_recursive if o.type == "MESH"]


def box(objs):
    corners = [o.matrix_world @ Vector(v) for o in objs for v in o.bound_box]
    return [f(c[i] for c in corners) for f in (min, max) for i in range(3)]


out["accessory"] = {"cast": box([cast]), "prop": box(worn)}

scene = fresh()
room = append_room(scene, "family_home", "kitchen")
apply_look(scene, fps=30, light="day", aspect="landscape", practicals=[])
panes = [o for o in bpy.data.collections[room["collection"]].all_objects if o.type == "MESH"
         and any(s.material and WINDOW_MATERIAL in s.material.name for s in o.material_slots)]
bpy.context.view_layer.update()
pane = panes[0]
middle = centre(pane)
outside = middle + (middle - Vector((0, 0, middle.z))).normalized() * 1.2
room["cameras"]["window_out"] = {"location": list(outside), "target": [0.0, 0.0, 0.8], "lens_mm": 30,
                                 "sensor_width_mm": 36.0, "sensor_fit": "VERTICAL", "hide": [pane.name, "nothing"]}
shot = {"id": "s3", "set": "family_home", "room": "kitchen", "camera": "window_out", "frames": 2, "cast": []}
camera = shot_camera(scene, shot, room, (1920, 1080), 0, {}, {}, {}, "day", "landscape")
out["window"] = {"camera": list(camera.location), "outside": list(outside),
                 "hidden": [o.name for o in panes if o.hide_render], "pane": pane.name}
scene = fresh()
room = append_room(scene, "family_home", "kitchen")
room["cameras"].pop("window_out", None)
apply_look(scene, fps=30, light="day", aspect="landscape", practicals=[])
camera = shot_camera(scene, dict(shot, id="s4"), room, (1920, 1080), 0, {}, {}, {}, "day", "landscape")
out["fallback"] = {"camera": list(camera.location), "wide": room["cameras"]["wide"]["location"]}
print("RESULT" + json.dumps(out))
"""


def run_blender(tmp_path, source, env=None):
    script = tmp_path / "script.py"
    script.write_text(source, encoding="utf-8")
    run = subprocess.run([str(BLENDER), "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code",
                          "1", "--python", str(script)], capture_output=True, text=True, timeout=600,
                         env={**os.environ, "PYTHONPATH": str(SRC), **(env or {})})
    assert run.returncode == 0, run.stdout[-3000:] + run.stderr[-3000:]
    return run.stdout, json.loads(next(line for line in run.stdout.splitlines() if line.startswith("RESULT"))[6:])


@pytest.fixture(scope="module")
def kitchen(tmp_path_factory):
    if not BLENDER.is_file():
        pytest.skip("Blender is not installed")
    return run_blender(tmp_path_factory.mktemp("kitchen"), KITCHEN_SCRIPT)


def test_a_pov_level_shot_looks_level_at_head_height_where_pov_hands_dips_to_the_hands(kitchen):
    _, r = kitchen
    assert r["pov"]["pitch"] < -20
    assert abs(r["pov_level"]["pitch"]) < 0.5
    assert r["pov_level"]["z"] > r["pov_level"]["head_z"]


def test_a_prop_worn_on_the_eyes_rides_the_head_bone_in_front_of_the_face_and_hides_with_its_states(kitchen):
    _, r = kitchen
    eyes = r["eyes"]
    assert eyes["subtargets"] == ["mixamorig:Head"]
    assert abs(eyes["front"]) < 0.2
    assert 0.0 < eyes["above_head_bone"] < 0.35
    assert eyes["turned"] > 0.05
    assert eyes["hidden"] == [True, False]


def test_a_window_out_camera_stands_at_the_manifest_camera_and_hides_what_its_entry_lists(kitchen):
    stdout, r = kitchen
    assert "WARN hide s3: nothing is not in the room" in stdout
    window = r["window"]
    assert window["camera"] == pytest.approx(window["outside"], abs=1e-4)
    assert window["hidden"] == [window["pane"]]


def test_a_window_out_shot_without_the_manifest_camera_warns_and_uses_the_wide(kitchen):
    stdout, r = kitchen
    assert "WARN window_out s4:" in stdout and "no cameras.window_out" in stdout
    assert r["fallback"]["camera"] == pytest.approx(r["fallback"]["wide"], abs=1e-4)


TOWN_SCRIPT = """
import json
import bpy
from pathlib import Path
from cf.rbx import series_root
from cf.rbx.actions import load_library
from cf.rbx.blender.build import build_shot, load_faces
from cf.rbx.props import load_props

sets = series_root() / "sets" / "town"
sets.mkdir(parents=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
room = bpy.data.collections.new("town.town_street")
bpy.context.scene.collection.children.link(room)
lights = bpy.data.collections.new("town.town_street.preview_lights")
room.children.link(lights)
bpy.ops.mesh.primitive_plane_add(size=10)
floor = bpy.context.object
floor.name = "town.town_street.floor"
for c in floor.users_collection:
    c.objects.unlink(floor)
room.objects.link(floor)
bpy.data.libraries.write(str(sets / "town.blend"), {room}, fake_user=True)
manifest = {"schema": "cf-rbx-house/1", "set": "town", "blend": "town.blend", "rooms": {"town_street": {
    "collection": "town.town_street", "preview_lighting": "town.town_street.preview_lights",
    "floor_marks": {"mailbox": {"location": [1.0, 0.5, 0.0], "facing_deg": 0}}, "slots": {}, "objects": {},
    "doors": {}, "doorways": {}, "screens": {}, "practicals": [],
    "cameras": {"wide": {"location": [0.0, -6.0, 1.6], "target": [0.0, 0.0, 1.0], "lens_mm": 30,
                         "sensor_width_mm": 36.0, "sensor_fit": "VERTICAL"}}}}}
(sets / "manifest.json").write_text(json.dumps(manifest))
shot = {"id": "t1", "set": "town", "room": "town_street", "camera": "wide", "frames": 3,
        "cast": [{"role": "big_bro", "mark": "mailbox", "clip": "idle"}]}
episode = {"schema": "cf-rbx-episode/3", "fps": 30, "aspect": "landscape", "shots": [shot]}
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
build_shot(scene, episode, shot, 0, library=load_library(), faces=load_faces(), props=load_props(),
           episode_dir=Path("."))
scene.frame_set(1)
root = next(o for o in bpy.data.collections["big_bro"].objects if o.type == "EMPTY" and o.parent is None)
print("RESULT" + json.dumps({"floor": "town.town_street.floor" in bpy.data.objects,
                             "camera": scene.camera is not None, "root": list(root.matrix_world.translation)}))
"""


def test_a_town_shot_builds_its_room_from_the_town_set_manifest(tmp_path):
    if not BLENDER.is_file():
        pytest.skip("Blender is not installed")
    from cf.rbx import series_root

    real = series_root()
    local = tmp_path / "local"
    series = local / "channels" / "roblox-family"
    series.mkdir(parents=True)
    for name in ("actions", "cast", "faces", "props"):
        (series / name).symlink_to(real / name)
    _, r = run_blender(tmp_path, TOWN_SCRIPT, {"CF_LOCAL_ROOT": str(local)})
    assert r["floor"] and r["camera"]
    assert r["root"][:2] == pytest.approx([1.0, 0.5], abs=0.05)


def test_a_cast_accessory_worn_on_the_eyes_sits_where_the_cast_build_mounts_it(kitchen):
    _, r = kitchen
    assert r["accessory"]["prop"] == pytest.approx(r["accessory"]["cast"], abs=1e-3)
