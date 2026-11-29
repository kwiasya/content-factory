import math

import pytest

from cf.rbx.blender.shots import camera_track, insert_motion

WIDE_TAN = 18.0 / 24.0 * 16 / 9


def _shot(camera="face_xcu", frames=60, **extra):
    return {"id": "s01", "camera": camera, "frames": frames, **extra}


def _zoom(track, f):
    return track[f][2]


def test_a_shot_without_moves_or_impulses_keeps_a_locked_camera():
    assert camera_track(_shot(), 30, lens=54.0, aspect=16 / 9) == {}
    assert camera_track(_shot("wide", camera_move="none"), 30, lens=24.0, aspect=16 / 9) == {}


@pytest.mark.parametrize("fps", [30, 60])
def test_a_punch_in_reaches_1_3_to_1_4_in_3_frames_and_holds_to_the_cut(fps):
    step = fps // 30
    track = camera_track(_shot(frames=60 * step, impulses=[{"kind": "punch_in", "at": 10 * step}]), fps,
                         lens=54.0, aspect=16 / 9)
    assert _zoom(track, 10 * step - 1) == 1.0
    assert 1.0 < _zoom(track, 11 * step) < _zoom(track, 13 * step)
    assert 1.3 <= _zoom(track, 13 * step) <= 1.4
    assert all(_zoom(track, f) == _zoom(track, 13 * step) for f in range(13 * step, 60 * step))


def test_a_whip_swings_the_camera_away_and_back_within_6_frames():
    track = camera_track(_shot(impulses=[{"kind": "whip", "at": 10}]), 30, lens=54.0, aspect=16 / 9)
    assert track[9][3] == 0.0
    assert math.degrees(max(abs(track[f][3]) for f in range(10, 16))) >= 4.0
    assert all(track[f][3] == 0.0 for f in range(16, 60))


def test_a_push_impulse_closes_in_to_1_1_by_the_cut():
    track = camera_track(_shot(impulses=[{"kind": "push", "at": 20}]), 30, lens=54.0, aspect=16 / 9)
    assert _zoom(track, 20) == 1.0
    assert _zoom(track, 59) == pytest.approx(1.1)
    assert all(_zoom(track, f) <= _zoom(track, f + 1) for f in range(59))


def test_a_push_move_closes_in_from_1_0_to_1_1_over_the_shot():
    track = camera_track(_shot(camera_move="push"), 30, lens=54.0, aspect=16 / 9)
    assert (_zoom(track, 0), _zoom(track, 59)) == (1.0, pytest.approx(1.1))


def test_a_wide_drifts_by_default_inside_its_first_frame():
    track = camera_track(_shot("wide", frames=60), 30, lens=24.0, aspect=16 / 9)
    assert len(track) == 60
    assert max(abs(track[f][3]) for f in range(60)) > 0.0
    assert _zoom(track, 59) > _zoom(track, 0)
    for f, (right, up, zoom, yaw, pitch) in track.items():
        edge = math.atan(WIDE_TAN / zoom) + abs(yaw)
        assert edge <= math.atan(WIDE_TAN) + 1e-9, f
        assert (right, up, pitch) == (0.0, 0.0, 0.0)


def test_impulses_compose_with_each_other_and_the_old_single_impulse_still_works():
    both = camera_track(_shot(impulses=[{"kind": "punch_in", "at": 0}, {"kind": "shake", "at": 8}]), 30,
                        lens=54.0, aspect=16 / 9)
    assert both[8][0] != 0.0 and both[8][2] > 1.3
    single = camera_track(_shot(impulse={"kind": "shake", "at": 8}), 30, lens=54.0, aspect=16 / 9)
    listed = camera_track(_shot(impulses=[{"kind": "shake", "at": 8}]), 30, lens=54.0, aspect=16 / 9)
    assert single == listed and single[8][0] != 0.0 and single[20] == (0.0, 0.0, 1.0, 0.0, 0.0)


def _in_picture(plan, point, aspect):
    from cf.rbx.blender.shots import wide_spread

    left, right, bottom, top = wide_spread(plan, [point], aspect)
    return max(abs(left), abs(right), abs(bottom), abs(top))


