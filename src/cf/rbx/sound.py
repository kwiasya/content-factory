"""The sound of a Roblox family episode: the cue sheet ``sound.json`` drafted from the episode's sound hints, and
its mix into ``audio/mix.wav`` (``docs/rbx-episode.md``, Mix)."""

from __future__ import annotations

import json
import re
import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np

from cf import render_check as rc
from cf.library import refs
from cf.rbx.episode import SOUND_KINDS

SCHEMA = "cf-rbx-sound/2"
SCHEMA_V1 = "cf-rbx-sound/1"
TARGET_LUFS = {"bed": -24.0, "hit": -16.0, "stinger": -15.0, "interjection": -14.0, "sfx": -18.0}
MAX_DUR_S = {"hit": 1.5, "stinger": 2.5, "interjection": 2.0, "sfx": 2.0}
CUE_PEAK_DBTP = -1.0
GAIN_RANGE_DB = (-30.0, 12.0)
TAIL_FADE_S = 0.05
END_FADE_S = 0.015
BED_EDGE_FADE_S = 0.02
MIN_REST_S = 1.0
MIN_PIECE_S = 0.25
ONSET_DB = -40.0
MIN_WINDOW_S = 0.4
RATE = 48000
HIT_GAP_S = 1.5
BED_GAP_S = 4.0
SEAM_PAD_S = 1.0
SEAM_EDGE_S = 0.02
SEAM_NEAR_S = 0.25
SEAM_RMS_DB = 3.0
MIX_TP = rc.TARGET_TP - rc.TP_MARGIN
LIMIT_DBFS = MIX_TP - 1.0


def onset_s(asset) -> float:
    """Where the source of ``asset`` first rises above ``ONSET_DB`` dBFS; 0 when it starts loud or its file
    cannot be decoded (the mix then names the file)."""
    done = subprocess.run([rc.FFMPEG, "-hide_banner", "-nostats", "-nostdin", "-i", str(asset.path), "-af",
                           f"silencedetect=n={ONSET_DB:g}dB:d=0.02", "-f", "null", "-"],
                          capture_output=True, text=True)
    first = re.search(r"silence_start: (-?[\d.e+-]+)", done.stderr)
    end = re.search(r"silence_end: ([\d.]+)", done.stderr)
    if done.returncode or not first or not end or abs(float(first.group(1))) > 0.005:
        return 0.0
    return round(min(float(end.group(1)), max(0.0, asset.duration_s - 0.05)), 3)


def loudness(asset) -> dict:
    """The Library's measured loudness of ``asset``, else a loudnorm measurement of its file."""
    if asset.loudness:
        return asset.loudness
    m = rc.measure_loudness(Path(asset.path))
    return {"i": m["input_i"], "tp": m["input_tp"]}


def window_loudness(asset, start: float, dur: float) -> dict:
    """The loudness of the ``dur`` seconds of ``asset`` from ``start``, the part a cue plays. A window shorter than
    ``MIN_WINDOW_S`` (one loudness block), a silent one or one ffmpeg cannot read falls back to ``loudness``."""
    if dur >= MIN_WINDOW_S:
        done = subprocess.run([rc.FFMPEG, "-hide_banner", "-nostats", "-nostdin", "-i", str(asset.path), "-af",
                               f"atrim=start={_s(start)}:duration={_s(dur)},{rc._loudnorm_filter(-24.0, -2.0)}",
                               "-f", "null", "-"], capture_output=True, text=True)
        try:
            m = rc.parse_loudnorm(done.stderr) if done.returncode == 0 else {}
        except ValueError:
            m = {}
        i, tp = m.get("input_i"), m.get("input_tp")
        if _num(i) and _num(tp) and i > rc.SILENCE_LUFS:
            return {"i": i, "tp": tp}
    return loudness(asset)


def gain_db(kind: str, loudness: dict) -> float:
    """The gain that brings a source of ``loudness`` to its kind's target, lowered until its true peak stays at
    ``CUE_PEAK_DBTP``."""
    g = min(TARGET_LUFS[kind] - loudness["i"], CUE_PEAK_DBTP - loudness["tp"])
    return round(max(GAIN_RANGE_DB[0], min(GAIN_RANGE_DB[1], g)), 2)


def _one_shot(kind: str, asset) -> dict:
    start = onset_s(asset)
    rest = asset.duration_s - start
    dur = round(min(rest, MAX_DUR_S[kind]), 3)
    return {"src_start": start, "dur": dur, "gain_db": gain_db(kind, window_loudness(asset, start, dur)),
            "fade_in": 0.0, "fade_out": TAIL_FADE_S if dur < rest else 0.0}


def _frames_left(a, off: float, fps: int) -> int:
    return int(round((a.duration_s - off) * fps, 6))


