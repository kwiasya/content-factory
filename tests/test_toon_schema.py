import json
from pathlib import Path

import pytest

from cf.toon import schema, tokens

REPO = Path(__file__).resolve().parents[1]
DEMO = REPO / "formats" / "cartoon" / "demo"
BAD = REPO / "tests" / "fixtures" / "toon" / "bad"


@pytest.fixture(scope="module")
def style():
    return tokens.load_style()


def problems(name: str) -> list[str]:
    return schema.check_path(BAD / f"{name}.json").problems


def has(found: list[str], *parts: str) -> bool:
    return any(all(p in f for p in parts) for f in found)


def rig_problems(name: str, style) -> list[str]:
    return schema.validate_rig(json.loads((BAD / f"{name}.rig.json").read_text()), style).problems


def test_demo_episode_and_rigs_validate_clean():
    f = schema.check_path(DEMO)
    assert f.problems == []
    assert schema.check_path(DEMO / "episode.json").problems == []


def test_demo_rigs_validate_clean(style):
    for path in sorted((DEMO / "rigs").glob("*.rig.json")):
        assert schema.validate_rig(json.loads(path.read_text()), style).problems == [], path.name


def test_header_fields_are_checked():
    found = problems("header_fields")
    assert has(found, "id", "Bad_Id")
    assert has(found, "format", "walk")
    assert has(found, "fps 25")
    assert has(found, "aspect", "4x5")


def test_duplicate_shot_id_and_unknown_scene_key_and_register():
    found = problems("duplicate_shot_and_unknown_key")
    assert has(found, "duplicate shot id", "s01")
    assert has(found, "scene key", "dusk")
    assert has(found, "register", "loud")


def test_power_key_needs_splash_and_a_tint_ink():
    found = problems("power_key_without_splash")
    assert has(found, "power", "splash")
    assert has(found, "power", "tint_ink")


def test_shot_duration_must_be_positive():
    assert has(problems("zero_duration"), "s01", "dur_f")


def test_record_overrides_overlap():
    assert has(problems("record_overrides_overlap"), "record", "s02", "overlaps")


def test_slice_names_an_unknown_shot():
    assert has(problems("slice_unknown_shot"), "slice", "s09")


def test_two_camera_moves_in_one_shot():
    assert has(problems("two_camera_moves"), "s01", "9x16", "one move")


def test_camera_missing_for_an_aspect():
    assert has(problems("camera_missing_for_an_aspect"), "s01", "camera", "16x9")


def test_push_outside_push_pct():
    assert has(problems("push_outside_push_pct"), "s01", "push", "20")


def test_camera_move_past_shot_end():
    assert has(problems("move_past_shot_end"), "s01", "whip", "past the shot end")


def test_actor_unknown_cast_pose_and_face():
    found = problems("actor_unknown_cast_pose_face")
    assert has(found, "s01", "nobody")
    assert has(found, "s02", "pose", "moonwalk")
    assert has(found, "s02", "eyes", "googly")


def test_three_cast_inks_in_one_shot():
    assert has(problems("three_cast_inks_in_one_shot"), "s02", "3 cast inks")


def test_two_cast_members_share_a_cast_ink():
    assert has(problems("two_cast_members_share_a_cast_ink"), "cast ink", "cobalt", "twin")


def test_caption_with_five_words_is_a_problem():
    assert has(problems("caption_with_five_words"), "s01.c1", "5 words")


def test_caption_line_over_18_chars():
    assert has(problems("caption_line_over_18_chars"), "s01.c1", "19 chars")


def test_caption_not_all_caps():
    assert has(problems("caption_not_all_caps"), "s01.c1", "all caps")


def test_caption_key_must_be_one_of_its_words():
    assert has(problems("caption_key_not_a_word"), "s01.c1", "PORTAL")


def test_caption_shorter_than_its_hold():
    assert has(problems("caption_shorter_than_its_hold"), "s01.c1", "dur_f 20", "24")


