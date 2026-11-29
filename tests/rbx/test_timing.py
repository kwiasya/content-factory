import pytest

from cf.rbx.actions import ActionLibrary, ActionSpec, Marker
from cf.rbx.timing import derive_speeds, shot_warnings


def _spec(action_id, frames, *, loop=False, travel=None, markers=()):
    return ActionSpec(id=action_id, kind="clip", action=action_id, source_file="x.fbx", source_action=None,
                      licence="test", frame_range=(0, frames), loop=loop, markers=tuple(markers), tags=(),
                      preview="", travel_mps=travel)


LIBRARY = ActionLibrary(path=None, entries={
    "walk_in": _spec("walk_in", 32, loop=True, travel=0.5),
    "take_item": _spec("take_item", 24, markers=[Marker("grab_f", 10, hand="right")]),
    "hide": _spec("hide", 24, markers=[Marker("release_f", 12, hand="right")]),
})
MARKS = {"door": {"location": [0.0, 0.0, 0.0], "facing_deg": 0}, "far": {"location": [0.0, 3.0, 0.0], "facing_deg": 0},
         "near": {"location": [0.0, 1.8, 0.0], "facing_deg": 0}}


def _walker(**extra):
    return {"role": "big_bro", "clip": "walk_in", "mark": "door", "path": [{"mark": "far", "at": 60}], **extra}


def test_a_locomotion_clip_without_speed_matches_its_path():
    entry = derive_speeds(_walker(), MARKS, LIBRARY, 30, 60)
    assert entry["speed"] == pytest.approx(3.0)
    assert derive_speeds(_walker(speed=1.5), MARKS, LIBRARY, 30, 60)["speed"] == 1.5
    assert "speed" not in derive_speeds({"role": "big_bro", "clip": "walk_in", "mark": "door"}, MARKS, LIBRARY, 30, 60)


def test_paths_too_fast_for_their_clip_warn():
    shot = {"id": "s01", "frames": 60, "cast": [_walker(speed=1.0)]}
    assert shot_warnings(shot, MARKS, LIBRARY, 30) == [
        "big_bro walk_in steps at 0.50 m/s but the path moves 1.50 m/s on frames 0-60"]
    fast = {"id": "s01", "frames": 30, "cast": [_walker(path=[{"mark": "far", "at": 15}])]}
    assert "would play at 12.00x" in shot_warnings(fast, MARKS, LIBRARY, 30)[0]
    calm = {"id": "s01", "frames": 60, "cast": [_walker(path=[{"mark": "near", "at": 60}])]}
    assert shot_warnings(calm, MARKS, LIBRARY, 30) == []


def test_prop_switches_follow_the_hand_markers():
    def shot(clip, states):
        return {"id": "s01", "frames": 40, "cast": [{"role": "mom", "clip": clip, "mark": "door"}],
                "props": [{"id": "burger", "states": states}]}

    grab = [{"at": 0, "slot": "table"}, {"at": 30, "held_by": "mom", "hand": "right"}]
    assert shot_warnings(shot("take_item", grab), MARKS, LIBRARY, 30) == [
        "burger switches at 30 but mom's right hand grabs at 10"]
    grab[1]["at"] = 11
    assert shot_warnings(shot("take_item", grab), MARKS, LIBRARY, 30) == []
    release = [{"at": 0, "held_by": "mom", "hand": "right"}, {"at": 26, "slot": "table"}]
    assert shot_warnings(shot("hide", release), MARKS, LIBRARY, 30) == [
        "burger switches at 26 but mom's right hand lets go at 12"]


def _episode(*shots):
    return {"fps": 30, "shots": list(shots)}


def _shot(set_id, room, clip="walk_in"):
    return {"id": f"{set_id}-{room}", "set": set_id, "room": room, "frames": 60,
            "cast": [_walker(clip=clip, path=[{"mark": "near", "at": 60}])]}


HOUSE = {"rooms": {"kitchen": {"floor_marks": MARKS}}}


def test_timing_reads_each_shot_from_its_own_set_manifest():
    from cf.rbx.timing import timing_warnings

    manifests = {"house": {"rooms": {}}, "family_home": {"rooms": {"living": {"floor_marks": MARKS}}}}
    episode = _episode(_shot("family_home", "living", clip="walk_in"))
    episode["shots"][0]["cast"][0]["speed"] = 1.0
    assert timing_warnings(episode, LIBRARY, manifests) == [
        "family_home-living: big_bro walk_in steps at 0.50 m/s but the path moves 0.90 m/s on frames 0-60"]


def test_missing_rooms_manifests_and_clips_give_one_warning_instead_of_a_crash():
    from cf.rbx.timing import timing_warnings

    jump = _shot("house", "kitchen", clip="jump")
    jump["id"] = "jumper"
    checked = _shot("house", "kitchen")
    checked["cast"][0]["speed"] = 1.0
    episode = _episode(checked, _shot("house", "yard"), _shot("family_home", "living"), jump)
    assert timing_warnings(episode, LIBRARY, {"house": HOUSE, "family_home": None}) == [
        "house-kitchen: big_bro walk_in steps at 0.50 m/s but the path moves 0.90 m/s on frames 0-60",
        "timing not checked for house-yard, family_home-living, jumper: "
        "missing clip jump, room house/yard, the family_home set manifest"]


def test_a_mark_missing_from_the_manifest_gives_the_warning_instead_of_a_crash():
    from cf.rbx.timing import timing_warnings

    shot = _shot("house", "kitchen")
    shot["cast"][0]["path"] = [{"mark": "sofa_arm", "at": 30}]
    shot["cast"].append({"role": "lil_bro", "pose": "stand", "mark": "rug"})
    assert timing_warnings(_episode(shot), LIBRARY, {"house": HOUSE}) == [
        "timing not checked for house-kitchen: missing mark house/kitchen/rug, mark house/kitchen/sofa_arm"]


def test_a_manifest_of_the_wrong_shape_gives_the_warning_instead_of_a_crash():
    from cf.rbx.timing import timing_warnings

    episode = _episode(_shot("house", "kitchen"), _shot("family_home", "living"))
    assert timing_warnings(episode, LIBRARY, {"house": [], "family_home": {"rooms": {"living": {}}}}) == [
        "timing not checked for house-kitchen, family_home-living: "
        "missing room family_home/living floor marks, the house set manifest"]
