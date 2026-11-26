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
        "fridge_door": [(0, "closed"), (12, "closed"), (22, "open")],
        "kitchen_door": [(0, "open")],
    }
    assert set_state_keys(shot, objects, 60)["fridge_door"][-1] == (32, "open")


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



def test_town_roles_share_the_body_and_are_buildable(tmp_path):
    (tmp_path / "neutral.png").write_bytes(b"png")
    shots = [{"id": "s01", "cast": [{"role": "cop", "faces": [{"key": "neutral", "at": 0}]},
                                    {"role": "kid", "id": "kid_a", "faces": [{"key": "neutral", "at": 0}]}]}]
    assert unbuildable(shots, {"neutral": tmp_path / "neutral.png"}) == []


def test_a_seated_clip_on_a_seat_mark_raises_the_root_to_the_seat():
    from types import SimpleNamespace

    library = _library(walk=(32, True, ("walk",)), sit_sofa=(24, False, ("sit", "sofa")),
                       sit_idle=(40, True, ("sit", "sofa")))
    lift = plan.SEAT_HEIGHT_M["family_home"]["sofa"] - plan.SEATED_HIPS_M
    assert lift == pytest.approx(0.049)
    walk_in = {"role": "big_bro", "mark": "rug", "path": [{"mark": "sofa", "at": 10}],
               "clip": [{"clip": "walk", "at": 0}, {"clip": "sit_sofa", "at": 10}]}
    z = plan.seat_lift(walk_in, "family_home", library, 20)
    assert z[:10] == [0.0] * 10
    assert z[10] == pytest.approx(lift / 4) and z[13:] == pytest.approx([lift] * 7)
    assert plan.seat_lift({"role": "big_bro", "mark": "sofa", "clip": "sit_idle"}, "family_home", library, 3) == \
        pytest.approx([lift] * 3)
    assert plan.seat_lift({"role": "big_bro", "mark": "rug", "clip": "sit_idle"}, "family_home", library, 2) == [0.0] * 2
    assert plan.seat_lift({"role": "big_bro", "mark": "sofa", "clip": "sit_idle"}, "house", library, 2) == [0.0] * 2
    out = {"role": "big_bro", "mark": "sofa", "clip": [{"clip": "sit_idle", "at": 0}, {"clip": "walk", "at": 4}]}
    assert plan.seat_lift(out, "family_home", library, 9)[8] == pytest.approx(0.0)


def test_a_body_that_lands_lying_on_the_sofa_rests_on_its_cushions():
    from types import SimpleNamespace

    library = _library(run=(20, True, ("locomotion",)),
                       faceplant=(26, False, ("faceplant", "fall"), {"root_offset": (0.0, 1.25)}),
                       lie_floor=(1, False, ("floor", "reaction")))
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


def test_a_framed_wide_fits_only_props_the_framed_cast_holds_wears_or_carries():
    shot = {"frame": ["dad"], "props": [
        {"id": "dualsense", "held_by": "big_bro", "hand": "both"},
        {"id": "transmitter", "states": [{"at": 0, "mark": "rug"}, {"at": 9, "worn_by": "dad", "spot": "belt"}]},
        {"id": "toy", "pos": [0, 0], "vehicle": True, "path": [{"pos": [1, 0], "at": 5}]},
        {"id": "antenna", "states": [{"at": 0, "on": "transmitter"}]},
        {"id": "cup", "states": [{"at": 0, "on": "toy"}]},
    ]}
    assert plan.wide_props(shot) == {"transmitter", "antenna"}


def _library(**clips):
    from types import SimpleNamespace

    entries = {}
    for name, (length, loop, tags, *rest) in clips.items():
        extra = rest[0] if rest else {}
        entries[name] = SimpleNamespace(id=name, kind="clip", frame_range=(0, length), loop=loop, tags=tags,
                                        root_offset=extra.get("root_offset"), settle=extra.get("settle", True))
    return SimpleNamespace(entries=entries)