def _bed(span: tuple[int, int], names: list[str], library, fps: int, used: dict) -> list[dict]:
    """The bed cues of one span, at absolute frames: the span's refs in order, each one continuous run to its
    end, the last one looping. A ref used in an earlier span continues where it stopped there, from its onset once
    less than ``MIN_REST_S`` of it is left. A source that would end less than ``MIN_PIECE_S`` before the span does
    starts earlier to cover it, never before its onset; when it is too short for that, the piece that would follow
    it is dropped and the rest of the span stays silent. A run that reaches the span's end gets ``end`` (the
    frame it is anchored to) in place of ``dur``."""
    c0, c1 = span
    assets = [library.resolve(n) for n in names]
    onsets = [onset_s(a) for a in assets]

    def start_of(k: int) -> float:
        off = used.get(names[k], onsets[k])
        return off if assets[k].duration_s - off >= MIN_REST_S else onsets[k]

    cues = []
    k, off, t = 0, start_of(0), c0
    while t < c1:
        a = assets[k]
        short = (c1 - t) - _frames_left(a, off, fps)
        if 0 < short < MIN_PIECE_S * fps:
            off = round(max(onsets[k], a.duration_s - (c1 - t) / fps), 3)
        take = min(max(1, _frames_left(a, off, fps)), c1 - t)
        if t > c0 and take < MIN_PIECE_S * fps:
            break
        cue = {"ref": names[k], "kind": "bed", "at": t, "src_start": round(off, 3),
               "gain_db": gain_db("bed", window_loudness(a, round(off, 3), take / fps)),
               "fade_in": BED_EDGE_FADE_S, "fade_out": BED_EDGE_FADE_S}
        cues.append({**cue, "end": c1} if t + take == c1 else {**cue, "dur": round(take / fps, 3)})
        off += take / fps
        used[names[k]] = off
        t += take
        if _frames_left(a, off, fps) < 1:
            if k < len(names) - 1:
                k += 1
                off = start_of(k)
            else:
                off = onsets[k]
    return cues


def _cuts(episode: dict) -> tuple[list[int], int]:
    cuts, t = [], 0
    for shot in episode["shots"]:
        cuts.append(t)
        t += shot["frames"]
    return cuts, t


def _in_shot(frame: int, cuts: list[int], episode: dict) -> tuple[str, int]:
    i = max(j for j, c in enumerate(cuts) if c <= frame)
    return episode["shots"][i]["id"], frame - cuts[i]


def _anchor(frame: int, episode: dict) -> dict | str:
    """The ``until`` of an end at episode ``frame``: the shot and frame in it, or ``"end"`` at the episode end,
    which follows the end through any retime."""
    cuts, frames = _cuts(episode)
    if frame >= frames:
        return "end"
    shot, at = _in_shot(frame, cuts, episode)
    return {"shot": shot, "at": at}


def draft(episode: dict, library) -> dict:
    """The cue sheet for ``episode``: one cue per ``@sfx/...`` ref of its sound hints, at its frame in its shot; a
    ``bed`` hint starts a bed span that runs to the next one, and the run that reaches it is anchored there with
    ``until``. A hint without a ref the Library resolves goes to ``unplaced``."""
    fps = episode["fps"]
    cues: list[dict] = []
    beds: list[tuple[int, list[str]]] = []
    unplaced: list[dict] = []
    cuts, frames = _cuts(episode)
    for shot, start in zip(episode["shots"], cuts):
        for hint in shot.get("sound", []):
            found = [r for r in refs.find(hint.get("hint", "")) if library.resolve(r) is not None]
            if not found:
                unplaced.append({"shot": shot["id"], "at": hint["at"], "kind": hint["kind"],
                                 "hint": hint.get("hint", "")})
            elif hint["kind"] == "bed":
                beds.append((start + hint["at"], found))
            else:
                cues.append({"ref": found[0], "kind": hint["kind"], "abs": start + hint["at"], "shot": shot["id"],
                             "at": hint["at"], **_one_shot(hint["kind"], library.resolve(found[0]))})
    beds.sort(key=lambda b: b[0])
    used: dict[str, float] = {}
    for j, (at, names) in enumerate(beds):
        end = beds[j + 1][0] if j + 1 < len(beds) else frames
        if end > at:
            for c in _bed((at, end), names, library, fps, used):
                shot, rel = _in_shot(c["at"], cuts, episode)
                c = {**c, "abs": c["at"], "shot": shot, "at": rel}
                if "end" in c:
                    c["until"] = _anchor(c.pop("end"), episode)
                cues.append(c)
    cues.sort(key=lambda c: (c["abs"], c["kind"] != "bed"))
    return {"schema": SCHEMA, "fps": fps, "cues": [{k: v for k, v in c.items() if k != "abs"} for c in cues],
            "unplaced": unplaced}


class SheetError(ValueError):
    """A cue sheet that cannot be mixed against its episode."""


