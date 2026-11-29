import copy
import json
from pathlib import Path

import pytest

from cf.rbx import __main__ as cli
from cf.rbx import episode as ep

SAMPLE = Path(__file__).resolve().parents[2] / "formats" / "roblox-family" / "samples" / "episode.sample.json"


@pytest.fixture
def doc():
    return json.loads(SAMPLE.read_text(encoding="utf-8"))


def problems(d):
    return ep.validate(d).problems


def has(d, *fragments):
    found = problems(d)
    assert any(all(f in p for f in fragments) for p in found), found


def test_sample_is_clean(doc):
    f = ep.validate(doc)
    assert f.problems == []
    assert f.warnings == []


def test_frozen_names():
    assert len(ep.FACE_KEYS) == 30 == len(set(ep.FACE_KEYS))
    assert len(ep.FACE_KEYS_EP1) == 16 and set(ep.FACE_KEYS_EP1) <= set(ep.FACE_KEYS)
    assert len(ep.BONES) + len(ep.GLB_ROOT_JOINTS) == 35
    assert all(k.startswith("mixamorig:") and v.startswith(k + "_") for k, v in ep.BONES.items())
    assert set(ep.FAMILY_ROLES).isdisjoint(ep.GUEST_ROLES)


def test_sample_uses_only_episode1_faces(doc):
    keys = {f["key"] for s in doc["shots"] for c in s["cast"] for f in c.get("faces", [])}
    assert keys <= set(ep.FACE_KEYS_EP1)


def test_top_level(doc):
    d = copy.deepcopy(doc)
    d["schema"] = "cf-episode/1"
    d["fps"] = 24
    d["layout"] = "full"
    d["extra"] = 1
    del d["series"]
    has(d, "schema 'cf-episode/1' must be 'cf-rbx-episode/1'")
    has(d, "fps 24 is not one of 30, 60")
    has(d, "layout 'full'")
    has(d, "unknown field 'extra'")
    has(d, "missing field 'series'")


def test_title_one_line(doc):
    doc["title"] = "POV: two\nlines \U0001F480"
    has(doc, "title must be one line")


def test_title_shape_warns(doc):
    doc["title"] = "lil bro hides the burger"
    f = ep.validate(doc)
    assert f.problems == []
    assert any("does not open with" in w for w in f.warnings)
    assert any("does not end with" in w for w in f.warnings)


def test_room_belongs_to_set(doc):
    doc["shots"][0]["room"] = "garage"
    has(doc, "shots[0] s01", "room 'garage' is not one of living_room")


def test_camera_and_impulse(doc):
    doc["shots"][0]["camera"] = "drone"
    doc["shots"][1]["impulse"] = {"kind": "spin", "at": 99}
    has(doc, "camera 'drone'")
    has(doc, "s02 impulse", "kind 'spin' is not one of shake, snap_zoom, punch_in, whip, push")
    has(doc, "s02 impulse", "at 99 is outside the shot's 42 frames")


def test_duplicate_shot_id(doc):
    doc["shots"][1]["id"] = "s01"
    has(doc, "shots[1] s01", "used by an earlier shot")


def test_cast_role_and_motion(doc):
    cast = doc["shots"][0]["cast"][0]
    cast["role"] = "sister"
    cast["pose"] = "stand"
    has(doc, "cast[0]", "role 'sister' is not one of big_bro")
    has(doc, "cast[0]", "exactly one of clip, pose, got both")


def test_role_twice_in_shot(doc):
    shot = doc["shots"][5]
    shot["cast"][1]["role"] = "big_bro"
    has(doc, "s06 cast[1] big_bro", "appears twice in this shot")


def test_family_role_needs_faces_guest_does_not(doc):
    shot = doc["shots"][0]
    del shot["cast"][0]["faces"]
    shot["cast"].append({"role": "noob", "pose": "stand", "pos": [1.5, -2]})
    found = problems(doc)
    assert any("lil_bro" in p and "missing field 'faces'" in p for p in found), found
    assert not any("noob" in p for p in found), found


def test_face_keys(doc):
    faces = doc["shots"][0]["cast"][0]["faces"]
    faces[0]["at"] = 5
    faces[1]["key"] = "trollface"
    has(doc, "faces[0]", "first face key must be at frame 0, got 5")
    has(doc, "faces[1]", "key 'trollface'")
    doc["shots"][0]["cast"][0]["faces"] = [{"key": "smile", "at": 0}, {"key": "cry", "at": 0}]
    has(doc, "faces[1]", "must be later than the previous face key's 0")
    doc["shots"][0]["cast"][0]["faces"] = [{"key": "smile", "at": 0}, {"key": "cry", "at": 40}]
    has(doc, "faces[1]", "at 40 is outside the shot's 40 frames")


def test_place(doc):
    cast = doc["shots"][0]["cast"][0]
    cast["pos"] = [1, 2]
    has(doc, "cast[0] lil_bro", "exactly one of mark, pos, got mark, pos")
    del cast["mark"]
    cast["pos"] = [1, "x"]
    has(doc, "pos [1, 'x'] must be [x, y]")
    cast["pos"] = [1, 2]
    cast["facing"] = 360
    has(doc, "facing 360 must be degrees in [0, 360)")


def test_props(doc):
    shot = doc["shots"][2]
    shot["props"] = [{"id": "burger", "held_by": "mom"}, {"id": "burger", "mark": "table"}, {"id": "Cup"}]
    has(doc, "s03 props[0]", "held_by 'mom' is not in this shot's cast (lil_bro)")
    has(doc, "s03 props[1]", "id 'burger' appears twice")
    has(doc, "s03 props[2]", "id 'Cup' must be a lowercase id")
    has(doc, "s03 props[2]", "exactly one of mark, slot, pos, held_by")


def test_inserts(doc):
    shot = doc["shots"][0]
    shot["inserts"] = [
        {"type": "time_card", "at": 0, "frames": 20},
        {"type": "day_night", "at": 0, "frames": 10, "text": "night"},
        {"type": "phone_screen", "at": 30, "frames": 20},
        {"type": "sticker", "at": 0, "frames": 5},
    ]
    has(doc, "inserts[0] time_card", "missing field 'text'")
    has(doc, "inserts[1] day_night", "text is only for time_card, phone_screen")
    has(doc, "inserts[2] phone_screen", "at 30 + frames 20 runs past the shot's 40 frames")
    has(doc, "inserts[3]", "type 'sticker'")


def test_phone_screen_image_is_a_path_inside_the_episode_folder(doc):
    shot = doc["shots"][0]
    shot["inserts"] = [
        {"type": "phone_screen", "at": 0, "frames": 10, "image": "phone/burger.png"},
        {"type": "phone_screen", "at": 10, "frames": 10, "image": "../outside.png"},
        {"type": "time_card", "at": 20, "frames": 10, "text": "later", "image": "card.png"},
    ]
    found = problems(doc)
    assert not any("inserts[0]" in p for p in found), found
    has(doc, "inserts[1] phone_screen", "must be a path inside the episode folder")
    has(doc, "inserts[2] time_card", "image is only for phone_screen")


def test_day_night_straddles_the_cut_into_the_other_light(doc):
    first, second = doc["shots"][0], doc["shots"][1]
    first["inserts"] = [{"type": "day_night", "at": first["frames"] - 12, "frames": 24}]
    second["light"] = "night"
    assert problems(doc) == []
    second["light"] = "day"
    has(doc, "s01 inserts[0] day_night", "next shot s02 must have the other light")
    second["light"] = "night"
    first["inserts"][0]["at"] -= 1
    has(doc, "s01 inserts[0] day_night", "must be the cut")
    first["inserts"] = []
    last = doc["shots"][-1]
    last["inserts"] = [{"type": "day_night", "at": last["frames"] - 4, "frames": 8}]
    has(doc, "day_night", "needs a next shot to cut to")


def test_face_variants_are_frozen_keys(doc):
    entry = doc["shots"][0]["cast"][0]
    entry["faces"] = [{"key": "scream_open", "at": 0}, {"key": "scream_closed", "at": 4}]
    assert problems(doc) == []
    entry["faces"] = [{"key": "smile_open", "at": 0}]
    has(doc, "faces[0]", "smile_open")


def test_sound(doc):
    shot = doc["shots"][0]
    shot["sound"] = [
        {"kind": "interjection", "at": 0},
        {"kind": "interjection", "at": 0, "role": "mom"},
        {"kind": "hit", "at": 0, "role": "lil_bro"},
        {"kind": "music", "at": -1},
    ]
    has(doc, "sound[0]", "names the role")
    has(doc, "sound[1]", "role 'mom' is not in this shot's cast")
    has(doc, "sound[2]", "role is only for an interjection")
    has(doc, "sound[3]", "kind 'music'")
    has(doc, "sound[3]", "at -1 must be a whole frame number >= 0")


def test_frames(doc):
    doc["shots"][0]["frames"] = 1.5
    has(doc, "s01", "frames 1.5 must be a whole number > 0")


def test_pacing_warnings(doc):
    doc["shots"] = doc["shots"][1:4]
    f = ep.validate(doc)
    assert f.problems == []
    text = " | ".join(f.warnings)
    assert "length" in text and "outside 38-45 s" in text
    assert "frame 0 opens on face_xcu" in text


def test_median_at_60fps(doc):
    doc["fps"] = 60
    f = ep.validate(doc)
    assert any("median shot 0.70 s" in w for w in f.warnings), f.warnings


def test_empty_shots(doc):
    doc["shots"] = []
    has(doc, "shots must be a non-empty list")


def test_cli(tmp_path, capsys, doc, monkeypatch):
    monkeypatch.setenv("CF_LOCAL_ROOT", str(tmp_path / "no-series"))
    assert cli.main(["validate", str(SAMPLE)]) == 0
    out = capsys.readouterr().out
    assert "WARN timing not checked" in out and "WARN faces manifest" in out and "0 problems, 2 warnings" in out
    doc["shots"][0]["camera"] = "drone"
    (tmp_path / "episode.json").write_text(json.dumps(doc), encoding="utf-8")
    assert cli.main(["validate", str(tmp_path)]) == 1
    assert "camera 'drone'" in capsys.readouterr().out
    (tmp_path / "bad.json").write_text("{", encoding="utf-8")
    assert cli.main(["validate", str(tmp_path / "bad.json")]) == 2
    assert "not JSON" in capsys.readouterr().out
    assert cli.main(["validate", str(tmp_path / "missing")]) == 2


