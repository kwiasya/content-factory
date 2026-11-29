"""YouTube upload set tools for one Video folder (``docs/youtube.md``).

    python -m cf.youtube srt <video_dir> [--lang en] [--clock REL] [--spec publish.json] [--out PATH] [--force]
    python -m cf.youtube chapters <video_dir> [--spec publish.json]
    python -m cf.youtube check <video_dir> [--spec publish.json]
    python -m cf.youtube fields <video_dir> [--spec publish.json] [--json]
    python -m cf.youtube cover <video_dir> [--spec cover/cover.json] [--out DIR] [--only a,b]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from cf import publish as pub
from cf.youtube import chapters, check, cover, packaging, srt, upload
from cf.youtube import spec as sp


def _write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def cmd_srt(a: argparse.Namespace) -> int:
    video_dir = a.video_dir.expanduser().resolve()
    video = sp.video_json(video_dir)
    paths = video.get("paths") or {}
    rel = (a.clock or (paths.get("vo_display") or {}).get(a.lang)
           or ((paths.get("vo") or {}).get("en") if a.lang == "en" else None))
    if not rel:
        print(f"no clock: pass --clock or set paths.vo_display.{a.lang} (paths.vo.en for EN) in video.json",
              file=sys.stderr)
        return 1
    spec_path = sp.spec_path(video_dir, a.spec)
    if a.spec and not spec_path.exists():
        print(f"no spec at {spec_path}", file=sys.stderr)
        return 1
    spec = json.loads(spec_path.read_text()) if spec_path.exists() else {}
    names = spec["srt"].get("names", {}) if isinstance(spec.get("srt"), dict) else {}
    out = a.out.expanduser() if a.out else video_dir / "subtitles" / f"{video.get('slug') or video_dir.name}-{a.lang}.srt"
    if out.exists() and not a.force:
        print(f"{out} exists; pass --force to overwrite it", file=sys.stderr)
        return 1
    clock = json.loads((video_dir / rel).read_text())
    if a.lang != "en":
        found = srt.display_problems(clock, a.lang)
        if found:
            print(f"{rel}: " + "; ".join(found), file=sys.stderr)
            return 1
        master_rel = clock.get("master_clock") or (paths.get("vo") or {}).get("en")
        if not master_rel or not (video_dir / master_rel).is_file():
            print(f"{rel}: no master clock (master_clock {clock.get('master_clock')!r}, "
                  f"paths.vo.en {(paths.get('vo') or {}).get('en')!r}); speaker and quote come from it",
                  file=sys.stderr)
            return 1
    try:
        if a.lang != "en":
            clock = srt.with_master(clock, json.loads((video_dir / master_rel).read_text()))
        cues = srt.cues(clock, names, prof=srt.profile(a.lang))
    except srt.SrtError as e:
        print(e, file=sys.stderr)
        return 1
    _write_atomic(out, srt.srt_text(cues))
    print(f"{out} ({len(cues)} cues)")
    return 0


def _load(a: argparse.Namespace) -> tuple[Path, dict]:
    video_dir = a.video_dir.expanduser().resolve()
    try:
        return video_dir, sp.load(sp.spec_path(video_dir, a.spec))
    except sp.SpecError as e:
        raise SystemExit(str(e)) from e


def _print_problems(problems: list) -> int:
    for p in problems:
        print(p)
    return 1 if problems else 0


def cmd_chapters(a: argparse.Namespace) -> int:
    video_dir, spec = _load(a)
    found = sp.problems(spec)
    if found:
        return _print_problems(found)
    fps = float(sp.video_json(video_dir).get("fps") or 30)
    chs = chapters.from_spec(video_dir, spec, fps)
    if not chs:
        print("no chapters (a Short)")
        return 0
    video = sp.resolve(video_dir, spec["video"])
    found = chapters.problems(chs, pub._duration_s(video) if video.is_file() else None)
    blocks = []
    for lang, block in spec["languages"].items():
        titles = block.get("chapters") or {}
        missing = [k for _, k in chs if k not in titles]
        if missing:
            found.append(sp.Problem(f"languages.{lang}", f"no chapter title for {', '.join(missing)}"))
            continue
        blocks.append("\n".join([lang.upper(), *chapters.lines(chs, titles)]))
    if found:
        return _print_problems(found)
    print("\n\n".join(blocks))
    return 0


def cmd_check(a: argparse.Namespace) -> int:
    video_dir, spec = _load(a)
    found = check.check(video_dir, spec)
    code = _print_problems(found)
    for w in check.warnings(video_dir, spec):
        print(f"WARN {w}")
    if not found:
        print("ok")
    return code


def cmd_fields(a: argparse.Namespace) -> int:
    video_dir, spec = _load(a)
    found = sp.problems(spec)
    if found:
        return _print_problems(found)
    channel = sp.video_json(video_dir).get("channel")
    defaults = upload.channel_defaults(channel)
    rows = upload.resolve(video_dir, spec, defaults)
    video = sp.resolve(video_dir, spec["video"])
    problems = upload.problems(video_dir, spec, pub._duration_s(video) if video.is_file() else None)
    gaps = upload.gaps(video_dir, spec)
    previews = packaging.previews(spec)
    if a.json:
        print(json.dumps({"fields": [{"key": r.field.key, "phase": r.field.phase, "page": r.field.page,
                                      "label": r.field.label, "value": r.value, "source": r.source,
                                      "missing": r.missing} for r in rows],
                          "gaps": [str(p) for p in gaps], "problems": [str(p) for p in problems],
                          "title_preview": previews},
                         ensure_ascii=False, indent=1))
    else:
        keys = {r.field.key for r in rows}
        for r in rows:
            print(upload.line(r))
        for row in previews:
            print(packaging.preview_line(row))
        for p in [*gaps, *problems]:
            if p.where.split(" ", 1)[0] not in keys:
                print(p)
    return 1 if problems or gaps else 0


def cmd_cover(a: argparse.Namespace) -> int:
    video_dir = a.video_dir.expanduser().resolve()
    spec_path = a.spec.expanduser() if a.spec else video_dir / "cover" / "cover.json"
    try:
        spec = sp.load(spec_path)
        only = set(a.only.split(",")) if a.only else None
        report = cover.build(video_dir, spec, a.out.expanduser() if a.out else spec_path.parent, only)
    except (sp.SpecError, cover.CoverError) as e:
        print(e, file=sys.stderr)
        return 1
    bad = 0
    for key, r in report.items():
        ok = r["clear"] and r["inside"]
        bad += not ok
        print(f"{key}: text box {r['text_box']}, clear {r['clear']}, inside {r['inside']}, "
              f"{r['jpeg_bytes']} bytes at q{r['jpeg_quality']}" + ("" if ok else "  <- text in a keep-out zone or off frame"))
    return 1 if bad else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m cf.youtube", description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("srt", help="the SRT of one language from the final clock")
    s.add_argument("video_dir", type=Path)
    s.add_argument("--lang", default="en")
    s.add_argument("--clock", help="clock JSON relative to the Video folder (default: video.json paths.vo_display.<lang>, "
                                   "for EN then paths.vo.en); other languages than EN take a display clock "
                                   "(cf-display-clock/1)")
    s.add_argument("--spec", type=Path, help="publish.json (default: <video_dir>/publish.json); srt.names maps speakers")
    s.add_argument("--out", type=Path, help="default: <video_dir>/subtitles/<slug>-<lang>.srt")
    s.add_argument("--force", action="store_true", help="overwrite an existing SRT")
    s.set_defaults(fn=cmd_srt)
    for name, fn, text in (("chapters", cmd_chapters, "print the chapter lines of every language"),
                           ("check", cmd_check, ("check publish.json against the Video's files; ok or one problem a line, "
                                                 "then WARN lines of packaging advice that never stop it")),
                           ("fields", cmd_fields, ("every YouTube Studio field with its value and source, then each "
                                                   "title cut at about 40 and 60 characters; exit 1 naming each "
                                                   "field still to fill in"))):
        s = sub.add_parser(name, help=text)
        s.add_argument("video_dir", type=Path)
        s.add_argument("--spec", type=Path, help="default: <video_dir>/publish.json")
        if name == "fields":
            s.add_argument("--json", action="store_true", help="the fields and problems as JSON")
        s.set_defaults(fn=fn)
    s = sub.add_parser("cover", help="covers from cover.json: 4K PNG masters, thumbnail JPEGs, compare.png, cover-report.json")
    s.add_argument("video_dir", type=Path)
    s.add_argument("--spec", type=Path, help="default: <video_dir>/cover/cover.json")
    s.add_argument("--out", type=Path, help="default: the cover spec's folder")
    s.add_argument("--only", help="comma-separated variant ids")
    s.set_defaults(fn=cmd_cover)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