SETTLE_LIBRARY = _library(
    idle=(44, True, ("standing",)), sit_idle=(40, True, ("sit", "sofa"), {"root_offset": (0.002, -0.216)}),
    sit_chair_idle=(40, True, ("sit", "chair"), {"root_offset": (0.002, -0.216)}),
    point=(25, False, ("accuse", "point")),
    pocket_out_seated=(26, False, ("pocket", "sit", "sofa"), {"root_offset": (0.002, -0.216)}),
    sit_enter=(24, False, ("sit", "chair"), {"root_offset": (0.002, -0.216)}),
    faceplant=(26, False, ("faceplant", "fall"), {"root_offset": (0.0, 1.25)}),
    kneel_down=(30, False, ("kneel", "beg")), flex=(14, False, ("flex",), {"settle": False}),
    walk_in=(32, True, ("locomotion", "walk")), floor_sit=(22, False, ("sit", "floor", "rug")),
    sit_lean_left=(26, False, ("sit", "floor", "lean")), floor_fidget=(36, True, ("sit", "floor", "fidget")),
    shock_jump_back=(18, False, ("shock", "jump", "reaction"), {"root_offset": (0.0, -0.396)}))


def test_a_one_shot_settles_into_the_idle_of_its_posture_right_at_its_end_over_a_crossfade():
    assert plan.SETTLE_F == 0 and plan.SETTLE_BLEND_F == 6
    blend = plan.SETTLE_BLEND_F
    assert plan.settled_segments({"clip": "point"}, SETTLE_LIBRARY, 30, 60) == [
        {"clip": "point", "at": 0, "from": 0, "speed": 1.0},
        {"clip": "idle", "at": 25, "from": 0, "speed": 1.0, "blend": blend}]
    later = {"clip": [{"clip": "walk_in", "at": 0}, {"clip": "point", "at": 10, "speed": 1.25}]}
    assert plan.settled_segments(later, SETTLE_LIBRARY, 30, 60)[-1]["at"] == 10 + 20
    assert plan.settled_segments({"clip": "point"}, SETTLE_LIBRARY, 60, 120)[-1]["at"] == 50
    assert plan.settled_segments({"clip": "pocket_out_seated"}, SETTLE_LIBRARY, 30, 60)[-1]["clip"] == "sit_idle"
    assert plan.settled_segments({"clip": "sit_enter"}, SETTLE_LIBRARY, 30, 60)[-1]["clip"] == "sit_chair_idle"
    assert plan.settled_segments({"clip": "floor_sit"}, SETTLE_LIBRARY, 30, 60)[-1]["clip"] == "floor_fidget"
    assert plan.settled_segments({"clip": "sit_lean_left"}, SETTLE_LIBRARY, 30, 60)[-1]["clip"] == "floor_fidget"
    assert plan.settled_segments({"clip": "shock_jump_back"}, SETTLE_LIBRARY, 30, 60)[-1]["clip"] == "idle"
    segments = plan.settled_segments({"clip": "point"}, SETTLE_LIBRARY, 30, 60)
    ramp = [clip_influence(segments, 1, f) for f in range(24, 33)]
    assert ramp[0] == 0.0 and 0 < ramp[1] < ramp[3] < 1 and ramp[1 + blend] == 1.0


def test_any_clip_after_a_one_shot_crossfades_in_over_the_settle_blend():
    entry = {"clip": [{"clip": "point", "at": 0}, {"clip": "walk_in", "at": 30}]}
    segments = plan.settled_segments(entry, SETTLE_LIBRARY, 30, 80)
    assert [s["clip"] for s in segments] == ["point", "idle", "walk_in"]
    assert segments[2]["blend"] == plan.SETTLE_BLEND_F
    loops = plan.settled_segments({"clip": [{"clip": "walk_in", "at": 0}, {"clip": "idle", "at": 20}]},
                                  SETTLE_LIBRARY, 30, 40)
    assert "blend" not in loops[1] and clip_influence(loops, 1, 20 + BLEND_FRAMES) == 1.0


