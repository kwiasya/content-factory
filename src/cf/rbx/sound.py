"""The sound of a Roblox family episode: the cue sheet ``sound.json`` drafted from the episode's sound hints, and
its mix into ``audio/mix.wav`` (``docs/rbx-episode.md``, Mix)."""

from __future__ import annotations

import json
import re
import subprocess
import tempfile
from pathlib import Path

from cf import render_check as rc
from cf.library import refs

SCHEMA = "cf-rbx-sound/1"
TARGET_LUFS = {"bed": -24.0, "hit": -16.0, "stinger": -15.0, "interjection": -14.0, "sfx": -18.0}
MAX_DUR_S = {"hit": 1.5, "stinger": 2.5, "interjection": 2.0, "sfx": 2.0}
CUE_PEAK_DBTP = -1.0
GAIN_RANGE_DB = (-30.0, 18.0)
TAIL_FADE_S = 0.05
END_FADE_S = 0.015
BED_EDGE_FADE_S = 0.02
BED_CHUNK_S = (2.0, 4.0)
MIN_REST_S = 1.0
MIN_PIECE_S = 0.25
ONSET_DB = -40.0
RATE = 48000
HIT_GAP_S = 1.5
BED_GAP_S = 4.0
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


def gain_db(kind: str, loudness: dict) -> float:
    """The gain that brings a source of ``loudness`` to its kind's target, lowered until its true peak stays at
    ``CUE_PEAK_DBTP``."""
    g = min(TARGET_LUFS[kind] - loudness["i"], CUE_PEAK_DBTP - loudness["tp"])
    return round(max(GAIN_RANGE_DB[0], min(GAIN_RANGE_DB[1], g)), 2)


def _one_shot(kind: str, asset) -> dict:
    start = onset_s(asset)
    rest = asset.duration_s - start
    dur = round(min(rest, MAX_DUR_S[kind]), 3)
    return {"src_start": start, "dur": dur, "gain_db": gain_db(kind, loudness(asset)), "fade_in": 0.0,
            "fade_out": TAIL_FADE_S if dur < rest else 0.0}


def _chunks(start: int, end: int, cuts: list[int], fps: int) -> list[tuple[int, int]]:
    """``[start, end)`` cut on shot boundaries into chunks of at most ``BED_CHUNK_S[1]``, each leaving at least
    ``BED_CHUNK_S[0]`` after it where a boundary allows; a shot longer than the chunk stays whole."""
    lo, hi = round(BED_CHUNK_S[0] * fps), round(BED_CHUNK_S[1] * fps)
    out = []
    while end - start > hi:
        cands = [b for b in cuts if start < b <= start + hi and b < end]
        if not cands:
            break
        good = [b for b in cands if end - b >= lo]
        pick = max(good or cands)
        out.append((start, pick))
        start = pick
    return out + [(start, end)]


def _bed(span: tuple[int, int], names: list[str], library, cuts: list[int], fps: int, used: dict) -> list[dict]:
    """The bed cues of one span: per chunk the span's refs in order, each to its end, the last one looping; every
    chunk starts again where the span started, and a ref used before continues where it stopped. A source that
    would end less than ``MIN_PIECE_S`` before the chunk does starts earlier to cover it; when it is too short for
    that, the piece that would follow it is dropped and the rest of the chunk stays silent."""
    assets = [library.resolve(n) for n in names]
    first = {}
    for n, a in zip(names, assets):
        if n not in used:
            used[n] = onset_s(a)
        first[n] = used[n] if a.duration_s - used[n] >= MIN_REST_S else onset_s(a)
    cues = []
    for c0, c1 in _chunks(*span, cuts, fps):
        t, k, off = c0, 0, first[names[0]]
        while t < c1:
            a = assets[k]
            short = (c1 - t) - int(round((a.duration_s - off) * fps, 6))
            if 0 < short < MIN_PIECE_S * fps:
                off = round(max(0.0, a.duration_s - (c1 - t) / fps), 3)
            take = min(max(1, int(round((a.duration_s - off) * fps, 6))), c1 - t)
            if t > c0 and take < MIN_PIECE_S * fps:
                break
            cues.append({"ref": names[k], "kind": "bed", "at": t, "src_start": round(off, 3),
                         "dur": round(take / fps, 3), "gain_db": gain_db("bed", loudness(a)),
                         "fade_in": BED_EDGE_FADE_S, "fade_out": BED_EDGE_FADE_S})
            used[names[k]] = max(used.get(names[k], 0.0), off + take / fps)
            t += take
            if k < len(names) - 1:
                k += 1
                off = first[names[k]]
            else:
                off = onset_s(a)
    return cues


