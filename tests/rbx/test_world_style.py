import json
from pathlib import Path

from cf.rbx import episode as ep

FORMATS = Path(__file__).resolve().parents[2] / "formats"


def style(fmt):
    return json.loads((FORMATS / fmt / "style.json").read_text(encoding="utf-8"))


def test_world_style_shares_layout():
    world, family = style("roblox-world"), style("roblox-family")
    for key in ("layout_full", "safe_zone", "fonts", "color", "watermark"):
        assert world[key] == family[key], key


def test_world_style_tokens():
    world = style("roblox-world")
    assert world["canvas"] == {"width": 1080, "height": 1920, "fps": 30}
    assert world["canvases"] == {"preview": {"scale": 1}, "test": {"scale": 1}, "final": {"scale": 2}}
    assert ep.pacing("roblox-world") == {"length_s": (50, 55), "median_shot_s": (0.9, 1.2), "max_hold_s": 2.5,
                                         "opening_camera": None}
    assert world["narration"] == {"pre_roll_f": 2, "post_roll_f": 4, "gap_f": 4, "word_guard_f": 2}
    assert world["sound"]["allow_loop"] is False
    assert (world["bubble"]["min_dur_f"], world["bubble"]["max_emoji"], world["bubble"]["max_on_screen"]) == (12, 3, 2)