def test_doc_lists_every_frozen_name():
    text = (SAMPLE.parents[3] / "docs" / "rbx-episode.md").read_text(encoding="utf-8")
    names = [*ep.ROLES_V3, *ep.FACE_KEYS, *ep.FACE_VARIANTS, *ep.SETS, *ep.CAMERAS, *ep.IMPULSES, *ep.INSERTS, *ep.SOUND_KINDS,
             *ep.GLB_ROOT_JOINTS, ep.SKELETON, *ep.BONES, *ep.BONES.values()]
    names += [r for rooms in ep.SETS.values() for r in rooms]
    names += [*ep.LIGHTS, *ep.HANDS, *ep.DOORS, *ep.CAMERA_SUBJECT_REQUIRED, *ep.INSERT_IMAGE]
    names += [n for table in (ep.ROOM_MARKS, ep.ROOM_SLOTS) for room in table.values() for n in room]
    names += [n for room in ep.ROOM_OBJECTS.values() for obj, states in room.items() for n in (obj, *states)]
    names += [*ep.SCHEMA_VERSIONS, *ep.FORMATS, *ep.LAYOUTS, *ep.ASPECTS, *ep.FAMILY_HOME_DOORS, *ep.DOOR_STATES]
    names += [n for room in ep.FAMILY_HOME_MARKS.values() for n in room]
    names += [n for room in ep.FAMILY_HOME_OBJECTS.values() for obj, states in room.items() for n in (obj, *states)]
    names += [n for room in ep.FAMILY_HOME_SCREENS.values() for n in room]
    names += [n for room in ep.FAMILY_HOME_SLOTS.values() for n in room]
    names += [*ep.BODY_SPOTS, *ep.NARRATED_FORMATS, *ep.SLOT_KINDS]
    names += [n for room in ep.TOWN_SCREENS.values() for n in room]
    names += [n for table in (ep.TOWN_MARKS, ep.TOWN_SLOTS) for room in table.values() for n in room]
    names += [*ep.SHOT_CAMERAS_V3, *ep.BODY_SPOTS_V3]
    assert [n for n in names if f"`{n}`" not in text] == []
    family_home = text.split("### Set `family_home`", 1)[1].split("\n## ", 1)[0].splitlines()
    for room in ep.SETS["family_home"]:
        row = next(line for line in family_home if line.startswith(f"| `{room}` |"))
        assert all(f"`{m}`" in row for m in ep.FAMILY_HOME_MARKS[room]), room
        assert all(f"`{o}`" in row for o in ep.FAMILY_HOME_OBJECTS[room]), room
        assert all(f"`{n}`" in row for n in ep.FAMILY_HOME_SLOTS.get(room, ())), room
    assert f"{ep.CHAPTER_CARD_FRAMES} frames" in text
    starred = {k for k in ep.FACE_KEYS if f"`{k}`*" in text}
    assert starred == set(ep.FACE_KEYS_EP1)
    for role, scale in ep.ROLE_SCALE.items():
        assert f"`{role}` {scale:g}" in text, role
    assert "`POS_FACING_DEG`" in text and "`SET_STATE_TWEEN_S`" in text
    assert set(ep.ROLE_SCALE) == set(ep.ROLES_V3)


def shot_by_id(doc, sid):
    return next(s for s in doc["shots"] if s["id"] == sid)


def test_sample_shows_handoffs_and_furniture(doc):
    s02, s13, s23 = (shot_by_id(doc, i) for i in ("s02", "s13", "s23"))
    assert [st.get("held_by") for st in s02["props"][0]["states"]] == [None, "lil_bro"]
    assert [st["held_by"] for st in s13["props"][0]["states"]] == ["big_bro", "lil_bro"]
    assert [(st["at"], st["held_by"]) for st in s23["props"][0]["states"]] == [(0, "big_bro"), (10, "mom")]
    assert s02["set_state"] == [{"object": "fridge_door", "state": "open", "at": 0}]


def test_prop_states(doc):
    prop = shot_by_id(doc, "s13")["props"][0]
    prop["mark"] = "center"
    prop["states"][0]["at"] = 3
    prop["states"][1].update(hand="middle", visible="no")
    prop["states"].append({"at": 20, "slot": "fridge_shelf"})
    prop["states"].append({"at": 30, "mark": "center", "hand": "left"})
    has(doc, "s13 props[0]", "states or the single placement, not both (got states and mark)")
    has(doc, "s13 props[0] states[0]", "the first state must be at frame 0, got 3")
    has(doc, "s13 props[0] states[1]", "hand 'middle' is not one of right, left")
    has(doc, "s13 props[0] states[1]", "visible 'no' must be true or false")
    has(doc, "s13 props[0] states[2]", "slot 'fridge_shelf' is not a slot of living_room")
    has(doc, "s13 props[0] states[3]", "hand is only for held_by")


def test_set_state(doc):
    shot = shot_by_id(doc, "s08")
    shot["set_state"] = [
        {"object": "fridge_door", "state": "open", "at": 0},
        {"object": "sofa_cushion", "state": "open", "at": 2},
        {"object": "sofa_cushion", "state": "up", "at": 10},
        {"object": "sofa_cushion", "state": "down", "at": 10},
        {"object": "tv_cabinet_doors", "state": "open", "at": 99},
    ]
    has(doc, "s08 set_state[0]", "object 'fridge_door' is not an object of living_room")
    has(doc, "s08 set_state[1] sofa_cushion", "state 'open' is not one of down, up")
    has(doc, "s08 set_state sofa_cushion[2]", "must be later than the previous state change's 10")
    has(doc, "s08 set_state tv_cabinet_doors[0]", "at 99 is outside the shot's 45 frames")


def test_camera_subject_over_door(doc):
    shot_by_id(doc, "s01").pop("subject")
    s06 = shot_by_id(doc, "s06")
    s06["over"] = "lil_bro"
    s04 = shot_by_id(doc, "s04")
    s04["door"] = "fridge_door"
    s04["over"] = "big_bro"
    shot_by_id(doc, "s03")["door"] = "kitchen_door"
    shot_by_id(doc, "s10")["subject"] = "mom"
    has(doc, "s01", "camera face_xcu needs a subject")
    has(doc, "s06", "over and subject must be different")
    has(doc, "s04", "door 'fridge_door' is not a door of kitchen (kitchen_door)")
    has(doc, "s04", "over is only for camera ots")
    has(doc, "s03", "door is only for camera doorway")
    has(doc, "s10", "subject 'mom' is not in this shot's cast (big_bro)")
    del s06["over"]
    has(doc, "s06", "camera ots needs over")


def test_camera_override(doc):
    shot = shot_by_id(doc, "s03")
    shot["camera_override"] = {"pos": [0, -3, 1.6], "rot": [80, 0, 0], "lens": 35}
    assert problems(doc) == []
    shot["camera_override"] = {"pos": [0, 1], "rot": [80, 0, 0], "lens": 0}
    has(doc, "s03 camera_override", "pos must be [x, y, z]")
    has(doc, "s03 camera_override", "lens must be a focal length in mm > 0")


def test_clip_list_and_timing(doc):
    entry = shot_by_id(doc, "s08")["cast"][0]
    entry["clip"][0]["at"] = 2
    entry["clip"][1].update(speed=0, extra=1)
    entry["from"] = 5
    has(doc, "s08 cast[0] lil_bro clip[0]", "the first clip must be at frame 0, got 2")
    has(doc, "s08 cast[0] lil_bro clip[1]", "speed 0 must be a number > 0")
    has(doc, "s08 cast[0] lil_bro clip[1]", "unknown field 'extra'")
    has(doc, "s08 cast[0] lil_bro", "from goes with a single clip id")
    single = shot_by_id(doc, "s01")["cast"][0]
    single.update({"from": 12, "speed": 1.5})
    assert not any("s01" in p for p in problems(doc))
    single["from"] = -1
    has(doc, "s01 cast[0] lil_bro", "from -1 must be a whole frame number >= 0")


def test_path(doc):
    entry = shot_by_id(doc, "s07")["cast"][0]
    entry["path"] = [{"mark": "sofa_front", "at": 0}, {"mark": "fridge_front", "at": 30}, {"pos": [1, 1], "at": 20}]
    has(doc, "s07 cast[0] lil_bro path[0]", "at 0 is the start mark")
    has(doc, "s07 cast[0] lil_bro path[1]", "mark 'fridge_front' is not a mark of living_room")
    has(doc, "s07 cast[0] lil_bro path[2]", "must be later than the previous path point's 30")


def test_look_at_and_outfit(doc):
    entry = shot_by_id(doc, "s06")["cast"][0]
    entry["look_at"] = "big_bro"
    entry["outfit"] = "Pajamas"
    has(doc, "s06 cast[0] big_bro", "look_at names the character itself")
    has(doc, "s06 cast[0] big_bro", "outfit 'Pajamas' must be a lowercase id")
    entry["look_at"] = "dad"
    has(doc, "look_at 'dad' is not in this shot's cast")


def test_guest_ids(doc):
    cast = shot_by_id(doc, "s01")["cast"]
    cast += [{"role": "noob", "pose": "stand", "mark": "center"}, {"role": "noob", "pose": "stand", "mark": "table"}]
    has(doc, "s01 cast[2] noob", "appears twice in this shot; give each guest its own id")
    cast[1]["id"], cast[2]["id"] = "noob_a", "noob_b"
    shot_by_id(doc, "s01")["props"] = [{"id": "burger", "held_by": "noob_b"}]
    assert problems(doc) == []
    cast[1]["id"] = "mom"
    has(doc, "s01 cast[1]", "id 'mom' must not be a role name")
    cast[0]["id"] = "bro"
    has(doc, "s01 cast[0]", "id is only for guests")


def test_unknown_mark(doc):
    shot_by_id(doc, "s01")["cast"][0]["mark"] = "garage"
    has(doc, "s01 cast[0] lil_bro", "mark 'garage' is not a mark of kitchen")
    shot = shot_by_id(doc, "s01")
    shot["room"] = "bedroom"
    shot["cast"][0]["mark"] = "center"
    has(doc, "s01 cast[0] lil_bro", "mark 'center' is not a mark of bedroom (none yet)")


def test_light(doc):
    shot_by_id(doc, "s01")["light"] = "dusk"
    has(doc, "s01", "light 'dusk' is not one of day, night")


def test_offscreen_and_sfx(doc):
    shot = shot_by_id(doc, "s01")
    shot["sound"] = [
        {"kind": "interjection", "at": 0, "role": "mom", "offscreen": True},
        {"kind": "interjection", "at": 1, "role": "lil_bro", "offscreen": True},
        {"kind": "interjection", "at": 2, "role": "mom"},
        {"kind": "sfx", "at": 3, "offscreen": True},
        {"kind": "interjection", "at": 4, "role": "mom", "offscreen": False},
    ]
    found = [p for p in problems(doc) if "s01" in p]
    assert not any("sound[0]" in p for p in found), found
    has(doc, "sound[1]", "role 'lil_bro' is in this shot; drop offscreen")
    has(doc, "sound[2]", "set offscreen: true")
    has(doc, "sound[3]", "offscreen is only for an interjection")
    has(doc, "sound[4]", "offscreen is true or left out")


def test_wrong_types_are_problems_not_crashes(doc):
    shot = shot_by_id(doc, "s03")
    shot["props"] = [{"id": "burger", "held_by": ["lil_bro"]}]
    shot["sound"] = [{"kind": "interjection", "at": 0, "role": {"x": 1}}]
    shot["cast"][0]["role"] = ["lil_bro"]
    shot["subject"] = 3
    found = problems(doc)
    assert any("held_by ['lil_bro'] is not in this shot's cast" in p for p in found), found
    assert any("role {'x': 1} is not in this shot's cast" in p for p in found), found
    assert any("role ['lil_bro'] is not one of" in p for p in found), found


def test_fps_must_be_whole(doc):
    doc["fps"] = 30.0
    has(doc, "fps 30.0 must be a whole number, one of 30, 60")
    doc["fps"] = True
    has(doc, "fps True must be a whole number")