def test_a_medium_frames_its_subject_closer_than_a_wide_and_wider_than_a_face_xcu():
    from cf.rbx.blender.shots import plan_camera

    heads = {"big_bro": (0.0, 0.0, 1.5)}
    shot = {"id": "s01", "camera": "medium", "subject": "big_bro", "frames": 30, "cast": [{"role": "big_bro"}]}
    medium = plan_camera(shot, heads=heads, facings={"big_bro": 0.0})
    xcu = plan_camera(dict(shot, camera="face_xcu"), heads=heads, facings={"big_bro": 0.0})
    span = lambda plan: math.dist(plan["location"], plan["target"]) * 18.0 / plan["lens"]
    assert span(xcu) < span(medium) < 1.2
    assert medium["location"][1] > 1.0
    assert _in_picture(medium, (0.0, 0.0, 1.5 + 0.65), 16 / 9) < 0.9
    assert _in_picture(medium, (0.0, 0.0, 1.5 - 0.7), 16 / 9) < 1.0


@pytest.mark.parametrize(("facings", "origin"), [((0.0, 0.0), (0.0, -3.0, 0.0)), ((270.0, 90.0), (0.0, 3.0, 0.0))])
def test_a_two_shot_frames_both_heads_from_the_side_they_face_else_from_the_room_centre(facings, origin):
    from cf.rbx.blender.shots import plan_camera

    heads = {"big_bro": (-0.6, 0.0, 1.5), "lil_bro": (0.6, 0.2, 1.1)}
    shot = {"id": "s01", "camera": "two_shot", "subject": "big_bro", "partner": "lil_bro", "frames": 30,
            "cast": [{"role": "big_bro"}, {"role": "lil_bro"}]}
    plan = plan_camera(shot, heads=heads, facings=dict(zip(heads, facings)), origin=origin,
                       aspect=16 / 9)
    for head in heads.values():
        assert _in_picture(plan, head, 16 / 9) < 0.8
        assert _in_picture(plan, (head[0], head[1], head[2] + 0.3), 16 / 9) < 0.95
    assert plan["location"][1] > 0.5


@pytest.mark.parametrize("aspect", [1080 / 1290, 16 / 9])
def test_a_two_shot_with_frame_fits_the_heads_of_the_framed_cast(aspect):
    from cf.rbx.blender.shots import plan_camera

    heads = {"big_bro": (-0.6, 0.0, 1.5), "lil_bro": (0.6, 0.2, 1.1), "dad": (2.4, 0.4, 1.7)}
    shot = {"id": "s01", "camera": "two_shot", "subject": "big_bro", "partner": "lil_bro", "frames": 30,
            "cast": [{"role": "big_bro"}, {"role": "lil_bro"}, {"role": "dad"}]}
    facings = dict.fromkeys(heads, 0.0)
    pair = plan_camera(shot, heads=heads, facings=facings, aspect=aspect)
    assert _in_picture(pair, heads["dad"], aspect) > 1.0
    same = plan_camera(dict(shot, frame=["big_bro", "lil_bro"]), heads=heads, facings=facings, aspect=aspect)
    assert same["lens"] == pair["lens"]
    assert same["location"] == pytest.approx(pair["location"]) and same["target"] == pytest.approx(pair["target"])
    trio = plan_camera(dict(shot, frame=["big_bro", "lil_bro", "dad"]), heads=heads, facings=facings, aspect=aspect)
    for x, y, z in heads.values():
        assert _in_picture(trio, (x, y, z), aspect) < 0.8
        assert _in_picture(trio, (x, y, z + 0.3), aspect) < 0.95


PUNCH = 1.35


def test_a_medium_keeps_the_whole_head_with_headroom_under_a_punch_in():
    from cf.rbx.blender.shots import plan_camera

    shot = {"id": "s01", "camera": "medium", "subject": "big_bro", "frames": 30, "cast": [{"role": "big_bro"}],
            "impulses": [{"kind": "punch_in", "at": 10}]}
    medium = plan_camera(shot, heads={"big_bro": (0.0, 0.0, 1.5)}, facings={"big_bro": 0.0})
    assert _in_picture(medium, (0.0, 0.0, 1.5 + 0.65), 16 / 9) * PUNCH < 0.9
    assert _in_picture(medium, (0.0, 0.0, 1.5 - 0.7), 16 / 9) < 1.0


