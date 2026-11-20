"""``python -m cf.rbx validate <episode.json | video folder>`` (``docs/rbx-episode.md``)."""

from __future__ import annotations

import argparse
import sys

from cf.rbx import episode


def _validate(args) -> int:
    f = episode.check_path(args.path)
    for p in f.problems:
        print(p)
    for w in f.warnings:
        print(f"- WARN {w}")
    print(f"{len(f.problems)} problems, {len(f.warnings)} warnings")
    return 1 if f.problems else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m cf.rbx", description="Roblox family Format tools")
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("validate", help="check an episode against cf-rbx-episode/1")
    v.add_argument("path", help="episode.json or a Video folder holding it")
    v.set_defaults(func=_validate)
    args = ap.parse_args(argv)
    try:
        return args.func(args)
    except episode.EpisodeError as e:
        print(e)
        return 2


if __name__ == "__main__":
    sys.exit(main())
