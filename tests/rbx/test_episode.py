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
    doc["shots"][1]["impulse"] = {"kind": "whip", "at": 99}
    has(doc, "camera 'drone'")
    has(doc, "s02 impulse", "kind 'whip' is not one of shake, snap_zoom")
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
    assert "WARN timing not checked" in out and "0 problems, 1 warnings" in out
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
    names = [*ep.ROLES, *ep.FACE_KEYS, *ep.FACE_VARIANTS, *ep.SETS, *ep.CAMERAS, *ep.IMPULSES, *ep.INSERTS, *ep.SOUND_KINDS,
             *ep.GLB_ROOT_JOINTS, ep.SKELETON, *ep.BONES, *ep.BONES.values()]
    names += [r for rooms in ep.SETS.values() for r in rooms]
    names += [*ep.LIGHTS, *ep.HANDS, *ep.DOORS, *ep.CAMERA_SUBJECT_REQUIRED, *ep.INSERT_IMAGE]
    names += [n for table in (ep.ROOM_MARKS, ep.ROOM_SLOTS) for room in table.values() for n in room]
    names += [n for room in ep.ROOM_OBJECTS.values() for obj, states in room.items() for n in (obj, *states)]
    assert [n for n in names if f"`{n}`" not in text] == []
    starred = {k for k in ep.FACE_KEYS if f"`{k}`*" in text}
    assert starred == set(ep.FACE_KEYS_EP1)
    for role, scale in ep.ROLE_SCALE.items():
        assert f"`{role}` {scale:.1f}" in text, role
    assert "`POS_FACING_DEG`" in text and "`SET_STATE_TWEEN_S`" in text
    assert set(ep.ROLE_SCALE) == set(ep.ROLES)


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
    shot["impulse"]["kind"] = "whip"
    has(doc, "s05 impulse", "kind 'whip'")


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
