#!/usr/bin/env python3
"""Render scan of a GameLong render or section: does the picture keep changing?

The author's v2 note on duke-bugs-long: no frame held over ~3-5 s. Two gates, one decode pass:

  gate 1  any visible change: a frame "changes" when more than --g1 of the picture (default 0.0003) differs by more
          than --pix grey levels (default 12) from the frame that opened the current stretch (so a slow drift adds up
          and still counts). No stretch without change longer than --g1-max s (default 3.5).
  gate 2  plate motion: the same with --g2 (default 0.01, 1 % of the picture), so a label writing on alone does not
          count. No stretch longer than --g2-max s (default 4.0).

Frames are decoded to 480x270 grey (area scaling). With --props (the GameLong props the render was made from) the
quote cards, the last shot (the end screen) and the black tail are exempt, and the scan checks that every props onset
(a diagram's from, a note's at, a card's or tag's from) shows up as a gate-1 change within 3 frames before to 25
after it ("onset recall"). --offset-f is the render's first frame on the props clock (a section starts at its
chapter's from_f).

    .venv/bin/python tools/render_scan.py <video> [--props props.json] [--offset-f N] [--json out.json]
        [--csv per-frame.csv] [--g1 0.0003] [--g2 0.01] [--g1-max 3.5] [--g2-max 4.0] [--pix 12] [--fps 30]

Jump cuts (with --props): at every shot boundary the last frame of A and the first of B are compared on 160x90 grey
(8x8-window SSIM). A cut is a jump (it reads as a lag, not a cut) when the two are not identical (mean difference
>= 1 level), not dark (a dip to black), still the same picture (SSIM >= --jump-lo, default 0.55) but not a
continuation (SSIM <= --jump-hi, default 0.95, and at least --jump-gap, default 0.12, under the SSIM of the
neighbouring frames inside A and B). Calibrated on duke-bugs-long v2 (the author's 1:37 cut) and duke-build-long's
final (2 borderline flags there: 377.17 s and 141.60 s).

Exit 0 when both gates pass (and, with --props, every onset is found and no cut jumps), 1 otherwise. Ported from the v2 planner's
ctx-scan scan.py + spans.py.
"""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
from typing import Iterable, Iterator

import numpy as np

W, H = 480, 270