def test_two_captions_overlap():
    assert has(problems("two_captions_overlap"), "s01.c1", "s01.c2", "overlap")


def test_caption_on_a_non_semantic_ink():
    assert has(problems("caption_on_a_non_semantic_ink"), "s01.c1", "cobalt")


def test_caption_past_the_episode_end():
    assert has(problems("caption_past_the_episode_end"), "s02.c1", "episode end")


def test_card_on_a_fill_only_ink():
    assert has(problems("card_on_a_fill_only_ink"), "s01.k1", "cobalt", "fill only")


def test_card_running_past_its_shot():
    assert has(problems("card_running_past_its_shot"), "s01.k1", "past the shot end")


def test_card_body_in_all_caps():
    assert has(problems("card_body_in_all_caps"), "s01.k1", "sentence case")


def test_card_shorter_than_its_hold():
    assert has(problems("card_shorter_than_its_hold"), "s01.k1", "dur_f 40", "72")


def test_caption_overlapping_a_card_in_the_same_aspect():
    assert has(problems("caption_overlapping_a_card_in_the_same_aspect"), "s01.c1", "s01.k1", "16x9")


def test_exclamation_mark_anywhere():
    assert has(problems("exclamation_mark_anywhere"), "!")


def test_first_shot_must_be_a_cut():
    assert has(problems("first_shot_not_a_cut"), "s01", "cut")


def test_panel_slide_needs_a_duration():
    assert has(problems("panel_slide_without_duration"), "s02", "panel_slide", "dur_f")


def test_spot_flash_twice_within_20_s():
    assert has(problems("spot_flash_twice_within_20_s"), "s03", "spot_flash", "600")


def test_unknown_transition():
    assert has(problems("unknown_transition"), "s02", "fade")


def test_missing_media_files_are_problems_and_null_vo_a_warning():
    found = problems("missing_media_file")
    assert has(found, "vo/missing.wav")
    assert has(found, "sfx/missing.wav")
    warnings = schema.check_path(BAD / "caption_with_five_words.json").warnings
    assert not has(warnings, "vo")
    assert has(schema.check_path(DEMO).warnings, "s01.l1", "no vo")


def test_punchline_needs_the_deadpan_hold():
    assert has(problems("punchline_without_deadpan_hold"), "s02", "deadpan", "18")


def test_punchline_tail_has_no_camera_move():
    assert has(problems("punchline_tail_with_a_camera_move"), "s02", "16x9", "deadpan")


def test_rig_cycle_and_missing_parent(style):
    found = rig_problems("rig_cycle_and_missing_parent", style)
    assert has(found, "ghost")
    assert has(found, "cycle")


def test_rig_height_pose_and_set_errors(style):
    found = rig_problems("rig_height_pose_and_set_errors", style)
    assert has(found, "height_H 3.0", "2.6")
    assert has(found, "idle", "tail")
    assert has(found, "shrug", "spin")
    assert has(found, "laser")
    assert has(found, "lasers")
    assert has(found, "extra")


def test_lead_wearing_a_civilian_costume_colour(style):
    assert has(rig_problems("lead_wearing_a_civilian_costume_colour", style), "chest", "costume.olive", "lead")


def test_shot_length_outside_pacing_is_a_warning_not_a_problem(tmp_path):
    doc = json.loads((BAD / "caption_with_five_words.json").read_text())
    doc["scenes"][0]["shots"][0]["captions"] = []
    doc["scenes"][0]["shots"][0]["dur_f"] = 120
    for entry in doc["cast"].values():
        entry["rig"] = str((BAD / entry["rig"]).resolve())
    path = tmp_path / "episode.json"
    path.write_text(json.dumps(doc))
    f = schema.check_path(path)
    assert f.problems == []
    assert has(f.warnings, "s01", "9x16", "4.0 s")
    assert not has(f.warnings, "s01", "16x9")


