"""The read-only pre-upload check of a Video's ``publish.json`` against its files.

Video: present; a long (chapters set) wider than tall, a Short vertical and at most ``SHORTS_MAX_S``. SRT: each
language's file parses, cues ascend without overlap, at most 2 lines of its profile's width (42 characters; 32 cells
for ja and ko), ends by the video's end. Dubs: each as long as the video
within one frame. Covers: JPEG, 1280×720 or 1080×1920, under 2 MB, at most 3 per language. Chapters and texts per
language, the description counted with the channel's links block. The Studio values present
(``cf.youtube.upload.problems``): the channel defaults file's shape, the tags, no cards, the end screen in the last
5–20 s of a long and none on a Short; fields still to fill in are ``fields``'s gaps, not problems here. ffprobe goes
through ``cf.publish`` so tests can patch it. ``warnings`` is packaging advice (``cf.youtube.packaging``) that never
stops anything.
"""
from __future__ import annotations

from itertools import pairwise
from pathlib import Path

from PIL import Image

from cf import publish as pub
from cf.youtube import chapters, packaging, srt, texts, upload
from cf.youtube import spec as sp
from cf.youtube.spec import Problem

COVER_SIZES = ((1280, 720), (1080, 1920))
COVER_MAX_BYTES = 2_000_000
COVERS_MAX = 3
JPEG_MAGIC = b"\xff\xd8\xff"


def _srt_problems(path: Path, end_s: float, lang: str) -> list[Problem]:
    where, prof = f"srt.{lang} {path.name}", srt.profile(lang)
    limit = f"{prof.max_lines} lines of " + (f"{prof.width} cells (a full-width character is 2)" if prof.wide
                                             else f"{prof.width} characters")
    try:
        cues = srt.parse(path.read_text(encoding="utf-8"))
    except (srt.SrtError, UnicodeDecodeError) as e:
        return [Problem(where, str(e))]
    out: list[Problem] = []
    for c in cues:
        if c.end <= c.start:
            out.append(Problem(where, f"cue {c.line_id} ends before it starts"))
        if len(c.lines) > prof.max_lines or not all(srt.fits(x, prof) for x in c.lines):
            out.append(Problem(where, f"cue {c.line_id} is over {limit}"))
    for a, b in pairwise(cues):
        if b.start < a.end:
            out.append(Problem(where, f"cue {b.line_id} starts before cue {a.line_id} ends"))
    if cues and cues[-1].end > end_s:
        out.append(Problem(where, f"the last cue ends at {cues[-1].end:.3f} s, after the video's end {end_s:.3f} s"))
    return out


def _cover_problems(lang: str | None, paths: list[Path]) -> list[Problem]:
    where = f"covers.{lang}" if lang else "covers"
    out: list[Problem] = []
    if len(paths) > COVERS_MAX:
        out.append(Problem(where, f"{len(paths)} covers; Test & compare takes at most {COVERS_MAX}"))
    for p in paths:
        if not p.is_file():
            out.append(Problem(where, f"{p} does not exist"))
            continue
        with p.open("rb") as f:
            if f.read(3) != JPEG_MAGIC:
                out.append(Problem(where, f"{p.name} is not a JPEG"))
                continue
        with Image.open(p) as im:
            if im.size not in COVER_SIZES:
                out.append(Problem(where, f"{p.name} is {im.size[0]}×{im.size[1]}; 1280×720 or 1080×1920"))
        if p.stat().st_size >= COVER_MAX_BYTES:
            out.append(Problem(where, f"{p.name} is {p.stat().st_size} bytes; under {COVER_MAX_BYTES}"))
    return out


def check(video_dir: Path, spec: dict) -> list[Problem]:
    """Every problem that stops the upload set; [] when it is ready."""
    video_dir = Path(video_dir).expanduser().resolve()
    out = sp.problems(spec)
    if out:
        return out
    fps = float(sp.video_json(video_dir).get("fps") or 30)
    short = sp.is_short(spec)
    video = sp.resolve(video_dir, spec["video"])
    end_s = None
    if not video.is_file():
        out.append(Problem("video", f"{video} does not exist"))
    else:
        end_s = pub._duration_s(video)
        vertical = pub._orientation(video) == "вертикаль"
        if short and not vertical:
            out.append(Problem("video", f"{video.name} is a Short (chapters: false) but not vertical"))
        if not short and vertical:
            out.append(Problem("video", f"{video.name} is a long (chapters set) and must be wider than tall"))
        if short and end_s > pub.SHORTS_MAX_S:
            out.append(Problem("video", f"{video.name} runs {end_s:.1f} s; a Short is at most {pub.SHORTS_MAX_S:g} s"))
    for lang in sp.srt_langs(spec):
        p = sp.resolve(video_dir, spec["srt"][lang])
        if not p.is_file():
            out.append(Problem(f"srt.{lang}", f"{p} does not exist"))
        elif end_s is not None:
            out.extend(_srt_problems(p, end_s, lang))
    for lang, rel in sorted(spec["dubs"].items()):
        p = sp.resolve(video_dir, rel)
        if not p.is_file():
            out.append(Problem(f"dubs.{lang}", f"{p} does not exist"))
        elif end_s is not None:
            d = pub._duration_s(p)
            if abs(d - end_s) >= 1 / fps - 1e-6:
                out.append(Problem(f"dubs.{lang}", f"{p.name} runs {d:.3f} s, the video {end_s:.3f} s; "
                                                    f"they must match within one frame"))
    for lang, rels in sp.covers(spec).items():
        out.extend(_cover_problems(lang, [sp.resolve(video_dir, r) for r in rels]))
    chs = chapters.from_spec(video_dir, spec, fps)
    links = upload.links_block(upload.channel_defaults(sp.video_json(video_dir).get("channel")))
    if not short:
        out.extend(chapters.problems(chs, end_s))
    for lang, block in sorted(spec["languages"].items()):
        titles = block.get("chapters") or {}
        missing = [k for _, k in chs if k not in titles]
        if missing:
            out.append(Problem(f"languages.{lang}", f"no chapter title for {', '.join(missing)}"))
            continue
        out.extend(texts.problems(lang, block, chapters.lines(chs, titles), short, links))
    out.extend(upload.problems(video_dir, spec, end_s))
    return out


def warnings(video_dir: Path, spec: dict) -> list[Problem]:
    """Packaging advice (title against cover words, A/B titles that reword one title); [] for a broken spec."""
    if sp.problems(spec):
        return []
    return packaging.warnings(Path(video_dir).expanduser().resolve(), spec)