def upgrade(sheet: dict, episode: dict) -> dict:
    """``sheet`` as ``SCHEMA`` with its bed ends anchored. A ``cf-rbx-sound/1`` sheet, whose frames count from the
    episode start, gets each cue's frame in the shot that holds it, provided the episode still has the length and
    shot starts it was drafted for; otherwise ``SheetError``. A bed with a ``dur`` that ends, at or after the end
    of the shot it starts in, on the next bed, on the episode end or on a cut before the next bed gets ``until``
    there in place of ``dur``, so a later retime moves its end with that boundary. Every other field, hand edits
    included, is kept; a sheet with nothing to change comes back as it is."""
    if sheet.get("schema") not in (SCHEMA, SCHEMA_V1):
        raise SheetError(f"sound.json: unknown schema {sheet.get('schema')!r}; expected {SCHEMA!r}")
    cuts, frames = _cuts(episode)
    if sheet["schema"] == SCHEMA_V1:
        if (sheet.get("fps"), sheet.get("frames"), sheet.get("cuts", cuts)) != (episode["fps"], frames, cuts):
            raise SheetError(f"sound.json: the episode was retimed after this {SCHEMA_V1} sheet was drafted "
                             f"(sheet {sheet.get('frames')} frames at {sheet.get('fps')} fps, episode {frames} at "
                             f"{episode['fps']}), and its frames count from the episode start, so they cannot "
                             f"move with their shots; draft it again with `python -m cf.rbx cues <video> --force`, "
                             f"or fix it by hand")

        def rel(item: dict) -> dict:
            at = item.get("at")
            if not isinstance(at, int) or not 0 <= at < frames:
                return item
            shot, off = _in_shot(at, cuts, episode)
            return {**item, "shot": shot, "at": off}

        out = {k: v for k, v in sheet.items() if k not in ("frames", "cuts")}
        sheet = {**out, "schema": SCHEMA, "cues": [rel(c) for c in sheet.get("cues") or []],
                 "unplaced": [rel(u) for u in sheet.get("unplaced") or []]}
    anchored = _anchor_beds(sheet, episode)
    return sheet if anchored == sheet["cues"] else {**sheet, "cues": anchored}


EPISODE_END = "<end>"


def _starts(episode: dict) -> dict:
    """Each shot's first episode frame, and the episode length under ``EPISODE_END`` (no shot id has ``<``)."""
    cuts, frames = _cuts(episode)
    return {**{s["id"]: t for s, t in zip(episode["shots"], cuts)}, EPISODE_END: frames}


def _until_at(u, starts: dict) -> int | None:
    return starts[EPISODE_END] if u == "end" else _abs(u, starts) if isinstance(u, dict) else None


def _abs(item: dict, starts: dict) -> int | None:
    at = item.get("at")
    if item.get("shot") not in starts or not isinstance(at, int) or isinstance(at, bool):
        return None
    return starts[item["shot"]] + at


def _anchor_beds(sheet: dict, episode: dict) -> list[dict]:
    fps, frames = episode["fps"], _cuts(episode)[1]
    starts = _starts(episode)
    lengths = {s["id"]: s["frames"] for s in episode["shots"]}
    cues = list(sheet.get("cues") or [])
    boundaries = {*_cuts(episode)[0][1:], frames}
    beds = sorted((a, k) for k, c in enumerate(cues) if c.get("kind") == "bed" and (a := _abs(c, starts)) is not None)
    last = episode["shots"][-1]
    for j, (a, k) in enumerate(beds):
        c = cues[k]
        if c.get("until") == {"shot": last["id"], "at": last["frames"]}:
            cues[k] = {**c, "until": "end"}
            continue
        if "until" in c or not _num(c.get("dur")):
            continue
        end = a + round(c["dur"] * fps)
        nxt = beds[j + 1][0] if j + 1 < len(beds) else frames
        reaches = end == nxt or (end < nxt and end in boundaries)
        if reaches and end >= starts[c["shot"]] + lengths[c["shot"]]:
            cues[k] = {**{x: v for x, v in c.items() if x != "dur"}, "until": _anchor(end, episode)}
    return cues


REQUIRED = ("ref", "kind", "shot", "at")


