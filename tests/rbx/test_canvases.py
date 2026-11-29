import json
from pathlib import Path

FORMATS = Path(__file__).resolve().parents[2] / "formats"


def test_roblox_family_finals_are_twice_the_canvas_and_previews_keep_it():
    for fmt, size in (("roblox-family", (2160, 3840)), ("roblox-family-long", (3840, 2160))):
        style = json.loads((FORMATS / fmt / "style.json").read_text(encoding="utf-8"))
        canvas, canvases = style["canvas"], style["canvases"]
        assert canvases["final"]["scale"] == 2 and canvases["preview"]["scale"] == 1, fmt
        assert (canvas["width"] * 2, canvas["height"] * 2) == size, fmt
