#!/usr/bin/env python3
"""Visual metrics of a 16:9 render, section or plate: is it bright, lit, moving and readable?

The measures behind the duke-build-long v3 visual rules (build/critic-visual-tierdrops.md, MOTION-v3-BRIEF.md):
mean luma >= 35/255, black share <= 55 %, every hold moves (no stretch over 3 s where under 5 % of the screen
changes), the subject large (lit area), nothing that is only a caption on black.

    .venv/bin/python tools/visual_metrics.py <video> [--from S] [--to S] [--t0 S] [--fps 30]
        [--json out.json] [--per-second] [--band 890:1010] [--hold-change 0.05] [--hold-s 3]

Frames are scaled to 384x216 (area) and the caption band (layout y 890-1010 at 1080) is left out of every measure, so
captions never count as picture or motion. --t0 adds an offset to the printed times (a section's start on the video
clock, e.g. its first frame / 30). Exit 0 always; the verdict lines say which targets miss.

Measures:
  luma           mean Y (BT.709, 0-255) over all frames
  black          mean share of near-black pixels (Y < 20)
  lit_median     median share of lit pixels (the subject's size, roughly); low_lit = share of frames lit < 40 %
  motion_s       seconds whose median frame difference (mean |dY|) is > 1.0 (strong: > 2.0)
  holds          stretches longer than --hold-s where under --hold-change of the screen differs (|dY| > 20) from the
                 frame that opened the stretch (the critic's novelty measure); listed with start and length
  black_runs     stretches over 1 s where the picture is all but black (black share > 0.97): only a caption on black
  band_detail    gradient inside the caption band / gradient in the rest of the frame: on a PLATE (no captions) a value
                 well over 1 means lines or detail crowd where the captions will sit (checker N3/N9); meaningless on a
                 render with captions
"""
import argparse
import json
import subprocess
import sys

import numpy as np

W, H = 384, 216


