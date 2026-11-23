"""YouTube upload set tools for one Video folder (``docs/youtube.md``).

    python -m cf.youtube srt <video_dir> [--lang en] [--clock REL] [--spec publish.json] [--out PATH] [--force]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from cf.youtube import srt


def _video(video_dir: Path) -> dict:
    p = video_dir / "video.json"
    return json.loads(p.read_text()) if p.exists() else {}


def _spec_path(video_dir: Path, spec: Path | None) -> Path:
    return spec.expanduser() if spec else video_dir / "publish.json"


def _write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def cmd_srt(a: argparse.Namespace) -> int:
    video_dir = a.video_dir.expanduser().resolve()
    video = _video(video_dir)
    rel = a.clock or ((video.get("paths") or {}).get("vo") or {}).get(a.lang)
    if not rel:
        print(f"no clock: pass --clock or set paths.vo.{a.lang} in video.json", file=sys.stderr)
        return 1
    spec_path = _spec_path(video_dir, a.spec)
    if a.spec and not spec_path.exists():
        print(f"no spec at {spec_path}", file=sys.stderr)
        return 1
    spec = json.loads(spec_path.read_text()) if spec_path.exists() else {}
    names = spec["srt"].get("names", {}) if isinstance(spec.get("srt"), dict) else {}
    out = a.out.expanduser() if a.out else video_dir / "subtitles" / f"{video.get('slug') or video_dir.name}-{a.lang}.srt"
    if out.exists() and not a.force:
        print(f"{out} exists; pass --force to overwrite it", file=sys.stderr)
        return 1
    try:
        cues = srt.cues(json.loads((video_dir / rel).read_text()), names)
    except srt.SrtError as e:
        print(e, file=sys.stderr)
        return 1
    _write_atomic(out, srt.srt_text(cues))
    print(f"{out} ({len(cues)} cues)")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m cf.youtube", description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("srt", help="the SRT of one language from the final clock")
    s.add_argument("video_dir", type=Path)
    s.add_argument("--lang", default="en")
    s.add_argument("--clock", help="clock JSON relative to the Video folder (default: video.json paths.vo.<lang>)")
    s.add_argument("--spec", type=Path, help="publish.json (default: <video_dir>/publish.json); srt.names maps speakers")
    s.add_argument("--out", type=Path, help="default: <video_dir>/subtitles/<slug>-<lang>.srt")
    s.add_argument("--force", action="store_true", help="overwrite an existing SRT")
    s.set_defaults(fn=cmd_srt)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
