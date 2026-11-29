import json
import math
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from cf.rbx.blender.clock import Clock, bf, mf
from cf.rbx.blender.look import (LOOK_PATH, face_fill_share, fill_power, hex_rgb, light_rig, load_preset,
                                 resolve_fps)
from cf.rbx.blender.props import HAND_BONES, prop_anchor, prop_states, room_anchors, state_at
from cf.rbx.blender.render import frame_path, render_frames, render_shot
from cf.rbx.blender.shots import (
    CAMERA_FRAMING,
    OTS_CLEARANCE_M,
    OTS_OFFSET,
    camera_framing,
    face_point,
    impulse_offsets,
    WIDE_MIN_SPAN_M,
    best_wide,
    fit_lens,
    wide_candidates,
    wide_spread,
    frame_wide,
    framed_cast,
    plan_camera,
    wide_framing,
)
from cf.rbx.episode import BONES, FPS, ROLE_SCALE, SHOT_CAMERAS


def test_preset_matches_the_picture_window():
    preset = load_preset()
    style = json.loads(LOOK_PATH.with_name("style.json").read_text())
    picture = style["layout"]["picture"]

    assert preset["presets"]["vertical"]["resolution"] == [picture["w"], picture["h"]]
    assert "resolution" not in preset["output"]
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
    assert set(CAMERA_FRAMING) == set(SHOT_CAMERAS) - {"two_shot"}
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
        render=SimpleNamespace(filepath="original", image_settings=SimpleNamespace(file_format="PNG"),
                               resolution_x=4, resolution_y=3, resolution_percentage=100),
        rendered=[],
    )

    def set_frame(frame, subframe=0.0):
        scene.frame_current = frame
        scene.frame_subframe = subframe
        scene.camera = f"camera at {frame}"

    def render(**kwargs):
        assert kwargs == {"scene": "Test", "write_still": True}
        Path(scene.render.filepath).write_text(str(scene.frame_current))
        scene.rendered.append((scene.frame_current, scene.render.resolution_percentage))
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


def test_render_shot_uses_webp_suffix_for_landscape(tmp_path, monkeypatch):
    scene = _mock_render(monkeypatch)
    scene.render.image_settings.file_format = "WEBP"
    paths = render_shot(scene, {"frames": 2}, tmp_path, start=8)
    assert paths == [tmp_path / "0008.webp", tmp_path / "0009.webp"]
    assert [path.read_text() for path in paths] == ["9", "10"]


def test_render_frames_scales_the_picture_for_the_render_only(tmp_path, monkeypatch):
    scene = _mock_render(monkeypatch)
    render_frames(scene, [0, 1], tmp_path, scale=2)
    assert scene.rendered == [(1, 200), (2, 200)]
    assert scene.render.resolution_percentage == 100
    with pytest.raises(ValueError, match="scale"):
        render_frames(scene, [0], tmp_path, scale=0)


def test_render_frames_resume_keeps_whole_stills_at_the_scaled_size(tmp_path, monkeypatch):
    from test_render_resume import _png

    scene = _mock_render(monkeypatch)
    _png(frame_path(tmp_path, 0), 8, 6)
    _png(frame_path(tmp_path, 1), 4, 3)
    paths = render_frames(scene, [0, 1, 2], tmp_path, scale=2, resume=True)
    assert paths == [frame_path(tmp_path, f) for f in (0, 1, 2)]
    assert [frame for frame, _ in scene.rendered] == [2, 3]
    assert render_frames(scene, [0], tmp_path, scale=2, resume=True) == [frame_path(tmp_path, 0)]
    assert len(scene.rendered) == 2


def test_render_frames_records_the_fingerprint_of_each_still(tmp_path, monkeypatch):
    from cf.rbx.blender import render as render_mod

    scene = _mock_render(monkeypatch)
    render_frames(scene, [0, 1], tmp_path, fingerprint="abc")
    assert render_mod.read_fingerprints(tmp_path) == {0: "abc", 1: "abc"}


