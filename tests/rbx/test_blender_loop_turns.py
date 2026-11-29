"""Run this same file inside factory-startup Blender to sample the fast loops on a rig, frame by frame."""

import json
import os
import subprocess
import sys
from pathlib import Path

LOOPS = ("excited_bounce", "beg_kneel")
FRAMES = 40


def _sample(out):
    import bpy
    from cf.rbx.actions import load_library
    from cf.rbx.blender.build import play_clips
    from cf.rbx.blender.cast import append_character
    from cf.rbx.blender.clock import bf

    library = load_library()
    tracks = {}
    for clip in LOOPS:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        character = append_character("lil_bro")
        rig = bpy.data.objects[character.armature]
        play_clips(character, {"role": "lil_bro", "clip": clip}, library, 0, FRAMES, 30)
        frames = []
        for f in range(FRAMES):
            bpy.context.scene.frame_set(bf(f))
            frames.append([list(rig.matrix_world @ bone.head) for bone in rig.pose.bones])
        tracks[clip] = frames
    Path(out).write_text(json.dumps(tracks))


def _distance(a, b):
    return sum(sum((x - y) ** 2 for x, y in zip(p, q)) ** .5 for p, q in zip(a, b))


def test_the_fast_loops_ease_through_each_turn_instead_of_bouncing_off_one_frame(tmp_path):
    import pytest

    blender = Path(os.environ.get("CF_BLENDER", "/Applications/Blender.app/Contents/MacOS/Blender"))
    if not blender.is_file():
        pytest.skip("Blender is not installed")
    out = tmp_path / "loops.json"
    run = subprocess.run(
        [str(blender), "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code", "1",
         "--python", __file__, "--", str(out)],
        capture_output=True, text=True, timeout=600,
    )
    assert run.returncode == 0, run.stderr[-2000:]
    for clip, frames in json.loads(out.read_text()).items():
        step = [_distance(frames[f], frames[f - 1]) for f in range(1, len(frames))]
        fastest = max(step)
        assert fastest > 0, clip
        bounces = [f for f in range(1, len(frames) - 1)
                   if step[f - 1] > 0.25 * fastest and _distance(frames[f + 1], frames[f - 1]) < 0.35 * step[f - 1]]
        assert bounces == [], (clip, bounces, [round(s / fastest, 2) for s in step])


if __name__ == "__main__":
    _sample(sys.argv[-1])
