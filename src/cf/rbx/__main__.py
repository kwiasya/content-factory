"""``python -m cf.rbx validate|clock|props|cues|mix|screens|render|zones|pace`` (``docs/rbx-episode.md``)."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import wave

from pathlib import Path

from cf import assets
from cf.rbx import assemble, assemble_long, episode, narration, pace, sound, timing, zones
from cf.rbx.screens_cli import build_screens
from cf.research.store import default_db_path

REPO = Path(__file__).resolve().parents[3]
BUILDER = REPO / "src" / "cf" / "rbx" / "blender" / "build.py"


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


def _clock(args) -> int:
    path = episode.episode_path(args.path)
    doc = episode.load(path)
    problems = episode.validate(doc).problems
    if not problems and "narration" not in doc:
        problems = [f"{path}: no narration; the clock is for a narrated episode"]
    if problems:
        print("\n".join(problems))
        return 1
    clock = narration.resolve(doc, path.parent, Path(args.words) if args.words else None)
    if clock.problems:
        print("\n".join(clock.problems))
        return 1
    for shot in doc["shots"]:
        start, frames, flexible = clock.shots[shot["id"]]
        was = f" (was {shot['frames']})" if frames != shot["frames"] else ""
        print(f"{shot['id']}\t{start}\t{frames}\t{'cut' if flexible else 'fixed'}{was}")
    print(f"{clock.end_f} frames, {clock.end_f / doc['fps']:.2f} s")
    if args.write:
        sheet = path.parent / "sound.json"
        narration.write(path, clock, sheet if sheet.is_file() else None)
        print(f"wrote {path}" + (f" and {sheet}" if sheet.is_file() else ""))
    return 0


def check_mix_length(audio: Path, doc: dict) -> None:
    """Refuse a mix that is not a WAV or whose length differs from the episode's by more than one frame."""
    try:
        with wave.open(str(audio), "rb") as w:
            seconds = w.getnframes() / w.getframerate()
    except (wave.Error, EOFError) as e:
        if str(e) == "unknown format: 3":
            raise ValueError(f"{audio}: float WAV; mix as s16le (16-bit PCM)") from None
        raise ValueError(f"{audio}: not a WAV ({e})") from None
    fps = doc["fps"]
    frames = sum(shot["frames"] for shot in doc["shots"])
    if abs(seconds * fps - frames) > 1:
        raise ValueError(f"{audio}: the mix runs {seconds * fps:.2f} frames, the episode {frames} frames at "
                         f"{fps} fps; mix again after the cut changed")


def _props(args) -> int:
    path = episode.episode_path(args.path)
    doc = episode.load(path)
    problems = episode.validate(doc).problems
    if problems:
        print("\n".join(problems))
        return 1
    audio = args.audio and Path(args.audio)
    try:
        if args.kind == "long":
            if audio:
                check_mix_length(audio, doc)
            out = assemble_long.long_props(path.parent, Path(args.frames), audio, Path(args.out))
        else:
            out = assemble.write_props(doc, path.parent, Path(args.frames), audio, Path(args.out))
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
    for line in gap_report(sheet, ep):
        print(line)
    credits_path = video / "assets.json"
    doc = json.loads(credits_path.read_text(encoding="utf-8")) if credits_path.exists() else {}
    doc["sounds"] = sound.credits(sheet, library, ep)
    credits_path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


def gap_report(sheet: dict, ep: dict) -> list[str]:
    """The Shorts' largest hit and bed gap lines; a long mix is gated by its Format's sound tokens instead."""
    if ep.get("format") == "roblox-family-long":
        return []
    lines = []
    for kind, limit in (("hit", sound.HIT_GAP_S), ("bed", sound.BED_GAP_S)):
        g = sound.gaps(sheet, ep)[kind]
        verdict = "ok" if g["max_s"] <= limit else "WARN"
        lines.append(f"largest {kind} gap: {g['max_s']:g} s (frames {g['from']}-{g['to']}) {verdict} "
                     f"(<= {limit:g} s)")
    return lines