def test_a_one_shot_holds_when_the_next_clip_comes_first_or_when_it_ends_off_its_feet():
    def held(entry, frames=80):
        clips = [(s["clip"], s["at"]) for s in plan.settled_segments(entry, SETTLE_LIBRARY, 30, frames)]
        return clips == [(s["clip"], s["at"]) for s in clip_segments(entry)]

    assert held({"clip": [{"clip": "point", "at": 0}, {"clip": "walk_in", "at": 25}]})
    assert held({"clip": "point"}, frames=25)
    assert held({"clip": "point", "hold": True})
    assert held({"clip": [{"clip": "point", "at": 0, "hold": True}]})
    assert held({"clip": "faceplant"})
    assert held({"clip": "kneel_down"})
    assert held({"clip": "flex"})
    assert held({"clip": "idle"})
    assert plan.settled_segments({"pose": "freeze"}, SETTLE_LIBRARY, 30, 80) == clip_segments({"pose": "freeze"})


def test_the_root_carries_a_clip_s_off_root_end_into_the_next_clip_so_the_body_stays_put():
    entry = {"clip": "shock_jump_back"}
    segments = plan.settled_segments(entry, SETTLE_LIBRARY, 30, 40)
    carry = plan.root_carry(segments, SETTLE_LIBRARY, 40)
    assert carry[17] == (0.0, 0.0)
    assert carry[18 + plan.SETTLE_BLEND_F] == pytest.approx((0.0, -0.396))
    weight = clip_influence(segments, 1, 20)
    assert carry[20] == pytest.approx((0.0, -0.396 * weight))
    seated = plan.settled_segments({"clip": "pocket_out_seated"}, SETTLE_LIBRARY, 30, 60)
    assert set(plan.root_carry(seated, SETTLE_LIBRARY, 60)) == {(0.0, 0.0)}
    track = [(1.0, 2.0, 90.0)] * 3
    moved = plan.carried_track(track, [(0.0, 0.0), (0.0, -0.5), (0.2, 0.0)])
    assert [pytest.approx(p) for p in [(1.0, 2.0, 90.0), (1.5, 2.0, 90.0), (1.0, 2.2, 90.0)]] == moved


def test_calm_faces_blink_every_two_to_four_seconds_and_switches_stay_clean():
    faces = [{"key": "neutral", "at": 0}, {"key": "shocked", "at": 400}, {"key": "neutral", "at": 600}]
    track = plan.blink_faces(faces, 900, 30, seed=7)
    blinks = [k["at"] for k in track if k["key"] == "blink"]
    assert blinks and all(plan.keyed(track, f + 3, "key") != "blink" for f in blinks)
    assert all(plan.keyed(track, f + 2, "key") == "blink" for f in blinks)
    assert all(60 <= b - a <= 120 for a, b in zip(blinks, blinks[1:]) if b < 400 or a > 600)
    assert not [f for f in blinks if 400 - 6 <= f < 600 + 6]
    assert 6 <= blinks[0] <= 60
    assert all(plan.keyed(track, f, "key") == plan.keyed(faces, f, "key")
               for f in range(900) if not any(b <= f < b + 3 for b in blinks))
    assert plan.blink_faces(faces, 900, 30, seed=7) == track
    assert plan.blink_faces(faces, 900, 30, seed=8) != track
    assert plan.blink_faces([{"key": "angry", "at": 0}], 300, 30, seed=1) == [{"key": "angry", "at": 0}]
    at_60 = [k["at"] for k in plan.blink_faces(faces[:1], 600, 60, seed=7) if k["key"] == "blink"]
    assert all(120 <= b - a <= 240 for a, b in zip(at_60, at_60[1:]))


def _moving(layer, frames):
    return [f for f in range(2, frames)
            if any(max(abs(a - b) for a, b in zip(track[f], track[f - 2])) > 0.05 for track in layer.values())]


