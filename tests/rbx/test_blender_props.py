import json
import math
import os
import subprocess
from pathlib import Path

import pytest

BLENDER = Path(os.environ.get("CF_BLENDER", "/Applications/Blender.app/Contents/MacOS/Blender"))
SRC = Path(__file__).resolve().parents[2] / "src"

SCRIPT = """
import json, sys
import bpy
from cf.rbx.blender.clock import bf
from cf.rbx.blender.props import HAND_BONES, fcurves, stage_prop

rig_data = bpy.data.armatures.new("rig")
rig = bpy.data.objects.new("rig", rig_data)
bpy.context.scene.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
for name in HAND_BONES.values():
    bone = rig_data.edit_bones.new(name)
    bone.head, bone.tail = (0, 0, 1), (0, 0, 1.2)
bpy.ops.object.mode_set(mode="OBJECT")
prop = bpy.data.objects.new("prop.burger", None)
bpy.context.scene.collection.objects.link(prop)
states = {"id": "burger", "states": [{"at": 0, "slot": "shelf"}, {"at": 10, "held_by": "kid", "hand": "right"},
                                      {"at": 20, "mark": "door"}]}
stage_prop(prop, states, {"door": (2.0, 0.0, 0.0)}, {"shelf": (0.0, 1.0, 0.5)}, {"kid": rig})
modes = sorted({p.interpolation for c in fcurves(prop) for p in c.keyframe_points})
influence = [c.evaluate(f) for c in fcurves(prop) if "influence" in c.data_path for f in (bf(9), bf(9) + 0.5, bf(10))]
x = [c.evaluate(f) for c in fcurves(prop) if c.data_path == "location" and c.array_index == 0 for f in (bf(15), bf(19) + 0.9, bf(20))]
print("RESULT" + json.dumps({"modes": modes, "influence": influence, "x": x}))
"""


@pytest.mark.skipif(not BLENDER.is_file(), reason="Blender is not installed")
def test_prop_states_switch_on_their_frame_in_blender(tmp_path):
    script = tmp_path / "probe.py"
    script.write_text(SCRIPT, encoding="utf-8")
    run = subprocess.run([str(BLENDER), "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code",
                          "1", "--python", str(script)], capture_output=True, text=True, timeout=120,
                         env={**os.environ, "PYTHONPATH": str(SRC)})
    assert run.returncode == 0, run.stderr[-2000:]
    result = json.loads(next(line for line in run.stdout.splitlines() if line.startswith("RESULT"))[6:])
    assert result["modes"] == ["CONSTANT"]
    assert result["influence"] == [0.0, 0.0, 1.0]
    assert result["x"][:2] == [result["x"][0]] * 2 and result["x"][2] == pytest.approx(2.0)


HIDE_SCRIPT = """
import json
import math
import bpy
from cf.rbx.blender.clock import bf
from cf.rbx.blender.props import hide_unlisted, stage_prop

scene = bpy.context.scene
roots = {}
for prop_id in ("burger", "cup"):
    root = bpy.data.objects.new(f"prop.{prop_id}", None)
    scene.collection.objects.link(root)
    bpy.ops.mesh.primitive_cube_add(size=0.1)
    bpy.context.object.parent = root
    roots[prop_id] = root
shot = {"props": [{"id": "burger", "states": [{"at": 0, "mark": "door"}, {"at": 5, "mark": "door", "visible": False}]}]}
hide_unlisted(roots, shot, start=0)
stage_prop(roots["burger"], shot["props"][0], {"door": (0.0, 0.0, 0.0)}, {}, {})
shown = {}
for f in (0, 4, 5, 9):
    scene.frame_set(bf(f))
    shown[f] = {prop_id: [not o.hide_render for o in root.children_recursive] for prop_id, root in roots.items()}
print("RESULT" + json.dumps(shown))
"""


@pytest.mark.skipif(not BLENDER.is_file(), reason="Blender is not installed")
def test_hidden_props_hide_their_meshes_in_blender(tmp_path):
    script = tmp_path / "probe.py"
    script.write_text(HIDE_SCRIPT, encoding="utf-8")
    run = subprocess.run([str(BLENDER), "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code",
                          "1", "--python", str(script)], capture_output=True, text=True, timeout=120,
                         env={**os.environ, "PYTHONPATH": str(SRC)})
    assert run.returncode == 0, run.stderr[-2000:]
    shown = json.loads(next(line for line in run.stdout.splitlines() if line.startswith("RESULT"))[6:])
    assert [shown[f]["burger"] for f in ("0", "4", "5", "9")] == [[True], [True], [False], [False]]
    assert all(shown[f]["cup"] == [False] for f in ("0", "4", "5", "9"))