def _screens(args) -> int:
    out = _video(args.path) / "screens"
    out.mkdir(parents=True, exist_ok=True)
    print(build_screens(out))
    return 0


def _render(args) -> int:
    path = episode.episode_path(args.path)
    if args.audio and episode.is_long(episode.load(path)):
        print("render --audio writes rbxshort.json for a Short; for a long episode render without it, "
              "then run python -m cf.rbx props <episode> --kind long --frames <out>/frames --audio <mix.wav> "
              "--out <rbxlong.json>")
        return 2
    blender = os.environ.get("CF_BLENDER", "/Applications/Blender.app/Contents/MacOS/Blender")
    cmd = [blender, "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code", "1",
           "--python", str(BUILDER), "--", str(path), "--out", str(Path(args.out).expanduser())]
    for flag in ("shots", "frames", "audio"):
        if getattr(args, flag):
            cmd += [f"--{flag}", getattr(args, flag)]
    if args.blend:
        cmd.append("--blend")
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(p for p in (str(REPO / "src"), env.get("PYTHONPATH")) if p)
    return subprocess.run(cmd, env=env).returncode


def _zones(args) -> int:
    video = Path(args.path).expanduser()
    render = video / "renders" / args.render
    path = render / "framing.json"
    if not path.is_file():
        print(f"{path} does not exist; a full-screen Short's render writes it: python -m cf.rbx render {video} "
              f"--out {render}")
        return 2
    framing = json.loads(path.read_text(encoding="utf-8"))
    style = zones.load_style(args.style) if args.style else zones.load_style()
    failures, exits = zones.classify(framing, style)
    for line in zones.lines(failures) + zones.lines(exits):
        print(line)
    if args.mp4:
        mp4 = Path(args.mp4).expanduser()
        mp4 = mp4 if mp4.is_file() else None
    else:
        named = f"{video.name}-{args.render}.mp4"
        mp4 = next((p for p in (video / named, video / "renders" / named) if p.is_file()), None)
    if args.mp4 and mp4 is None:
        print(f"{args.mp4} does not exist")
        return 2
    if args.sheet or mp4 is not None:
        out = Path(args.sheet).expanduser() if args.sheet else render / "zones.png"
        zones.sheet(framing, style, out, mp4=mp4, frames_dir=render / "frames", failures=failures)
        if mp4 is None:
            for line in zones.tile_lines(zones.tiles(framing, render / "frames")):
                print(line)
        print(f"sheet: {out} (from {mp4 or render / 'frames'})")
    frames = len({e["frame"] for e in failures})
    leaving = len({(e["frame"], e["handle"]) for e in exits if e["reason"] == "exit"})
    shaking = len({(e["frame"], e["handle"]) for e in exits if e["reason"] == "shake"})
    print(f"{len(failures)} problems on {frames} frames in {len(framing['shots'])} shots; "
          f"{leaving} exit frame{'' if leaving == 1 else 's'}; {shaking} shake frame{'' if shaking == 1 else 's'}")
    return 1 if failures else 0


def _pace(args) -> int:
    found = pace.inputs(Path(args.path), args.mix and Path(args.mix), args.sound and Path(args.sound),
                        args.episode and Path(args.episode))
    report = pace.run(found["video"], found["mix"], found["sound"], found["episode"], with_sound=not args.no_sound,
                      chapter=args.chapter)
    text = json.dumps(report, indent=1, ensure_ascii=False) + "\n"
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print("\n".join(pace.lines(report)))
    else:
        print(text, end="")
    return 0 if report["pass"] else 1


