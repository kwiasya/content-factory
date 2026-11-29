"""Run this same file inside factory-startup Blender to sweep clip handovers on a rig."""

import json
import math
import os
import subprocess
import sys
from pathlib import Path

MAX_STEP_DEG = 45.0


def _quaternions(action, time):
    curves = {}
    for curve in (c for layer in action.layers for strip in layer.strips for bag in strip.channelbags
                  for c in bag.fcurves):
        if curve.data_path.endswith("rotation_quaternion"):
            curves.setdefault(curve.data_path, [0.0] * 4)[curve.array_index] = curve.evaluate(time)
    return curves


def _sweep(out):
    import bpy
    from cf.rbx.actions import load_library
    from cf.rbx.blender.build import play_clips
    from cf.rbx.blender.cast import append_character
    from cf.rbx.blender.clock import bf

    library = load_library()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    character = append_character("mom")
    rig = bpy.data.objects[character.armature]
    clips = sorted(k for k, spec in library.entries.items() if spec.kind == "clip")
    opposed = []
    for first, second in [(a, "idle_fidget") for a in clips] + [("walk_in", b) for b in clips]:
        for track in list(rig.animation_data_create().nla_tracks):
            rig.animation_data.nla_tracks.remove(track)
        play_clips(character, {"role": "mom", "clip": [{"clip": first, "at": 0}, {"clip": second, "at": 20}]},
                   library, 0, 32, 30)
        strips = [track.strips[0] for track in rig.animation_data.nla_tracks]
        bpy.context.scene.frame_set(bf(20))
        a, b = (_quaternions(strip.action, strip.strip_time) for strip in strips[:2])
        for path in a.keys() & b.keys():
            if sum(x * y for x, y in zip(a[path], b[path])) < 0:
                opposed.append((first, second, path))

    for track in list(rig.animation_data.nla_tracks):
        rig.animation_data.nla_tracks.remove(track)
    play_clips(character, {"role": "mom", "clip": [{"clip": "walk_in", "at": 0}, {"clip": "idle_fidget", "at": 22}]},
               library, 0, 44, 30)
    steps, previous = [], None
    for f in range(44):
        bpy.context.scene.frame_set(bf(f))
        directions = {bone.name: (bone.tail - bone.head).normalized() for bone in rig.pose.bones}
        if previous:
            steps.append(max((math.degrees(previous[n].angle(v, 0.0)), f, n) for n, v in directions.items()))
        previous = directions
    Path(out).write_text(json.dumps({"opposed": opposed[:20], "count": len(opposed), "step": max(steps)}))


def test_every_bone_blends_the_short_way_round_at_every_clip_handover(tmp_path):
    import pytest

    blender = Path(os.environ.get("CF_BLENDER", "/Applications/Blender.app/Contents/MacOS/Blender"))
    if not blender.is_file():
        pytest.skip("Blender is not installed")
    out = tmp_path / "sweep.json"
    run = subprocess.run(
        [str(blender), "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code", "1",
         "--python", __file__, "--", str(out)],
        capture_output=True, text=True, timeout=600,
    )
    assert run.returncode == 0, run.stderr[-2000:]
    sweep = json.loads(out.read_text())
    assert sweep["count"] == 0, sweep["opposed"]
    assert sweep["step"][0] <= MAX_STEP_DEG, sweep["step"]


if __name__ == "__main__":
    _sweep(sys.argv[-1])
