"""Copy a reel's final renders into the human-facing "Готовые ролики" folder.

    python -m cf.publish <reel_dir> [--platform instagram|shorts] [--playlist NAME]
                         [--root ~/Movies/Готовые\\ ролики] [--variant NAME]
    python -m cf.publish <video_dir> --platform youtube [--spec publish.json] [--copy] [--root …]

Reads ``script.json``: ``title`` (what the video is, e.g. "Майорка — отель и пляж"),
the caption, hashtags and location tag, and for Shorts ``youtube_playlist`` and the optional
``youtube_title`` and ``youtube_description``.

The root is sorted by Platform:

    <root>/Instagram/Очередь/              not posted on Instagram yet (cf.publish writes here)
    <root>/Instagram/Выложено/             posted (the author or an agent moves files here, never cf.publish)
    <root>/YouTube Shorts/<playlist>/      one folder per YouTube playlist (PLAYLISTS)
    <root>/YouTube/<channel>/<name>/       one YouTube upload set per Video (a Short: <name> (shorts)/)
    <root>/Разное/                         loose files that are not a published reel

Writes, for one reel, two files side by side:

    instagram  Instagram/Очередь/   <title> (вертикаль).mp4         no music: the author adds the sound in Instagram
                                    <title> — подпись к посту.txt   caption, hashtags, location
    shorts     YouTube Shorts/<playlist>/
                                    <title> (shorts).mp4            WITH music: picking a track on YouTube is hard
                                    <title> — shorts.txt            playlist, YouTube title (≤100 chars),
                                                                    description, hashtags + #shorts

The Short's playlist is ``--playlist`` or ``youtube_playlist`` in script.json, one of PLAYLISTS.
Instagram source: the no-music render ``out/<reel>.ambience.normalized.mp4`` (falls back to
``out/<reel>.ambience.mp4``) when one exists, else the main render ``out/<reel>.normalized.mp4``
(falls back to ``out/<reel>.mp4``).
Shorts source: the music render ``out/<reel>.shorts.normalized.mp4`` (falls back to
``out/<reel>.shorts.mp4``; make it with ``cf.render --out out/<reel>.shorts.mp4 --fix-loudness`` from a
timeline with the Track on A2); without it, the main render when an ``.ambience`` render exists beside
it (then the main one is the music cut). Otherwise it stops: a no-music file is never published as
a Short.
``--platform youtube`` stages the upload set of a Video folder from its ``video.json`` (``channel``) and
``publish.json`` (``docs/youtube.md``), after ``cf.youtube check`` finds no problem:

    YouTube/<channel>/<name>/   <name>.mp4                      the upload (a Short: <name> (shorts).mp4)
                                <name> — субтитры EN.srt        one per language in srt (EN, RU, …); none when srt is false
                                <name> — дорожка RU.wav         one per dub language
                                <name> — обложка a.jpg          a, b, c (a per-language cover adds " DE")
                                <name> — текст EN.txt           one per language: title, description, links, hashtags
                                <name> — как загрузить.txt      what is still to fill in; phases A, B, C: each Studio
                                                                field, value, source; other languages, waivers, notes

Files are hard-linked (copied across volumes or with ``--copy``) into ``.<name>.partial/``, the old folder goes
to the Trash, then the partial folder takes its name; a failure before that leaves the old folder as it was.
Older copies of the same title go to the Trash (the author wants old versions recoverable), so the
folder always holds the latest cut: for Instagram from ``Очередь``, ``Выложено`` and the root itself
(the old flat layout); for Shorts from every playlist folder.
``--variant hdr`` publishes ``out/<reel>.hdr.normalized.mp4`` (or ``.hdr.mp4``) instead, and
``out/<reel>.ambience.hdr.normalized.mp4`` (or ``.ambience.hdr.mp4``) when it exists; without
it the default no-music file is used and a note says so. For Shorts it reads ``out/<reel>.shorts.hdr…``.
"""
from __future__ import annotations

import argparse
import errno
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

