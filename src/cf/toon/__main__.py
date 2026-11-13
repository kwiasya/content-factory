"""``python -m cf.toon validate|compile|plan|build|render|look|words|preview`` (``docs/toon.md``,
``docs/toon-loop.md``)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from cf import render_check
from cf.canvas import Canvas, render_codec
from cf.render import preset_settings
from cf.resolve_driver import ResolveDriver, ResolveError, resolve_lock
from cf.toon import compile as tc
from cf.toon import look, plan, preview, schema, tokens, words
from cf.toon import resolve_build as rb
from cf.toon import verify


def _validate(args) -> int:
    f = schema.check_path(args.path)
    for p in f.problems:
        print(p)
    for w in f.warnings:
        print(f"- WARN {w}")
    print(f"{len(f.problems)} problems, {len(f.warnings)} warnings")
    return 1 if f.problems else 0


def _compile(args) -> int:
    try:
        doc = tc.compile_episode(args.path)
    except tc.CompileError as e:
        for p in e.problems:
            print(p)
        return 1
    out = Path(args.out) if args.out else schema.episode_path(args.path).parent / "timeline.json"
    tc.write(doc, out)
    print(doc["source_hash"])
    return 0


def _toon_dir(video: Path) -> Path:
    return video / "toon" if (video / "toon" / "timeline.json").is_file() else video


def _plan(args) -> int:
    toon = _toon_dir(Path(args.video))
    try:
        timeline = schema.read_json(toon / "timeline.json")
        index = schema.read_json(toon / "render-index.json")
        color = schema.read_json(Path(args.color_json)) if args.color_json else None
    except schema.EpisodeError as e:
        print(e)
        return 1
    if color is not None:
        source = str(Path(args.color_json).absolute())
    else:
        color, source = dict(plan.PROJECT_COLOR), plan.PROJECT_COLOR_SOURCE
    try:
        doc = plan.plan_aspect(timeline, index, args.aspect, timeline_name=args.timeline_name,
                               project=args.project or f"cf-toon-{timeline['episode']}", project_color=color,
                               style=tokens.load_style(), color_source=source)
    except plan.PlanError as e:
        print(e)
        return 1
    out = toon / f"plan-{args.aspect}.json"
    tc.write(doc, out)
    (toon / f"{timeline['episode']}-{args.aspect}.srt").write_text(plan.srt_text(timeline, args.aspect),
                                                                     encoding="utf-8")
    print(out)
    return 0


def _connect() -> ResolveDriver:
    d = ResolveDriver(timeout=60)
    d.connect()
    return d


def _build(args) -> int:
    try:
        dirs = rb.ToonDirs.of(args.video)
        aspects = ["9x16", "16x9"] if args.aspect == "both" else [args.aspect]
        timeline, index = rb.prepare(dirs, Path(args.episode) if args.episode else None, aspects)
        with resolve_lock():
            reports = rb.build_episode(_connect(), dirs, timeline, index, aspects)
    except (rb.ToonBuildError, ResolveError, plan.PlanError) as e:
        print(e)
        return 1
    for r in reports:
        print(f"{r['timeline']}: {'ok' if r['ok'] else f'{len(r['mismatches'])} mismatches'} -> {r['report']}")
        for m in r["mismatches"]:
            print(f"  {m}")
    return 0 if all(r["ok"] for r in reports) else 1


def _export(d: ResolveDriver, target, offset: int, png: Path) -> Path:
    got = d.call(target.ExportFrame, offset, {"outputType": "file", "filePath": str(png)}, timeout=60) or {}
    if not got.get("success") or not png.is_file():
        raise ResolveError(f"ExportFrame({offset}) returned {got}")
    return png


def _set_track(d: ResolveDriver, tl, track: tuple[str, int], on: bool) -> None:
    d.call(tl.SetTrackEnable, *track, on)
    if bool(d.call(tl.GetIsTrackEnabled, *track)) is not on:
        raise ResolveError(f"{track[0]} track {track[1]} enabled reads {not on}, wanted {on}")


def _guarded(body, restore):
    """``body()``, then ``restore()`` on any exit, KeyboardInterrupt too; the first error propagates, and a
    failed restore is reported with it."""
    try:
        result = body()
    except BaseException as e:
        try:
            restore()
        except Exception as r:
            if not isinstance(e, Exception):
                e.add_note(f"restore also failed: {r}")
                raise e from None
            raise ResolveError(f"{e}; restore also failed: {r}") from e
        raise
    restore()
    return result


def _require_enabled(d: ResolveDriver, tl, doc: dict) -> None:
    """Every planned track (V1-V4, A1-A3) of the current timeline ``tl`` is enabled, else one ResolveError."""
    off = [f"{kind} track {idx} ({name}) is disabled" for kind, names in doc["tracks"].items()
           for idx, name in names.items() if not d.call(tl.GetIsTrackEnabled, kind, int(idx))]
    if off:
        raise ResolveError(f"{', '.join(off)}: enable it in Resolve, then render again")


def _palette(d: ResolveDriver, tl, doc: dict, dirs: rb.ToonDirs) -> dict:
    """Palette samples (``verify.palette_samples``) exported from the Edit page with V2-V4 and the subtitles off."""
    stem = rb.dashed(doc["timeline"])
    d.call(d.resolve.OpenPage, "edit")
    if d.call(d.resolve.GetCurrentPage) != "edit":
        raise ResolveError("could not open the Edit page for the frame exports")
    d.call(d.project.SetCurrentTimeline, tl)
    if d.call(d.call(d.project.GetCurrentTimeline).GetName) != doc["timeline"]:
        raise ResolveError(f"could not make {doc['timeline']!r} the current timeline")
    tracks = [("video", i) for i in range(2, int(d.call(tl.GetTrackCount, "video")) + 1)]
    tracks += [("subtitle", 1)] if int(d.call(tl.GetTrackCount, "subtitle") or 0) else []
    before = {t: bool(d.call(tl.GetIsTrackEnabled, *t)) for t in tracks}

    def body() -> list[dict]:
        for t in tracks:
            _set_track(d, tl, t, False)
        rows = []
        for s in verify.palette_samples(doc):
            png = _export(d, tl, s["offset"], dirs.out / f"{stem}-v1-{s['offset']}.png")
            rows.append({**s, "png": str(png), **verify.palette_diff(png, Path(s["file"]), s["src_frame"])})
        return rows

    def restore() -> None:
        errors = []
        for t in tracks:
            try:
                _set_track(d, tl, t, before[t])
            except ResolveError as e:
                errors.append(str(e))
        if errors:
            raise ResolveError("; ".join(errors))

    rows = _guarded(body, restore)
    return {"samples": rows, **verify.palette_verdict(rows, verify.palette_skipped(doc))}


def _restore(d: ResolveDriver, page: str | None, timeline: str | None) -> None:
    if timeline is not None:
        tl = d.find_timeline(timeline)
        if tl is not None:
            d.call(d.project.SetCurrentTimeline, tl)
            cur = d.call(d.project.GetCurrentTimeline)
            if cur is None or d.call(cur.GetName) != timeline:
                raise ResolveError(f"could not make {timeline!r} the current timeline again")
    if page and d.call(d.resolve.GetCurrentPage) != page:
        d.call(d.resolve.OpenPage, page)
        if d.call(d.resolve.GetCurrentPage) != page:
            raise ResolveError(f"could not return to the {page!r} page")


def _resolve_checks(d: ResolveDriver, doc: dict, dirs: rb.ToonDirs, out: Path, step: list[str],
                    check_only: bool) -> dict:
    c = doc["canvas"]
    settings = (*preset_settings(Canvas(c["width"], c["height"], c["fps"]), doc["render"]["video_kbps"]),
                ("ExportSubtitle", False))
    fmt, codec = render_codec(tokens.load_style())
    page = d.call(d.resolve.GetCurrentPage)
    cur = d.call(d.project.GetCurrentTimeline)
    prev = d.call(cur.GetName) if cur else None
    def body():
        tl = d.find_timeline(doc["timeline"])
        if tl is None:
            raise ResolveError(f"timeline {doc['timeline']!r} not found")
        d.call(d.project.SetCurrentTimeline, tl)
        now = d.call(d.project.GetCurrentTimeline)
        if now is None or d.call(now.GetName) != doc["timeline"]:
            raise ResolveError(f"could not make {doc['timeline']!r} the current timeline")
        _require_enabled(d, tl, doc)
        result = None if check_only else d.render_timeline(doc["timeline"], out, fmt=fmt, codec=codec,
                                                            settings=settings)
        frames = int(d.call(tl.GetEndFrame)) - int(d.call(tl.GetStartFrame))
        step[0] = "palette"
        stem = rb.dashed(doc["timeline"])
        palette = _palette(d, tl, doc, dirs)
        pictures = {p["id"].split(".")[0]: p for p in doc["placements"] if p["kind"] == "picture"}
        sheet = dirs.out / f"{stem}-sheet.png"
        marks = [{"frameOffset": p["record_offset"] + p["duration"] // 2, "label": shot}
                 for shot, p in pictures.items()]
        thumbs = d.call(tl.ExportThumbnails, marks, {"outputType": "file", "filePath": str(sheet)}) or {}
        return result, frames, palette, sheet, thumbs

    result, frames, palette, sheet, thumbs = _guarded(body, lambda: _restore(d, page, prev))
    return {"job": result["job"] if result else None, "status": result["status"] if result else None,
            "frames": frames, "palette": palette, "sheet": str(sheet) if thumbs.get("success") else None}


def _render(args) -> int:
    try:
        dirs = rb.ToonDirs.of(args.video)
        stem = rb.dashed(args.timeline)
        doc = schema.read_json(dirs.toon / f"plan-{stem}.json")
        timeline = schema.read_json(dirs.toon / "timeline.json")
        index = schema.read_json(dirs.toon / "render-index.json")
    except (rb.ToonBuildError, schema.EpisodeError) as e:
        print(e)
        return 1
    if timeline["source_hash"] != doc["source_hash"]:
        print(f"timeline.json source_hash {timeline['source_hash']} differs from the plan's {doc['source_hash']}")
        return 1
    out = dirs.out / f"{stem}.mp4"
    if args.check_only and not out.is_file():
        print(f"{out} does not exist: --check-only checks a render made earlier; render without it first")
        return 1
    step = ["render"]
    try:
        with resolve_lock():
            d = _connect()
            pm = d.call(d.resolve.GetProjectManager)
            cur = d.call(pm.GetCurrentProject)
            if not (cur and d.call(cur.GetName) == doc["project"]) and \
                    doc["project"] not in (d.call(pm.GetProjectListInCurrentFolder) or []):
                print(f"project {doc['project']!r} not found: run python -m cf.toon build first")
                return 1
            d.get_or_create_project(doc["project"])
            report = _resolve_checks(d, doc, dirs, out, step, args.check_only)
        c = doc["canvas"]
        canvas = Canvas(c["width"], c["height"], c["fps"])
        step[0] = "render_check"
        check = render_check.run(out, expect_duration=report["frames"] / c["fps"],
                                 expected=render_check.expected_for(canvas),
                                 silent=not any(p["media_type"] == 2 for p in doc["placements"]),
                                 fix=args.fix_loudness)
        step[0] = "fidelity"
        preview = next(e["file"] for e in index["entries"] if e["id"] == f"preview.{doc['aspect']}")
        fid = verify.fidelity(verify.ssim_frames(Path(preview), out),
                              verify.inside_shot_frames(timeline, doc["aspect"]))
    except Exception as e:
        if args.debug:
            raise
        print(f"render {args.timeline}: {step[0]}: {type(e).__name__}: {e}")
        return 1
    pal = report["palette"]
    ok = check == 0 and fid["ok"] and pal["ok"]
    doc_out = {"timeline": doc["timeline"], "out": str(out), "check_only": args.check_only, "preview": preview,
               **report,
               "render_check": {"pass": check == 0}, "fidelity": fid, "ok": ok}
    path = dirs.out / f"render-{stem}.json"
    if args.check_only:
        try:
            earlier = schema.read_json(path)
        except schema.EpisodeError:
            earlier = {}
        if isinstance(earlier, dict):
            doc_out.update(job=earlier.get("job"), status=earlier.get("status"))
    tc.write(doc_out, path)
    print(f"{out}: render_check {'PASS' if check == 0 else 'FAIL'}, fidelity mean {fid['mean']} p05 {fid['p05']} "
          f"({'ok' if fid['ok'] else 'FAIL'}), palette {pal['status']}"
          + (f" max {pal['max']}" if pal["max"] is not None else "")
          + (f", skipped: covered {', '.join(pal['skipped'])}" if pal["skipped"] else "") + f" -> {path}")
    return 0 if ok else 1


def _words(args) -> int:
    only = [x for x in (args.only or "").split(",") if x] or None
    return words.run(args.path, only=only, factory=lambda: words.StableAligner(args.language))


def _frames_arg(v: str) -> tuple[int, int]:
    try:
        a, b = (int(x) for x in v.split(":"))
    except ValueError:
        raise argparse.ArgumentTypeError(f"{v!r}: want A:B (record frames, B exclusive)") from None
    return a, b


def _stills_arg(v: str) -> list[tuple[str, int]]:
    out = []
    for item in (x for x in v.split(",") if x):
        sid, _, f = item.partition(":")
        if not sid or not f.isdigit():
            raise argparse.ArgumentTypeError(f"{item!r}: want <shot>:<frame>")
        out.append((sid, int(f)))
    return out


def _preview(args) -> int:
    shots = [x for x in (args.shots or "").split(",") if x] or None
    return preview.run(args.video, episode=args.episode, aspect=args.aspect, shots=shots, frames=args.frames,
                       picture_only=args.picture_only, plate_only=args.plate_only, strip=args.strip,
                       stills=args.stills, profile=args.profile)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["look"]:
        return look.main(argv[1:])
    ap = argparse.ArgumentParser(prog="python -m cf.toon")
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("validate", help="check an episode and its rigs")
    v.add_argument("path", help="episode.json or a Video folder")
    v.set_defaults(func=_validate)
    c = sub.add_parser("compile", help="validate, then write the engine timeline")
    c.add_argument("path", help="episode.json or a Video folder")
    c.add_argument("--out", help="timeline.json path (default: next to episode.json)")
    c.set_defaults(func=_compile)
    p = sub.add_parser("plan", help="write the Resolve placement plan and the .srt of one aspect")
    p.add_argument("video", help="Video folder (with toon/) or the folder holding timeline.json")
    p.add_argument("--aspect", required=True, choices=sorted(schema.ASPECTS))
    p.add_argument("--timeline-name", required=True)
    p.add_argument("--project")
    p.add_argument("--color-json", help="project colour settings as a JSON object")
    p.set_defaults(func=_plan)
    b = sub.add_parser("build", help="compile, render the clips, then build a new timeline version in Resolve")
    b.add_argument("video", help="Video folder outside the repo (<video>/toon, <video>/out)")
    b.add_argument("--episode", help="episode.json (default: <video>/toon/episode.json)")
    b.add_argument("--aspect", default="both", choices=["9x16", "16x9", "both"])
    b.set_defaults(func=_build)
    r = sub.add_parser("render", help="render one built timeline version and check it")
    r.add_argument("video", help="Video folder the timeline was built from")
    r.add_argument("--timeline", required=True, help='timeline name, e.g. "demo 9x16 b002"')
    r.add_argument("--fix-loudness", action="store_true")
    r.add_argument("--check-only", action="store_true",
                   help="check out/<timeline>.mp4 rendered earlier: render_check, fidelity, palette; no render")
    r.add_argument("--debug", action="store_true", help="keep the traceback of a failed check step")
    r.set_defaults(func=_render)
    w = sub.add_parser("words", help="align each voiced Line's WAV to its text into vo/words.json")
    w.add_argument("path", help="episode.json or a Video folder")
    w.add_argument("--only", help="comma-separated Line ids")
    w.add_argument("--language", default=words.LANGUAGE)
    w.set_defaults(func=_words)
    pv = sub.add_parser("preview", help="render a preview with sound without Resolve (docs/toon-loop.md)")
    pv.add_argument("video", help="Video folder outside the repo")
    pv.add_argument("--episode", help="episode.json (default: <video>/toon/episode.json)")
    pv.add_argument("--aspect", default="9x16", choices=sorted(schema.ASPECTS))
    rng = pv.add_mutually_exclusive_group()
    rng.add_argument("--shots", help="comma-separated Shot ids: their record span")
    rng.add_argument("--frames", type=_frames_arg, help="A:B record frames, B exclusive")
    layers = pv.add_mutually_exclusive_group()
    layers.add_argument("--picture-only", action="store_true", help="picture layers only (for refmotion)")
    layers.add_argument("--plate-only", action="store_true", help="plates without actors")
    pv.add_argument("--strip", type=int, metavar="N", help="contact strip with N frames per Shot")
    pv.add_argument("--stills", type=_stills_arg, help="lossless PNG stills, <shot>:<frame>,...")
    pv.add_argument("--profile", action="store_true", help="render each Shot alone and report ms/frame")
    pv.set_defaults(func=_preview)
    sub.add_parser("look", add_help=False, help="pixel checks of stills: rules, probe, luma, sheet, faces (look -h)")
    args = ap.parse_args(argv)
    try:
        return args.func(args)
    except schema.EpisodeError as e:
        print(e)
        return 2


if __name__ == "__main__":
    sys.exit(main())
