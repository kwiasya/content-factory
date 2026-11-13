"""The loop without Resolve: ``python -m cf.toon preview`` (``docs/toon-loop.md``).

Compile the episode into ``<video>/toon/preview/timeline.json``, render the episode preview (or a range of it)
with ``render-toon.mjs --preview-only`` into ``<video>/toon/preview/``, mix VO, SFX and music for the range at the
plan's gains and fades (``plan.audio_placements``) and mux to ``<video>/out/preview/<id>-<aspect>[-A-B].mp4``.
The mp4 always has a stereo audio stream, silent when nothing is placed. Optional: a labelled contact strip, PNG
stills, and the render time per Shot (``--profile``). The last printed line is the timing JSON.
"""

from __future__ import annotations

import json
import math
import subprocess
import time
import wave
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

import cv2
import numpy as np

from cf.render_check import FFMPEG, FFPROBE, measure_loudness
from cf.toon import compile as tc
from cf.toon import plan, schema
from cf.toon import resolve_build as rb

RATE = 48000
CONCURRENCY = 8
SHOT_MS_PER_FRAME_MAX = 60.0
FULL_PREVIEW_S_MAX = 90.0
RENDER_TIMEOUT_S = 1800
STRIP_TILE_H = 448
SILENT_LUFS = -70.0


class PreviewError(Exception):
    """The preview cannot be made; the message is one line."""


class Renderer(Protocol):
    def render(self, timeline_path: Path, out_dir: Path, *, aspect: str, frames: tuple[int, int] | None,
               picture_only: bool, plate_only: bool, stills: list[int]) -> dict: ...


class NodeRenderer:
    """``node overlays/render-toon.mjs --preview-only``: returns its summary JSON (``preview``, ``stills``)."""

    def __init__(self, node: str = "node", script: Path = rb.RENDER_TOON, concurrency: int = CONCURRENCY):
        self.node, self.script, self.concurrency = node, Path(script).resolve(), concurrency

    def render(self, timeline_path: Path, out_dir: Path, *, aspect: str, frames: tuple[int, int] | None,
               picture_only: bool, plate_only: bool, stills: list[int]) -> dict:
        cmd = [self.node, str(self.script), "--timeline", str(timeline_path), "--out", str(out_dir),
               "--aspect", aspect, "--preview-only", "--concurrency", str(self.concurrency)]
        if frames is not None:
            cmd += ["--frames", f"{frames[0]}:{frames[1]}"]
        if picture_only:
            cmd.append("--picture-only")
        if plate_only:
            cmd.append("--plate-only")
        if stills:
            cmd += ["--stills", ",".join(str(f) for f in stills)]
        try:
            done = subprocess.run(cmd, cwd=self.script.parent, capture_output=True, text=True,
                                  timeout=RENDER_TIMEOUT_S)
        except subprocess.TimeoutExpired:
            raise PreviewError(f"render-toon.mjs did not finish in {RENDER_TIMEOUT_S} s") from None
        if done.returncode != 0:
            lines = [ln for ln in (done.stderr or "").splitlines() if ln.strip()]
            raise PreviewError(f"render-toon.mjs exit {done.returncode}: {lines[-1] if lines else 'no stderr'}")
        try:
            return json.loads([ln for ln in done.stdout.splitlines() if ln.strip()][-1])
        except (IndexError, json.JSONDecodeError):
            raise PreviewError(f"render-toon.mjs printed no summary JSON: {done.stdout[-200:]!r}") from None


def frame_range(timeline: dict, shots: list[str] | None = None,
                frames: tuple[int, int] | None = None) -> tuple[int, int]:
    """Record frames ``[A, B)``: the given ``frames``, the span of the named Shots, else the whole episode."""
    if frames is not None:
        a, b = frames
        if not 0 <= a < b <= timeline["duration_f"]:
            raise PreviewError(f"--frames {a}:{b} is not inside 0:{timeline['duration_f']}")
        return a, b
    if not shots:
        return 0, timeline["duration_f"]
    by_id = {s["id"]: s for s in timeline["shots"]}
    unknown = [s for s in shots if s not in by_id]
    if unknown:
        raise PreviewError(f"--shots: unknown shots {', '.join(unknown)}")
    picked = [by_id[s] for s in shots]
    return min(s["record_f"] for s in picked), max(s["record_f"] + s["dur_f"] for s in picked)