def test_cli_not_utf8(tmp_path, capsys):
    p = tmp_path / "episode.json"
    p.write_bytes(b"\xff\xfe{}")
    assert cli.main(["validate", str(p)]) == 2
    assert "not UTF-8" in capsys.readouterr().out


def test_shared_start_mark_warns(doc):
    shot_by_id(doc, "s23")["cast"][0]["mark"] = "tv_cabinet"
    f = ep.validate(doc)
    assert f.problems == []
    assert f.warnings == ["shots[22] s23: mom, big_bro start on the same mark 'tv_cabinet'"]


def test_impulse_checked_when_camera_is_wrong(doc):
    shot = shot_by_id(doc, "s05")
    shot["camera"] = "drone"
    shot["impulse"]["kind"] = "spin"
    has(doc, "s05 impulse", "kind 'spin'")


def test_clip_must_be_id_or_list(doc):
    entry = shot_by_id(doc, "s01")["cast"][0]
    for bad in ([], 7):
        entry["clip"] = bad
        has(doc, "s01 cast[0] lil_bro", f"clip {bad!r} must be a clip id or a non-empty list of {{clip, at}}")


def test_override_makes_subject_over_door_optional(doc):
    for sid in ("s01", "s06", "s04"):
        shot = shot_by_id(doc, sid)
        for k in ("subject", "over", "door"):
            shot.pop(k, None)
        shot["camera_override"] = {"pos": [0, -3, 1.6], "rot": [80, 0, 0], "lens": 35}
    assert problems(doc) == []


def test_grandma_scale_is_unset_default():
    assert ep.ROLE_SCALE["grandma"] == 1.0


KEEP_AWAY = Path(__file__).resolve().parent / "fixtures" / "lbf-keep-away.json"


@pytest.fixture
def long_doc():
    return json.loads(KEEP_AWAY.read_text(encoding="utf-8"))


@pytest.fixture
def pacing_tokens(monkeypatch):
    """The long Format's style with fixed pacing tokens (the pre-v06 ones the keep-away fixture was cut to), so
    these tests do not follow the live style.json."""
    live = ep.format_style
    tokens = {"length_s": [290, 310], "median_shot_s": [1.4, 2.6], "max_hold_s": 6}
    monkeypatch.setattr(ep, "format_style", lambda fmt: dict(live(fmt), pacing=tokens)
                        if fmt == "roblox-family-long" else live(fmt))


def test_keep_away_fixture_is_clean(long_doc, pacing_tokens):
    f = ep.validate(long_doc)
    assert f.problems == []
    assert f.warnings == []


EP01 = Path.home() / "Movies" / "content-factory" / "videos" / "rbx-ep01-last-burger" / "episode.json"


@pytest.mark.skipif(not EP01.is_file(), reason="episode 1 is not on this Mac")
def test_episode1_v06_is_clean_but_for_its_cabinet_swing_running_past_s16():
    f = ep.validate(ep.load(EP01))
    assert (f.problems, f.warnings) == ([], [
        "shots[15] s16 set_state[1] tv_cabinet_doors: its 10-frame swing from 40 ends at 50, past the shot's last "
        "frame 47; start it at 37 or earlier"])


def test_version1_rejects_every_version2_name(doc):
    shot = doc["shots"][0]
    doc["format"] = "roblox-family"
    shot["chapter"] = "one"
    shot["screens"] = []
    shot["inserts"] = [{"type": "chapter_card", "at": 0, "frames": 36, "text": "Keep Away \U0001F480"}]
    doc["shots"][1]["set"] = "family_home"
    doc["shots"][2]["props"][0]["vehicle"] = True
    has(doc, "unknown field 'format'")
    has(doc, "s01", "unknown field 'chapter'")
    has(doc, "s01", "unknown field 'screens'")
    has(doc, "s01 inserts[0]", "type 'chapter_card' is not one of phone_screen")
    has(doc, "s02", "set 'family_home' is not one of house")
    has(doc, "s03 props[0]", "unknown field 'vehicle'")


def test_format_sets_layout_and_title(long_doc):
    long_doc["layout"] = "letterbox"
    has(long_doc, "layout 'letterbox' must be 'full' for format roblox-family-long")
    has(long_doc, "the letterbox layout is vertical")
    long_doc["layout"] = "full"
    long_doc["title"] = "POV: GTA 6 drops \U0001F480"
    has(long_doc, "title is burned only in a Short")
    del long_doc["title"]
    long_doc["format"] = "roblox-family-tall"
    long_doc["aspect"] = "square"
    has(long_doc, "format 'roblox-family-tall' is not one of roblox-family, roblox-family-long")
    has(long_doc, "aspect 'square' is not one of vertical, landscape")


def test_short_full_layout_is_vertical_with_a_burned_title(doc):
    doc.update(schema=ep.SCHEMA_V2, format="roblox-family", aspect="vertical", layout="full")
    assert ep.validate(doc).problems == [] and ep.validate(doc).warnings == []
    del doc["title"]
    has(doc, "missing field 'title'")
    doc.update(title="POV: lil bro hides the burger \U0001F480", aspect="landscape")
    has(doc, "aspect 'landscape' must be 'vertical' for format roblox-family")


def test_short_format_in_version2_keeps_the_burned_title(doc):
    doc.update(schema=ep.SCHEMA_V2, format="roblox-family", aspect="vertical")
    assert ep.validate(doc).problems == [] and ep.validate(doc).warnings == []
    del doc["title"]
    has(doc, "missing field 'title'")


def test_chapters(long_doc):
    long_doc["chapters"].append({"id": "keep_away", "title": "", "card": "Keep Away From Big Bro Now \U0001F480"})
    has(long_doc, "chapters[1]", "id 'keep_away' is used by an earlier chapter")
    has(long_doc, "chapters[1]", "title must be a non-empty string")
    has(long_doc, "chapters[1]", "must be 4 words or fewer, then")
    long_doc["chapters"][1] = {"id": "traffic_stop", "title": "Traffic Stop", "card": "Traffic Stop"}
    has(long_doc, "chapters[1] traffic_stop", "card 'Traffic Stop' must be 4 words or fewer")
    has(long_doc, "chapter traffic_stop", "has no shots")


def test_every_shot_names_a_chapter_in_order(long_doc):
    long_doc["chapters"].append({"id": "traffic_stop", "title": "Traffic Stop", "card": "Traffic Stop \U0001F480"})
    shots = long_doc["shots"]
    del shots[0]["chapter"]
    shots[1]["chapter"] = "rebound"
    shots[2]["chapter"] = "traffic_stop"
    shots[4]["inserts"] = [{"type": "chapter_card", "at": 0, "frames": 36, "text": "Traffic Stop \U0001F480"}]
    has(long_doc, "s001", "missing field 'chapter'")
    has(long_doc, "s002", "chapter 'rebound' is not one of keep_away, traffic_stop")
    has(long_doc, "s004", "chapter 'keep_away' comes after chapter 'traffic_stop'")
    has(long_doc, "s003 inserts[0] chapter_card", "must be the card of chapter traffic_stop")
    has(long_doc, "s005 inserts[0] chapter_card", "must be the card of chapter keep_away")
    for shot in shots:
        shot["chapter"] = "keep_away"
    shots[-1]["chapter"] = "traffic_stop"
    shots[4]["inserts"][0]["text"] = "Keep Away \U0001F480"
    has(long_doc, "chapter keep_away", "shows 2 chapter_card inserts")
    has(long_doc, "chapter traffic_stop", "shows 0 chapter_card inserts")
    del long_doc["chapters"]
    has(long_doc, "s002", "chapter needs the episode's chapters")
    has(long_doc, "s003 inserts[0] chapter_card", "needs the episode's chapters")


def test_chapter_card_is_36_frames_of_its_chapter_card(long_doc):
    card = long_doc["shots"][2]["inserts"][0]
    card["frames"] = 30
    card["text"] = "Keep Away"
    has(long_doc, "s003 inserts[0] chapter_card", "frames 30 must be 36")
    has(long_doc, "s003 inserts[0] chapter_card", "card 'Keep Away' must be 4 words or fewer")
    del card["text"]
    has(long_doc, "s003 inserts[0] chapter_card", "missing field 'text'")


def test_family_home_names(long_doc):
    shot = long_doc["shots"][2]
    shot["cast"][0]["mark"] = "fridge_front"
    shot["camera"] = "doorway"
    shot["door"] = "living_door"
    shot["set_state"] = [{"object": "lounge_passage", "state": "closed", "at": 4},
                         {"object": "desk_chair", "state": "spin", "at": 5}]
    has(long_doc, "s003 cast[0] big_bro", "mark 'fridge_front' is not a mark of living (keepaway")
    has(long_doc, "s003", "door 'living_door' is not a door of living (lounge_passage, tv_room_opening)")
    has(long_doc, "s003 set_state[1]", "object 'desk_chair' is not an object of living (lounge_passage)")
    assert not any("set_state[0]" in p for p in problems(long_doc))
    shot["door"] = "tv_room_opening"
    shot["set_state"] = [{"object": "tv_room_opening", "state": "open", "at": 0}]
    assert not any("door" in p and "s003:" in p for p in problems(long_doc))
    has(long_doc, "s003 set_state[0]", "object 'tv_room_opening' is not an object of living")


def test_family_home_objects_have_their_states():
    assert ep.SET_OBJECTS["family_home"]["big"]["desk_chair"] == ("rest", "spin")
    assert ep.SET_OBJECTS["family_home"]["big"]["hoop_net"] == ("still", "swish")
    assert ep.SET_OBJECTS["family_home"]["dad"]["lp"] == ("stopped", "spinning")
    assert set(ep.SET_DOORS["family_home"]["hall"]) == {"lounge_passage", "lil_door", "big_door", "mom_door",
                                                          "dad_door", "kitchen_door", "bath_door"}
    for door, rooms in ep.FAMILY_HOME_DOORS.items():
        for room in rooms:
            assert (door in ep.FAMILY_HOME_OBJECTS[room]) == (door not in ep.FAMILY_HOME_OPENINGS), (door, room)
    assert ep.SET_MARKS["house"] is ep.ROOM_MARKS and ep.SET_OBJECTS["house"] is ep.ROOM_OBJECTS


def test_screens(long_doc):
    shot = long_doc["shots"][2]
    shot["screens"] = [{"surface": "tv", "image": "screens/start.png", "at": 0},
                       {"surface": "tv", "image": "../off.png", "at": 0},
                       {"surface": "canvas", "image": "paint1.png", "at": 3},
                       {"surface": "tv", "at": 99}]
    has(long_doc, "s003 screens[1]", "image '../off.png' must be a path inside the episode folder")
    has(long_doc, "s003 screens tv[1]", "at 0 must be later than the previous screen change's 0")
    has(long_doc, "s003 screens[2]", "surface 'canvas' is not a screen of living or of a prop in this shot (tv)")
    has(long_doc, "s003 screens[3]", "missing field 'image'")
    has(long_doc, "s003 screens tv[2]", "at 99 is outside the shot's 86 frames")


