"""Write the picture as PNGs named by their zero-based episode frame."""

from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory

from .clock import bf


def frame_path(out: Path | str, frame: int) -> Path:
    return Path(out) / f"{frame:04d}.png"


def render_shot(scene, shot: dict, out: Path | str, *, start: int = 0) -> list[Path]:
    """Render a built shot from episode frame start through start + frames - 1."""
    return render_frames(scene, range(start, start + shot["frames"]), out)


def render_frames(scene, frames, out: Path | str) -> list[Path]:
    """Render explicit episode frames from a scene configured by apply_look.

    Output paths follow the input order. Each completed still replaces its
    destination atomically so a failed render leaves any prior PNG intact.
    """
    import bpy

    frames = list(frames)
    if any(type(frame) is not int or frame < 0 for frame in frames):
        raise ValueError("render frames must be non-negative episode frame integers")
    if not frames:
        return []
    if scene.render.image_settings.file_format != "PNG":
        raise ValueError("apply the PNG look to the scene before rendering")
    out = Path(out).expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)
    paths = [frame_path(out, frame) for frame in frames]
    restore_frame, subframe = scene.frame_current, scene.frame_subframe
    restore_path, restore_camera = scene.render.filepath, scene.camera
    try:
        with TemporaryDirectory(prefix=".render-", dir=out) as tmp:
            for frame, path in zip(frames, paths):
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