def test_render_frames_stops_when_the_first_still_shows_the_rest_will_not_fit(tmp_path, monkeypatch):
    import errno

    from cf.rbx.blender import render as render_mod

    scene = _mock_render(monkeypatch)
    floor = render_mod.FLOOR_GIB * 1024 ** 3
    monkeypatch.setattr(render_mod.shutil, "disk_usage", lambda p: type("U", (), {"free": floor + 50})())
    with pytest.raises(OSError) as raised:
        render_frames(scene, list(range(100)), tmp_path)
    assert raised.value.errno == errno.ENOSPC and "99 frames" in str(raised.value)
    assert [frame for frame, _ in scene.rendered] == [1]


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


def test_prop_shorthand_and_states_expand_with_defaults():
    assert prop_states({"id": "burger", "slot": "fridge_shelf"}) == [
        {"at": 0, "slot": "fridge_shelf", "visible": True}]
    states = prop_states({"id": "burger", "states": [
        {"at": 0, "slot": "sofa_cushion", "visible": False},
        {"at": 14, "held_by": "lil_bro", "hand": "left"},
        {"at": 20, "held_by": "big_bro"},
    ]})
    assert states == [
        {"at": 0, "slot": "sofa_cushion", "visible": False},
        {"at": 14, "held_by": "lil_bro", "hand": "left", "visible": True},
        {"at": 20, "held_by": "big_bro", "hand": "right", "visible": True},
    ]
    assert [state_at(states, f)["at"] for f in (0, 13, 14, 19, 20, 40)] == [0, 0, 14, 14, 20, 20]


def test_slots_and_hands_resolve():
    marks, slots = room_anchors({
        "floor_marks": {"center": {"location": [0.2, -0.6, 0]}},
        "slots": {"sofa_cushion": {"location": [-2.65, 0.66, 0.609], "behind": "sofa_lift_cushion"}},
    })
    assert prop_anchor({"slot": "sofa_cushion"}, marks, slots) == (-2.65, 0.66, 0.609)
    assert prop_anchor({"mark": "center"}, marks, slots) == (0.2, -0.6, 0)
    assert HAND_BONES == {"right": "mixamorig:RightHand", "left": "mixamorig:LeftHand"}
    assert set(HAND_BONES.values()) <= set(BONES)


_HEADS = {"big_bro": (0.0, 0.0, 1.26), "lil_bro": (0.0, 2.0, 0.91)}
_CAST = [{"role": "big_bro", "mark": "center"}, {"role": "lil_bro", "mark": "center"}]


def _plan(**shot):
    return plan_camera({"id": "s01", "frames": 10, "cast": _CAST, **shot}, heads=_HEADS,
                       facings={"big_bro": 0.0, "lil_bro": 180.0}, doors={"living_door": (0.7, -3.44, 0.0)})


def test_face_xcu_frames_the_subject_head_from_the_front_at_its_scale():
    big = _plan(camera="face_xcu", subject="big_bro")
    assert big["target"] == pytest.approx(face_point(_HEADS["big_bro"]))
    assert big["location"][1] > big["target"][1]
    lil = _plan(camera="face_xcu", subject="lil_bro")
    assert lil["location"][1] < lil["target"][1]
    big_dist = abs(big["location"][1] - big["target"][1])
    lil_dist = abs(lil["location"][1] - lil["target"][1])
    assert lil_dist == pytest.approx(big_dist * ROLE_SCALE["lil_bro"])


def test_ots_sits_behind_the_over_shoulder_and_aims_at_the_subject():
    plan = _plan(camera="ots", subject="lil_bro", over="big_bro")
    assert plan["location"][1] < 0 < plan["location"][0]
    assert plan["target"] == pytest.approx(face_point(_HEADS["lil_bro"], ROLE_SCALE["lil_bro"]))


