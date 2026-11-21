import json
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
assert glb_credit(tray.file)["author"] == "original"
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
            "tea_towel", "plate_2", "plate_3", "plate_4"} <= props.keys()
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
