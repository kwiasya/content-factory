"""Write PNG or WebP stills named by their zero-based episode frame.

A render can resume: a still already on disk whole (a PNG through its IEND chunk, a WebP whose RIFF size matches
the file) at the size the render would write is skipped, anything else, a cut or empty last still included, is
rendered again (``todo_frames``). A long range splits into up to MAX_JOBS contiguous runs (``split_frames``), one
background Blender each (``python -m cf.rbx render --jobs N``). Blender's own ``use_overwrite``/``use_placeholder``
only act on an animation render; these stills render one by one, so the skip is done here.

Each still's fingerprint (``shot_fingerprint``: the look preset, the picture tokens of style.json, the picture size,
the episode's picture fields and the shot's own spec and start) is recorded in ``.fingerprints.json`` next to the
stills as it is written; a resume given the fingerprint renders again every still whose record differs or is missing,
so a changed look, size, shot or cut never leaves a stale still behind.

Disk: ``render_bytes`` sizes the up-front check at BYTES_PER_PIXEL of the picture a frame, and after its first still
a render checks the stills it has left at that still's measured size (FRAME_MARGIN over it), so a run that would fill
the disk stops before it starts the rest.
"""

from __future__ import annotations

import errno
import fcntl
import hashlib
import json
import os
import shutil
import struct
from pathlib import Path
from tempfile import TemporaryDirectory

from .clock import bf


def check_space(path: Path | str, floor_gb: float = 10) -> None:
    """Require floor_gb GiB free on the filesystem containing the output path."""
    path = Path(path).expanduser().resolve()
    existing = path
    while not existing.exists():
        existing = existing.parent
    free = shutil.disk_usage(existing).free
    gib = 1024 ** 3
    if free < floor_gb * gib:
        raise OSError(errno.ENOSPC, f"Insufficient render space: {free / gib:.3f} GiB available, "
                      f"{floor_gb:g} GiB required", str(path))


# Measured 2026-11-29 on rendered stills: PNG 1.00-1.09 B/px a mean, 1.22 at most (rbx-ep01 v06 1080x1290; a 4K
# full-layout frame is 7.9-8.3 MiB, 1.01 B/px); lossless WebP 0.6-0.8 (lbf-long-02). One bound for both.
BYTES_PER_PIXEL = 1.25
FRAME_MARGIN = 1.25
FLOOR_GIB = 10


MAX_JOBS = 3
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
PNG_END = b"\x00\x00\x00\x00IEND\xaeB`\x82"
FINGERPRINTS = ".fingerprints.json"


def _free(path: Path) -> int:
    existing = path
    while not existing.exists():
        existing = existing.parent
    return shutil.disk_usage(existing).free


def render_bytes(frames: int, size: tuple[int, int]) -> int:
    """Disk a render of that many frames of size (width, height) pixels needs: BYTES_PER_PIXEL a pixel (the most
    measured on real stills) plus the FLOOR_GIB floor."""
    return round(frames * size[0] * size[1] * BYTES_PER_PIXEL) + FLOOR_GIB * 1024 ** 3


def check_render_space(path: Path | str, frames: int, size: tuple[int, int]) -> None:
    """Before a render starts, require render_bytes(frames, size) free under the output path."""
    path = Path(path).expanduser().resolve()
    free = _free(path)
    need = render_bytes(frames, size)
    if free < need:
        gib = 1024 ** 3
        raise OSError(errno.ENOSPC, f"Insufficient render space for {frames} frames: {free / gib:.3f} GiB "
                      f"available, {need / gib:.3f} GiB required", str(path))


def check_frames_left(path: Path | str, frames: int, still_bytes: int) -> None:
    """After the first still: require frames more stills of still_bytes (times FRAME_MARGIN) plus the floor."""
    path = Path(path).expanduser().resolve()
    free = _free(path)
    need = round(frames * still_bytes * FRAME_MARGIN) + FLOOR_GIB * 1024 ** 3
    if free < need:
        gib = 1024 ** 3
        raise OSError(errno.ENOSPC, f"Insufficient render space for the {frames} frames left at "
                      f"{still_bytes / 1024 ** 2:.2f} MiB a still: {free / gib:.3f} GiB available, "
                      f"{need / gib:.3f} GiB required", str(path))


# Fields that never reach a Blender still: the sound, the notes, the burned or uploaded words and chapter names.
EPISODE_NOT_PICTURE = frozenset({"shots", "title", "notes", "upload", "chapters", "bubbles", "sound", "part",
                                 "description"})
SHOT_NOT_PICTURE = frozenset({"sound", "notes"})


