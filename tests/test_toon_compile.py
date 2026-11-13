import json
import wave
from pathlib import Path

import pytest

from cf.toon import compile as tc

REPO = Path(__file__).resolve().parents[1]
DEMO = REPO / "formats" / "cartoon" / "demo"
STYLE = REPO / "formats" / "cartoon" / "style.json"


def demo_doc() -> dict:
    doc = json.loads((DEMO / "episode.json").read_text())
    for entry in doc["cast"].values():
        entry["rig"] = str(DEMO / entry["rig"])
    return doc


def write_episode(tmp_path: Path, doc: dict) -> Path:
    path = tmp_path / "episode.json"
    path.write_text(json.dumps(doc))
    if doc.get("id") == "full":
        (tmp_path / "vo").mkdir(exist_ok=True)
        (tmp_path / "vo" / "words.json").write_bytes((FULL / "vo" / "words.json").read_bytes())
    return path


def two_shot_episode(tmp_path: Path) -> Path:
    doc = demo_doc()
    first, second = doc["scenes"][0]["shots"][0], doc["scenes"][1]["shots"][0]
    first["dur_f"] = 105
    second["transition_in"] = {"kind": "ink_wipe"}
    doc["scenes"][0]["shots"] = [first]
    doc["scenes"][1]["shots"] = [second]
    return write_episode(tmp_path, doc)


def test_demo_compiles_to_the_committed_timeline():
    doc = tc.compile_episode(DEMO / "episode.json")
    assert tc.dumps(doc) == (DEMO / "timeline.json").read_text(encoding="utf-8")


def test_style_frames_compile_to_the_committed_timeline():
    frames = REPO / "formats" / "cartoon" / "style-frames"
    doc = tc.compile_episode(frames / "episode.json")
    assert tc.dumps(doc) == (frames / "timeline.json").read_text(encoding="utf-8")


def test_demo_timeline_carries_record_times_inks_and_inlined_rigs():
    doc = tc.compile_episode(DEMO)
    assert doc["schema"] == "cf-toon-timeline/1"
    assert doc["duration_f"] == 243
    assert [(s["id"], s["record_f"], s["dur_f"]) for s in doc["shots"]] == [
        ("s01", 0, 45), ("s02", 45, 78), ("s03", 123, 36), ("s04", 159, 24), ("s05", 183, 60)]
    assert doc["aspects"]["16x9"] == {"width": 1920, "height": 1080, "reference_width": 1920, "preset": "landscape"}
    cap = doc["captions"][0]
    assert cap == {"id": "s01.c1", "shot": "s01", "text": "I FIXED THE TOASTER", "lines": ["I FIXED THE", "TOASTER"],
                   "words": 4, "key": "TOASTER", "key_span": [12, 19], "ink": "#FFD60A", "record_f": 4, "dur_f": 36, "aspects": ["9x16"]}
    assert [c["aspects"] for c in doc["captions"][1:]] == [["9x16", "16x9"], ["9x16", "16x9"]]
    s03 = doc["shots"][2]
    assert s03["key"]["name"] == "night" and s03["key"]["sky"] == ["#232B4A", "#3A3554"]
    assert {a["cast"]: a["cast_ink"] for a in s03["actors"]} == {"vex": "#2F5BFF", "milo": None}
    body = next(p for p in doc["rigs"]["milo"]["views"]["front"]["parts"] if p["id"] == "body")
    assert body["fill"] == "#8E9C6C"
    assert doc["locations"]["kitchen"]["planes"]["sky"][0]["fill"] == "sky"
    card = doc["shots"][1]["cards"][0]
    assert card["ink"] == "#19C9A3" and card["words"] == 6 and card["at_f"] == 3
    assert doc["shots"][1]["has_cards"] is True and doc["shots"][0]["has_cards"] is False
    assert doc["lines"][0] == {"id": "s01.l1", "shot": "s01", "cast": "milo", "text": "I fixed the toaster.",
                               "record_f": 4, "dur_f": 36, "vo": None}
    assert doc["source_hash"].startswith("sha256:")


