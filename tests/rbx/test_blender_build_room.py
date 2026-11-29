import json
import os
import subprocess
from pathlib import Path

import pytest

BLENDER = Path(os.environ.get("CF_BLENDER", "/Applications/Blender.app/Contents/MacOS/Blender"))
SRC = Path(__file__).resolve().parents[2] / "src"

HALL_SCRIPT = """
import json
import bpy
from pathlib import Path
from cf.rbx.actions import load_library
from cf.rbx.blender.build import build_shot, load_faces
from cf.rbx.props import load_props

shot = {"id": "s001", "set": "family_home", "room": "hall", "camera": "wide", "frames": 2, "cast": [],
        "light": "night"}
episode = {"schema": "cf-rbx-episode/2", "fps": 30, "aspect": "landscape", "shots": [shot]}
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
build_shot(scene, episode, shot, 0, library=load_library(), faces=load_faces(), props=load_props(),
           episode_dir=Path("."))
lights = sorted(o.name for o in scene.objects if o.type == "LIGHT" and "Hall practical" in o.name
                and not o.hide_render)
print("RESULT" + json.dumps({"lights": lights}))
"""


@pytest.mark.skipif(not BLENDER.is_file(), reason="Blender is not installed")
def test_a_family_home_hall_shot_builds_with_its_practicals_lit_at_night(tmp_path):
    script = tmp_path / "hall.py"
    script.write_text(HALL_SCRIPT, encoding="utf-8")
    run = subprocess.run([str(BLENDER), "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code",
                          "1", "--python", str(script)], capture_output=True, text=True, timeout=300,
                         env={**os.environ, "PYTHONPATH": str(SRC)})
    assert run.returncode == 0, run.stderr[-2000:]
    r = json.loads(next(line for line in run.stdout.splitlines() if line.startswith("RESULT"))[6:])
    assert len(r["lights"]) == 3