@pytest.mark.parametrize(("text", "key", "span"), [
    ("IT ALSO MAKES TOAST.", "TOAST", (14, 19)),
    ("WRONG KITCHEN, AGAIN", "KITCHEN", (6, 13)),
    ("ЭТО ТОЖЕ «ТОСТ».", "ТОСТ", (10, 14)),
    ("I FIXED THE TOASTER", "TOASTER", (12, 19)),
])
def test_key_span_covers_the_key_word_without_its_punctuation(text, key, span):
    assert schema.key_span(text, key) == span
    assert text[span[0]:span[1]] == key


@pytest.mark.parametrize(("text", "key"), [("I FIXED THE TOASTER", "TOAST"), ("FIXED IT", "PORTAL"), ("FIXED IT", "")])
def test_key_that_is_not_a_whole_word_has_no_span(text, key):
    assert schema.key_span(text, key) is None


def test_two_cards_overlap_in_one_shot():
    assert has(problems("two_cards_overlap"), "s01.k1", "s01.k2", "overlap")


def test_caption_longer_than_a_still_is_a_problem():
    assert has(problems("caption_longer_than_a_still"), "s01.c1", "151", "150")


def test_transition_across_a_record_gap_is_a_problem():
    assert has(problems("transition_across_a_record_gap"), "t-s02", "not at the cut 80")


def test_record_gap_into_a_shot_outside_the_slice_is_not_a_transition_problem(tmp_path):
    doc = json.loads((BAD / "transition_across_a_record_gap.json").read_text())
    for entry in doc["cast"].values():
        entry["rig"] = str((BAD / entry["rig"]).resolve())
    doc["slice"] = ["s02"]
    path = tmp_path / "episode.json"
    path.write_text(json.dumps(doc))
    assert schema.check_path(path).problems == []


def bad_copy(tmp_path: Path, name: str) -> tuple[dict, Path]:
    doc = json.loads((BAD / f"{name}.json").read_text())
    for entry in doc["cast"].values():
        if entry.get("rig"):
            entry["rig"] = str((BAD / entry["rig"]).resolve())
    return doc, tmp_path / "episode.json"


def write_wav(path: Path, frames: int, rate: int = 48000, width: int = 3) -> None:
    import wave

    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(width)
        w.setframerate(rate)
        w.writeframes(b"\0" * width * frames)


def test_voice_only_cast_validates_and_cannot_act(tmp_path):
    assert has(problems("voice_only_cast_acting"), "s02.actors[1]", "narrator", "no rig")
    doc, path = bad_copy(tmp_path, "voice_only_cast_acting")
    doc["scenes"][0]["shots"][1]["actors"].pop()
    path.write_text(json.dumps(doc))
    assert schema.check_path(path).problems == []


def test_voice_only_cast_cannot_tint_a_power_scene(tmp_path):
    doc, path = bad_copy(tmp_path, "voice_only_cast_acting")
    doc["scenes"][0]["shots"][1]["actors"].pop()
    doc["scenes"][0].update(key="power", register="splash", tint_ink="narrator")
    path.write_text(json.dumps(doc))
    assert has(schema.check_path(path).problems, "sc01", "tint_ink")


def test_voice_object_unknown_key_is_a_problem():
    found = problems("voice_with_unknown_key")
    assert has(found, "cast.narrator", "voice", "pitch")
    assert has(found, "cast.milo", "engine", "elevenlabs")
    assert has(found, "cast.milo", "exaggeration")
    assert has(found, "cast.milo", "cfg_weight")
    assert has(found, "cast.milo", "temperature")
    assert has(found, "cast.milo", "seed")
    assert not has(found, "cast.narrator", "exaggeration")


def test_voice_prompt_must_exist(tmp_path):
    doc, path = bad_copy(tmp_path, "voice_with_unknown_key")
    doc["cast"]["narrator"]["voice"].pop("pitch")
    doc["cast"]["milo"]["voice"] = None
    doc["cast"]["narrator"]["voice"]["prompt"] = "voices/narrator.wav"
    path.write_text(json.dumps(doc))
    assert has(schema.check_path(path).problems, "cast.narrator", "voices/narrator.wav", "not found")
    write_wav(tmp_path / "voices" / "narrator.wav", 4800, rate=24000, width=2)
    assert schema.check_path(path).problems == []