def _s(frames: float, fps: int) -> str:
    return f"{frames / fps:.6g}"


def _length_f(file: str, fps: int) -> float:
    try:
        with wave.open(file, "rb") as w:
            return w.getnframes() / w.getframerate() * fps
    except (OSError, EOFError, wave.Error):
        pass
    out = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", file],
                         capture_output=True, text=True)
    try:
        return float(out.stdout.strip()) * fps
    except ValueError:
        raise PreviewError(f"cannot read the length of {file}") from None


def audio_graph(timeline: dict, start_f: int, end_f: int) -> tuple[list[str], str]:
    """Input files and the ``-filter_complex`` that mixes every audio placement overlapping ``[start_f, end_f)``
    into ``[aout]``: stereo, 48 kHz, exactly the range long. Input ``k`` of the list is ffmpeg input ``k + 1``."""
    fps = timeline["fps"]
    dur = _s(end_f - start_f, fps)
    files: list[str] = []
    chains: list[str] = []
    for p in plan.audio_placements(timeline):
        r = p["record_offset"]
        length = p["duration"] if p["duration"] is not None else _length_f(p["file"], fps) - p["src_start"]
        if r >= end_f or r + length <= start_f:
            continue
        k = len(files)
        files.append(p["file"])
        trim = f"atrim=start={_s(p['src_start'], fps)}"
        if p["src_end"] is not None:
            trim += f":end={_s(p['src_end'], fps)}"
        steps = [trim, "asetpts=PTS-STARTPTS", f"aresample={RATE}",
                 "pan=stereo|c0=c0|c1=c0" if plan.channels(p["id"], p["file"]) == 1
                 else "aformat=channel_layouts=stereo"]
        if p["volume_db"]:
            steps.append(f"volume={p['volume_db']:g}dB")
        fades = p["fades"] or {}
        if fades.get("FadeIn"):
            steps.append(f"afade=t=in:st=0:d={_s(fades['FadeIn'], fps)}")
        if fades.get("FadeOut"):
            steps.append(f"afade=t=out:st={_s(length - fades['FadeOut'], fps)}:d={_s(fades['FadeOut'], fps)}")
        if r < start_f:
            steps += [f"atrim=start={_s(start_f - r, fps)}", "asetpts=PTS-STARTPTS"]
        if r > start_f:
            steps.append(f"adelay={RATE * (r - start_f) // fps}S:all=1")
        chains.append(f"[{k + 1}:a]{','.join(steps)}[a{k}]")
    if not files:
        return [], f"anullsrc=r={RATE}:cl=stereo,atrim=end={dur}[aout]"
    mix = "".join(f"[a{k}]" for k in range(len(files)))
    chains.append(f"{mix}amix=inputs={len(files)}:normalize=0,apad=whole_dur={dur},atrim=end={dur}[aout]")
    return files, ";".join(chains)


def _render_s(summary: dict, wall_s: float) -> float:
    """The renderer's own render seconds (no bundle or browser start), else the wall clock around the call."""
    got = summary.get("render_s")
    return float(got) if isinstance(got, (int, float)) else wall_s


def _video_frames(mp4: Path) -> int:
    out = subprocess.run([FFPROBE, "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries",
                          "stream=nb_read_packets", "-of", "csv=p=0", str(mp4)], capture_output=True, text=True)
    try:
        return int(out.stdout.strip())
    except ValueError:
        raise PreviewError(f"ffprobe cannot count the frames of {mp4}") from None


