import json
import os
import subprocess
from pathlib import Path

import pytest

from cf.rbx.blender import look

BLENDER = Path(os.environ.get("CF_BLENDER", "/Applications/Blender.app/Contents/MacOS/Blender"))
SRC = Path(__file__).resolve().parents[2] / "src"
STYLE = Path(__file__).resolve().parent / "fixtures" / "style-full.json"


def test_only_a_preset_with_a_frame_window_aims_faces(monkeypatch):
    monkeypatch.setattr(look, "STYLE_PATH", STYLE)
    assert look.face_aim_y("vertical_full") == 900
    assert look.face_aim_y("vertical") is None
    assert look.face_aim_y("landscape") is None


def test_the_format_face_aim_sits_between_the_title_box_and_the_bottom_of_the_face_keep_in():
    style = json.loads(look.STYLE_PATH.read_text(encoding="utf-8"))
    title = style["layout_full"]["title_box"]
    aim = look.face_aim_y("vertical_full")
    assert title["y"] + title["h"] < aim < style["safe_zone"]["face_keep_in"]["y1"]
    assert 860 <= aim <= 960


AIM_SCRIPT = """
import json
import bpy
from cf.rbx.blender import look
from cf.rbx.blender.look import apply_look
from cf.rbx.blender.shots import aim_face, head_boxes, make_camera

look.STYLE_PATH = STYLE
out = {}
for key in ("vertical_full", "vertical"):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    apply_look(scene, "day", 30, key)
    bpy.ops.mesh.primitive_cube_add(size=0.4, location=(0.3, 1.0, 0.75))
    bpy.context.object.name = "head_a"
    shot = {"id": "s01", "camera": "face_xcu", "subject": "a", "frames": 12, "cast": [],
            "impulses": [{"kind": "punch_in", "at": 2}],
            "camera_override": {"pos": [0.0, -3.0, 1.0], "rot": [90.0, 0.0, 0.0], "lens": 30.0}}
    camera = make_camera(scene, shot, start=5, aspect=key)
    scene.camera = camera
    before = head_boxes(scene, camera, {"a": "head_a"}, 5, 12)["a"]
    aim_face(scene, camera, shot, {"a": "head_a"}, 5, key)
    out[key] = {"before": before, "after": head_boxes(scene, camera, {"a": "head_a"}, 5, 12)["a"],
                "shift": [camera.data.shift_x, camera.data.shift_y]}
print("RESULT" + json.dumps(out))
"""


@pytest.mark.skipif(not BLENDER.is_file(), reason="Blender is not installed")
def test_a_face_shot_in_the_full_layout_moves_its_head_span_to_the_face_aim(tmp_path):
    path = tmp_path / "probe.py"
    path.write_text(AIM_SCRIPT.replace("STYLE_PATH = STYLE", f"STYLE_PATH = {str(STYLE)!r}"), encoding="utf-8")
    run = subprocess.run([str(BLENDER), "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code",
                          "1", "--python", str(path)], capture_output=True, text=True, timeout=120,
                         env={**os.environ, "PYTHONPATH": str(SRC)})
    assert run.returncode == 0, run.stderr[-2000:]
    result = json.loads(next(line for line in run.stdout.splitlines() if line.startswith("RESULT"))[6:])
    full = result["vertical_full"]
    top, bottom = min(b[1] for b in full["after"]), max(b[3] for b in full["after"])
    assert (top + bottom) / 2 == pytest.approx(900, abs=1.0)
    first, moved = full["before"][0], full["after"][0]
    assert moved[0] == pytest.approx(first[0], abs=0.5) and moved[2] == pytest.approx(first[2], abs=0.5)
    assert moved[3] - moved[1] == pytest.approx(first[3] - first[1], abs=0.5)
    assert result["vertical"]["after"] == result["vertical"]["before"]
    assert result["vertical"]["shift"] == [0.0, 0.0]
