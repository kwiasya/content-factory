"""The YouTube Studio field registry: every field the upload sets, in order, and where each value comes from.

One registry feeds both the staged checklist (``cf.publish`` howto) and the ``/upload-youtube`` skill
(``cf.youtube fields``). Sources: ``publish.json`` (texts, files, the ``upload`` block), ``video.json``, the channel
defaults ``<CF_LOCAL_ROOT>/channels/<channel>/youtube.json`` (``cf-youtube-channel/1``), fixed rules, the author.
Phases: A the upload wizard (Private only), B after processing, C going public on a separate command.
``docs/youtube-upload.md``.
"""
from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from cf import publish as pub
from cf.youtube import spec as sp
from cf.youtube.spec import Problem

CHANNEL_SCHEMA = "cf-youtube-channel/1"
TAGS_MAX = 500
RULE = "rule"


@dataclass(frozen=True)
class Field:
    key: str
    phase: str
    page: str
    label: str
    applies: str


@dataclass(frozen=True)
class Row:
    field: Field
    value: str | None
    source: str
    missing: str | None = None


@dataclass(frozen=True)
class Language:
    lang: str
    text: str
    srt: str | None
    dub: str | None
    covers: list[str]


def _f(key: str, page: str, label: str, applies: str = "all") -> Field:
    return Field(key, key[0], page, label, applies)


FIELDS = (
    _f("A0", "Upload", "Select files"),
    _f("A1", "Details", "Title"),
    _f("A2", "Details", "Title A/B test"),
    _f("A3", "Details", "Description"),
    _f("A4", "Details", "Thumbnail"),
    _f("A5", "Details", "Playlists"),
    _f("A6", "Details", "Audience: made for kids"),
    _f("A7", "Details", "Age restriction"),
    _f("A8", "Show more", "Paid promotion"),
    _f("A9", "Show more", "Brand partnerships"),
    _f("A10", "Show more", "Altered or synthetic content"),
    _f("A11", "Show more", "Collaborators"),
    _f("A12", "Show more", "Allow automatic chapters", "long"),
    _f("A13", "Show more", "Allow automatic places"),
    _f("A14", "Show more", "Allow automatic concepts"),
    _f("A15", "Show more", "Tags"),
    _f("A16", "Show more", "Video language"),
    _f("A17", "Show more", "Title and description language"),
    _f("A18", "Show more", "Caption certification"),
    _f("A19", "Show more", "Recording date and location"),
    _f("A20", "Show more", "License"),
    _f("A21", "Show more", "Allow embedding"),
    _f("A22", "Show more", "Publish to subscriptions feed and notify subscribers"),
    _f("A23", "Show more", "Remixing"),
    _f("A24", "Show more", "Category"),
    _f("A25", "Show more", "Game title"),
    _f("A26", "Show more", "Comments"),
    _f("A27", "Show more", "Show how many viewers like this video"),
    _f("A28", "Show more", "Related video", "short"),
    _f("A29", "Video elements", "Add subtitles: upload file, with timing"),
    _f("A30", "Video elements", "Add an end screen", "long"),
    _f("A31", "Video elements", "Add cards", "long"),
    _f("A32", "Checks", "Copyright and ad suitability"),
    _f("A33", "Visibility", "Save or publish"),
    _f("B1", "Video details", "Read back every A field"),
    _f("B2", "Languages", "Title & description"),
    _f("B3", "Languages", "Subtitles"),
    _f("B4", "Languages", "Audio (dub)"),
    _f("B5", "Languages", "Localized thumbnail", "long"),
    _f("B6", "Languages", "Languages table screenshot"),
    _f("B7", "Upload log", "video_id"),
    _f("C1", "Visibility", "Public or Schedule"),
    _f("C2", "Details", "Thumbnail Test & compare", "long"),
    _f("C3", "Comments", "Pinned comment"),
    _f("C4", "Upload log", "published_url"),
)


def defaults_path(channel: str) -> Path:
    from cf.research.store import local_root

    return local_root() / "channels" / channel / "youtube.json"


