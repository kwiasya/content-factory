"""``python -m cf.toon validate|compile|plan|build|render`` (``docs/toon.md``)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from cf import render_check
from cf.canvas import Canvas, render_codec
from cf.render import preset_settings
from cf.resolve_driver import ResolveDriver, ResolveError, resolve_lock
from cf.toon import compile as tc
from cf.toon import plan, schema, tokens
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


def _set_subtitles(d: ResolveDriver, tl, on: bool) -> None:
    d.call(tl.SetTrackEnable, "subtitle", 1, on)
    if bool(d.call(tl.GetIsTrackEnabled, "subtitle", 1)) is not on:
        raise ResolveError(f"subtitle track 1 enabled reads {not on}, wanted {on}")


def _palette(d: ResolveDriver, tl, doc: dict, dirs: rb.ToonDirs) -> dict:
    """Palette samples (``verify.palette_samples``) exported from the Edit page with the subtitle track off."""
    stem = rb.dashed(doc["timeline"])
    start = int(d.call(tl.GetStartFrame))
    samples = verify.palette_samples(doc)
    pictures = {p["id"].split(".")[0]: p for p in doc["placements"] if p["kind"] == "picture"}
    v1 = {int(d.call(it.GetStart)): it for it in d.call(tl.GetItemListInTrack, "video", 1) or []}

    def item(shot: str):
        r = pictures[shot]["record_offset"]
        if start + r not in v1:
            raise ResolveError(f"{doc['timeline']}: no V1 item starts at {r} for {shot}")
        return v1[start + r]
    d.call(d.resolve.OpenPage, "edit")
    if d.call(d.resolve.GetCurrentPage) != "edit":
        raise ResolveError("could not open the Edit page for the frame exports")
    d.call(d.project.SetCurrentTimeline, tl)
    if d.call(d.call(d.project.GetCurrentTimeline).GetName) != doc["timeline"]:
        raise ResolveError(f"could not make {doc['timeline']!r} the current timeline")
    subs = int(d.call(tl.GetTrackCount, "subtitle") or 0) > 0
    rows, skipped, calibration = [], [], None
    if subs:
        _set_subtitles(d, tl, False)
    try:
        for s in [x for x in samples if x["mode"] == "composite"]:
            png = _export(d, tl, s["offset"], dirs.out / f"{stem}-v1-{s['offset']}.png")
            rows.append({**s, "png": str(png), **verify.palette_diff(png, Path(s["file"]), s["src_frame"])})
        items = [x for x in samples if x["mode"] == "item"]
        if items and rows:
            ref = rows[0]
            r = pictures[ref["shot"]]["record_offset"]
            png = _export(d, item(ref["shot"]), ref["offset"] - r, dirs.out / f"{stem}-item-{ref['offset']}.png")
            diff = verify.image_diff(png, Path(ref["png"]))
            calibration = {"shot": ref["shot"], "offset": ref["offset"], **diff, "trusted": diff["max"] <= 1}
        for s in items:
            if not (calibration and calibration["trusted"]):
                skipped.append(s["shot"])
                continue
            png = _export(d, item(s["shot"]), s["item_offset"], dirs.out / f"{stem}-item-{s['offset']}.png")
            rows.append({**s, "png": str(png), **verify.palette_diff(png, Path(s["file"]), s["src_frame"])})
    finally:
        if subs:
            _set_subtitles(d, tl, True)
    return {"samples": sorted(rows, key=lambda x: x["offset"]), "calibration": calibration,
            **verify.palette_verdict(rows, skipped)}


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


def _resolve_checks(d: ResolveDriver, doc: dict, dirs: rb.ToonDirs, out: Path) -> dict:
    c = doc["canvas"]
    settings = (*preset_settings(Canvas(c["width"], c["height"], c["fps"]), doc["render"]["video_kbps"]),
                ("ExportSubtitle", False))
    fmt, codec = render_codec(tokens.load_style())
    page = d.call(d.resolve.GetCurrentPage)
    cur = d.call(d.project.GetCurrentTimeline)
    prev = d.call(cur.GetName) if cur else None
    try:
        result = d.render_timeline(doc["timeline"], out, fmt=fmt, codec=codec, settings=settings)
        tl = d.find_timeline(doc["timeline"])
        frames = int(d.call(tl.GetEndFrame)) - int(d.call(tl.GetStartFrame))
        stem = rb.dashed(doc["timeline"])
        palette = _palette(d, tl, doc, dirs)
        pictures = {p["id"].split(".")[0]: p for p in doc["placements"] if p["kind"] == "picture"}
        sheet = dirs.out / f"{stem}-sheet.png"
        marks = [{"frameOffset": p["record_offset"] + p["duration"] // 2, "label": shot}
                 for shot, p in pictures.items()]
        thumbs = d.call(tl.ExportThumbnails, marks, {"outputType": "file", "filePath": str(sheet)}) or {}
    finally:
        _restore(d, page, prev)
    return {"job": result["job"], "status": result["status"], "frames": frames,
            "palette": palette, "sheet": str(sheet) if thumbs.get("success") else None}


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
            report = _resolve_checks(d, doc, dirs, out)
    except ResolveError as e:
        print(e)
        return 1
    c = doc["canvas"]
    canvas = Canvas(c["width"], c["height"], c["fps"])
    check = render_check.run(out, expect_duration=report["frames"] / c["fps"],
                             expected=render_check.expected_for(canvas),
                             silent=not any(p["media_type"] == 2 for p in doc["placements"]),
                             fix=args.fix_loudness)
    preview = next(e["file"] for e in index["entries"] if e["id"] == f"preview.{doc['aspect']}")
    fid = verify.fidelity(verify.ssim_frames(Path(preview), out), verify.inside_shot_frames(timeline, doc["aspect"]))
    pal = report["palette"]
    ok = check == 0 and fid["ok"] and pal["ok"]
    doc_out = {"timeline": doc["timeline"], "out": str(out), "preview": preview, **report,
               "render_check": {"pass": check == 0}, "fidelity": fid, "ok": ok}
    path = dirs.out / f"render-{stem}.json"
    tc.write(doc_out, path)
    print(f"{out}: render_check {'PASS' if check == 0 else 'FAIL'}, fidelity mean {fid['mean']} p05 {fid['p05']} "
          f"({'ok' if fid['ok'] else 'FAIL'}), palette {pal['status']}"
          + (f" max {pal['max']}" if pal["max"] is not None else "")
          + (f", skipped: covered {', '.join(pal['skipped'])}" if pal["skipped"] else "") + f" -> {path}")
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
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
    r.set_defaults(func=_render)
    args = ap.parse_args(argv)
    try:
        return args.func(args)
    except schema.EpisodeError as e:
        print(e)
        return 2


if __name__ == "__main__":
    sys.exit(main())
