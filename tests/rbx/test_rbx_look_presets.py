import errno
import os
import shutil
import struct
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from cf.rbx.blender import look
from cf.rbx.blender.render import check_space


@pytest.mark.parametrize("aspect, size, file_format", [
    ("vertical", [1080, 1290], "PNG"),
    ("landscape", [1920, 1080], "WEBP"),
])
def test_picture_preset_keeps_episode_one_vertical_framing(aspect, size, file_format):
    assert look.preset(aspect) == {
        "resolution": size, "sensor_fit": "VERTICAL", "sensor_mm": 36.0, "file_format": file_format,
    }


def test_landscape_scene_and_previews_in_blender(tmp_path):
    """Check the Blender scene and the lossless bitstream inside its WebP container."""
    blender = Path(os.environ.get("CF_BLENDER", "/Applications/Blender.app/Contents/MacOS/Blender"))
    if not blender.is_file():
        pytest.skip("Blender is not installed")
    script = tmp_path / "probe.py"
    script.write_text("""
import sys
import bpy
from cf.rbx.blender.look import apply_look, load_preset, PICTURE_SIZE

scene = bpy.context.scene
settings = scene.render.image_settings
apply_look(scene, "day", 30, "landscape")
assert (scene.render.resolution_x, scene.render.resolution_y) == PICTURE_SIZE["landscape"] == (1920, 1080)
assert scene.render.resolution_percentage == 100
assert (scene.camera.data.sensor_fit, scene.camera.data.sensor_height) == ("VERTICAL", 36.0)
assert settings.file_format == "WEBP"
bpy.data.images.new("probe", 8, 8).save_render(sys.argv[-1], scene=scene)
for aspect in ("landscape", "vertical"):
    apply_look(scene, "day", 30, aspect=aspect, preview=True)
    assert (scene.render.resolution_x, scene.render.resolution_y) == PICTURE_SIZE[aspect]
    assert scene.render.resolution_percentage == 25
custom = load_preset()
custom["samples"] = 16
del custom["presets"]
apply_look(scene, "night", 60, look=custom)
assert scene.eevee.taa_render_samples == 16
assert scene.render.fps == 60
assert (scene.render.resolution_x, scene.render.resolution_y) == (1080, 1290)
assert scene.render.resolution_percentage == 100
assert settings.file_format == "PNG"
""")
    probe = tmp_path / "probe.webp"
    subprocess.run(
        [str(blender), "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code", "1",
         "--python", str(script), "--", str(probe)],
        check=True, timeout=60, env={**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[2] / "src")},
    )
    with probe.open("rb") as stream:
        assert stream.read(12)[8:] == b"WEBP"
        while header := stream.read(8):
            kind, length = struct.unpack("<4sI", header)
            if kind in (b"VP8 ", b"VP8L"):
                assert kind == b"VP8L"
                break
            stream.seek(length + length % 2, 1)
        else:
            pytest.fail("missing WebP image data")


def test_check_space_before_creating_output(tmp_path, monkeypatch):
    output = tmp_path / "new" / "frames"
    gib = 1024 ** 3
    free = 10 * gib

    def disk_usage(path):
        assert path == tmp_path
        return SimpleNamespace(free=free)

    monkeypatch.setattr(shutil, "disk_usage", disk_usage)
    check_space(output)
    free -= 1
    with pytest.raises(OSError, match="10 GiB") as exc:
        check_space(output)
    assert exc.value.errno == errno.ENOSPC
    assert str(output) in str(exc.value)
    check_space(output, floor_gb=2)
