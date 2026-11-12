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