def test_the_idle_layer_breathes_turns_the_head_and_shifts_weight_on_every_frame():
    segments = [{"clip": "idle", "at": 0, "from": 0, "speed": 1.0}]
    layer = plan.idle_layer({"faces": [{"key": "neutral", "at": 0}]}, segments, 300, 30, seed=3, camera="ots")
    assert _moving(layer, 300) == list(range(2, 300))
    yaw = [x[1] for x in layer["Head"]]
    assert 10 <= max(abs(v) for v in yaw) <= 15.5
    turns = [f for f in range(1, 300) if abs(yaw[f] - yaw[f - 1]) > 0.5 and abs(yaw[f - 1] - yaw[f - 2]) <= 0.5]
    assert all(40 <= b - a <= 70 for a, b in zip(turns, turns[1:]))
    assert max(abs(x[0]) for x in layer["Spine2"]) > 0.8
    assert max(abs(x[2]) for x in layer["Spine"]) > 1.0
    assert plan.idle_layer({}, segments, 300, 30, seed=3, camera="ots") == layer
    assert plan.idle_layer({}, segments, 300, 30, seed=4, camera="ots") != layer


def test_the_idle_layer_is_larger_in_a_wide_and_rests_while_a_clip_acts():
    segments = [{"clip": "idle", "at": 0, "from": 0, "speed": 1.0}]
    close = plan.idle_layer({}, segments, 200, 30, seed=3, camera="face_xcu")
    wide = plan.idle_layer({}, segments, 200, 30, seed=3, camera="wide")
    assert max(abs(x[0]) for x in wide["Spine2"]) > 1.5 * max(abs(x[0]) for x in close["Spine2"])
    acting = [{"clip": "point", "at": 0, "from": 0, "speed": 1.0}, {"clip": "idle", "at": 100, "from": 0, "speed": 1.0}]
    layer = plan.idle_layer({}, acting, 200, 30, seed=3, camera="ots")
    assert max(abs(x[1]) for x in layer["Head"][:100]) == 0.0
    assert max(abs(x[2]) for x in layer["Spine"][:100]) == 0.0
    assert max(abs(x[0]) for x in layer["Spine2"][:100]) > 0.5
    assert max(abs(x[1]) for x in layer["Head"][110:]) > 0


def test_a_switch_to_a_strong_face_throws_the_head_and_chest_back_and_eases_them_home():
    entry = {"idle": False, "faces": [{"key": "neutral", "at": 0}, {"key": "shocked", "at": 20},
                                     {"key": "smile", "at": 40}, {"key": "scream", "at": 60}]}
    segments = [{"clip": "idle", "at": 0, "from": 0, "speed": 1.0}]
    layer = plan.idle_layer(entry, segments, 90, 30, seed=3, camera="ots")
    popped = sorted({f for f in range(90) for track in layer.values() if any(track[f])})
    assert popped == list(range(20, 29)) + list(range(60, 69))
    head = [layer["Head"][f][0] for f in range(90)]
    assert min(head[20:29]) == head[22] < -9 and layer["Spine2"][22][0] < -5
    assert head[20] > 0.5 * head[22] and head[28] > 0.2 * head[22]
    quiet = plan.idle_layer({"idle": False, "faces": [{"key": "shocked", "at": 0}]}, segments, 30, 30, seed=3,
                            camera="ots")
    assert not any(any(v) for track in quiet.values() for v in track)