def test_vo_wav_length_must_equal_dur_f(tmp_path):
    doc, path = bad_copy(tmp_path, "vo_length_not_dur_f")
    path.write_text(json.dumps(doc))
    write_wav(tmp_path / "vo" / "s01.l1.wav", 36 * 1600)
    assert schema.check_path(path).problems == []
    write_wav(tmp_path / "vo" / "s01.l1.wav", 35 * 1600)
    assert has(schema.check_path(path).problems, "s01.l1", "56000", "dur_f 36", "57600")
    (tmp_path / "vo" / "s01.l1.wav").write_bytes(b"not a wav")
    assert has(schema.check_path(path).problems, "s01.l1", "not a PCM WAV")


def test_vo_wav_must_be_48k(tmp_path):
    doc, path = bad_copy(tmp_path, "vo_rate_not_48k")
    path.write_text(json.dumps(doc))
    write_wav(tmp_path / "vo" / "s01.l1.wav", 36 * 800, rate=24000, width=2)
    assert has(schema.check_path(path).problems, "s01.l1", "24000", "48000")


def test_rig_part_direction_role_and_shape_errors(style):
    found = rig_problems("rig_part_and_shape_errors", style)
    assert has(found, "leg_l", "dir")
    assert has(found, "arm_l", "dir", "sideways")
    assert has(found, "body", "shade 3")
    assert has(found, "2 head parts")
    assert has(found, "2 torso parts")
    assert has(found, "arm_r", "poly", "3 points")
    assert has(found, "hair", "path", "'m'")
    assert has(found, "nose", "rect r")


def test_rig_face_slot_contact_and_cycle_errors(style):
    found = rig_problems("rig_face_slot_cycle_errors", style)
    assert has(found, "face", "part nose", "head")
    assert has(found, "face", "eye", "null", "profile")
    assert has(found, "mouth_scale 1.2", "46")
    assert has(found, "slot eyes", "hands only")
    assert has(found, "slot hand_l", "style", "claw")
    assert has(found, "slot hand_l", "size_u")
    assert has(found, "slot hand_l", "glitter")
    assert has(found, "slot hand_r", "cast.dark")
    assert has(found, "contact")
    assert has(found, "cycle walk", "period_f 6", "4")
    assert has(found, "cycle run", "moonwalk")


def test_rig_unit_mapping_errors(style):
    found = rig_problems("rig_unit_mapping_errors", style)
    assert has(found, "head", "130 u tall")
    assert has(found, "head top", "298", "260")
    assert has(found, "lowest outer part", "-20")
    assert has(found, "face_box", "outside")


def test_animal_rig_needs_a_height_and_a_prop_has_neither_height_nor_face(style):
    assert has(rig_problems("rig_animal_without_height", style), "animal", "height_H")
    found = rig_problems("rig_prop_with_a_face_and_height", style)
    assert has(found, "prop", "height_H")
    assert has(found, "prop", "face")
    assert has(found, "cup", "line outer", "prop")
    assert not has(found, "head part")


def test_a_lead_may_wear_cast_dark(style):
    rig = json.loads((DEMO / "rigs" / "vex.rig.json").read_text())
    rig["views"]["front"]["parts"][0]["fill"] = "cast.dark"
    assert schema.validate_rig(rig, style).problems == []


FULL = REPO / "tests" / "fixtures" / "toon" / "full"


def warnings(name: str) -> list[str]:
    return schema.check_path(BAD / f"{name}.json").warnings


def test_full_fixture_validates_clean():
    f = schema.check_path(FULL)
    assert f.problems == []
    assert not has(f.warnings, "foot slide")


