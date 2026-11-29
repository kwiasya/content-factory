"""Run this same file inside factory-startup Blender: seam_report reads a bound loop's evaluated armature pose."""

import json
import os
import subprocess
import sys
from pathlib import Path


def _probe(out):
    import math

    import bpy
    from cf.rbx.blender.loop_check import seam_report

    bpy.ops.wm.read_factory_settings(use_empty=True)
    arm = bpy.data.armatures.new("rig")
    rig = bpy.data.objects.new("rig", arm)
    bpy.context.scene.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    for name, head, tail, parent in (("hips", (0, 0, 1), (0, 0, 1.2), None), ("arm", (0, 0, 1.2), (0, 0, 1.6), "hips")):
        bone = arm.edit_bones.new(name)
        bone.head, bone.tail = head, tail
        if parent:
            bone.parent = arm.edit_bones[parent]
    bpy.ops.object.mode_set(mode="OBJECT")
    results = {}
    for clip, turn, drift in (("swing", lambda f: 30 * math.cos(2 * math.pi * f / 20), 0.0),
                              ("kink", lambda f: 30 * abs(f - 10) / 10, 0.0),
                              ("drift", lambda f: 0.0, 0.01)):
        action = bpy.data.actions.new(clip)
        rig.animation_data_create().action = action
        for f in range(21):
            pose = rig.pose.bones["arm"]
            pose.rotation_mode = "XYZ"
            pose.rotation_euler = (math.radians(turn(f)), 0, 0)
            pose.keyframe_insert("rotation_euler", frame=f)
            hips = rig.pose.bones["hips"]
            hips.location = (drift * f, 0, 0)
            hips.keyframe_insert("location", frame=f)
        for curve in (c for layer in action.layers for strip in layer.strips for bag in strip.channelbags
                      for c in bag.fcurves):
            for point in curve.keyframe_points:
                point.interpolation = "LINEAR"
        results[clip] = seam_report(rig, clip, (0, 20))
    Path(out).write_text(json.dumps(results))


def test_seam_report_reads_the_bound_loop_in_blender(tmp_path):
    import pytest

    blender = Path(os.environ.get("CF_BLENDER", "/Applications/Blender.app/Contents/MacOS/Blender"))
    if not blender.is_file():
        pytest.skip("Blender is not installed")
    out = tmp_path / "seams.json"
    run = subprocess.run(
        [str(blender), "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code", "1",
         "--python", __file__, "--", str(out)],
        capture_output=True, text=True, timeout=120,
        env={**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[2] / "src")},
    )
    assert run.returncode == 0, run.stderr[-2000:]
    seams = json.loads(out.read_text())
    assert seams["swing"]["loops"] and seams["swing"]["hitches"] == []
    assert seams["kink"]["loops"]
    assert {h["bone"]: h["kind"] for h in seams["kink"]["hitches"]} == {"arm": "kink"}
    assert seams["drift"]["loops"] is False
    assert {p["bone"] for p in seams["drift"]["pops"]} == {"hips", "arm"}
    assert seams["drift"]["action"] == "drift"


if __name__ == "__main__":
    _probe(sys.argv[-1])