def test_prop_path_and_vehicle(long_doc):
    shot = long_doc["shots"][3]
    shot["props"] = [
        {"id": "rc_truck", "vehicle": True, "pos": [1.0, 1.4],
         "path": [{"mark": "keepaway", "at": 20}, {"pos": [0.2, -0.3], "at": 40}]},
        {"id": "ball", "vehicle": "yes", "held_by": "big_bro", "path": [{"mark": "hoop", "at": 0}]},
    ]
    found = problems(long_doc)
    assert not any("props[0]" in p for p in found), found
    has(long_doc, "s004 props[1]", "vehicle is true or left out")
    has(long_doc, "s004 props[1]", "path starts from a single mark or pos")
    has(long_doc, "s004 props[1] path[0]", "mark 'hoop' is not a mark of living")
    has(long_doc, "s004 props[1] path[0]", "at 0 is the start mark")


def test_long_pacing_comes_from_the_format_style(long_doc):
    assert ep.pacing("roblox-family-long") == {"length_s": (230, 280), "median_shot_s": (1.1, 1.5), "max_hold_s": 3,
                                               "opening_camera": "face_xcu"}
    assert ep.pacing(None) == {"length_s": ep.LENGTH_S, "median_shot_s": ep.MEDIAN_SHOT_S, "max_hold_s": None,
                               "opening_camera": "face_xcu"}
    del long_doc["part"]
    f = ep.validate(long_doc)
    assert f.problems == []
    assert f.warnings == ["length 12.20 s is outside 230-280 s", "median shot 1.70 s is outside 1.1-1.5 s",
                          "shots[5] s006: holds 3.13 s, over 3 s; give hold its reason"]


def five_minutes(long_doc):
    """A 16:9 long episode of 143 shots, 299 s, median 52 f, closing on a marked 11 s hold."""
    base = long_doc["shots"]
    shots = []
    for k in range(142):
        shot = copy.deepcopy(base[k % len(base)])
        shot["id"] = f"s{k + 1:03d}"
        if k != 2:
            shot.pop("inserts", None)
        shots.append(shot)
    closing = copy.deepcopy(base[2])
    closing.update(id="c01", frames=330, hold="the YouTube end screen needs 5-20 s of stable space")
    del closing["inserts"]
    shots.append(closing)
    del long_doc["part"]
    long_doc["shots"] = shots
    return long_doc


def test_five_minute_landscape_episode_raises_no_vertical_warnings(long_doc, pacing_tokens):
    doc = five_minutes(long_doc)
    total = sum(s["frames"] for s in doc["shots"])
    assert 290 * 30 <= total <= 310 * 30
    f = ep.validate(doc)
    assert (f.problems, f.warnings) == ([], [])
    del doc["shots"][-1]["hold"]
    assert ep.validate(doc).warnings == ["shots[142] c01: holds 11.00 s, over 6 s; give hold its reason"]


def test_cli_on_the_keep_away_fixture(tmp_path, capsys, monkeypatch, pacing_tokens):
    monkeypatch.setenv("CF_LOCAL_ROOT", str(tmp_path / "no-series"))
    assert cli.main(["validate", str(KEEP_AWAY)]) == 0
    out = capsys.readouterr().out
    assert "WARN faces manifest" in out and "0 problems, 2 warnings" in out


def test_schema_registry_covers_every_version():
    from cf.rbx import SCHEMAS

    assert (SCHEMAS["episode"], SCHEMAS["episode_v2"], SCHEMAS["episode_v1"]) == (
        "cf-rbx-episode/3", "cf-rbx-episode/2", "cf-rbx-episode/1")
    assert ep.SCHEMA_VERSIONS == ("cf-rbx-episode/1", "cf-rbx-episode/2", "cf-rbx-episode/3")


def test_a_prop_rides_on_another_prop(long_doc):
    shot = long_doc["shots"][3]
    shot["props"] = [
        {"id": "rc_truck", "vehicle": True, "pos": [1.0, 1.4], "path": [{"mark": "keepaway", "at": 30}]},
        {"id": "controller", "states": [{"at": 0, "held_by": "big_bro"}, {"at": 20, "on": "rc_truck"}]},
        {"id": "transmitter", "on": "transmitter"},
        {"id": "cup", "on": "sofa"},
        {"id": "plate", "on": "rc_truck", "hand": "left"},
    ]
    found = problems(long_doc)
    assert not any("props[0]" in p or "props[1]" in p for p in found), found
    has(long_doc, "s004 props[2]", "on 'transmitter' names the prop itself")
    has(long_doc, "s004 props[3]",
        "on 'sofa' is not a prop in this shot (rc_truck, controller, transmitter, cup, plate)")
    has(long_doc, "s004 props[4]", "hand is only for held_by")


def test_props_carry_each_other_without_a_loop(long_doc):
    shot = long_doc["shots"][3]
    shot["props"] = [{"id": "tray", "on": "plate"}, {"id": "plate", "states": [{"at": 0, "on": "tray"}]}]
    has(long_doc, "s004 props[0] tray", "rides in a loop: tray, plate")


def test_prop_facing(long_doc):
    shot = long_doc["shots"][3]
    shot["props"] = [
        {"id": "rc_truck", "vehicle": True, "mark": "lounge_passage", "facing": 270},
        {"id": "ps5", "pos": [0, 0], "facing": 360},
        {"id": "controller", "held_by": "big_bro", "facing": 90},
        {"id": "phone", "states": [{"at": 0, "mark": "rug"}], "facing": 0},
    ]
    found = problems(long_doc)
    assert not any("props[0]" in p or "props[3]" in p for p in found), found
    has(long_doc, "s004 props[1]", "facing 360 must be degrees in [0, 360)")
    has(long_doc, "s004 props[2]", "facing is for a prop on the floor or furniture, not one held or carried")


def test_family_home_slots(long_doc):
    assert ep.FAMILY_HOME_SLOTS == {
        "living": ("tv_cabinet_top",),
        "lil": ("desk_top",),
        "hall": ("shoe_bench_top",),
        "kitchen": ("place_big", "place_lil", "place_mom", "place_dad", "table_center", "sink_counter",
                    "counter_top"),
        "mom": ("drawing_table_top",),
        "big": ("desk_top", "hoop_rim"),
        "dad": ("listening_desk_top", "lp"),
    }
    assert ep.SET_SLOTS["family_home"] is ep.FAMILY_HOME_SLOTS
    shot = long_doc["shots"][2]
    shot["props"][1] = {"id": "ps5", "slot": "tv_cabinet_top"}
    assert problems(long_doc) == []
    shot["props"][1] = {"id": "ps5", "slot": "desk_top"}
    has(long_doc, "s003 props[1]", "slot 'desk_top' is not a slot of living (tv_cabinet_top)")


def test_a_chapter_of_the_wrong_type_is_a_problem_not_a_crash(long_doc):
    long_doc["shots"][1]["chapter"] = ["keep_away"]
    long_doc["shots"][2]["chapter"] = {"id": "keep_away"}
    has(long_doc, "s002", "chapter ['keep_away'] is not one of keep_away")
    has(long_doc, "s003", "chapter {'id': 'keep_away'} is not one of keep_away")


def test_a_prop_worn_on_a_body_spot(long_doc):
    shot = long_doc["shots"][3]
    shot["props"] = [
        {"id": "transmitter", "states": [{"at": 0, "held_by": "big_bro"},
                                         {"at": 20, "worn_by": "big_bro", "spot": "back_pocket"}]},
        {"id": "phone", "worn_by": "lil_bro", "spot": "belt"},
        {"id": "brush", "worn_by": "mom", "spot": "back_pocket"},
        {"id": "cup", "worn_by": "lil_bro", "spot": "hat"},
        {"id": "plate", "worn_by": "lil_bro"},
        {"id": "key", "mark": "rug", "spot": "belt"},
        {"id": "case", "worn_by": "lil_bro", "spot": "belt", "facing": 90},
    ]
    found = problems(long_doc)
    assert not any("props[0]" in p or "props[1]" in p for p in found), found
    has(long_doc, "s004 props[2]", "worn_by 'mom' is not in this shot's cast")
    has(long_doc, "s004 props[3]", "spot 'hat' is not one of back_pocket, front_pocket, belt")
    has(long_doc, "s004 props[4]", "worn_by needs spot")
    has(long_doc, "s004 props[5]", "spot is only for worn_by")
    has(long_doc, "s004 props[6]", "facing is for a prop on the floor or furniture")
    assert ep.BODY_SPOTS == ("back_pocket", "front_pocket", "belt")


def test_chapter_card_constants_are_the_long_format_tokens():
    card = ep.format_style("roblox-family-long")["chapter_card"]
    assert (card["frames"], card["max_words"], tuple(card["emoji"])) == (
        ep.CHAPTER_CARD_FRAMES, ep.CARD_MAX_WORDS, ep.TITLE_EMOJI)


def test_hold_and_day_night_warnings_name_a_shot_without_id(long_doc, pacing_tokens):
    del long_doc["part"]
    shot = long_doc["shots"][5]
    shot["frames"] = 200
    del shot["id"]
    f = ep.validate(long_doc)
    assert any(p.startswith("shots[5]: missing field 'id'") for p in f.problems), f.problems
    assert "shots[5]: holds 6.67 s, over 6 s; give hold its reason" in f.warnings


def test_day_night_names_shots_without_ids(doc):
    first, second = doc["shots"][0], doc["shots"][1]
    first["inserts"] = [{"type": "day_night", "at": first["frames"] - 12, "frames": 24}]
    del first["id"], second["id"]
    has(doc, "shots[0] inserts[0] day_night", "next shot shots[1] must have the other light")


def test_the_format_sets_the_aspect(long_doc):
    long_doc["aspect"] = "vertical"
    has(long_doc, "aspect 'vertical' must be 'landscape' for format roblox-family-long")


def test_chapters_belong_to_the_long_format(doc):
    doc.update(schema=ep.SCHEMA_V2, format="roblox-family", aspect="vertical",
               chapters=[{"id": "one", "title": "One", "card": "One \U0001F480"}])
    for shot in doc["shots"]:
        shot["chapter"] = "one"
    doc["shots"][1]["inserts"] = [{"type": "chapter_card", "at": 0, "frames": 36, "text": "One \U0001F480"}]
    has(doc, "chapters are only for format roblox-family-long")
    has(doc, "s02 inserts[0] chapter_card", "only for format roblox-family-long")


def test_a_chapter_card_on_frame_0_warns(long_doc, pacing_tokens):
    card = long_doc["shots"][2].pop("inserts")
    long_doc["shots"][0]["inserts"] = card
    f = ep.validate(long_doc)
    assert f.problems == []
    assert f.warnings == ["shots[0] s001 inserts[0] chapter_card: frame 0 stays clean; start the card later"]


def test_screen_image_falls_back_to_the_manifest_default(long_doc):
    shot = long_doc["shots"][2]
    room = {"screens": {"tv": {"default": "screens/tv-off.png"}}}
    shot["screens"] = [{"surface": "tv", "image": "screens/start.png", "at": 10}]
    video, sets = Path("/v/lbf"), Path("/s/family_home")
    assert ep.screen_image(shot, "tv", 0, room, episode_dir=video, manifest_dir=sets) == sets / "screens/tv-off.png"
    assert ep.screen_image(shot, "tv", 10, room, episode_dir=video, manifest_dir=sets) == video / "screens/start.png"
    assert ep.screen_image(shot, "tv", 85, room, episode_dir=video, manifest_dir=sets) == video / "screens/start.png"
    assert ep.screen_image({"screens": []}, "tv", 5, {}, episode_dir=video, manifest_dir=sets) is None


