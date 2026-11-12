"""Checks of a Resolve render of a Toon episode: SSIM against the engine preview inside Shots, palette on V1.

Pure helpers (``inside_shot_frames``, ``v1_only_frames``, ``fidelity``) have no I/O; ``ssim_frames`` and
``palette_diff`` are thin ffmpeg wrappers. Thresholds: ``FIDELITY_MEAN``, ``FIDELITY_P05``, ``PALETTE_MAX``.
"""

from __future__ import annotations

import re
import subprocess
from collections.abc import Iterable
from pathlib import Path

import cv2
import numpy as np

FIDELITY_MEAN = 0.97
FIDELITY_P05 = 0.93
PALETTE_MAX = 2
DECODE_RGB = "scale=in_color_matrix=bt709:in_range=tv:out_range=pc:flags=accurate_rnd+full_chroma_int,format=rgb24"


def inside_shot_frames(timeline: dict, aspect: str) -> list[int]:
    if aspect not in timeline["aspects"]:
        raise ValueError(f"aspect {aspect} is not in the timeline")
    shots = [s for s in timeline["shots"] if s["in_slice"]]
    frames = {f for s in shots for f in range(s["record_f"], s["record_f"] + s["dur_f"])}
    for t in timeline["transitions"]:
        frames -= set(range(t["record_f"], t["record_f"] + t["dur_f"]))
    for s in shots[1:]:
        frames -= {s["record_f"] - 1, s["record_f"]}
    return sorted(frames)


def v1_only_frames(plan: dict) -> tuple[list[tuple[int, str, int]], list[str]]:
    """``(record offset, shot id, picture source frame)`` at each Shot's middle frame left bare on V1, and the
    Shots whose middle frame a V2, V3 or V4 placement covers."""
    covers = [(p["record_offset"], p["record_offset"] + p["duration"]) for p in plan["placements"]
              if p["track_type"] == "video" and p["track_index"] > 1]
    frames, skipped = [], []
    for p in plan["placements"]:
        if p["kind"] != "picture":
            continue
        shot = p["id"].split(".")[0]
        mid = p["record_offset"] + p["duration"] // 2
        if any(a <= mid < b for a, b in covers):
            skipped.append(shot)
        else:
            frames.append((mid, shot, p["src_start"] + mid - p["record_offset"]))
    return frames, skipped


def ssim_frames(a: Path, b: Path) -> list[float]:
    done = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(a), "-i", str(b), "-lavfi",
                           "[0:v][1:v]ssim=stats_file=-", "-f", "null", "-"], capture_output=True, text=True,
                          check=True)
    return [float(m.group(1)) for m in re.finditer(r"All:([0-9.]+)", done.stdout)]


def fidelity(ssim: list[float], frames: Iterable[int]) -> dict:
    vals = [ssim[f] for f in frames if 0 <= f < len(ssim)]
    if not vals:
        return {"n": 0, "mean": None, "p05": None, "ok": False}
    mean, p05 = float(np.mean(vals)), float(np.percentile(vals, 5))
    return {"n": len(vals), "mean": round(mean, 5), "p05": round(p05, 5),
            "ok": mean >= FIDELITY_MEAN and p05 >= FIDELITY_P05}


def decode_frame(clip: Path, frame: int, width: int, height: int) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(clip), "-vf",
                          f"select=eq(n\\,{frame}),{DECODE_RGB}", "-frames:v", "1", "-f", "rawvideo", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.uint8).reshape(height, width, 3)


def palette_diff(png: Path, clip: Path, src_frame: int) -> dict:
    bgr = cv2.imread(str(png), cv2.IMREAD_COLOR)
    if bgr is None:
        raise ValueError(f"{png}: not a readable image")
    got = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    want = decode_frame(clip, src_frame, got.shape[1], got.shape[0])
    diff = np.abs(got.astype(int) - want.astype(int))
    return {"max": int(diff.max()), "mean": round(float(diff.mean()), 4), "ok": int(diff.max()) <= PALETTE_MAX}


def palette_verdict(rows: list[dict]) -> dict:
    """``skipped`` (not ok) when no V1-only frame was checked, else ``ok`` or ``fail`` over every row."""
    if not rows:
        return {"status": "skipped", "max": None, "ok": False}
    ok = all(r["ok"] for r in rows)
    return {"status": "ok" if ok else "fail", "max": max(r["max"] for r in rows), "ok": ok}