def test_build_adds_from_two_folders_and_preserves_existing_rows(tmp_path):
    """Exercise the actual import, normalisation, grip calculation and append-only install."""
    from cf.rbx import series_root

    burger = series_root() / "props/burger/cheezburger_roblox.glb"
    if not BLENDER.is_file() or not burger.is_file() or not (series_root() / "cast/cast.blend").is_file():
        pytest.skip("needs Blender and the installed family cast and burger")
    script = tmp_path / "build.py"
    script.write_text("""
import json, shutil, sys
from pathlib import Path
import bpy
from cf.rbx.blender import prop_library as lib
from cf.rbx.props import glb_credit, load_props

base, burger = map(Path, sys.argv[-2:])
sources = [base / "first", base / "second"]
out = base / "props"
for i, folder in enumerate(sources):
    folder.mkdir()
    shutil.copyfile(burger, folder / f"model-{i}.glb")
lib.CATALOGUE = {"first": ("model-0.glb", .2)}
manifest = lib.build(sources, out)
row = json.loads(manifest.read_text())["props"][0]
(sources[0] / "model-0.glb").unlink()
lib.CATALOGUE.update(second=("model-1.glb", .3), paint_tray=(None, .42))
lib.build(sources, out)
built_rows = json.loads(manifest.read_text())["props"]
assert built_rows[0] == row
assert all(entry.keys() == row.keys() for entry in built_rows)
assert json.loads((out / "extras.json").read_text())["paint_tray"]["carry"][2] > 0
props = load_props(manifest)
assert list(props) == ["first", "second", "paint_tray"]
assert props["second"].file.read_bytes() == burger.read_bytes()
tray = props["paint_tray"]
assert 0 < tray.carry[2] < .05
assert set(tray.grip) == {"right", "left"}
assert glb_credit(tray.file)["author"] == "Content Factory"
""")
    run = subprocess.run([str(BLENDER), "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code",
                          "1", "--python", str(script), "--", str(tmp_path), str(burger)], text=True,
                         capture_output=True, timeout=120, env={**os.environ, "PYTHONPATH": str(SRC)})
    assert run.returncode == 0, (run.stdout + run.stderr)[-4000:]


