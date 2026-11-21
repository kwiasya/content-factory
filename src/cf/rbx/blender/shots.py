"""Locked shot cameras, camera impulses and contact sheets."""

from __future__ import annotations

import math
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from cf.rbx.cast import HEAD_BONE
from cf.rbx.episode import CAMERAS, FPS, IMPULSES, ROLE_SCALE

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

FACE_LIFT_M = 0.3
BODY_AIM = 0.75
OTS_OFFSET = (0.75, 0.42, 0.08)
POV_OFFSET = (0.34, 0.0, 0.8, 0.9)
DOORWAY_OFFSET = (3.25, 0.38, 1.35, 1.2)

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


def cast_roles(shot: dict) -> dict:
    """Map each cast handle of a shot to its role."""
    return {entry.get("id", entry["role"]): entry["role"] for entry in shot["cast"]}


def _sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def _add(*points):
    return tuple(map(sum, zip(*points)))


def _mul(a, k):
    return tuple(x * k for x in a)


def _flat_unit(v):
    x, y = v[0], v[1]
    length = math.hypot(x, y)
    if length < 1e-6:
        raise ValueError("camera subjects stand on the same spot")
    return x / length, y / length, 0.0


def face_point(head, scale: float = 1.0):
    """Aim point of a face: FACE_LIFT_M above the Head bone head, times the role scale."""
    return _add(head, (0.0, 0.0, FACE_LIFT_M * scale))


def plan_camera(shot: dict, *, target=None, heads=None, facings=None, doors=None, origin=(0.0, 0.0, 0.0),
                bearing: float = 0.0, distance_scale: float = 1.0) -> dict:
    """Resolve a shot's camera to {location, lens} plus either target or rotation (XYZ radians).

    Heads map cast handles to the world Head bone head and
    facings to the root heading in degrees; doors map door objects to world
    points. With a subject the camera frames its head and faces it, scaled by
    ROLE_SCALE. Without one it frames target with bearing and distance_scale.
    A camera_override replaces the preset; its pos is room metres from origin.
    """
    override = shot.get("camera_override")
    if override is not None:
        return {"location": _add(origin, override["pos"]),
                "rotation": tuple(math.radians(a) for a in override["rot"]), "lens": override["lens"]}
    preset = shot["camera"]
    roles = cast_roles(shot)
    subject = shot.get("subject")
    if preset == "ots":
        return _ots(heads[shot["over"]], heads[subject], ROLE_SCALE[roles[shot["over"]]],
                    ROLE_SCALE[roles[subject]])
    if preset == "doorway" and "door" in shot:
        return _doorway(doors[shot["door"]], origin)
    if preset == "pov_hands" and subject is not None:
        return _pov(heads[subject], facings[subject], ROLE_SCALE[roles[subject]])
    if subject is not None:
        head = heads[subject]
        bearing = facings[subject] + 180.0
        distance_scale = ROLE_SCALE[roles[subject]]
        if preset == "face_xcu":
            target = face_point(head, distance_scale)
        else:
            target = (head[0], head[1], origin[2] + (head[2] - origin[2]) * BODY_AIM)
    if target is None:
        raise ValueError(f'{shot["id"]}: a {preset} camera needs a subject or a target')
    offset, lens = camera_framing(preset, bearing, distance_scale)
    return {"location": _add(target, offset), "target": tuple(target), "lens": lens}


def _ots(over, subject, scale, subject_scale):
    over_face, subject_face = face_point(over, scale), face_point(subject, subject_scale)
    ahead = _flat_unit(_sub(subject_face, over_face))
    right = (ahead[1], -ahead[0], 0.0)
    back, side, up = OTS_OFFSET
    location = _add(over_face, _mul(ahead, -back * scale), _mul(right, side * scale), (0.0, 0.0, up * scale))
    return {"location": location, "target": subject_face, "lens": CAMERA_FRAMING["ots"][1]}


def _pov(head, facing, scale):
    angle = math.radians(facing)
    ahead = (-math.sin(angle), math.cos(angle), 0.0)
    forward, eye, reach, drop = POV_OFFSET
    location = _add(face_point(head, scale), _mul(ahead, forward * scale), (0.0, 0.0, eye * scale))
    target = _add(location, _mul(ahead, reach * scale), (0.0, 0.0, -drop * scale))
    return {"location": location, "target": target, "lens": CAMERA_FRAMING["pov_hands"][1]}


def _doorway(door, origin):
    inward = _flat_unit(_sub(origin, door))
    right = (inward[1], -inward[0], 0.0)
    back, side, height, aim = DOORWAY_OFFSET
    location = _add(door, _mul(inward, back), _mul(right, -side))
    location = (location[0], location[1], origin[2] + height)
    return {"location": location, "target": (door[0], door[1], origin[2] + aim),
            "lens": CAMERA_FRAMING["doorway"][1]}


def rig_heads(rigs) -> tuple[dict, dict]:
    """Read world head points and root headings (degrees) of posed rigs at the current frame.

    Rigs map cast handles to armatures whose rest pose faces +Y, as the rig lane imports them.
    """
    heads, facings = {}, {}
    for handle, rig in rigs.items():
        bones = rig.pose.bones
        world = rig.matrix_world
        heads[handle] = tuple(world @ bones[HEAD_BONE].head)
        facings[handle] = math.degrees(world.to_euler("XYZ").z) % 360.0
    return heads, facings


def make_camera(scene, shot: dict, target=None, *, start: int = 0, heads=None, facings=None, doors=None,
                origin=(0.0, 0.0, 0.0), bearing: float = 0.0, distance_scale: float = 1.0, collection=None):
    """Create the locked camera of a shot dict and key its optional impulse.

    Heads and facings come from rig_heads, read with the scene on the shot's
    first frame; doors map door objects to world points, origin is the room
    floor centre in world metres (see plan_camera). Start is the zero-based
    episode start frame. Assign the camera to the scene or bind it with
    clock.bind_cameras.
    """
    import bpy
    from mathutils import Euler, Vector

    plan = plan_camera(shot, target=target, heads=heads, facings=facings, doors=doors, origin=origin,
                       bearing=bearing, distance_scale=distance_scale)
    keys = list(impulse_offsets(shot["impulse"], shot["frames"], scene.render.fps)) if "impulse" in shot else []
    name = f'{shot["id"]} {shot["camera"]}'
    data = bpy.data.cameras.new(name)
    lens = plan["lens"]
    data.lens = lens
    data.sensor_fit = "VERTICAL"
    data.sensor_height = 36
    data.clip_start = 0.025
    data.dof.use_dof = False
    camera = bpy.data.objects.new(name, data)
    (scene.collection if collection is None else collection).objects.link(camera)
    home = Vector(plan["location"])
    if "rotation" in plan:
        rotation = Euler(plan["rotation"], "XYZ").to_quaternion()
    else:
        rotation = (Vector(plan["target"]) - home).to_track_quat("-Z", "Y")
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