def test_a_two_shot_keeps_both_heads_with_headroom_under_a_punch_in():
    from cf.rbx.blender.shots import plan_camera

    heads = {"big_bro": (-0.6, 0.0, 1.5), "lil_bro": (0.6, 0.2, 1.1)}
    shot = {"id": "s01", "camera": "two_shot", "subject": "big_bro", "partner": "lil_bro", "frames": 30,
            "cast": [{"role": "big_bro"}, {"role": "lil_bro"}], "camera_move": "push"}
    plan = plan_camera(shot, heads=heads, facings={"big_bro": 0.0, "lil_bro": 0.0}, aspect=16 / 9)
    for x, y, z in heads.values():
        assert _in_picture(plan, (x, y, z + 0.65), 16 / 9) * PUNCH < 0.95


def test_a_medium_or_two_shot_that_does_not_zoom_in_leaves_little_empty_wall_over_the_heads():
    from cf.rbx.blender.shots import plan_camera

    shot = {"id": "s01", "camera": "medium", "subject": "big_bro", "frames": 30, "cast": [{"role": "big_bro"}],
            "impulses": [{"kind": "shake", "at": 10}]}
    medium = plan_camera(shot, heads={"big_bro": (0.0, 0.0, 1.5)}, facings={"big_bro": 0.0})
    assert 0.55 < _in_picture(medium, (0.0, 0.0, 1.5 + 0.65), 16 / 9) < 0.95
    heads = {"big_bro": (-0.6, 0.0, 1.5), "lil_bro": (0.6, 0.2, 1.1)}
    shot = {"id": "s01", "camera": "two_shot", "subject": "big_bro", "partner": "lil_bro", "frames": 30,
            "cast": [{"role": "big_bro"}, {"role": "lil_bro"}]}
    plan = plan_camera(shot, heads=heads, facings={"big_bro": 0.0, "lil_bro": 0.0}, aspect=16 / 9)
    assert 0.65 < _in_picture(plan, (-0.6, 0.0, 1.5 + 0.65), 16 / 9) < 0.95


SMALL_PHONE = (300.0, 500.0)
PHONE_BODY = (559.3, 979.5)


def _insert_shot(**extra):
    return {"id": "s07", "camera": "medium", "frames": 60, **extra}


@pytest.mark.parametrize("fps", [30, 60])
def test_a_phone_insert_floats_in_the_hand_and_pushes_in_but_stays_readable(fps):
    step = fps // 30
    motion = insert_motion(_insert_shot(frames=60 * step), 10 * step, 40 * step, fps, phone=SMALL_PHONE)
    assert len(motion) == 40 * step
    assert all(a != b for a, b in zip(motion, motion[1:]))
    assert all(abs(dx) <= 20 and abs(dy) <= 20 and abs(deg) <= 1.5 for dx, dy, _, deg in motion)
    assert max(dx for dx, *_ in motion) - min(dx for dx, *_ in motion) >= 6
    scales = [scale for _, _, scale, _ in motion]
    assert scales[0] == 1.0 and 1.03 <= scales[-1] <= 1.06
    assert all(a <= b for a, b in zip(scales, scales[1:]))
    assert insert_motion(_insert_shot(frames=60 * step), 10 * step, 40 * step, fps, phone=SMALL_PHONE) == motion


def test_impulses_under_a_phone_insert_move_the_insert():
    calm = insert_motion(_insert_shot(), 10, 40, 30, phone=SMALL_PHONE)
    punched = insert_motion(_insert_shot(impulses=[{"kind": "punch_in", "at": 5}]), 10, 40, 30, phone=SMALL_PHONE)
    assert all(1.3 <= p[2] / c[2] <= 1.4 for p, c in zip(punched, calm))
    shaken = insert_motion(_insert_shot(impulses=[{"kind": "shake", "at": 20}]), 10, 40, 30, phone=SMALL_PHONE)
    assert shaken[9] == calm[9]
    assert max(abs(s[0] - c[0]) + abs(s[1] - c[1]) for s, c in zip(shaken[10:14], calm[10:14])) >= 20
    whipped = insert_motion(_insert_shot(impulses=[{"kind": "whip", "at": 12}]), 10, 40, 30, phone=SMALL_PHONE)
    assert max(abs(w[0] - c[0]) for w, c in zip(whipped, calm)) >= 60


