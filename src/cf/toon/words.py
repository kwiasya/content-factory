"""Word times of every voiced Line, from its fitted WAV and its text (``python -m cf.toon words``).

``<episode folder>/vo/words.json`` (``cf-toon-words/1``): ``{schema, episode, fps, aligner, lines: {<line id>:
{file, text_sha, words: [{w, at_f, end_f}]}}}``. Frames count from the start of the Line's file. ``file`` is the
Line's ``vo`` exactly as episode.json writes it, ``text_sha`` is ``schema.text_sha`` of its text; an entry that no
longer matches either is stale and is aligned again. ``schema.resolve_anchors`` reads this file (``docs/toon-vo.md``).
"""

from __future__ import annotations

import json
import math
import os
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from cf.toon import schema

SCHEMA = "cf-toon-words/1"
LANGUAGE = "en"


class WordsError(Exception):
    """A run that cannot start; the message is one line."""


class Aligner(Protocol):
    name: str

    def align(self, wav: Path, text: str) -> list[tuple[str, float, float]]: ...


class StableAligner:
    """stable-ts ``align`` on the CPU, through ``cf.metrics.speech.Transcriber`` (its model and weights)."""

    def __init__(self, language: str = LANGUAGE):
        from cf.metrics import speech

        self._tr = speech.Transcriber(lang=language)
        v = self._tr.versions()
        self.name = f"stable-ts {v['stable-ts']} whisper {v['whisper_model']} {self._tr.device}"

    def align(self, wav: Path, text: str) -> list[tuple[str, float, float]]:
        return self._tr.align(wav, text)


def words_path(toon: Path) -> Path:
    return Path(toon) / "vo" / "words.json"


def line_file(base: Path, vo: str) -> str:
    return os.path.normpath((Path(base) / vo).absolute())


def _frame(s: float, fps: int) -> int:
    return math.floor(s * fps + 0.5)


def to_frames(aligned: list[tuple[str, float, float]], fps: int) -> list[dict]:
    out = []
    for w, start, end in aligned:
        at = _frame(start, fps)
        out.append({"w": w.strip(), "at_f": at, "end_f": max(at + 1, _frame(end, fps))})
    return out


def check(lid: str, text: str, aligned: list[tuple[str, float, float]]) -> str | None:
    want = len(schema.normalize_text(text).split())
    got = [w for w in aligned if w[0].strip()]
    if len(got) != want:
        return f"{lid}: failed: aligned {len(got)} words, the text has {want}"
    for (w0, s0, _), (w1, s1, e1) in zip([(None, -math.inf, None), *got], got):
        if s1 < s0 or e1 < s1:
            return f"{lid}: failed: word times not monotonic at {w1.strip()!r}"
    return None


def _lines(ep: dict) -> list[tuple[str, dict]]:
    return [(f"{shot['id']}.l{n}", data) for _, shot in schema.iter_shots(ep)
            for n, data in enumerate(shot.get("lines") or [], 1)]


def _read(path: Path) -> dict:
    try:
        doc = schema.read_json(path)
    except schema.EpisodeError:
        return {}
    return doc.get("lines") or {} if isinstance(doc, dict) and doc.get("schema") == SCHEMA else {}


def _fresh(entry: dict | None, file: str, sha: str) -> bool:
    return isinstance(entry, dict) and entry.get("file") == file and entry.get("text_sha") == sha


def stale(path: Path | str) -> list[str]:
    """Ids of the voiced Lines whose words.json entry is missing or no longer matches their file or text."""
    ep_path = schema.episode_path(path)
    ep = schema.read_json(ep_path)
    entries = _read(words_path(ep_path.parent))
    return [lid for lid, data in _lines(ep) if data.get("vo") and
            not _fresh(entries.get(lid), data["vo"], schema.text_sha(data["text"]))]


def run(path: Path | str, *, only: list[str] | None = None, aligner: Aligner | None = None,
        out: Callable[[str], None] = print, factory: Callable[[], Aligner] = StableAligner) -> int:
    """Align the voiced Lines whose entry is missing or stale; 0 when all pass, 1 on a failed Line, 2 when the
    run cannot start. ``factory`` makes the aligner only when one is needed."""
    try:
        ep_path = schema.episode_path(path)
        ep = schema.read_json(ep_path)
    except schema.EpisodeError as e:
        out(str(e))
        return 2
    toon, fps = ep_path.parent, ep["fps"]
    lines = _lines(ep)
    ids = {lid for lid, _ in lines}
    if only:
        unknown = sorted(set(only) - ids)
        if unknown:
            out(f"--only: unknown lines {', '.join(unknown)}")
            return 2
    target = words_path(toon)
    old = _read(target)
    entries = {lid: e for lid, e in old.items() if lid in ids}
    aligner_name = None
    failed = 0
    for lid, data in lines:
        if only and lid not in only:
            continue
        if not data.get("vo"):
            entries.pop(lid, None)
            out(f"{lid:10} no vo     -")
            continue
        sha = schema.text_sha(data["text"])
        if _fresh(entries.get(lid), data["vo"], sha):
            out(f"{lid:10} cached   {len(entries[lid]['words'])} words")
            continue
        if aligner is None:
            aligner = factory()
        aligner_name = aligner.name
        aligned = aligner.align(Path(line_file(toon, data["vo"])), schema.normalize_text(data["text"]))
        problem = check(lid, data["text"], aligned)
        if problem:
            entries.pop(lid, None)
            failed += 1
            out(problem)
            continue
        entries[lid] = {"file": data["vo"], "text_sha": sha, "words": to_frames(aligned, fps)}
        out(f"{lid:10} new      {len(aligned)} words")
    try:
        prev = schema.read_json(target)
    except schema.EpisodeError:
        prev = {}
    name = aligner_name or (prev.get("aligner") if isinstance(prev, dict) else None)
    doc = {"schema": SCHEMA, "episode": ep.get("id"), "fps": fps, "aligner": name,
           "lines": {lid: entries[lid] for lid, _ in lines if lid in entries}}
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(target)
    out(f"{len(doc['lines'])} lines in {target}, {failed} failed")
    return 1 if failed else 0
