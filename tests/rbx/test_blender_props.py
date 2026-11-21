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
