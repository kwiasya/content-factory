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
    has(doc, "s06 cast[1] big_bro", "role appears twice")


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
    has(doc, "s03 props[2]", "exactly one of mark, pos, held_by")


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


def test_cli(tmp_path, capsys, doc):
    assert cli.main(["validate", str(SAMPLE)]) == 0
    assert "0 problems, 0 warnings" in capsys.readouterr().out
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
    names = [*ep.ROLES, *ep.FACE_KEYS, *ep.SETS, *ep.CAMERAS, *ep.IMPULSES, *ep.INSERTS, *ep.SOUND_KINDS,
             *ep.GLB_ROOT_JOINTS, ep.SKELETON, *ep.BONES, *ep.BONES.values()]
    names += [r for rooms in ep.SETS.values() for r in rooms]
    assert [n for n in names if f"`{n}`" not in text] == []
    starred = {k for k in ep.FACE_KEYS if f"`{k}`*" in text}
    assert starred == set(ep.FACE_KEYS_EP1)
