"""Deadprint style tokens (``formats/cartoon/style.json``): colour names to hex, hold formulas, timing."""

from __future__ import annotations

import json
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_STYLE = REPO_ROOT / "formats" / "cartoon" / "style.json"

HYPE_WORDS: tuple[str, ...] = ()

NEUTRALS = ("paper", "paper_shade", "ink", "ink_soft")

_MAX_FORMULA = re.compile(r"^\s*max\(\s*(\d+)\s*,\s*(\d+)\s*\*\s*words\s*\)\s*$")
_SUM_FORMULA = re.compile(r"^\s*(\d+)\s*\+\s*(\d+)\s*\*\s*words\s*$")


class TokenError(ValueError):
    """A token name or formula the style does not define."""


def load_style(path: Path | None = None) -> dict:
    return json.loads(Path(path or DEFAULT_STYLE).read_text(encoding="utf-8"))


def _dp(style: dict) -> dict:
    try:
        return style["deadprint"]
    except (KeyError, TypeError):
        raise TokenError("style has no deadprint section") from None


def cast_ink(style: dict, name: str) -> str:
    color_ = _dp(style)["color"]
    names = color_["cast_ink_names"]
    if name not in names:
        raise TokenError(f"unknown cast ink {name!r} (have {names})")
    return color_["cast_inks"][names.index(name)]


def semantic(style: dict, name: str) -> str:
    table = _dp(style)["color"]["semantic"]
    if name not in table:
        raise TokenError(f"unknown semantic ink {name!r} (have {sorted(table)})")
    return table[name]


def is_fill_only(style: dict, name: str) -> bool:
    color_ = _dp(style)["color"]
    try:
        hex_ = cast_ink(style, name)
    except TokenError:
        return False
    return hex_ in color_["fill_only"]


def _skin(style: dict, name: str | None) -> dict:
    for tone in _dp(style)["color"]["character_palette"]["skin"]:
        if tone["name"] == name:
            return tone
    raise TokenError(f"unknown skin tone {name!r}")


def color(style: dict, token: str, *, rig_palette: dict | None = None, scene_key: str | None = None) -> str:
    color_ = _dp(style)["color"]
    palette = color_["character_palette"]
    if token in NEUTRALS:
        return color_[token]
    if token in color_["semantic"]:
        return color_["semantic"][token]
    if token in color_["cast_ink_names"]:
        return cast_ink(style, token)
    if token == "eye_white":
        return palette["eye_white"]
    if token.startswith("civilian."):
        name = token.split(".", 1)[1]
        if name not in palette["civilian_costume"]:
            raise TokenError(f"unknown civilian colour {name!r}")
        return palette["civilian_costume"][name]
    if token == "haze":
        keys = _dp(style)["scene_keys"]
        if scene_key not in keys or "haze" not in keys[scene_key]:
            raise TokenError(f"haze needs a scene key with a haze colour, got {scene_key!r}")
        return keys[scene_key]["haze"]
    if token in ("skin", "skin.shade", "hair", "cast") or token.startswith("costume."):
        if rig_palette is None:
            raise TokenError(f"{token!r} needs a rig palette")
        if token == "skin":
            return _skin(style, rig_palette.get("skin"))["base"]
        if token == "skin.shade":
            return _skin(style, rig_palette.get("skin"))["shade"]
        if token == "hair":
            hair = palette["hair"].get(rig_palette.get("hair"))
            if hair is None:
                raise TokenError(f"unknown hair colour {rig_palette.get('hair')!r}")
            return hair["color"]
        if token == "cast":
            if not rig_palette.get("cast_ink"):
                raise TokenError("'cast' needs a rig with a cast_ink")
            return cast_ink(style, rig_palette["cast_ink"])
        name = token.split(".", 1)[1]
        if name not in (rig_palette.get("costume") or []):
            raise TokenError(f"costume colour {name!r} is not in the rig palette")
        if name not in palette["civilian_costume"]:
            raise TokenError(f"unknown costume colour {name!r}")
        return palette["civilian_costume"][name]
    raise TokenError(f"unknown colour token {token!r}")


def _hold(style: dict, name: str, words: int) -> int:
    formula = timing(style, name)
    if not isinstance(formula, str):
        raise TokenError(f"timing_f.{name} is not a formula: {formula!r}")
    m = _MAX_FORMULA.match(formula)
    if m:
        return max(int(m.group(1)), int(m.group(2)) * words)
    m = _SUM_FORMULA.match(formula)
    if m:
        return int(m.group(1)) + int(m.group(2)) * words
    raise TokenError(f"timing_f.{name}: cannot parse {formula!r} (want 'max(a, b*words)' or 'a + b*words')")


def caption_hold(style: dict, words: int) -> int:
    return _hold(style, "caption_hold", words)


def card_hold(style: dict, words: int) -> int:
    return _hold(style, "card_hold", words)


def timing(style: dict, name: str) -> int | float | list:
    table = _dp(style).get("timing_f") or {}
    if name not in table:
        raise TokenError(f"unknown timing token {name!r}")
    return table[name]
