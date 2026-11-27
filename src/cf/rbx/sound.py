"""The sound of a Roblox family episode: the cue sheet ``sound.json`` drafted from the episode's sound hints, and
its mix into ``audio/mix.wav`` (``docs/rbx-episode.md``, Mix)."""

from __future__ import annotations

import json
import logging
import math
import re
import subprocess
import tempfile
import wave
from bisect import bisect_left
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from cf import render_check as rc
from cf.library import refs
from cf.library.errors import RefError
from cf.rbx import narration
from cf.rbx.episode import SOUND_KINDS, format_style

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
CONTINUATION_S = 0.0005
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


def _sound_tokens(episode: dict) -> dict:
    fmt = episode.get("format")
    tokens = format_style(fmt).get("sound", {}) if fmt else {}
    return {"allow_loop": True, "trim_peak_overshoot": False, **tokens}


def _slot_cues(clock, episode: dict, library, cues: list[dict], unplaced: list[dict]) -> None:
    fps = episode["fps"]
    for sid, slot in clock.slots.items():
        shot, at = narration.in_shot(clock, slot["start_f"])
        asset = _resolve_ref(library, slot["ref"])
        if asset is None:
            unplaced.append({"shot": shot, "at": at, "kind": slot["kind"], "hint": slot["ref"], "slot": sid})
            continue
        one = _one_shot(slot["kind"], asset)
        room = round((slot["end_f"] - slot["start_f"]) / fps, 3)
        if one["dur"] > room:
            one = {**one, "dur": room, "fade_out": TAIL_FADE_S}
        cues.append({"ref": slot["ref"], "kind": slot["kind"], "slot": sid, "abs": slot["start_f"], "shot": shot,
                     "at": at, **one})