def frames_of(video: str, w: int = W, h: int = H) -> Iterator[np.ndarray]:
    """Grey frames of the video at w x h (ffmpeg, area scaling)."""
    hw = ["-hwaccel", "videotoolbox"] if sys.platform == "darwin" else []
    cmd = ["ffmpeg", "-v", "error", *hw, "-i", video, "-an", "-vf", f"scale={w}:{h}:flags=area,format=gray",
           "-f", "rawvideo", "-pix_fmt", "gray", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    n = w * h
    assert p.stdout is not None
    try:
        while True:
            b = p.stdout.read(n)
            if len(b) < n:
                break
            yield np.frombuffer(b, np.uint8).reshape(h, w).astype(np.int16)
    finally:
        p.stdout.close()
        p.wait()


def changed_flags(frames: Iterable[np.ndarray], pix: int, fracs: list[float]) -> tuple[list[np.ndarray], np.ndarray]:
    """Per gate (one per frac): 1 where the frame differs from its stretch's opening frame on more than frac of the
    picture by more than pix levels (the opening frame then moves there); frame 0 is a change. Also the share of
    pixels that differ from the previous frame (for the CSV)."""
    out: list[list[int]] = [[] for _ in fracs]
    prev_share: list[float] = []
    anchors: list[np.ndarray | None] = [None] * len(fracs)
    prev = None
    for cur in frames:
        prev_share.append(0.0 if prev is None else float((np.abs(cur - prev) > pix).mean()))
        for i, fr in enumerate(fracs):
            a = anchors[i]
            if a is None:
                out[i].append(1)
                anchors[i] = cur
                continue
            share = float((np.abs(cur - a) > pix).mean())
            ch = 1 if share > fr else 0
            if ch:
                anchors[i] = cur
            out[i].append(ch)
        prev = cur
    return [np.array(o, np.uint8) for o in out], np.array(prev_share)


def exempt_mask(props: dict | None, n: int, offset_f: int, fps: float) -> np.ndarray:
    """1 on render frames that are exempt: quote cards, the last shot (the end screen), the black tail."""
    m = np.zeros(n, np.uint8)
    if not props:
        return m

    def mark(a: float, b: float) -> None:
        a, b = int(np.floor(a)) - offset_f, int(np.ceil(b)) - offset_f
        if b > 0 and a < n:
            m[max(0, a):min(n, b)] = 1

    for q in props.get("quotes") or []:
        mark(q["from"] * fps, q["to"] * fps)
    shots = props.get("shots") or []
    if shots:
        mark(shots[-1]["from_f"], shots[-1]["to_f"])
    mark(props.get("blackFrom_f", 10 ** 9), props.get("durationInFrames", 10 ** 9))
    return m


def gaps(changed: np.ndarray, exempt: np.ndarray, fps: float, min_s: float) -> list[tuple[int, int]]:
    """Stretches [a, b) between changes longer than min_s, an exempt frame counting as a change."""
    ch = (changed.astype(bool) | exempt.astype(bool))
    idx = list(np.nonzero(ch)[0]) + [len(ch)]
    if not idx or idx[0] != 0:
        idx = [0] + idx
    return [(int(a), int(b)) for a, b in zip(idx[:-1], idx[1:]) if (b - a) / fps > min_s]


def onsets(props: dict, changed: np.ndarray, offset_f: int, fps: float) -> tuple[int, list[str]]:
    """Props onsets inside the render and those with no gate-1 change from 3 frames before to 25 after."""
    ev = [(d["id"], d["from"]) for d in props.get("diagrams") or []]
    ev += [(c["id"], c["at"]) for c in props.get("cues") or []]
    ev += [(c["id"], c["from"]) for c in (props.get("cards") or []) + (props.get("tags") or [])]
    n = len(changed)
    inside = [(i, int(round(t * fps)) - offset_f) for i, t in ev if 0 <= int(round(t * fps)) - offset_f < n]
    miss = [i for i, f in inside if not changed[max(0, f - 3):min(n, f + 26)].any()]
    return len(inside), miss


def stats(changed: np.ndarray, exempt: np.ndarray, fps: float, limit: float) -> dict:
    """A gate's summary: share of frames that change, the longest stretch, stretches over the limit."""
    all_gaps = gaps(changed, exempt, fps, 0.0)
    lens = np.array([(b - a) / fps for a, b in all_gaps]) if all_gaps else np.zeros(1)
    over = [(a, b) for a, b in all_gaps if (b - a) / fps > limit]
    return {
        "frames": int(len(changed)),
        "changed_share": round(float(changed.mean()), 4) if len(changed) else 0.0,
        "longest_s": round(float(lens.max()), 2),
        "p95_s": round(float(np.percentile(lens, 95)), 2),
        "limit_s": limit,
        "over": [{"f0": a, "f1": b, "t0": round(a / fps, 2), "len_s": round((b - a) / fps, 2)} for a, b in over],
        "over_total_s": round(sum((b - a) / fps for a, b in over), 1),
        "pass": not over,
    }


def _small(a: np.ndarray) -> np.ndarray:
    """480x270 grey -> 160x90 (3x3 block means)."""
    h, w = a.shape[0] // 3 * 3, a.shape[1] // 3 * 3
    return a[:h, :w].astype(np.float32).reshape(h // 3, 3, w // 3, 3).mean((1, 3))


def ssim_small(a: np.ndarray, b: np.ndarray, win: int = 8) -> float:
    """Mean SSIM over win x win blocks of the 160x90 versions."""
    x, y = _small(a), _small(b)
    h, w = x.shape[0] // win * win, x.shape[1] // win * win
    bx = x[:h, :w].reshape(h // win, win, w // win, win).transpose(0, 2, 1, 3).reshape(-1, win * win)
    by = y[:h, :w].reshape(h // win, win, w // win, win).transpose(0, 2, 1, 3).reshape(-1, win * win)
    mx, my = bx.mean(1), by.mean(1)
    vx, vy = bx.var(1), by.var(1)
    cxy = ((bx - mx[:, None]) * (by - my[:, None])).mean(1)
    c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    s = ((2 * mx * my + c1) * (2 * cxy + c2)) / ((mx ** 2 + my ** 2 + c1) * (vx + vy + c2))
    return float(s.mean())


def _mad(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.abs(a.astype(np.float32) - b).mean())


def judge_cut(a: np.ndarray, b: np.ndarray, lo: float = 0.55, gap: float = 0.12, hi: float = 0.95,
              a_prev: np.ndarray | None = None, b_next: np.ndarray | None = None) -> dict:
    """A's last frame against B's first. A jump: not identical, not dark, the same picture still (SSIM >= lo) but not
    a continuation (SSIM <= hi and at least `gap` under the SSIM of the neighbouring frames inside A and B, so the cut
    changes the picture more than any frame of the shots does). Calibrated 11-23: the author's 1:37 cut (SSIM 0.61,
    inside 0.77) is one; duke-build-long's continuations (0.99/0.94, 0.90/0.98) are not."""
    mean_abs = _mad(a, b)
    identical = mean_abs < 1.0
    dark = max(float(a.mean()), float(b.mean())) < 12
    ss = ssim_small(a, b)
    inside = min([ssim_small(x, y) for x, y in ((a_prev, a), (b, b_next)) if x is not None and y is not None] + [1.0])
    motion = max([_mad(x, y) for x, y in ((a_prev, a), (b, b_next)) if x is not None and y is not None] + [0.0])
    jump = (not identical) and (not dark) and lo <= ss <= hi and inside - ss >= gap
    return {"ssim": round(ss, 3), "ssim_inside": round(inside, 3), "mean_abs": round(mean_abs, 2), "motion": round(motion, 2),
            "identical": identical, "dark": dark, "jump": jump}


def _owner(sh: dict) -> str:
    src = (sh.get("plate") or {}).get("src") or ""
    return "MR" if "/plates/shots/" in src or src.startswith("plates/shots/") else "REAL" if "/plates/real/" in src or src.startswith("plates/real/") else "MG"


def cut_pairs(props: dict, offset_f: int, n: int) -> list[dict]:
    """The shot boundaries inside the render: frame (render clock), shot A, shot B, owners A→B."""
    shots = sorted(props.get("shots") or [], key=lambda s: s["from_f"])
    out = []
    for a, b in zip(shots[:-1], shots[1:]):
        f = b["from_f"] - offset_f
        if 1 <= f < n:
            out.append({"f": f, "a": a["id"], "b": b["id"], "owner": f"{_owner(a)}→{_owner(b)}"})
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("video")
    ap.add_argument("--props")
    ap.add_argument("--offset-f", type=int, default=0)
    ap.add_argument("--json")
    ap.add_argument("--csv")
    ap.add_argument("--pix", type=int, default=12)
    ap.add_argument("--g1", type=float, default=0.0003)
    ap.add_argument("--g2", type=float, default=0.01)
    ap.add_argument("--g1-max", type=float, default=3.5)
    ap.add_argument("--g2-max", type=float, default=4.0)
    ap.add_argument("--fps", type=float, default=30.0)
    ap.add_argument("--jump-lo", type=float, default=0.55)
    ap.add_argument("--jump-gap", type=float, default=0.12)
    ap.add_argument("--jump-hi", type=float, default=0.95)
    a = ap.parse_args(argv)
    props = json.load(open(a.props)) if a.props else None
    cuts = cut_pairs(props, a.offset_f, 10 ** 9) if props else []
    want = {c["f"] + k for c in cuts for k in (-2, -1, 0, 1)}
    kept: dict[int, np.ndarray] = {}

    def tee(it: Iterable[np.ndarray]) -> Iterator[np.ndarray]:
        for i, fr in enumerate(it):
            if i in want:
                kept[i] = fr
            yield fr

    (c1, c2), prev_share = changed_flags(tee(frames_of(a.video)), a.pix, [a.g1, a.g2])
    ex = exempt_mask(props, len(c1), a.offset_f, a.fps)
    rep = {"video": a.video, "offset_f": a.offset_f, "pix": a.pix,
           "gate1": {"frac": a.g1, **stats(c1, ex, a.fps, a.g1_max)},
           "gate2": {"frac": a.g2, **stats(c2, ex, a.fps, a.g2_max)}}
    ok = rep["gate1"]["pass"] and rep["gate2"]["pass"]
    if props:
        n, miss = onsets(props, c1, a.offset_f, a.fps)
        rep["onsets"] = {"n": n, "found": n - len(miss), "missed": miss}
        ok = ok and not miss
        js = []
        for c in cuts:
            if c["f"] - 1 in kept and c["f"] in kept:
                js.append({**c, "t": round((c["f"] + a.offset_f) / a.fps, 2), **judge_cut(kept[c["f"] - 1], kept[c["f"]], a.jump_lo, a.jump_gap, a.jump_hi,
                                                                                    kept.get(c["f"] - 2), kept.get(c["f"] + 1))})
        rep["cuts"] = js
        ok = ok and not any(j["jump"] for j in js)
    rep["pass"] = ok
    if a.csv:
        with open(a.csv, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["f", "t", "share_prev", "g1", "g2", "exempt"])
            for f in range(len(c1)):
                w.writerow([f, round((f + a.offset_f) / a.fps, 4), round(float(prev_share[f]), 6), int(c1[f]), int(c2[f]), int(ex[f])])
    if a.json:
        json.dump(rep, open(a.json, "w"), indent=1)
    for g in ("gate1", "gate2"):
        r = rep[g]
        print(f"{g}: {'PASS' if r['pass'] else 'FAIL'}  changed {r['changed_share'] * 100:.1f} % of frames, longest {r['longest_s']} s, "
              f"p95 {r['p95_s']} s, {len(r['over'])} over {r['limit_s']} s ({r['over_total_s']} s)")
        for o in r["over"]:
            print(f"   {o['t0'] + a.offset_f / a.fps:8.2f} s  {o['len_s']:5.2f} s")
    if props:
        o = rep["onsets"]
        print(f"onsets: {o['found']}/{o['n']} found" + (f"; missed {', '.join(o['missed'])}" if o["missed"] else ""))
        jumps = [j for j in rep["cuts"] if j["jump"]]
        print(f"jump cuts: {len(jumps)} of {len(rep['cuts'])} cuts")
        for j in jumps:
            print(f"   {j['t']:8.2f} s  {j['a']} -> {j['b']}  {j['owner']}  ssim {j['ssim']} (inside {j['ssim_inside']})")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