def test_a_vehicle_path_point_may_reverse(long_doc):
    shot = long_doc["shots"][3]
    shot["props"] = [
        {"id": "rc_truck", "vehicle": True, "pos": [1.0, 1.4],
         "path": [{"mark": "keepaway", "at": 20}, {"pos": [1.0, 1.4], "at": 40, "reverse": True}]},
        {"id": "ps5", "pos": [0, 0], "path": [{"pos": [1, 0], "at": 20, "reverse": True}]},
        {"id": "plate", "vehicle": True, "pos": [0, 0], "path": [{"pos": [1, 0], "at": 20, "reverse": "yes"}]},
    ]
    found = problems(long_doc)
    assert not any("props[0]" in p for p in found), found
    has(long_doc, "s004 props[1] path[0]", "reverse is only for a vehicle")
    has(long_doc, "s004 props[2] path[0]", "reverse must be true or left out")
    shot["props"] = []
    shot["cast"][0]["path"] = [{"mark": "keepaway", "at": 20, "reverse": True}]
    has(long_doc, "s004 cast[0]", "path[0]", "unknown field 'reverse'")


def test_two_hands_hold_one_prop(long_doc):
    shot = long_doc["shots"][3]
    shot["props"] = [
        {"id": "dualsense", "held_by": "big_bro", "hand": "both"},
        {"id": "ps5", "held_by": "lil_bro", "hand": "right", "with": {"held_by": "big_bro", "hand": "left"}},
        {"id": "plate", "states": [{"at": 0, "held_by": "lil_bro", "hand": "both"},
                                   {"at": 9, "held_by": "lil_bro", "with": {"held_by": "big_bro"}}]},
        {"id": "cup", "held_by": "big_bro", "hand": "both", "with": {"held_by": "lil_bro", "hand": "left"}},
        {"id": "sponge", "mark": "rug", "with": {"held_by": "lil_bro", "hand": "left"}},
        {"id": "tray", "held_by": "big_bro", "hand": "left", "with": {"held_by": "big_bro", "hand": "left"}},
        {"id": "towel", "held_by": "big_bro", "with": {"held_by": "mom", "hand": "both"}},
    ]
    found = problems(long_doc)
    assert not any(f"props[{k}]" in p for k in (0, 1) for p in found), found
    has(long_doc, "s004 props[2] states[1] with", "hand")
    has(long_doc, "s004 props[3]", "with names the second hand, so hand is right or left")
    has(long_doc, "s004 props[4]", "with is only for held_by")
    has(long_doc, "s004 props[5]", "with names the same hand twice")
    has(long_doc, "s004 props[6] with", "held_by 'mom' is not in this shot's cast")


def test_a_carried_prop_may_turn_on_its_carrier(long_doc):
    shot = long_doc["shots"][3]
    shot["props"] = [
        {"id": "paint_tray", "mark": "rug"},
        {"id": "dualsense", "states": [{"at": 0, "held_by": "big_bro"},
                                       {"at": 20, "on": "paint_tray", "rotation_deg": [180, 0, 0]}]},
        {"id": "plate", "on": "paint_tray", "rotation_deg": [0, 0]},
        {"id": "cup", "mark": "rug", "rotation_deg": [0, 0, 90]},
    ]
    found = problems(long_doc)
    assert not any(f"props[{k}]" in p for k in (0, 1) for p in found), found
    has(long_doc, "s004 props[2]", "rotation_deg must be [x, y, z] degrees")
    has(long_doc, "s004 props[3]", "rotation_deg is only for on")


def test_cables_join_two_listed_props_with_a_length_and_an_optional_pop(long_doc):
    shot = long_doc["shots"][2]
    shot["cables"] = [{"prop": "controller", "port_prop": "ps5", "length_m": 1.5, "pop_frame": 40}]
    assert problems(long_doc) == []
    shot["cables"] = [
        {"prop": "controller", "port_prop": "tv", "length_m": 1.5},
        {"prop": "controller", "port_prop": "controller", "length_m": 1.5},
        {"prop": "controller", "port_prop": "ps5", "length_m": 0},
        {"prop": "controller", "port_prop": "ps5", "length_m": 1.5, "pop_frame": 86},
        {"prop": "controller", "port_prop": "ps5", "length_m": 1.5, "plug": True},
    ]
    has(long_doc, "s003 cables[0]", "port_prop 'tv' is not a prop of this shot")
    has(long_doc, "s003 cables[1]", "joins the controller to itself")
    has(long_doc, "s003 cables[2]", "length_m 0 must be metres > 0")
    has(long_doc, "s003 cables[3]", "pop_frame 86 is outside the shot's 86 frames")
    has(long_doc, "s003 cables[4]", "unknown field 'plug'")


def test_cables_are_schema_2_only(doc):
    doc["shots"][0]["cables"] = []
    has(doc, "unknown field 'cables'")


def test_a_spinning_state_may_ease_out(long_doc):
    shot = long_doc["shots"][3]
    shot["room"] = "big"
    shot["cast"] = []
    shot["set_state"] = [{"object": "desk_chair", "state": "spin", "at": 0, "ease_out_s": 0.8},
                         {"object": "big_door", "state": "open", "at": 4, "ease_out_s": 1},
                         {"object": "hoop_net", "state": "swish", "at": 4, "ease_out_s": -1}]
    found = problems(long_doc)
    assert not any("set_state[0]" in p for p in found), found
    has(long_doc, "s004 set_state[1] big_door", "ease_out_s is only for a spinning state")
    has(long_doc, "s004 set_state[2] hoop_net", "ease_out_s -1 must be seconds >= 0")


POV_1 = "POV: lil bro knows Mom is watching \U0001F480"
POV_2 = "When the WiFi dies for 5 minutes \U0001F62D"


def compilation(long_doc):
    """The keep-away cut as a two-gag compilation, each gag opening on its POV card at its first frame."""
    shots = long_doc["shots"]
    del shots[2]["inserts"]
    long_doc["structure"] = "compilation"
    long_doc["chapters"] = [{"id": "g01", "pov": POV_1}, {"id": "g02", "pov": POV_2}]
    shots[0].update(camera="wide", frames=96, inserts=[{"type": "pov_card", "at": 0, "frames": 60, "text": POV_1}])
    shots[3].update(frames=130, inserts=[{"type": "pov_card", "at": 0, "frames": 54, "text": POV_2}])
    for k, shot in enumerate(shots):
        shot["chapter"] = "g01" if k < 3 else "g02"
    for shot in (shots[0], shots[3]):
        for entry in shot["cast"]:
            entry.pop("pose", None)
            entry.update(clip="idle", faces=entry["faces"][:1])
    return long_doc


def test_a_compilation_opens_each_gag_on_its_pov_card_from_frame_0(long_doc, pacing_tokens):
    f = ep.validate(compilation(long_doc))
    assert (f.problems, f.warnings) == ([], ["median shot 3.00 s is outside 1.4-2.6 s"])


def test_a_pov_line_is_8_words_or_fewer_after_pov_then_the_emoji(long_doc):
    doc = compilation(long_doc)
    doc["chapters"][0]["pov"] = "POV: big bro locks you out of the living room \U0001F480"
    has(doc, "chapters[0] g01", "pov 'POV: big bro locks you out of the living room \U0001F480' must be 8 words or fewer")
    doc["chapters"][0]["pov"] = "POV: you have to turn off the last light \U0001F62D"
    doc["shots"][0]["inserts"][0]["text"] = doc["chapters"][0]["pov"]
    assert problems(doc) == []
    doc["chapters"][0]["pov"] = "POV: the last light"
    has(doc, "chapters[0] g01", "must be 8 words or fewer")
    doc["chapters"][0] = {"id": "g01", "title": "Mom Is Watching", "card": "Mom \U0001F480"}
    has(doc, "chapters[0]", "missing field 'pov'")
    has(doc, "chapters[0]", "unknown field 'card'")


def test_each_gag_opens_on_one_pov_card_of_its_pov(long_doc):
    doc = compilation(long_doc)
    shots = doc["shots"]
    card = shots[3]["inserts"].pop()
    shots[4]["inserts"] = [card]
    has(doc, "shots[4] s005 inserts[0] pov_card", "frame 0 of the chapter's first shot")
    shots[4].pop("inserts")
    shots[3]["inserts"] = [dict(card, at=4)]
    has(doc, "shots[3] s004 inserts[0] pov_card", "frame 0 of the chapter's first shot")
    shots[3]["inserts"] = [dict(card, frames=80, text=POV_1)]
    has(doc, "s004 inserts[0] pov_card", "frames 80 must be 30-75")
    has(doc, "s004 inserts[0] pov_card", f"must be the pov of chapter g02, {POV_2!r}")
    shots[3]["inserts"] = []
    has(doc, "chapter g02", "shows 0 pov_card inserts")
    shots[3].update(frames=60, inserts=[dict(card, frames=60)])
    has(doc, "s004 inserts[0] pov_card", "covers the whole shot")


def test_a_compilation_takes_pov_cards_not_chapter_cards(long_doc):
    doc = compilation(long_doc)
    doc["shots"][1]["inserts"] = [{"type": "chapter_card", "at": 0, "frames": 36, "text": "Keep Away \U0001F480"}]
    has(doc, "s002 inserts[0] chapter_card", "a compilation opens each chapter on a pov_card")
    del doc["chapters"]
    has(doc, "a compilation needs chapters")
    doc = json.loads(KEEP_AWAY.read_text(encoding="utf-8"))
    doc["shots"][0]["inserts"] = [{"type": "pov_card", "at": 0, "frames": 30, "text": POV_1}]
    has(doc, "s001 inserts[0] pov_card", "only for a compilation")
    doc["structure"] = "anthology"
    has(doc, "structure 'anthology' is not one of chain, compilation")


def test_pov_card_constants_are_the_long_format_tokens():
    card = ep.format_style("roblox-family-long")["pov_card"]
    assert (tuple(card["frames"]), card["max_words"], tuple(card["emoji"])) == (
        ep.POV_CARD_FRAMES, ep.POV_MAX_WORDS, ep.TITLE_EMOJI)


def test_dark_is_a_version_2_light(long_doc, doc):
    long_doc["shots"][0]["light"] = "dark"
    assert problems(long_doc) == []
    doc["shots"][0]["light"] = "dark"
    has(doc, "s01", "light 'dark' is not one of day, night")


def test_the_bath_door_is_a_hall_door_with_its_mark(long_doc):
    shot = long_doc["shots"][2]
    shot.update(room="hall", camera="doorway", door="bath_door",
                set_state=[{"object": "bath_door", "state": "closed", "at": 0},
                           {"object": "bath_door", "state": "open", "at": 40}])
    shot["cast"] = [dict(shot["cast"][0], mark="bath_door", facing=0)]
    shot.pop("props", None)
    shot.pop("screens", None)
    assert problems(long_doc) == []
    assert ep.SET_DOORS["family_home"]["hall"][-1] == "bath_door"
    assert ep.FAMILY_HOME_OBJECTS["hall"]["bath_door"] == ("closed", "open")
    assert all(states == ("open", "closed") for room in ep.FAMILY_HOME_OBJECTS.values()
               for door, states in room.items() if door in ep.FAMILY_HOME_DOORS and door != "bath_door")


