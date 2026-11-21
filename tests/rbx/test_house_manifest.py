import json
import math
from pathlib import Path

import pytest

from cf.rbx.blender.house import make_manifest, part_transforms, room_origin, to_room
from cf.rbx.episode import CAMERAS, DOORS, ROOM_MARKS, ROOM_OBJECTS, ROOM_SLOTS, SETS

FORMAT = Path(__file__).resolve().parents[2] / "formats" / "roblox-family"
BUILT = ("kitchen", "living_room")


@pytest.fixture
def manifest():
    return make_manifest(2.0)


def test_manifest_has_frozen_rooms_and_camera_presets(manifest):
    assert manifest["schema"] == "cf-rbx-house/1"
    assert manifest["set"] == "house"
    assert manifest["blend"] == "house.blend"
    assert tuple(manifest["rooms"]) == SETS["house"]
    for room, entry in manifest["rooms"].items():
        if room in BUILT:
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
            assert entry == {
                "status": "stub", "floor_marks": {}, "slots": {}, "cameras": {}, "doorways": {}, "objects": {},
            }


@pytest.mark.parametrize("room", BUILT)
def test_marks_slots_and_objects_are_the_frozen_names(manifest, room):
    entry = manifest["rooms"][room]
    assert tuple(entry["floor_marks"]) == ROOM_MARKS[room]
    assert tuple(entry["slots"]) == ROOM_SLOTS[room]
    for name, states in ROOM_OBJECTS[room].items():
        assert tuple(entry["objects"][name]["states"]) == states
    for mark, value in entry["floor_marks"].items():
        assert value["object"] == f"house.{room}.mark.{mark}"
        assert value["location"][2] == manifest["coordinates"]["floor_z"]
        assert 0 <= value["facing_deg"] < 360
    for slot, value in entry["slots"].items():
        assert value["object"] == f"house.{room}.slot.{slot}"
        assert value["location"][2] > 0
        if "behind" in value:
            assert value["behind"] in ROOM_OBJECTS[room]


@pytest.mark.parametrize("room", BUILT)
def test_every_frozen_door_has_a_doorway_camera(manifest, room):
    entry = manifest["rooms"][room]
    doors = [name for name in ROOM_OBJECTS[room] if name in DOORS]
    assert sorted(entry["doorways"]) == sorted(doors)
    for door, preset in entry["doorways"].items():
        assert entry["cameras"][preset]["door"] == door
        assert entry["objects"][door]["door"] is True
        assert entry["floor_marks"][door]


def test_sample_episode_names_resolve(manifest):
    sample = json.loads((FORMAT / "samples/episode.sample.json").read_text(encoding="utf-8"))
    for shot in sample["shots"]:
        entry = manifest["rooms"][shot["room"]]
        assert shot["camera"] in entry["cameras"]
        if "door" in shot:
            assert entry["doorways"][shot["door"]] == shot["camera"]
        for actor in shot["cast"]:
            for point in [actor, *actor.get("path", [])]:
                if "mark" in point:
                    assert point["mark"] in entry["floor_marks"]
        for prop in shot.get("props", []):
            for place in [prop, *prop.get("states", [])]:
                if "slot" in place:
                    assert place["slot"] in entry["slots"]
                if "mark" in place:
                    assert place["mark"] in entry["floor_marks"]
        for change in shot.get("set_state", []):
            assert change["state"] in entry["objects"][change["object"]]["states"]


@pytest.mark.parametrize(
    "room,slot,obj,parts",
    [
        ("kitchen", "fridge_shelf", "fridge_door", 1),
        ("living_room", "sofa_cushion", "sofa_cushion", 1),
        ("living_room", "tv_cabinet_inside", "tv_cabinet_doors", 2),
    ],
)
def test_each_burger_hiding_place_sits_behind_an_object_with_parts(manifest, room, slot, obj, parts):
    entry = manifest["rooms"][room]
    assert entry["slots"][slot]["behind"] == obj
    assert len(entry["objects"][obj]["parts"]) == parts


def test_every_part_rests_at_its_pivot_and_moves_in_the_other_state(manifest):
    for room in BUILT:
        for obj in manifest["rooms"][room]["objects"].values():
            rest, moved = obj["states"]
            for part in obj["parts"]:
                assert part["object"].startswith(f"house.{room}.movable.")
                assert tuple(part["transforms"]) == (rest, moved)
                assert part["transforms"][rest] == {"location": part["pivot"], "rotation_deg": [0, 0, 0]}
                assert part["transforms"][moved] != part["transforms"][rest]


def test_doors_swing_and_the_cushion_lifts(manifest):
    kitchen = manifest["rooms"]["kitchen"]["objects"]
    living = manifest["rooms"]["living_room"]["objects"]
    left, right = living["tv_cabinet_doors"]["parts"]
    assert left["transforms"]["open"]["rotation_deg"][2] < 0 < right["transforms"]["open"]["rotation_deg"][2]
    assert kitchen["fridge_door"]["parts"][0]["transforms"]["open"]["rotation_deg"][2] < 0
    for door in DOORS:
        room = "kitchen" if door in kitchen else "living_room"
        leaf = manifest["rooms"][room]["objects"][door]["parts"][0]
        assert leaf["transforms"]["open"]["rotation_deg"][2] < 0
    cushion = living["sofa_cushion"]["parts"][0]
    assert cushion["transforms"]["up"]["location"][2] == pytest.approx(cushion["pivot"][2] + 0.40)


@pytest.mark.parametrize("room", BUILT)
def test_room_axes_are_centred_on_the_floor_with_back_wall_at_plus_y(manifest, room):
    entry = manifest["rooms"][room]
    wide = entry["cameras"]["wide"]
    assert wide["location"][1] < 0 < wide["target"][1]
    door_mark = entry["floor_marks"][entry["cameras"]["doorway"]["door"]]
    assert door_mark["location"][1] < 0
    assert to_room(room, room_origin(room)) == [0, 0, 0]


def test_wide_and_doorway_presets_look_down_at_the_floor(manifest):
    for room in BUILT:
        for preset in ("wide", "doorway"):
            camera = manifest["rooms"][room]["cameras"][preset]
            (x0, y0, z0), (x1, y1, z1) = camera["location"], camera["target"]
            pitch = math.degrees(math.atan2(z1 - z0, math.hypot(x1 - x0, y1 - y0)))
            assert -35 < pitch < -15


def test_part_transforms_names_rest_and_moved_transforms():
    assert part_transforms([1, 2, 3], ("down", "up"), (5, 0, 0), (0, 0, 0.5)) == {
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
    assert scale["character_height_m"] == 1.8
    assert scale["metres_per_stud"] == pytest.approx(1.8 / 5.2)
    with pytest.raises(ValueError, match="measured 1 m"):
        make_manifest(1.0)


def test_manifest_records_the_sky_fallback():
    assert make_manifest(2.0, uses_hdri=False)["sources"]["window_exteriors"] == {
        "name": "Procedural daylight sky",
    }