def mux(video_mp4: Path, files: list[str], graph: str, out: Path, dur_s: str) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    part = out.with_name(out.stem + ".part" + out.suffix)
    cmd = [FFMPEG, "-v", "error", "-nostdin", "-y", "-i", str(video_mp4)]
    for f in files:
        cmd += ["-i", f]
    cmd += ["-filter_complex", graph, "-map", "0:v", "-map", "[aout]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "-ar", str(RATE), "-t", dur_s, str(part)]
    done = subprocess.run(cmd, capture_output=True, text=True)
    if done.returncode != 0:
        raise PreviewError(f"ffmpeg mux failed: {done.stderr.strip().splitlines()[-1:]}")
    part.replace(out)


def _lufs(mp4: Path) -> float | None:
    i = measure_loudness(mp4).get("input_i")
    try:
        i = float(i)
    except (TypeError, ValueError):
        return None
    return round(i, 2) if math.isfinite(i) and i > SILENT_LUFS else None


def _decode(mp4: Path, picks: list[int], w: int, h: int) -> dict[int, np.ndarray]:
    sel = "+".join(f"eq(n\\,{n})" for n in picks)
    raw = subprocess.run([FFMPEG, "-v", "error", "-nostdin", "-i", str(mp4), "-vf", f"select='{sel}',scale={w}:{h}",
                          "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
                         capture_output=True, check=True).stdout
    frames = np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3)
    return dict(zip(picks, frames))


def contact_strip(mp4: Path, timeline: dict, start_f: int, end_f: int, n: int, aspect: str, out: Path) -> Path:
    """One labelled row per Shot in the range, ``n`` frames spread over the Shot's part of it."""
    canvas = timeline["aspects"][aspect]
    h = STRIP_TILE_H
    w = int(round(h * canvas["width"] / canvas["height"] / 2)) * 2
    rows_spec = []
    for s in timeline["shots"]:
        a, b = max(s["record_f"], start_f), min(s["record_f"] + s["dur_f"], end_f)
        if a >= b:
            continue
        idx = [a + (b - 1 - a) // 2] if n == 1 else [round(a + (b - 1 - a) * i / (n - 1)) for i in range(n)]
        rows_spec.append((s, idx))
    picks = sorted({f - start_f for _, idx in rows_spec for f in idx})
    frames = _decode(mp4, picks, w, h)
    rows = []
    for s, idx in rows_spec:
        tiles = []
        for f in idx:
            im = frames[f - start_f].copy()
            label = f"{s['id']} {f - s['record_f']}"
            cv2.rectangle(im, (0, 0), (12 * len(label) + 8, 26), (0, 0, 0), -1)
            cv2.putText(im, label, (4, 19), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1, cv2.LINE_AA)
            tiles.append(im)
        rows.append(np.hstack(tiles))
    width = max(r.shape[1] for r in rows)
    sheet = np.vstack([np.pad(r, ((0, 0), (0, width - r.shape[1]), (0, 0))) for r in rows])
    out.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out), sheet, [cv2.IMWRITE_JPEG_QUALITY, 85])
    return out


def _still_frames(timeline: dict, stills: list[tuple[str, int]]) -> list[int]:
    by_id = {s["id"]: s for s in timeline["shots"]}
    out = []
    for sid, f in stills:
        s = by_id.get(sid)
        if s is None:
            raise PreviewError(f"--stills: unknown shot {sid}")
        if not 0 <= f < s["dur_f"]:
            raise PreviewError(f"--stills: {sid}:{f} is outside the Shot (0..{s['dur_f'] - 1})")
        out.append(s["record_f"] + f)
    return out


