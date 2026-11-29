"""``python -m cf.rbx pace``: the pacing acceptance numbers of a rendered long episode, measured on its MP4, its
mix and its sheets against the Format's ``pacing`` and ``sound`` tokens (``docs/rbx-episode.md``, Pace)."""

from __future__ import annotations

import json
import re
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from cf import render_check as rc
from cf.rbx import episode as episode_mod
from cf.rbx.episode import format_style
from cf.rbx.sound import bed_segments, placed, rise_db, silence_ranges

DEFAULT_FORMAT = "roblox-family-long"


def tokens(episode: dict | None) -> dict:
    """The ``pacing`` and ``sound`` tokens of the episode's Format, or of the long Format without an episode."""
    style = format_style((episode or {}).get("format") or DEFAULT_FORMAT)
    return {"pacing": style.get("pacing", {}), "sound": style.get("sound", {})}


def criterion(value, lo=None, hi=None) -> dict:
    """``value`` with its bounds and whether it lies within them; ``None`` (nothing to measure) passes."""
    ok = value is None or ((lo is None or value >= lo) and (hi is None or value <= hi))
    out = {"value": value, "pass": bool(ok)}
    if lo is not None:
        out["min"] = lo
    if hi is not None:
        out["max"] = hi
    return out


def _runs(mask: np.ndarray) -> list[tuple[int, int]]:
    out, start = [], None
    for i, v in enumerate(mask):
        if v and start is None:
            start = i
        elif not v and start is not None:
            out.append((start, i))
            start = None
    if start is not None:
        out.append((start, len(mask)))
    return out


def _bounds(episode: dict) -> list[int]:
    return [0, *np.cumsum([s["frames"] for s in episode["shots"]]).tolist()]


def _cards(episode: dict) -> list[tuple[int, int]]:
    out = []
    for start, shot in zip(_bounds(episode), episode["shots"]):
        for ins in shot.get("inserts") or []:
            if isinstance(ins, dict) and ins.get("type") == "pov_card":
                out.append((start + ins["at"], start + ins["at"] + ins["frames"]))
    return out


def _chapters(episode: dict) -> dict[str, tuple[int, int]]:
    out: dict[str, tuple[int, int]] = {}
    for start, shot in zip(_bounds(episode), episode["shots"]):
        ch = shot.get("chapter")
        if ch is not None:
            lo = out.get(ch, (start, start))[0]
            out[ch] = (lo, start + shot["frames"])
    return out


def moving(c2: np.ndarray, episode: dict, tok: dict) -> tuple[np.ndarray, np.ndarray]:
    """Per frame, whether it moves (``c2`` over ``motion_pixel_share``; the frames around each cut count as
    moving) and whether it is measured (not under a POV card)."""
    n = len(c2)
    mv = c2 > tok["motion_pixel_share"]
    for b in _bounds(episode)[1:-1]:
        mv[max(0, b - 2):b + 2] = True
    keep = np.ones(n, bool)
    for a, e in _cards(episode):
        keep[a:e] = False
    return mv, keep


def picture(c2: np.ndarray, episode: dict) -> dict:
    """The picture criteria of ``episode`` from ``c2``, the per-frame share of changed pixels against two frames
    back (``motion``)."""
    tok = tokens(episode)["pacing"]
    fps = episode["fps"]
    mv, keep = moving(np.asarray(c2, float), episode, tok)
    minimum = tok["still_run_f"]
    still = [(a, e) for a, e in _runs(~mv) if e - a >= minimum and keep[a:e].all()]
    measured = int(keep.sum())
    per_min = 60 * fps / measured if measured else 0.0
    return {
        "motion_share": criterion(round(float(mv[keep].mean()), 3), lo=tok["motion_share_min"]),
        "still_runs_05_per_min": criterion(round(len(still) * per_min, 2), hi=tok["still_runs_05_per_min_max"]),
        "still_runs_1_per_min": criterion(round(sum(e - a >= fps for a, e in still) * per_min, 2),
                                          hi=tok["still_runs_1_per_min_max"]),
        "longest_still_s": criterion(round(max((e - a for a, e in still), default=0) / fps, 2),
                                     hi=tok["still_max_s"]),
        "still_share": criterion(round(sum(e - a for a, e in still) / measured, 3) if measured else 0.0,
                                 hi=tok["still_share_max"]),
        "gag_motion_share": _gag_motion(mv, keep, episode, tok),
        "card_motion_f": criterion(_card_motion(np.asarray(c2, float), episode, tok), hi=tok["card_motion_f"]),
    }