def check(sheet: dict, episode: dict, library) -> list[str]:
    """One line per reason ``sheet`` cannot be mixed against ``episode``: a sheet that cannot be upgraded or is at
    another fps gives that one reason; otherwise one line per cue that does not fit its shot or is wrong, then one
    per bed that overlaps the next bed, or is followed by more than ``MIN_PIECE_S`` of silence before the next bed
    or the episode end that no ``silence_before`` (on the next bed) or ``silence_after`` marks as meant, or, without
    ``until``, stops short of the next bed in a later shot when its source has not run out. In a loop
    (``"loop": true``) the bed after the last is the first, a loop later, so one silence can span the seam, and a
    cue may not be longer than the loop."""
    try:
        sheet = upgrade(sheet, episode)
    except SheetError as e:
        return [str(e)]
    if sheet.get("fps") != episode["fps"]:
        return [f"sound.json: the sheet is at {sheet.get('fps')} fps and the episode at {episode['fps']}; draft it "
                f"again with `python -m cf.rbx cues <video> --force`"]
    if not isinstance(sheet.get("loop", False), bool):
        return ["sound.json: loop must be true or false"]
    loop = _loops(sheet)
    cues = sheet.get("cues") or []
    if not cues:
        return ["sound.json: no cues; the mix would be silent"]
    lengths = {s["id"]: s["frames"] for s in episode["shots"]}
    starts = _starts(episode)

    def where(k: int, c: dict) -> str:
        return f"cues[{k}] {c.get('ref')} {c.get('shot')}+{c.get('at')}"

    problems = []
    for k, c in enumerate(cues):
        problem = _cue_problem(c, lengths, starts, episode["fps"], library, loop)
        if problem:
            problems.append(f"{where(k, c)}: {problem}")
    if problems:
        return problems
    frames, fps = _cuts(episode)[1], episode["fps"]
    spans = []
    for a, k in sorted((_abs(c, starts), k) for k, c in enumerate(cues) if c["kind"] == "bed"):
        c = _full(cues[k], library.resolve(cues[k]["ref"]), starts, fps, loop)
        spans.append((a, a + round(c["dur"] * fps), k, c))
    for j, (a, end, k, c) in enumerate(spans):
        seam = loop and j + 1 == len(spans)
        nc = spans[(j + 1) % len(spans)][3] if j + 1 < len(spans) or loop else None
        nxt = spans[j + 1][0] if j + 1 < len(spans) else spans[0][0] + frames if loop else frames
        at = f"frame {nxt - frames} after the loop seam" if seam else f"frame {nxt}"
        what = f"the next bed at frame {nxt % frames if seam else nxt}" if nc is not None else (
            f"the episode end at frame {frames}")
        meant = bool(c.get("silence_after") or (nc is not None and nc.get("silence_before")))
        if nc is not None and end > nxt:
            ends = f"frame {end - frames} after the loop seam" if end > frames else f"frame {end}"
            problems.append(f"{where(k, c)}: this bed ends at {ends}, past {what}; "
                            + ("move its until, or shorten it" if "until" in c else
                               "anchor its end with until, or shorten it"))
        elif (end < nxt and not meant and "until" not in c and end > starts[c["shot"]] + lengths[c["shot"]]
              and not _ran_out(c, library, fps)):
            problems.append(f"{where(k, c)}: this bed ends at frame {end}, in a later shot and short of {what}"
                            f"{' (' + at + ')' if seam else ''}; anchor its end with until where it should stop")
        elif nxt - end > MIN_PIECE_S * fps and not meant:
            mark = "silence_before on the bed after it" if nc is not None else "silence_after on this bed"
            if seam and end < frames and nxt > frames:
                span = f"frames {end}-{frames} and 0-{nxt - frames}, across the loop seam"
            elif seam and end >= frames:
                span = f"frames {end - frames}-{nxt - frames}, after the loop seam"
            else:
                span = f"frames {end}-{nxt}"
            problems.append(f"{where(k, c)}: the bed is silent for {(nxt - end) / fps:.2f} s after it ({span}); "
                            f"extend a bed over it, or mark it intentional with {mark}")
    return problems


def _ran_out(c: dict, library, fps: int) -> bool:
    a = library.resolve(c["ref"])
    return a.duration_s is not None and a.duration_s - (c["src_start"] + c["dur"]) < 1.5 / fps


def _num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _loops(sheet: dict) -> bool:
    return sheet.get("loop") is True


def _full(c: dict, a, starts: dict | None = None, fps: int | None = None, loop: bool = False) -> dict:
    """``c`` with its optional fields filled: no offset, gain or fades, and ``dur`` up to its ``until`` (with
    ``starts`` and ``fps``; in a ``loop``, an ``until`` before the start is reached through the episode end) or the
    source played to its end."""
    out = {"src_start": 0.0, "gain_db": 0.0, "fade_in": 0.0, "fade_out": 0.0, **c}
    if "until" in out and starts is not None:
        end, start = _until_at(out["until"], starts), _abs(out, starts)
        if end is not None and start is not None:
            if loop and end < start:
                end += starts[EPISODE_END]
            out["dur"] = (end - start) / fps
    elif "dur" not in out and a is not None and a.duration_s is not None and _num(out["src_start"]):
        out["dur"] = round(a.duration_s - out["src_start"], 3)
    return out


