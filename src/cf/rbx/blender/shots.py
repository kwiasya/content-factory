"""Locked shot cameras, camera impulses and contact sheets."""

from __future__ import annotations

import math
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from cf.rbx.cast import HEAD_BONE
from cf.rbx.episode import CAMERAS, FPS, IMPULSES, ROLE_SCALE

from .clock import bf
from .props import HAND_BONES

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
POV_OFFSET = (0.12, 0.0, 0.8, 0.9)
DOORWAY_OFFSET = (3.25, 0.38, 1.35, 1.2)
OTS_CLEARANCE_M = 0.45
OTS_STEP = (0.12, 0.04)
OTS_STEPS = 12
SIGHT_MARGIN_M = 0.15
MIN_KEEP = 0.5
SWING_DEG = (25, -25, 50, -50, 75, -75, 90, -90)
MIN_CAMERA_Z = 0.12
MIN_LENS_MM = 12.0
HEAD_SAMPLE_STEP = 3
LEVEL_LOOK = 0.35
HEAD_GROUPS = (HEAD_BONE, "mixamorig:Neck", "mixamorig:HeadTop_End")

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


def plan_camera(shot: dict, *, target=None, heads=None, facings=None, doors=None, hands=None,
                origin=(0.0, 0.0, 0.0), bearing: float = 0.0, distance_scale: float = 1.0) -> dict:
    """Resolve a shot's camera to {location, lens} plus either target or rotation (XYZ radians).

    Heads map cast handles to the world Head bone head and
    facings to the root heading in degrees; doors map door objects to world
    points; hands, when given, map handles to the point between their hands, whose
    height pov_hands looks down to. With a subject the camera frames its head and faces it, scaled by
    ROLE_SCALE, never lower than MIN_CAMERA_Z above origin. Without one it frames
    target with bearing and distance_scale.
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
        return _pov(heads[subject], facings[subject], ROLE_SCALE[roles[subject]],
                    hands.get(subject) if hands else None)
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
    location = _add(target, offset)
    location = (location[0], location[1], max(location[2], origin[2] + MIN_CAMERA_Z))
    return {"location": location, "target": tuple(target), "lens": lens}


def _gap(point, a, b):
    ab = _sub(b, a)
    t = max(0.0, min(1.0, sum(x * y for x, y in zip(_sub(point, a), ab)) / sum(x * x for x in ab)))
    return math.dist(point, _add(a, _mul(ab, t)))


def _ots(over, subject, scale, subject_scale):
    """Frame the subject past the over shoulder, moving out and up until the sightline clears the over head."""
    over_face, subject_face = face_point(over, scale), face_point(subject, subject_scale)
    ahead = _flat_unit(_sub(subject_face, over_face))
    right = (ahead[1], -ahead[0], 0.0)
    back, side, up = OTS_OFFSET
    for _ in range(OTS_STEPS):
        location = _add(over_face, _mul(ahead, -back * scale), _mul(right, side * scale), (0.0, 0.0, up * scale))
        if _gap(over_face, location, subject_face) >= OTS_CLEARANCE_M * scale:
            break
        side, up = side + OTS_STEP[0], up + OTS_STEP[1]
    return {"location": location, "target": subject_face, "lens": CAMERA_FRAMING["ots"][1]}


def _pov(head, facing, scale, hands=None):
    angle = math.radians(facing)
    ahead = (-math.sin(angle), math.cos(angle), 0.0)
    forward, eye, reach, drop = POV_OFFSET
    face = face_point(head, scale)
    location = _add(face, _mul(ahead, forward * scale), (0.0, 0.0, eye * scale))
    target = _add(location, _mul(ahead, reach * scale), (0.0, 0.0, -drop * scale))
    if hands is not None:
        target = (target[0], target[1], hands[2])
    return {"location": location, "target": target, "anchor": face, "lens": CAMERA_FRAMING["pov_hands"][1]}


def _doorway(door, origin):
    inward = _flat_unit(_sub(origin, door))
    right = (inward[1], -inward[0], 0.0)
    back, side, height, aim = DOORWAY_OFFSET
    location = _add(door, _mul(inward, back), _mul(right, -side))
    location = (location[0], location[1], origin[2] + height)
    return {"location": location, "target": (door[0], door[1], origin[2] + aim),
            "lens": CAMERA_FRAMING["doorway"][1]}


def rig_heads(scene, rigs, start: int, frames: int) -> tuple[dict, dict, dict]:
    """Average world Head bone points, head headings (degrees) and hand midpoints of the rigs over a shot.

    Rigs map cast handles to armatures whose rest pose faces +Y, as the rig lane imports
    them. The heading is where the face looks, from the Head bone, so a clip that turns
    the head away from the body still gets the camera in front of the face. A face that
    mostly looks up or down (lying on the floor) takes the rig's heading instead.
    """
    from mathutils import Vector

    forward = {handle: rig.data.bones[HEAD_BONE].matrix_local.to_3x3().inverted() @ Vector((0.0, 1.0, 0.0))
               for handle, rig in rigs.items()}
    points = {handle: Vector() for handle in rigs}
    grips = {handle: Vector() for handle in rigs}
    looks = {handle: Vector() for handle in rigs}
    sampled = sorted({*range(0, frames, HEAD_SAMPLE_STEP), frames - 1})
    for f in sampled:
        scene.frame_set(bf(start + f))
        for handle, rig in rigs.items():
            bone = rig.pose.bones[HEAD_BONE]
            points[handle] += rig.matrix_world @ bone.head
            grips[handle] += sum((rig.matrix_world @ rig.pose.bones[name].head for name in HAND_BONES.values()),
                                 Vector()) / len(HAND_BONES)
            look = rig.matrix_world.to_3x3() @ bone.matrix.to_3x3() @ forward[handle]
            looks[handle] += Vector((look.x, look.y, 0.0))
    heads = {handle: tuple(point / len(sampled)) for handle, point in points.items()}
    facings = {}
    for handle, look in looks.items():
        if look.length < LEVEL_LOOK * len(sampled):
            look = rigs[handle].matrix_world.to_3x3() @ Vector((0.0, 1.0, 0.0))
        facings[handle] = math.degrees(math.atan2(-look.x, look.y)) % 360.0
    hands = {handle: tuple(point / len(sampled)) for handle, point in grips.items()}
    return heads, facings, hands


def head_meshes(objects) -> list:
    """The meshes of a character that move with its head (head, hair, hats): most weight on HEAD_GROUPS."""
    out = []
    for obj in objects:
        groups = {group.index for group in obj.vertex_groups if group.name in HEAD_GROUPS}
        heavy = 0
        for vertex in obj.data.vertices:
            weights = sorted(vertex.groups, key=lambda g: g.weight, reverse=True)
            heavy += bool(weights) and weights[0].group in groups
        if heavy * 2 > len(obj.data.vertices):
            out.append(obj)
    return out


def _blocked_at(scene, depsgraph, a, b, solid) -> float | None:
    direction = b - a
    left = direction.length
    if left < 1e-6:
        return None
    direction.normalize()
    origin, gone = a.copy(), 0.0
    while left > 1e-4:
        hit, where, _, _, obj, _ = scene.ray_cast(depsgraph, origin, direction, distance=left)
        if not hit:
            return None
        step = (where - origin).length
        if obj.name in solid:
            return gone + step
        origin = where + direction * 1e-3
        gone += step + 1e-3
        left -= step + 1e-3
    return None


def clear_sightline(scene, plan: dict, solid) -> dict:
    """Keep a planned camera out of walls and furniture between it and its target.

    Solid names the room's objects. When the line from the plan's anchor (its target
    unless it names one) to the camera hits one, the camera moves in to SIGHT_MARGIN_M
    before the hit and widens its lens so the subject keeps its size. When that leaves
    less than MIN_KEEP of the distance, it swings round the anchor by the smallest
    angle in SWING_DEG that keeps MIN_KEEP, else to the clearest one.
    """
    import bpy
    from mathutils import Matrix, Vector

    if "target" not in plan:
        return plan
    depsgraph = bpy.context.evaluated_depsgraph_get()
    target, home = Vector(plan.get("anchor", plan["target"])), Vector(plan["location"])
    reach = (home - target).length

    def fit(location):
        hit = _blocked_at(scene, depsgraph, target, location, solid)
        if hit is None:
            return location, 1.0
        kept = max(0.0, hit - SIGHT_MARGIN_M)
        return target + (location - target).normalized() * kept, kept / reach

    location, keep = fit(home)
    if keep < MIN_KEEP:
        best = (keep, location)
        for degrees in SWING_DEG:
            turned, kept = fit(target + Matrix.Rotation(math.radians(degrees), 3, "Z") @ (home - target))
            if kept >= MIN_KEEP:
                best = (kept, turned)
                break
            best = max(best, (kept, turned), key=lambda option: option[0])
        keep, location = best
    return dict(plan, location=tuple(location), lens=max(MIN_LENS_MM, plan["lens"] * keep))


def make_camera(scene, shot: dict, target=None, *, start: int = 0, heads=None, facings=None, doors=None,
                origin=(0.0, 0.0, 0.0), bearing: float = 0.0, distance_scale: float = 1.0, collection=None,
                solid=None, hands=None):
    """Create the locked camera of a shot dict and key its optional impulse.

    Heads and facings come from rig_heads over the shot; doors map door objects
    to world points, origin is the room floor centre in world metres (see
    plan_camera). Solid, when given, names the room objects a subject camera
    (not a doorway) must see past (clear_sightline). Start is the zero-based episode start frame. Assign
    the camera to the scene or bind it with clock.bind_cameras.
    """
    import bpy
    from mathutils import Euler, Vector

    plan = plan_camera(shot, target=target, heads=heads, facings=facings, doors=doors, hands=hands,
                       origin=origin, bearing=bearing, distance_scale=distance_scale)
    if solid is not None and "subject" in shot and shot["camera"] != "doorway":
        plan = clear_sightline(scene, plan, solid)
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
