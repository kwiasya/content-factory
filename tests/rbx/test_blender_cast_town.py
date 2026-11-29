"""Run this same file inside factory-startup Blender to read the town roles' head parts per outfit."""

import json
import os
import subprocess
import sys
from pathlib import Path


def _parts(out):
    import bpy
    from cf.rbx.blender.cast import build_character, head_parts, set_outfit

    found = {}
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mailman = build_character("mailman")
    found["mailman"] = sorted(name.split(".", 1)[1] for name in head_parts(mailman))
    found["mailman_meshes"] = sorted(name.split(".", 1)[1] for name in mailman.meshes)
    teacher = build_character("teacher")
    found["teacher"] = [name.split(".", 1)[1] for name in head_parts(teacher)]
    set_outfit(teacher, "bare_eyes")
    found["bare_eyes"] = [name.split(".", 1)[1] for name in head_parts(teacher)]
    found["hidden"] = bpy.data.objects["teacher.teacher_glasses"].hide_render
    set_outfit(teacher)
    found["again"] = [name.split(".", 1)[1] for name in head_parts(teacher)]
    found["resident_1"] = [name.split(".", 1)[1] for name in head_parts(build_character("neighbour",
                                                                                         outfit="resident_1"))]
    Path(out).write_text(json.dumps(found))


def test_hats_and_glasses_move_with_the_head_and_follow_the_outfit(tmp_path):
    import pytest

    from cf.rbx.cast import default_cast_root

    blender = Path(os.environ.get("CF_BLENDER", "/Applications/Blender.app/Contents/MacOS/Blender"))
    if not blender.is_file():
        pytest.skip("Blender is not installed")
    if not (default_cast_root() / "characters/teacher/character.json").is_file():
        pytest.skip("channel cast not on this machine")
    out = tmp_path / "parts.json"
    run = subprocess.run(
        [str(blender), "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code", "1",
         "--python", __file__, "--", str(out)],
        capture_output=True, text=True, timeout=600,
    )
    assert run.returncode == 0, run.stderr[-2000:]
    found = json.loads(out.read_text())
    assert found["mailman"] == ["crop_black", "head", "mail_cap"]
    assert "mail_bag" in found["mailman_meshes"]
    assert found["teacher"] == found["again"] == ["head", "teacher_glasses", "crop_chestnut"]
    assert found["bare_eyes"] == ["head", "crop_chestnut"] and found["hidden"]
    assert found["resident_1"] == ["head", "brown_bun"]


if __name__ == "__main__":
    _parts(sys.argv[-1])