def _until_problem(c: dict, lengths: dict, starts: dict, loop: bool) -> str | None:
    u = c["until"]
    if u == "end":
        return None
    if not isinstance(u, dict) or u.get("shot") not in lengths or not isinstance(u.get("at"), int):
        return "until must be \"end\" or {shot, at} with a shot of the episode"
    if not 0 <= u["at"] <= lengths[u["shot"]]:
        return f"until {u['shot']}+{u['at']}: {u['shot']} is {lengths[u['shot']]} frames now"
    if _abs(u, starts) == _abs(c, starts):
        return f"until {u['shot']}+{u['at']} is the cue's own start"
    if _abs(u, starts) < _abs(c, starts) and not loop:
        return f"until {u['shot']}+{u['at']} is not after the cue's start; set \"loop\": true to let it wrap"
    return None


def _cue_problem(c: dict, lengths: dict, starts: dict, fps: int, library, loop: bool = False) -> str | None:
    missing = [k for k in REQUIRED if k not in c]
    if missing:
        return f"{', '.join(missing)} missing ({', '.join(REQUIRED)} are required)"
    if c["kind"] not in SOUND_KINDS:
        return f"kind {c['kind']!r} is not one of {', '.join(SOUND_KINDS)}"
    at = c["at"]
    if not isinstance(at, int) or isinstance(at, bool) or at < 0:
        return "at must be a whole frame >= 0"
    if c["shot"] not in lengths:
        return f"the episode has no shot {c['shot']}; move the cue to a shot or drop it"
    if at >= lengths[c["shot"]]:
        return f"{c['shot']} is {lengths[c['shot']]} frames now; move the cue into it or drop it"
    for flag in ("silence_before", "silence_after"):
        if flag in c and (c["kind"] != "bed" or not isinstance(c[flag], bool)):
            return f"{flag} is true or false, on a bed only"
    if "until" in c:
        problem = _until_problem(c, lengths, starts, loop)
        if problem:
            return problem
    a = library.resolve(c["ref"])
    if a is None:
        return "not in the Library"
    if not Path(a.path).is_file():
        return f"its file is missing: {a.path}"
    c = _full(c, a, starts, fps, loop)
    for key in ("src_start", "dur", "gain_db", "fade_in", "fade_out"):
        if not _num(c.get(key)) or (key != "gain_db" and c[key] < 0):
            return f"{key} must be a number" + ("" if key == "gain_db" else " >= 0")
    if c["dur"] <= 0:
        return "dur must be > 0"
    if loop and round(c["dur"] * fps) > starts[EPISODE_END]:
        return (f"dur {round(c['dur'], 3):g} s is longer than the loop ({starts[EPISODE_END] / fps:g} s); it would "
                f"overlap itself")
    fades = c["fade_in"] + c["fade_out"]
    if fades > c["dur"]:
        return f"fade_in + fade_out ({fades:g} s) is longer than dur ({c['dur']:g} s)"
    if a.duration_s is not None and c["src_start"] + c["dur"] > a.duration_s + 0.05:
        return (f"plays past the end of its source ({c['src_start']:g} + {round(c['dur'], 3):g} s > "
                f"{a.duration_s:g} s)"
                + (f"; its until {c['until']['shot']}+{c['until']['at']} needs more of it than there is"
                   if "until" in c else ""))
    return None


def placed(sheet: dict, episode: dict, library=None) -> list[dict]:
    """The cues of a checked ``sheet`` at absolute episode frames, in time order (the bed first on a frame), with
    ``dur`` worked out from ``until`` against ``episode``; with ``library``, every optional field filled."""
    sheet = upgrade(sheet, episode)
    starts = _starts(episode)
    out = []
    for c in sheet["cues"]:
        a = library.resolve(c["ref"]) if library else None
        full = _full(c, a, starts, episode["fps"], _loops(sheet)) if library or "until" in c else c
        out.append({**full, "at": _abs(c, starts)})
    return sorted(out, key=lambda c: (c["at"], c["kind"] != "bed"))


def _longest(starts: list[int], frames: int, fps: int, loop: bool = False) -> dict:
    if loop:
        marks = sorted(set(starts))
        if not marks:
            return {"max_s": round(frames / fps, 3), "from": 0, "to": frames}
        a, b = max(zip(marks, [*marks[1:], marks[0] + frames]), key=lambda p: p[1] - p[0])
        return {"max_s": round((b - a) / fps, 3), "from": a, "to": b % frames if b > frames else b}
    marks = sorted({0, *starts, frames})
    a, b = max(zip(marks, marks[1:]), key=lambda p: p[1] - p[0])
    return {"max_s": round((b - a) / fps, 3), "from": a, "to": b}