def draft(episode: dict, library, clock=None) -> dict:
    """The cue sheet for ``episode``: one cue per ``@sfx/...`` ref of its sound hints, at its frame in its shot; a
    ``bed`` hint starts a bed span that runs to the next one, and the run that reaches it is anchored there with
    ``until``. A hint without a ref the Library resolves goes to ``unplaced``. Long-format drafts preserve
    reaction roles and seed each role's editable palette with its distinct resolved refs. With the narration
    ``clock`` of a narrated episode, each meme slot gets a slot cue (``slot``, its id) at the slot's frame, cut to
    the slot's ``dur_f``."""
    fps = episode["fps"]
    cues: list[dict] = []
    use_palettes = "palette_repeat_s" in _sound_tokens(episode)
    palettes: dict[str, list[str]] = {}
    beds: list[tuple[int, list[str]]] = []
    unplaced: list[dict] = []
    cuts, frames = _cuts(episode)
    for shot, start in zip(episode["shots"], cuts):
        for hint in shot.get("sound", []):
            found = [r for r in refs.find(hint.get("hint", "")) if library.resolve(r) is not None]
            role = {"role": hint["role"]} if use_palettes and "role" in hint else {}
            if not found:
                unplaced.append({"shot": shot["id"], "at": hint["at"], "kind": hint["kind"],
                                 "hint": hint.get("hint", ""), **role})
            elif hint["kind"] == "bed":
                beds.append((start + hint["at"], found))
            else:
                cues.append({"ref": found[0], "kind": hint["kind"], "abs": start + hint["at"], "shot": shot["id"],
                             "at": hint["at"], **role, **_one_shot(hint["kind"], library.resolve(found[0]))})
                if role:
                    palette = palettes.setdefault(hint["role"], [])
                    if found[0] not in palette:
                        palette.append(found[0])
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
    if clock is not None:
        _slot_cues(clock, episode, library, cues, unplaced)
    cues.sort(key=lambda c: (c["abs"], c["kind"] != "bed"))
    return {"schema": SCHEMA, "fps": fps, "cues": [{k: v for k, v in c.items() if k != "abs"} for c in cues],
            "unplaced": unplaced, **({"palettes": palettes} if use_palettes else {})}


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
    cue may not be longer than the loop. Format sound tokens control repeat intervals, role palettes and
    marked bed gaps. Rolling hit counts are reported separately by ``density_warnings``."""
    try:
        sheet = upgrade(sheet, episode)
    except SheetError as e:
        return [str(e)]
    if sheet.get("fps") != episode["fps"]:
        return [f"sound.json: the sheet is at {sheet.get('fps')} fps and the episode at {episode['fps']}; draft it "
                f"again with `python -m cf.rbx cues <video> --force`"]
    if not isinstance(sheet.get("loop", False), bool):
        return ["sound.json: loop must be true or false"]
    tokens = _sound_tokens(episode)
    loop = _loops(sheet)
    if loop and not tokens["allow_loop"]:
        return [f"sound.json: Format {episode['format']} does not allow a loop"]
    use_palettes = "palette_repeat_s" in tokens
    palettes, problems = _resolve_palettes(sheet.get("palettes", {}), library) if use_palettes else ({}, [])
    cues = sheet.get("cues") or []
    if not cues:
        return [*problems, "sound.json: no cues; the mix would be silent"]
    lengths = {s["id"]: s["frames"] for s in episode["shots"]}
    starts = _starts(episode)

    def where(k: int, c: dict) -> str:
        return f"cues[{k}] {c.get('ref')} {c.get('shot')}+{c.get('at')}"

    for k, c in enumerate(cues):
        problem = _cue_problem(c, lengths, starts, episode["fps"], library, loop)
        if not problem and use_palettes and "role" in c:
            role = c["role"]
            allowed = palettes.get(role, set()) if isinstance(role, str) else set()
            if c["kind"] == "bed" or library.resolve(c["ref"]).ref not in allowed:
                problem = f"role {role!r} needs a reaction from its palette {sorted(allowed)}"
        if problem:
            problems.append(f"{where(k, c)}: {problem}")
    if problems:
        return problems
    frames, fps = _cuts(episode)[1], episode["fps"]
    check_silence_ranges = "bed_silence_max_s" in tokens or "bed_silence_marked_only" in tokens
    try:
        marked = _marked_silence(sheet, starts, lengths) if check_silence_ranges else []
    except SheetError as e:
        return [str(e)]
    silence_limit = tokens.get("bed_silence_max_s", MIN_PIECE_S) * fps
    marks_required = tokens.get("bed_silence_marked_only", True)
    spans = []
    for a, k in sorted((_abs(c, starts), k) for k, c in enumerate(cues) if c["kind"] == "bed"):
        c = _full(cues[k], library.resolve(cues[k]["ref"]), starts, fps, loop)
        spans.append((a, a + round(c["dur"] * fps), k, c))
    if tokens.keys() & {"no_repeat_s", "generic_repeat_s", "palette_repeat_s"}:
        problems.extend(_repeat_problems(cues, starts, fps, tokens, library, loop))
    if check_silence_ranges and marks_required and not loop:
        first = spans[0][0] if spans else frames
        if (first > silence_limit and not (spans and spans[0][3].get("silence_before"))
                and not any(lo == 0 and first <= hi for lo, hi in marked)):
            problems.append(f"sound.json: the bed is silent at frames 0-{first}; cover the gap with silence ranges")
    for j, (a, end, k, c) in enumerate(spans):
        seam = loop and j + 1 == len(spans)
        nc = spans[(j + 1) % len(spans)][3] if j + 1 < len(spans) or loop else None
        nxt = spans[j + 1][0] if j + 1 < len(spans) else spans[0][0] + frames if loop else frames
        at = f"frame {nxt - frames} after the loop seam" if seam else f"frame {nxt}"
        what = f"the next bed at frame {nxt % frames if seam else nxt}" if nc is not None else (
            f"the episode end at frame {frames}")
        meant = bool(c.get("silence_after") or (nc is not None and nc.get("silence_before")))
        played_end = a + round(c["dur"] * RATE) * fps / RATE if check_silence_ranges else end
        gap = nxt - played_end
        meant = meant or any(lo <= played_end and nxt <= hi for lo, hi in marked)
        if nc is not None and end > nxt:
            ends = f"frame {end - frames} after the loop seam" if end > frames else f"frame {end}"
            problems.append(f"{where(k, c)}: this bed ends at {ends}, past {what}; "
                            + ("move its until, or shorten it" if "until" in c else
                               "anchor its end with until, or shorten it"))
        elif (end < nxt and not meant and (not check_silence_ranges or gap <= silence_limit) and "until" not in c
              and end > starts[c["shot"]] + lengths[c["shot"]] and not _ran_out(c, library, fps)):
            problems.append(f"{where(k, c)}: this bed ends at frame {end}, in a later shot and short of {what}"
                            f"{' (' + at + ')' if seam else ''}; anchor its end with until where it should stop")
        elif gap > silence_limit and marks_required and not meant:
            mark = "silence_before on the bed after it" if nc is not None else "silence_after on this bed"
            if check_silence_ranges:
                mark = "silence ranges in sound.json (from, until)"
            if seam and end < frames and nxt > frames:
                span = f"frames {end}-{frames} and 0-{nxt - frames}, across the loop seam"
            elif seam and end >= frames:
                span = f"frames {end - frames}-{nxt - frames}, after the loop seam"
            else:
                span = f"frames {end}-{nxt}"
            seconds = f"{gap / fps:.3f}" if check_silence_ranges else f"{gap / fps:.2f}"
            problems.append(f"{where(k, c)}: the bed is silent for {seconds} s after it ({span}); "
                            f"extend a bed over it, or mark it intentional with {mark}")
    return problems


def _resolve_ref(library, ref):
    try:
        return library.resolve(ref) if isinstance(ref, str) else None
    except RefError:
        return None


def _resolve_palettes(palettes, library) -> tuple[dict[str, set[str]], list[str]]:
    """Resolve all declared refs, including those in palettes unused by the current cut."""
    if not isinstance(palettes, dict):
        return {}, ["sound.json: palettes must map each role to a list of sound refs"]
    resolved, problems = {}, []
    for role, names in palettes.items():
        if not isinstance(names, list):
            problems.append(f"sound.json: palette for role {role!r} must be a list of sound refs")
            continue
        resolved[role] = set()
        for ref in names:
            asset = _resolve_ref(library, ref)
            if asset is None:
                problems.append(f"sound.json: palette for role {role!r}: {ref!r} is not in the Library")
            else:
                resolved[role].add(asset.ref)
    return resolved, problems


def density_warnings(sheet: dict, episode: dict) -> list[str]:
    """Advisory lines for a checked sheet: rolling-window counts of non-bed cue starts (``hits_per_min``,
    ``max_hits_per_s``), gaps between them over ``max_hit_gap_s`` that no marked silence covers, and beds that run
    longer than ``bed_change_max_s`` without a change."""
    tokens = _sound_tokens(episode)
    hits = [c["at"] for c in placed(sheet, episode) if c["kind"] != "bed"]
    starts, fps = _starts(episode), episode["fps"]
    warnings = []
    if "max_hit_gap_s" in tokens:
        limit, quiet = tokens["max_hit_gap_s"], silence_ranges(sheet, episode)
        for a, b in zip(hits, hits[1:]):
            if (b - a) / fps > limit and not any(lo <= a and b <= hi for lo, hi in quiet):
                warnings.append(f"sound.json: no hit for {(b - a) / fps:.3f} s (frames {a}-{b}); expected a hit "
                                f"at least every {limit:g} s outside a marked silence")
    if "bed_change_max_s" in tokens:
        limit = tokens["bed_change_max_s"]
        beds = [c for c in placed(sheet, episode) if c["kind"] == "bed"]
        for at, n in zip(_bed_changes(beds, fps), bed_segments(sheet, episode)):
            if n / fps > limit:
                warnings.append(f"sound.json: the bed runs {n / fps:.3f} s from frame {at} without a change; "
                                f"change it at least every {limit:g} s")
    if "hits_per_min" in tokens:
        low, high = tokens["hits_per_min"]
        warnings.extend(_hit_windows(hits, starts, fps, 60, low, high))
    if "max_hits_per_s" in tokens:
        warnings.extend(_hit_windows(hits, starts, fps, 1, 0, tokens["max_hits_per_s"]))
    return warnings


def _repeat_problems(cues: list[dict], starts: dict, fps: int, tokens: dict, library, loop: bool) -> list[str]:
    """A bed runs continuously across abutting uses of its sound, including a restart from the source onset.
    A drafted or hand-written duration continues the bed when it is within CONTINUATION_S of the frame span,
    the half millisecond that ``_bed`` rounds it to (3.3333 s for 100 frames at 30 fps)."""
    frames = starts[EPISODE_END]
    ordered = sorted((_abs(c, starts), k) for k, c in enumerate(cues))
    problems = []
    previous_bed = None
    last_use = {}
    for at, k in ordered:
        c = cues[k]
        ref, role = c["ref"], c.get("role")
        asset = library.resolve(ref)
        start = at * RATE // fps
        dur = _full(c, asset, starts, fps, loop)["dur"]
        end = min(start + round(dur * RATE), frames * RATE // fps)
        previous_end, previous_role = last_use.get(asset.ref, (None, None))
        continuation = False
        if c["kind"] == "bed":
            if previous_bed is not None:
                prev_ref, prev_at, prev_dur = previous_bed
                span = (at - prev_at) / fps
                continuation = asset.ref == prev_ref and abs(prev_dur - span) <= CONTINUATION_S
            previous_bed = asset.ref, at, dur
        if previous_end is not None and not continuation:
            wait = tokens.get("no_repeat_s")
            if c["kind"] == "hit" and "generic_repeat_s" in tokens:
                wait = tokens["generic_repeat_s"]
            elif role is not None and role == previous_role:
                wait = tokens.get("palette_repeat_s", wait)
            if wait is not None and start - previous_end < wait * RATE:
                problems.append(f"cues[{k}] {ref} {c['shot']}+{c['at']}: repeat at {start / RATE:.3f} s; "
                                f"the previous use ends at {previous_end / RATE:.3f} s; allow {wait:g} s after it")
        if previous_end is None or end >= previous_end:
            last_use[asset.ref] = end, role
    return problems


def _marked_silence(sheet: dict, starts: dict, lengths: dict) -> list[tuple[int, int]]:
    def endpoint(anchor) -> int | None:
        if anchor == "end":
            return starts[EPISODE_END]
        if not isinstance(anchor, dict) or not isinstance(anchor.get("shot"), str):
            return None
        shot, at = anchor["shot"], anchor.get("at")
        if shot in lengths and type(at) is int and 0 <= at <= lengths[shot]:
            return starts[shot] + at
        return None

    ranges = []
    markers = sheet.get("silence", [])
    if not isinstance(markers, list):
        raise SheetError("sound.json: silence must be a list of {from, until} ranges")
    for i, marker in enumerate(markers):
        if isinstance(marker, dict):
            start, end = endpoint(marker.get("from")), endpoint(marker.get("until"))
            if start is not None and end is not None and start < end:
                ranges.append((start, end))
                continue
        raise SheetError(f"sound.json: silence[{i}] needs increasing from and until shot anchors, or until=end")
    merged = []
    for start, end in sorted(ranges):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return merged


def silence_ranges(sheet: dict, episode: dict) -> list[tuple[int, int]]:
    """The sheet's marked ``silence`` ranges at episode frames, merged; ``SheetError`` on a bad range."""
    lengths = {s["id"]: s["frames"] for s in episode["shots"]}
    return _marked_silence(sheet, _starts(episode), lengths)