def draft(episode: dict, library) -> dict:
    """The cue sheet for ``episode``: one cue per ``@sfx/...`` ref of its sound hints, at the absolute episode
    frame; a ``bed`` hint starts a bed span that runs to the next one. A hint without a ref the Library resolves
    goes to ``unplaced``."""
    fps = episode["fps"]
    cues: list[dict] = []
    beds: list[tuple[int, list[str]]] = []
    unplaced: list[dict] = []
    cuts: list[int] = []
    start = 0
    for shot in episode["shots"]:
        cuts.append(start)
        for hint in shot.get("sound", []):
            at = start + hint["at"]
            found = [r for r in refs.find(hint.get("hint", "")) if library.resolve(r) is not None]
            if not found:
                unplaced.append({"shot": shot["id"], "at": at, "kind": hint["kind"], "hint": hint.get("hint", "")})
            elif hint["kind"] == "bed":
                beds.append((at, found))
            else:
                cues.append({"ref": found[0], "kind": hint["kind"], "at": at, "shot": shot["id"],
                             **_one_shot(hint["kind"], library.resolve(found[0]))})
        start += shot["frames"]
    beds.sort(key=lambda b: b[0])
    used: dict[str, float] = {}
    for j, (at, names) in enumerate(beds):
        end = beds[j + 1][0] if j + 1 < len(beds) else start
        if end > at:
            cues += [{**c, "shot": _shot_at(c["at"], cuts, episode)} for c in _bed((at, end), names, library, cuts,
                                                                                  fps, used)]
    cues.sort(key=lambda c: (c["at"], c["kind"] != "bed"))
    return {"schema": SCHEMA, "fps": fps, "frames": start, "cuts": cuts, "cues": cues, "unplaced": unplaced}


class SheetError(ValueError):
    """A cue sheet that cannot be mixed against its episode."""


def _cuts(episode: dict) -> tuple[list[int], int]:
    cuts, t = [], 0
    for shot in episode["shots"]:
        cuts.append(t)
        t += shot["frames"]
    return cuts, t


def check(sheet: dict, episode: dict, library) -> list[str]:
    """One line per reason ``sheet`` cannot be mixed against ``episode``; a sheet drafted before the episode was
    retimed gives that one reason only."""
    cuts, frames = _cuts(episode)
    if (sheet.get("fps"), sheet.get("frames")) != (episode["fps"], frames) or sheet.get("cuts", cuts) != cuts:
        return [f"sound.json: the episode was retimed after sound.json was drafted (sheet {sheet.get('frames')} "
                f"frames at {sheet.get('fps')} fps, episode {frames} at {episode['fps']}; shot starts "
                f"{'match' if sheet.get('cuts', cuts) == cuts else 'differ'}); draft it again with "
                f"`python -m cf.rbx cues <video> --force`, or fix its frames, cuts and cue frames by hand"]
    cues = sheet.get("cues") or []
    if not cues:
        return ["sound.json: no cues; the mix would be silent"]
    problems = []
    for k, c in enumerate(cues):
        where = f"cues[{k}] {c.get('ref')} at {c.get('at')}"
        at = c.get("at")
        if not isinstance(at, int) or isinstance(at, bool) or at < 0:
            problems.append(f"{where}: at must be a whole frame >= 0")
        elif at >= frames:
            problems.append(f"{where}: starts past the episode end (frame {frames})")
        else:
            problem = _cue_problem(c, library)
            if problem:
                problems.append(f"{where}: {problem}")
    return problems


