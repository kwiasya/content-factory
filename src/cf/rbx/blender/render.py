"""Write PNG or WebP stills named by their zero-based episode frame."""

from __future__ import annotations

import errno
import shutil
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


FRAME_BYTES = round(1.19 * 1024 ** 2)
FLOOR_GIB = 10


def render_bytes(frames: int) -> int:
    """Disk a render of that many frames needs: 1.19 MiB a frame plus the 10 GiB floor."""
    return frames * FRAME_BYTES + FLOOR_GIB * 1024 ** 3


def check_render_space(path: Path | str, frames: int) -> None:
    """Before a render starts, require render_bytes(frames) free under the output path."""
    path = Path(path).expanduser().resolve()
    existing = path
    while not existing.exists():
        existing = existing.parent
    free = shutil.disk_usage(existing).free
    need = render_bytes(frames)
    if free < need:
        gib = 1024 ** 3
        raise OSError(errno.ENOSPC, f"Insufficient render space for {frames} frames: {free / gib:.3f} GiB "
                      f"available, {need / gib:.3f} GiB required", str(path))


def frame_path(out: Path | str, frame: int, file_format: str = "PNG") -> Path:
    if file_format not in ("PNG", "WEBP"):
        raise ValueError(f"unsupported Roblox family frame format: {file_format!r}")
    return Path(out) / f"{frame:04d}.{file_format.lower()}"


def render_shot(scene, shot: dict, out: Path | str, *, start: int = 0) -> list[Path]:
    """Render a built shot from episode frame start through start + frames - 1."""
    return render_frames(scene, range(start, start + shot["frames"]), out)


def render_frames(scene, frames, out: Path | str) -> list[Path]:
    """Render explicit episode frames from a scene configured by apply_look.

    Output paths follow the input order. Each completed still replaces its
    destination atomically so a failed render leaves any prior still intact.
    """
    import bpy

    frames = list(frames)
    if any(type(frame) is not int or frame < 0 for frame in frames):
        raise ValueError("render frames must be non-negative episode frame integers")
    if not frames:
        return []
    out = Path(out).expanduser().resolve()
    paths = [frame_path(out, frame, scene.render.image_settings.file_format) for frame in frames]
    out.mkdir(parents=True, exist_ok=True)
    restore_frame, subframe = scene.frame_current, scene.frame_subframe
    restore_path, restore_camera = scene.render.filepath, scene.camera
    try:
        with TemporaryDirectory(prefix=".render-", dir=out) as tmp:
            for frame, path in zip(frames, paths):
                check_space(out)
                scene.frame_set(bf(frame))
                target = Path(tmp) / path.name
                scene.render.filepath = str(target)
                result = bpy.ops.render.render(scene=scene.name, write_still=True)
                if "FINISHED" not in result or not target.is_file():
                    raise RuntimeError(f"{scene.name}: Blender failed to write episode frame {frame}")
                target.replace(path)
    finally:
        scene.render.filepath = restore_path
        scene.frame_set(restore_frame, subframe=subframe)
        scene.camera = restore_camera
    return paths
