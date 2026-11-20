import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from cf.rbx.blender.clock import Clock, bf, mf
from cf.rbx.blender.look import LOOK_PATH, load_preset, resolve_fps
from cf.rbx.blender.props import prop_anchor
from cf.rbx.blender.render import frame_path, render_frames, render_shot
from cf.rbx.blender.shots import CAMERA_FRAMING, camera_framing, impulse_offsets
from cf.rbx.episode import CAMERAS, FPS


def test_preset_matches_the_picture_window():
    preset = load_preset()
    style = json.loads(LOOK_PATH.with_name("style.json").read_text())
    picture = style["layout"]["picture"]

    assert preset["output"]["resolution"] == [picture["w"], picture["h"]]
    assert preset["output"]["fps_presets"] == list(FPS)
    assert resolve_fps(preset) == 30
    assert resolve_fps(preset, 60) == 60
    assert preset["engine"]["render_engine"] == "EEVEE"
    assert preset["bloom"]["type"] == "bloom"
    assert 0 < preset["bloom"]["mix"] <= 1
    assert preset["saturation"] > 1
    assert preset["depth_of_field"] is preset["motion_blur"] is False


@pytest.mark.parametrize("rate", [24, 29.97, 60.0, "60"])
def test_reject_unsupported_fps(rate):
    with pytest.raises(ValueError, match="unsupported Roblox family frame rate"):
        resolve_fps(load_preset(), rate)


def test_clock_resolves_local_master_and_blender_frames():
    clock = Clock({"fps": 60, "shots": [{"id": "s01", "frames": 45}, {"id": "s02", "frames": 6}]})

    assert clock.fps == 60
    assert clock.order == ("s01", "s02")
    assert clock.frames == 51
    assert clock.span("s01") == (0, 45)
    assert clock.span("s02") == (45, 51)
    assert clock.bspan("s02") == (46, 51)
    assert clock.at("s02", 0) == 45
    assert clock.bat("s02", 5) == 51
    assert bf(0) == 1
    assert mf(51) == 50
    with pytest.raises(ValueError, match="outside the shot"):
        clock.at("s02", 6)


def test_camera_framing_follows_the_frozen_presets_and_bearing():
    assert set(CAMERA_FRAMING) == set(CAMERAS)
    (x, y, z), lens = camera_framing("wide")
    offset, rotated_lens = camera_framing("wide", bearing=90, distance_scale=0.5)
    assert offset == pytest.approx((-y / 2, x / 2, z / 2))
    assert rotated_lens == lens
    assert camera_framing("floor")[0][2] < z
    assert camera_framing("face_xcu")[1] > lens


@pytest.mark.parametrize("kind", ["shake", "snap_zoom"])
def test_impulse_starts_on_the_cue_and_decays_at_either_rate(kind):
    rest = (0.0, 0.0, 1.0)
    at_30 = dict(impulse_offsets({"kind": kind, "at": 2}, 20, 30))
    at_60 = dict(impulse_offsets({"kind": kind, "at": 4}, 40, 60))

    assert at_30[1] == at_60[3] == rest
    assert at_30[2] == at_60[4] != rest
    assert at_30[5] == at_60[10] == rest
    assert list(impulse_offsets({"kind": kind, "at": 2}, 3, 30)) == [(1, rest), (2, at_30[2])]


def test_prop_marks_keep_furniture_height():
    marks = {"counter": (2, 3, 1.1), "rug": (1, -2)}
    assert prop_anchor({"mark": "counter"}, marks) == (2, 3, 1.1)
    assert prop_anchor({"mark": "rug"}, marks, floor_z=0.2) == (1, -2, 0.2)
    assert prop_anchor({"pos": [1, -2]}, marks, floor_z=0.2) == (1, -2, 0.2)


def _mock_render(monkeypatch, *, fail_on=None):
    scene = SimpleNamespace(
        frame_current=7,
        frame_subframe=0.5,
        camera="current camera",
        name="Test",
        render=SimpleNamespace(filepath="original", image_settings=SimpleNamespace(file_format="PNG")),
    )

    def set_frame(frame, subframe=0.0):
        scene.frame_current = frame
        scene.frame_subframe = subframe
        scene.camera = f"camera at {frame}"

    def render(**kwargs):
        assert kwargs == {"scene": "Test", "write_still": True}
        # Simulate Blender writing before failing to finish the current still.
        Path(scene.render.filepath).write_text(str(scene.frame_current))
        return {"CANCELLED"} if fail_on == scene.frame_current else {"FINISHED"}

    scene.frame_set = set_frame
    monkeypatch.setitem(sys.modules, "bpy", SimpleNamespace(ops=SimpleNamespace(
        render=SimpleNamespace(render=render),
    )))
    return scene


def test_render_shot_uses_master_names_and_one_based_blender_frames(tmp_path, monkeypatch):
    scene = _mock_render(monkeypatch)
    output = render_shot(scene, {"frames": 2}, tmp_path, start=4)
    assert output == [tmp_path / "0004.png", tmp_path / "0005.png"]
    assert [path.read_text() for path in output] == ["5", "6"]
    assert scene.render.filepath == "original"
    assert (scene.frame_current, scene.frame_subframe, scene.camera) == (7, 0.5, "current camera")


def test_failed_frame_keeps_prior_png_and_restores_scene(tmp_path, monkeypatch):
    scene = _mock_render(monkeypatch, fail_on=2)
    output = frame_path(tmp_path, 1)
    output.write_text("previous render")

    with pytest.raises(RuntimeError, match="episode frame 1"):
        render_frames(scene, [0, 1], tmp_path)

    assert output.read_text() == "previous render"
    assert frame_path(tmp_path, 0).read_text() == "1"
    assert scene.render.filepath == "original"
    assert (scene.frame_current, scene.frame_subframe, scene.camera) == (7, 0.5, "current camera")
    assert sorted(path.name for path in tmp_path.iterdir()) == ["0000.png", "0001.png"]