def test_a_prop_sits_on_the_shoe_bench(long_doc):
    shot = long_doc["shots"][2]
    shot.update(room="hall", camera="wide", props=[{"id": "router", "slot": "shoe_bench_top"}])
    shot["cast"] = [dict(shot["cast"][0], mark="bath_door")]
    shot.pop("screens", None)
    assert problems(long_doc) == []


def test_lil_stands_at_the_light_switches(long_doc):
    living = long_doc["shots"][2]
    living.pop("props", None)
    living["cast"] = [dict(living["cast"][0], role="lil_bro", mark="living_switch")]
    lil = long_doc["shots"][3]
    lil.update(room="lil", camera="wide")
    lil["cast"] = [dict(lil["cast"][0], role="lil_bro", mark="lil_switch")]
    lil.pop("props", None)
    lil.pop("screens", None)
    assert problems(long_doc) == []


def warnings(d):
    return ep.validate(d).warnings


def test_the_action_starts_under_a_pov_card_but_no_other_insert_does(long_doc):
    doc = compilation(long_doc)
    first = doc["shots"][0]
    first.pop("props", None)
    first.pop("screens", None)
    first["inserts"][0]["frames"] = 40
    first["cast"][0]["clip"] = "run"
    first["cast"][0]["faces"] = [{"key": "neutral", "at": 0}, {"key": "shocked", "at": 6}]
    first["impulses"] = [{"kind": "punch_in", "at": 4}]
    first["set_state"] = [{"object": "lounge_passage", "state": "closed", "at": 0},
                          {"object": "lounge_passage", "state": "open", "at": 12}]
    assert problems(doc) == []
    assert not any("pov_card" in w for w in warnings(doc)), warnings(doc)
    first["inserts"].append({"type": "time_card", "at": 10, "frames": 20, "text": "later"})
    found = [w for w in warnings(doc) if "pov_card" in w]
    assert found == ["shots[0] s001: inserts[1] at 10 under the pov_card (frames 0-39); start it at frame 40 or later"]
    first["inserts"][1]["at"] = 40
    assert not any("pov_card" in w for w in warnings(doc))


def test_a_pov_card_runs_30_to_75_frames(long_doc):
    doc = compilation(long_doc)
    card = doc["shots"][0]["inserts"][0]
    for frames in (30, 75):
        card["frames"] = frames
        assert problems(doc) == []
    card["frames"] = 29
    has(doc, "s001 inserts[0] pov_card", "frames 29 must be 30-75")


def test_a_shot_takes_up_to_3_impulses_8_frames_apart(long_doc):
    shot = long_doc["shots"][1]
    shot["impulses"] = [{"kind": "punch_in", "at": 2}, {"kind": "whip", "at": 10}, {"kind": "push", "at": 18}]
    assert problems(long_doc) == []
    shot["impulses"][2]["at"] = 17
    has(long_doc, "s002 impulses[2]", "at 17 must come 8 frames or more after the previous impulse's 10")
    shot["impulses"] = [{"kind": "shake", "at": k * 8} for k in range(4)]
    has(long_doc, "s002", "impulses holds 4; give at most 3")
    shot["impulses"] = [{"kind": "spin", "at": 0}]
    has(long_doc, "s002 impulses[0]", "kind 'spin' is not one of shake, snap_zoom, punch_in, whip, push")
    shot["impulses"] = [{"kind": "shake", "at": 0}]
    shot["impulse"] = {"kind": "shake", "at": 20}
    has(long_doc, "s002", "give impulse or impulses, not both")


def test_impulses_are_8_frames_apart_at_30_fps_and_16_at_60(long_doc):
    long_doc["fps"] = 60
    shot = long_doc["shots"][1]
    shot["impulses"] = [{"kind": "shake", "at": 0}, {"kind": "shake", "at": 12}]
    has(long_doc, "s002 impulses[1]", "at 12 must come 16 frames or more after")


def test_a_shot_moves_its_camera_by_drift_push_or_none(long_doc):
    shot = long_doc["shots"][1]
    for move in ("drift", "push", "none"):
        shot["camera_move"] = move
        assert problems(long_doc) == []
    shot["camera_move"] = "orbit"
    has(long_doc, "s002", "camera_move 'orbit' is not one of drift, push, none")


def test_a_medium_frames_its_subject_and_a_two_shot_its_subject_with_a_partner(long_doc):
    shot = long_doc["shots"][4]
    handles = [entry.get("id", entry["role"]) for entry in shot["cast"]]
    shot.pop("subject", None)
    shot["camera"] = "medium"
    has(long_doc, "s005", "camera medium needs a subject")
    shot["subject"] = handles[0]
    assert problems(long_doc) == []
    shot["camera"] = "two_shot"
    has(long_doc, "s005", "camera two_shot needs partner (the second cast member it frames)")
    shot["partner"] = handles[1]
    assert problems(long_doc) == []
    shot["partner"] = handles[0]
    has(long_doc, "s005", "partner and subject must be different cast members")
    shot["partner"] = "grandma"
    has(long_doc, "s005", "partner 'grandma' is not in this shot's cast")
    shot.update(camera="wide", partner=handles[1])
    has(long_doc, "s005", "partner is only for camera two_shot")


def test_a_wide_or_two_shot_frames_only_the_cast_members_it_lists(long_doc):
    wide, close = long_doc["shots"][2], long_doc["shots"][4]
    handles = [entry.get("id", entry["role"]) for entry in wide["cast"]]
    wide["frame"] = handles[:1]
    assert problems(long_doc) == []
    close.update(camera="two_shot", subject=handles[0], partner=handles[1], frame=handles)
    assert problems(long_doc) == []
    wide["frame"] = []
    has(long_doc, "s003", "frame must be a non-empty list")
    wide["frame"] = "big_bro"
    has(long_doc, "s003", "frame must be a non-empty list")
    wide["frame"] = [handles[0], "grandma"]
    has(long_doc, "s003", "frame 'grandma' is not in this shot's cast")
    wide["frame"] = [handles[0], handles[0]]
    has(long_doc, "s003", f"frame names {handles[0]!r} twice")
    close["camera"] = "face_xcu"
    close.pop("partner")
    has(long_doc, "s005", "frame is only for camera wide or two_shot")


def test_a_frame_that_would_do_nothing_is_a_problem(long_doc):
    wide, close = long_doc["shots"][2], long_doc["shots"][4]
    handles = [entry.get("id", entry["role"]) for entry in wide["cast"]]
    wide.update(frame=handles[:1], subject=handles[0])
    has(long_doc, "s003", "frame needs a wide without a subject")
    wide.pop("subject")
    wide["camera_override"] = {"pos": [0, 0, 1.5], "rot": [90, 0, 0], "lens": 24}
    has(long_doc, "s003", "frame does nothing with camera_override")
    close.update(camera="two_shot", subject=handles[0], partner=handles[1], frame=handles,
                 camera_override={"pos": [0, 0, 1.5], "rot": [90, 0, 0], "lens": 24})
    has(long_doc, "s005", "frame does nothing with camera_override")


def _library(**clips):
    from cf.rbx.actions import ActionLibrary, ActionSpec

    def spec(clip_id, length, loop, tags=()):
        return ActionSpec(id=clip_id, kind="clip" if length else "pose", action=clip_id, source_file="",
                          source_action=None, licence="", frame_range=(0, length), loop=loop, markers=(), tags=tags,
                          preview="")

    fixture = {"idle": (60, True), "run": (20, True), "jump": (20, False), "faceplant": (30, False),
               "hold_overhead": (0, False)}
    entries = {k: spec(k, *v) for k, v in {**fixture, **clips}.items()}
    return ActionLibrary(Path("library.json"), entries)


def _still_shot(long_doc, clip):
    shot = long_doc["shots"][1]
    shot["cast"] = [dict(shot["cast"][0], clip=clip)]
    return long_doc, f"{_where_of(shot)} cast[0] big_bro"


def _where_of(shot):
    return f"shots[1] {shot['id']}"


def motion_warnings(doc, library):
    return [w for w in ep.validate(doc, library=library).warnings
            if w.startswith("shots[1] ") and ("freezes" in w or "no cast member moves" in w)]


def test_a_held_one_shot_that_freezes_over_12_frames_warns(long_doc):
    library = _library(wave=(20, False))
    doc, who = _still_shot(long_doc, [{"clip": "wave", "at": 0, "hold": True}, {"clip": "idle", "at": 33}])
    assert problems(doc) == []
    assert f"{who}: clip[0] 'wave' freezes on its last frame for 13 frames (20-32)" in motion_warnings(doc, library)
    doc["shots"][1]["cast"][0]["clip"][1]["at"] = 32
    assert not any("freezes" in w for w in motion_warnings(doc, library))
    doc["shots"][1]["cast"][0]["clip"] = "wave"
    doc["shots"][1]["cast"][0]["hold"] = True
    assert f"{who}: clip 'wave' freezes on its last frame for 30 frames (20-49)" in motion_warnings(doc, library)
    del doc["shots"][1]["cast"][0]["hold"]
    assert not any("freezes" in w for w in motion_warnings(doc, library))


def test_hold_is_true_or_left_out(long_doc):
    doc, _ = _still_shot(long_doc, [{"clip": "wave", "at": 0, "hold": "yes"}])
    has(doc, "s002 cast[0] big_bro clip[0]", "hold must be true or left out")


def test_a_shot_where_no_cast_member_moves_over_15_frames_warns(long_doc):
    library = _library(wave=(20, False), dance=(30, True))
    doc, _ = _still_shot(long_doc, "idle")
    where = _where_of(doc["shots"][1])
    assert motion_warnings(doc, library) == [f"{where}: no cast member moves for 50 frames (0-49)"]
    doc["shots"][1]["cast"][0]["clip"] = "wave"
    assert motion_warnings(doc, library) == [f"{where}: no cast member moves for 24 frames (26-49)"]
    doc["shots"][1]["cast"][0]["clip"] = [{"clip": "wave", "at": 0}, {"clip": "dance", "at": 34}]
    assert motion_warnings(doc, library) == []
    doc["shots"][1]["cast"][0]["clip"] = "idle"
    doc["shots"][1]["cast"][0]["path"] = [{"pos": [0.5, 0.5], "at": 35}]
    assert motion_warnings(doc, library) == []
    assert ep.validate(doc).warnings == ep.validate(doc, library=None).warnings


def test_a_cast_member_may_switch_its_idle_layer_off(long_doc):
    entry = long_doc["shots"][1]["cast"][0]
    for value in (False, True):
        entry["idle"] = value
        assert problems(long_doc) == []
    entry["idle"] = "off"
    has(long_doc, "s002 cast[0] big_bro", "idle must be true or false")