def build(timeline: dict, video: Path, *, timeline_path: Path | None = None, aspect: str = "9x16",
          shots: list[str] | None = None, frames: tuple[int, int] | None = None, picture_only: bool = False,
          plate_only: bool = False, strip: int | None = None, stills: list[tuple[str, int]] | None = None,
          profile: bool = False, renderer: Renderer | None = None, compile_s: float = 0.0,
          out: Callable[[str], None] = print) -> dict:
    """Render, mix and mux one preview of ``timeline`` (already compiled); returns the report it prints."""
    t0 = time.perf_counter()
    video = Path(video)
    if aspect not in timeline["aspects"]:
        raise PreviewError(f"aspect {aspect} is not in the timeline ({', '.join(timeline['aspects'])})")
    renderer = renderer or NodeRenderer()
    work = video / "toon" / "preview"
    work.mkdir(parents=True, exist_ok=True)
    if timeline_path is None:
        timeline_path = work / "timeline.json"
        tc.write(timeline, timeline_path)
    start_f, end_f = frame_range(timeline, shots, frames)
    full = (start_f, end_f) == (0, timeline["duration_f"])
    still_f = _still_frames(timeline, stills or [])
    fps = timeline["fps"]

    t = time.perf_counter()
    got = renderer.render(timeline_path, work, aspect=aspect, frames=None if full else (start_f, end_f),
                          picture_only=picture_only, plate_only=plate_only, stills=still_f)
    render_wall_s = time.perf_counter() - t
    render_s = _render_s(got, render_wall_s)
    rendered = Path(got["preview"])
    n = end_f - start_f
    if _video_frames(rendered) != n:
        raise PreviewError(f"{rendered}: {_video_frames(rendered)} frames, the range {start_f}:{end_f} has {n}")

    stem = f"{timeline['episode']}-{aspect}" + ("-plate" if plate_only else "-picture" if picture_only else "")
    stem += "" if full else f"-{start_f}-{end_f}"
    dest = video / "out" / "preview"
    target = dest / f"{stem}.mp4"
    t = time.perf_counter()
    files, graph = audio_graph(timeline, start_f, end_f)
    mux(rendered, files, graph, target, _s(n, fps))
    mux_s = time.perf_counter() - t
    lufs = _lufs(target) if files else None

    report: dict = {"out": str(target), "frames": [start_f, end_f], "strip": None, "stills": [], "profile": []}
    if strip:
        report["strip"] = str(contact_strip(target, timeline, start_f, end_f, strip, aspect, dest / f"{stem}-strip.jpg"))
    for (sid, f), png in zip(stills or [], got.get("stills") or []):
        moved = dest / f"{timeline['episode']}-{aspect}-{sid}-f{f}.png"
        Path(png).replace(moved)
        report["stills"].append(str(moved))
    over: list[str] = []
    ms_per_frame = render_s * 1000 / n
    if ms_per_frame > SHOT_MS_PER_FRAME_MAX:
        over.append(f"ms_per_frame {ms_per_frame:.1f} > {SHOT_MS_PER_FRAME_MAX:g}")
    if profile:
        for s in timeline["shots"]:
            a, b = max(s["record_f"], start_f), min(s["record_f"] + s["dur_f"], end_f)
            if a >= b:
                continue
            t = time.perf_counter()
            one = renderer.render(timeline_path, work, aspect=aspect, frames=(a, b), picture_only=picture_only,
                                  plate_only=plate_only, stills=[])
            ms = _render_s(one, time.perf_counter() - t) * 1000 / (b - a)
            report["profile"].append({"shot": s["id"], "frames": b - a, "ms_per_frame": round(ms, 1)})
            if ms > SHOT_MS_PER_FRAME_MAX:
                over.append(f"{s['id']} ms_per_frame {ms:.1f} > {SHOT_MS_PER_FRAME_MAX:g}")
    total_s = compile_s + time.perf_counter() - t0
    if full and total_s > FULL_PREVIEW_S_MAX:
        over.append(f"total_s {total_s:.1f} > {FULL_PREVIEW_S_MAX:g}")
    report["timing"] = {"compile_s": round(compile_s, 2), "render_s": round(render_s, 2),
                        "render_wall_s": round(render_wall_s, 2),
                        "ms_per_frame": round(ms_per_frame, 1), "mux_s": round(mux_s, 2), "total_s": round(total_s, 2),
                        "lufs": lufs, "over_budget": over}
    out(str(target))
    if report["strip"]:
        out(report["strip"])
    for p in report["stills"]:
        out(p)
    for r in report["profile"]:
        out(f"{r['shot']:6} {r['frames']:4} f {r['ms_per_frame']:7.1f} ms/frame")
    out(json.dumps(report["timing"]))
    return report


def run(video: Path | str, *, episode: Path | str | None = None, renderer: Renderer | None = None,
        out: Callable[[str], None] = print, **kw) -> int:
    """Compile, then ``build``; 0 when the preview is written (also over budget), 1 when it cannot be made."""
    try:
        dirs = rb.ToonDirs.of(video)
        ep = Path(episode) if episode else schema.episode_path(dirs.video)
        t = time.perf_counter()
        doc = tc.compile_episode(ep)
        compile_s = time.perf_counter() - t
        build(doc, dirs.video, renderer=renderer, compile_s=compile_s, out=out, **kw)
    except tc.CompileError as e:
        for p in e.problems:
            out(p)
        return 1
    except (PreviewError, rb.ToonBuildError, schema.EpisodeError, subprocess.CalledProcessError) as e:
        out(f"preview: {e}")
        return 1
    return 0