def _hit_windows(hits: list[int], shot_starts: dict, fps: int, seconds: int, low: int, high: int) -> list[str]:
    """Worst low/high counts over half-open frame windows. The count changes only as a hit enters or leaves."""
    width = seconds * fps
    frames = shot_starts[EPISODE_END]
    last = max(0, frames - width)
    starts = {0, last}
    for at in hits:
        for start in (at - width + 1, at + 1):
            if 0 < start < last:
                starts.add(start)
    counts = [(bisect_left(hits, start + width) - bisect_left(hits, start), start) for start in starts]
    bad = []
    if frames >= width and min(counts)[0] < low:
        bad.append(min(counts))
    if max(counts)[0] > high:
        bad.append(max(counts))
    shots = [shot for shot in shot_starts if shot != EPISODE_END]
    problems = []
    for n, at in bad:
        nearest = min(shots, key=lambda shot: abs(shot_starts[shot] - at))
        problems.append(f"sound.json: {n} hits in the {seconds} s window starting at {at / fps:.3f} s "
                        f"(frame {at}, nearest shot {nearest}); expected {low}-{high}")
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
    a = _resolve_ref(library, c["ref"])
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
        until = c.get("until")
        anchor = f"{until['shot']}+{until['at']}" if isinstance(until, dict) else until
        return (f"plays past the end of its source ({c['src_start']:g} + {round(c['dur'], 3):g} s > "
                f"{a.duration_s:g} s)"
                + (f"; its until {anchor} needs more of it than there is" if anchor else ""))
    return None