def test_no_layer_moves_a_bone_out_and_back_in_a_single_frame():
    library = _library(idle=(44, True, ("standing",)), point=(25, False, ("accuse", "point")),
                       flex=(14, False, ("flex",), {"settle": False}), walk_in=(32, True, ("locomotion", "walk")))
    faces = [{"key": "neutral", "at": 0}, {"key": "shocked", "at": 12}, {"key": "smirk", "at": 30},
             {"key": "scream", "at": 41}, {"key": "furious", "at": 70}]
    entries = ({"clip": "idle"}, {"clip": "point"}, {"clip": "flex"},
               {"clip": [{"clip": "walk_in", "at": 0}, {"clip": "point", "at": 20}]}, {"pose": "idle"})
    for camera in ("face_xcu", "medium", "wide"):
        for seed in range(6):
            for entry in entries:
                entry = dict(entry, faces=faces)
                segments = plan.settled_segments(entry, library, 30, 90)
                layer = plan.idle_layer(entry, segments, 90, 30, seed=seed, camera=camera, library=library)
                for bone, track in layer.items():
                    for k in range(3):
                        x = [v[k] for v in track]
                        for f in range(1, 89):
                            if (x[f] - x[f - 1]) * (x[f] - x[f + 1]) > 0:
                                assert min(abs(x[f] - x[f - 1]), abs(x[f] - x[f + 1])) <= 1.0, (
                                    camera, seed, entry["clip"] if "clip" in entry else entry, bone, k, f)


def test_a_short_calm_shot_still_blinks():
    for seed in range(20):
        track = plan.blink_faces([{"key": "neutral", "at": 0}], 70, 30, seed=seed)
        assert any(k["key"] == "blink" for k in track), seed


def test_mediums_and_two_shots_get_a_softer_face_fill_than_a_close_up():
    assert plan.face_fill_scale("face_xcu") == plan.face_fill_scale("pov_hands") == 1.0
    for camera in ("medium", "two_shot"):
        assert 0 < plan.face_fill_scale(camera) < plan.face_fill_scale("face_xcu")
    for camera in ("wide", "ots", "floor", "doorway"):
        assert plan.face_fill_scale(camera) is None


def test_other_calm_faces_blink_with_their_own_closed_eye_decal():
    track = plan.blink_faces([{"key": "smirk", "at": 0}], 70, 30, seed=2)
    assert [k["key"] for k in track if k["key"] not in ("smirk",)] == ["smirk_blink"]


def test_a_held_end_pose_still_breathes_and_sways_without_glancing():
    entry = {"clip": "flex"}
    segments = plan.settled_segments(entry, SETTLE_LIBRARY, 30, 90)
    layer = plan.idle_layer(entry, segments, 90, 30, seed=5, camera="medium", library=SETTLE_LIBRARY)
    assert _moving(layer, 90) == list(range(2, 90))
    assert max(abs(x[2]) for x in layer["Spine"][20:]) > 1.5
    assert max(abs(x[1]) for x in layer["Head"]) == 0.0


def test_every_calm_stretch_long_enough_gets_a_blink():
    for seed in range(30):
        faces = [{"key": "neutral", "at": 0}, {"key": "shocked", "at": 40}]
        track = plan.blink_faces(faces, 45, 30, seed=seed)
        assert any(k["key"] == "blink" for k in track), seed


def test_the_idle_layer_never_stalls_and_never_snaps_when_a_one_shot_ends():
    for entry, frames in (({"clip": "point"}, 60), ({"clip": "flex"}, 60), ({"clip": "shock_jump_back"}, 44)):
        segments = plan.settled_segments(entry, SETTLE_LIBRARY, 30, frames)
        for seed in range(12):
            layer = plan.idle_layer(entry, segments, frames, 30, seed=seed, camera="medium", library=SETTLE_LIBRARY)
            def speed(f, axes):
                return sum(abs(layer[bone][f][k] - layer[bone][f - 1][k]) for bone in layer for k in axes)

            assert min(speed(f, (0, 1, 2)) for f in range(1, frames)) >= 0.15, (entry, seed)
            assert max(speed(f, (0, 2)) for f in range(1, frames)) <= 0.9, (entry, seed)