def test_ots_moves_out_until_the_sightline_to_a_short_subject_clears_the_over_head():
    heads = {"big_bro": (0.0, 0.0, 1.5), "lil_bro": (0.0, 1.7, 0.95)}
    plan = plan_camera({"id": "s01", "frames": 10, "cast": _CAST, "camera": "ots", "subject": "lil_bro",
                        "over": "big_bro"}, heads=heads, facings={"big_bro": 0.0, "lil_bro": 180.0})
    over = face_point(heads["big_bro"])
    location, target = plan["location"], plan["target"]
    nearest = min(math.dist(over, [a + (b - a) * t / 100 for a, b in zip(location, target)]) for t in range(101))
    assert nearest >= OTS_CLEARANCE_M
    assert location[0] > OTS_OFFSET[1]


def test_pov_hands_looks_ahead_and_down_from_the_subject_face():
    plan = _plan(camera="pov_hands", subject="big_bro")
    assert plan["target"][1] > plan["location"][1]
    assert plan["target"][2] < plan["location"][2]


def test_doorway_looks_from_inside_the_room_at_the_door():
    plan = _plan(camera="doorway", door="living_door")
    assert plan["location"][1] > -3.44 + 3
    assert plan["target"][:2] == (0.7, -3.44)


def test_override_replaces_the_preset_in_room_metres():
    plan = plan_camera({"id": "s01", "camera": "wide", "frames": 5, "cast": [],
                        "camera_override": {"pos": [1, 2, 1.5], "rot": [90, 0, 180], "lens": 30}},
                       origin=(10.0, 0.0, 0.0))
    assert plan["location"] == (11.0, 2.0, 1.5)
    assert plan["rotation"] == pytest.approx((math.pi / 2, 0, math.pi))
    assert plan["lens"] == 30


def test_wide_without_subject_or_target_fails():
    with pytest.raises(ValueError, match="needs a subject or a target"):
        plan_camera({"id": "s01", "camera": "wide", "frames": 5, "cast": []})


def test_night_dims_and_tints_the_rig():
    lighting = load_preset()["lighting"]
    day, night = light_rig(lighting), light_rig(lighting, "night")
    assert night["key"]["energy"] < day["key"]["energy"]
    assert night["fill"]["energy"] < day["fill"]["energy"]
    assert night["world_strength"] < day["world_strength"]
    assert night["fill"]["color"][2] > night["fill"]["color"][0]
    assert night["lamps_on"] and not day["lamps_on"]
    assert night["window"]["strength"] < day["window"]["strength"]
    assert max(night["window"]["tint"]) < 0.5 and day["window"]["tint"] == (1.0, 1.0, 1.0)
    assert hex_rgb("#FFFFFF") == pytest.approx((1, 1, 1))
    with pytest.raises(ValueError, match="unknown Roblox family light"):
        light_rig(lighting, "dusk")


def test_face_xcu_drops_below_a_face_that_looks_down_and_aims_at_the_face_centre():
    face = (0.0, 0.3, 1.5)
    level = _plan(camera="face_xcu", subject="big_bro")
    down = plan_camera({"id": "s01", "frames": 10, "cast": _CAST, "camera": "face_xcu", "subject": "big_bro"},
                       heads=_HEADS, facings={"big_bro": 0.0, "lil_bro": 180.0}, faces={"big_bro": face},
                       pitches={"big_bro": -0.5})
    assert down["target"] == face
    assert down["location"][2] < face[2]
    assert level["location"][2] > level["target"][2]


def _face_plan(pitch):
    return plan_camera({"id": "s01", "frames": 10, "cast": _CAST, "camera": "face_xcu", "subject": "big_bro"},
                       heads=_HEADS, facings={"big_bro": 0.0, "lil_bro": 180.0}, faces={"big_bro": (0.0, 0.3, 1.5)},
                       pitches={"big_bro": pitch})


