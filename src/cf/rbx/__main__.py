"""``python -m cf.rbx validate|props`` (``docs/rbx-episode.md``)."""

from __future__ import annotations

import argparse
import sys

from pathlib import Path

from cf.rbx import assemble, episode, timing


def _validate(args) -> int:
    f = episode.check_path(args.path)
    if not f.problems:
        f.warnings += timing.check_timing(episode.load(episode.episode_path(args.path)))
    for p in f.problems:
        print(p)
    for w in f.warnings:
        print(f"- WARN {w}")
    print(f"{len(f.problems)} problems, {len(f.warnings)} warnings")
    return 1 if f.problems else 0


def _props(args) -> int:
    path = episode.episode_path(args.path)
    doc = episode.load(path)
    problems = episode.validate(doc).problems
    if problems:
        print("\n".join(problems))
        return 1
    try:
        out = assemble.write_props(doc, path.parent, Path(args.frames), args.audio and Path(args.audio),
                                   Path(args.out))
    except ValueError as e:
        print(e)
        return 1
    print(out)
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m cf.rbx", description="Roblox family Format tools")
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("validate", help="check an episode against cf-rbx-episode/1 and its timing against the "
                                        "action library")
    v.add_argument("path", help="episode.json or a Video folder holding it")
    v.set_defaults(func=_validate)
    p = sub.add_parser("props", help="write overlays/rbxshort.mjs props from an episode and its frames")
    p.add_argument("path", help="episode.json or a Video folder holding it")
    p.add_argument("--frames", required=True, help="directory of NNNN.png by episode frame")
    p.add_argument("--audio", help="WAV of the mix (omit for a silent picture)")
    p.add_argument("--out", required=True, help="props JSON to write")
    p.set_defaults(func=_props)
    args = ap.parse_args(argv)
    try:
        return args.func(args)
    except episode.EpisodeError as e:
        print(e)
        return 2


if __name__ == "__main__":
    sys.exit(main())