def _bed_changes(beds: list[dict], fps: int, frames: int | None = None) -> list[int]:
    """The frames where the bed changes: every bed cue but one that goes on with the same song exactly where the
    cue before it stopped; with the loop's ``frames``, the cue before the first is the last, a loop earlier."""
    out, prev = [], None
    if frames is not None and beds:
        prev = {**beds[-1], "at": beds[-1]["at"] - frames}
    for c in beds:
        same = (prev is not None and c["ref"] == prev["ref"] and _num(prev.get("dur"))
                and c["at"] == prev["at"] + round(prev["dur"] * fps)
                and abs(c.get("src_start", 0.0) - prev.get("src_start", 0.0) - prev["dur"]) < 0.002)
        if not same:
            out.append(c["at"])
        prev = c
    return out


def gaps(sheet: dict, episode: dict) -> dict:
    """The longest stretch without a hit (any cue but the bed) and without a bed change, from frame 0 to the end;
    in a loop, around the seam: frame 0 is no mark, a stretch may run from late in the loop to early in it
    (``to`` before ``from``), and a bed that wraps over frame 0, or goes on there with the song that ends the loop,
    is no change."""
    fps, frames, loop = episode["fps"], _cuts(episode)[1], _loops(sheet)
    cues = placed(sheet, episode)
    beds = [c for c in cues if c["kind"] == "bed"]
    return {"hit": _longest([c["at"] for c in cues if c["kind"] != "bed"], frames, fps, loop),
            "bed": _longest(_bed_changes(beds, fps, frames if loop else None), frames, fps, loop)}


def loop_warnings(sheet: dict, episode: dict) -> list[str]:
    """In a loop, one line per fade at the seam: a ``fade_in`` on a bed that starts at frame 0 with no bed wrapping
    over it, or a ``fade_out`` on a bed that ends at the episode end; none for a sheet that does not loop."""
    if not _loops(sheet):
        return []
    fps, frames = episode["fps"], _cuts(episode)[1]
    beds = [c for c in placed(sheet, episode) if c["kind"] == "bed" and _num(c.get("dur"))]
    ends = [c["at"] + round(c["dur"] * fps) for c in beds]
    starts, out = _starts(episode), []
    for c in beds:
        if c["at"] == 0 and c.get("fade_in") and not any(e > frames for e in ends):
            out.append(f"the bed {c['ref']} at {c['shot']}+0 fades in at the loop seam (fade_in {c['fade_in']:g} "
                       f"s); set fade_in 0 for a seamless loop")
    for c, e in zip(beds, ends):
        if e == frames and c.get("fade_out"):
            out.append(f"the bed {c['ref']} at {c['shot']}+{c['at'] - starts[c['shot']]} fades out at the loop "
                       f"seam (fade_out {c['fade_out']:g} s); set fade_out 0 for a seamless loop")
    return out


def _s(x: float) -> str:
    return f"{x:.6f}"


def audio_graph(cues: list[dict], frames: int, fps: int, library, loop: bool = False) -> tuple[list[str], str]:
    """Input files and the ``-filter_complex`` that places ``cues`` (``placed``, at absolute frames) into
    ``[aout]``: stereo, 48 kHz, exactly ``frames`` long; a cue that runs past the end stops there with a fade of at
    least ``END_FADE_S``, or, in a ``loop``, goes on from the start of the mix, whole, as one cue with its own
    fades. Input ``k`` of the list is ffmpeg input ``k``."""
    total = frames * RATE // fps
    files: list[str] = []
    chains: list[str] = []
    labels: list[str] = []
    for k, c in enumerate(cues):
        files.append(str(library.resolve(c["ref"]).path))
        dur, fade_in, fade_out = c["dur"], c["fade_in"], c["fade_out"]
        room = (frames - c["at"]) / fps
        wraps = loop and round(dur * RATE) > round(room * RATE)
        labels.append(f"[a{k}]")
        if wraps:
            labels.append(f"[a{k}w]")
        elif dur > room:
            dur = room
            fade_in = min(fade_in, dur / 2)
            fade_out = min(dur - fade_in, max(fade_out, END_FADE_S))
        steps = [f"atrim=start={_s(c['src_start'])}:duration={_s(dur)}", "asetpts=PTS-STARTPTS",
                 f"aresample={RATE}", "aformat=sample_fmts=fltp:channel_layouts=stereo",
                 f"volume={c['gain_db']:g}dB"]
        if fade_in:
            steps.append(f"afade=t=in:st=0:d={_s(fade_in)}")
        if fade_out:
            steps.append(f"afade=t=out:st={_s(dur - fade_out)}:d={_s(fade_out)}")
        at = RATE * c["at"] // fps
        if wraps:
            chains.append(f"[{k}:a]{','.join(steps)},asplit=2[a{k}h][a{k}t]")
            chains.append(f"[a{k}h]atrim=end_sample={total - at}" + (f",adelay={at}S:all=1" if at else "") + f"[a{k}]")
            chains.append(f"[a{k}t]atrim=start_sample={total - at},asetpts=PTS-STARTPTS[a{k}w]")
            continue
        if c["at"]:
            steps.append(f"adelay={at}S:all=1")
        chains.append(f"[{k}:a]{','.join(steps)}[a{k}]")
    tail = f"apad=whole_len={total},atrim=end_sample={total}[aout]"
    chains.append(f"{''.join(labels)}amix=inputs={len(labels)}:normalize=0,{tail}")
    return files, ";".join(chains)