@pytest.mark.parametrize("pitch", [-0.24, 0.0, 0.3])
def test_face_xcu_keeps_its_height_unless_the_head_pitches_strongly_down(pitch):
    level = _face_plan(0.0)
    plan = _face_plan(pitch)
    assert plan["location"] == pytest.approx(level["location"])
    assert level["location"][2] > level["target"][2]


def test_face_xcu_only_lowers_and_never_turns_for_a_face_looking_down():
    level, down = _face_plan(0.0), _face_plan(-0.5)
    assert down["location"][:2] == pytest.approx(level["location"][:2])
    assert down["location"][2] < level["location"][2]


def test_night_greys_the_picture_down_and_keeps_day_saturation():
    preset = load_preset()
    day, night = light_rig(preset["lighting"]), light_rig(preset["lighting"], "night")
    assert day["saturation_ratio"] == 1.0
    assert preset["saturation"] * night["saturation_ratio"] < 0.85
    for role in ("key", "fill"):
        color = night[role]["color"]
        assert max(color) - min(color) < 0.45


def test_hands_close_up_gets_a_stronger_fill_than_a_face_at_night():
    lighting = load_preset()["lighting"]
    assert fill_power(lighting, "night", hands=True) > 2 * fill_power(lighting, "night")
    day = lighting["face_fill"]["power_watts"]
    assert fill_power(lighting, "day", hands=True) == fill_power(lighting, "day") == day


_ROOM_WIDE = {"location": (2.3, -2.93, 2.62), "target": (-0.45, 1.77, -0.3), "lens": 20.9}
_ASPECT = 1080 / 1290


def _seen(plan, point):
    loc, target = plan["location"], plan["target"]
    ahead = [t - l for t, l in zip(target, loc)]
    n = math.sqrt(sum(a * a for a in ahead))
    ahead = [a / n for a in ahead]
    right = [ahead[1], -ahead[0], 0.0]
    r = math.hypot(right[0], right[1])
    right = [right[0] / r, right[1] / r, 0.0]
    up = [right[1] * ahead[2] - right[2] * ahead[1], right[2] * ahead[0] - right[0] * ahead[2],
          right[0] * ahead[1] - right[1] * ahead[0]]
    rel = [p - l for p, l in zip(point, loc)]
    depth = sum(a * b for a, b in zip(rel, ahead))
    tan_h = 18.0 / plan["lens"]
    return (sum(a * b for a, b in zip(rel, right)) / depth / (tan_h * _ASPECT),
            sum(a * b for a, b in zip(rel, up)) / depth / tan_h, depth)


def _body(x, y, height=1.8):
    return [(x, y, 0.0), (x, y, height), (x - 0.3, y, height * 0.6), (x + 0.3, y, height * 0.6)]


def test_wide_frames_the_cast_from_the_room_camera_direction_and_fills_the_picture():
    cast = _body(-1.7, 0.88) + _body(-2.15, -0.76, 1.3)
    plan = wide_framing(_ROOM_WIDE, cast, _ASPECT)
    seen = [_seen(plan, p) for p in cast]
    assert all(abs(x) <= 1 and abs(y) <= 1 and depth > 0 for x, y, depth in seen)
    assert max(y for _, y, _ in seen) - min(y for _, y, _ in seen) > 1.2
    assert abs((max(y for _, y, _ in seen) + min(y for _, y, _ in seen)) / 2) < 0.2
    room = [b - a for a, b in zip(_ROOM_WIDE["location"], _ROOM_WIDE["target"])]
    ahead = [b - a for a, b in zip(plan["location"], plan["target"])]
    cos = sum(a * b for a, b in zip(room, ahead)) / math.dist(room, (0, 0, 0)) / math.dist(ahead, (0, 0, 0))
    assert cos > 0.98
    assert plan["location"][2] < _ROOM_WIDE["location"][2]
    assert plan["lens"] == _ROOM_WIDE["lens"]