def voice_overlaps(sheet: dict, episode: dict, clock, library) -> list[str]:
    """One line per cue of a checked ``sheet`` that plays over a narration word of ``clock``, the word widened by
    the Format's ``narration.word_guard_f`` on each side; a bed, and an ``sfx`` marked ``under_voice``, may."""
    guard = format_style(episode["format"])["narration"]["word_guard_f"]
    fps = episode["fps"]
    words = [(lid, w, a, b) for lid, line in clock.lines.items() for w, a, b in line["words"]]
    cues = upgrade(sheet, episode)["cues"]
    starts = _starts(episode)
    out = []
    for k, c in enumerate(cues):
        if c["kind"] == "bed" or (c["kind"] == "sfx" and c.get("under_voice") is True):
            continue
        full = _full(c, library.resolve(c["ref"]), starts, fps)
        lo = _abs(c, starts)
        hi = lo + math.ceil(round(full["dur"] * fps, 6))
        hit = next(((lid, w, a, b) for lid, w, a, b in words if lo < b + guard and hi > a - guard), None)
        if hit:
            lid, w, a, b = hit
            out.append(f"cues[{k}] {c['ref']} {c['shot']}+{c['at']}: plays over the word {w!r} of line {lid} "
                       f"(frames {a}-{b}, guard {guard} frames); move it into a gap between lines, or mark an sfx "
                       f"under_voice")
    return out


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