def test_actor_flip_cycle_and_gaze_errors():
    found = problems("actor_flip_cycle_and_gaze_errors")
    assert has(found, "s01.actors[0]", "flip")
    assert has(found, "s01.actors[0].keys[0]", "move_f")
    assert has(found, "s01.actors[0].keys[0]", "snap")
    assert has(found, "s01.actors[0]", "gaze", "sideways")
    assert has(found, "s01.actors[0].cycles[1]", "overlaps")
    assert has(found, "s01.actors[0].cycles[2]", "hop")
    assert has(found, "s01.actors[0].cycles[3]", "outside the shot")


def test_speaking_head_below_the_minimum():
    found = problems("speaking_head_below_the_minimum")
    assert has(found, "s01", "milo", "16x9", "speaking head", "0.28")
    assert has(found, "s03", "vex", "9x16", "speaking head", "0.20")
    assert not has(found, "s03", "milo", "speaking head")


def test_punchline_tail_has_no_actor_key_or_cycle():
    found = problems("punchline_tail_with_an_actor_key_or_cycle")
    assert has(found, "s05.actors[0].keys[0]", "deadpan", "36")
    assert has(found, "s05.actors[1].keys[0]", "deadpan")
    assert has(found, "s05.actors[0].cycles[0]", "deadpan")


def test_cycle_foot_slide_is_a_warning():
    assert has(warnings("cycle_with_foot_slide"), "s01.actors[0].cycles[0]", "foot slide", "11.25")
    assert not has(problems("cycle_with_foot_slide"), "foot slide")


def test_title_card_header_over_two_words_is_a_problem():
    found = problems("title_card_header_over_two_words")
    assert has(found, "s02.k1", "4 words", "2")
    assert has(found, "s04.k1", "all caps")
    assert has(found, "s05.k1", "TOASTERIZED", "9")


def test_rule_chip_over_14_chars_is_a_problem():
    found = problems("rule_chip_over_14_chars")
    assert has(found, "s02.k1", "chip", "18 chars", "14")
    assert has(found, "s02.k1", "foot", "22 chars")
    assert has(found, "s02.k1", "icon", "star")
    assert has(found, "s04.k1", "label", "chip")
    assert has(found, "s04.k1", "label", "foot")
    assert has(found, "s04.k1", "icon", "rule card")


def test_count_number_with_letters_is_a_problem():
    found = problems("count_number_with_letters")
    assert has(found, "s02.k1", "number", "12 slices")
    assert has(found, "s04.k1", "5 words", "3")
    assert has(found, "s04.k1", "all caps")


def test_caption_with_nbsp_and_decomposed_e_is_normalised_with_a_warning():
    f = schema.check_path(BAD / "caption_with_nbsp_and_decomposed_e.json")
    assert f.problems == []
    assert has(f.warnings, "s01.c1", "text", "normalised")
    assert has(f.warnings, "s01.c1", "key", "normalised")
    assert has(f.warnings, "s01.l1", "text", "normalised")


def test_zero_width_space_is_removed_and_a_bell_character_is_a_problem():
    f = schema.check_path(BAD / "zero_width_space_and_a_bell_character.json")
    assert has(f.warnings, "s01.c1", "text", "normalised")
    assert not has(f.problems, "s01.c1")
    assert has(f.problems, "s02.k1", "body", "U+0007")


@pytest.mark.parametrize("ch", ["\x0b", "\x0c", "\r", "\x1c", "\x1d", "\x1e", "\x1f", "\x85"])
def test_a_control_character_outside_tab_and_newline_is_kept_and_is_a_problem(ch, tmp_path):
    assert schema.normalize_text(f"A{ch}B") == f"A{ch}B"
    doc = json.loads((BAD / "zero_width_space_and_a_bell_character.json").read_text(encoding="utf-8"))
    for entry in doc["cast"].values():
        if entry.get("rig"):
            entry["rig"] = str(BAD / entry["rig"])
    doc["scenes"][0]["shots"][1]["cards"][0]["body"] = f"Now with{ch}a portal."
    path = tmp_path / "episode.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    assert has(schema.check_path(path).problems, "s02.k1", "body", f"U+{ord(ch):04X}")


