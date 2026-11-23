"""YouTube chapters: stamps from GameLong props (or an explicit list) and YouTube's rules for them.

From props: the first part at 0:00, then every part with a card at ``floor(card_f / fps)``; parts without a card
(a recap, the outro) sit inside the chapter before them. Rules: first at 0:00, at least 3, strictly ascending, each at
least 10 s, the last at least 10 s before the video's end, every key titled.
"""
from __future__ import annotations

import json
import math
from itertools import pairwise
from pathlib import Path

from cf.youtube.spec import Problem, resolve

MIN_COUNT = 3
MIN_S = 10


def format_ts(s: int) -> str:
    """``M:SS``; ``H:MM:SS`` from one hour."""
    h, rest = divmod(int(s), 3600)
    m, sec = divmod(rest, 60)
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"


def chapters_from_props(props: dict, fps: float, first: str | None = None) -> list[tuple[int, str]]:
    parts = sorted(props.get("parts") or [], key=lambda p: p.get("order", 0))
    if not parts:
        return []
    first = first or parts[0]["key"]
    out = [(0, first)]
    for p in parts:
        if p["key"] != first and p.get("card_f") is not None:
            out.append((math.floor(p["card_f"] / fps), p["key"]))
    return out


def from_spec(video_dir: Path, spec: dict, fps: float) -> list[tuple[int, str]]:
    """The chapter stamps the spec names: ``chapters.props`` or ``chapters.list``; [] for a Short."""
    ch = spec.get("chapters")
    if not isinstance(ch, dict):
        return []
    if "list" in ch:
        return [(math.floor(c["at_s"]), c["key"]) for c in ch["list"]]
    props = json.loads(resolve(video_dir, ch["props"]).read_text())
    return chapters_from_props(props, fps, ch.get("first"))


def problems(chs: list[tuple[int, str]], end_s: float | None) -> list[Problem]:
    out: list[Problem] = []
    if len(chs) < MIN_COUNT:
        out.append(Problem("chapters", f"{len(chs)} chapters; YouTube needs at least {MIN_COUNT}"))
    if chs and chs[0][0] != 0:
        out.append(Problem("chapters", f"the first chapter {chs[0][1]!r} starts at {format_ts(chs[0][0])}, not 0:00"))
    for (a, ka), (b, kb) in pairwise(chs):
        if b <= a:
            out.append(Problem("chapters", f"{kb!r} at {format_ts(b)} does not come after {ka!r} at {format_ts(a)}"))
        elif b - a < MIN_S:
            out.append(Problem("chapters", f"{ka!r} runs {b - a} s until {kb!r}; each chapter needs at least {MIN_S} s"))
    if chs and end_s is not None and end_s - chs[-1][0] < MIN_S:
        out.append(Problem("chapters", f"the last chapter {chs[-1][1]!r} runs {end_s - chs[-1][0]:.1f} s; "
                                       f"each chapter needs at least {MIN_S} s"))
    return out


def lines(chs: list[tuple[int, str]], titles: dict[str, str]) -> list[str]:
    return [f"{format_ts(s)} {titles[k]}" for s, k in chs]