def test_compile_is_deterministic_and_hash_covers_style(tmp_path):
    a = tc.compile_episode(DEMO / "episode.json")
    b = tc.compile_episode(DEMO / "episode.json")
    assert tc.dumps(a) == tc.dumps(b)
    style = json.loads(STYLE.read_text())
    style["deadprint"]["type"]["caption"]["size"]["portrait"] = 90
    other = tmp_path / "style.json"
    other.write_text(json.dumps(style))
    c = tc.compile_episode(DEMO / "episode.json", style_path=other)
    assert c["source_hash"] != a["source_hash"]
    assert c["shots"] == a["shots"]


def test_render_range_includes_handles():
    doc = tc.compile_episode(DEMO)
    assert doc["handles_f"] == 15
    assert doc["shots"][0]["render_f"] == [-15, 60]
    assert doc["shots"][1]["render_f"] == [-15, 93]


def test_transition_is_centred_on_the_cut_and_needs_handles(tmp_path):
    path = two_shot_episode(tmp_path)
    doc = tc.compile_episode(path)
    assert doc["transitions"] == [{"id": "t-s03", "kind": "ink_wipe", "from": "s01", "to": "s03", "cut_f": 105,
                                   "record_f": 102, "dur_f": 6, "from_f": [102, 105], "to_f": [105, 108], "ink": None}]
    with pytest.raises(tc.CompileError, match="handles"):
        tc.compile_episode(path, handles_f=2)


def test_compile_refuses_an_episode_with_problems(tmp_path):
    doc = demo_doc()
    doc["scenes"][0]["shots"][0]["captions"][0]["text"] = "I FIXED THE OLD TOASTER"
    with pytest.raises(tc.CompileError, match="5 words"):
        tc.compile_episode(write_episode(tmp_path, doc))


def test_slice_keeps_record_times_and_drops_out_of_slice_items(tmp_path):
    doc = demo_doc()
    doc["slice"] = ["s01", "s03"]
    doc["record"] = {"s03": 150}
    out = tc.compile_episode(write_episode(tmp_path, doc))
    assert [(s["id"], s["record_f"], s["in_slice"]) for s in out["shots"]] == [
        ("s01", 0, True), ("s02", 45, False), ("s03", 150, True), ("s04", 186, False), ("s05", 210, False)]
    assert out["duration_f"] == 270
    assert [c["id"] for c in out["captions"]] == ["s01.c1", "s03.c1"]
    assert [ln["id"] for ln in out["lines"]] == ["s01.l1", "s03.l1"]
    assert out["captions"][1]["record_f"] == 158
    assert out["transitions"] == []
    assert len(out["markers"]) == 5


def test_markers_one_per_shot_red_for_punchline():
    doc = tc.compile_episode(DEMO)
    assert [(m["offset_f"], m["color"], m["name"]) for m in doc["markers"]] == [
        (0, "Green", "s01"), (45, "Green", "s02"), (123, "Green", "s03"), (159, "Green", "s04"), (183, "Red", "s05")]
    assert doc["markers"][0]["note"] == "I fixed the toaster."
    assert doc["markers"][1]["note"] == "The toaster on the counter, title card."
    assert doc["markers"][0]["custom"] == {"shot": "s01", "scene": "sc01", "notes": "Milo, deadpan, kitchen."}