def test_wide_on_one_child_stays_a_wide_shot():
    plan = wide_framing(_ROOM_WIDE, _body(0.0, 0.0, 1.3), _ASPECT)
    tan_w = 18.0 / plan["lens"] * _ASPECT
    assert 2 * math.dist(plan["location"], (0.0, 0.0, 0.65)) * tan_w >= WIDE_MIN_SPAN_M - 1e-6


def test_wide_never_rises_above_the_room_camera_for_a_spread_cast():
    cast = _body(-2.6, 2.0) + _body(2.6, 2.0)
    plan = wide_framing(_ROOM_WIDE, cast, _ASPECT)
    assert plan["location"][2] <= _ROOM_WIDE["location"][2] + 1e-9


_FRAMED_SHOT = {"camera": "wide", "cast": [{"role": "big_bro"}, {"role": "lil_bro"}, {"role": "dad", "id": "dad"}]}
_FRAMED_BODIES = {"big_bro": _body(-1.7, 0.88), "lil_bro": _body(-2.15, -0.76, 1.3), "dad": _body(2.6, 2.4)}


@pytest.mark.parametrize("aspect", [_ASPECT, 16 / 9])
def test_a_wide_with_frame_fits_only_the_framed_cast_and_lets_the_rest_fall_out(aspect):
    shot = dict(_FRAMED_SHOT, frame=["big_bro", "lil_bro"])
    framed = framed_cast(shot, _FRAMED_BODIES)
    assert sorted(framed) == ["big_bro", "lil_bro"]
    plan = wide_framing(_ROOM_WIDE, [p for points in framed.values() for p in points], aspect)
    everyone = wide_framing(_ROOM_WIDE, [p for points in _FRAMED_BODIES.values() for p in points], aspect)
    pair = _FRAMED_BODIES["big_bro"] + _FRAMED_BODIES["lil_bro"]

    def picture(plan, point):
        x, y, depth = _seen(plan, point)
        return x * _ASPECT / aspect, y, depth

    assert all(abs(x) <= 1 and abs(y) <= 1 and depth > 0 for x, y, depth in (picture(plan, p) for p in pair))
    assert any(abs(x) > 1 for x, _, _ in (picture(plan, p) for p in _FRAMED_BODIES["dad"]))
    assert all(abs(x) <= 1 for x, _, _ in (picture(everyone, p) for p in _FRAMED_BODIES["dad"]))
    heights = [max(picture(p, q)[1] for q in pair) - min(picture(p, q)[1] for q in pair) for p in (plan, everyone)]
    assert heights[0] > 1.2 * heights[1]


def test_a_wide_without_frame_fits_the_whole_cast():
    assert framed_cast(_FRAMED_SHOT, _FRAMED_BODIES) == _FRAMED_BODIES


_FRAME_MARGIN = 0.85


def _spread(plan, cast):
    seen = [_seen(plan, p) for p in cast]
    assert all(depth > 0 for _, _, depth in seen)
    xs, ys = [x for x, _, _ in seen], [y for _, y, _ in seen]
    return min(xs), max(xs), min(ys), max(ys)


def test_wide_centres_the_cast_in_perspective_and_fits_it_tightly_inside_the_margin():
    cast = _body(-2.0, 1.6) + _body(-0.6, -1.4, 1.3)
    plan = wide_framing(_ROOM_WIDE, cast, _ASPECT)
    left, right, bottom, top = _spread(plan, cast)
    assert abs(left + right) / 2 < 0.03 and abs(bottom + top) / 2 < 0.03
    assert max(-left, right, -bottom, top) <= _FRAME_MARGIN + 1e-6
    assert max(-left, right, -bottom, top) >= _FRAME_MARGIN - 0.1