def _num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _cue_problem(c: dict, library) -> str | None:
    a = library.resolve(c.get("ref") or "")
    if a is None:
        return "not in the Library"
    if not Path(a.path).is_file():
        return f"its file is missing: {a.path}"
    for key in ("src_start", "dur", "gain_db", "fade_in", "fade_out"):
        if not _num(c.get(key, 0.0)) or (key != "gain_db" and c.get(key, 0.0) < 0):
            return f"{key} must be a number" + ("" if key == "gain_db" else " >= 0")
    if c["dur"] <= 0:
        return "dur must be > 0"
    fades = c.get("fade_in", 0.0) + c.get("fade_out", 0.0)
    if fades > c["dur"]:
        return f"fade_in + fade_out ({fades:g} s) is longer than dur ({c['dur']:g} s)"
    if a.duration_s is not None and c["src_start"] + c["dur"] > a.duration_s + 0.05:
        return f"plays past the end of its source ({c['src_start']:g} + {c['dur']:g} s > {a.duration_s:g} s)"
    return None


def _shot_at(frame: int, cuts: list[int], episode: dict) -> str:
    return episode["shots"][max(i for i, c in enumerate(cuts) if c <= frame)]["id"]


def _longest(starts: list[int], frames: int, fps: int) -> dict:
    marks = sorted({0, *starts, frames})
    a, b = max(zip(marks, marks[1:]), key=lambda p: p[1] - p[0])
    return {"max_s": round((b - a) / fps, 3), "from": a, "to": b}


def gaps(sheet: dict) -> dict:
    """The longest stretch without a hit (any cue but the bed) and without a bed change, from frame 0 to the end."""
    fps, frames = sheet["fps"], sheet["frames"]
    return {"hit": _longest([c["at"] for c in sheet["cues"] if c["kind"] != "bed"], frames, fps),
            "bed": _longest([c["at"] for c in sheet["cues"] if c["kind"] == "bed"], frames, fps)}


def _s(x: float) -> str:
    return f"{x:.6g}"