def test_story_models_have_credit_at_both_detail_levels_and_a_textured_cover(tmp_path):
    import struct

    from cf.rbx import series_root
    from cf.rbx.props import glb_credit, load_props

    series = series_root()
    local = series.parents[1]
    gadgets = local / "asset-library/downloads/lil-bro-files-gadgets/models"
    truck = local / "videos/rbx-gta-vi/renders/v05"
    burger = series / "props/burger"
    if not all(p.exists() for p in (BLENDER, gadgets, truck, burger, series / "cast/cast.blend")):
        pytest.skip("needs the production GLB sources and the family cast")
    cmd = [str(BLENDER), "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code", "1",
           "--python", str(SRC / "cf/rbx/blender/prop_library.py"), "--", "--out", str(tmp_path),
           "--downloads", str(burger), "--downloads", str(gadgets), "--downloads", str(truck)]
    run = subprocess.run(cmd, env={**os.environ, "PYTHONPATH": str(SRC)}, capture_output=True, text=True, timeout=180)
    assert run.returncode == 0, (run.stdout + run.stderr)[-4000:]
    manifest = tmp_path / "manifest.json"
    legacy_fields = {"id", "file", "size_m", "grip", "title", "author", "licence", "source"}
    assert all(row.keys() == legacy_fields for row in json.loads(manifest.read_text())["props"])
    props = load_props(manifest)
    assert {"burger", "ps5", "dualsense", "iphone", "rc_truck", "game_case", "transmitter", "paintbrush",
            "paint_tray", "plate", "cloche", "sponge", "basketball", "dishes", "cable_plug", "short_cable",
            "tea_towel", "plate_2", "plate_3", "plate_4", "iphone_2", "tv_remote", "tv_remote_2", "router",
            "hot_sauce"} <= props.keys()
    for prop in props.values():
        assert glb_credit(prop.file) == {key: getattr(prop, key) for key in ("title", "author", "licence", "source")}
        assert set(prop.grip) == {"left", "right"}
    for prop_id in ("ps5", "dualsense", "iphone"):
        file = props[prop_id].file
        assert file.read_bytes() == (gadgets / file.name).read_bytes()
    for prop_id in ("rc_truck", "plate", "paint_tray", "cloche"):
        assert props[prop_id].carry[2] > 0

    def json_chunk(path):
        data = path.read_bytes()
        return json.loads(data[20:20 + struct.unpack_from("<I", data, 12)[0]])

    def triangles(doc):
        return sum(doc["accessors"][p["indices"]]["count"] // 3 for m in doc["meshes"] for p in m["primitives"])

    lod = load_props(tmp_path / "manifest.json", prefer_lod=True)["dualsense"].file
    assert glb_credit(lod) == glb_credit(props["dualsense"].file)
    assert triangles(json_chunk(lod)) < triangles(json_chunk(props["dualsense"].file)) / 3
    case = json_chunk(props["game_case"].file)
    index, material = next((i, m) for i, m in enumerate(case["materials"]) if m["name"] == "cover_gti_vi")
    texture = material["pbrMetallicRoughness"]["baseColorTexture"]["index"]
    assert "bufferView" in case["images"][case["textures"][texture]["source"]]
    assert any(p.get("material") == index and "TEXCOORD_0" in p["attributes"]
               for m in case["meshes"] for p in m["primitives"])


ATTACH_SCRIPT = """
import json, math
import bpy
from mathutils import Vector
from cf.rbx.blender.clock import bf
from cf.rbx.blender.props import HAND_BONES, HIPS_BONE, spot_offset, stage_prop

scene = bpy.context.scene
root = bpy.data.objects.new("kid.root", None)
scene.collection.objects.link(root)
rig_data = bpy.data.armatures.new("rig")
rig = bpy.data.objects.new("rig", rig_data)
scene.collection.objects.link(rig)
rig.parent = root
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
for name, x in ((HAND_BONES["right"], 0.3), (HAND_BONES["left"], -0.3), (HIPS_BONE, 0.0)):
    bone = rig_data.edit_bones.new(name)
    bone.head, bone.tail = (x, 0, 1), (x, 0, 1.2)
bpy.ops.object.mode_set(mode="OBJECT")
root.scale = (0.5, 0.5, 0.5)
root.location = (1.0, 0.0, 0.0)
root.rotation_euler = (0, 0, math.radians(90))
scene.frame_set(1)
grips = {"right": ((0, 0, 0), (0, 0, 0)), "left": ((0, 0, 0), (0, 0, 0))}

def make(name):
    obj = bpy.data.objects.new(name, None)
    scene.collection.objects.link(obj)
    return obj

truck, pad, plate, tx, box = (make(n) for n in ("prop.truck", "prop.pad", "prop.plate", "prop.tx", "prop.box"))
stage_prop(truck, {"id": "truck", "pos": [2.0, 0.0], "facing": 90,
                   "path": [{"pos": [2.0, 2.0], "at": 10}]}, {}, {}, {}, start=0, frames=30)
stage_prop(pad, {"id": "pad", "states": [{"at": 0, "held_by": "kid", "with": {"held_by": "kid", "hand": "left"}},
                                         {"at": 20, "on": "truck", "rotation_deg": [180, 0, 0]}]},
           {}, {}, {"kid": rig}, start=0, hand_grips=grips, carriers={"truck": (truck, (0.0, 0.1, 0.25))})
stage_prop(plate, {"id": "plate", "held_by": "kid", "hand": "both"}, {}, {}, {"kid": rig}, start=0, hand_grips=grips)
stage_prop(tx, {"id": "tx", "worn_by": "kid", "spot": "back_pocket"}, {}, {}, {"kid": rig}, start=0,
           spots={("kid", "back_pocket"): spot_offset(root, rig, (0.3, -0.33, 0.74))})
stage_prop(box, {"id": "box", "mark": "rug", "facing": 90}, {"rug": (0.0, 3.0, 0.0)}, {}, {}, start=0)

def at(obj, f):
    scene.frame_set(bf(f))
    return [round(v, 4) for v in obj.matrix_world.translation]

out = {"truck": [at(truck, 0), at(truck, 5), at(truck, 15)], "pad_two": at(pad, 5), "plate": at(plate, 5),
       "pad_on": at(pad, 25), "tx": at(tx, 0), "box": at(box, 0)}
scene.frame_set(bf(25))
out["pad_up"] = [round(v, 4) for v in pad.matrix_world.to_quaternion() @ Vector((0, 0, 1))]
scene.frame_set(bf(0))
out["box_yaw"] = round(math.degrees(box.matrix_world.to_euler().z), 2)
print("RESULT" + json.dumps(out))
"""


@pytest.mark.skipif(not BLENDER.is_file(), reason="Blender is not installed")
def test_props_ride_two_hands_a_carrier_a_body_spot_and_a_path_in_blender(tmp_path):
    script = tmp_path / "attach.py"
    script.write_text(ATTACH_SCRIPT, encoding="utf-8")
    run = subprocess.run([str(BLENDER), "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code",
                          "1", "--python", str(script)], capture_output=True, text=True, timeout=120,
                         env={**os.environ, "PYTHONPATH": str(SRC)})
    assert run.returncode == 0, run.stderr[-2000:]
    r = json.loads(next(line for line in run.stdout.splitlines() if line.startswith("RESULT"))[6:])
    assert r["truck"] == [[2.0, 0.0, 0.0], [2.0, 1.0, 0.0], [2.0, 2.0, 0.0]]
    assert r["pad_two"] == pytest.approx([1.0, 0.0, 0.5], abs=1e-3)
    assert r["plate"] == pytest.approx([1.0, 0.0, 0.5], abs=1e-3)
    assert r["pad_on"] == pytest.approx([1.9, 2.0, 0.25], abs=1e-3)
    assert r["pad_up"] == pytest.approx([0.0, 0.0, -1.0], abs=1e-3)
    assert r["tx"] == pytest.approx([1.0 + 0.33 * 0.5, 0.3 * 0.5, 0.37], abs=1e-3)
    assert r["box"] == [0.0, 3.0, 0.0] and r["box_yaw"] == pytest.approx(90.0)


DRIVE_SCRIPT = """
import json, math, warnings
import bpy
from cf.rbx.blender.build import drive_vehicle, key_cables, key_set_state
from cf.rbx.blender.clock import bf
from cf.rbx.blender.props import stage_prop
from cf.rbx.props import NOSE_HEADING, Vehicle

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.fps = 30

def empty(name, parent=None, location=(0, 0, 0)):
    obj = bpy.data.objects.new(name, None)
    scene.collection.objects.link(obj)
    obj.parent, obj.location = parent, location
    return obj

truck = empty("prop.truck")
nose = empty("Nose", truck, (0.4, 0.0, 0.1))
bpy.ops.mesh.primitive_cylinder_add(radius=0.1, depth=0.05, location=(0.25, -0.2, 0.1), rotation=(math.pi / 2, 0, 0))
tyre = bpy.context.object
tyre.name, tyre.parent = "Tyre", truck
bolt = empty("Bolt", truck, (0.25, -0.2, 0.15))
vehicle = Vehicle("+X", "Y", 0.1, (("Tyre", "Bolt"),))
prop = {"id": "truck", "vehicle": True, "pos": [0.0, 0.0], "path": [{"pos": [0.0, 1.0], "at": 10}]}
stage_prop(truck, prop, {}, {}, {}, start=100, frames=20, nose_deg=NOSE_HEADING["+X"])
drive_vehicle(truck, prop, vehicle, {}, lambda f: 100 + f, 30)
parked = empty("prop.parked")
empty("Hood", parked, (0.4, 0.0, 0.1))
stage_prop(parked, {"id": "parked", "pos": [3.0, 0.0], "facing": 90}, {}, {}, {}, start=100,
           nose_deg=NOSE_HEADING["+X"])

def at(obj, f):
    scene.frame_set(bf(f))
    return [round(v, 4) for v in obj.matrix_world.translation]

out = {"nose": at(nose, 110), "bolt": at(bolt, 110), "tyre": at(tyre, 110), "hood": at(bpy.data.objects["Hood"], 100)}
scene.frame_start, scene.frame_end = bf(100), bf(119)
port = empty("prop.port", None, (5.0, 0.0, 0.0))
with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter("always")
    printed = key_cables(scene, {"id": "s9", "cables": [{"prop": "truck", "port_prop": "port", "length_m": 0.5}]},
                         {"truck": truck, "port": port}, 100)
out["cable"] = [o.name for o in bpy.data.objects if o.name.startswith("Controller lead")]
out["printed"] = printed
record = empty("lp pivot")
room = {"objects": {"lp": {"states": ["stopped", "spinning"], "parts": [{"object": "lp pivot", "transforms": {
    "stopped": {"location": [1.0, 2.0, 0.8], "rotation_deg": [0, 0, 30]},
    "spinning": {"location": [1.0, 2.0, 0.8], "rotation_deg": [0, 0, 390]}}}]}}}
key_set_state({"frames": 20, "set_state": [{"object": "lp", "state": "spinning", "at": 5}]}, room, 100, 30)
scene.frame_set(bf(115))
out["lp"] = [round(v, 4) for v in record.rotation_euler] + [round(v, 4) for v in record.location]
print("RESULT" + json.dumps(out))
"""


@pytest.mark.skipif(not BLENDER.is_file(), reason="Blender is not installed")
def test_a_vehicle_drives_nose_first_a_cable_reports_overextension_and_a_record_spins(tmp_path):
    script = tmp_path / "drive.py"
    script.write_text(DRIVE_SCRIPT, encoding="utf-8")
    run = subprocess.run([str(BLENDER), "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code",
                          "1", "--python", str(script)], capture_output=True, text=True, timeout=120,
                         env={**os.environ, "PYTHONPATH": str(SRC)})
    assert run.returncode == 0, run.stderr[-2000:]
    r = json.loads(next(line for line in run.stdout.splitlines() if line.startswith("RESULT"))[6:])
    assert r["nose"] == pytest.approx([0.0, 1.4, 0.1], abs=1e-3)
    assert r["tyre"] == pytest.approx([0.2, 1.25, 0.1], abs=1e-3)
    angle = 1.0 / 0.1
    assert r["bolt"] == pytest.approx([0.2, 1.25 + 0.05 * math.sin(angle), 0.1 + 0.05 * math.cos(angle)], abs=1e-3)
    assert r["hood"] == pytest.approx([2.6, 0.0, 0.1], abs=1e-3)
    assert r["cable"] == ["Controller lead"]
    assert len(r["printed"]) == 1 and r["printed"][0].startswith("WARN cable s9: prop.truck exceeded the 0.5 m")
    assert "episode frames [100, 101" in r["printed"][0]
    turn = math.radians(30) + math.tau * (100 / 3) / 60 * 10 / 30
    assert r["lp"] == pytest.approx([0.0, 0.0, turn, 1.0, 2.0, 0.8], abs=1e-3)


COPIES_SCRIPT = """
import json
import bpy
from cf.rbx.blender.build import SET_PROP_COPIES, hide_set_copies

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
for name in list(SET_PROP_COPIES)[:2]:
    root = bpy.data.objects.new(name, None)
    scene.collection.objects.link(root)
    bpy.ops.mesh.primitive_cube_add(size=0.1)
    bpy.context.object.name = name + " mesh"
    bpy.context.object.parent = root
hide_set_copies({"id": "s9", "props": [{"id": "dualsense", "held_by": "big_bro"}, {"id": "burger", "mark": "rug"},
                                       {"id": "rc_truck", "mark": "rug"}]})
print("RESULT" + json.dumps({name: [o.hide_render for o in (bpy.data.objects[name], *bpy.data.objects[name].children)]
                             for name in list(SET_PROP_COPIES)[:2]}))
"""


@pytest.mark.skipif(not BLENDER.is_file(), reason="Blender is not installed")
def test_a_listed_prop_hides_the_sets_own_copy_for_the_shot(tmp_path):
    script = tmp_path / "copies.py"
    script.write_text(COPIES_SCRIPT, encoding="utf-8")
    run = subprocess.run([str(BLENDER), "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code",
                          "1", "--python", str(script)], capture_output=True, text=True, timeout=120,
                         env={**os.environ, "PYTHONPATH": str(SRC)})
    assert run.returncode == 0, run.stderr[-2000:]
    r = json.loads(next(line for line in run.stdout.splitlines() if line.startswith("RESULT"))[6:])
    assert r == {"family_home.living.DualSense": [True, True], "family_home.living.PS5": [False, False]}
    assert "WARN set_copy s9: family_home.lil.Lime RC truck is not in the set" in run.stdout


FLIP_SCRIPT = """
import json
import bpy
from mathutils import Matrix, Vector
from cf.rbx.blender.clock import bf
from cf.rbx.blender.props import stage_prop

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
tray = bpy.data.objects.new("prop.tray", None)
scene.collection.objects.link(tray)
tray.location = (1.0, 2.0, 0.5)
pad = bpy.data.objects.new("prop.pad", None)
scene.collection.objects.link(pad)
bpy.ops.mesh.primitive_cube_add(size=1, location=(4.0, 4.0, 2.03), scale=(0.2, 0.1, 0.06))
body = bpy.context.object
bpy.context.view_layer.update()
pad.location = (5.0, 5.0, 3.0)
world = Matrix.Translation((-4.0, -4.0, -2.0)) @ body.matrix_world
body.parent = pad
body.matrix_parent_inverse = Matrix.Identity(4)
body.matrix_basis = world
stage_prop(pad, {"id": "pad", "states": [{"at": 0, "on": "tray", "visible": False},
                                         {"at": 29, "on": "tray", "rotation_deg": [180, 0, 0]}]},
           {}, {}, {}, start=0, carriers={"tray": (tray, (0.0, 0.0, 0.02))})
scene.frame_set(bf(34))
corners = [body.matrix_world @ Vector(c) for c in body.bound_box]
lo = [min(c[i] for c in corners) for i in range(3)]
hi = [max(c[i] for c in corners) for i in range(3)]
up = pad.matrix_world.to_quaternion() @ Vector((0, 0, 1))
print("RESULT" + json.dumps({"lo": lo, "hi": hi, "up_z": up.z, "shown": not body.hide_render}))
"""


@pytest.mark.skipif(not BLENDER.is_file(), reason="Blender is not installed")
def test_a_carried_prop_turned_face_down_rests_on_the_carry_point(tmp_path):
    script = tmp_path / "flip.py"
    script.write_text(FLIP_SCRIPT, encoding="utf-8")
    run = subprocess.run([str(BLENDER), "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code",
                          "1", "--python", str(script)], capture_output=True, text=True, timeout=120,
                         env={**os.environ, "PYTHONPATH": str(SRC)})
    assert run.returncode == 0, run.stderr[-2000:]
    r = json.loads(next(line for line in run.stdout.splitlines() if line.startswith("RESULT"))[6:])
    assert r["shown"] and r["up_z"] == pytest.approx(-1.0, abs=1e-3)
    assert r["lo"][2] == pytest.approx(0.52, abs=1e-3) and r["hi"][2] == pytest.approx(0.58, abs=1e-3)
    assert (r["lo"][0] + r["hi"][0]) / 2 == pytest.approx(1.0, abs=1e-3)
    assert (r["lo"][1] + r["hi"][1]) / 2 == pytest.approx(2.0, abs=1e-3)


NEW_PROPS_SCRIPT = """
import json, sys
from pathlib import Path
import bpy
from mathutils import Vector
from cf.rbx.blender import prop_library as lib
from cf.rbx.blender.build import prop_object
from cf.rbx.props import CATALOGUE, load_props

base, iphone = map(Path, sys.argv[-2:])
wanted = ("iphone", "iphone_2", "tv_remote", "tv_remote_2", "router", "hot_sauce", "transmitter")
lib.CATALOGUE = {key: CATALOGUE[key] for key in wanted}
manifest = lib.build([iphone], base / "props")
dims = {}
for prop_id, spec in load_props(manifest).items():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    root = prop_object(bpy.context.scene, prop_id, spec)
    bpy.context.view_layer.update()
    corners = [o.matrix_world @ Vector(c) for o in root.children for c in o.bound_box]
    dims[prop_id] = [max(c[i] for c in corners) - min(c[i] for c in corners) for i in range(3)]
print("RESULT" + json.dumps({"manifest": str(manifest), "dims": dims}))
"""


def _glb_json(path):
    import struct

    data = Path(path).read_bytes()
    return json.loads(data[20:20 + struct.unpack_from("<I", data, 12)[0]])


def test_new_original_props_are_credited_blocky_models_at_their_size(tmp_path):
    from cf.rbx import series_root
    from cf.rbx.props import glb_credit, load_props

    iphone = series_root() / "props/iphone"
    if not BLENDER.is_file() or not iphone.is_dir() or not (series_root() / "cast/cast.blend").is_file():
        pytest.skip("needs Blender, the installed iPhone and the family cast")
    script = tmp_path / "new_props.py"
    script.write_text(NEW_PROPS_SCRIPT, encoding="utf-8")
    run = subprocess.run([str(BLENDER), "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code",
                          "1", "--python", str(script), "--", str(tmp_path), str(iphone)], text=True,
                         capture_output=True, timeout=300, env={**os.environ, "PYTHONPATH": str(SRC)})
    assert run.returncode == 0, (run.stdout + run.stderr)[-4000:]
    result = json.loads(next(line for line in run.stdout.splitlines() if line.startswith("RESULT"))[6:])
    props = load_props(Path(result["manifest"]))
    dims = result["dims"]

    assert props["iphone_2"].file == props["iphone"].file
    assert props["iphone_2"].grip == props["iphone"].grip
    for prop_id in ("tv_remote", "tv_remote_2", "router", "hot_sauce"):
        prop = props[prop_id]
        assert glb_credit(prop.file)["licence"] == "original"
        assert glb_credit(prop.file)["author"] == "Content Factory"
        assert set(prop.grip) == {"left", "right"}
        assert max(dims[prop_id]) == pytest.approx(prop.size_m, rel=1e-3)

    for remote in ("tv_remote", "tv_remote_2"):
        length, width, height = sorted(dims[remote], reverse=True)
        assert 0.24 <= length <= 0.32 and width < 0.35 * length and height < 0.2 * length

    def body_colour(prop_id):
        doc = _glb_json(props[prop_id].file)
        return next(m["pbrMetallicRoughness"]["baseColorFactor"][:3]
                    for m in doc["materials"] if m["name"].startswith("Remote casing"))

    first, second = body_colour("tv_remote"), body_colour("tv_remote_2")
    assert abs(sum(first) - sum(second)) > 0.9

    transmitter = _glb_json(props["transmitter"].file)
    casing = next(m["pbrMetallicRoughness"]["baseColorFactor"][:3] for m in transmitter["materials"]
                  if m["name"].startswith("Radio casing"))
    assert casing[0] > 0.6 and casing[1] < 0.3 and casing[2] < 0.1
    assert sum(abs(a - b) for a, b in zip(casing, first)) > 0.7
    aerial = next(m["pbrMetallicRoughness"] for m in transmitter["materials"] if m["name"].startswith("Aerial"))
    assert aerial.get("metallicFactor", 1) > 0.5

    router = _glb_json(props["router"].file)
    assert sum(node["name"].startswith("Antenna") for node in router["nodes"]) == 3
    leds = [m for m in router["materials"] if m["name"].startswith("Status LED")]
    assert leds and all(max(m.get("emissiveFactor", [0, 0, 0])) > 0.5 for m in leds)
    assert dims["router"][2] < max(dims["router"][:2])

    sauce = _glb_json(props["hot_sauce"].file)
    red = next(m["pbrMetallicRoughness"]["baseColorFactor"] for m in sauce["materials"]
               if m["name"].startswith("Hot sauce"))
    assert red[0] > 0.5 and red[1] < 0.15 and red[2] < 0.15
    assert any(node["name"].startswith("Chili") for node in sauce["nodes"])
    assert dims["hot_sauce"][2] > 2 * max(dims["hot_sauce"][:2])
    assert 0.2 <= dims["hot_sauce"][2] <= 0.34


OFFICE_SCRIPT = """
import json, sys
from pathlib import Path
import bpy
from mathutils import Vector
from cf.rbx.blender import prop_library as lib
from cf.rbx.blender.build import key_prop_screens, prop_object
from cf.rbx.props import CATALOGUE, load_props

base = Path(sys.argv[-1])
lib.CATALOGUE = {key: CATALOGUE[key] for key in ("laptop", "coffee_cup", "nameplate", "folder")}
manifest = lib.build([base], base / "props")
out = {"manifest": str(manifest), "dims": {}}
for prop_id, spec in load_props(manifest).items():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    root = prop_object(bpy.context.scene, prop_id, spec)
    bpy.context.view_layer.update()
    corners = [o.matrix_world @ Vector(c) for o in root.children for c in o.bound_box]
    out["dims"][prop_id] = [max(c[i] for c in corners) - min(c[i] for c in corners) for i in range(3)]
    if prop_id == "laptop":
        screen = next(o for o in root.children if o.name.split(".")[0] == spec.screen.object)
        normal = (screen.matrix_world.to_3x3() @ screen.data.polygons[0].normal).normalized()
        size = [(screen.matrix_world @ screen.data.vertices[i].co) for i in (0, 1, 3)]
        body = next(o for o in root.children if o.name.split(".")[0] == "Laptop body")
        index = [m.name.split(".")[0] for m in body.data.materials].index("Laptop bezel")
        lid = next(p for p in body.data.polygons if p.material_index == index)
        lid_point = body.matrix_world @ body.data.vertices[lid.vertices[0]].co
        lift = min((screen.matrix_world @ v.co - lid_point).dot(normal) for v in screen.data.vertices)
        out["screen"] = {"normal": list(normal), "uv": len(screen.data.uv_layers), "lift": lift,
                         "aspect": (size[1] - size[0]).length / (size[2] - size[0]).length}
        image = base / "screens" / "error.png"
        image.parent.mkdir(exist_ok=True)
        picture = bpy.data.images.new("error", 16, 9)
        picture.filepath_raw = str(image)
        picture.file_format = "PNG"
        picture.save()
        shot = {"screens": [{"surface": "laptop", "image": "screens/error.png", "at": 3},
                            {"surface": "board", "image": "screens/error.png", "at": 0}]}
        key_prop_screens(shot, {"laptop": root}, {"laptop": spec}, 10, base)
        nodes = screen.active_material.node_tree.nodes
        out["cues"] = sorted(Path(n.image.filepath).name for n in nodes if n.get("cf_cue"))
        out["screen_material_users"] = screen.active_material.get("cf_screen", False)
print("RESULT" + json.dumps(out))
"""


def test_office_props_are_credited_cc0_and_original_models_and_the_laptop_screen_is_a_screen_slot(tmp_path):
    from cf.rbx import series_root
    from cf.rbx.props import glb_credit, load_props

    downloads = series_root().parents[1] / "asset-library/downloads"
    if not BLENDER.is_file() or not (downloads / "kenney-food-kit").is_dir() \
            or not (series_root() / "cast/cast.blend").is_file():
        pytest.skip("needs Blender, the Kenney furniture and food kits and the family cast")
    script = tmp_path / "office.py"
    script.write_text(OFFICE_SCRIPT, encoding="utf-8")
    run = subprocess.run([str(BLENDER), "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code",
                          "1", "--python", str(script), "--", str(tmp_path)], text=True,
                         capture_output=True, timeout=300, env={**os.environ, "PYTHONPATH": str(SRC)})
    assert run.returncode == 0, (run.stdout + run.stderr)[-4000:]
    result = json.loads(next(line for line in run.stdout.splitlines() if line.startswith("RESULT"))[6:])
    props = load_props(Path(result["manifest"]))
    dims = result["dims"]

    for prop_id in ("laptop", "coffee_cup"):
        credit = glb_credit(props[prop_id].file)
        assert credit["author"] == "Kenney" and credit["licence"] == "CC0-1.0"
        assert credit["source"].startswith("https://kenney.nl/assets/")
    for prop_id in ("nameplate", "folder"):
        assert glb_credit(props[prop_id].file)["licence"] == "original"
    for prop_id, prop in props.items():
        assert max(dims[prop_id]) == pytest.approx(prop.size_m, rel=1e-3)
        assert set(prop.grip) == {"left", "right"}
    assert props["laptop"].screen.object == "Laptop screen"
    assert props["laptop"].screen.uv_bounds == (0, 0, 1, 1)
    assert all(props[p].screen is None for p in ("coffee_cup", "nameplate", "folder"))
    normal = result["screen"]["normal"]
    assert normal[1] < -0.8 and normal[2] > 0.2
    assert result["screen"]["uv"] == 1
    assert 0.003 <= result["screen"]["lift"] <= 0.006
    assert result["screen"]["aspect"] == pytest.approx(0.9 / 0.52, rel=1e-3)
    assert result["cues"] == ["error.png"] and result["screen_material_users"]

    plate = _glb_json(props["nameplate"].file)
    assert sum(node["name"].startswith("Crown point") for node in plate["nodes"]) == 6
    assert dims["nameplate"][2] < 0.2 and dims["folder"][2] < 0.03
    width, depth, height = dims["laptop"]
    assert width == pytest.approx(0.46, rel=1e-3) and 0.25 < height < width and depth > 0.3
