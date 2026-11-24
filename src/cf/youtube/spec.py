"""``publish.json`` (``cf-youtube/1``): the one source of a Video's YouTube upload texts and files.

Paths are relative to the Video folder or absolute. ``srt: false`` and ``dubs: {}`` are explicit waivers; a missing
key is a problem, so the EN SRT cannot be skipped by accident. ``srt`` names the EN SRT as ``srt.en`` and may name one
SRT per other language that has texts in ``languages``; ``srt.names`` maps speakers for every language.
``chapters: false`` marks a Short. ``docs/youtube.md``.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

SCHEMA = "cf-youtube/1"
REQUIRED = ("video", "master", "srt", "dubs", "covers", "chapters", "languages")


@dataclass(frozen=True)
class Problem:
    where: str
    what: str

    def __str__(self) -> str:
        return f"{self.where}: {self.what}"


class SpecError(ValueError):
    """``publish.json`` cannot be read at all."""


def spec_path(video_dir: Path, spec: Path | None = None) -> Path:
    return spec.expanduser() if spec else video_dir / "publish.json"


def load(path: Path) -> dict:
    if not path.exists():
        raise SpecError(f"no spec at {path}")
    try:
        return json.loads(path.read_text())
    except json.JSONDecodeError as e:
        raise SpecError(f"{path}: not JSON ({e})") from e


def video_json(video_dir: Path) -> dict:
    p = video_dir / "video.json"
    return json.loads(p.read_text()) if p.exists() else {}


def resolve(video_dir: Path, rel: str) -> Path:
    p = Path(rel).expanduser()
    return p if p.is_absolute() else video_dir / p


def is_short(spec: dict) -> bool:
    return spec.get("chapters") is False


def name(spec: dict) -> str:
    """The name in Готовые ролики: ``name`` or the master language's title, with ``/`` and ``:`` replaced."""
    raw = spec.get("name") or ((spec.get("languages") or {}).get(spec.get("master")) or {}).get("title") or ""
    return raw.replace("/", "-").replace(":", " -").strip()


def covers(spec: dict) -> dict[str | None, list[str]]:
    """Covers by language; ``None`` holds a list shared by every language."""
    c = spec.get("covers")
    if isinstance(c, list):
        return {None: c}
    return dict(c) if isinstance(c, dict) else {}


def srt_langs(spec: dict) -> list[str]:
    """The languages with an SRT, EN first; [] when ``srt`` is false."""
    srt = spec.get("srt")
    if not isinstance(srt, dict):
        return []
    return ["en", *sorted(k for k in srt if k not in ("en", "names"))]


def problems(spec: dict) -> list[Problem]:
    """Structural problems: schema, required keys and their shapes, languages against dubs."""
    out: list[Problem] = []
    if spec.get("schema") != SCHEMA:
        out.append(Problem("schema", f"must be {SCHEMA!r}, got {spec.get('schema')!r}"))
    for k in REQUIRED:
        if k not in spec:
            waiver = {"srt": " (false waives it)", "dubs": " ({} waives them)"}.get(k, "")
            out.append(Problem(k, f"missing{waiver}"))
    if out:
        return out
    srt = spec["srt"]
    if srt is not False and not (isinstance(srt, dict) and isinstance(srt.get("en"), str)):
        out.append(Problem("srt", "must be false or name the EN SRT as srt.en"))
    elif srt is not False:
        if "names" in srt and not isinstance(srt["names"], dict):
            out.append(Problem("srt.names", "must be an object of speaker key → name"))
        for lang in srt_langs(spec)[1:]:
            if not isinstance(srt[lang], str):
                out.append(Problem(f"srt.{lang}", "must be a path"))
    if not isinstance(spec["dubs"], dict):
        out.append(Problem("dubs", "must be an object of language → dub track ({} for none)"))
    if not isinstance(spec["covers"], (list, dict)):
        out.append(Problem("covers", "must be a list or an object of language → list"))
    ch = spec["chapters"]
    if ch is not False and not (isinstance(ch, dict) and ("props" in ch or "list" in ch)):
        out.append(Problem("chapters", "must be false (a Short), {props: …} or {list: […]}"))
    langs = spec["languages"]
    if not isinstance(langs, dict):
        return out + [Problem("languages", "must be an object of language → texts")]
    for lang in srt_langs(spec):
        if lang not in langs:
            out.append(Problem(f"srt.{lang}", "no texts for this language in languages"))
    master = spec["master"]
    if master not in langs:
        out.append(Problem("languages", f"the master language {master!r} is missing"))
    if isinstance(spec["dubs"], dict):
        want = {master, *spec["dubs"]}
        for lang in sorted(want - set(langs)):
            out.append(Problem("languages", f"{lang!r} has a dub but no texts"))
        for lang in sorted(set(langs) - want):
            out.append(Problem("languages", f"{lang!r} has texts but no dub"))
    return out
