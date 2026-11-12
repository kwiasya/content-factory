"""``python -m cf.toon validate|compile|plan`` (``docs/toon.md``)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from cf.toon import compile as tc
from cf.toon import plan, schema, tokens

DEFAULT_COLOR_SOURCE = "cf.build.COLOR_SETTINGS (Walk Reel managed SDR)"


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
        from cf.build import COLOR_SETTINGS
        color, source = dict(COLOR_SETTINGS), DEFAULT_COLOR_SOURCE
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
    args = ap.parse_args(argv)
    try:
        return args.func(args)
    except schema.EpisodeError as e:
        print(e)
        return 2


if __name__ == "__main__":
    sys.exit(main())
