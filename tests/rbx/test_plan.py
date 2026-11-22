import pytest

from cf.rbx import plan
from cf.rbx.plan import (
    BLEND_FRAMES,
    TURN_FRAMES,
    clip_elapsed,
    clip_influence,
    clip_segments,
    heading,
    keyed,
    room_camera,
    root_track,
    set_state_keys,
    unbuildable,
)

MARKS = {
    "fridge_front": {"location": [-2.0, 1.0, 0.0], "facing_deg": 0},
    "center": {"location": [0.0, 0.0, 0.0], "facing_deg": 180},
}


@pytest.mark.parametrize(("dx", "dy", "facing"), [(0, 1, 0), (-1, 0, 90), (0, -1, 180), (1, 0, 270)])
def test_heading_is_counter_clockwise_from_plus_y(dx, dy, facing):
    assert heading(dx, dy) == pytest.approx(facing)


def test_rest_facing_comes_from_entry_mark_or_pos():
    assert root_track({"mark": "fridge_front"}, MARKS, 2) == [(-2.0, 1.0, 0.0)] * 2
    assert root_track({"mark": "fridge_front", "facing": 90}, MARKS, 1) == [(-2.0, 1.0, 90.0)]
    assert root_track({"pos": [1, 2]}, MARKS, 1) == [(1.0, 2.0, 180.0)]


