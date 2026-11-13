import json
from pathlib import Path

import pytest

from cf.toon import tokens

STYLE_PATH = Path(__file__).resolve().parents[1] / "formats" / "cartoon" / "style.json"


@pytest.fixture
def style():
    return tokens.load_style()


def test_semantic_and_cast_tokens_resolve_to_style_hex(style):
    raw = json.loads(STYLE_PATH.read_text())["deadprint"]["color"]
    assert tokens.color(style, "key") == raw["semantic"]["key"]
    assert tokens.color(style, "key") == "#FFD60A"
    assert tokens.color(style, "cobalt") == "#2F5BFF"
    assert tokens.color(style, "ink") == "#1B1730"
    assert tokens.color(style, "paper_shade") == "#E2D6C3"


def test_skin_and_costume_tokens_resolve_through_the_rig_palette(style):
    palette = {"skin": "light", "hair": "brown", "costume": ["olive", "denim"], "cast_ink": None}
    assert tokens.color(style, "skin", rig_palette=palette) == "#EDC1A0"
    assert tokens.color(style, "skin.shade", rig_palette=palette) == "#E5A98A"
    assert tokens.color(style, "hair", rig_palette=palette) == "#6B4A35"
    assert tokens.color(style, "costume.denim", rig_palette=palette) == "#5B7398"
    lead = {"skin": "light_warm", "hair": "brown", "costume": [], "cast_ink": "cobalt"}
    assert tokens.color(style, "cast", rig_palette=lead) == "#2F5BFF"
    assert tokens.color(style, "civilian.plum_grey") == "#4A4560"
    assert tokens.color(style, "haze", scene_key="night") == "#39406A"


def test_caption_hold_is_max_18_and_8_per_word(style):
    assert tokens.caption_hold(style, 1) == 18
    assert tokens.caption_hold(style, 2) == 18
    assert tokens.caption_hold(style, 4) == 32


def test_card_hold_is_24_plus_8_per_word(style):
    assert tokens.card_hold(style, 0) == 24
    assert tokens.card_hold(style, 6) == 72


def test_timing_reads_timing_f(style):
    assert tokens.timing(style, "ink_wipe") == 6
    assert tokens.timing(style, "push_pct") == [4, 40]


def test_motion_limits_are_style_tokens(style):
    dp = {k: {f: x for f, x in v.items() if f != "note"} if isinstance(v, dict) else v
          for k, v in style["deadprint"].items()}
    dp["character"]["idle"].pop("note")
    assert dp["camera"] == {"keys_max": 8, "zoom": [0.7, 2.4], "travel_min": {"zoom_pct": 8, "pan_px": 60}}
    assert dp["planes"]["ground_overlap_max_px"] == 40
    assert dp["character"]["idle"] == {"rot_max_deg": 4, "shift_max_u": 6}
    assert dp["ambient"] == {"entries_max": 16, "nodes_max": 200, "sway_deg_max": 8,
                             "drift": {"wobble_period_f": [45, 90], "twinkle_period_f": 36},
                             "flock": {"stagger_f": 2, "bob_period_f": 12}}


def test_unknown_token_and_unparsable_formula_raise_token_error(style):
    with pytest.raises(tokens.TokenError):
        tokens.color(style, "chartreuse")
    with pytest.raises(tokens.TokenError):
        tokens.color(style, "costume.olive", rig_palette={"skin": "light", "costume": ["denim"]})
    with pytest.raises(tokens.TokenError):
        tokens.color(style, "skin")
    with pytest.raises(tokens.TokenError):
        tokens.timing(style, "nope")
    broken = json.loads(json.dumps(style))
    broken["deadprint"]["timing_f"]["caption_hold"] = "__import__('os').getcwd()"
    with pytest.raises(tokens.TokenError):
        tokens.caption_hold(broken, 3)
    broken["deadprint"]["timing_f"]["card_hold"] = "24 * words + 8"
    with pytest.raises(tokens.TokenError):
        tokens.card_hold(broken, 3)


def test_oklch_of_pure_red_matches_the_reference_values():
    lightness, chroma, hue = tokens.oklch("#FF0000")
    assert lightness == pytest.approx(0.62796, abs=1e-4)
    assert chroma == pytest.approx(0.25768, abs=1e-4)
    assert hue == pytest.approx(29.234, abs=1e-2)
    assert tokens.oklch("#FFFFFF")[1] == pytest.approx(0, abs=1e-4)


def test_cast_dark_is_the_cast_ink_mixed_toward_ink(style):
    lead = {"skin": "light_warm", "hair": "brown", "costume": [], "cast_ink": "cobalt"}
    assert tokens.color(style, "cast.dark", rig_palette=lead) == "#2741B0"
    with pytest.raises(tokens.TokenError):
        tokens.color(style, "cast.dark", rig_palette={"skin": "light", "cast_ink": None})


def test_world_names_resolve_through_the_location_palette(style):
    palette = {"wall": "#C8BFA8"}
    assert tokens.color(style, "world.wall", location_palette=palette) == "#C8BFA8"
    with pytest.raises(tokens.TokenError, match="roof"):
        tokens.color(style, "world.roof", location_palette=palette)
    with pytest.raises(tokens.TokenError):
        tokens.color(style, "world.wall")


def test_mix_rounds_each_channel_like_the_approved_page():
    assert tokens.mix("#2F5BFF", "#1B1730", 0.38) == "#2741B0"
    assert tokens.mix("#F4ECDD", "#2F5BFF", 0) == "#F4ECDD"