def shot_fingerprint(episode: dict, shot: dict, start: int, size: tuple[int, int]) -> str:
    """The fingerprint of a shot's stills: a hash of the look preset (look.json), the picture tokens of the episode's
    Format style.json (layout_full, safe_zone; zones.episode_style, read here and never from look.use_style, so the
    launcher and the builder hash alike), the still size, the episode's fields but the shots and EPISODE_NOT_PICTURE,
    the shot's fields but SHOT_NOT_PICTURE, and its start frame. Rigs, rooms, faces and the action library are not
    in it."""
    from cf.rbx.zones import episode_style

    from . import look

    style = episode_style(episode)
    spec = {
        "look": look.load_preset(),
        "style": {k: style.get(k) for k in ("layout_full", "safe_zone")},
        "size": list(size),
        "episode": {k: v for k, v in episode.items() if k not in EPISODE_NOT_PICTURE},
        "shot": {k: v for k, v in shot.items() if k not in SHOT_NOT_PICTURE},
        "start": start,
    }
    return hashlib.sha256(json.dumps(spec, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:16]


def read_fingerprints(out: Path | str) -> dict[int, str]:
    """The recorded fingerprint by frame of the stills under out ({} when none is recorded)."""
    try:
        data = json.loads((Path(out) / FINGERPRINTS).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {int(k): v for k, v in (data.get("frames") or {}).items()}


def record_fingerprints(out: Path | str, records: dict[int, str]) -> None:
    """Merge records (frame: fingerprint) into out/.fingerprints.json under a lock, replacing it atomically, so the
    parts of a split render can record at once."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / ".fingerprints.lock", "a", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        frames = {str(k): v for k, v in read_fingerprints(out).items()}
        frames.update({str(k): v for k, v in records.items()})
        tmp = out / f".{FINGERPRINTS}.{os.getpid()}"
        tmp.write_text(json.dumps({"schema": "cf-rbx-fingerprints/1", "frames": frames}, sort_keys=True),
                       encoding="utf-8")
        tmp.replace(out / FINGERPRINTS)


def frame_path(out: Path | str, frame: int, file_format: str = "PNG") -> Path:
    if file_format not in ("PNG", "WEBP"):
        raise ValueError(f"unsupported Roblox family frame format: {file_format!r}")
    return Path(out) / f"{frame:04d}.{file_format.lower()}"


def _png_size(data: bytes, length: int, tail: bytes):
    if data[:8] != PNG_SIGNATURE or data[12:16] != b"IHDR" or tail != PNG_END:
        return None
    return struct.unpack(">II", data[16:24])


def _webp_size(data: bytes, length: int):
    if data[:4] != b"RIFF" or data[8:12] != b"WEBP" or struct.unpack("<I", data[4:8])[0] + 8 != length:
        return None
    kind, body = data[12:16], data[20:]
    if kind == b"VP8L" and body[:1] == b"\x2f":
        bits = struct.unpack("<I", body[1:5])[0]
        return (bits & 0x3FFF) + 1, (bits >> 14 & 0x3FFF) + 1
    if kind == b"VP8X":
        return (int.from_bytes(body[4:7], "little") + 1, int.from_bytes(body[7:10], "little") + 1)
    if kind == b"VP8 " and body[3:6] == b"\x9d\x01\x2a":
        w, h = struct.unpack("<HH", body[6:10])
        return w & 0x3FFF, h & 0x3FFF
    return None


def frame_size(path: Path | str) -> tuple[int, int] | None:
    """The (width, height) of a whole PNG or WebP still, or None for a missing, empty, cut or unknown file."""
    try:
        with open(path, "rb") as stream:
            head = stream.read(64)
            stream.seek(0, 2)
            length = stream.tell()
            stream.seek(max(0, length - len(PNG_END)))
            tail = stream.read()
    except OSError:
        return None
    if length < 30:
        return None
    return _png_size(head, length, tail) or _webp_size(head, length)


def todo_frames(out: Path | str, frames, size: tuple[int, int], file_format: str = "PNG",
                fingerprint: str | None = None) -> list[int]:
    """The frames, in order, whose still under out is missing, not whole, or not size (width, height), and, given a
    fingerprint, whose recorded fingerprint is another or missing."""
    records = read_fingerprints(out) if fingerprint is not None else {}
    return [f for f in frames if frame_size(frame_path(out, f, file_format)) != tuple(size)
            or (fingerprint is not None and records.get(f) != fingerprint)]


def shot_todo(episode: dict, clock, out: Path | str, size: tuple[int, int], file_format: str, *, shots=None,
              frames=None, resume: bool = False) -> dict[str, tuple[list[int], list[int], str]]:
    """By chosen shot id (shots: ids, default all; frames: episode frames, default all), in cut order: its wanted
    frames, the ones of them to render (all, or with resume todo_frames against its fingerprint) and its
    shot_fingerprint at size."""
    table = {}
    for shot_id in clock.order:
        if shots and shot_id not in shots:
            continue
        start, end = clock.span(shot_id)
        wanted = [f for f in range(start, end) if frames is None or f in frames]
        fingerprint = shot_fingerprint(episode, clock.shots[shot_id], start, size)
        todo = todo_frames(out, wanted, size, file_format, fingerprint) if resume else wanted
        table[shot_id] = (wanted, todo, fingerprint)
    return table


def split_frames(frames, jobs: int) -> list[list[int]]:
    """Sorted frames in at most jobs contiguous runs whose lengths differ by one at most."""
    if type(jobs) is not int or not 1 <= jobs <= MAX_JOBS:
        raise ValueError(f"render jobs must be 1 to {MAX_JOBS}, got {jobs!r}")
    frames = sorted(frames)
    jobs = min(jobs, len(frames))
    runs, start = [], 0
    for i in range(jobs):
        end = start + len(frames) // jobs + (1 if i < len(frames) % jobs else 0)
        runs.append(frames[start:end])
        start = end
    return runs


def frame_ranges(frames) -> str:
    """Frames as the comma-separated frames and first-last ranges ``clock.frame_list`` reads."""
    parts, frames = [], sorted(set(frames))
    i = 0
    while i < len(frames):
        j = i
        while j + 1 < len(frames) and frames[j + 1] == frames[j] + 1:
            j += 1
        parts.append(str(frames[i]) if i == j else f"{frames[i]}-{frames[j]}")
        i = j + 1
    return ",".join(parts)


def render_shot(scene, shot: dict, out: Path | str, *, start: int = 0) -> list[Path]:
    """Render a built shot from episode frame start through start + frames - 1."""
    return render_frames(scene, range(start, start + shot["frames"]), out)


def render_frames(scene, frames, out: Path | str, *, scale: int = 1, resume: bool = False,
                  fingerprint: str | None = None, frames_after: int = 0) -> list[Path]:
    """Render explicit episode frames from a scene configured by apply_look.

    Output paths follow the input order. Each completed still replaces its
    destination atomically so a failed render leaves any prior still intact.
    ``scale`` multiplies the picture for this render only (look.render_scale: 2 for a final, 1 for a preview), so
    framing, aim and zones, which read the scene's resolution, stay in canvas pixels. With ``resume`` a still
    already whole at that size (and, given a fingerprint, recorded with it) is kept and not rendered again
    (todo_frames); every path is still returned. Each written still records the fingerprint, when given. After the
    first still the frames left, with frames_after more a caller renders next (the later shots), are checked against
    the disk at its size (check_frames_left).
    """
    import bpy

    frames = list(frames)
    if any(type(frame) is not int or frame < 0 for frame in frames):
        raise ValueError("render frames must be non-negative episode frame integers")
    if type(scale) is not int or scale < 1:
        raise ValueError(f"render scale must be a positive integer, got {scale!r}")
    if not frames:
        return []
    out = Path(out).expanduser().resolve()
    file_format = scene.render.image_settings.file_format
    paths = [frame_path(out, frame, file_format) for frame in frames]
    out.mkdir(parents=True, exist_ok=True)
    restore_frame, subframe = scene.frame_current, scene.frame_subframe
    restore_path, restore_camera = scene.render.filepath, scene.camera
    restore_percentage = scene.render.resolution_percentage
    percentage = restore_percentage * scale
    size = (scene.render.resolution_x * percentage // 100, scene.render.resolution_y * percentage // 100)
    todo = set(todo_frames(out, frames, size, file_format, fingerprint) if resume else frames)
    left = len([frame for frame in frames if frame in todo])
    measured = False
    try:
        scene.render.resolution_percentage = percentage
        with TemporaryDirectory(prefix=".render-", dir=out) as tmp:
            for frame, path in zip(frames, paths):
                if frame not in todo:
                    continue
                check_space(out)
                scene.frame_set(bf(frame))
                target = Path(tmp) / path.name
                scene.render.filepath = str(target)
                result = bpy.ops.render.render(scene=scene.name, write_still=True)
                if "FINISHED" not in result or not target.is_file():
                    raise RuntimeError(f"{scene.name}: Blender failed to write episode frame {frame}")
                target.replace(path)
                left -= 1
                if fingerprint is not None:
                    record_fingerprints(out, {frame: fingerprint})
                if not measured:
                    measured = True
                    check_frames_left(out, left + frames_after, path.stat().st_size)
    finally:
        scene.render.resolution_percentage = restore_percentage
        scene.render.filepath = restore_path
        scene.frame_set(restore_frame, subframe=subframe)
        scene.camera = restore_camera
    return paths