def test_path_moves_evenly_faces_travel_then_turns_to_facing():
    entry = {"pos": [0, -2], "path": [{"pos": [0, 0], "at": 10}], "facing": 180}
    track = root_track(entry, MARKS, 10 + TURN_FRAMES + 2)
    assert track[0] == (0.0, -2.0, 0.0)
    assert track[5] == pytest.approx((0.0, -1.0, 0.0))
    assert track[10][:2] == (0.0, 0.0)
    assert track[10][2] == pytest.approx(0.0)
    assert track[10 + TURN_FRAMES // 2][2] == pytest.approx(270.0)
    assert track[-1] == (0.0, 0.0, 180.0)


def test_path_without_facing_keeps_the_last_leg_heading():
    entry = {"mark": "center", "path": [{"pos": [-1, 0], "at": 4}, {"mark": "fridge_front", "at": 8}]}
    track = root_track(entry, MARKS, 12)
    assert track[1][2] == pytest.approx(90.0)
    assert track[5][2] == pytest.approx(heading(-1, 1))
    assert track[11] == pytest.approx((-2.0, 1.0, heading(-1, 1)))


def test_clip_forms_normalise_to_segments():
    assert clip_segments({"clip": "walk_in", "speed": 1.5}) == [
        {"clip": "walk_in", "at": 0, "from": 0, "speed": 1.5}]
    sequence = clip_segments({"clip": [{"clip": "walk_in", "at": 0}, {"clip": "idle", "at": 20, "from": 4}]})
    assert sequence[1] == {"clip": "idle", "at": 20, "from": 4, "speed": 1.0}
    assert clip_segments({"pose": "freeze"})[0]["pose"] == "freeze"


def test_later_clips_fade_in_and_time_counts_from_their_start():
    segments = clip_segments({"clip": [{"clip": "walk_in", "at": 0}, {"clip": "idle", "at": 20, "from": 4}]})
    assert clip_influence(segments, 0, 30) == 1.0
    assert clip_influence(segments, 1, 19) == 0.0
    assert 0 < clip_influence(segments, 1, 20) < 1
    assert clip_influence(segments, 1, 20 + BLEND_FRAMES) == 1.0
    assert clip_elapsed(segments[1], 10) == 4
    assert clip_elapsed(segments[1], 25) == 9
    assert clip_elapsed({"from": 0, "at": 0, "speed": 1.5}, 4) == 6.0


def test_keyed_lists_hold_until_the_next_key():
    faces = [{"key": "neutral", "at": 0}, {"key": "angry", "at": 10}]
    assert [keyed(faces, f, "key") for f in (0, 9, 10, 40)] == ["neutral", "neutral", "angry", "angry"]


def test_set_state_starts_at_rest_and_tweens_later_changes():
    objects = {"fridge_door": {"states": ["closed", "open"]}, "kitchen_door": {"states": ["closed", "open"]}}
    shot = {"set_state": [{"object": "fridge_door", "state": "open", "at": 12},
                          {"object": "kitchen_door", "state": "open", "at": 0}]}
    assert set_state_keys(shot, objects, 30) == {
        "fridge_door": [(0, "closed"), (12, "closed"), (18, "open")],
        "kitchen_door": [(0, "open")],
    }
    assert set_state_keys(shot, objects, 60)["fridge_door"][-1] == (24, "open")


def test_room_camera_keeps_the_horizontal_field_of_view_on_a_vertical_sensor():
    camera = {"location": [0, -3, 2], "target": [0, 1, 0], "lens_mm": 26, "sensor_width_mm": 36.0,
              "sensor_fit": "HORIZONTAL"}
    plan = room_camera(camera, (1080, 1290))
    assert plan["lens"] == pytest.approx(26 * 1080 / 1290)
    assert plan["location"] == (0, -3, 2)


def test_guests_and_undrawn_faces_are_refused_up_front(tmp_path):
    (tmp_path / "neutral.png").write_bytes(b"png")
    faces = {"neutral": tmp_path / "neutral.png", "smile": tmp_path / "smile.png"}
    shots = [{"id": "s01", "cast": [{"role": "big_bro", "faces": [{"key": "neutral", "at": 0}]}]}]
    assert unbuildable(shots, faces) == []
    shots.append({"id": "s02", "cast": [
        {"role": "noob"},
        {"role": "lil_bro", "faces": [{"key": "smile", "at": 0}, {"key": "sob", "at": 4}]}]})
    assert unbuildable(shots, faces) == ["guest role not buildable yet: s02 noob",
                                         "no face decal drawn yet for: smile, sob"]


def test_a_seated_clip_on_a_seat_mark_raises_the_root_to_the_seat():
    from types import SimpleNamespace

    tags = {"walk": ("walk",), "sit_sofa": ("sit", "sofa"), "sit_idle": ("sit", "sofa")}
    library = SimpleNamespace(entries={k: SimpleNamespace(tags=v) for k, v in tags.items()})
    lift = plan.SEAT_HEIGHT_M["family_home"]["sofa"] - plan.SEATED_HIPS_M
    assert lift == pytest.approx(0.049)
    walk_in = {"role": "lil_bro", "mark": "rug", "path": [{"mark": "sofa", "at": 10}],
               "clip": [{"clip": "walk", "at": 0}, {"clip": "sit_sofa", "at": 10}]}
    z = plan.seat_lift(walk_in, "family_home", library, 20)
    assert z[:10] == [0.0] * 10
    assert z[10] == pytest.approx(lift / 4) and z[13:] == pytest.approx([lift] * 7)
    assert plan.seat_lift({"role": "dad", "mark": "sofa", "clip": "sit_idle"}, "family_home", library, 3) == \
        pytest.approx([lift] * 3)
    assert plan.seat_lift({"role": "dad", "mark": "rug", "clip": "sit_idle"}, "family_home", library, 2) == [0.0] * 2
    assert plan.seat_lift({"role": "dad", "mark": "sofa", "clip": "sit_idle"}, "house", library, 2) == [0.0] * 2
    out = {"role": "dad", "mark": "sofa", "clip": [{"clip": "sit_idle", "at": 0}, {"clip": "walk", "at": 4}]}
    assert plan.seat_lift(out, "family_home", library, 9)[8] == pytest.approx(0.0)


def test_a_body_that_lands_lying_on_the_sofa_rests_on_its_cushions():
    from types import SimpleNamespace

    library = SimpleNamespace(entries={
        "run": SimpleNamespace(tags=("locomotion",), root_offset=None),
        "faceplant": SimpleNamespace(tags=("faceplant", "fall"), root_offset=(0.0, 1.25)),
        "lie_floor": SimpleNamespace(tags=("floor", "reaction"), root_offset=None)})
    room = {"floor_marks": {"rug": {"location": [0, 0, 0], "facing_deg": 0}},
            "footprints": {"Lounge sofa": [[-3.8, -0.9], [-2.1, -0.9], [-2.1, 1.1], [-3.8, 1.1]]}}
    cushion = plan.SEAT_FOOTPRINT_M["family_home"]["Lounge sofa"]
    leap = {"role": "lil_bro", "mark": "rug", "facing": 90, "path": [{"pos": [-1.7, 0.2], "at": 4}],
            "clip": [{"clip": "run", "at": 0}, {"clip": "faceplant", "at": 4}]}
    z = plan.seat_lift(leap, "family_home", library, 12, room)
    assert z[0] == 0.0 and z[11] == pytest.approx(cushion)
    short = dict(leap, facing=270)
    assert plan.seat_lift(short, "family_home", library, 12, room)[11] == 0.0
    buried = {"role": "lil_bro", "pos": [-3.0, 0.1], "pose": "lie_floor"}
    assert plan.seat_lift(buried, "family_home", library, 2, room) == pytest.approx([cushion] * 2)


def test_spin_keys_turn_a_spinning_object_each_frame_and_hold_where_it_stops():
    import math

    from cf.rbx.motion import DESK_CHAIR_RPS, LP_RPS

    shot = {"frames": 40, "set_state": [
        {"object": "desk_chair", "state": "spin", "at": 10},
        {"object": "desk_chair", "state": "rest", "at": 20},
        {"object": "lp", "state": "spinning", "at": 0, "ease_out_s": 0.5},
        {"object": "big_door", "state": "open", "at": 5}]}
    keys = plan.spin_keys(shot, 30)
    assert set(keys) == {"desk_chair", "lp"}
    chair = dict(keys["desk_chair"])
    assert chair[0] == 0.0 and chair[10] == 0.0
    assert chair[11] == pytest.approx(math.tau * DESK_CHAIR_RPS / 30)
    assert chair[20] == pytest.approx(math.tau * DESK_CHAIR_RPS * 10 / 30)
    assert max(chair) == 20
    lp = dict(keys["lp"])
    assert sorted(lp) == list(range(40))
    assert lp[1] == pytest.approx(math.tau * LP_RPS / 30)
    assert lp[39] - lp[38] < 0.1 * lp[1]
    assert plan.spin_keys({"frames": 10}, 30) == {}


def test_a_wide_fits_props_the_cast_holds_wears_or_carries_and_props_on_a_path_not_parked_ones():
    shot = {"props": [
        {"id": "dualsense", "held_by": "big_bro", "hand": "both"},
        {"id": "ps5", "slot": "tv_cabinet_top"},
        {"id": "rc_truck", "mark": "lounge_passage", "facing": 90},
        {"id": "transmitter", "states": [{"at": 0, "mark": "rug"}, {"at": 9, "worn_by": "dad", "spot": "belt"}]},
        {"id": "toy", "pos": [0, 0], "vehicle": True, "path": [{"pos": [1, 0], "at": 5}]},
        {"id": "cup", "states": [{"at": 0, "on": "toy"}]},
        {"id": "plate", "on": "ps5"},
    ]}
    assert plan.wide_props(shot) == {"dualsense", "transmitter", "toy", "cup"}
