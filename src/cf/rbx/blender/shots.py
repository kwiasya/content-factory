"""Locked shot cameras, camera impulses and contact sheets."""

from __future__ import annotations

import math
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from cf.rbx.episode import CAMERAS, FPS, IMPULSES

from .clock import bf

# Each tuple is (camera offset from the world-space aim point in metres, lens in mm).
# Zero bearing puts the camera on the -Y side of the aim point.
CAMERA_FRAMING = {
    "wide": ((0.0, -4.0, 0.13), 38),
    "floor": ((-0.2, -2.5, -0.67), 32),
    "face_xcu": ((0.0, -1.35, 0.02), 54),
    "ots": ((0.76, -2.3, 0.22), 44),
    "pov_hands": ((0.0, -0.62, 0.32), 32),
    "doorway": ((0.38, -3.25, 0.12), 42),
}

# (Offset along camera right, offset along camera up, lens multiplier).
_REST = (0.0, 0.0, 1.0)
_IMPULSE_SAMPLES = {
    "shake": ((-0.042, 0.028, 1.0), (0.032, -0.019, 1.0), (-0.017, 0.008, 1.0), _REST),
    "snap_zoom": ((0.0, 0.0, 1.24), (0.0, 0.0, 1.18), (0.0, 0.0, 1.08), _REST),
}


def camera_framing(preset: str, bearing: float = 0.0, distance_scale: float = 1.0):
    """Return the world offset and lens. Bearing rotates about +Z in degrees."""
    if preset not in CAMERAS:
        raise ValueError(f"unknown Roblox family camera: {preset!r}")
    if distance_scale <= 0:
        raise ValueError("camera distance scale must be positive")
    (x, y, z), lens = CAMERA_FRAMING[preset]
    angle = math.radians(bearing)
    c, s = math.cos(angle), math.sin(angle)
    offset = (x * c - y * s, x * s + y * c, z)
    return tuple(component * distance_scale for component in offset), lens


def impulse_offsets(impulse: dict, frames: int, fps: int):
    """Sample the impact and decay on shot-local frames, clipping at the cut."""
    kind, at = impulse["kind"], impulse["at"]
    if kind not in IMPULSES or type(at) is not int or not 0 <= at < frames:
        raise ValueError(f"invalid camera impulse for a {frames}-frame shot: {impulse!r}")
    if type(fps) is not int or fps not in FPS:
        raise ValueError(f"unsupported Roblox family frame rate: {fps!r}")
    samples = _IMPULSE_SAMPLES[kind]
    step = fps // FPS[0]
    if at > 0:
        yield at - 1, _REST
    for local_f in range(at, min(frames, at + (len(samples) - 1) * step + 1)):
        i, sub = divmod(local_f - at, step)
        if sub:
            value = tuple(a + (b - a) * sub / step for a, b in zip(samples[i], samples[i + 1]))
        else:
            value = samples[i]
        yield local_f, value


def make_camera(scene, shot: dict, target, *, start: int = 0, bearing: float = 0.0,
                distance_scale: float = 1.0, collection=None):
    """Create a locked camera looking at a world-space target for a shot dict.

    Aim at a face, hand or doorway mark as appropriate. Start is the
    zero-based episode start frame used to key the optional camera impulse.
    Assign the returned camera to the scene or bind it with clock.bind_cameras.
    """
    import bpy
    from mathutils import Vector

    offset, lens = camera_framing(shot["camera"], bearing, distance_scale)
    keys = list(impulse_offsets(shot["impulse"], shot["frames"], scene.render.fps)) if "impulse" in shot else []
    name = f'{shot["id"]} {shot["camera"]}'
    data = bpy.data.cameras.new(name)
    data.lens = lens
    data.sensor_fit = "VERTICAL"
    data.sensor_height = 36
    data.clip_start = 0.025
    data.dof.use_dof = False
    camera = bpy.data.objects.new(name, data)
    (scene.collection if collection is None else collection).objects.link(camera)
    target = Vector(target)
    home = target + Vector(offset)
    rotation = (target - home).to_track_quat("-Z", "Y")
    camera.location = home
    camera.rotation_euler = rotation.to_euler()
    for local_f, (right, up, zoom) in keys:
        camera.location = home + rotation @ Vector((right, up, 0))
        data.lens = lens * zoom
        camera.keyframe_insert(data_path="location", frame=bf(start + local_f))
        data.keyframe_insert(data_path="lens", frame=bf(start + local_f))
    camera.location = home
    data.lens = lens
    return camera


def contact_sheet(frames, out: Path | str, *, columns: int = 4, tile_width: int = 270) -> Path:
    """Tile picture-window PNGs in input order using FFmpeg on PATH."""
    frames = [Path(path).expanduser().resolve(strict=True) for path in frames]
    if not frames:
        raise ValueError("a contact sheet needs at least one frame")
    if columns < 1 or tile_width < 2:
        raise ValueError("contact sheet columns and tile width must be positive")
    columns = min(columns, len(frames))
    rows = math.ceil(len(frames) / columns)
    out = Path(out).expanduser().resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".sheet-", dir=out.parent) as tmp:
        manifest = Path(tmp) / "frames.ffconcat"
        files = []
        for path in frames:
            name = str(path)
            if "\n" in name or "\r" in name:
                raise ValueError(f"frame path contains a line break: {name!r}")
            escaped = name.replace("'", "'\\''")
            files.append(f"file '{escaped}'\n")
        manifest.write_text("".join(files), encoding="utf-8")
        staged = Path(tmp) / out.name
        tile = f"scale={tile_width}:-2:flags=lanczos,setsar=1,tile={columns}x{rows}"
        subprocess.run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-f", "concat",
             "-safe", "0", "-i", str(manifest), "-vf", tile, "-frames:v", "1", "-update", "1", str(staged)],
            check=True, timeout=60,
        )
        staged.replace(out)
    return out
