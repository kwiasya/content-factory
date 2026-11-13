"""Camera and in-frame motion of a reference Short and of our preview (``python -m cf.toon.refmotion``).

- ``analyse <video>``: ``reference/reference.json`` -> ``reference/motion.json`` (``cf-bench-motion/1``) and a
  labelled strip per reference shot in ``reference/motion/<n>.jpg``.
- ``static <video> --ours <picture-only preview> [--allow <shot>…]``: the no-static rule per Shot.
- ``compare <video> --ours <picture-only preview> [--allow <shot>…]``: direction and timing rows against the
  reference, to ``reference/motion-gap.md`` and ``.json``, plus the side-by-side.

The estimator: grey frames with a ``SHORT`` px short side through an ffmpeg pipe, ``goodFeaturesToTrack``, pyramidal LK and
``estimateAffinePartial2D`` with RANSAC; the residual is the share of pixels that still change by more than
``DIFF_LEVEL`` after the previous frame is warped by the global motion. ``docs/toon-loop.md`` has the rules.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from cf.render_check import FFMPEG, FFPROBE
from cf.toon import schema

SCHEMA = "cf-bench-motion/1"
GAP_SCHEMA = "cf-bench-motion-gap/1"
REFERENCE_SCHEMA = "cf-bench-reference/1"
SHORT = 360
REF_SHORT = 1080
FEATURES = 600
MIN_POINTS = 12
DIFF_LEVEL = 18
EDGE_SHARE = 0.055
STILL_ZOOM = 0.0006
STILL_SHIFT_SHARE = 0.0004
STILL_RESID = 0.002
CUT_GUARD_S = 4 / 30
INLIER_MIN = 0.75
PUSH_RATE_S = 0.024
PAN_SHARE_S = 0.042
FAST_RATE_S = 0.3
FAST_SHARE_S = 0.33
MIN_RUN_S = 3 / 30
FAST_MIN_RUN_S = 2 / 30
PATH_STEP_S = 4 / 30
STRIP_N = 8
STRIP_TILE_H = 448
ZOOM_DIR_MIN = 0.02
ZOOM_SIGN_EPS = 0.005
PAN_DIR_MIN_SHARE = 0.0275
PAN_SIGN_MIN_SHARE = 0.001
FAST_TOL_S = 4 / 30
SIDE_H = 960
DEVIATIONS = Path("notes") / "deviations.md"
VIDEO_EXTS = (".webm", ".mp4", ".mkv", ".mov", ".m4v")


class MotionError(Exception):
    """An input is missing or does not match; the message is one line."""


@dataclass(frozen=True)
class StaticPolicy:
    """The no-static rule: a Shot fails when its longest run of consecutive static frames is longer than
    ``run_max_s`` (in frames at the Shot's fps). With ``share`` set it also fails with more than
    ``max(min_allowed, floor(share x frames))`` static frames in all."""
    run_max_s: float = 0.8
    share: float | None = None
    min_allowed: int = 2


def longest_static(rows: list[dict]) -> tuple[int, list[int] | None]:
    """The longest run of consecutive static rows and its first and last ``f``."""
    best, span, start, prev = 0, None, None, None
    for r in rows:
        if not r["static"]:
            start = None
            continue
        if start is None or prev is None or r["f"] != prev + 1:
            start = r["f"]
        prev = r["f"]
        if r["f"] - start + 1 > best:
            best, span = r["f"] - start + 1, [start, r["f"]]
    return best, span


def frames_of(seconds: float, fps: int) -> int:
    return max(1, round(seconds * fps))


def _size(path: Path) -> tuple[int, int]:
    out = subprocess.run([FFPROBE, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                          "-of", "csv=p=0", str(path)], capture_output=True, text=True)
    try:
        w, h = (int(x) for x in out.stdout.strip().split(",")[:2])
    except ValueError:
        raise MotionError(f"{path}: ffprobe found no video stream") from None
    return w, h


def read_gray(path: Path, fps: int, frames: int | None = None) -> np.ndarray:
    """Grey frames at ``fps`` with a ``SHORT`` px short side, the first ``frames`` of them."""
    w, h = _size(path)
    if w <= h:
        ww, hh = SHORT, int(round(SHORT * h / w / 2)) * 2
    else:
        ww, hh = int(round(SHORT * w / h / 2)) * 2, SHORT
    cmd = [FFMPEG, "-v", "error", "-nostdin", "-i", str(path), "-vf", f"fps={fps},scale={ww}:{hh},format=gray"]
    if frames is not None:
        cmd += ["-frames:v", str(frames)]
    raw = subprocess.run(cmd + ["-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, hh, ww)


def roi_mask(shape: tuple[int, int], roi: list[float] | None) -> np.ndarray:
    """255 where features and residuals count; ``roi`` ``[x0, y0, x1, y1]`` in fractions of the frame is left out."""
    h, w = shape
    mask = np.full((h, w), 255, np.uint8)
    if roi:
        x0, y0, x1, y1 = roi
        mask[int(h * y0):int(h * y1), int(w * x0):int(w * x1)] = 0
    return mask


def estimate(prev: np.ndarray, cur: np.ndarray, mask: np.ndarray) -> dict:
    """Global similarity from ``prev`` to ``cur`` (scale, centre shift in analysis px, inlier share) and the
    changed-pixel map left after it is removed."""
    h, w = prev.shape
    m = np.array([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]])
    s, inl = 1.0, 0.0
    p0 = cv2.goodFeaturesToTrack(prev, FEATURES, 0.01, 6, mask=mask)
    if p0 is not None and len(p0) >= MIN_POINTS:
        p1, st, _ = cv2.calcOpticalFlowPyrLK(prev, cur, p0, None, winSize=(21, 21), maxLevel=3)
        good = st.ravel() == 1
        if good.sum() >= MIN_POINTS:
            est, im = cv2.estimateAffinePartial2D(p0[good], p1[good], method=cv2.RANSAC, ransacReprojThreshold=1.5)
            if est is not None:
                m, s, inl = est, float(np.hypot(est[0, 0], est[1, 0])), float(im.mean())
    c = np.array([w / 2, h / 2, 1.0])
    dx, dy = (m @ c) - c[:2]
    warped = cv2.warpAffine(prev, m, (w, h), borderMode=cv2.BORDER_REPLICATE)
    changed = (cv2.absdiff(warped, cur) > DIFF_LEVEL) & (mask > 0)
    edge = max(1, round(EDGE_SHARE * min(h, w)))
    changed[:edge] = changed[-edge:] = False
    changed[:, :edge] = changed[:, -edge:] = False
    inner = (mask[edge:-edge, edge:-edge] > 0).sum()
    resid = float(changed.sum() / inner) if inner else 0.0
    return {"zoom": s, "dx": float(dx), "dy": float(dy), "inlier": inl, "resid": resid, "changed": changed}


def is_static(row: dict, short: int) -> bool:
    return (abs(row["zoom"] - 1) < STILL_ZOOM and math.hypot(row["dx_a"], row["dy_a"]) / short < STILL_SHIFT_SHARE
            and row["resid"] < STILL_RESID)


def _kind(row: dict, short: int, fps: int) -> str:
    rate = abs(math.log(max(row["zoom"], 1e-6))) * fps
    speed = math.hypot(row["dx_a"], row["dy_a"]) / short * fps
    if rate > FAST_RATE_S or speed > FAST_SHARE_S:
        return "fast"
    if rate > PUSH_RATE_S:
        return "push" if row["zoom"] > 1 else "pull"
    return "pan" if speed > PAN_SHARE_S else "hold"


def _runs(labels: list[str]) -> list[list]:
    runs: list[list] = []
    for i, lab in enumerate(labels):
        if runs and runs[-1][0] == lab:
            runs[-1][2] = i + 1
        else:
            runs.append([lab, i, i + 1])
    return runs


def _merge(runs: list[list], fps: int) -> list[list]:
    def short(r):
        return r[2] - r[1] < frames_of(FAST_MIN_RUN_S if r[0] == "fast" else MIN_RUN_S, fps)

    while len(runs) > 1 and any(short(r) for r in runs):
        i = min((j for j, r in enumerate(runs) if short(r)), key=lambda j: runs[j][2] - runs[j][1])
        left = runs[i - 1] if i > 0 else None
        right = runs[i + 1] if i + 1 < len(runs) else None
        into = left if right is None or (left is not None and left[2] - left[1] >= right[2] - right[1]) else right
        into[1], into[2] = min(into[1], runs[i][1]), max(into[2], runs[i][2])
        del runs[i]
        joined: list[list] = []
        for r in runs:
            if joined and joined[-1][0] == r[0]:
                joined[-1][2] = r[2]
            else:
                joined.append(r)
        runs = joined
    return runs


def analyse_shot(frames: np.ndarray, mask: np.ndarray, fps: int, guards: list[int] | None = None) -> dict:
    """Per-frame rows (``f`` is the later frame of each pair, shot-local), segments, path, activity, still count.
    Shifts are px of a frame whose short side is ``REF_SHORT``. ``guards`` are shot-local frames of cuts and soft
    cuts; rows within ``CUT_GUARD_S`` of one are low."""
    n = len(frames)
    short = min(frames.shape[1:])
    k = REF_SHORT / short
    guard = frames_of(CUT_GUARD_S, fps)
    guards = sorted({0, n, *(guards or [])})
    rows, activity = [], np.zeros(frames.shape[1:], np.float64)
    zoom, x, y = 1.0, 0.0, 0.0
    for f in range(1, n):
        e = estimate(frames[f - 1], frames[f], mask)
        activity += e["changed"]
        zoom, x, y = zoom * e["zoom"], x + e["dx"] * k, y + e["dy"] * k
        low = min(abs(f - g) for g in guards) <= guard or e["inlier"] < INLIER_MIN
        rows.append({"f": f, "zoom": round(e["zoom"], 5), "dx": round(e["dx"] * k, 2), "dy": round(e["dy"] * k, 2),
                     "dx_a": e["dx"], "dy_a": e["dy"], "inlier": round(e["inlier"], 3), "resid": round(e["resid"], 5),
                     "cum_zoom": zoom, "cum_x": x, "cum_y": y, "low": bool(low)})
    for r in rows:
        r["static"] = is_static(r, short)
    segments = []
    for lab, a, b in _merge(_runs([_kind(r, short, fps) for r in rows]), fps):
        part = rows[a:b]
        z0 = rows[a - 1]["cum_zoom"] if a else 1.0
        x0, y0 = (rows[a - 1]["cum_x"], rows[a - 1]["cum_y"]) if a else (0.0, 0.0)
        lows = sum(r["low"] for r in part)
        segments.append({"from_f": part[0]["f"] - 1, "to_f": part[-1]["f"], "kind": lab,
                         "zoom": round(part[-1]["cum_zoom"] / z0, 4),
                         "pan_px": [round(part[-1]["cum_x"] - x0), round(part[-1]["cum_y"] - y0)],
                         "confidence": "low" if lows * 2 > len(part) else "high"})
    path = [{"f": r["f"], "zoom": round(r["cum_zoom"], 4), "x": round(r["cum_x"]), "y": round(r["cum_y"])}
            for i, r in enumerate(rows) if (i + 1) % frames_of(PATH_STEP_S, fps) == 0 or i == len(rows) - 1]
    h, w = activity.shape
    cells = [[round(float(activity[h * i // 3:h * (i + 1) // 3, w * j // 3:w * (j + 1) // 3].mean() / max(n - 1, 1)), 5)
              for j in range(3)] for i in range(3)]
    sure = [r for r in rows if not (min(abs(r["f"] - g) for g in guards) <= guard)]
    confidence = "high" if sure and np.mean([r["inlier"] for r in sure]) >= INLIER_MIN else "low"
    last = dict(rows[-1]) if rows else {"cum_zoom": 1.0, "cum_x": 0.0, "cum_y": 0.0}
    for r in rows:
        for key in ("dx_a", "dy_a", "cum_zoom", "cum_x", "cum_y"):
            del r[key]
    return {"dur_f": n, "zoom_end": round(last["cum_zoom"], 4), "pan_px": [round(last["cum_x"]), round(last["cum_y"])],
            "still_frames": sum(r["static"] for r in rows),
            "still_run": dict(zip(("frames", "f"), longest_static(rows))),
            "inlier_mean": round(float(np.mean([r["inlier"] for r in rows])), 3) if rows else 0.0,
            "confidence": confidence, "activity": cells, "path": path, "segments": segments, "frames": rows}


def _strip(frames: np.ndarray, shot: dict, label: str, out: Path) -> None:
    n = len(frames)
    idx = sorted({round((n - 1) * i / (STRIP_N - 1)) for i in range(STRIP_N)})
    h = STRIP_TILE_H
    w = int(round(h * frames.shape[2] / frames.shape[1] / 2)) * 2
    kinds = {f: s["kind"] for s in shot["segments"] for f in range(s["from_f"], s["to_f"] + 1)}
    tiles = []
    for f in idx:
        im = cv2.cvtColor(cv2.resize(frames[f], (w, h)), cv2.COLOR_GRAY2BGR)
        text = f"{label} {f} {kinds.get(f, '')}".strip()
        cv2.rectangle(im, (0, 0), (11 * len(text) + 8, 26), (0, 0, 0), -1)
        cv2.putText(im, text, (4, 19), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1, cv2.LINE_AA)
        tiles.append(im)
    out.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out), np.hstack(tiles), [cv2.IMWRITE_JPEG_QUALITY, 82])


def read_reference(video: Path) -> dict:
    ref = schema.read_json(video / "reference" / "reference.json")
    if ref.get("schema") != REFERENCE_SCHEMA:
        raise MotionError(f"reference.json schema {ref.get('schema')!r}, want {REFERENCE_SCHEMA}")
    return ref


def reference_file(video: Path, ref: dict) -> Path:
    if ref.get("file"):
        return video / "reference" / ref["file"]
    hits = sorted(p for p in (video / "reference" / "src" / "dl").glob("v.*") if p.suffix.lower() in VIDEO_EXTS)
    if not hits:
        raise MotionError("reference.json has no file and reference/src/dl/ has no v.*")
    return hits[0]


def analyse(video: Path) -> dict:
    video = Path(video)
    ref = read_reference(video)
    fps, end = ref["fps"], ref["end_f"]
    frames = read_gray(reference_file(video, ref), fps, end)
    if len(frames) < end:
        raise MotionError(f"the reference has {len(frames)} frames, reference.json end_f is {end}")
    mask = roi_mask(frames.shape[1:], ref.get("caption_roi"))
    bounds = [0, *sorted(c for c in ref["cuts_f"] if 0 < c < end), end]
    soft = ref.get("soft_cuts_f") or []
    shots = []
    for n, (a, b) in enumerate(zip(bounds[:-1], bounds[1:]), 1):
        if b - a < 2:
            continue
        shot = {"n": n, "from_f": a, "to_f": b,
                **analyse_shot(frames[a:b], mask, fps, [c - a for c in soft if a < c < b])}
        _strip(frames[a:b], shot, str(n), video / "reference" / "motion" / f"{n}.jpg")
        shots.append(shot)
    doc = {"schema": SCHEMA, "source": str(reference_file(video, ref)), "fps": fps, "short_ref": REF_SHORT,
           "caption_roi": ref.get("caption_roi"), "shots": shots}
    _write(video / "reference" / "motion.json", doc)
    return doc


def _write(path: Path, doc: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def _our_frames(mp4: Path, timeline: dict) -> np.ndarray:
    frames = read_gray(mp4, timeline["fps"])
    if len(frames) != timeline["duration_f"]:
        raise MotionError(f"{mp4}: {len(frames)} frames, the timeline has {timeline['duration_f']}: "
                          "pass a full picture-only preview")
    return frames


def analyse_ours(mp4: Path, timeline: dict, frames: np.ndarray | None = None) -> dict:
    frames = _our_frames(mp4, timeline) if frames is None else frames
    mask = roi_mask(frames.shape[1:], None)
    shots = []
    for s in timeline["shots"]:
        a, b = s["record_f"], s["record_f"] + s["dur_f"]
        shots.append({"id": s["id"], "from_f": a, "to_f": b, "deadpan_from_f": s.get("deadpan_from_f"),
                      **analyse_shot(frames[a:b], mask, timeline["fps"])})
    return {"shots": shots}


def static(mp4: Path, timeline: dict, allow: list[str] | None = None, ours: dict | None = None,
           policy: StaticPolicy = StaticPolicy()) -> list[dict]:
    """Per Shot: static frames (pairs inside the Shot, before ``deadpan_from_f``), the longest run of them and
    its frames, judged by ``policy``; ``allow``ed Shots are ``allowed``."""
    ours = ours or analyse_ours(mp4, timeline)
    run_max = frames_of(policy.run_max_s, timeline["fps"])
    rows = []
    for s in ours["shots"]:
        dp = s.get("deadpan_from_f")
        counted = [r for r in s["frames"] if dp is None or r["f"] < dp]
        n_static = sum(r["static"] for r in counted)
        longest, span = longest_static(counted)
        allowed = None if policy.share is None else max(policy.min_allowed, math.floor(policy.share * len(counted)))
        bad = longest > run_max or (allowed is not None and n_static > allowed)
        status = "allowed" if s["id"] in (allow or []) else "fail" if bad else "pass"
        rows.append({"shot": s["id"], "frames": len(counted), "static": n_static, "longest": longest,
                     "longest_f": span, "run_max": run_max, "allowed": allowed, "status": status,
                     "static_f": [r["f"] for r in counted if r["static"]]})
    return rows


DEVIATION = re.compile(r"\[motion\s+(\S+)\s+(\w+)\]\s*(.*)")


def read_deviations(path: Path) -> dict[tuple[str, str], str]:
    """``- [motion <our shot> <row kind>] reason`` lines of ``deviations.md``."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}
    return {(m.group(1), m.group(2)): m.group(3).strip() for m in map(DEVIATION.search, text.splitlines()) if m}


def _shift(ref: dict, f: int) -> int:
    return sum(s["by_f"] for s in ref.get("shifts") or [] if f >= s["at_f"])


def _sign(x: float, eps: float) -> int:
    return 0 if abs(x) < eps else (1 if x > 0 else -1)


def compare_rows(ref_motion: dict, ours: dict, deviations: dict | None = None,
                 static_rows: list[dict] | None = None) -> list[dict]:
    """Rows per reference shot, matched to our Shot nearest its shifted start: zoom and pan direction, the start
    of each fast segment, amplitude (info), then the static rows. Low confidence makes a row ``info``; a failed
    row named in ``deviations`` becomes ``deviation``."""
    deviations = deviations or {}
    tol = frames_of(FAST_TOL_S, ref_motion["fps"])
    rows: list[dict] = []

    def add(sid, n, kind, status, note, conf="high"):
        if conf == "low" and status in ("pass", "fail"):
            status, note = "info", f"low confidence; {note}"
        if status == "fail" and (sid, kind) in deviations:
            status, note = "deviation", f"{deviations[(sid, kind)]}; {note}"
        rows.append({"shot": sid, "ref": n, "kind": kind, "status": status, "note": note})

    for r in ref_motion["shots"]:
        want = r["from_f"] + _shift(ref_motion, r["from_f"])
        o = min(ours["shots"], key=lambda s: (abs(s["from_f"] - want), s["from_f"]))
        sid, n = o["id"], r["n"]
        rz, oz = r["zoom_end"] - 1, o["zoom_end"] - 1
        if abs(rz) >= ZOOM_DIR_MIN:
            ok = _sign(oz, ZOOM_SIGN_EPS) == _sign(rz, ZOOM_SIGN_EPS)
            add(sid, n, "zoom", "pass" if ok else "fail", f"ref {r['zoom_end']:.3f}, ours {o['zoom_end']:.3f}",
                r["confidence"])
        axes = [i for i in (0, 1) if abs(r["pan_px"][i]) >= PAN_DIR_MIN_SHARE * REF_SHORT]
        if axes:
            eps = PAN_SIGN_MIN_SHARE * REF_SHORT
            ok = all(_sign(o["pan_px"][i], eps) == _sign(r["pan_px"][i], eps) for i in axes)
            add(sid, n, "pan", "pass" if ok else "fail", f"ref {r['pan_px']} px, ours {o['pan_px']} px",
                r["confidence"])
        ours_fast = [s["from_f"] for s in o["segments"] if s["kind"] == "fast"]
        for seg in (s for s in r["segments"] if s["kind"] == "fast"):
            near = [f for f in ours_fast if abs(f - seg["from_f"]) <= tol]
            add(sid, n, "fast", "pass" if near else "fail",
                f"ref fast from f{seg['from_f']}, ours {('from f' + str(near[0])) if near else f'none within ±{tol}'}",
                seg["confidence"])
        add(sid, n, "amplitude", "info",
            f"zoom ref {r['zoom_end']:.3f} ours {o['zoom_end']:.3f}; pan ref {r['pan_px']} ours {o['pan_px']}")
    for s in static_rows or []:
        add(s["shot"], None, "static", s["status"], _static_note(s))
    return rows


def side_by_side(ref_file: Path, ref: dict, ours: Path, timeline: dict, out: Path) -> Path:
    """Reference (re-timed by ``shifts``) left, ours right, both ``SIDE_H`` high; ours sets the length and sound."""
    fps, end = ref["fps"], ref["end_f"]
    shifts = sorted(ref.get("shifts") or [], key=lambda s: s["at_f"])
    cuts = [0, *[s["at_f"] for s in shifts], end]
    parts, chains = [], [f"[0:v]fps={fps},scale=-2:{SIDE_H},setsar=1,split={len(cuts) - 1}" +
                         "".join(f"[p{i}]" for i in range(len(cuts) - 1))]
    for i, (a, b) in enumerate(zip(cuts[:-1], cuts[1:])):
        by = shifts[i]["by_f"] if i < len(shifts) else 0
        nxt_trim = -shifts[i - 1]["by_f"] if i > 0 and shifts[i - 1]["by_f"] < 0 else 0
        step = f"[p{i}]trim=start_frame={a + nxt_trim}:end_frame={b},setpts=PTS-STARTPTS"
        if by > 0:
            step += f",tpad=stop_mode=clone:stop={by}"
        chains.append(step + f"[q{i}]")
        parts.append(f"[q{i}]")
    dur = timeline["duration_f"]
    chains.append("".join(parts) + f"concat=n={len(parts)}:v=1:a=0,tpad=stop_mode=add:stop={dur}:color=black[l]")
    chains.append(f"[1:v]scale=-2:{SIDE_H},setsar=1[r]")
    chains.append("[l][r]hstack=inputs=2[v]")
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [FFMPEG, "-v", "error", "-nostdin", "-y", "-i", str(ref_file), "-i", str(ours), "-filter_complex",
           ";".join(chains), "-map", "[v]", "-map", "1:a?", "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-frames:v", str(dur), str(out)]
    done = subprocess.run(cmd, capture_output=True, text=True)
    if done.returncode != 0:
        raise MotionError(f"side-by-side failed: {done.stderr.strip().splitlines()[-1:]}")
    return out


COLUMNS = ("shot", "ref", "kind", "status", "note")


def gap_md(timeline: dict, rows: list[dict], side: Path | None, policy: StaticPolicy) -> str:
    bad = [r for r in rows if r["status"] == "fail"]
    head = [f"# Motion gap: {timeline.get('episode', '')} against the reference", "",
            f"- timeline `source_hash`: `{timeline.get('source_hash', '')}`",
            f"- zoom direction where the reference changes {ZOOM_DIR_MIN:.0%} or more; pan direction where it moves "
            f"{PAN_DIR_MIN_SHARE:.2%} of the short side or more; each reference `fast` start within "
            f"±{frames_of(FAST_TOL_S, timeline['fps'])} frames; amplitude is info",
            f"- static: a run of more than {frames_of(policy.run_max_s, timeline['fps'])} static frames fails a Shot"
            + ("" if policy.share is None else
               f"; so do more than {policy.share:.0%} static frames in all ({policy.min_allowed} always allowed)"),
            *([f"- side-by-side: `{side}`"] if side else []), f"- failed rows: {len(bad)}", "",
            "| " + " | ".join(COLUMNS) + " |", "|" + "---|" * len(COLUMNS)]
    body = ["| " + " | ".join("" if r[c] is None else str(r[c]).replace("|", "\\|") for c in COLUMNS) + " |"
            for r in rows]
    return "\n".join(head + body) + "\n"


def _timeline(video: Path, path: str | None) -> dict:
    if path:
        return schema.read_json(Path(path))
    for p in (video / "toon" / "preview" / "timeline.json", video / "toon" / "timeline.json"):
        if p.is_file():
            return schema.read_json(p)
    raise MotionError(f"{video}: no toon/preview/timeline.json or toon/timeline.json")


def _static_note(r: dict) -> str:
    span = f" (f{r['longest_f'][0]}-{r['longest_f'][1]})" if r["longest_f"] else ""
    share = "" if r["allowed"] is None else f", {r['allowed']} allowed in all"
    return f"{r['static']} static of {r['frames']}, longest run {r['longest']}{span}, max {r['run_max']}{share}"


def _static_table(rows: list[dict]) -> str:
    return "\n".join(f"{r['shot']:6} {_static_note(r)}: {r['status']}" for r in rows)


def static_policy(video: Path, share: float | None = None, min_allowed: int | None = None,
                  run_max_s: float | None = None) -> StaticPolicy:
    """Defaults, then ``reference/reference.json`` ``static: {run_max_s, share, min_allowed}`` when present, then
    the flags."""
    try:
        ref = schema.read_json(video / "reference" / "reference.json")
    except schema.EpisodeError:
        ref = {}
    conf = (ref.get("static") if isinstance(ref, dict) else None) or {}
    base = StaticPolicy()
    return StaticPolicy(run_max_s=run_max_s if run_max_s is not None else conf.get("run_max_s", base.run_max_s),
                        share=share if share is not None else conf.get("share", base.share),
                        min_allowed=min_allowed if min_allowed is not None else conf.get("min_allowed",
                                                                                         base.min_allowed))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m cf.toon.refmotion")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("analyse", help="reference/reference.json -> reference/motion.json and strips")
    a.add_argument("video")
    for name in ("static", "compare"):
        p = sub.add_parser(name)
        p.add_argument("video")
        p.add_argument("--ours", required=True, help="full picture-only preview mp4")
        p.add_argument("--timeline", help="timeline.json (default: toon/preview/, else toon/)")
        p.add_argument("--allow", nargs="*", default=[], help="Shots exempt from the static rule")
        p.add_argument("--static-run-max-s", type=float, help="longest static run a Shot may have, seconds")
        p.add_argument("--static-share", type=float, help="also fail over this share of static frames (off by default)")
        p.add_argument("--static-min-allowed", type=int, help="with --static-share: static frames always allowed")
    sub.choices["compare"].add_argument("--deviations", help="deviations file (default: <video>/notes/deviations.md)")
    args = ap.parse_args(argv)
    video = Path(args.video)
    try:
        if args.cmd == "analyse":
            doc = analyse(video)
            for s in doc["shots"]:
                print(f"{s['n']:3} {s['from_f']:4}-{s['to_f']:<4} zoom {s['zoom_end']:.3f} pan {s['pan_px']} "
                      f"still {s['still_frames']}/{s['dur_f'] - 1} run {s['still_run']['frames']} {s['confidence']} "
                      + " ".join(f"{g['kind']}@{g['from_f']}" for g in s["segments"]))
            return 0
        timeline = _timeline(video, args.timeline)
        ours = analyse_ours(Path(args.ours), timeline)
        policy = static_policy(video, args.static_share, args.static_min_allowed, args.static_run_max_s)
        st = static(Path(args.ours), timeline, args.allow, ours, policy)
        if args.cmd == "static":
            print(_static_table(st))
            return 1 if any(r["status"] == "fail" for r in st) else 0
        ref = read_reference(video)
        try:
            motion = schema.read_json(video / "reference" / "motion.json")
        except schema.EpisodeError:
            raise MotionError("reference/motion.json missing: run python -m cf.toon.refmotion analyse first") from None
        motion["shifts"] = ref.get("shifts") or []
        deviations = Path(args.deviations) if args.deviations else video / DEVIATIONS
        rows = compare_rows(motion, ours, read_deviations(deviations), st)
        side = side_by_side(reference_file(video, ref), ref, Path(args.ours), timeline,
                            Path(args.ours).with_name(f"side-by-side-{Path(args.ours).stem}.mp4"))
        md = gap_md(timeline, rows, side, policy)
        (video / "reference" / "motion-gap.md").write_text(md, encoding="utf-8")
        _write(video / "reference" / "motion-gap.json",
               {"schema": GAP_SCHEMA, "source_hash": timeline.get("source_hash"), "ours": str(args.ours),
                "side_by_side": str(side), "failed": sum(r["status"] == "fail" for r in rows), "rows": rows,
                "shots": [{k: v for k, v in s.items() if k != "frames"} for s in ours["shots"]]})
        print(md, end="")
        return 1 if any(r["status"] == "fail" for r in rows) else 0
    except (MotionError, schema.EpisodeError, subprocess.CalledProcessError) as e:
        print(e)
        return 2


if __name__ == "__main__":
    sys.exit(main())