def channel_defaults(channel: str | None) -> dict | None:
    """The channel's upload defaults, or None when the file is missing or not JSON."""
    if not channel:
        return None
    p = defaults_path(channel)
    try:
        return json.loads(p.read_text())
    except (OSError, json.JSONDecodeError):
        return None


def links_block(defaults: dict | None) -> str:
    """The channel's links to the author, appended to the description in every language; "" when not a text."""
    v = (defaults or {}).get("links_block")
    return v.strip() if isinstance(v, str) else ""


def tags_length(tags: list[str]) -> int:
    """Studio's count: the tags joined with commas, a tag with a space counts its quotes."""
    return sum(len(t) + 2 * (" " in t) for t in tags) + max(len(tags) - 1, 0)


def tags(spec: dict, defaults: dict) -> list[str]:
    out, seen = [], set()
    for t in [*defaults.get("default_tags", []), *(spec.get("upload") or {}).get("tags", [])]:
        if t.lower() not in seen:
            seen.add(t.lower())
            out.append(t)
    return out


def _stamp(s: float) -> str:
    s = int(s)
    h, m = divmod(s // 60, 60)
    return f"{h}:{m:02d}:{s % 60:02d}" if h else f"{m}:{s % 60:02d}"


def _yes(v: bool) -> str:
    return "Yes" if v else "No"


def _on(v: bool) -> str:
    return "on" if v else "off"


def _list(v: list[str]) -> str:
    return ", ".join(v) if v else "none"


def languages(video_dir: Path, spec: dict) -> list[Language]:
    """Each language with texts, the master first: its staged text, SRT, dub and own covers."""
    by: dict[tuple[str, str | None], list[str]] = {}
    for _, dst, kind, lang in pub.youtube_files(video_dir, spec):
        by.setdefault((kind, lang), []).append(dst)
    return [Language(lang, pub.text_name(spec, lang), (by.get(("srt", lang)) or [None])[0],
                     (by.get(("dubs", lang)) or [None])[0], by.get(("covers", lang), []))
            for lang in sp.text_langs(spec)]


def resolve(video_dir: Path, spec: dict, channel_defaults: dict | None) -> list[Row]:
    """Each field that applies to this Video (a long or a Short), with its value and source, or what is missing."""
    video_dir = Path(video_dir)
    short = sp.is_short(spec)
    up = spec.get("upload") or {}
    video = sp.video_json(video_dir)
    master = spec["master"]
    files = pub.youtube_files(video_dir, spec)
    staged = {kind: [dst for _, dst, k, _ in files if k == kind] for kind in ("video", "srt")}
    shared = [dst for _, dst, k, lang in files if k == "covers" and lang in (None, master)]
    langs = languages(video_dir, spec)
    others = [x for x in langs if x.lang != master]
    game = up.get("game") or (video.get("game") or {}).get("title")

    def chan(key: str, fmt: Callable = str) -> tuple[str | None, str, str | None]:
        src = f"channel defaults {key}"
        if channel_defaults is None:
            return None, src, "the channel defaults file"
        if key not in channel_defaults:
            return None, src, f"{key} in the channel defaults"
        return fmt(channel_defaults[key]), src, None

    def end_screen() -> tuple[str | None, str, str | None]:
        es = up.get("end_screen")
        if not es:
            return None, "publish.json upload.end_screen", "upload.end_screen.start_s in publish.json"
        els = es.get("elements")
        if not els:
            v, _, miss = chan("end_screen_elements", "; ".join)
            if miss:
                return None, "publish.json upload.end_screen + channel defaults", miss
            return (f"from {_stamp(es['start_s'])}: {v}",
                    "publish.json upload.end_screen.start_s + channel defaults end_screen_elements", None)
        return f"from {_stamp(es['start_s'])}: {'; '.join(els)}", "publish.json upload.end_screen", None

    def description() -> tuple[str | None, str, str | None]:
        src = "publish.json languages + channel defaults links_block"
        if channel_defaults is None:
            return None, src, "the channel defaults file"
        if not links_block(channel_defaults):
            return None, src, "links_block (the author's links, a text) in the channel defaults"
        return f"«Описание» from {pub.text_name(spec, master)} (description, links_block, hashtags)", src, None

    def playlists() -> tuple[str | None, str, str | None]:
        src = "channel defaults playlists + publish.json upload.playlists"
        if channel_defaults is None:
            return None, src, "the channel defaults file"
        if not channel_defaults.get("playlists"):
            return None, src, "playlists (the channel's series playlist) in the channel defaults"
        found = list(dict.fromkeys([*channel_defaults["playlists"], *up.get("playlists", [])]))
        return _list(found), src, None

    def tag_row() -> tuple[str | None, str, str | None]:
        if channel_defaults is None or "default_tags" not in channel_defaults:
            return None, "channel defaults default_tags + publish.json upload.tags", (
                "default_tags in the channel defaults" if channel_defaults is not None else "the channel defaults file")
        return ", ".join(tags(spec, channel_defaults)), "channel defaults default_tags + publish.json upload.tags", None

    def thumbnail() -> tuple[str | None, str, str | None]:
        if shared:
            v = shared[0] + (" (if Studio offers a thumbnail for a Short; else skip: not offered)" if short else "")
            return v, "publish.json covers", None
        if short:
            return "skip: no cover (a Short takes a frame)", "publish.json covers", None
        return None, "publish.json covers", "a cover in publish.json covers"

    def per_lang(attr: str, none: str) -> str:
        found = [f"{x.lang.upper()} — {getattr(x, attr)}" for x in others if getattr(x, attr)]
        return "; ".join(found) if found else none

    lang_texts = ("; ".join(f"{x.lang.upper()} — {x.text} (+ links_block)" for x in others)
                  or "none: only the master language")
    no_subs = [x.lang.upper() for x in others if not x.srt]
    subs = "; ".join(x for x in (per_lang("srt", ""), f"no subtitles: {', '.join(no_subs)}" if no_subs else "") if x)
    if spec.get("srt") is False or not subs:
        subs = "skip: srt: false" if spec.get("srt") is False else "none: only the master language"
    dubs = ("skip: dubs: {}" if spec.get("dubs") == {}
            else "remove the auto-dub first; " + per_lang("dub", "none"))
    covers_ab = (", ".join(shared) if len(shared) > 1 else "skip: fewer than 2 covers")
    values: dict[str, Callable[[], tuple[str | None, str, str | None]]] = {
        "A0": lambda: (staged["video"][0], "publish.json video", None),
        "A1": lambda: (spec["languages"][master]["title"].strip(), "publish.json languages.<master>.title", None),
        "A2": lambda: ("skip: not offered on Private", RULE, None),
        "A3": description,
        "A4": thumbnail,
        "A5": playlists,
        "A6": lambda: ("No, it's not made for kids", RULE, None),
        "A7": lambda: chan("age_restriction", lambda v: "Yes, restrict to over 18" if v else "No"),
        "A8": lambda: chan("paid_promotion", _yes),
        "A9": lambda: ("untouched", RULE, None),
        "A10": lambda: ("No", RULE, None),
        "A11": lambda: chan("collaborators", _list),
        "A12": lambda: chan("auto_chapters", _on),
        "A13": lambda: chan("auto_places", _on),
        "A14": lambda: chan("auto_concepts", _on),
        "A15": tag_row,
        "A16": lambda: (master.upper(), "publish.json master", None),
        "A17": lambda: (master.upper(), "publish.json master", None),
        "A18": lambda: chan("caption_certification"),
        "A19": lambda: ("; ".join(x for x in (up.get("recording_date"), up.get("location")) if x) or "none",
                        "publish.json upload.recording_date, upload.location", None),
        "A20": lambda: chan("license"),
        "A21": lambda: chan("embedding", _on),
        "A22": lambda: chan("notify_subscribers", _on),
        "A23": lambda: chan("remixing"),
        "A24": lambda: chan("category"),
        "A25": lambda: (game, "publish.json upload.game" if up.get("game") else "video.json game.title",
                        None if game else "upload.game in publish.json or game.title in video.json"),
        "A26": lambda: chan("comments"),
        "A27": lambda: chan("show_likes", _on),
        "A28": lambda: (up.get("related_video") or "none", "publish.json upload.related_video", None),
        "A29": lambda: (staged["srt"][0] if staged["srt"] else "skip: srt: false",
                        "publish.json srt.en", None),
        "A30": end_screen,
        "A31": lambda: (_list(up.get("cards", [])), "publish.json upload.cards", None),
        "A32": lambda: ("wait for the checks, screenshot, record copyright and ad results; stop on a claim",
                        RULE, None),
        "A33": lambda: ("Private → Save (never Public or Schedule in phases A and B)", RULE, None),
        "B1": lambda: ("every A field on Video details; fix it or report it", RULE, None),
        "B2": lambda: (lang_texts, "publish.json languages + channel defaults links_block", None),
        "B3": lambda: (subs, "publish.json srt", None),
        "B4": lambda: (dubs, "publish.json dubs", None),
        "B5": lambda: (per_lang("covers", "none: one cover set") if not isinstance(spec.get("covers"), list)
                       else "none: one cover set", "publish.json covers.<lang>", None),
        "B6": lambda: ("screenshot of the Languages table", RULE, None),
        "B7": lambda: ("upload/youtube.json and video.json youtube.video_id", RULE, None),
        "C1": lambda: ("Public or Schedule, as the author says", "author", None),
        "C2": lambda: (covers_ab, "publish.json covers", None),
        "C3": lambda: (up.get("pinned_comment") or "none", "publish.json upload.pinned_comment", None),
        "C4": lambda: ("record published_url in upload/youtube.json; link it from the previous video", RULE, None),
    }
    out = []
    for f in FIELDS:
        if f.applies == ("long" if short else "short"):
            continue
        value, source, missing = values[f.key]()
        out.append(Row(f, None if missing else value, source, missing))
    return out


def line(r: Row) -> str:
    """One checklist or ``fields`` line: key, page → label → value, then the source."""
    value = f"unresolved: needs {r.missing}" if r.missing else r.value
    return f"{r.field.key} {r.field.page} → {r.field.label} → {value} [{r.source}]"


def problems(video_dir: Path, spec: dict) -> list[Problem]:
    """The channel defaults file, every unresolved field, the tags, and a Short's end screen or cards."""
    channel = sp.video_json(video_dir).get("channel")
    defaults = channel_defaults(channel)
    out: list[Problem] = []
    if not channel:
        out.append(Problem("channel", "video.json has no channel, so no channel defaults"))
    elif defaults is None:
        out.append(Problem("channel", f"no channel defaults at {defaults_path(channel)}"))
    elif defaults.get("schema") != CHANNEL_SCHEMA:
        out.append(Problem("channel", f"{defaults_path(channel)}: schema must be {CHANNEL_SCHEMA!r}"))
    for r in resolve(video_dir, spec, defaults):
        if r.missing and not (defaults is None and r.missing == "the channel defaults file"):
            out.append(Problem(f"{r.field.key} {r.field.label}", f"unresolved: needs {r.missing}"))
    up = spec.get("upload") or {}
    all_tags = tags(spec, defaults or {})
    hashed = [t for t in all_tags if t.startswith("#")]
    if hashed:
        out.append(Problem("upload.tags", f"tags are written without #: {', '.join(hashed)}"))
    if tags_length(all_tags) > TAGS_MAX:
        out.append(Problem("upload.tags", f"the tags take {tags_length(all_tags)} characters; at most {TAGS_MAX}"))
    if sp.is_short(spec):
        for k in ("end_screen", "cards"):
            if up.get(k):
                out.append(Problem(f"upload.{k}", "a Short has no end screen or cards"))
    return out