def _gag_motion(mv: np.ndarray, keep: np.ndarray, episode: dict, tok: dict) -> dict:
    gags = {}
    for ch, (a, e) in _chapters(episode).items():
        k = keep[a:e]
        if k.any():
            gags[ch] = round(float(mv[a:e][k].mean()), 3)
    worst = min(gags.values(), default=None)
    return {**criterion(worst, lo=tok["gag_motion_share_min"]), "gags": gags}


def _card_motion(c2: np.ndarray, episode: dict, tok: dict) -> int | None:
    """The most frames any POV card's end waits for the picture to move; the first frame after the card is
    skipped, since its difference still holds the card."""
    waits = []
    for _, end in _cards(episode):
        if end >= len(c2):
            continue
        moves = np.nonzero(c2[end + 1:] > tok["motion_pixel_share"])[0]
        waits.append(int(moves[0]) + 1 if len(moves) else len(c2) - end)
    return max(waits, default=None)


def _impulses(shot: dict) -> int:
    many = shot.get("impulses")
    if isinstance(many, list):
        return len(many)
    return 1 if shot.get("impulse") else 0


def _card_frames(shot: dict) -> int | None:
    for ins in shot.get("inserts") or []:
        if isinstance(ins, dict) and ins.get("type") == "pov_card":
            return ins["frames"]
    return None


def _end_face(shot: dict) -> int:
    switches = [f["at"] for c in shot.get("cast") or [] for f in c.get("faces") or [] if isinstance(f, dict)]
    return shot["frames"] - max(switches, default=0)


def _within(values: list, bounds) -> dict:
    lo, hi = bounds
    return {"value": values, "min": lo, "max": hi, "pass": all(lo <= v <= hi for v in values)}


def shots(episode: dict) -> dict:
    """The criteria the episode's cut decides: shot lengths, impulses, framings, POV cards and end faces. A
    shot with ``hold`` (the closing) and a card shot within its card plus ``card_shot_extra_f`` may run past
    ``max_hold_s``; each gag's end face is its last shot without ``hold``, held from its last face switch."""
    tok = tokens(episode)["pacing"]
    fps = episode["fps"]
    all_shots = episode["shots"]
    lengths = np.array([s["frames"] for s in all_shots]) / fps
    over = []
    for s, sec in zip(all_shots, lengths):
        card = _card_frames(s)
        exempt = "hold" in s or (card is not None and s["frames"] <= card + tok["card_shot_extra_f"])
        if sec > tok["max_hold_s"] and not exempt:
            over.append(s["id"])
    ends: dict[str, int] = {}
    for s in all_shots:
        if "hold" not in s and s.get("chapter") is not None:
            ends[s["chapter"]] = _end_face(s)
    lo, hi = tok["median_shot_s"]
    n = len(all_shots)
    cards = [f for f in map(_card_frames, all_shots) if f is not None]
    return {
        "median_shot_s": criterion(round(float(np.median(lengths)), 2), lo=lo, hi=hi),
        "long_shot_share": criterion(round(float((lengths > tok["long_shot_s"]).mean()), 3),
                                     hi=tok["long_shot_share_max"]),
        "shots_over_max": {**criterion(len(over), hi=0), "shots": over},
        "impulses_per_shot": criterion(round(sum(map(_impulses, all_shots)) / n, 2), lo=tok["impulses_per_shot_min"]),
        "wide_share": criterion(round(sum(s.get("camera") == "wide" for s in all_shots) / n, 3),
                                hi=tok["wide_share_max"]),
        "pov_card_frames": _within(cards, tok["pov_card_frames"]),
        "end_face_f": {**_within(list(ends.values()), tok["end_face_f"]), "gags": ends},
    }


def sound(samples: np.ndarray, rate: int, sheet: dict, episode: dict) -> dict:
    """The sound criteria of the mono mix ``samples`` at ``rate`` against its cue ``sheet`` and ``episode``."""
    tok = tokens(episode)["sound"]
    fps = episode["fps"]
    dur = len(samples) / rate
    cues = placed(sheet, episode)
    hits = [c for c in cues if c["kind"] != "bed"]
    rises = rise_db(samples, rate, [c["at"] / fps for c in hits])
    audible = sum(r >= tok["audible_rise_db"] for r in rises)
    return {
        "audible_share": {**criterion(round(audible / len(hits), 3) if hits else None,
                                      lo=tok["audible_share_min"]), "rise_db": rises},
        "audible_per_min": criterion(round(audible / dur * 60, 2), lo=tok["audible_per_min_min"]),
        **_density([c["at"] for c in hits], sum(s["frames"] for s in episode["shots"]), fps, tok),
        "max_hit_gap_s": _hit_gaps([c["at"] for c in hits], silence_ranges(sheet, episode), fps, tok),
        **_interjections([c["at"] for c in hits if c["kind"] == "interjection"], episode, dur, tok),
        "bed_segment_median_s": _bed(sheet, episode, tok),
        **_signal(np.asarray(samples, np.float64), rate, silence_ranges(sheet, episode), fps, tok),
    }