def bed_segments(sheet: dict, episode: dict) -> list[int]:
    """The frames each bed runs between changes (``_bed_changes``), from the first bed to the episode end."""
    frames = _cuts(episode)[1]
    beds = [c for c in placed(sheet, episode) if c["kind"] == "bed"]
    marks = [*_bed_changes(beds, episode["fps"]), frames]
    return [b - a for a, b in zip(marks, marks[1:])]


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


DUCK_ATTACK_S = 0.01
DUCK_RELEASE_S = 0.05


def duck_envelope(starts: list[int], total: int, depth_db: float, hold_s: float, loop: bool = False) -> np.ndarray:
    """The bed's gain per sample of a mix ``total`` samples long: ``depth_db`` down from each start in
    ``starts`` (samples) for ``hold_s``, reached in ``DUCK_ATTACK_S`` and left over ``DUCK_RELEASE_S``; ducks
    that overlap take the deeper one, and in a ``loop`` a duck past the end goes on at the start."""
    attack, hold, release = (round(RATE * x) for x in (DUCK_ATTACK_S, hold_s, DUCK_RELEASE_S))
    shape = depth_db * np.r_[np.linspace(0, 1, attack, endpoint=False), np.ones(hold),
                             np.linspace(1, 0, release, endpoint=False)]
    down = np.zeros(total + len(shape))
    for s in starts:
        seg = down[s:s + len(shape)]
        np.maximum(seg, shape[:len(seg)], out=seg)
    if loop:
        down[:len(shape)] = np.maximum(down[:len(shape)], down[total:])
    return 10 ** (-down[:total] / 20)


def span_envelope(spans: list[tuple[int, int]], total: int, depth_db: float, pad_s: float) -> np.ndarray:
    """The bed's gain per sample of a mix ``total`` samples long: ``depth_db`` down over each span (start and end
    samples) widened by ``pad_s`` on each side, reached in ``DUCK_ATTACK_S`` before it and left over
    ``DUCK_RELEASE_S`` after; spans that overlap take the deeper one."""
    attack, release, pad = (round(RATE * x) for x in (DUCK_ATTACK_S, DUCK_RELEASE_S, pad_s))
    off = pad + attack
    down = np.zeros(total + 2 * off + release)
    for a, b in spans:
        shape = depth_db * np.r_[np.linspace(0, 1, attack, endpoint=False), np.ones(b - a + 2 * pad),
                                 np.linspace(1, 0, release, endpoint=False)]
        seg = down[a:a + len(shape)]
        np.maximum(seg, shape[:len(seg)], out=seg)
    return 10 ** (-down[off:off + total] / 20)


VOICE_FADE_S = 0.008


class _Paths:
    def resolve(self, ref):
        return SimpleNamespace(path=ref)


def _voice_cues(clock, fps: int, video: Path, target: float) -> list[dict]:
    """One cue per narration line of ``clock``: its take (``file`` under ``video``) from ``src_from_f`` to
    ``src_to_f``, at the line's start, with the gain that brings that window to ``target`` LUFS under
    ``CUE_PEAK_DBTP``, faded in and out over ``VOICE_FADE_S``."""
    cues = []
    for line in clock.lines.values():
        path = Path(video) / line["file"]
        start, dur = line["src_from_f"] / fps, (line["src_to_f"] - line["src_from_f"]) / fps
        loud = window_loudness(SimpleNamespace(path=path, loudness=None), start, dur)
        g = min(target - loud["i"], CUE_PEAK_DBTP - loud["tp"])
        cues.append({"ref": str(path), "kind": "voice", "at": line["start_f"], "src_start": start, "dur": dur,
                     "gain_db": round(max(GAIN_RANGE_DB[0], min(GAIN_RANGE_DB[1], g)), 2),
                     "fade_in": VOICE_FADE_S, "fade_out": VOICE_FADE_S})
    return cues