def test_media_paths_are_absolute(tmp_path):
    doc = demo_doc()
    (tmp_path / "vo").mkdir()
    with wave.open(str(tmp_path / "vo" / "s01.wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(3)
        w.setframerate(48000)
        w.writeframes(b"\0" * 3 * 36 * 1600)
    (tmp_path / "hit.wav").write_bytes(b"")
    (tmp_path / "bed.wav").write_bytes(b"")
    shot = doc["scenes"][0]["shots"][0]
    shot["lines"][0]["vo"] = "vo/s01.wav"
    shot["sfx"] = [{"file": "hit.wav", "at_f": 10, "db": -6}]
    doc["music"] = [{"file": "bed.wav", "record_f": 0, "dur_f": 200, "db": -18, "fade_out_f": 30}]
    out = tc.compile_episode(write_episode(tmp_path, doc))
    assert out["lines"][0]["vo"] == str(tmp_path / "vo" / "s01.wav")
    assert out["sfx"] == [{"id": "s01.sfx1", "shot": "s01", "file": str(tmp_path / "hit.wav"), "record_f": 10, "db": -6}]
    assert out["music"] == [{"id": "m1", "file": str(tmp_path / "bed.wav"), "record_f": 0, "dur_f": 200, "db": -18,
                             "fade_in_f": 0, "fade_out_f": 30}]


def test_cli_validate_and_compile(tmp_path, capsys):
    from cf.toon.__main__ import main

    assert main(["validate", str(DEMO)]) == 0
    assert "0 problems" in capsys.readouterr().out
    bad = REPO / "tests" / "fixtures" / "toon" / "bad" / "caption_with_five_words.json"
    assert main(["validate", str(bad)]) == 1
    assert "5 words" in capsys.readouterr().out
    out = tmp_path / "timeline.json"
    assert main(["compile", str(DEMO), "--out", str(out)]) == 0
    assert out.read_text(encoding="utf-8") == (DEMO / "timeline.json").read_text(encoding="utf-8")
    assert json.loads(out.read_text())["source_hash"] in capsys.readouterr().out
    assert main(["compile", str(bad), "--out", str(tmp_path / "bad.json")]) == 1
    assert not (tmp_path / "bad.json").exists()


def test_captions_carry_the_key_span_in_code_points(tmp_path):
    def caption(shot):
        return shot["captions"][0]
    doc = demo_doc()
    caption(doc["scenes"][1]["shots"][0]).update(text="WRONG KITCHEN, AGAIN", key="KITCHEN")
    caption(doc["scenes"][1]["shots"][2]).update(text="ЭТО ТОЖЕ «ТОСТ».", key="ТОСТ")
    caption(doc["scenes"][0]["shots"][0]).update(text="I FIXED THE TOAST.", key="TOAST")
    out = tc.compile_episode(write_episode(tmp_path, doc))
    assert [(c["text"], c["key_span"]) for c in out["captions"]] == [
        ("I FIXED THE TOAST.", [12, 17]), ("WRONG KITCHEN, AGAIN", [6, 13]), ("ЭТО ТОЖЕ «ТОСТ».", [10, 14])]
    demo = tc.compile_episode(DEMO)
    assert [c["key_span"] for c in demo["captions"]] == [[12, 19], [6, 13], [14, 19]]


def test_transition_across_a_record_gap_fails_compile_with_the_validate_message(tmp_path):
    doc = demo_doc()
    doc["record"] = {"s03": 130}
    with pytest.raises(tc.CompileError, match="t-s03: s02 ends at 123, not at the cut 130"):
        tc.compile_episode(write_episode(tmp_path, doc))


def test_narrator_without_rig_compiles_and_is_not_in_rigs(tmp_path):
    doc = demo_doc()
    doc["cast"]["narrator"] = {"rig": None, "name": "Narrator", "voice": None}
    doc["scenes"][0]["shots"][1]["lines"] = [{"cast": "narrator", "text": "It was not fixed.", "at_f": 10,
                                              "dur_f": 40, "vo": None}]
    out = tc.compile_episode(write_episode(tmp_path, doc))
    assert sorted(out["rigs"]) == ["milo", "vex"]
    assert out["lines"][1] == {"id": "s02.l1", "shot": "s02", "cast": "narrator", "text": "It was not fixed.",
                               "record_f": 55, "dur_f": 40, "vo": None}


FIX = REPO / "tests" / "fixtures" / "toon"
FULL = FIX / "full"
HASH_FIELDS = REPO / "overlays" / "src" / "toon" / "hash-fields.json"


@pytest.fixture(scope="module")
def full():
    return tc.compile_episode(FULL)


def test_full_fixture_compiles_to_the_committed_timeline(full):
    assert tc.dumps(full) == (FULL / "timeline.json").read_text(encoding="utf-8")


def shot(doc: dict, sid: str) -> dict:
    return next(s for s in doc["shots"] if s["id"] == sid)


def test_power_key_compiles_with_tint_key_deg_and_rim(full, tmp_path):
    assert shot(full, "s04")["key"] == {"name": "power", "tint_ink": "#2F5BFF", "tint": ["#2F5BFF", 0.5],
                                        "halftone": True, "key_deg": 300, "rim": "#FFD60A"}
    assert "rim" not in shot(full, "s01")["key"]
    doc = json.loads((FULL / "episode.json").read_text())
    for entry in doc["cast"].values():
        entry["rig"] = str(FULL / entry["rig"])
    doc["locations"]["kitchen"] = str(FULL / doc["locations"]["kitchen"])
    for key in ("tint", "key_deg", "rim_ink"):
        doc["scenes"][1].pop(key)
    key = shot(tc.compile_episode(write_episode(tmp_path, doc)), "s04")["key"]
    assert key == {"name": "power", "tint_ink": "#2F5BFF", "tint": ["#2F5BFF", 0.55], "halftone": True,
                   "key_deg": 315, "rim": "#FFD60A"}


def test_splash_shot_has_no_location_and_a_flat_shot_names_its_location(full):
    assert shot(full, "s04")["location"] is None
    assert shot(full, "s01")["location"] == "kitchen"


def test_location_file_reference_loads_and_compiles_inline(full):
    kitchen = full["locations"]["kitchen"]
    assert sorted(kitchen) == ["planes", "size"]
    assert kitchen["planes"]["far"][0]["fill"] == "#CFC6B2"
    assert kitchen["planes"]["far"][1] == {"type": "rect", "x": 300, "y": 760, "w": 500, "h": 320, "r": 24,
                                           "fill": "#D3D8D0", "opacity": 0.8}
    assert kitchen["planes"]["mid"][0]["fill"] == "haze" and kitchen["planes"]["mid"][0]["blur"] == 30
    assert "world." not in tc.dumps(full)


def test_compiled_caption_text_is_nfc_single_spaced_and_key_span_matches():
    doc = tc.compile_episode(FIX / "bad" / "caption_with_nbsp_and_decomposed_e.json")
    cap = doc["captions"][0]
    assert cap["text"] == "I FIXED THE TOASTÉR"
    assert cap["key"] == "TOASTÉR"
    assert cap["key_span"] == [12, 19] and cap["text"][12:19] == cap["key"]
    assert cap["lines"] == ["I FIXED THE", "TOASTÉR"]
    assert doc["lines"][0]["text"] == "I fixed the toaster."


def test_actors_carry_flip_cycles_keys_and_a_full_face(full):
    walker = shot(full, "s01")["actors"][0]
    assert walker["flip"] is True
    assert walker["cycles"] == [{"name": "walk", "at_f": 8, "dur_f": 32}]
    assert walker["face"] == {"eyes": "half", "brows": "neutral", "mouth": "X", "gaze": "right", "hands": "point"}
    assert walker["keys"][2] == {"at_f": 40, "x": 1060, "snap": True, "flip": False,
                                 "face": {"gaze": "center", "mouth": "flat", "hands": "fist"}}
    mug = shot(full, "s01")["actors"][1]
    assert mug["flip"] is False and mug["cycles"] == [] and mug["face"]["gaze"] == "center"


def test_punchline_shots_carry_deadpan_from_f():
    doc = tc.compile_episode(DEMO)
    assert [s["deadpan_from_f"] for s in doc["shots"]] == [None, None, None, None, 36]


def test_transitions_carry_the_flash_ink(full):
    by_id = {t["id"]: t for t in full["transitions"]}
    assert by_id["t-s04"]["ink"] == "#2F5BFF"
    assert by_id["t-s06"]["ink"] is None


def test_rigs_resolve_cast_dark_face_skin_and_hand_fills(full):
    caped = full["rigs"]["caped"]["views"]["front"]
    cape = next(p for p in caped["parts"] if p["id"] == "cape")
    assert cape["fill"] == "#2741B0"
    assert caped["face"]["skin"] == "#EAB894" and caped["face"]["skin_shade"] == "#DE9F7C"
    assert caped["slots"]["hand_l"]["fill"] == "#F4ECDD"
    walker = full["rigs"]["walker"]
    assert walker["views"]["front"]["slots"]["hand_r"]["fill"] == "#EDC1A0"
    assert walker["cycles"]["walk"]["period_f"] == 16
    assert "face" not in full["rigs"]["mug"]["views"]["front"]


def test_cards_carry_icon_chip_and_foot(full):
    rule = shot(full, "s02")["cards"][0]
    assert (rule["icon"], rule["chip"], rule["foot"]) == ("alert", "11:05", "LOG 3 LIVE")
    title = shot(full, "s04")["cards"][0]
    assert (title["kind"], title["icon"], title["chip"], title["foot"]) == ("title", None, "EP 1", None)
    assert shot(full, "s05")["cards"][0]["number"] == "9,999"


def test_every_compiled_key_is_classified_for_hashing(full):
    fields = json.loads(HASH_FIELDS.read_text())
    seen: dict[str, set[str]] = {"Shot": set(), "Actor": set(), "Card": set(), "Caption": set(), "Transition": set()}
    for doc in (full, tc.compile_episode(DEMO)):
        for s in doc["shots"]:
            seen["Shot"] |= set(s)
            for a in s["actors"]:
                seen["Actor"] |= set(a)
            for k in s["cards"]:
                seen["Card"] |= set(k)
        for c in doc["captions"]:
            seen["Caption"] |= set(c)
        for t in doc["transitions"]:
            seen["Transition"] |= set(t)
    missing = {kind: sorted(keys - set(fields.get(kind) or {})) for kind, keys in seen.items()}
    assert missing == {kind: [] for kind in seen}


def test_actor_face_carries_one_hands_value_from_the_rig_default(full, tmp_path):
    demo = tc.compile_episode(DEMO)
    faces = {a["cast"]: a["face"]["hands"] for s in demo["shots"] for a in s["actors"]}
    assert faces == {"milo": "open", "vex": "fist"}
    doc = demo_doc()
    doc["scenes"][0]["shots"][0]["actors"][0]["face"]["hands"] = "point"
    out = tc.compile_episode(write_episode(tmp_path, doc))
    assert out["shots"][0]["actors"][0]["face"]["hands"] == "point"
    assert all("hands" in a["face"] for s in full["shots"] for a in s["actors"])


def full_with_rig_edit(tmp_path: Path, rig_name: str, edit) -> Path:
    doc = json.loads((FULL / "episode.json").read_text())
    for cid, entry in doc["cast"].items():
        entry["rig"] = str(FULL / entry["rig"])
    rig = json.loads((FULL / "rigs" / f"{rig_name}.rig.json").read_text())
    edit(rig)
    (tmp_path / f"{rig_name}.rig.json").write_text(json.dumps(rig))
    doc["cast"][rig_name]["rig"] = str(tmp_path / f"{rig_name}.rig.json")
    doc["locations"]["kitchen"] = str(FULL / doc["locations"]["kitchen"])
    return write_episode(tmp_path, doc)


def test_a_poly_without_r_compiles_with_r_0(tmp_path):
    def drop_r(rig):
        next(p for p in rig["views"]["front"]["parts"] if p["id"] == "collar")["shape"].pop("r")
    out = tc.compile_episode(full_with_rig_edit(tmp_path, "walker", drop_r))
    collar = next(p for p in out["rigs"]["walker"]["views"]["front"]["parts"] if p["id"] == "collar")
    assert collar["shape"]["r"] == 0


def test_a_rig_with_contact_null_validates_and_compiles_as_null(tmp_path):
    def no_contact(rig):
        rig["contact"] = None
    out = tc.compile_episode(full_with_rig_edit(tmp_path, "mug", no_contact))
    assert out["rigs"]["mug"]["contact"] is None


def test_camera_keys_compile_complete_and_anchored(full):
    cam = shot(full, "s01")["camera"]["16x9"]
    assert cam["keys"] == [
        {"at_f": 12, "x": 1300, "y": 1400, "zoom": 1.1, "ease": "out"},
        {"at_f": 22, "x": 1250, "y": 1380, "zoom": 1.16, "ease": "inOut"},
        {"at_f": 56, "x": 1250, "y": 1380, "zoom": 1.16, "ease": "linear"},
    ]
    assert cam["move"] == {"kind": "shake", "at_f": 50}
    assert shot(full, "s01")["camera"]["9x16"]["keys"] == []
    assert all(sorted(c) == ["keys", "move", "x", "y", "zoom"] for s in full["shots"] for c in s["camera"].values())


def test_an_anchor_on_a_line_of_another_shot_resolves_in_record_time(full):
    assert shot(full, "s02")["camera"]["16x9"]["keys"] == [
        {"at_f": 20, "x": 1350, "y": 1400, "zoom": 1.12, "ease": "inOut"}]


def test_motion_merges_location_loops_before_shot_entries_with_tags_resolved(full):
    motion = shot(full, "s01")["motion"]
    assert [m["kind"] for m in motion] == ["key", "smoke", "key", "flock"]
    window, smoke, counter, flock = motion
    assert window == {"kind": "key", "items": [{"plane": "far", "i": 1, "pivot": [550, 1080]}],
                      "keys": [{"at_f": 0, "opacity": 0.8, "ease": "inOut"}, {"at_f": 24, "opacity": 0.95, "ease": "inOut"},
                               {"at_f": 45, "opacity": 0.8, "ease": "inOut"}],
                      "loop_f": 45, "stagger_f": 0}
    assert smoke == {"kind": "smoke", "plane": "stage", "at": [1500, 1300], "fill": "#F4ECDD", "n": 4, "rise": 1.5,
                     "drift": 0.4, "r": [6, 14], "period_f": 36, "opacity": 0.5}
    assert counter["items"] == [{"plane": "stage", "i": 1, "pivot": [1750, 1900]}]
    assert counter["keys"] == [{"at_f": 0, "rot": 0, "ease": "inOut"},
                               {"at_f": 9, "rot": 1.5, "scale": [1.02, 1.02], "ease": "out"},
                               {"at_f": 30, "scale": [1.0, 1.01], "fill": "#8C7B66", "dx": 4, "dy": -2, "ease": "inOut"}]
    assert counter["loop_f"] is None
    assert flock == {"kind": "flock", "plane": "sky", "from": [0, 300], "to": [3200, 200], "at_f": 17, "dur_f": 40,
                     "n": 4, "size": 18, "spread": 80, "flap_f": 6, "fill": "#3A3554"}
    s02 = shot(full, "s02")["motion"]
    assert [m["kind"] for m in s02] == ["key", "smoke", "drift", "flow", "sway"]
    assert s02[2]["twinkle"] is True and s02[3]["fill"] == "#3A3554"
    assert s02[4] == {"kind": "sway", "items": [{"plane": "stage", "i": 1, "pivot": [1750, 1900]}], "deg": 2,
                      "period_f": 60}
    assert shot(full, "s05")["motion"][-1]["fill"] == "#F0D9B8" and shot(full, "s05")["motion"][-1]["twinkle"] is False
    assert shot(full, "s04")["motion"] == []


def test_location_items_lose_tag_pivot_and_ground_and_the_location_its_motion(full):
    kitchen = full["locations"]["kitchen"]
    assert sorted(kitchen) == ["planes", "size"]
    items = [item for shapes in kitchen["planes"].values() for item in shapes]
    assert not any({"tag", "pivot", "ground"} & set(item) for item in items)


def test_actors_carry_idle_ease_and_add_and_rigs_their_idles(full):
    walker, mug = shot(full, "s01")["actors"]
    assert walker["idle"] is None and mug["idle"] is None
    assert shot(full, "s05")["actors"][0]["idle"] == "sway"
    assert walker["keys"][3] == {"at_f": 44, "add": {"head": {"rot": 4, "dy": -2}, "arm_r": {"scale": 1.05}}}
    assert walker["keys"][4] == {"at_f": 54, "add": {}}
    assert mug["keys"] == [{"at_f": 10, "y": 1290, "ease": "inOut"}, {"at_f": 30, "y": 1300, "ease": "in"}]
    assert full["rigs"]["walker"]["idles"] == {"sway": {"parts": {"head": {"rot": 2, "period_f": 40, "phase": 0},
                                                                  "root": {"dy": 3, "period_f": 60, "phase": 0.25}}}}
    assert "idles" not in full["rigs"]["mug"]
    demo = tc.compile_episode(DEMO)
    assert all(a["idle"] is None for s in demo["shots"] for a in s["actors"])
    assert all(s["motion"] == [] for s in demo["shots"])


def test_why_never_reaches_the_timeline(full):
    assert '"why"' not in tc.dumps(full) and '"idle_why"' not in tc.dumps(full)
    assert "the kettle on the counter boils" in (FULL / "locations" / "kitchen.json").read_text()


def _three_words(doc: dict) -> dict:
    line = doc["scenes"][0]["shots"][0]["lines"][0]
    line["text"] = "One two three."
    line["dur_f"] = 30
    line["vo"] = None
    return doc


def test_even_split_schedules_three_words_across_the_line(tmp_path):
    doc = _three_words(demo_doc())
    doc["line_subs"] = "build"
    out = tc.compile_episode(write_episode(tmp_path, doc))
    sub = next(s for s in out["subs"] if s["id"] == "s01.l1")
    words = sub["words"]
    assert [w["w"] for w in words] == ["ONE", "TWO", "THREE."]
    assert words[0]["at_f"] == 0
    assert all(words[i]["at_f"] < words[i + 1]["at_f"] for i in range(2))
    assert words[-1]["end_f"] == 30
    assert sub["dur_f"] == 30 and sub["record_f"] == 4 and sub["shot"] == "s01"


def test_a_fresh_words_json_entry_wins_over_the_even_split(tmp_path):
    from cf.toon import schema

    doc = _three_words(demo_doc())
    doc["line_subs"] = "build"
    path = write_episode(tmp_path, doc)
    plain = tc.compile_episode(path)
    (tmp_path / "vo").mkdir()
    entry = {
        "file": None,
        "text_sha": schema.text_sha("One two three."),
        "words": [
            {"w": "nope", "at_f": -3, "end_f": 4},
            {"w": "two", "at_f": 9, "end_f": 14},
            {"w": "THREE", "at_f": 20, "end_f": 99},
        ],
    }
    (tmp_path / "vo" / "words.json").write_text(json.dumps({
        "schema": "cf-toon-words/1", "episode": doc["id"], "fps": 30, "aligner": "test",
        "lines": {"s01.l1": entry},
    }))
    out = tc.compile_episode(path)
    sub = next(s for s in out["subs"] if s["id"] == "s01.l1")
    assert sub["words"] == [
        {"w": "ONE", "at_f": 0, "end_f": 4},
        {"w": "TWO", "at_f": 9, "end_f": 14},
        {"w": "THREE.", "at_f": 20, "end_f": 30},
    ]
    assert sub["words"] != next(s for s in plain["subs"] if s["id"] == "s01.l1")["words"]
    entry["words"] = entry["words"][:2]
    (tmp_path / "vo" / "words.json").write_text(json.dumps({
        "schema": "cf-toon-words/1", "episode": doc["id"], "fps": 30, "aligner": "test",
        "lines": {"s01.l1": entry},
    }))
    short = tc.compile_episode(path)
    assert next(s for s in short["subs"] if s["id"] == "s01.l1")["words"] == next(
        s for s in plain["subs"] if s["id"] == "s01.l1")["words"]


def test_compile_omits_subs_without_the_flag_and_adds_one_per_line_with_it(tmp_path):
    assert "subs" not in tc.compile_episode(DEMO)
    doc = demo_doc()
    doc["line_subs"] = "off"
    assert "subs" not in tc.compile_episode(write_episode(tmp_path, doc))
    doc["line_subs"] = "build"
    out = tc.compile_episode(write_episode(tmp_path, doc))
    assert [s["id"] for s in out["subs"]] == [ln["id"] for ln in out["lines"]]
    assert len(out["subs"]) == len(out["lines"]) > 0