def _screen_corners(m, screen):
    dx, dy, scale, deg = m
    turn = math.radians(deg)
    for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        px, py = x * screen[0] / 2 * scale, y * screen[1] / 2 * scale
        yield (960 + dx + px * math.cos(turn) - py * math.sin(turn),
               540 + dy + px * math.sin(turn) + py * math.cos(turn))


def test_a_phone_stays_inside_the_frame_under_a_punch_in_a_shake_and_a_push():
    shot = _insert_shot(camera_move="push", impulses=[{"kind": "punch_in", "at": 2}, {"kind": "shake", "at": 12},
                                                      {"kind": "push", "at": 24}])
    motion = insert_motion(shot, 0, 60, 30, phone=PHONE_BODY)
    for m in motion:
        assert all(0 <= x <= 1920 and 0 <= y <= 1080 for x, y in _screen_corners(m, PHONE_BODY)), m
    assert len({m[:2] for m in motion[12:16]}) > 1


def test_a_punch_in_inside_a_phone_insert_reads_and_the_hand_keeps_floating_through_the_hold():
    shot = _insert_shot(frames=42, impulses=[{"kind": "punch_in", "at": 2}, {"kind": "push", "at": 16}])
    motion = insert_motion(shot, 0, 42, 30, phone=PHONE_BODY)
    for m in motion:
        assert all(0 <= x <= 1920 and 0 <= y <= 1080 for x, y in _screen_corners(m, PHONE_BODY)), m
    scales = [m[2] for m in motion]
    assert scales[5] / scales[2] >= 1.2
    assert scales[2] < scales[3] < scales[5]
    held = [m[1] for m in motion[6:30]]
    assert max(held) - min(held) >= 3


def test_jolt_frames_are_the_frames_a_shake_or_whip_moves_the_camera_sideways():
    from cf.rbx.blender.shots import jolt_frames

    shot = {"frames": 40, "impulses": [{"kind": "shake", "at": 16}, {"kind": "punch_in", "at": 6}]}
    assert jolt_frames(shot, 30) == {16, 17, 18}
    assert jolt_frames(shot, 60) == set(range(16, 22))
    assert jolt_frames({"frames": 12, "impulse": {"kind": "whip", "at": 5}}, 30) == set(range(5, 11))
    assert jolt_frames({"frames": 18, "impulses": [{"kind": "shake", "at": 17}]}, 30) == {17}
    assert jolt_frames({"frames": 20, "impulses": [{"kind": "snap_zoom", "at": 2}, {"kind": "push", "at": 0}]},
                       30) == set()
    assert jolt_frames({"frames": 20}, 30) == set()


def test_the_lens_floor_lets_rig_cameras_widen_to_060_face_overrides_to_075_other_overrides_to_080():
    from cf.rbx.blender.shots import lens_floor

    override = {"pos": [0, 0, 1], "rot": [90, 0, 0], "lens": 30}
    assert lens_floor({"camera": "wide"}) == 0.6
    assert lens_floor({"camera": "face_xcu", "subject": "a"}) == 0.6
    assert lens_floor({"camera": "wide", "camera_override": override}) == 0.8
    assert lens_floor({"camera": "two_shot", "camera_override": override}) == 0.8
    for camera in ("face_xcu", "medium", "ots"):
        assert lens_floor({"camera": camera, "subject": "a", "camera_override": override}) == 0.75
    assert lens_floor({"camera": "pov_hands", "subject": "a"}) == 1.0
    assert lens_floor({"camera": "pov_hands", "subject": "a", "camera_override": override}) == 0.8


