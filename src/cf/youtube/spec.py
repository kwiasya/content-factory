"""``publish.json`` (``cf-youtube/1``): the one source of a Video's YouTube upload texts and files.

Paths are relative to the Video folder or absolute. ``srt: false`` and ``dubs: {}`` are explicit waivers; a missing
key is a problem, so the EN SRT cannot be skipped by accident. ``srt`` names the EN SRT as ``srt.en`` and may name one
SRT per other language that has texts in ``languages``; ``srt.names`` maps speakers for every language.
``auto_dub`` lists the languages whose audio is YouTube's own auto-dub: they have texts but no dub of ours.
``chapters: false`` marks a Short. The optional ``upload`` block holds the Studio values that are not texts or
files (``docs/youtube-upload.md``). ``docs/youtube.md``.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

SCHEMA = "cf-youtube/1"
REQUIRED = ("video", "master", "srt", "dubs", "covers", "chapters", "languages")
UPLOAD_STRINGS = ("game", "recording_date", "location", "related_video", "pinned_comment")
UPLOAD_LISTS = ("tags", "playlists", "cards")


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


def auto_dub_langs(spec: dict) -> list[str]:
    """The languages whose audio is YouTube's auto-dub, sorted; [] when ``auto_dub`` is missing or malformed."""
    ad = spec.get("auto_dub")
    if not isinstance(ad, list) or not all(isinstance(x, str) for x in ad):
        return []
    return sorted(ad)


def text_langs(spec: dict) -> list[str]:
    """The languages with texts, the master first, then the others in order."""
    master = spec["master"]
    return [master, *sorted(k for k in spec["languages"] if k != master)]


def upload_problems(spec: dict) -> list[Problem]:
    """The shape of the optional ``upload`` block."""
    up = spec.get("upload", {})
    if not isinstance(up, dict):
        return [Problem("upload", "must be an object")]
    out = [Problem(f"upload.{k}", "unknown key") for k in sorted(up)
           if k not in (*UPLOAD_STRINGS, *UPLOAD_LISTS, "end_screen", "ab_titles")]
    for k in UPLOAD_STRINGS:
        if k in up and not (isinstance(up[k], str) and up[k].strip()):
            out.append(Problem(f"upload.{k}", "must be a non-empty string"))
    for k in UPLOAD_LISTS:
        if k in up and not (isinstance(up[k], list) and all(isinstance(x, str) and x.strip() for x in up[k])):
            out.append(Problem(f"upload.{k}", "must be a list of non-empty strings"))
    if "ab_titles" in up:
        ab = up["ab_titles"]
        if not (isinstance(ab, list) and 2 <= len(ab) <= 3
                and all(isinstance(x, str) and x.strip() and len(x) <= 100 and "<" not in x and ">" not in x
                        for x in ab)):
            out.append(Problem("upload.ab_titles", "must be a list of 2–3 titles, each 1–100 characters "
                                                   "without < or >"))
        else:
            title = ((spec.get("languages") or {}).get(spec.get("master")) or {}).get("title")
            if not isinstance(title, str) or ab[0].strip() != title.strip():
                out.append(Problem("upload.ab_titles", "the first must equal the master language's title"))
            if len({x.strip().casefold() for x in ab}) < len(ab):
                out.append(Problem("upload.ab_titles", "duplicate titles (ignoring case and outer spaces)"))
            by_lang = covers(spec)
            master_covers = by_lang.get(None, by_lang.get(spec.get("master"), []))
            if isinstance(master_covers, list) and len(master_covers) > 1 and len(master_covers) != len(ab):
                out.append(Problem("upload.ab_titles", f"{len(ab)} titles but {len(master_covers)} covers in the "
                                                       "master language; Studio pairs title i with cover i, so "
                                                       "the counts must match"))
    es = up.get("end_screen")
    if es is not None:
        start = es.get("start_s") if isinstance(es, dict) else None
        els = es.get("elements", []) if isinstance(es, dict) else None
        if (not isinstance(start, (int, float)) or isinstance(start, bool) or start < 0
                or not isinstance(els, list) or not all(isinstance(x, str) for x in els)
                or set(es) - {"start_s", "elements"}):
            out.append(Problem("upload.end_screen", "must be {start_s: seconds, elements: [text, …]} "
                                                    "(elements optional)"))
    return out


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
    out.extend(upload_problems(spec))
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
    ad = spec.get("auto_dub", [])
    if not (isinstance(ad, list) and all(isinstance(x, str) and x for x in ad) and len(set(ad)) == len(ad)):
        out.append(Problem("auto_dub", "must be a list of languages whose audio is YouTube's auto-dub"))
    langs = spec["languages"]
    if not isinstance(langs, dict):
        return out + [Problem("languages", "must be an object of language → texts")]
    for lang in srt_langs(spec):
        if lang not in langs:
            out.append(Problem(f"srt.{lang}", "no texts for this language in languages"))
    master = spec["master"]
    if master not in langs:
        out.append(Problem("languages", f"the master language {master!r} is missing"))
    for lang in auto_dub_langs(spec):
        if lang == master:
            out.append(Problem(f"auto_dub.{lang}", "the master language has no dub"))
        elif isinstance(spec["dubs"], dict) and lang in spec["dubs"]:
            out.append(Problem(f"auto_dub.{lang}", "also has a dub in dubs; a language takes our dub or YouTube's "
                                                   "auto-dub, not both"))
        elif lang not in langs:
            out.append(Problem(f"auto_dub.{lang}", "no texts for this language in languages"))
    if isinstance(spec["dubs"], dict):
        want = {master, *spec["dubs"], *auto_dub_langs(spec)}
        for lang in sorted(want - set(langs)):
            out.append(Problem("languages", f"{lang!r} has a dub but no texts"))
        for lang in sorted(set(langs) - want):
            out.append(Problem("languages", f"{lang!r} has texts but no dub (list it in auto_dub when YouTube's "
                                                 "auto-dub is its audio)"))
    return out