def audio_graph(sheet: dict, library) -> tuple[list[str], str]:
    """Input files and the ``-filter_complex`` that places every cue of ``sheet`` into ``[aout]``: stereo, 48 kHz,
    exactly ``frames`` long; a cue that runs past the end stops there with a fade of at least ``END_FADE_S``.
    Input ``k`` of the list is ffmpeg input ``k``."""
    fps, total = sheet["fps"], sheet["frames"] * RATE // sheet["fps"]
    files: list[str] = []
    chains: list[str] = []
    for k, c in enumerate(sheet["cues"]):
        a = library.resolve(c["ref"])
        if a is None:
            raise ValueError(f"{c['ref']} at frame {c['at']}: not in the Library")
        files.append(str(a.path))
        dur, fade_out = c["dur"], c.get("fade_out", 0.0)
        room = (sheet["frames"] - c["at"]) / fps
        if dur > room:
            dur = room
            fade_out = min(dur - c.get("fade_in", 0.0), max(fade_out, END_FADE_S))
        steps = [f"atrim=start={_s(c['src_start'])}:duration={_s(dur)}", "asetpts=PTS-STARTPTS",
                 f"aresample={RATE}", "aformat=sample_fmts=fltp:channel_layouts=stereo",
                 f"volume={c['gain_db']:g}dB"]
        if c.get("fade_in"):
            steps.append(f"afade=t=in:st=0:d={_s(c['fade_in'])}")
        if fade_out:
            steps.append(f"afade=t=out:st={_s(dur - fade_out)}:d={_s(fade_out)}")
        if c["at"]:
            steps.append(f"adelay={RATE * c['at'] // fps}S:all=1")
        chains.append(f"[{k}:a]{','.join(steps)}[a{k}]")
    tail = f"apad=whole_len={total},atrim=end_sample={total}[aout]"
    if not files:
        return [], f"anullsrc=r={RATE}:cl=stereo,{tail}"
    mix = "".join(f"[a{k}]" for k in range(len(files)))
    chains.append(f"{mix}amix=inputs={len(files)}:normalize=0,{tail}")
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
    (``rc.MAX_ROUNDS`` at most) until it is within half the tolerance; the last ``END_FADE_S`` fades out. The
    length comes from ``episode``. ``sheet`` is checked against it first (``check``): a problem, or a raw mix at or
    below ``rc.SILENCE_LUFS``, raises ``SheetError`` before anything is written."""
    problems = check(sheet, episode, library)
    if problems:
        raise SheetError("\n".join(problems))
    total = _cuts(episode)[1] * RATE // episode["fps"]
    pad = f"aresample={RATE},apad=whole_len={total},atrim=end_sample={total}"
    files, graph = audio_graph(sheet, library)
    rounds: list[dict] = []
    with tempfile.TemporaryDirectory(prefix="cf-rbx-mix-") as tmp:
        raw = Path(tmp) / "raw.wav"
        args = [a for f in files for a in ("-i", f)]
        _ffmpeg([*args, "-filter_complex", graph, "-map", "[aout]", "-c:a", "pcm_f32le", str(raw)])
        meas = rc.measure_loudness(raw, rc.TARGET_LUFS, MIX_TP)
        if not meas["input_i"] > rc.SILENCE_LUFS:
            raise SheetError(f"sound.json: the mix is silent ({meas['input_i']} LUFS, at or below "
                             f"{rc.SILENCE_LUFS:g}); no gain is applied to silence, so nothing was written")
        cur = Path(tmp) / "r0.wav"
        limit = 10 ** (LIMIT_DBFS / 20)
        _ffmpeg(["-i", str(raw), "-af", f"volume={rc.TARGET_LUFS - meas['input_i']:.3f}dB,aresample={RATE * 4},"
                 f"alimiter=limit={limit:.5f}:attack=1:release=60:level=0:latency=1,{pad}",
                 "-c:a", "pcm_f32le", str(cur)])
        meas = rc.measure_loudness(cur, rc.TARGET_LUFS, MIX_TP)
        for n in range(1, rc.MAX_ROUNDS + 1):
            if n > 1 and abs(meas["input_i"] - rc.TARGET_LUFS) <= rc.LUFS_TOLERANCE / 2 and meas["input_tp"] <= MIX_TP:
                break
            nxt = Path(tmp) / f"r{n}.wav"
            pass2 = rc.parse_loudnorm(_ffmpeg(["-i", str(cur), "-af",
                                               f"{rc._loudnorm_filter(rc.TARGET_LUFS, MIX_TP, meas)},{pad}",
                                               "-c:a", "pcm_f32le", str(nxt)]))
            cur = nxt
            meas = rc.measure_loudness(cur, rc.TARGET_LUFS, MIX_TP)
            rounds.append({"round": n, "normalization_type": pass2.get("normalization_type"),
                           "i": meas["input_i"], "tp": meas["input_tp"]})
        out.parent.mkdir(parents=True, exist_ok=True)
        part = out.with_name(out.stem + ".part" + out.suffix)
        n = round(RATE * END_FADE_S)
        _ffmpeg(["-i", str(cur), "-af", f"{pad},afade=t=out:start_sample={total - n}:nb_samples={n}",
                 "-c:a", "pcm_s16le", "-f", "wav", str(part)])
        part.replace(out)
    final = rc.measure_loudness(out, rc.TARGET_LUFS, MIX_TP)
    return {"loudness": {"i": final["input_i"], "tp": final["input_tp"], "lra": final["input_lra"]},
            "rounds": rounds, "samples": total}


def credits(sheet: dict, library) -> list[dict]:
    """One credit per sound the sheet uses, in order of first use: the title and page URL from the Pack sidecar
    ``_meta/<file>.json`` when there is one, the Library ref, Pack and file, the licence and the cue kinds."""
    out: dict[str, dict] = {}
    for c in sorted(sheet["cues"], key=lambda c: (c["at"], c["kind"] != "bed")):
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
        out[c["ref"]] = {"title": meta.get("title") or a.name, "ref": c["ref"], "pack": a.pack, "file": rel,
                         "page_url": meta.get("page_url"), "licence": meta.get("licence") or "unknown",
                         "used_as": [c["kind"]]}
    return list(out.values())