def test_a_held_end_pose_starts_swaying_before_the_clip_ends():
    entry = {"clip": [{"clip": "flex", "at": 0, "speed": 1.2}, {"clip": "walk_in", "at": 16}]}
    segments = plan.settled_segments(entry, SETTLE_LIBRARY, 30, 46)
    held = plan.held_weights(segments, SETTLE_LIBRARY, 46, 30)
    assert held[10] > 0 and held[14] == 1.0
    for seed in range(12):
        layer = plan.idle_layer(entry, segments, 46, 30, seed=seed, camera="medium", library=SETTLE_LIBRARY)
        roll = [abs(layer["Spine"][f][2] - layer["Spine"][f - 1][2]) for f in range(9, 16)]
        assert sum(roll) >= 0.3, (seed, roll)


def test_a_close_up_plays_a_fidget_loop_as_its_calm_idle_and_glances_only_a_little():
    library = _library(idle=(44, True, ("standing",)), sit_idle=(40, True, ("sit", "sofa")),
                       idle_fidget=(40, True, ("standing", "fidget", "background")),
                       sit_fidget=(32, True, ("sit", "sofa", "fidget")),
                       floor_fidget=(36, True, ("sit", "floor", "fidget")), point=(25, False, ("accuse", "point")),
                       walk_in=(32, True, ("locomotion", "walk")))
    entry = {"role": "mom", "clip": [{"clip": "walk_in", "at": 0}, {"clip": "sit_fidget", "at": 10},
                                     {"clip": "point", "at": 20}, {"clip": "idle_fidget", "at": 40}]}
    steady = plan.steady_entry(entry, library, "face_xcu")
    assert [item["clip"] for item in steady["clip"]] == ["walk_in", "sit_idle", "point", "idle"]
    assert plan.steady_entry({"clip": "idle_fidget"}, library, "face_xcu")["clip"] == "idle"
    assert plan.steady_entry({"clip": "floor_fidget"}, library, "face_xcu")["clip"] == "floor_fidget"
    assert plan.steady_entry(entry, library, "medium") == entry
    assert plan.steady_entry({"pose": "stand"}, library, "face_xcu") == {"pose": "stand"}
    segments = [{"clip": "idle", "at": 0, "from": 0, "speed": 1.0}]
    for seed in range(10):
        layer = plan.idle_layer({}, segments, 300, 30, seed=seed, camera="face_xcu")
        assert max(abs(v[1]) for v in layer["Head"]) <= 4.0


def test_a_seated_clip_after_a_one_shot_rises_onto_the_seat_with_the_body_s_crossfade():
    library = _library(idle=(44, True, ("standing",)), point=(25, False, ("accuse", "point")),
                       sit_sofa=(24, False, ("sit", "sofa")), sit_idle=(40, True, ("sit", "sofa")))
    lift = plan.SEAT_HEIGHT_M["family_home"]["sofa"] - plan.SEATED_HIPS_M
    entry = {"role": "big_bro", "mark": "sofa", "clip": [{"clip": "point", "at": 0}, {"clip": "sit_sofa", "at": 30}]}
    z = plan.seat_lift(entry, "family_home", library, 50, fps=30)
    assert z[29] == 0.0 and z[32] == pytest.approx(lift * 3 / 7) and z[36] == pytest.approx(lift)