def _ffmpeg(args: list[str]) -> str:
    done = subprocess.run([rc.FFMPEG, "-hide_banner", "-nostats", "-nostdin", "-y", *args], capture_output=True,
                          text=True)
    if done.returncode:
        raise RuntimeError(f"ffmpeg failed: {done.stderr.strip()[-800:]}")
    return done.stderr


def mix(sheet: dict, library, out: Path, episode: dict) -> dict:
    """Mix ``sheet`` into the WAV ``out`` (16-bit, stereo, 48 kHz, exactly the episode long) at
    ``rc.TARGET_LUFS`` and at most ``MIX_TP`` dBTP: the raw mix is brought to the target by a gain and a 4x
    oversampled limiter at ``LIMIT_DBFS``, then by two-pass linear ``loudnorm`` rounds: at least one, and more
    (``rc.MAX_ROUNDS`` at most) until it is within half the tolerance; the last ``END_FADE_S`` fades out. In a
    loop (``"loop": true``) cues past the end go on at the start, nothing fades at the end, and the limiter and
    ``loudnorm`` run on the mix padded on each side with ``SEAM_PAD_S`` of its other end, so their state is the
    same on both sides of the seam. Every cue is placed by its shot in ``episode``, which also sets the length.
    ``sheet`` is checked first (``check``): a problem, or a raw mix at or below ``rc.SILENCE_LUFS``, raises
    ``SheetError`` before anything is written."""
    problems = check(sheet, episode, library)
    if problems:
        raise SheetError("\n".join(problems))
    loop = _loops(sheet)
    frames = _cuts(episode)[1]
    total = frames * RATE // episode["fps"]
    pad = f"aresample={RATE},apad=whole_len={total},atrim=end_sample={total}"
    side = min(round(RATE * SEAM_PAD_S), total) if loop else 0
    whole = total + 2 * side
    padded = f"aresample={RATE},apad=whole_len={whole},atrim=end_sample={whole}"
    trim = f"aresample={RATE},atrim=start_sample={side}:end_sample={side + total},asetpts=PTS-STARTPTS"
    files, graph = audio_graph(placed(sheet, episode, library), frames, episode["fps"], library, loop)
    rounds: list[dict] = []
    with tempfile.TemporaryDirectory(prefix="cf-rbx-mix-") as tmp:
        raw = Path(tmp) / "raw.wav"
        args = [a for f in files for a in ("-i", f)]
        _ffmpeg([*args, "-filter_complex", graph, "-map", "[aout]", "-c:a", "pcm_f32le", str(raw)])
        meas = rc.measure_loudness(raw, rc.TARGET_LUFS, MIX_TP)
        if not meas["input_i"] > rc.SILENCE_LUFS:
            raise SheetError(f"sound.json: the mix is silent ({meas['input_i']} LUFS, at or below "
                             f"{rc.SILENCE_LUFS:g}); no gain is applied to silence, so nothing was written")
        limit = 10 ** (LIMIT_DBFS / 20)
        limiter = (f"volume={rc.TARGET_LUFS - meas['input_i']:.3f}dB,aresample={RATE * 4},"
                   f"alimiter=limit={limit:.5f}:attack=1:release=60:level=0:latency=1")
        if loop:
            ring = Path(tmp) / "ring.wav"
            _ffmpeg(["-i", str(raw), "-filter_complex",
                     f"[0:a]asplit=3[p][m][q];[p]atrim=start_sample={total - side},asetpts=PTS-STARTPTS[pe];"
                     f"[q]atrim=end_sample={side},asetpts=PTS-STARTPTS[qs];[pe][m][qs]concat=n=3:v=0:a=1[aout]",
                     "-map", "[aout]", "-c:a", "pcm_f32le", str(ring)])
            ring_cur = Path(tmp) / "r0p.wav"
            _ffmpeg(["-i", str(ring), "-af", f"{limiter},{padded}", "-c:a", "pcm_f32le", str(ring_cur)])
            cur = Path(tmp) / "r0.wav"
            _ffmpeg(["-i", str(ring_cur), "-af", trim, "-c:a", "pcm_f32le", str(cur)])
        else:
            cur = Path(tmp) / "r0.wav"
            _ffmpeg(["-i", str(raw), "-af", f"{limiter},{pad}", "-c:a", "pcm_f32le", str(cur)])
        meas = rc.measure_loudness(cur, rc.TARGET_LUFS, MIX_TP)
        for n in range(1, rc.MAX_ROUNDS + 1):
            if n > 1 and _converged(meas):
                break
            nxt = Path(tmp) / f"r{n}.wav"
            norm = rc._loudnorm_filter(rc.TARGET_LUFS, MIX_TP, meas)
            if loop:
                ring_nxt = Path(tmp) / f"r{n}p.wav"
                pass2 = rc.parse_loudnorm(_ffmpeg(["-i", str(ring_cur), "-af", f"{norm},{padded}",
                                                   "-c:a", "pcm_f32le", str(ring_nxt)]))
                _ffmpeg(["-i", str(ring_nxt), "-af", trim, "-c:a", "pcm_f32le", str(nxt)])
                ring_cur = ring_nxt
            else:
                pass2 = rc.parse_loudnorm(_ffmpeg(["-i", str(cur), "-af", f"{norm},{pad}",
                                                   "-c:a", "pcm_f32le", str(nxt)]))
            cur = nxt
            meas = rc.measure_loudness(cur, rc.TARGET_LUFS, MIX_TP)
            rounds.append({"round": n, "normalization_type": pass2.get("normalization_type"),
                           "i": meas["input_i"], "tp": meas["input_tp"]})
        out.parent.mkdir(parents=True, exist_ok=True)
        part = out.with_name(out.stem + ".part" + out.suffix)
        n = round(RATE * END_FADE_S)
        end = pad if loop else f"{pad},afade=t=out:start_sample={total - n}:nb_samples={n}"
        _ffmpeg(["-i", str(cur), "-af", end, "-c:a", "pcm_s16le", "-f", "wav", str(part)])
        part.replace(out)
    final = rc.measure_loudness(out, rc.TARGET_LUFS, MIX_TP)
    return {"loudness": {"i": final["input_i"], "tp": final["input_tp"], "lra": final["input_lra"]},
            "rounds": rounds, "samples": total, "converged": _converged(final), "loop": loop}