DEFAULT_ROOT = Path.home() / "Movies" / "Готовые ролики"
PLATFORMS = {"instagram": "Instagram", "shorts": "YouTube Shorts", "youtube": "YouTube"}
QUEUE, POSTED, MISC = "Очередь", "Выложено", "Разное"
# The author's YouTube playlists (2026-11-01); a Short goes straight into one of them.
PLAYLISTS = {
    "Europe Travel Vlogs": "city trips, travel diaries, solo travel through Berlin, Prague, Vienna and beyond",
    "Travel Memes": "short relatable memes about travelling, packing too much, missing trains and everyday life",
    "Day In My Life": "cafes, trains, markets, small moments",
    "City Walks": "POV city walks and walking tours through European cities",
}
YT_TITLE_MAX = 100
SHORTS_MAX_S = 180.0


def _duration_s(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    return float(out)


def _orientation(path: Path) -> str:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
         "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout.strip().splitlines()[0]
    w, h = (int(x) for x in out.split(","))
    return "вертикаль" if h > w else "горизонталь"


def _first(*paths: Path) -> Path | None:
    return next((p for p in paths if p.exists()), None)


def platform_dirs(root: Path, platform: str) -> tuple[Path, Path]:
    """(Очередь, Выложено) of Instagram under ``root``."""
    base = root.expanduser() / PLATFORMS[platform]
    return base / QUEUE, base / POSTED


def playlist_dirs(root: Path) -> dict[str, Path]:
    """Every YouTube playlist folder under ``root``, by playlist name."""
    base = root.expanduser() / PLATFORMS["shorts"]
    return {name: base / name for name in PLAYLISTS}


def caption_text(script: dict) -> str:
    parts = [script.get("caption", "").strip()]
    tags = " ".join(script.get("hashtags") or [])
    if tags:
        parts.append(tags)
    if script.get("location_tag"):
        parts.append(f"Геотег: {script['location_tag']}")
    return "\n\n".join(p for p in parts if p) + "\n"


def _clip(text: str, limit: int) -> str:
    """``text`` cut to ``limit`` characters at a word boundary, with an ellipsis when cut."""
    if len(text) <= limit:
        return text
    cut = text[: limit - 1]
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip(" ,.;:—-") + "…"


def shorts_text(script: dict, playlist: str | None = None) -> str:
    """Playlist, title (≤100 chars), description and hashtags for the YouTube upload form.

    ``youtube_title`` / ``youtube_description`` when set, else the first line of the caption and the
    caption; the hashtags end with #shorts.
    """
    caption = (script.get("caption") or "").strip()
    title = (script.get("youtube_title") or "").strip() or (caption.splitlines() or [""])[0].strip()
    title = _clip(title or script.get("title", ""), YT_TITLE_MAX)
    desc = (script.get("youtube_description") or "").strip() or caption
    tags, seen = [], set()
    for t in [*(script.get("hashtags") or []), "#shorts"]:
        if t.lower() not in seen:
            seen.add(t.lower())
            tags.append(t)
    parts = [f"Плейлист: {playlist}" if playlist else "", f"Название (до {YT_TITLE_MAX} знаков):\n{title}", f"Описание:\n{desc}" if desc else "",
             " ".join(tags)]
    return "\n\n".join(p for p in parts if p) + "\n"


def sources(out: Path, reel: str, variant: str | None = None) -> tuple[Path | None, Path | None, bool]:
    """(music file, no-music file, whether the no-music file is the variant's own)."""
    v = f".{variant}" if variant else ""
    music = _first(out / f"{reel}{v}.normalized.mp4", out / f"{reel}{v}.mp4")
    own = _first(out / f"{reel}.ambience{v}.normalized.mp4", out / f"{reel}.ambience{v}.mp4")
    if own is not None or not variant:
        return music, own, True
    return music, _first(out / f"{reel}.ambience.normalized.mp4", out / f"{reel}.ambience.mp4"), False


def shorts_source(out: Path, reel: str, variant: str | None = None) -> Path | None:
    """The render with music for YouTube Shorts, or None when the reel has none.

    ``<reel>.shorts[.<variant>][.normalized].mp4`` first; else the main render, but only when an
    ``.ambience`` render sits beside it (then the main one is the cut with the Track).
    """
    v = f".{variant}" if variant else ""
    own = _first(out / f"{reel}.shorts{v}.normalized.mp4", out / f"{reel}.shorts{v}.mp4")
    if own is not None:
        return own
    music, ambience, _ = sources(out, reel, variant)
    return music if ambience is not None else None


def _place(src: Path, dst: Path, copy: bool) -> None:
    """Hard-link ``src`` at ``dst``; copy it across volumes, where linking is not permitted, or with ``copy``."""
    if not copy:
        try:
            os.link(src, dst)
            return
        except PermissionError:
            pass
        except OSError as e:
            if e.errno != errno.EXDEV:
                raise
    shutil.copy2(src, dst)


def youtube_folder(spec: dict) -> str:
    """The upload set's folder and mp4 stem: the name, a Short's with `` (shorts)``."""
    from cf.youtube import spec as sp

    return f"{sp.name(spec)} (shorts)" if sp.is_short(spec) else sp.name(spec)


def text_name(spec: dict, lang: str) -> str:
    from cf.youtube import spec as sp

    return f"{sp.name(spec)} — текст {lang.upper()}.txt"


def youtube_files(video_dir: Path, spec: dict) -> list[tuple[Path, str, str, str | None]]:
    """(source, staged name, kind, language) of every staged file but the texts; kind is video, srt, dubs or
    covers; the video and a cover shared by every language have no language."""
    from cf.youtube import spec as sp

    name, master = sp.name(spec), spec["master"]
    files: list[tuple[Path, str, str, str | None]] = [
        (sp.resolve(video_dir, spec["video"]), f"{youtube_folder(spec)}.mp4", "video", None)]
    for lang in sp.srt_langs(spec):
        files.append((sp.resolve(video_dir, spec["srt"][lang]), f"{name} — субтитры {lang.upper()}.srt", "srt", lang))
    for lang, rel in sorted(spec["dubs"].items()):
        src = sp.resolve(video_dir, rel)
        files.append((src, f"{name} — дорожка {lang.upper()}{src.suffix}", "dubs", lang))
    for lang, rels in sp.covers(spec).items():
        tag = f" {lang.upper()}" if lang and lang != master else ""
        for i, rel in enumerate(rels):
            src = sp.resolve(video_dir, rel)
            files.append((src, f"{name} — обложка {chr(ord('a') + i)}{tag}{src.suffix}", "covers", lang))
    return files


def howto_text(video_dir: Path, spec: dict, channel: str, defaults: dict | None) -> str:
    """The upload checklist: what is still to fill in, phases A, B and C with each Studio field's value and source
    (``cf.youtube.upload``), then each other language's text, SRT and dub, what was waived, the spec's notes last."""
    from cf.youtube import spec as sp
    from cf.youtube import upload

    rows = [f"Канал: {channel}"]
    gaps = upload.gaps(video_dir, spec)
    if gaps:
        rows.append("\n".join(["Нужно заполнить до загрузки (cf.youtube fields):",
                                *(f"- {g.where}: {g.what.removeprefix('нужно заполнить: ')}" for g in gaps)]))
    found = upload.resolve(video_dir, spec, defaults)
    for phase, head in (("A", "Фаза A — загрузка, только Private (Studio → Создать → Загрузить видео):"),
                        ("B", "Фаза B — после обработки:"),
                        ("C", "Фаза C — только по отдельной команде Author:")):
        rows.append("\n".join([head, *(upload.line(r) for r in found if r.field.phase == phase)]))
    master = spec["master"]
    others = [x for x in upload.languages(video_dir, spec) if x.lang != master]
    if others:
        rows.append("\n".join(["Другие языки (Studio → Languages → язык):", *(
            f"{x.lang.upper()}: Title & description → {x.text} (с links_block); Subtitles → {x.srt or 'нет'}; "
            f"Audio → {x.dub or ('автодубляж YouTube, не трогать' if x.auto_dub else 'нет')}"
            for x in others)]))
    if isinstance(spec.get("srt"), dict):
        missing = sorted(set(spec.get("languages") or {}) - set(sp.srt_langs(spec)))
        if missing:
            rows.append("Без субтитров: " + ", ".join(m.upper() for m in missing) + ".")
    waived = [w for w, on in (("srt: false (без субтитров)", spec.get("srt") is False),
                              ("dubs: {} (без дорожек)", spec.get("dubs") == {})) if on]
    if waived:
        rows.append("Не нужны: " + "; ".join(waived) + ".")
    if spec.get("chapters") is False:
        rows.append("Это Short: вертикальное видео до 3 минут, #shorts в хэштегах.")
    notes = spec.get("notes") or []
    if notes:
        rows.append("Заметки:\n" + "\n".join(f"- {n}" for n in notes))
    return "\n\n".join(rows) + "\n"


def stage_youtube(video_dir: Path, root: Path = DEFAULT_ROOT, spec_file: Path | None = None,
                  copy: bool = False) -> list[Path]:
    """The YouTube upload set of one Video under ``<root>/YouTube/<channel>/``; returns the staged files."""
    from cf.youtube import chapters, check, texts, upload
    from cf.youtube import spec as sp

    video_dir = video_dir.expanduser().resolve()
    channel = sp.video_json(video_dir).get("channel")
    if not channel:
        raise SystemExit(f"{video_dir}/video.json needs a 'channel' to stage a YouTube upload")
    try:
        spec = sp.load(sp.spec_path(video_dir, spec_file))
    except sp.SpecError as e:
        raise SystemExit(str(e)) from e
    problems = check.check(video_dir, spec)
    if problems:
        raise SystemExit("cf.youtube check:\n" + "\n".join(str(p) for p in problems))
    name, short = sp.name(spec), sp.is_short(spec)
    folder = youtube_folder(spec)
    fps = float(sp.video_json(video_dir).get("fps") or 30)
    chs = chapters.from_spec(video_dir, spec, fps)
    defaults = upload.channel_defaults(channel)
    links = upload.links_block(defaults)
    files = youtube_files(video_dir, spec)
    text_files = {text_name(spec, lang): texts.upload_text(
        lang, spec["languages"][lang], chapters.lines(chs, spec["languages"][lang].get("chapters") or {}), short,
        links) for lang in sp.text_langs(spec)}
    text_files[f"{name} — как загрузить.txt"] = howto_text(video_dir, spec, channel, defaults)

    base = root.expanduser() / PLATFORMS["youtube"] / channel
    target, partial = base / folder, base / f".{folder}.partial"
    base.mkdir(parents=True, exist_ok=True)
    if partial.exists():
        shutil.rmtree(partial)
    partial.mkdir()
    try:
        for src, dst, _, _ in files:
            _place(src, partial / dst, copy)
        for dst, body in text_files.items():
            (partial / dst).write_text(body, encoding="utf-8")
        if target.exists():
            _to_trash(target)
    except BaseException:
        shutil.rmtree(partial, ignore_errors=True)
        raise
    partial.rename(target)
    return sorted(target.iterdir())


def publish(reel_dir: Path, root: Path = DEFAULT_ROOT, variant: str | None = None,
            platform: str = "instagram", playlist: str | None = None, spec: Path | None = None,
            copy: bool = False) -> list[Path]:
    """Two files per reel, side by side: the video and its text (Instagram ``Очередь`` or the playlist).

    Instagram gets the no-music render (the author adds the sound in Instagram, 2026-10-12); Shorts
    gets the music render (picking a track on YouTube is hard, 2026-11-01). ``youtube`` stages a
    Video's upload set (``stage_youtube``).
    """
    if platform not in PLATFORMS:
        raise SystemExit(f"unknown platform {platform!r}; one of {', '.join(PLATFORMS)}")
    if platform == "youtube":
        return stage_youtube(reel_dir, root, spec, copy)
    reel_dir = reel_dir.expanduser().resolve()
    script = json.loads((reel_dir / "script.json").read_text())
    title = script.get("title")
    if not title:
        raise SystemExit(f"{reel_dir}/script.json needs a 'title' to publish")
    reel = reel_dir.name
    out = reel_dir / "out"
    if platform == "shorts":
        playlist = playlist or script.get("youtube_playlist")
        if playlist not in PLAYLISTS:
            raise SystemExit(f"a Short needs a playlist (--playlist or youtube_playlist in script.json), "
                             f"one of: {', '.join(PLAYLISTS)}; got {playlist!r}")
        video = shorts_source(out, reel, variant)
        if video is None:
            raise SystemExit(
                f"no music render for Shorts in {out}: render one with the Track to "
                f"out/{reel}.shorts{'.' + variant if variant else ''}.mp4 (cf.build without --no-track, then "
                f"cf.render --out … --fix-loudness), or mux the sound into that file with ffmpeg")
        if _orientation(video) != "вертикаль":
            raise SystemExit(f"{video.name} is not vertical; YouTube Shorts needs a vertical video")
        if _duration_s(video) > SHORTS_MAX_S:
            raise SystemExit(f"{video.name} is longer than {SHORTS_MAX_S:g} s, the Shorts limit")
        txt_name, body = f"{title} — shorts.txt", shorts_text(script, playlist)
        name = f"{title} (shorts).mp4"
        old_names = [name, txt_name]
        old_dirs = list(playlist_dirs(root).values())
        dest = playlist_dirs(root)[playlist]
    else:
        music, ambience, own = sources(out, reel, variant)
        if music is None:
            raise SystemExit(f"no render in {out}" + (f" for variant {variant!r}" if variant else ""))
        if ambience is not None and not own:
            print(f"note: no no-music render for variant {variant!r}; using {ambience.name}", file=sys.stderr)
        video = ambience if ambience is not None else music
        txt_name, body = f"{title} — подпись к посту.txt", caption_text(script)
        name = f"{title} ({_orientation(video)}).mp4"
        old_names = [f"{title} (вертикаль).mp4", f"{title} (горизонталь).mp4", txt_name]
        queue, posted = platform_dirs(root, platform)
        old_dirs = [queue, posted, root.expanduser()]  # the root itself: copies from the old flat layout
        dest = queue

    for d in old_dirs:
        for old in old_names:
            if (d / old).is_file():
                _to_trash(d / old)
    dest.mkdir(parents=True, exist_ok=True)
    target = dest / name
    shutil.copy2(video, target)
    txt = dest / txt_name
    txt.write_text(body)
    return [target, txt]


def _to_trash(path: Path, trash: Path | None = None) -> Path:
    """Move ``path`` into the user's Trash (``CF_TRASH``, default ``~/.Trash``) under a free name (never delete outright)."""
    trash = trash or Path(os.environ.get("CF_TRASH") or Path.home() / ".Trash").expanduser()
    trash.mkdir(parents=True, exist_ok=True)
    dest, n = trash / path.name, 1
    while dest.exists():
        dest, n = trash / f"{path.stem} ({n}){path.suffix}", n + 1
    shutil.move(str(path), dest)
    return dest


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m cf.publish", description=__doc__.splitlines()[0])
    ap.add_argument("reel_dir", type=Path)
    ap.add_argument("--platform", choices=sorted(PLATFORMS), default="instagram",
                    help="instagram: no-music video + caption; shorts: music video + YouTube text; "
                         "youtube: a Video's upload set from publish.json")
    ap.add_argument("--playlist", choices=list(PLAYLISTS),
                    help="YouTube playlist folder for a Short (default: youtube_playlist in script.json)")
    ap.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    ap.add_argument("--variant", help="publish out/<reel>.<variant>[.normalized].mp4, e.g. hdr or sdr-bright")
    ap.add_argument("--spec", type=Path, help="youtube: publish.json (default: <video_dir>/publish.json)")
    ap.add_argument("--copy", action="store_true", help="youtube: copy the files instead of hard-linking them")
    a = ap.parse_args(argv)
    for p in publish(a.reel_dir, a.root, a.variant, a.platform, a.playlist, a.spec, a.copy):
        print(p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