def test_the_root_carry_follows_any_clip_after_an_off_root_end_and_a_later_walk_still_reaches_its_mark():
    entry = {"clip": [{"clip": "shock_jump_back", "at": 0}, {"clip": "point", "at": 18}]}
    segments = plan.settled_segments(entry, SETTLE_LIBRARY, 30, 50)
    carry = plan.root_carry(segments, SETTLE_LIBRARY, 50)
    assert carry[18 + plan.SETTLE_BLEND_F] == pytest.approx((0.0, -0.396))
    seated = {"clip": [{"clip": "sit_enter", "at": 0}, {"clip": "pocket_out_seated", "at": 24}]}
    assert set(plan.root_carry(plan.settled_segments(seated, SETTLE_LIBRARY, 30, 60), SETTLE_LIBRARY, 60)) == {
        (0.0, 0.0)}
    marks = {"door": {"location": [0.0, 0.0, 0.0], "facing_deg": 0}, "sofa": {"location": [2.0, 0.0, 0.0],
                                                                               "facing_deg": 0}}
    walk = {"mark": "door", "facing": 0, "clip": [{"clip": "shock_jump_back", "at": 0}, {"clip": "walk_in", "at": 30}],
            "path": [{"mark": "door", "at": 30}, {"mark": "sofa", "at": 60}]}
    segments = plan.settled_segments(walk, SETTLE_LIBRARY, 30, 70)
    track = plan.root_track(walk, marks, 70)
    moved = plan.carried_track(track, plan.root_carry(segments, SETTLE_LIBRARY, 70, track))
    assert moved[29][:2] == pytest.approx((0.0, -0.396))
    assert moved[60][:2] == pytest.approx((2.0, 0.0)) and moved[69][:2] == pytest.approx((2.0, 0.0))
    steps = [abs(moved[f][0] - moved[f - 1][0]) + abs(moved[f][1] - moved[f - 1][1]) for f in range(31, 60)]
    assert max(steps) < 2 * min(steps)


def test_a_body_lying_still_only_breathes():
    library = _library(idle=(44, True, ("standing",)),
                       faceplant=(26, False, ("faceplant", "fall"), {"root_offset": (0.0, 1.25)}),
                       lie_floor=(1, False, ("floor", "reaction")))
    for entry in ({"clip": "faceplant"}, {"clip": "lie_floor"}, {"pose": "lie_floor"}):
        segments = plan.settled_segments(entry, library, 30, 90)
        layer = plan.idle_layer(entry, segments, 90, 30, seed=4, camera="wide", library=library)
        assert max(abs(v[2]) for v in layer["Spine"]) == 0.0, entry


def test_a_scaled_body_sits_with_its_own_hips_on_the_seat():
    from cf.rbx.episode import ROLE_SCALE

    assert ROLE_SCALE["dad"] == 1.12 and ROLE_SCALE["lil_bro"] == 0.72
    library = _library(sit_idle=(40, True, ("sit", "sofa")))
    seat = plan.SEAT_HEIGHT_M["family_home"]["sofa"]
    for role in ("big_bro", "dad", "lil_bro"):
        z = plan.seat_lift({"role": role, "mark": "sofa", "clip": "sit_idle"}, "family_home", library, 2)
        assert z == pytest.approx([max(0.0, seat - plan.SEATED_HIPS_M * ROLE_SCALE[role])] * 2), role
    assert seat < plan.SEATED_HIPS_M * ROLE_SCALE["dad"]
    assert plan.seat_lift({"role": "dad", "mark": "sofa", "clip": "sit_idle"}, "family_home", library, 2) == [0.0, 0.0]


def test_a_calm_stretch_under_a_second_and_a_bit_never_blinks():
    for seed in range(30):
        assert plan.blink_faces([{"key": "neutral", "at": 0}], 35, 30, seed=seed) == [{"key": "neutral", "at": 0}]
        faces = [{"key": "smirk", "at": 0}, {"key": "shocked", "at": 30}]
        assert plan.blink_faces(faces, 70, 30, seed=seed) == faces
        assert any(k["key"] == "blink" for k in plan.blink_faces([{"key": "neutral", "at": 0}], 36, 30, seed=seed))


def test_no_blink_lands_on_a_punch_in():
    for seed in range(30):
        for punch in (8, 20, 40, 75):
            track = plan.blink_faces([{"key": "neutral", "at": 0}], 120, 30, seed=seed, quiet=(punch,))
            shut = [f for k in track if k["key"] == "blink" for f in range(k["at"], k["at"] + plan.BLINK_F)]
            assert shut and all(abs(f - punch) > plan.BLINK_CLEAR_F for f in shut), (seed, punch, shut)