def test_a_reaction_with_a_strong_face_and_a_punch_in_counts_as_motion(long_doc):
    library = _library()
    doc, _ = _still_shot(long_doc, "idle")
    shot = doc["shots"][1]
    shot["frames"] = 22
    shot.pop("sound", None)
    shot["cast"][0]["faces"] = [{"key": "neutral", "at": 0}, {"key": "shocked", "at": 2}]
    shot["impulses"] = [{"kind": "punch_in", "at": 2}]
    assert problems(doc) == []
    assert motion_warnings(doc, library) == []
    del shot["impulses"]
    shot["frames"] = 30
    assert motion_warnings(doc, library) == [f"{_where_of(shot)}: no cast member moves for 19 frames (11-29)"]


def test_a_push_counts_as_motion_but_a_drift_does_not(long_doc):
    library = _library()
    doc, _ = _still_shot(long_doc, "idle")
    shot = doc["shots"][1]
    shot["camera_move"] = "push"
    assert motion_warnings(doc, library) == []
    shot["camera"] = "wide"
    shot.pop("subject", None)
    shot["camera_move"] = "drift"
    assert motion_warnings(doc, library) == [f"{_where_of(shot)}: no cast member moves for 50 frames (0-49)"]


def test_a_shot_without_cast_warns_only_when_nothing_happens_in_it(long_doc):
    library = _library()
    shot = long_doc["shots"][1]
    shot.update(camera="wide", cast=[])
    shot.pop("subject", None)
    shot.pop("sound", None)
    shot.pop("props", None)
    assert problems(long_doc) == []
    assert motion_warnings(long_doc, library) == [f"{_where_of(shot)}: no cast member moves for 50 frames (0-49)"]
    shot["set_state"] = [{"object": "lounge_passage", "state": "open", "at": 10}]
    assert motion_warnings(long_doc, library) == []


def test_a_one_shot_that_settles_into_a_lively_loop_moves_for_the_rest_of_the_shot(long_doc):
    library = _library(floor_sit=(20, False, ("sit", "floor")), floor_fidget=(36, True))
    doc, _ = _still_shot(long_doc, "floor_sit")
    assert motion_warnings(doc, library) == []
    doc["shots"][1]["cast"][0]["hold"] = True
    assert motion_warnings(doc, library) == [
        "shots[1] s002 cast[0] big_bro: clip 'floor_sit' freezes on its last frame for 30 frames (20-49)",
        "shots[1] s002: no cast member moves for 30 frames (20-49)"]


def test_a_shot_takes_one_punch_in_because_punch_ins_hold_and_would_stack(long_doc):
    shot = long_doc["shots"][1]
    shot["impulses"] = [{"kind": "punch_in", "at": 2}, {"kind": "shake", "at": 10}, {"kind": "punch_in", "at": 20}]
    has(long_doc, "s002 impulses[2]", "a second punch_in would stack on the one at 2; give one punch_in per shot")


def test_a_punch_in_counts_as_motion_only_through_its_snap_and_a_short_hold(long_doc):
    library = _library()
    doc, _ = _still_shot(long_doc, "idle")
    shot = doc["shots"][1]
    shot["impulses"] = [{"kind": "punch_in", "at": 2}]
    assert motion_warnings(doc, library) == [f"{_where_of(shot)}: no cast member moves for 33 frames (17-49)"]


def test_a_fidget_in_a_face_xcu_plays_as_the_calm_idle_and_does_not_count_as_motion(long_doc):
    library = _library(idle_fidget=(40, True, ("fidget",)))
    doc, _ = _still_shot(long_doc, "idle_fidget")
    shot = doc["shots"][1]
    shot["camera"] = "medium"
    assert motion_warnings(doc, library) == []
    shot["camera"] = "face_xcu"
    assert motion_warnings(doc, library) == [f"{_where_of(shot)}: no cast member moves for 50 frames (0-49)"]


def _decals(doc, folder, skip=()):
    keys = {face["key"] for shot in doc["shots"] for entry in shot["cast"] for face in entry.get("faces", ())}
    folder.mkdir(exist_ok=True)
    faces = []
    for key in sorted(keys - set(skip)):
        (folder / f"{key}.png").write_bytes(b"png")
        faces.append({"key": key, "file": f"{key}.png"})
    manifest = folder / "manifest.json"
    manifest.write_text(json.dumps({"faces": faces}))
    return manifest


def _wink(doc):
    entry = doc["shots"][1]["cast"][0]
    entry["faces"] = [{"key": "neutral", "at": 0}, {"key": "wink", "at": 10}]
    return f"{_where_of(doc['shots'][1])} cast[0] big_bro faces[1]"


def test_a_face_key_without_a_drawn_decal_is_a_problem_when_the_faces_manifest_loads(long_doc, tmp_path):
    where = _wink(long_doc)
    path = tmp_path / "episode.json"
    path.write_text(json.dumps(long_doc))
    manifest = _decals(long_doc, tmp_path / "faces", skip={"wink"})
    found = ep.check_path(path, library=_library(), faces_manifest=manifest)
    assert f"{where}: face 'wink' has no drawn decal in the faces manifest" in found.problems
    (tmp_path / "faces" / "wink.png").write_bytes(b"png")
    _decals(long_doc, tmp_path / "faces")
    found = ep.check_path(path, library=_library(), faces_manifest=manifest)
    assert not any("drawn decal" in p for p in found.problems)
    (tmp_path / "faces" / "wink.png").unlink()
    assert f"{where}: face 'wink' has no drawn decal in the faces manifest" in ep.check_path(
        path, library=_library(), faces_manifest=manifest).problems


def test_a_faces_manifest_that_does_not_load_leaves_a_warning_instead_of_face_checks(long_doc, tmp_path):
    _wink(long_doc)
    path = tmp_path / "episode.json"
    path.write_text(json.dumps(long_doc))
    missing = tmp_path / "faces" / "manifest.json"
    found = ep.check_path(path, library=_library(), faces_manifest=missing)
    assert not any("drawn decal" in p for p in found.problems)
    assert any(w.startswith(f"faces manifest {missing} could not be read") for w in found.warnings)


def test_a_set_state_swing_that_runs_past_the_shot_end_warns(long_doc):
    shot = long_doc["shots"][1]
    where = f"{_where_of(shot)} set_state[0] lounge_passage"
    shot["set_state"] = [{"object": "lounge_passage", "state": "closed", "at": 45}]
    found = ep.validate(long_doc)
    assert found.problems == []
    assert (f"{where}: its 10-frame swing from 45 ends at 55, past the shot's last frame 49; start it at 39 or "
            f"earlier") in found.warnings
    shot["set_state"][0]["at"] = 39
    assert not any("swing" in w for w in ep.validate(long_doc).warnings)
    long_doc["fps"] = 60
    shot["frames"] = 100
    shot["set_state"][0]["at"] = 85
    assert any(w.startswith(f"{where}: its 20-frame swing from 85 ends at 105") for w in ep.validate(long_doc).warnings)


def test_a_pose_played_as_a_clip_or_a_clip_held_as_a_pose_is_a_problem(long_doc):
    from dataclasses import replace

    library = _library(beg_kneel=(30, False))
    lie = replace(library.entries["idle"], id="lie_floor", kind="pose", action="lie_floor", frame_range=(0, 0),
                  loop=False)
    library = replace(library, entries={**library.entries, "lie_floor": lie})
    doc, who = _still_shot(long_doc, [{"clip": "idle", "at": 0}, {"clip": "lie_floor", "at": 20}])
    assert ep.validate(doc, library=library).problems == [
        f"{who} clip[1]: 'lie_floor' is a pose, not a clip; give it as pose"]
    doc["shots"][1]["cast"][0]["clip"] = "lie_floor"
    assert ep.validate(doc, library=library).problems == [f"{who}: 'lie_floor' is a pose, not a clip; give it as pose"]
    del doc["shots"][1]["cast"][0]["clip"]
    doc["shots"][1]["cast"][0]["pose"] = "beg_kneel"
    assert ep.validate(doc, library=library).problems == [
        f"{who}: 'beg_kneel' is a clip, not a pose; give it as clip"]
    doc["shots"][1]["cast"][0]["pose"] = "lie_floor"
    assert ep.validate(doc, library=library).problems == []
    doc["shots"][1]["cast"][0]["pose"] = "beg_kneel"
    assert ep.validate(doc).problems == []


def test_an_action_id_missing_from_the_library_is_a_problem(long_doc):
    library = _library(wave=(20, False))
    doc, who = _still_shot(long_doc, [{"clip": "idle", "at": 0}, {"clip": "moonwalk", "at": 20}])
    assert ep.validate(doc, library=library).problems == [
        f"{who} clip[1]: 'moonwalk' is not in the action library"]
    del doc["shots"][1]["cast"][0]["clip"]
    doc["shots"][1]["cast"][0]["pose"] = "float_up"
    assert ep.validate(doc, library=library).problems == [f"{who}: 'float_up' is not in the action library"]
    assert ep.validate(doc).problems == []


WORLD = Path(__file__).resolve().parent / "fixtures" / "world"


@pytest.fixture
def world():
    return json.loads((WORLD / "episode.json").read_text(encoding="utf-8"))


def world_findings(d, base=WORLD):
    return ep.validate(d, base=base)


def world_has(d, *fragments, base=WORLD):
    found = world_findings(d, base).problems
    assert any(all(f in p for f in fragments) for p in found), found


def test_world_fixture_validates_with_no_problems(world):
    f = world_findings(world)
    assert f.problems == []
    assert f.warnings == ["median shot 0.47 s is outside 0.9-1.2 s"]


def test_version2_rejects_every_version3_name(world):
    world["schema"] = ep.SCHEMA_V2
    has(world, "format 'roblox-world' is not one of roblox-family, roblox-family-long")
    has(world, "unknown field 'narration'")
    has(world, "s02", "unknown field 'cut'")
    has(world, "s02", "unknown field 'bubbles'")
    has(world, "s01", "set 'town' is not one of house, family_home")
    world["shots"][5]["cast"][0]["role"] = "cop"
    has(world, "s06 cast[0]", "role 'cop' is not one of")


def test_a_world_episode_burns_no_title_and_needs_its_narration(world):
    world["title"] = "POV: everyone speaks in meme sounds \U0001F480"
    has(world, "format roblox-world burns no title; the upload carries it")
    del world["title"], world["narration"]
    has(world, "missing field 'narration' (format roblox-world is narrated)")
    has(world, "s02", "cut needs the episode's narration")


def test_narration_cuts_and_bubbles_belong_to_a_narrated_format(world, doc):
    narrated = copy.deepcopy(world)
    doc.update(schema=ep.SCHEMA_V3, format="roblox-family", aspect="vertical", layout="full",
               narration=narrated["narration"])
    doc["shots"][1]["bubbles"] = narrated["shots"][1]["bubbles"]
    has(doc, "narration is only for format roblox-world")
    has(doc, "bubbles are only for format roblox-world")


def test_a_world_episode_opens_on_any_camera(world):
    world["shots"][0]["camera"] = "wide"
    del world["shots"][0]["subject"]
    assert not [w for w in world_findings(world).warnings if "frame 0 opens" in w]


