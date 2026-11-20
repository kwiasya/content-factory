import json
import math
from pathlib import Path

import pytest

from cf.rbx.blender.house import make_manifest, movable_states
from cf.rbx.episode import CAMERAS, SETS

FORMAT = Path(__file__).resolve().parents[2] / "formats" / "roblox-family"


@pytest.fixture
def manifest():
    return make_manifest(2.0)


def test_manifest_has_frozen_rooms_and_camera_presets(manifest):
    assert manifest["schema"] == "cf-rbx-house/1"
    assert manifest["set"] == "house"
    assert manifest["blend"] == "house.blend"
    assert tuple(manifest["rooms"]) == SETS["house"]
    for room, entry in manifest["rooms"].items():
        if room in {"kitchen", "living_room"}:
            assert entry["status"] == "built"
            assert entry["scene"] == entry["collection"] == f"house.{room}"
            assert tuple(entry["cameras"]) == CAMERAS
            assert entry["previews"] == {
                "wide": f"{room}_wide.png",
                "doorway": f"{room}_doorway.png",
            }
            for preset, camera in entry["cameras"].items():
                assert camera["object"] == f"house.{room}.camera.{preset}"
                assert len(camera["location"]) == len(camera["target"]) == 3
                assert math.dist(camera["location"], camera["target"]) > 0
                assert camera["lens_mm"] > 0
        else:
            assert entry == {"status": "stub", "floor_marks": {}, "slots": {}, "cameras": {}, "movables": {}}


def test_sample_episode_marks_resolve(manifest):
    sample = json.loads((FORMAT / "samples/episode.sample.json").read_text(encoding="utf-8"))
    for shot in sample["shots"]:
        room = shot["room"]
        entry = manifest["rooms"][room]
        assert shot["camera"] in entry["cameras"]
        for actor in shot["cast"]:
            if "mark" in actor:
                mark = entry["floor_marks"][actor["mark"]]
                assert mark["location"][2] == manifest["coordinates"]["floor_z"]
                assert 0 <= mark["facing_deg"] < 360
        for prop in shot.get("props", []):
            if "mark" in prop:
                slot = entry["slots"][prop["mark"]]
                assert slot["location"][2] > 0


def test_floor_marks_and_slots_are_separate_and_unambiguous(manifest):
    for room, entry in manifest["rooms"].items():
        assert not entry["floor_marks"].keys() & entry["slots"].keys()
        for mark, value in entry["floor_marks"].items():
            assert value["object"] == f"house.{room}.mark.{mark}"
        for slot, value in entry["slots"].items():
            assert value["object"] == f"house.{room}.slot.{slot}"
            assert value["behind"] in entry["movables"]


@pytest.mark.parametrize(
    "room,slot,movable,states",
    [
        ("kitchen", "fridge_shelf", "fridge_door", ("closed", "open")),
        ("living_room", "sofa_cushion", "sofa_lift_cushion", ("down", "up")),
        ("living_room", "tv_cabinet_inside", "tv_cabinet_door", ("closed", "open")),
    ],
)
def test_each_burger_hiding_place_has_a_separate_piece_with_named_states(manifest, room, slot, movable, states):
    entry = manifest["rooms"][room]
    assert entry["slots"][slot]["behind"] == movable
    piece = entry["movables"][movable]
    assert piece["object"] == f"house.{room}.movable.{movable}"
    assert tuple(piece["states"]) == states
    assert piece["default"] == states[0]
    rest, moved = (piece["states"][name] for name in states)
    assert rest == {"location": piece["pivot"], "rotation_deg": [0, 0, 0]}
    assert rest != moved


def test_every_movable_rests_at_its_pivot(manifest):
    for entry in manifest["rooms"].values():
        for piece in entry["movables"].values():
            assert piece["states"][piece["default"]]["location"] == piece["pivot"]
            assert len(piece["states"]) == 2


def test_doors_swing_into_the_room_and_the_cushion_lifts(manifest):
    kitchen = manifest["rooms"]["kitchen"]["movables"]
    living = manifest["rooms"]["living_room"]["movables"]
    assert kitchen["fridge_door"]["states"]["open"]["rotation_deg"][2] < 0
    assert living["tv_cabinet_door"]["states"]["open"]["rotation_deg"][2] < 0
    assert living["tv_cabinet_right_door"]["states"]["open"]["rotation_deg"][2] > 0
    cushion = living["sofa_lift_cushion"]
    assert cushion["states"]["up"]["location"][2] == pytest.approx(cushion["pivot"][2] + 0.40)


def test_movable_states_names_rest_and_moved_transforms():
    assert movable_states((1, 2, 3), ("down", "up"), ((0, 0, 0), (5, 0, 0)), (0, 0, 0.5)) == {
        "down": {"location": [1, 2, 3], "rotation_deg": [0, 0, 0]},
        "up": {"location": [1, 2, 3.5], "rotation_deg": [5, 0, 0]},
    }


def test_manifest_is_json_and_uses_the_series_picture_window_and_cast_scale(manifest):
    assert json.loads(json.dumps(manifest, allow_nan=False)) == manifest
    style = json.loads((FORMAT / "style.json").read_text(encoding="utf-8"))
    picture = style["layout"]["picture"]
    assert manifest["picture_size"] == [picture["w"], picture["h"]]
    scale = manifest["scale"]
    assert scale["character_height_studs"] == 5.2
    assert scale["metres_per_stud"] == pytest.approx(2.0 / 5.2)
    with pytest.raises(ValueError, match="measured 1 m"):
        make_manifest(1.0)


def test_manifest_records_the_sky_fallback():
    assert make_manifest(2.0, uses_hdri=False)["sources"]["window_exteriors"] == {
        "name": "Procedural daylight sky",
    }