def frames(src, start, dur):
    cmd = ["ffmpeg", "-v", "error"]
    if start:
        cmd += ["-ss", str(start)]
    cmd += ["-i", src]
    if dur:
        cmd += ["-t", str(dur)]
    cmd += ["-vf", f"scale={W}:{H}:flags=area", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    n = W * H * 3
    while True:
        b = p.stdout.read(n)
        if len(b) < n:
            break
        yield np.frombuffer(b, np.uint8).reshape(H, W, 3).astype(np.float32)
    p.wait()


def runs(mask, min_len):
    out, s = [], None
    for i, v in enumerate(list(mask) + [False]):
        if v and s is None:
            s = i
        if not v and s is not None:
            if i - s > min_len:
                out.append((s, i - s))
            s = None
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--from", dest="start", type=float, default=0)
    ap.add_argument("--to", type=float, default=None)
    ap.add_argument("--t0", type=float, default=0, help="offset added to printed times")
    ap.add_argument("--fps", type=float, default=30)
    ap.add_argument("--json")
    ap.add_argument("--per-second", action="store_true")
    ap.add_argument("--band", default="890:1010")
    ap.add_argument("--hold-change", type=float, default=0.05)
    ap.add_argument("--hold-s", type=float, default=3.0)
    a = ap.parse_args()
    b0, b1 = (int(int(v) * H / 1080) for v in a.band.split(":"))
    mask = np.ones((H, W), bool)
    mask[b0:b1] = False
    dur = (a.to - a.start) if a.to is not None else None

    Ys, blk, lit, diff, chg, bd = [], [], [], [], [], []
    prev = None
    anchor = None
    events = [0]
    for i, f in enumerate(frames(a.video, a.start, dur)):
        Y = 0.2126 * f[..., 0] + 0.7152 * f[..., 1] + 0.0722 * f[..., 2]
        m = Y[mask]
        Ys.append(float(m.mean()))
        nb = m < 20
        blk.append(float(nb.mean()))
        lit.append(float((~nb).mean()))
        diff.append(float(np.abs(Y - prev)[mask].mean()) if prev is not None else 0.0)
        chg.append(float((np.abs(Y - prev)[mask] > 12).mean()) if prev is not None else 0.0)
        gx, gy = np.abs(np.diff(Y, axis=1)), np.abs(np.diff(Y, axis=0))
        g = gx[:-1, :] + gy[:, :-1]
        rest = np.ones(g.shape, bool)
        rest[max(0, b0 - 1):b1] = False
        bd.append(float(g[b0:b1 - 1].mean() / max(1e-6, g[rest].mean())))
        if anchor is None:
            anchor = Y
        elif (np.abs(Y - anchor)[mask] > 20).mean() > a.hold_change:
            events.append(i)
            anchor = Y
        prev = Y
    n = len(Ys)
    if not n:
        print("no frames", file=sys.stderr)
        sys.exit(1)
    fps = a.fps
    T = n / fps
    t = lambda i: round(a.t0 + a.start + i / fps, 2)

    secs = []
    for s in range(int(np.ceil(T))):
        sl = slice(int(s * fps), int((s + 1) * fps))
        d = diff[sl][1:] if s == 0 else diff[sl]
        secs.append(dict(t=t(s * fps), Y=round(float(np.mean(Ys[sl])), 1), black=round(float(np.mean(blk[sl])), 3),
                         lit=round(float(np.mean(lit[sl])), 3), diff=round(float(np.median(d)) if len(d) else 0.0, 2)))
    dm = np.array([x["diff"] for x in secs])
    ev = np.array(events + [n])
    gaps = np.diff(ev)
    holds = [dict(start=t(int(ev[j])), len_s=round(gaps[j] / fps, 2)) for j in range(len(gaps)) if gaps[j] / fps > a.hold_s]
    br = [dict(start=t(s), len_s=round(L / fps, 2)) for s, L in runs([b > 0.97 for b in blk], int(fps))]
    res = dict(
        video=a.video, frames=n, seconds=round(T, 2), t0=t(0),
        luma=round(float(np.mean(Ys)), 1), black=round(float(np.mean(blk)), 3),
        lit_median=round(float(np.median(lit)), 3), low_lit=round(float(np.mean(np.array(lit) < 0.4)), 3),
        motion_s=int((dm > 1.0).sum()), strong_motion_s=int((dm > 2.0).sum()), seconds_total=len(secs),
        changes_per_min=round(len(events) / T * 60, 1),
        hold_total_s=round(sum(h["len_s"] for h in holds), 1), holds=holds, black_runs=br,
        band_detail=round(float(np.mean(bd)), 2),
        targets=dict(luma_ge_35=bool(np.mean(Ys) >= 35), black_le_55=bool(np.mean(blk) <= 0.55), no_hold_over_3s=not holds,
                     no_black_run=not br),
    )
    if a.per_second:
        res["per_second"] = secs
    if a.json:
        with open(a.json, "w") as fh:
            json.dump(res, fh, indent=1)
    print(f"{a.video}: {n} frames, {T:.1f} s (from {t(0)} s)")
    print(f"  luma {res['luma']} (target >= 35)   black {res['black'] * 100:.0f} % (target <= 55 %)   lit median {res['lit_median'] * 100:.0f} %   frames lit < 40 %: {res['low_lit'] * 100:.0f} %")
    print(f"  motion {res['motion_s']}/{len(secs)} s (strong {res['strong_motion_s']})   picture changes {res['changes_per_min']}/min   holds > {a.hold_s:g} s: {len(holds)} ({res['hold_total_s']} s)")
    for h in holds:
        print(f"    hold {h['start']} s for {h['len_s']} s")
    for r in br:
        print(f"    black {r['start']} s for {r['len_s']} s (only a caption on black?)")
    print(f"  caption-band detail x{res['band_detail']} of the rest (plates only: > 1.5 = the band is busier than the picture)")
    miss = [k for k, v in res["targets"].items() if not v]
    print("  targets: " + ("all met" if not miss else "MISSED " + ", ".join(miss)))


if __name__ == "__main__":
    main()