def test_impulse_zoom_is_the_lens_factor_the_zoom_impulses_alone_add():
    from cf.rbx.blender.shots import impulse_zoom

    shot = _shot("wide", frames=20, impulses=[{"kind": "punch_in", "at": 2}, {"kind": "shake", "at": 12}])
    zoom = impulse_zoom(shot, 30)
    assert zoom[0] == zoom[1] == 1.0
    assert zoom[5] == pytest.approx(1.35) and zoom[19] == pytest.approx(1.35)
    assert 1.0 < zoom[3] < zoom[4] < 1.35
    track = camera_track(shot, 30, lens=24.0, aspect=9 / 16)
    assert all(_zoom(track, f) > zoom[f] for f in range(1, 20))
    assert impulse_zoom(_shot(impulses=[{"kind": "whip", "at": 2}]), 30) == {}
    snap = impulse_zoom(_shot(frames=10, impulses=[{"kind": "snap_zoom", "at": 4}]), 30)
    assert snap[4] == pytest.approx(1.24) and snap[9] == 1.0


def test_an_ots_shot_skips_its_over_head_and_a_pov_shot_checks_every_head_for_the_title_box_only():
    from cf.rbx.blender.shots import title_only_heads, unchecked_heads

    heads = ["mom", "big_bro", "dad"]
    assert unchecked_heads({"camera": "ots", "subject": "big_bro", "over": "mom"}, heads) == ["mom"]
    assert unchecked_heads({"camera": "pov_hands"}, heads) == []
    assert title_only_heads({"camera": "pov_hands"}, heads) == heads
    assert title_only_heads({"camera": "ots", "over": "mom"}, heads) == []
    assert unchecked_heads({"camera": "face_xcu", "subject": "big_bro"}, heads) == []
    assert unchecked_heads({"camera": "ots", "camera_override": {}}, heads) == []


ZONE = (60, 476, 940, 1490)
TITLE = (162, 300, 918, 476)


def test_a_pov_shift_is_zero_when_no_head_meets_the_title_box_and_the_props_sit_in_the_zone():
    from cf.rbx.blender.shots import pov_shift

    assert pov_shift([[400, 600, 600, 800]], [[300, 900, 700, 1200]], ZONE, TITLE, 8) == (0.0, 0.0)


def test_a_pov_shift_pushes_a_head_below_the_title_box_by_the_least_move():
    from cf.rbx.blender.shots import pov_shift

    assert pov_shift([[400, 456, 600, 650]], [[300, 900, 700, 1200]], ZONE, TITLE, 8) == (0.0, 28.0)


def test_a_pov_shift_lifts_the_head_over_the_title_box_when_the_props_cannot_go_lower():
    from cf.rbx.blender.shots import pov_shift

    assert pov_shift([[400, 456, 600, 600]], [[300, 1000, 700, 1480]], ZONE, TITLE, 8) == (0.0, -308.0)


def test_a_pov_shift_slides_the_head_beside_the_title_box_when_that_is_the_least_move():
    from cf.rbx.blender.shots import pov_shift

    assert pov_shift([[880, 350, 1000, 700]], [[300, 1000, 700, 1480]], ZONE, TITLE, 8) == (46.0, 0.0)


def test_a_pov_shift_is_none_when_no_shift_keeps_the_heads_out_and_the_props_in():
    from cf.rbx.blender.shots import pov_shift

    assert pov_shift([[100, 200, 1000, 900]], [[300, 1000, 700, 1480]], ZONE, TITLE, 8) is None
    assert pov_shift([], [[0, 400, 1080, 1500]], ZONE, TITLE, 8) is None


def test_the_props_a_pov_keeps_in_are_the_held_ones_and_what_sits_on_them():
    from cf.rbx.blender.shots import pov_props

    shot = {"props": [{"id": "plate", "states": [{"at": 0, "held_by": "big_bro"}, {"at": 9, "slot": "place"}]},
                      {"id": "burger", "on": "plate"}, {"id": "remote_2", "worn_by": "dad", "spot": "back_pocket"},
                      {"id": "transmitter", "held_by": "big_bro", "hand": "left"}, {"id": "vase", "slot": "shelf"}]}
    assert pov_props(shot) == ["plate", "burger", "transmitter"]