def test_wide_backs_off_along_the_room_direction_until_a_spread_cast_fits():
    cast = _body(-1.8, 0.2) + _body(1.2, 0.9)
    plan = wide_framing(_ROOM_WIDE, cast, _ASPECT)
    assert max(abs(v) for v in _spread(plan, cast)) <= _FRAME_MARGIN + 1e-6
    assert plan["lens"] == _ROOM_WIDE["lens"]
    assert plan["location"][2] < _ROOM_WIDE["location"][2] - 0.1
    tan_w = 18.0 / plan["lens"] * _ASPECT
    assert _seen(plan, (-0.3, 0.55, 0.9))[2] > WIDE_MIN_SPAN_M / (2 * tan_w) + 0.2


_LOW_ROOM = {"location": (0.0, -2.0, 1.3), "target": (0.0, 1.0, -0.6), "lens": 24.0}


def test_wide_that_does_not_fit_under_the_height_cap_falls_back_to_a_framing_that_keeps_the_cast_in():
    cast = _body(-2.2, 0.8) + _body(2.2, 0.8)
    plan = wide_framing(_LOW_ROOM, cast, _ASPECT)
    assert max(abs(v) for v in _spread(plan, cast)) <= 1.0
    assert plan["location"][2] <= _LOW_ROOM["location"][2] + 1e-9


def test_wide_height_cap_wins_over_the_minimum_span():
    room = {"location": (0.0, -1.5, 1.1), "target": (0.0, 1.0, 0.2), "lens": 20.9}
    cast = _body(0.0, 0.0, 1.3)
    ahead = [b - a for a, b in zip(room["location"], room["target"])]
    down = -ahead[2] / math.dist(ahead, (0, 0, 0))
    tan_w = 18.0 / room["lens"] * _ASPECT
    assert WIDE_MIN_SPAN_M / (2 * tan_w) > (room["location"][2] - 0.65) / down + 0.3
    plan = wide_framing(room, cast, _ASPECT)
    assert plan["location"][2] <= room["location"][2] + 1e-9
    assert max(abs(v) for v in _spread(plan, cast)) <= _FRAME_MARGIN + 1e-6


def test_fit_lens_tightens_a_far_camera_and_widens_a_close_one_to_the_margin():
    cast = _body(0.0, 0.0, 1.3)
    far = fit_lens({"location": (0.0, -3.0, 1.0), "target": (0.0, 0.0, 0.65), "lens": 20.9}, cast, _ASPECT, 12.0, 80.0)
    near = fit_lens({"location": (0.0, -0.9, 0.9), "target": (0.0, 0.0, 0.65), "lens": 40.0}, cast, _ASPECT, 12.0, 80.0)
    assert far["lens"] > 20.9 and near["lens"] < 40.0
    for plan in (far, near):
        assert max(abs(v) for v in _spread(plan, cast)) == pytest.approx(_FRAME_MARGIN, abs=1e-3)


def test_fit_lens_stays_inside_its_range():
    cast = _body(0.0, 0.0, 1.3)
    plan = fit_lens({"location": (0.0, -30.0, 1.0), "target": (0.0, 0.0, 0.65), "lens": 20.9}, cast, _ASPECT, 12.0,
                    41.8)
    assert plan["lens"] == 41.8


def test_wide_without_a_cast_keeps_the_room_camera():
    assert wide_framing(_ROOM_WIDE, [], _ASPECT) == _ROOM_WIDE
    assert frame_wide(None, _ROOM_WIDE, [], _ASPECT, set()) == _ROOM_WIDE


def test_best_wide_ranks_a_camera_standing_in_the_cast_after_one_that_frames_it_from_further_back():
    cast = _body(0.0, 0.0, 1.3)
    inside = fit_lens({"location": (0.0, -0.3, 0.65), "target": (0.0, 0.0, 0.65), "lens": 12.0}, cast, _ASPECT, 1.0,
                      80.0)
    back = fit_lens({"location": (0.0, -3.0, 1.0), "target": (0.0, 0.0, 0.65), "lens": 20.9}, cast, _ASPECT, 12.0, 30.0)
    assert max(abs(v) for v in _spread(inside, cast)) <= _FRAME_MARGIN + 1e-6
    assert best_wide([inside, back], cast, _ASPECT) == back