def _bed(sheet: dict, episode: dict, tok: dict) -> dict:
    seconds = [round(f / episode["fps"], 3) for f in bed_segments(sheet, episode)]
    median = round(float(np.median(seconds)), 3) if seconds else None
    return {**criterion(median, hi=tok["bed_change_max_s"]), "segments_s": seconds}


FLOOR_HOP_S = 0.025
FLOOR_WINDOW = 1024
DEAD_BLOCK = 4
FLOOR_BLOCK = 20
FLOOR_DROP_DB = 25
LEVEL_HOP_S = 0.01
LEVEL_BLOCK = 50


def _frame_db(x: np.ndarray, hop: int, n: int, pad: bool) -> np.ndarray:
    y = np.r_[x, np.zeros(n)] if pad else x
    if len(y) < n:
        y = np.r_[y, np.zeros(n - len(y))]
    frames = np.lib.stride_tricks.sliding_window_view(y, n)[::hop]
    if pad:
        frames = frames[:max(1, len(x) // hop)]
    return 10 * np.log10((frames ** 2).mean(1) + 1e-12)


def _signal(x: np.ndarray, rate: int, silence: list[tuple[int, int]], fps: int, tok: dict) -> dict:
    """Dead air, bed presence and bed level of the mono mix ``x``, as the v05 measurements took them: 25 ms
    frames of 1024 samples against their 95th percentile; dead air is a run of at least ``dead_air_s`` of 100 ms
    blocks under ``dead_air_db`` that no marked silence covers; the bed is present in a 0.5 s window whose 10th
    percentile frame is within 25 dB; the bed level is the median of the 10th percentile of 20 ms RMS in 0.5 s
    windows against the 95th percentile."""
    hop = int(rate * FLOOR_HOP_S)
    db = _frame_db(x, hop, FLOOR_WINDOW, pad=True)
    ref = np.percentile(db, 95)
    nb = len(db) // DEAD_BLOCK
    dead = db[:nb * DEAD_BLOCK].reshape(nb, DEAD_BLOCK).max(1) < ref + tok["dead_air_db"]
    block_s = DEAD_BLOCK * hop / rate
    covered = [(lo / fps, hi / fps) for lo, hi in silence]
    runs = [(a * block_s, e * block_s) for a, e in _runs(dead)
            if (e - a) * block_s >= tok["dead_air_s"] - 1e-9]
    open_runs = [r for r in runs if not any(lo <= r[0] + 1e-9 and r[1] <= hi + 1e-9 for lo, hi in covered)]
    nw = len(db) // FLOOR_BLOCK
    floor = np.percentile(db[:nw * FLOOR_BLOCK].reshape(nw, FLOOR_BLOCK), 10, axis=1) > ref - FLOOR_DROP_DB
    lhop = int(rate * LEVEL_HOP_S)
    ldb = _frame_db(x, lhop, 2 * lhop, pad=False)
    lref = np.percentile(ldb, 95)
    nl = len(ldb) // LEVEL_BLOCK
    level = np.percentile(ldb[:nl * LEVEL_BLOCK].reshape(nl, LEVEL_BLOCK), 10, axis=1) - lref
    return {
        "dead_air_runs": {**criterion(len(open_runs), hi=0),
                          "runs_s": [[round(a, 2), round(e, 2)] for a, e in open_runs]},
        "dead_air_share": {"value": round(float(dead.mean()), 3) if nb else 0.0},
        "bed_present": criterion(round(float(floor.mean()), 3) if nw else None, lo=tok["bed_present_min"]),
        "bed_level_db": criterion(round(float(np.median(level)), 2) if nl else None, lo=tok["bed_level_db_min"]),
    }


def _window_counts(hits: list[int], frames: int, width: int) -> np.ndarray:
    h = np.sort(np.asarray(hits, int))
    starts = np.arange(0, max(0, frames - width) + 1)
    return np.searchsorted(h, starts + width) - np.searchsorted(h, starts)


def _density(hits: list[int], frames: int, fps: int, tok: dict) -> dict:
    lo, hi = tok["hits_per_min"]
    per_min = _window_counts(hits, frames, 60 * fps)
    if frames < 60 * fps:
        per_min = np.round(per_min * 60 * fps / frames, 1)
    per_s = _window_counts(hits, frames, fps)
    span = [float(per_min.min()), float(per_min.max())] if frames < 60 * fps else [int(per_min.min()),
                                                                                   int(per_min.max())]
    return {"hits_per_min": {"value": span, "min": lo, "max": hi, "pass": bool(lo <= span[0] and span[1] <= hi)},
            "hits_per_s_max": criterion(int(per_s.max()), hi=tok["max_hits_per_s"])}


def _hit_gaps(hits: list[int], silence: list[tuple[int, int]], fps: int, tok: dict) -> dict:
    """The longest gap between consecutive non-bed cues that no marked silence covers, and every gap over
    ``max_hit_gap_s`` (seconds, from and to)."""
    h = sorted(hits)
    open_gaps = [(a, b) for a, b in zip(h, h[1:]) if not any(lo <= a and b <= hi for lo, hi in silence)]
    longest = max((b - a for a, b in open_gaps), default=0) / fps
    limit = tok["max_hit_gap_s"]
    return {**criterion(round(longest, 3), hi=limit),
            "gaps": [[a / fps, b / fps] for a, b in open_gaps if (b - a) / fps > limit]}


def _interjections(at: list[int], episode: dict, dur: float, tok: dict) -> dict:
    gags = {ch: sum(a <= t < e for t in at) for ch, (a, e) in _chapters(episode).items()}
    return {"interjections_per_min": criterion(round(len(at) / dur * 60, 2), lo=tok["interjections_per_min_min"]),
            "interjections_per_gag": {**criterion(min(gags.values(), default=None),
                                                  lo=tok["interjections_per_gag_min"]), "gags": gags}}


MOTION_SIZE = (320, 180)
ANALYSIS_RATE = 22050


def size_criterion(width: int, height: int, episode: dict | None) -> dict:
    """The MP4 must be the Format's final: its canvas times ``canvases.final.scale`` (3840x2160 for the long).
    The 1x preview fails, with a note saying so."""
    style = format_style((episode or {}).get("format") or DEFAULT_FORMAT)
    canvas, scale = style["canvas"], style["canvases"]["final"]["scale"]
    expected = [canvas["width"] * scale, canvas["height"] * scale]
    out = {"value": [width, height], "expected": expected, "pass": [width, height] == expected}
    if [width, height] == [canvas["width"], canvas["height"]]:
        out["note"] = "the 1080 preview; render the final with --size final and --canvas final"
    return out


def motion(video: Path, level: int) -> np.ndarray:
    """Per frame of ``video`` at 30 fps, scaled to ``MOTION_SIZE`` grey, the share of pixels that differ by more
    than ``level`` from two frames back, centred (frame ``i`` compares ``i + 1`` with ``i - 1``)."""
    w, h = MOTION_SIZE
    size = w * h
    proc = subprocess.Popen([rc.FFMPEG, "-v", "error", "-nostdin", "-i", str(video), "-vf",
                             f"fps=30,scale={w}:{h}:flags=area,format=gray", "-f", "rawvideo", "-"],
                            stdout=subprocess.PIPE)
    before, last, out = None, None, []
    while len(buf := proc.stdout.read(size)) == size:
        frame = np.frombuffer(buf, np.uint8).astype(np.int16)
        out.append(0.0)
        if before is not None:
            out[-2] = float((np.abs(frame - before) > level).mean())
        before, last = last, frame
    if proc.wait():
        raise RuntimeError(f"ffmpeg could not decode {video}")
    return np.array(out)


def _mono(path: Path) -> np.ndarray:
    done = subprocess.run([rc.FFMPEG, "-v", "error", "-nostdin", "-i", str(path), "-map", "0:a:0", "-ac", "1",
                           "-ar", str(ANALYSIS_RATE), "-f", "f32le", "-"], capture_output=True, check=True)
    return np.frombuffer(done.stdout, np.float32)


def _version(p: Path) -> int:
    m = re.search(r"-v(\d+)$", p.stem)
    return int(m.group(1)) if m else -1


def inputs(path: Path, mix: Path | None = None, sheet: Path | None = None,
           episode: Path | None = None) -> dict[str, Path | None]:
    """The MP4, mix, cue sheet and episode to measure: a Video folder gives its highest ``*-vNN.mp4``, the
    ``mix-vNN.wav`` of the same version and its ``sound.json`` and ``episode.json``; an MP4 gives the sheets
    beside it. An explicit path wins; a file that is not there is left out."""
    path = Path(path).expanduser()
    if path.is_dir():
        cuts = sorted((p for p in path.glob("*.mp4") if _version(p) >= 0), key=_version)
        if not cuts:
            raise episode_mod.EpisodeError(f"{path}: no *-vNN.mp4 to measure")
        video, folder = cuts[-1], path
    else:
        video, folder = path, path.parent
    if mix is None and _version(video) >= 0:
        mix = folder / f"mix-v{_version(video):02d}.wav"
    found = {"video": video, "mix": mix, "sound": sheet or folder / "sound.json",
             "episode": episode or folder / "episode.json"}
    return {k: (Path(v).expanduser() if v and Path(v).expanduser().is_file() else None) if k != "video" else v
            for k, v in found.items()}


def validation(path: Path) -> dict:
    """``python -m cf.rbx validate`` on the episode: its problems fail the gate; its warnings, heuristics such
    as the motion warnings, are counted and listed but pass, since the pixel motion criteria gate the picture."""
    from cf.rbx import timing

    f = episode_mod.check_path(path)
    warnings = [*f.warnings, *([] if f.problems else timing.check_timing(episode_mod.load(path)))]
    lines = [*f.problems, *(f"WARN {w}" for w in warnings)]
    return {"value": {"problems": len(f.problems), "warnings": len(warnings)}, "pass": not f.problems,
            "lines": lines}


def chapter_part(episode: dict, sheet: dict | None, chapter: str) -> tuple[dict, dict | None, tuple[int, int]]:
    """``episode`` cut down to the shots of ``chapter``, its cue ``sheet`` cut to the cues of those shots (a bed
    that plays to a shot outside it plays to the chapter's end, and silence ranges outside it are dropped), and
    the chapter's frame range in the whole episode."""
    span = _chapters(episode).get(chapter)
    if span is None:
        raise episode_mod.EpisodeError(f"the episode has no chapter {chapter!r}")
    part = {**episode, "shots": [s for s in episode["shots"] if s.get("chapter") == chapter]}
    if sheet is None:
        return part, None, span
    ids = {s["id"] for s in part["shots"]}

    def inside(anchor) -> bool:
        return isinstance(anchor, dict) and anchor.get("shot") in ids

    cues = []
    for c in sheet.get("cues") or []:
        if c.get("shot") in ids:
            cues.append({**c, "until": "end"} if "until" in c and not inside(c["until"]) else c)
    silence = [r for r in sheet.get("silence") or [] if inside(r.get("from")) and inside(r.get("until"))]
    return part, {**sheet, "cues": cues, "silence": silence}, span


def _has_audio(path: Path) -> bool:
    return any(s["codec_type"] == "audio" for s in rc.ffprobe(path)["streams"])


def _loudness(audio: Path, seconds: tuple[float, float] | None) -> dict:
    """The loudnorm measurement of ``audio``, or of the ``(start, duration)`` seconds of it."""
    if seconds is None:
        return rc.measure_loudness(audio)
    with tempfile.TemporaryDirectory(prefix="cf-rbx-pace-") as tmp:
        part = Path(tmp) / "part.wav"
        subprocess.run([rc.FFMPEG, "-v", "error", "-nostdin", "-y", "-ss", f"{seconds[0]:.6f}", "-t",
                        f"{seconds[1]:.6f}", "-i", str(audio), "-map", "0:a:0", "-c:a", "pcm_f32le", str(part)],
                       check=True)
        return rc.measure_loudness(part)


def run(video: Path, mix: Path | None = None, sheet_path: Path | None = None,
        episode_path: Path | None = None, *, with_sound: bool = True, chapter: str | None = None) -> dict:
    """The pace report of ``video``: picture criteria from its frames and the episode, sound criteria from the
    mix (or the MP4's audio) and the cue sheet, with ``pass`` and the names that ``failed``. Without
    ``with_sound``, or with no mix and an MP4 without audio, the sound is skipped and ``sound_skipped`` says why.
    With ``chapter``, only that chapter's shots and frames are measured, from an MP4 of the whole episode or of
    that chapter alone, and the length is reported but not judged."""
    ep = episode_mod.load(episode_path) if episode_path else None
    sheet = json.loads(Path(sheet_path).read_text(encoding="utf-8")) if sheet_path else None
    probe = rc.ffprobe(video)
    vs = next(s for s in probe["streams"] if s["codec_type"] == "video")
    num, den = (int(x) for x in vs["r_frame_rate"].split("/"))
    fps = round(num / den, 3)
    tok = tokens(ep)
    c2 = motion(video, tok["pacing"]["motion_pixel_level"])
    span = None
    if chapter is not None:
        if ep is None:
            raise episode_mod.EpisodeError("--chapter needs the episode")
        whole = sum(s["frames"] for s in ep["shots"])
        ep, sheet, span = chapter_part(ep, sheet, chapter)
        if abs(len(c2) - whole) <= 1:
            c2 = c2[span[0]:span[1]]
        elif abs(len(c2) - (span[1] - span[0])) > 1:
            raise episode_mod.EpisodeError(f"{video}: {len(c2)} frames, neither the episode ({whole}) nor chapter "
                                           f"{chapter} ({span[1] - span[0]})")
    frames = len(c2)
    measured = ep if ep else {"fps": 30, "shots": [{"id": "all", "frames": frames}]}
    lo, hi = tok["pacing"]["length_s"]
    length = criterion(round(frames / 30, 3), lo=lo, hi=hi)
    if chapter is not None:
        length = {"value": length["value"], "skipped": f"--chapter {chapter}"}
    pic = {"length_s": length,
           "size": size_criterion(vs["width"], vs["height"], ep),
           "fps": {"value": fps, "expected": 30, "pass": fps == 30},
           **picture(c2, measured)}
    if ep:
        pic = {"validate": validation(episode_path), **pic, **shots(ep)}
    audio = mix or video
    skipped = None
    if not with_sound:
        skipped = "--no-sound"
    elif mix is None and not _has_audio(video):
        skipped = f"{video.name} has no audio stream and no mix was found; pass --mix to measure the sound"
    snd: dict = {}
    if skipped is None:
        samples = _mono(audio)
        seconds = None
        if span is not None:
            ep_fps = ep["fps"]
            heard = len(samples) * ep_fps / ANALYSIS_RATE
            if abs(heard - whole) <= 1:
                samples = samples[span[0] * ANALYSIS_RATE // ep_fps:span[1] * ANALYSIS_RATE // ep_fps]
                seconds = (span[0] / ep_fps, (span[1] - span[0]) / ep_fps)
            elif abs(heard - (span[1] - span[0])) > 1:
                raise episode_mod.EpisodeError(f"{audio}: {heard:.1f} frames of sound, neither the episode ({whole}) "
                                               f"nor chapter {chapter} ({span[1] - span[0]})")
        if ep and sheet is not None:
            snd = sound(samples, ANALYSIS_RATE, sheet, ep)
        elif ep:
            snd = _signal(samples.astype(np.float64), ANALYSIS_RATE, [], ep["fps"], tok["sound"])
        loud = _loudness(audio, seconds)
        lo, hi = tok["sound"]["lufs"]
        snd["lufs"] = criterion(loud["input_i"], lo=lo, hi=hi)
        snd["true_peak_db"] = criterion(loud["input_tp"], hi=tok["sound"]["max_tp_db"])
    failed = [k for part in (pic, snd) for k, v in part.items() if not v.get("pass", True)]
    return {"video": str(video), "mix": str(mix) if mix else None,
            "sound_sheet": str(sheet_path) if sheet_path else None,
            "episode": str(episode_path) if episode_path else None, "chapter": chapter,
            "picture": pic, "sound": snd, **({"sound_skipped": skipped} if skipped else {}),
            "failed": failed, "pass": not failed}


def lines(report: dict) -> list[str]:
    """One line per criterion: PASS or FAIL, its name, value and bounds."""
    out = []
    for part in ("picture", "sound"):
        for name, c in report[part].items():
            if "skipped" in c:
                verdict = "SKIP"
            elif "pass" not in c:
                verdict = "INFO"
            else:
                verdict = "PASS" if c["pass"] else "FAIL"
            bounds = "".join(f" {k} {c[k]}" for k in ("min", "max", "expected") if k in c)
            out.append(f"{verdict} {name}: {c['value']}{bounds}")
    if report.get("sound_skipped"):
        out.append(f"SKIP sound: {report['sound_skipped']}")
    out.append(f"{'PASS' if report['pass'] else 'FAIL'}: {len(report['failed'])} failed")
    return out