def test_cut_anchors(world):
    world["shots"][0]["cut"] = {"line": "L01"}
    world_has(world, "shots[0] s01 cut", "the first shot starts the episode at frame 0; it takes no cut")
    world["shots"][1]["cut"] = {"line": "L09", "nth": 0}
    world_has(world, "s02 cut", "line 'L09' is not a narration line (L01, L02)")
    world_has(world, "s02 cut", "nth is only for word")
    world["shots"][3]["cut"] = {"slot": "m02", "edge": "middle", "word": "boom"}
    world_has(world, "s04 cut", "slot 'm02' is not a narration slot (m01)")
    world_has(world, "s04 cut", "edge 'middle' is not one of start, end")
    world_has(world, "s04 cut", "unknown field 'word'")
    world["shots"][4]["cut"] = {"line": "L01", "slot": "m01"}
    world_has(world, "s05 cut", "give exactly one of line, slot")


def test_narration_items(world):
    items = world["narration"]["items"]
    items[0]["gap_before_f"] = 2
    items[1].update(ref="vine boom", dur_f=0, kind="bed")
    items.append({"line": "L01"})
    world_has(world, "narration items[0]", "gap_before_f is for a later item")
    world_has(world, "narration items[1]", "ref 'vine boom' must be a Library ref")
    world_has(world, "narration items[1]", "dur_f 0 must be")
    world_has(world, "narration items[1]", "kind 'bed' is not one of hit, interjection, stinger, sfx")
    world_has(world, "narration items[3]", "line 'L01' is read by an earlier item")


def test_narration_reads_the_script_once_in_order(world):
    items = world["narration"]["items"]
    items[0], items[2] = {"line": "L02"}, {"line": "L01", "gap_before_f": 6}
    world_has(world, "narration: line L01 comes after L02; the items read the script in order")
    items[2] = {"line": "L07"}
    world_has(world, "narration: line 'L07' is not in the script vo-lines-en.json")
    del items[2]
    for shot in world["shots"]:
        if shot.get("cut", {}).get("line") == "L02":
            shot["cut"] = {"line": "L01", "word": "talks"}
    assert "narration: script lines L01 are not read" in world_findings(world).warnings


def test_shot_frames_must_be_the_narration_clock(world, tmp_path):
    world["shots"][1]["frames"] = 22
    world_has(world, "shots[1] s02: frames 22, the narration clock gives 20; run python -m cf.rbx clock")
    for name in ("vo-lines-en.json", "words-eleven.json"):
        (tmp_path / name).write_bytes((WORLD / name).read_bytes())
    f = world_findings(world, tmp_path)
    assert f.problems == []
    assert any(w.startswith("narration: narration not timed:") for w in f.warnings)
    world["narration"]["words"] = "words-eleven.json"
    world_has(world, "s01: frames 35, the narration clock gives 30", base=tmp_path)


def test_bubbles_are_emoji_only_inside_the_shot(world):
    bubbles = world["shots"][1]["bubbles"]
    bubbles[0]["emoji"] = ["❓", "A", "1️⃣", "\U0001F354 \U0001F354"]
    bubbles[1].update(role="mom", dur_f=10)
    bubbles.append({"role": "customer_a", "emoji": [], "at_f": 15, "dur_f": 12})
    world_has(world, "s02 bubbles[0]", "emoji must be a list of 1-3 emoji")
    bubbles[0]["emoji"] = ["A", "1️⃣", "\U0001F354 \U0001F354"]
    world_has(world, "s02 bubbles[0]", "emoji 'A' must be emoji only")
    world_has(world, "s02 bubbles[0]", "emoji '1️⃣' must be emoji only")
    world_has(world, "s02 bubbles[0]", "must be emoji only: no letter, digit or space")
    world_has(world, "s02 bubbles[1]", "role 'mom' is not in this shot's cast")
    world_has(world, "s02 bubbles[2]", "at_f 15 + dur_f 12 runs past the shot's 20 frames")
    bubbles[1].update(role="customer_b", dur_f=0)
    world_has(world, "s02 bubbles[1]", "dur_f 0 must be a whole number of frames > 0")
    bubbles[1].update(dur_f=10)
    world_has(world, "s02 bubbles[1]", "shows 10 frames from 6; a bubble shows 12 frames or more")


def test_a_bubble_on_the_same_role_replaces_the_one_still_up(world):
    shot = world["shots"][3]
    shot["frames"] = 14
    shot["bubbles"] = [{"role": "seller", "emoji": ["\U0001F4DC"], "at_f": 0, "dur_f": 14},
                       {"role": "seller", "emoji": ["\U0001F4DC", "\U0001F4DC"], "at_f": 4, "dur_f": 10},
                       {"role": "seller", "emoji": ["\U0001F4DC"] * 3, "at_f": 8, "dur_f": 6}]
    assert ep.shown_frames(shot["bubbles"]) == [4, 4, 6]
    assert world_findings(world).problems == []
    shot["bubbles"][2]["dur_f"] = 3
    world_has(world, "s04 bubbles[0]", "shows 11 frames from 0")
    shot["bubbles"][2].update(at_f=4, dur_f=6)
    world_has(world, "s04 bubbles[2]", "a second bubble on seller at frame 4")


def test_at_most_two_bubbles_on_screen(world):
    shot = world["shots"][1]
    shot["cast"].append({"role": "neighbour", "clip": "idle", "pos": [0, 1], "faces": [{"key": "neutral", "at": 0}]})
    shot["bubbles"].append({"role": "neighbour", "emoji": ["\U0001F4B8"], "at_f": 7, "dur_f": 12})
    world_has(world, "s02: 3 bubbles on screen at frame 7; give at most 2")
    shot["bubbles"][-1]["role"] = "customer_a"
    assert world_findings(world).problems == []


def test_town_set_and_roles(world):
    world["shots"][2]["screens"] = [{"surface": "board", "image": "screens/board-2plus2.png", "at": 0}]
    assert world_findings(world).problems == []
    world["shots"][2]["cast"][0]["id"] = "teacher_a"
    world_has(world, "s03 cast[0]", "id is only for a role that repeats (noob, c00lkid, roblox_guest, kid, neighbour, "
                                    "customer); teacher appears at most once")
    del world["shots"][6]["cast"][1]["faces"]
    world_has(world, "s07 cast[1] neighbour", "missing field 'faces' (a town role shows a face key from frame 0)")
    world["shots"][6]["cast"].append(copy.deepcopy(world["shots"][6]["cast"][0]))
    world_has(world, "s07 cast[2] kid_a", "appears twice in this shot; give each guest its own id")
    del world["shots"][0]["cast"][0]["pos"]
    world["shots"][0]["cast"][0]["mark"] = "kiosk"
    world_has(world, "s01 cast[0]", "mark 'kiosk' is not a mark of town_street (mailbox, porch,")


def test_town_rooms_freeze_their_marks_slots_and_screens():
    assert ep.SETS["town"] == ("town_street", "kiosk", "road", "classroom", "it_room", "cafe", "lil_bro_house")
    assert ep.TOWN_MARKS["lil_bro_house"][-1] == "narrator" and "crowd_8" in ep.TOWN_MARKS["lil_bro_house"]
    assert ep.TOWN_SLOTS == {"kiosk": ("counter_top",), "classroom": ("desk_a_top", "desk_b_top"),
                             "it_room": ("desk_front", "desk_left", "desk_right")}
    assert ep.TOWN_SCREENS == {"classroom": ("board",), "it_room": ("monitor",)}
    assert set(ep.TOWN_MARKS) == set(ep.SETS["town"])
    assert ep.TOWN_MARKS["cafe"] == ("table", "seat_a", "seat_b")
    assert ep.TOWN_MARKS["it_room"] == ("desk", "boss_seat")


def test_a_screen_prop_in_the_shot_is_a_screen_surface(world):
    classroom, office = world["shots"][2], world["shots"][3]
    office["room"] = "it_room"
    classroom["props"] = [{"id": "laptop", "slot": "desk_a_top"}]
    classroom["screens"] = [{"surface": "laptop", "image": "screens/laptop_desktop.png", "at": 0},
                            {"surface": "laptop", "image": "screens/laptop_error.png", "at": 2},
                            {"surface": "board", "image": "screens/board.png", "at": 0}]
    office["props"] = [{"id": "nameplate", "slot": "desk_front", "facing": 90},
                       {"id": "coffee_cup", "slot": "desk_right"}, {"id": "folder", "slot": "desk_left"}]
    assert world_findings(world).problems == []
    assert ep.SCREEN_PROPS == ("laptop",)
    office["screens"] = [{"surface": "laptop", "image": "screens/laptop_error.png", "at": 0},
                         {"surface": "coffee_cup", "image": "screens/laptop_error.png", "at": 0}]
    world_has(world, "s04 screens[0]", "surface 'laptop' is not a screen of it_room or of a prop in this shot (monitor)")
    world_has(world, "s04 screens[1]", "surface 'coffee_cup' is not a screen of it_room")
    classroom["screens"].append({"surface": "laptop", "image": "screens/laptop_error.png", "at": 2})
    world_has(world, "s03 screens laptop[2]", "at 2 must be later than the previous screen change's 2")


def test_window_out_frames_the_family_home_kitchen_only(world):
    shot = world["shots"][5]
    shot["camera"] = "window_out"
    del shot["subject"]
    assert world_findings(world).problems == []
    world["shots"][6]["camera"] = "window_out"
    world_has(world, "s07", "camera window_out is only for family_home kitchen")
    world["schema"] = ep.SCHEMA_V2
    has(world, "s06", "camera 'window_out' is not one of")


def test_pov_level_holds_a_pov_hands_look_level(world):
    shot = world["shots"][6]
    shot.update(camera="pov_hands", subject="neighbour", pov_level=True)
    shot["cast"][1]["role"] = "narrator"
    shot["cast"][1].pop("id", None)
    shot["subject"] = "narrator"
    assert world_findings(world).problems == []
    shot["pov_level"] = False
    world_has(world, "s07", "pov_level is true or left out")
    world["shots"][0]["pov_level"] = True
    world_has(world, "s01", "pov_level is only for camera pov_hands")


def test_glasses_are_worn_on_the_eyes_in_version_3(world):
    world["shots"][2]["props"] = [
        {"id": "teacher_glasses", "states": [{"at": 0, "worn_by": "teacher", "spot": "eyes"},
                                              {"at": 3, "worn_by": "teacher", "spot": "eyes", "visible": False}]}]
    assert world_findings(world).problems == []
    world["schema"] = ep.SCHEMA_V2
    has(world, "s03 props[0] states[0]", "spot 'eyes' is not one of back_pocket, front_pocket, belt")


def test_town_seats_raise_a_seated_body():
    from types import SimpleNamespace

    from cf.rbx.plan import SEAT_HEIGHT_M, seat_lift

    assert set(SEAT_HEIGHT_M["town"]) <= {m for marks in ep.TOWN_MARKS.values() for m in marks}
    spec = SimpleNamespace(tags=("sit", "chair"), loop=True, frame_range=(0, 30), root_offset=None, settle=None)
    library = SimpleNamespace(entries={"sit_chair_idle": spec})
    entry = {"role": "kid", "clip": "sit_chair_idle", "mark": "desk_a"}
    assert seat_lift(entry, "town", library, 4)[0] == pytest.approx(0.34 - 0.42 * 0.72)
    assert SEAT_HEIGHT_M["town"]["seat_a"] == SEAT_HEIGHT_M["town"]["seat_b"] == 0.46
    assert SEAT_HEIGHT_M["town"]["boss_seat"] == SEAT_HEIGHT_M["town"]["desk"]
