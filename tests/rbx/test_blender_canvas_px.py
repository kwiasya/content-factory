"""Run this same file inside factory-startup Blender: head boxes stay in canvas pixels at any render percentage."""

import json
import os
import subprocess
import sys
from pathlib import Path


def _probe(out):
    import bpy
    from cf.rbx.blender.shots import head_boxes_cut

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.resolution_x, scene.render.resolution_y = 1080, 1920
    bpy.ops.mesh.primitive_cube_add(size=0.3, location=(0.2, 0, 1.6))
    head = bpy.context.active_object.name
    camera = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
    camera.location = (0, -4, 1.5)
    camera.rotation_euler = (1.5708, 0, 0)
    scene.collection.objects.link(camera)
    scene.camera = camera
    boxes = {}
    for percentage in (100, 25, 200):
        scene.render.resolution_percentage = percentage
        boxes[percentage] = head_boxes_cut(scene, camera, {"lil": head}, 0, 1)[0]["lil"][0]
    Path(out).write_text(json.dumps(boxes))


def test_head_boxes_are_canvas_pixels_at_any_render_percentage(tmp_path):
    import pytest

    blender = Path(os.environ.get("CF_BLENDER", "/Applications/Blender.app/Contents/MacOS/Blender"))
    if not blender.is_file():
        pytest.skip("Blender is not installed")
    out = tmp_path / "boxes.json"
    run = subprocess.run(
        [str(blender), "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code", "1",
         "--python", __file__, "--", str(out)],
        capture_output=True, text=True, timeout=120,
        env={**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[2] / "src")},
    )
    assert run.returncode == 0, run.stderr[-2000:]
    boxes = json.loads(out.read_text())
    assert boxes["100"] is not None and 540 < boxes["100"][0] < 1080
    assert boxes["25"] == pytest.approx(boxes["100"]) and boxes["200"] == pytest.approx(boxes["100"])


if __name__ == "__main__":
    _probe(sys.argv[-1])
