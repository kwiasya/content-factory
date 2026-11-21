"""``python -m cf.rbx validate|props|cues|mix`` (``docs/rbx-episode.md``)."""

from __future__ import annotations

import argparse
import json
import sys

from pathlib import Path

from cf import assets
from cf.rbx import assemble, episode, sound, timing
from cf.research.store import default_db_path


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


def _library(args):
    root = assets.library_root(Path(args.shared_root).expanduser() if args.shared_root else None)
    found, problem = assets.load_library(root, Path(args.db).expanduser() if args.db else default_db_path(root))
    if found is None:
        raise episode.EpisodeError(f"no Library: {problem}")
    return found


def _write_cues(video: Path, library) -> dict:
    sheet = sound.draft(episode.load(video / "episode.json"), library)
    _write_sheet(video, sheet)
    print(f"{video / 'sound.json'}: {len(sheet['cues'])} cues, {len(sheet['unplaced'])} unplaced")
    for u in sheet["unplaced"]:
        print(f"unplaced: {u['shot']}+{u['at']} {u['kind']}: {u['hint']}")
    return sheet


def _video(path: str) -> Path:
    return episode.episode_path(path).parent


def _write_sheet(video: Path, sheet: dict) -> None:
    (video / "sound.json").write_text(json.dumps(sheet, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def _cues(args) -> int:
    video = _video(args.path)
    if args.upgrade:
        if not (video / "sound.json").is_file():
            print(f"{video / 'sound.json'} does not exist; draft it with `python -m cf.rbx cues <video>`")
            return 1
        sheet = json.loads((video / "sound.json").read_text(encoding="utf-8"))
        try:
            up = sound.upgrade(sheet, episode.load(video / "episode.json"))
        except sound.SheetError as e:
            print(e)
            return 1
        if up is not sheet:
            _write_sheet(video, up)
        print(f"{video / 'sound.json'}: {up['schema']}, {len(up['cues'])} cues")
        return 0
    if (video / "sound.json").exists() and not args.force:
        print(f"{video / 'sound.json'} exists; edit it, or pass --force to draft it again from the episode")
        return 1
    _write_cues(video, _library(args))
    return 0


def _mix(args) -> int:
    video = _video(args.path)
    library = _library(args)
    if (video / "sound.json").exists():
        sheet = json.loads((video / "sound.json").read_text(encoding="utf-8"))
    else:
        sheet = _write_cues(video, library)
    out = Path(args.out) if args.out else video / "audio" / "mix.wav"
    ep = episode.load(video / "episode.json")
    try:
        report = sound.mix(sheet, library, out, ep)
    except ValueError as e:
        print(e)
        return 1
    loud = report["loudness"]
    print(f"{out}: {report['samples'] / sound.RATE:.3f} s, {loud['i']:g} LUFS, {loud['tp']:g} dBTP, "
          f"LRA {loud['lra']:g} LU")
    print(f"loudnorm rounds: {', '.join(r['normalization_type'] for r in report['rounds'])}")
    if not report["converged"]:
        print(f"- WARN loudness {loud['i']:g} LUFS / {loud['tp']:g} dBTP is not within "
              f"{sound.rc.LUFS_TOLERANCE / 2:g} LU of {sound.rc.TARGET_LUFS:g} LUFS under {sound.MIX_TP:g} dBTP "
              f"after {len(report['rounds'])} loudnorm rounds")
    if report.get("loop"):
        for r in report["rounds"]:
            if r["normalization_type"] == "dynamic":
                print(f"- WARN loudnorm round {r['round']} fell back to dynamic: "
                      f"in a loop its gain rides differently on the two sides of the seam")
        seam = sound.seam(out)
        print(f"loop seam: jump {seam['jump']:g} (p99.9 {seam['p999']:g}); last 20 ms {seam['end_db']:g} dBFS "
              f"against {seam['before_end_db']:g} before; first 20 ms {seam['start_db']:g} against "
              f"{seam['after_start_db']:g} after: {'ok' if seam['ok'] else 'WARN'}")
        for w in sound.loop_warnings(sheet, ep):
            print(f"- WARN {w}")
    for kind, limit in (("hit", sound.HIT_GAP_S), ("bed", sound.BED_GAP_S)):
        g = sound.gaps(sheet, ep)[kind]
        verdict = "ok" if g["max_s"] <= limit else "WARN"
        print(f"largest {kind} gap: {g['max_s']:g} s (frames {g['from']}-{g['to']}) {verdict} (<= {limit:g} s)")
    credits_path = video / "assets.json"
    doc = json.loads(credits_path.read_text(encoding="utf-8")) if credits_path.exists() else {}
    doc["sounds"] = sound.credits(sheet, library, ep)
    credits_path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


def _library_args(p) -> None:
    p.add_argument("--shared-root", help="where the Library cache and factory.db live (default: the shared root)")
    p.add_argument("--db", help="factory.db, opened read-only (default: <shared root>/factory.db)")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m cf.rbx", description="Roblox family Format tools")
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("validate", help="check an episode against cf-rbx-episode/1 or /2 and its timing against the "
                                        "action library")
    v.add_argument("path", help="episode.json or a Video folder holding it")
    v.set_defaults(func=_validate)
    p = sub.add_parser("props", help="write overlays/rbxshort.mjs props from an episode and its frames")
    p.add_argument("path", help="episode.json or a Video folder holding it")
    p.add_argument("--frames", required=True, help="directory of NNNN.png by episode frame")
    p.add_argument("--audio", help="WAV of the mix (omit for a silent picture)")
    p.add_argument("--out", required=True, help="props JSON to write")
    p.set_defaults(func=_props)
    c = sub.add_parser("cues", help="draft sound.json, the cue sheet, from the episode's sound hints")
    c.add_argument("path", help="episode.json or a Video folder holding it")
    c.add_argument("--force", action="store_true", help="replace an existing sound.json")
    c.add_argument("--upgrade", action="store_true", help="rewrite a cf-rbx-sound/1 sound.json, whose frames count "
                                                         "from the episode start, with frames in each cue's shot")
    _library_args(c)
    c.set_defaults(func=_cues)
    m = sub.add_parser("mix", help="mix sound.json (drafted when missing) into audio/mix.wav and credit the sounds "
                                   "in assets.json")
    m.add_argument("path", help="episode.json or a Video folder holding it")
    m.add_argument("--out", help="WAV to write (default: <video>/audio/mix.wav)")
    _library_args(m)
    m.set_defaults(func=_mix)
    args = ap.parse_args(argv)
    try:
        return args.func(args)
    except episode.EpisodeError as e:
        print(e)
        return 2


if __name__ == "__main__":
    sys.exit(main())