def _library_args(p) -> None:
    p.add_argument("--shared-root", help="where the Library cache and factory.db live (default: the shared root)")
    p.add_argument("--db", help="factory.db, opened read-only (default: <shared root>/factory.db)")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m cf.rbx", description="Roblox family Format tools")
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("validate", help="check an episode against cf-rbx-episode/1, /2 or /3 and its timing against "
                                        "the action library")
    v.add_argument("path", help="episode.json or a Video folder holding it")
    v.set_defaults(func=_validate)
    k = sub.add_parser("clock", help="lay a narrated episode's shots on its narration clock: one row per shot, "
                                     "then the length; --write puts the frames into episode.json and the slot cues "
                                     "of sound.json")
    k.add_argument("path", help="episode.json or a Video folder holding it")
    k.add_argument("--words", help="cf-toon-words/1 file to time the lines by (default: the episode's narration.words)")
    k.add_argument("--write", action="store_true", help="write the shots' frames and the slot cues")
    k.set_defaults(func=_clock)
    p = sub.add_parser("props", help="write overlays/rbxshort.mjs (short) or overlays/rbxlong.mjs (long) props from "
                                     "an episode and its frames")
    p.add_argument("path", help="episode.json or a Video folder holding it")
    p.add_argument("--kind", choices=("short", "long"), default="short",
                   help="short: rbxshort.json for a Short (letterbox or full); long: rbxlong.json for a long episode")
    p.add_argument("--frames", required=True, help="directory of NNNN.png (or .webp, long) by episode frame")
    p.add_argument("--audio", help="WAV of the mix (omit for a silent picture); long refuses one more than a frame "
                                   "off the episode length")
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
    sc = sub.add_parser("screens", help="draw the screen library into <video>/screens (screens/<id>.png)")
    sc.add_argument("path", help="episode.json or a Video folder holding it")
    sc.set_defaults(func=_screens)
    r = sub.add_parser("render", help="build and render the episode's shots in Blender (CF_BLENDER)")
    r.add_argument("path", help="episode.json or a Video folder holding it")
    r.add_argument("--out", required=True, help="render directory (frames/ inside)")
    r.add_argument("--shots", help="comma-separated shot ids (default: all)")
    r.add_argument("--frames", help="episode frames to render, e.g. 0-59 or 0,15,40-45 (stills for a sheet)")
    r.add_argument("--audio", help="WAV of the mix for the assembler props")
    r.add_argument("--blend", action="store_true", help="also save each built shot as <out>/<shot>.blend")
    r.set_defaults(func=_render)
    z = sub.add_parser("zones", help="check a full-screen Short's face boxes (renders/vNN/framing.json) against the "
                                     "title box and the face keep-in, and draw the zone sheet")
    z.add_argument("path", help="the Video folder")
    z.add_argument("--render", required=True, help="render version, e.g. v03 (renders/v03/framing.json)")
    z.add_argument("--mp4", help="MP4 to take each shot's mid-frame from (default: <video>/<name>-vNN.mp4 or "
                                 "<video>/renders/<name>-vNN.mp4 when one exists, else the render's stills)")
    z.add_argument("--sheet", help="zone sheet PNG (default: renders/vNN/zones.png, drawn when an MP4 is found)")
    z.add_argument("--style", help="style.json (default: formats/roblox-family/style.json)")
    z.set_defaults(func=_zones)
    pc = sub.add_parser("pace", help="measure a rendered long episode against the Format's pacing and sound "
                                     "acceptance (a JSON report, pass or fail per criterion)")
    pc.add_argument("path", help="a Video folder (its highest *-vNN.mp4) or an MP4")
    pc.add_argument("--mix", help="mix WAV (default: mix-vNN.wav of the same version, else the MP4's audio)")
    pc.add_argument("--sound", help="sound.json (default: beside the MP4)")
    pc.add_argument("--episode", help="episode.json (default: beside the MP4)")
    pc.add_argument("--no-sound", action="store_true", help="skip the sound criteria (a silent pilot)")
    pc.add_argument("--chapter", help="measure only this chapter's shots and frames (the length is not judged); the "
                                      "MP4 holds the whole episode or that chapter alone")
    pc.add_argument("--out", help="write the JSON report here and print one line per criterion (default: print "
                                  "the JSON)")
    pc.set_defaults(func=_pace)
    args = ap.parse_args(argv)
    try:
        return args.func(args)
    except episode.EpisodeError as e:
        print(e)
        return 2


if __name__ == "__main__":
    sys.exit(main())
