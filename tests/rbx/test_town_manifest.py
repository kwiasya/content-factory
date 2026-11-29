import json
import struct
from pathlib import Path

import pytest

from cf.rbx import series_root
from cf.rbx.episode import CAMERAS, SETS, TOWN_MARKS, TOWN_SCREENS, TOWN_SLOTS
from cf.rbx.plan import SEAT_HEIGHT_M
from cf.rbx.props import load_props
from cf.rbx.timing import SET_MANIFESTS

EXTERIORS = {"town_street", "kiosk", "road", "cafe", "lil_bro_house"}
LICENCES = {"CC0-1.0", "CC-BY-4.0"}
EPISODE_PROPS = ("letter", "tray", "chalk", "driver_car", "police_car", "teacher_glasses", "teacher_glasses_cracked",
                 "laptop", "nameplate", "folder", "coffee_cup")


def _load(set_id):
    path = series_root() / SET_MANIFESTS[set_id]
    if not path.is_file():
        pytest.skip(f"{set_id} set is not installed")
    return path.parent, json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def town():
    return _load("town")


def _png_size(path):
    with Path(path).open("rb") as f:
        header = f.read(24)
    assert header.startswith(b"\x89PNG\r\n\x1a\n")
    return struct.unpack(">II", header[16:24])


def test_town_rooms_marks_slots_and_screens_are_the_frozen_names(town):
    folder, manifest = town
    assert manifest["schema"] == "cf-rbx-house/1" and manifest["set"] == "town"
    assert (folder / manifest["blend"]).is_file()
    assert set(manifest["rooms"]) == set(SETS["town"])
    for room, entry in manifest["rooms"].items():
        assert set(entry["floor_marks"]) == set(TOWN_MARKS[room])
        assert set(entry["slots"]) == set(TOWN_SLOTS.get(room, ()))
        assert set(entry["screens"]) == set(TOWN_SCREENS.get(room, ()))
        assert entry["doors"] == {} and entry["objects"] == {}
        for mark in entry["floor_marks"].values():
            assert mark["location"][2] == 0


def test_town_cameras_cover_every_preset_but_the_doorway(town):
    folder, manifest = town
    presets = [name for name in CAMERAS if name != "doorway"]
    for room, entry in manifest["rooms"].items():
        assert set(entry["cameras"]) == set(presets)
        for preset in presets:
            assert entry["cameras"][preset]["sensor_fit"] == "VERTICAL"
            assert _png_size(folder / entry["previews"][preset]) == tuple(manifest["picture_size"]) == (1080, 1920)


def test_exteriors_have_a_sky_world_and_screens_have_default_pictures(town):
    folder, manifest = town
    for room, entry in manifest["rooms"].items():
        assert entry.get("world") if room in EXTERIORS else True
        for screen in entry["screens"].values():
            assert (folder / screen["default"]).is_file()
    assert manifest["rooms"]["classroom"]["screens"]["board"]["default"] == "screens/board_default.png"


def test_every_seat_mark_has_a_seat_height():
    for room, marks in TOWN_MARKS.items():
        for mark in set(SEAT_HEIGHT_M["town"]) & set(marks):
            assert SEAT_HEIGHT_M["town"][mark] > 0, (room, mark)
    assert set(SEAT_HEIGHT_M["town"]) <= {mark for marks in TOWN_MARKS.values() for mark in marks}


def test_credits_are_complete_and_cc0_or_cc_by(town):
    folder, manifest = town
    credits = manifest["credits"]
    assert credits
    for row in credits:
        assert set(row) == {"object", "title", "author", "licence", "source", "file"}
        assert all(row[key] for key in row), row
        assert row["licence"] in LICENCES, row
        assert row["source"].startswith("https://")
        assert (series_root().parent.parent / row["file"]).is_file(), row["file"]
    assert {row["author"] for row in credits} >= {"Kenney"}


def test_episode_props_are_in_the_props_manifest_with_vehicles_on_the_cars():
    try:
        props = load_props()
    except FileNotFoundError:
        pytest.skip("props manifest is not installed")
    for prop_id in EPISODE_PROPS:
        assert prop_id in props, prop_id
    assert props["laptop"].screen is not None
    for car in ("driver_car", "police_car"):
        vehicle = props[car].vehicle
        assert vehicle is not None and len(vehicle.wheels) == 4
        assert all(name.startswith(car) for wheel in vehicle.wheels for name in wheel)


def test_family_home_kitchen_has_a_window_out_camera_that_hides_the_daylight():
    _, manifest = _load("family_home")
    kitchen = manifest["rooms"]["kitchen"]
    camera = kitchen["cameras"]["window_out"]
    assert camera["hide"] == ["family_home.kitchen.Kitchen garden window daylight"]
    assert camera["location"][1] > kitchen["bounds"][3]
    assert kitchen["previews"]["window_out"] == "previews/kitchen_window_out.png"
    for room, entry in manifest["rooms"].items():
        if room != "kitchen":
            assert "window_out" not in entry["cameras"]