@pytest.mark.parametrize(("raw", "clean"), [
    ("A B", "A B"), ("A\tB\nC", "A B C"), ("  A   B  ", "A B"), ("É", "É"),
    ("A B C　D", "A B C D"), ("TO​AST﻿", "TOAST"), ("A⁠B‍C", "ABC"),
])
def test_normalize_text_maps_spaces_strips_zero_widths_and_composes(raw, clean):
    assert schema.normalize_text(raw) == clean


def test_splash_scene_with_a_location_is_a_problem():
    assert has(problems("splash_scene_with_a_location"), "sc02", "splash", "location null")
    assert not has(problems("splash_scene_with_a_location"), "sc02", "unknown location")


def test_power_tint_outside_tint_range_is_a_problem():
    found = problems("power_tint_outside_tint_range")
    assert has(found, "sc02", "tint 0.9", "[0.3, 0.6]")
    assert has(found, "sc02", "rim_ink", "cobalt")
    assert has(found, "sc01", "key_deg", "power")
    assert has(found, "sc01", "tint", "power")
    assert has(found, "sc01", "rim_ink", "splash scene")
    assert has(found, "sc02", "key_deg", "number")


def test_shot_after_splash_must_cut_to_flat():
    found = problems("shot_after_splash_not_a_cut_to_flat")
    assert has(found, "s05", "after the Splash scene sc02", "cut", "ink_wipe")
    assert has(found, "s05", "after the Splash scene sc02", "flat")


def test_episode_ending_in_splash_is_a_problem():
    assert has(problems("episode_ending_in_splash"), "ends in the Splash scene sc02")


def test_spot_flash_without_ink_is_a_problem():
    found = problems("spot_flash_without_ink")
    assert has(found, "s04", "spot_flash needs an ink")
    assert has(found, "s03", "only spot_flash carries an ink")
    assert has(found, "s05", "cast:milo", "cast ink")


def test_flash_and_rim_inks_count_as_spot_inks():
    found = problems("flash_and_rim_inks_count_as_spot_inks")
    assert has(found, "s03", "3 semantic inks")
    assert has(found, "s03", "4 spot inks")
    assert not has(found, "s05", "spot inks")


def test_world_palette_colour_over_chroma_after_haze_is_a_problem():
    found = problems("world_palette_colour_over_chroma_after_haze")
    assert has(found, "location kitchen", "world.rug", "stage", "day_calm", "world_chroma_max")
    assert not has(found, "world.wall")
    assert not has(found, "world.sky_tile")


def test_pure_white_world_colour_is_a_problem():
    found = problems("world_palette_colour_over_chroma_after_haze")
    assert has(found, "location kitchen", "palette.snow", "#FFFFFF")
    assert has(found, "location kitchen", "palette.soot", "#000000")


def test_location_file_and_item_errors():
    found = problems("location_file_and_item_errors")
    assert has(found, "location yard", "missing-yard.json", "not found")
    assert has(found, "location kitchen.far[0]", "roof")
    assert has(found, "location kitchen.far[0]", "opacity")
    assert has(found, "location kitchen.far[0]", "blur")
    assert has(found, "location kitchen.stage[0]", "r -4")
    assert has(found, "location kitchen", "palette.tan", "#RRGGBB")
    assert has(found, "location kitchen", "unknown key lights")


def demo_with(tmp_path: Path, edit) -> Path:
    doc = json.loads((DEMO / "episode.json").read_text())
    for entry in doc["cast"].values():
        entry["rig"] = str(DEMO / entry["rig"])
    doc["cast"]["walker"] = {"rig": str(FULL / "rigs" / "walker.rig.json"), "name": "Walker", "voice": None}
    edit({s["id"]: s for sc in doc["scenes"] for s in sc["shots"]})
    path = tmp_path / "episode.json"
    path.write_text(json.dumps(doc))
    return path