def seam(path: Path) -> dict:
    """How the end of the WAV ``path`` meets its start when it loops: the sample jump across the seam (the largest
    over the channels, in full scale) against the 99.9th percentile of the jumps between neighbouring samples in
    the file, and the RMS (dBFS) of its last and first ``SEAM_EDGE_S`` against the ``SEAM_NEAR_S`` beside each;
    ``ok`` when the jump is within that percentile and each edge within ``SEAM_RMS_DB`` of its neighbour."""
    with wave.open(str(path)) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").reshape(-1, w.getnchannels()) / 32768.0
    edge, near = round(RATE * SEAM_EDGE_S), round(RATE * SEAM_NEAR_S)

    def db(part) -> float:
        return round(float(20 * np.log10(max(np.sqrt(np.mean(part ** 2)), 1e-9))), 2)

    out = {"jump": round(float(np.abs(x[0] - x[-1]).max()), 5),
           "p999": round(float(np.percentile(np.abs(np.diff(x, axis=0)).max(axis=1), 99.9)), 5),
           "end_db": db(x[-edge:]), "before_end_db": db(x[-edge - near:-edge]),
           "start_db": db(x[:edge]), "after_start_db": db(x[edge:edge + near])}
    out["ok"] = bool(out["jump"] <= out["p999"] and abs(out["end_db"] - out["before_end_db"]) <= SEAM_RMS_DB
                     and abs(out["start_db"] - out["after_start_db"]) <= SEAM_RMS_DB)
    return out


def _converged(meas: dict) -> bool:
    return abs(meas["input_i"] - rc.TARGET_LUFS) <= rc.LUFS_TOLERANCE / 2 and meas["input_tp"] <= MIX_TP


def credits(sheet: dict, library, episode: dict) -> list[dict]:
    """One credit per sound the sheet uses, in order of first use: the title and page URL from the Pack sidecar
    ``_meta/<file>.json`` when there is one (its fields at the top or, as the elevenlabs Pack writes them, under
    ``sidecar``), the Library ref, Pack and file, the cue kinds, and the licence: the Library's rights when they
    are set (not ``unknown``), else the sidecar's, else ``unknown``."""
    out: dict[str, dict] = {}
    for c in placed(sheet, episode):
        if c["ref"] in out:
            out[c["ref"]]["used_as"] = sorted({*out[c["ref"]]["used_as"], c["kind"]})
            continue
        a = library.resolve(c["ref"])
        rel = a.primary["path"]
        meta: dict = {}
        try:
            meta = json.loads((Path(a.root) / "_meta" / f"{rel}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
        nested = meta.get("sidecar") if isinstance(meta.get("sidecar"), dict) else {}

        def field(key):
            return meta.get(key) or nested.get(key)

        rights = getattr(a, "rights", None)
        licence = rights if rights and rights != "unknown" else field("licence") or "unknown"
        out[c["ref"]] = {"title": field("title") or a.name, "ref": c["ref"], "pack": a.pack, "file": rel,
                         "page_url": field("page_url"), "licence": licence, "used_as": [c["kind"]]}
    return list(out.values())