def _bus(cues: list[dict], frames: int, fps: int, library, tmp: Path, name: str) -> np.ndarray:
    total = frames * RATE // fps
    if not cues:
        return np.zeros((total, 2), "<f4")
    files, graph = audio_graph(cues, frames, fps, library)
    out = tmp / f"{name}.f32"
    _ffmpeg([*(a for f in files for a in ("-i", f)), "-filter_complex", graph, "-map", "[aout]",
             "-f", "f32le", "-c:a", "pcm_f32le", str(out)])
    return np.fromfile(out, "<f4").reshape(-1, 2)[:total]


def _narrated_mix(cues: list[dict], frames: int, fps: int, library, tokens: dict, clock, video: Path, tmp: Path,
                  raw: Path) -> None:
    """The raw mix of a narrated episode: the bed, the other cues and the voice bus (``_voice_cues``) placed
    apart; the bed ducked by ``narration_duck_db`` under each line window (``span_envelope``, padded by
    ``narration_duck_pad_s``) and by ``bed_duck_db`` under every other cue (``duck_envelope``), the deeper one
    winning; then the three summed."""
    total = frames * RATE // fps
    bed = _bus([c for c in cues if c["kind"] == "bed"], frames, fps, library, tmp, "bed")
    fx = _bus([c for c in cues if c["kind"] != "bed"], frames, fps, library, tmp, "fx")
    voice = _bus(_voice_cues(clock, fps, video, tokens["voice_lufs"]), frames, fps, _Paths(), tmp, "voice")
    spans = [(RATE * ln["start_f"] // fps, RATE * ln["end_f"] // fps) for ln in clock.lines.values()]
    gain = span_envelope(spans, total, tokens["narration_duck_db"], tokens["narration_duck_pad_s"])
    if tokens.get("bed_duck_db"):
        starts = [RATE * c["at"] // fps for c in cues if c["kind"] != "bed"]
        gain = np.minimum(gain, duck_envelope(starts, total, tokens["bed_duck_db"], tokens.get("bed_duck_s", 0.25)))
    summed = (bed * gain[:len(bed), None]).astype("<f4")
    summed[:len(fx)] += fx
    summed[:len(voice)] += voice
    joined = tmp / "sum.f32"
    summed.tofile(joined)
    _ffmpeg(["-f", "f32le", "-ar", str(RATE), "-ac", "2", "-i", str(joined), "-c:a", "pcm_f32le", str(raw)])


def narration_problems(sheet: dict, episode: dict, clock, library, video: Path) -> list[str]:
    """One line per reason a checked ``sheet`` of a narrated episode cannot be mixed against its ``clock``: a
    clock problem, a shot whose ``frames`` differ from the clock's, a missing take, a slot cue that names no
    narration slot or sits off its frame, an ``under_voice`` that is not true or false on an ``sfx``, and every
    cue over a word (``voice_overlaps``)."""
    if clock.problems:
        return list(clock.problems)
    problems = [f"{s['id']} is {s['frames']} frames, the narration clock gives it {clock.shots[s['id']][1]}; run "
                f"`python -m cf.rbx clock <video> --write`" for s in episode["shots"]
                if s["frames"] != clock.shots[s["id"]][1]]
    problems += [f"line {lid}: its take {Path(video) / ln['file']} does not exist" for lid, ln in clock.lines.items()
                 if not (Path(video) / ln["file"]).is_file()]
    for k, c in enumerate(upgrade(sheet, episode)["cues"]):
        where = f"cues[{k}] {c['ref']} {c['shot']}+{c['at']}"
        if "under_voice" in c and (c["kind"] != "sfx" or not isinstance(c["under_voice"], bool)):
            problems.append(f"{where}: under_voice is true or false, on an sfx only")
        if "slot" not in c:
            continue
        slot = clock.slots.get(c["slot"])
        if slot is None:
            problems.append(f"{where}: slot {c['slot']!r} is not a narration slot")
            continue
        shot, at = narration.in_shot(clock, slot["start_f"])
        if (c["shot"], c["at"]) != (shot, at):
            problems.append(f"{where}: slot {c['slot']} starts at {shot}+{at} on the narration clock; run "
                            f"`python -m cf.rbx clock <video> --write`")
    return problems or voice_overlaps(sheet, episode, clock, library)


def _ducked_mix(cues: list[dict], frames: int, fps: int, library, loop: bool, tokens: dict, tmp: Path,
                raw: Path) -> None:
    """The raw mix with the bed ducked under every other cue by ``bed_duck_db`` for ``bed_duck_s``: the bed and
    the rest are placed apart, the bed takes ``duck_envelope``, and the two are summed."""
    total = frames * RATE // fps
    buses = {}
    for name, part in (("bed", [c for c in cues if c["kind"] == "bed"]),
                       ("fx", [c for c in cues if c["kind"] != "bed"])):
        files, graph = audio_graph(part, frames, fps, library, loop)
        out = tmp / f"{name}.f32"
        _ffmpeg([*(a for f in files for a in ("-i", f)), "-filter_complex", graph, "-map", "[aout]",
                 "-f", "f32le", "-c:a", "pcm_f32le", str(out)])
        buses[name] = np.fromfile(out, "<f4").reshape(-1, 2)[:total]
    starts = [RATE * c["at"] // fps for c in cues if c["kind"] != "bed"]
    gain = duck_envelope(starts, total, tokens["bed_duck_db"], tokens.get("bed_duck_s", 0.25), loop)
    summed = (buses["bed"] * gain[:len(buses["bed"]), None]).astype("<f4")
    summed[:len(buses["fx"])] += buses["fx"]
    joined = tmp / "sum.f32"
    summed.tofile(joined)
    _ffmpeg(["-f", "f32le", "-ar", str(RATE), "-ac", "2", "-i", str(joined), "-c:a", "pcm_f32le", str(raw)])


def audibility_warnings(path: Path, sheet: dict, episode: dict, min_db: float) -> list[str]:
    """One line naming the non-bed cues that lift the mixed WAV ``path`` less than ``min_db`` (``rise_db``);
    none when every cue is heard."""
    with wave.open(str(path)) as w:
        rate = w.getframerate()
        x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").reshape(-1, w.getnchannels()).mean(1) / 32768
    starts = _starts(episode)
    hits = [c for c in upgrade(sheet, episode)["cues"] if c.get("kind") != "bed"]
    rises = rise_db(x, rate, [_abs(c, starts) / episode["fps"] for c in hits])
    buried = [f"{c['shot']}+{c['at']} {c['ref']} ({r:+.1f} dB)" for c, r in zip(hits, rises) if r < min_db]
    if not buried:
        return []
    return [f"{len(buried)} of {len(hits)} cues lift the mix less than {min_db:g} dB over the 300 ms before them: "
            f"{', '.join(buried)}"]


def mix(sheet: dict, library, out: Path, episode: dict, clock=None, video: Path | None = None) -> dict:
    """Mix ``sheet`` into the WAV ``out`` (16-bit, stereo, 48 kHz, exactly the episode long) at
    ``rc.TARGET_LUFS`` and at most ``MIX_TP`` dBTP: the raw mix is brought to the target by a gain and a 4x
    oversampled limiter at ``LIMIT_DBFS``, then by two-pass linear ``loudnorm`` rounds: at least one, and more
    (``rc.MAX_ROUNDS`` at most) until it is within half the tolerance; the last ``END_FADE_S`` fades out. In a
    loop (``"loop": true``) cues past the end go on at the start, nothing fades at the end, and the limiter and
    ``loudnorm`` run on the mix padded on each side with ``SEAM_PAD_S`` of its other end, so their state is the
    same on both sides of the seam. With the Format's ``trim_peak_overshoot`` token, a measured peak overshoot
    at 48 kHz is trimmed when the adjusted loudness stays within tolerance. The trim leaves 0.02 dB for the
    two-decimal measurement and final PCM quantization. Every cue is placed by its shot in ``episode``,
    which also sets the length.
    ``sheet`` is checked first (``check``): a problem, or a raw mix at or below ``rc.SILENCE_LUFS``, raises
    ``SheetError`` before anything is written. Hit-density warnings are logged and returned in ``warnings``.
    With the narration ``clock`` of a narrated episode and its Video folder ``video``, the voice bus comes in and
    the bed ducks under it (``_narrated_mix``), after ``narration_problems``."""
    problems = check(sheet, episode, library)
    if not problems and clock is not None:
        problems = narration_problems(sheet, episode, clock, library, video)
    if problems:
        raise SheetError("\n".join(problems))
    warnings = density_warnings(sheet, episode)
    for warning in warnings:
        logging.getLogger(__name__).warning("- WARN %s", warning)
    loop = _loops(sheet)
    frames = _cuts(episode)[1]
    total = frames * RATE // episode["fps"]
    pad = f"aresample={RATE},apad=whole_len={total},atrim=end_sample={total}"
    side = min(round(RATE * SEAM_PAD_S), total) if loop else 0
    whole = total + 2 * side
    padded = f"aresample={RATE},apad=whole_len={whole},atrim=end_sample={whole}"
    trim = f"aresample={RATE},atrim=start_sample={side}:end_sample={side + total},asetpts=PTS-STARTPTS"
    cues = placed(sheet, episode, library)
    tokens = _sound_tokens(episode)
    duck = tokens.get("bed_duck_db") and any(c["kind"] == "bed" for c in cues) and any(
        c["kind"] != "bed" for c in cues)
    rounds: list[dict] = []
    peak_trim_db = 0.0
    trim_peak = _sound_tokens(episode)["trim_peak_overshoot"]
    with tempfile.TemporaryDirectory(prefix="cf-rbx-mix-") as tmp:
        raw = Path(tmp) / "raw.wav"
        if clock is not None:
            _narrated_mix(cues, frames, episode["fps"], library, tokens, clock, video, Path(tmp), raw)
        elif duck:
            _ducked_mix(cues, frames, episode["fps"], library, loop, tokens, Path(tmp), raw)
        else:
            files, graph = audio_graph(cues, frames, episode["fps"], library, loop)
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
            if trim_peak and meas["input_tp"] > MIX_TP:
                trim_db = MIX_TP - meas["input_tp"] - 0.02
                if abs(meas["input_i"] + trim_db - rc.TARGET_LUFS) <= rc.LUFS_TOLERANCE / 2:
                    peak_trim_db = trim_db
                    break
        out.parent.mkdir(parents=True, exist_ok=True)
        part = out.with_name(out.stem + ".part" + out.suffix)
        n = round(RATE * END_FADE_S)
        end = pad if loop else f"{pad},afade=t=out:start_sample={total - n}:nb_samples={n}"
        if peak_trim_db:
            end += f",volume={peak_trim_db:.3f}dB"
        _ffmpeg(["-i", str(cur), "-af", end, "-c:a", "pcm_s16le", "-f", "wav", str(part)])
        part.replace(out)
    final = rc.measure_loudness(out, rc.TARGET_LUFS, MIX_TP)
    if "audible_rise_db" in tokens:
        for warning in audibility_warnings(out, sheet, episode, tokens["audible_rise_db"]):
            logging.getLogger(__name__).warning("- WARN %s", warning)
            warnings.append(warning)
    return {"loudness": {"i": final["input_i"], "tp": final["input_tp"], "lra": final["input_lra"]},
            "rounds": rounds, "samples": total, "converged": _converged(final), "loop": loop,
            "warnings": warnings}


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


RISE_HOP_S = 0.01
RISE_WINDOW_S = 0.02
RISE_AFTER_S = 0.25
RISE_BEFORE_S = 0.3


def rise_db(samples: np.ndarray, rate: int, times_s: list[float]) -> list[float]:
    """How far each cue at ``times_s`` lifts the mono ``samples``: the loudest ``RISE_WINDOW_S`` RMS in the
    ``RISE_AFTER_S`` from it against the median of the ``RISE_BEFORE_S`` before it, in dB."""
    hop = int(rate * RISE_HOP_S)
    n = int(rate * RISE_WINDOW_S)
    x = np.asarray(samples, np.float64)
    if len(x) < n:
        return [0.0 for _ in times_s]
    frames = np.lib.stride_tricks.sliding_window_view(x, n)[::hop]
    db = 10 * np.log10((frames ** 2).mean(1) + 1e-10)
    after, before = round(RISE_AFTER_S * rate / hop), round(RISE_BEFORE_S * rate / hop)
    out = []
    for t in times_s:
        i = min(int(round(t * rate / hop)), len(db) - 1)
        base = db[max(0, i - before):i] if i > 0 else db[:1]
        out.append(round(float(db[i:i + after].max() - np.median(base)), 2))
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