def walking(shots: dict, keys: list) -> None:
    actor = shots["s01"]["actors"][0]
    actor.update(cast="walker", x=900, keys=keys, cycles=[{"name": "walk", "at_f": 8, "dur_f": 32}])
    shots["s01"]["lines"][0]["cast"] = "walker"


def test_a_linear_walk_at_stride_speed_gives_no_foot_slide(tmp_path):
    path = demo_with(tmp_path, lambda shots: walking(shots, [{"at_f": 8, "x": 900}, {"at_f": 40, "x": 1260}]))
    f = schema.check_path(path)
    assert f.problems == []
    assert not has(f.warnings, "foot slide")


def test_a_jump_then_standing_walk_is_a_foot_slide(tmp_path):
    path = demo_with(tmp_path, lambda shots: walking(shots, [{"at_f": 8, "x": 1080}, {"at_f": 24, "x": 1260}]))
    assert has(schema.check_path(path).warnings, "s01.actors[0].cycles[0]", "foot slide", "0.00", "24", "40")


def test_tail_counts_an_x_key_by_its_linear_span_and_a_pose_key_by_its_blend(tmp_path):
    def inside(shots):
        shots["s05"]["actors"][1]["keys"] = [{"at_f": 30, "x": 1800}, {"at_f": 34, "x": 1700}]
        shots["s05"]["actors"][0]["keys"] = [{"at_f": 34, "face": {"mouth": "flat"}}]
    assert schema.check_path(demo_with(tmp_path, inside)).problems == []

    def past(shots):
        shots["s05"]["actors"][1]["keys"] = [{"at_f": 30, "x": 1800}, {"at_f": 40, "x": 1700}]
        shots["s05"]["actors"][0]["keys"] = [{"at_f": 30, "pose": "lean"}]
    found = schema.check_path(demo_with(tmp_path, past)).problems
    assert has(found, "s05.actors[1].keys[1]", "x moves from 30 to 40", "deadpan")
    assert not has(found, "s05.actors[1].keys[0]")
    assert has(found, "s05.actors[0].keys[0]", "pose moves from 30 to 39", "deadpan")


def test_hands_are_a_face_value_on_actors_and_keys(tmp_path):
    def edit(shots):
        actor = shots["s01"]["actors"][0]
        actor["face"]["hands"] = "claw"
        actor["keys"] = [{"at_f": 10, "face": {"hands": "talons"}}, {"at_f": 20, "face": {"hands": "point"}}]
    found = schema.check_path(demo_with(tmp_path, edit)).problems
    assert has(found, "s01.actors[0]", "hands", "claw")
    assert has(found, "s01.actors[0].keys[0]", "hands", "talons")
    assert not has(found, "keys[1]")


def test_rig_contact_may_be_null_but_not_malformed(style):
    rig = json.loads((FULL / "rigs" / "mug.rig.json").read_text())
    rig["contact"] = None
    assert schema.validate_rig(rig, style).problems == []
    rig["contact"] = [60]
    assert has(schema.validate_rig(rig, style).problems, "contact")


def test_a_scene_key_sky_stop_over_sky_chroma_after_the_tint_is_a_problem(style):
    hot = json.loads(json.dumps(style))
    hot["deadprint"]["scene_keys"]["golden"]["sky"][0] = "#F2B880"
    f = schema.check_path(FULL, hot)
    assert has(f.problems, "scene key golden", "sky[0] #F2B880", "0.107", "sky_chroma_max 0.1")
    assert not has(f.problems, "scene key day_calm")
    assert not has(f.warnings, "sky[0]")


@pytest.mark.parametrize("root", [DEMO, FULL, REPO / "formats" / "cartoon" / "style-frames"], ids=["demo", "full", "style-frames"])
def test_no_committed_episode_has_a_sky_stop_over_sky_chroma(root):
    f = schema.check_path(root / "episode.json")
    assert not has(f.problems + f.warnings, "sky_chroma_max")