def test_best_wide_ranks_a_camera_that_cannot_see_the_cast_last():
    cast = _body(0.0, 0.0, 1.3)
    near = fit_lens({"location": (0.0, -2.0, 1.0), "target": (0.0, 0.0, 0.65), "lens": 20.9}, cast, _ASPECT, 12.0, 80.0)
    far = fit_lens({"location": (0.0, -4.0, 1.0), "target": (0.0, 0.0, 0.65), "lens": 20.9}, cast, _ASPECT, 12.0, 30.0)
    assert best_wide([near, far], cast, _ASPECT) == near
    assert best_wide([near, far], cast, _ASPECT, blocked=lambda plan: plan is near) == far


def test_a_wide_whose_exit_door_stands_behind_the_room_camera_still_fits_the_cast_it_can_see():
    room = {"location": (-1.0, -2.0, 1.61), "target": (0.06, 0.43, 0.89), "lens": 37.0}
    aspect = 1920 / 1080
    cast = _body(-1.28, 0.97) + _body(-2.3, -0.75) + _body(0.5, 0.55, 1.9) + _body(0.9, 0.3, 1.3)
    door = [(-2.5, -0.75 + side * 0.575, 1.24 + up * 1.24) for side in (-1, 1) for up in (-1, 1)]
    points = cast + door
    plan = best_wide(wide_candidates(room, wide_framing(room, points, aspect), points, aspect), points, aspect)
    bounds = wide_spread(plan, points, aspect)
    assert all(math.isfinite(v) for v in bounds)
    assert all(_seen(plan, p)[2] > 0 for p in cast)
    assert max(abs(v) for v in bounds) < 1.5


def test_wide_spread_leaves_out_points_behind_the_camera():
    plan = {"location": (0.0, 0.0, 1.0), "target": (0.0, 1.0, 1.0), "lens": 18.0}
    assert wide_spread(plan, [(0.5, 2.0, 1.0), (0.0, -1.0, 1.0)], 1.0) == pytest.approx((0.25, 0.25, 0.0, 0.0))
    assert all(math.isinf(v) for v in wide_spread(plan, [(0.0, -1.0, 1.0)], 1.0))


def test_dark_turns_every_lamp_off_and_lights_the_room_by_moonlight():
    lighting = load_preset()["lighting"]
    night, dark = light_rig(lighting, "night"), light_rig(lighting, "dark")
    assert not dark["lamps_on"]
    assert dark["key"]["energy"] < night["key"]["energy"]
    assert dark["world_strength"] <= night["world_strength"]
    for role in ("key", "fill"):
        r, g, b = dark[role]["color"]
        assert b > g > r
    assert dark["saturation_ratio"] < 1.0
    assert dark["window"]["tint"][2] > dark["window"]["tint"][0]
    assert light_rig(lighting)["emission_ratio"] == night["emission_ratio"] == 1.0
    assert dark["emission_ratio"] < 0.2


def test_faces_stay_readable_in_the_dark():
    lighting = load_preset()["lighting"]
    assert fill_power(lighting, "dark") >= fill_power(lighting, "night")
    assert fill_power(lighting, "dark", hands=True) >= fill_power(lighting, "dark")


def test_the_dark_face_fill_lifts_the_cast_gently_above_the_old_moonlit_blue_fill_not_like_a_spotlight():
    lighting = load_preset()["lighting"]

    def luminance(color):
        return sum(w * c for w, c in zip((0.2126, 0.7152, 0.0722), color))

    old = 18 * luminance(hex_rgb("#5070F5"))
    for hands in (False, True):
        lift = fill_power(lighting, "dark", hands=hands) * luminance(light_rig(lighting, "dark")["face_fill"]["color"])
        assert 1.5 <= lift / old <= 2.05


def test_dark_wides_get_a_face_fill_as_strong_on_the_face_as_a_close_one_and_other_lights_keep_theirs():
    from cf.rbx.blender.look import DARK_FILL_REF_M

    for camera in ("wide", "doorway", "floor", "ots"):
        assert face_fill_share(camera, "dark", distance=DARK_FILL_REF_M) == 1.0
        assert face_fill_share(camera, "dark", distance=2 * DARK_FILL_REF_M) == 4.0
        assert face_fill_share(camera, "dark") is None
        assert face_fill_share(camera, "night", distance=3.0) is None and face_fill_share(camera, "day") is None
    assert face_fill_share("face_xcu", "dark", distance=5.0) == face_fill_share("face_xcu", "night") == 1.0
    assert face_fill_share("medium", "dark", distance=5.0) == face_fill_share("medium", "day") == 0.45


def _lit_hue_and_saturation(albedo: str, light) -> tuple[float, float]:
    import colorsys

    lit = [a * c for a, c in zip(hex_rgb(albedo), light)]
    peak = max(lit)
    srgb = [12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055 for v in (x / peak for x in lit)]
    hue, saturation, _ = colorsys.rgb_to_hsv(*srgb)
    return hue * 360, saturation


@pytest.mark.parametrize("albedo, day_hue", [("#cc5017", 19.1), ("#f5d800", 52.9)])
def test_the_dark_face_fill_keeps_lil_hair_orange_and_his_shirt_yellow(albedo, day_hue):
    lighting = load_preset()["lighting"]
    hue, saturation = _lit_hue_and_saturation(albedo, light_rig(lighting, "dark")["face_fill"]["color"])
    assert abs(hue - day_hue) <= 6
    assert saturation >= 0.85


def test_the_dark_room_stays_moonlit_blue_while_only_the_face_fill_turns_neutral():
    lighting = load_preset()["lighting"]
    dark = light_rig(lighting, "dark")
    r, g, b = dark["fill"]["color"]
    assert b > 2 * r
    for light in ("day", "night"):
        assert light_rig(lighting, light)["face_fill"]["color"] == light_rig(lighting, light)["fill"]["color"]


def test_in_the_dark_the_face_fill_lights_only_the_cast_so_the_room_stays_moonlit():
    from cf.rbx.blender.look import cast_only_fill

    for camera in ("face_xcu", "medium", "two_shot", "wide", "doorway"):
        assert cast_only_fill(camera, "dark")
    assert cast_only_fill("pov_hands", "dark")
    for light in ("day", "night"):
        assert not cast_only_fill("face_xcu", light) and not cast_only_fill("medium", light)


def test_props_the_cast_holds_or_wears_at_any_frame_share_the_cast_face_fill():
    from cf.rbx.blender.look import face_fill_props

    props = [
        {"id": "dualsense", "held_by": "lil_bro", "hand": "left"},
        {"id": "phone", "states": [{"at": 0, "slot": "table"}, {"at": 30, "held_by": "mom"}]},
        {"id": "couch", "mark": "sofa"},
        {"id": "hat", "worn_by": "dad", "spot": "head"},
    ]
    assert face_fill_props({"camera": "wide", "props": props}) == {"dualsense", "phone", "hat"}
    assert face_fill_props({"camera": "face_xcu"}) == set()


def test_a_dark_pov_hands_fill_lights_every_prop_of_the_shot_but_not_the_room():
    from cf.rbx.blender.look import face_fill_props

    shot = {"camera": "pov_hands", "props": [{"id": "couch", "mark": "sofa"}, {"id": "cup", "held_by": "lil_bro"}]}
    assert face_fill_props(shot) == {"couch", "cup"}
