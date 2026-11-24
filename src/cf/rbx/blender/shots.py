"""Shot cameras, their moves and impulses, and contact sheets."""

from __future__ import annotations

import json
import math
import random
import subprocess
import zlib
from pathlib import Path
from tempfile import TemporaryDirectory

from cf.rbx.cast import HEAD_BONE
from cf.rbx.episode import FPS, IMPULSES, ROLE_SCALE
from cf.rbx.plan import SENSOR_MM
from cf.rbx import zones
from cf.rbx.zones import exit_frames

from . import look
from .clock import bf
from .look import WINDOW_PROP, camera_sensor_shift, face_aim_y, face_zone, frame_window, preset
from .props import HAND_BONES

CAMERA_FRAMING = {
    "wide": ((0.0, -4.0, 0.13), 38),
    "floor": ((-0.2, -2.5, -0.67), 32),
    "face_xcu": ((0.0, -1.35, 0.02), 54),
    "ots": ((0.76, -2.3, 0.22), 44),
    "pov_hands": ((0.0, -0.62, 0.32), 32),
    "doorway": ((0.38, -3.25, 0.12), 42),
    "medium": ((0.5, -2.1, 0.05), 40),
}
FACE_AIMED = ("face_xcu", "medium", "ots")
AIM_MARGIN_PX = 8.0
AIM_PASSES = 8
AIM_ROUNDS = 3
POV_WIDEN = 0.97
ZOOM_IMPULSES = ("punch_in", "snap_zoom", "push")
AIM_FIT_SLACK = 0.002
OVERRIDE_MIN_LENS = 0.8
FACE_OVERRIDE_MIN_LENS = 0.75
RIG_MIN_LENS = 0.6
AIM_TOLERANCE_PX = 0.5
MEDIUM_DROP_M = 0.05
MEDIUM_LIFT_M = 0.2
TWO_SHOT_LENS = 32
TWO_SHOT_MARGIN = 0.7
TWO_SHOT_BODY_M = 0.35
TWO_SHOT_ABOVE_M = 0.45
TWO_SHOT_ZOOM_ABOVE_M = 0.8
TWO_SHOT_BELOW_M = 0.6

FACE_LIFT_M = 0.3
BODY_AIM = 0.75
OTS_OFFSET = (0.75, 0.42, 0.08)
POV_OFFSET = (0.12, 0.0, 0.8, 0.9)
DOORWAY_OFFSET = (3.25, 0.38, 1.35, 1.2)
OTS_CLEARANCE_M = 0.45
OTS_STEP = (0.12, 0.04)
OTS_STEPS = 12
SIGHT_MARGIN_M = 0.15
SIGHT_CONE = 0.2
MIN_KEEP = 0.5
SWING_DEG = (25, -25, 50, -50, 75, -75, 90, -90)
MIN_CAMERA_Z = 0.12
MIN_LENS_MM = 12.0
HEAD_SAMPLE_STEP = 3
LEVEL_LOOK = 0.35
DOWN_PITCH = -0.35
LOWEST_PITCH = -0.75
BODY_TURN_DEG = 90.0
FACE_SWING_DEG = (10, -10, 15, -15)
POV_MARGIN = 0.84
POV_DROP_STEP_M = 0.1
POV_CROUCH_ABOVE_M = 0.5
POV_BACK_STEP_M = 0.1
POV_BACK_MAX_M = 1.0
POV_NEAR_M = 0.15
ARM_STEPS = 20
ARM_EDGE_Y = -0.3
POV_STEEP_DEG = (55.0, 60.0, 65.0, 70.0, 75.0)
WIDE_MARGIN = 0.85
WIDE_MIN_SPAN_M = 2.4
WIDE_STEP_M = 0.05
WIDE_MIN_LENS_RATIO = 0.8
WIDE_AIM_PASSES = 6
WIDE_MAX_LENS_RATIO = 1.5
WIDE_NEAR_M = 0.4
HALF_SENSOR_MM = SENSOR_MM / 2
SHOULDER_BONES = {"right": "mixamorig:RightArm", "left": "mixamorig:LeftArm"}
ARM_GROUP_PARTS = ("Shoulder", "Arm", "Hand")

_REST = (0.0, 0.0, 1.0)
_IMPULSE_SAMPLES = {
    "shake": ((-0.042, 0.028, 1.0), (0.032, -0.019, 1.0), (-0.017, 0.008, 1.0), _REST),
    "snap_zoom": ((0.0, 0.0, 1.24), (0.0, 0.0, 1.18), (0.0, 0.0, 1.08), _REST),
}
PUNCH_ZOOM = 1.35
PUNCH_F = 3
WHIP_DEG = 6.0
WHIP_F = 4
WHIP_OVERSHOOT = 0.2
PUSH_ZOOM = 1.1
DRIFT_ZOOM = 1.05
DRIFT_PAN_SHARE = 0.9
_STILL = (0.0, 0.0, 1.0, 0.0, 0.0)
INSERT_FLOAT_PX = ((9.0, 1.9), (4.0, 0.9))
INSERT_FLOAT_Y_PX = ((7.0, 2.3), (3.0, 1.1))
INSERT_FLOAT_DEG = (0.8, 2.7)
INSERT_PUSH = 1.05
INSERT_CANVAS = (1920, 1080)
INSERT_ROOM_PX = 12.0
INSERT_FIT_SLACK_PX = 0.05
INSERT_PX_PER_M = 1000.0
INSERT_PX_PER_RAD = 1000.0


def camera_sensor(aspect: str) -> tuple[str, float]:
    """The camera sensor fit and size in mm of the aspect's look preset, grown to the whole picture when the
    preset frames a window (look.camera_sensor_shift)."""
    return camera_sensor_shift(aspect)[:2]


def window_aspect(scene) -> float:
    """The width over height of the frame window the scene's look framed (apply_look), else of its picture."""
    window = scene.get(WINDOW_PROP)
    if window is None:
        return scene.render.resolution_x / scene.render.resolution_y
    return window[2] / window[3]


def camera_framing(preset: str, bearing: float = 0.0, distance_scale: float = 1.0):
    """Return the world offset and lens. Bearing rotates about +Z in degrees."""
    if preset not in CAMERA_FRAMING:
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


def jolt_frames(shot: dict, fps: int) -> set[int]:
    """The shot-local frames a shake or whip impulse throws the camera sideways on, clipped at the cut."""
    step = fps // FPS[0]
    impulses = shot.get("impulses") or ([shot["impulse"]] if "impulse" in shot else [])
    found = set()
    for impulse in impulses:
        span = {"shake": len(_IMPULSE_SAMPLES["shake"]) - 1, "whip": WHIP_F * 1.5}.get(impulse["kind"])
        if span is not None:
            found.update(range(impulse["at"], min(shot["frames"], impulse["at"] + int(span * step))))
    return found


def lens_floor(shot: dict) -> float:
    """The least factor head aim may widen a shot's lens to: 1 for a pov_hands the rig planned, FACE_OVERRIDE_MIN_LENS
    for an authored camera_override of a face shot (FACE_AIMED), OVERRIDE_MIN_LENS for any other override, else
    RIG_MIN_LENS for a camera the rig planned."""
    if "camera_override" in shot:
        return FACE_OVERRIDE_MIN_LENS if shot["camera"] in FACE_AIMED else OVERRIDE_MIN_LENS
    return 1.0 if shot["camera"] == "pov_hands" and "subject" in shot else RIG_MIN_LENS


def _ease(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3.0 - 2.0 * t)


def _impulse_value(impulse: dict, f: int, frames: int, fps: int, step: int, short: dict):
    at = impulse["at"]
    u = (f - at) / step
    if f < at:
        return _STILL
    kind = impulse["kind"]
    if kind in _IMPULSE_SAMPLES:
        return (*short.get(f, _REST), 0.0, 0.0)
    if kind == "punch_in":
        k = 1.0 - (1.0 - u / PUNCH_F) ** 2 if u < PUNCH_F else 1.0
        return (0.0, 0.0, 1.0 + (PUNCH_ZOOM - 1.0) * k, 0.0, 0.0)
    if kind == "whip":
        if u < WHIP_F:
            k = math.sin(math.pi * u / WHIP_F)
        elif u < WHIP_F * 1.5:
            k = -WHIP_OVERSHOOT * math.sin(math.pi * (u - WHIP_F) / (WHIP_F / 2))
        else:
            k = 0.0
        return (0.0, 0.0, 1.0, math.radians(WHIP_DEG) * k, 0.0)
    span = max(1, frames - 1 - at)
    return (0.0, 0.0, 1.0 + (PUSH_ZOOM - 1.0) * _ease((f - at) / span), 0.0, 0.0)


def impulse_zoom(shot: dict, fps: int) -> dict:
    """The lens factor the shot's zoom impulses (ZOOM_IMPULSES) alone add on each local frame, ``{local frame:
    factor}``, or ``{}`` for a shot without one; camera moves and the other impulses are left out."""
    impulses = [i for i in shot.get("impulses") or ([shot["impulse"]] if "impulse" in shot else [])
                if i["kind"] in ZOOM_IMPULSES]
    if not impulses:
        return {}
    frames, step = shot["frames"], fps // FPS[0]
    shorts = [dict(impulse_offsets(i, frames, fps)) if i["kind"] in _IMPULSE_SAMPLES else {} for i in impulses]
    zoom = {}
    for f in range(frames):
        factor = 1.0
        for impulse, short in zip(impulses, shorts):
            factor *= _impulse_value(impulse, f, frames, fps, step, short)[2]
        zoom[f] = factor
    return zoom


def unchecked_heads(shot: dict, handles) -> list:
    """The heads the face zones leave out of a shot (framing.json ``skip``): the ``over`` head of an ots shot, the
    foreground shoulder that is meant to be cut."""
    if shot["camera"] == "ots" and shot.get("over") in handles:
        return [shot["over"]]
    return []


def title_only_heads(shot: dict, handles) -> list:
    """The heads the face zones check for the title box alone (framing.json ``title_only``): every head of a
    pov_hands shot, whose camera frames the hands, so a head may sit anywhere but under the title."""
    return list(handles) if shot["camera"] == "pov_hands" else []


def pov_props(shot: dict) -> list:
    """The props a pov_hands shot keeps in the face zone: the ones held in any state, and those carried ``on`` them."""
    props = shot.get("props", ())
    held = {prop["id"] for prop in props if any("held_by" in state for state in prop.get("states", [prop]))}
    return [prop["id"] for prop in props if prop["id"] in held or prop.get("on") in held]


def pov_shift(heads, keep, zone, title, margin: float) -> tuple[float, float] | None:
    """The least canvas move (right, down) that takes every head box out of the title box and keeps every keep box
    (a held prop) inside the zone, each by margin, or None when no move does; boxes are [x0, y0, x1, y1]."""
    big = float(sum(abs(v) for v in (*zone, *title))) * 4
    if keep:
        lo_x, hi_x = zone[0] + margin - min(b[0] for b in keep), zone[2] - margin - max(b[2] for b in keep)
        lo_y, hi_y = zone[1] + margin - min(b[1] for b in keep), zone[3] - margin - max(b[3] for b in keep)
    else:
        lo_x, hi_x, lo_y, hi_y = -big, big, -big, big
    if lo_x > hi_x or lo_y > hi_y:
        return None
    blocked = {(title[0] - b[2] - margin, title[2] - b[0] + margin, title[1] - b[3] - margin, title[3] - b[1] + margin)
               for b in heads}
    xs = sorted({v for v in [0.0, lo_x, hi_x] + [e for r in blocked for e in r[:2]] if lo_x <= v <= hi_x}, key=abs)
    ys = sorted({v for v in [0.0, lo_y, hi_y] + [e for r in blocked for e in r[2:]] if lo_y <= v <= hi_y}, key=abs)
    best = None
    for dx in xs:
        if best is not None and abs(dx) >= math.hypot(*best):
            break
        rows = [r for r in blocked if r[0] < dx < r[1]]
        for dy in ys:
            if best is not None and math.hypot(dx, dy) >= math.hypot(*best):
                break
            if not any(r[2] < dy < r[3] for r in rows):
                best = (float(dx), float(dy))
                break
    return best


def zooms_in(shot: dict) -> bool:
    """Whether a shot's camera closes in on its subject: a punch_in or push impulse, or camera_move push."""
    impulses = shot.get("impulses") or ([shot["impulse"]] if "impulse" in shot else [])
    return shot.get("camera_move") == "push" or any(i.get("kind") in ("punch_in", "push") for i in impulses)


def camera_track(shot: dict, fps: int, *, lens: float, aspect: float) -> dict:
    """The camera's move over a shot: ``{local frame: (right, up, zoom, yaw, pitch)}`` for every frame, or ``{}``
    for a locked camera. Right and up are metres along the camera's axes, zoom multiplies the lens, yaw and pitch
    turn it in radians about its own up and right axes.

    ``camera_move`` push closes in to PUSH_ZOOM over the shot; drift, the default on a wide, closes in to DRIFT_ZOOM
    while it pans DRIFT_PAN_SHARE of the way the zoom leaves before the frame edge would pass its first frame's edge
    (lens and aspect, the picture width over height, give that edge), so it never shows more of the room than
    frame 0. ``impulses`` (or the single ``impulse``) add on top: shake and snap_zoom (impulse_offsets), punch_in
    to PUNCH_ZOOM in PUNCH_F frames at 30 fps, held to the cut, whip WHIP_DEG
    out and back over WHIP_F frames, push to PUSH_ZOOM from its frame to the cut. Impulse zooms multiply,
    offsets and turns add.
    """
    frames = shot["frames"]
    impulses = shot.get("impulses") or ([shot["impulse"]] if "impulse" in shot else [])
    move = shot.get("camera_move", "drift" if shot["camera"] == "wide" else "none")
    if move == "none" and not impulses:
        return {}
    step = fps // FPS[0]
    shorts = [dict(impulse_offsets(i, frames, fps)) if i["kind"] in _IMPULSE_SAMPLES else {} for i in impulses]
    edge = math.atan(HALF_SENSOR_MM / lens * aspect)
    side = 1.0 if zlib.crc32(shot["id"].encode()) % 2 else -1.0
    track = {}
    for f in range(frames):
        t = _ease(f / max(1, frames - 1))
        right, up, zoom, yaw, pitch = _STILL
        if move == "push":
            zoom = 1.0 + (PUSH_ZOOM - 1.0) * t
        elif move == "drift":
            zoom = 1.0 + (DRIFT_ZOOM - 1.0) * t
            yaw = side * DRIFT_PAN_SHARE * (edge - math.atan(math.tan(edge) / zoom))
        for impulse, short in zip(impulses, shorts):
            dr, du, dz, dy, dp = _impulse_value(impulse, f, frames, fps, step, short)
            right, up, zoom, yaw, pitch = right + dr, up + du, zoom * dz, yaw + dy, pitch + dp
        track[f] = (right, up, zoom, yaw, pitch)
    return track


def insert_motion(shot: dict, at: int, frames: int, fps: int, *,
                  phone: tuple[float, float]) -> list[tuple[float, float, float, float]]:
    """How a full-frame insert (a phone held up to the lens) moves on each of its frames, as (right px, down px,
    scale, clockwise degrees) on the 1920x1080 canvas: a hand-held float (INSERT_FLOAT_PX, INSERT_FLOAT_Y_PX,
    INSERT_FLOAT_DEG, amplitudes and periods in seconds, phases seeded by the shot id and ``at``), a push to
    INSERT_PUSH over the insert, and the shot's impulses (camera_track without its drift or push) on top: zoom
    multiplies the scale, metres and radians turn into pixels by INSERT_PX_PER_M and INSERT_PX_PER_RAD. The insert
    turns and scales about the canvas centre, where the phone sits. When that path would take the turned phone
    (``phone``, its body's width and height in canvas pixels) closer than INSERT_ROOM_PX to the canvas edge, the
    whole insert rests smaller by one factor, so a punch_in keeps its full snap and the float keeps moving; the fit
    leaves INSERT_FIT_SLACK_PX more and the scale rounds down, so rounding never eats into the margin."""
    rng = random.Random(zlib.crc32(f"{shot['id']}:{at}".encode()))
    phases = [rng.uniform(0.0, 2.0 * math.pi) for _ in range(5)]
    track = camera_track(dict(shot, camera_move="none"), fps, lens=35.0, aspect=16 / 9)

    def wave(waves, f, phase):
        return sum(a * math.sin(2.0 * math.pi * f / (period * fps) + p)
                   for (a, period), p in zip(waves, phase))

    path, rest = [], 1.0
    room = INSERT_ROOM_PX + INSERT_FIT_SLACK_PX
    half_w, half_h = INSERT_CANVAS[0] / 2 - room, INSERT_CANVAS[1] / 2 - room
    for k in range(frames):
        right, up, zoom, yaw, pitch = track.get(at + k, _STILL)
        dx = wave(INSERT_FLOAT_PX, k, phases[0:2]) + right * INSERT_PX_PER_M - yaw * INSERT_PX_PER_RAD
        dy = wave(INSERT_FLOAT_Y_PX, k, phases[2:4]) - up * INSERT_PX_PER_M + pitch * INSERT_PX_PER_RAD
        scale = (1.0 + (INSERT_PUSH - 1.0) * _ease(k / max(1, frames - 1))) * zoom
        deg = wave((INSERT_FLOAT_DEG,), k, phases[4:5])
        turn = math.radians(abs(deg))
        ex = phone[0] / 2 * math.cos(turn) + phone[1] / 2 * math.sin(turn)
        ey = phone[0] / 2 * math.sin(turn) + phone[1] / 2 * math.cos(turn)
        rest = min(rest, (half_w - abs(dx)) / (scale * ex), (half_h - abs(dy)) / (scale * ey))
        path.append((dx, dy, scale, deg))
    return [(round(dx, 2), round(dy, 2), math.floor(scale * rest * 1e4) / 1e4, round(deg, 3))
            for dx, dy, scale, deg in path]


def cast_roles(shot: dict) -> dict:
    """Map each cast handle of a shot to its role."""
    return {entry.get("id", entry["role"]): entry["role"] for entry in shot["cast"]}


def framed_cast(shot: dict, by_handle: dict) -> dict:
    """The entries of a handle-keyed mapping that a wide or two_shot fits: those of the
    shot's ``frame`` handles when it lists them, else all of them."""
    if "frame" not in shot:
        return by_handle
    return {handle: value for handle, value in by_handle.items() if handle in shot["frame"]}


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


def plan_camera(shot: dict, *, target=None, heads=None, facings=None, doors=None, hands=None, faces=None,
                pitches=None, bodies=None, origin=(0.0, 0.0, 0.0), bearing: float = 0.0,
                distance_scale: float = 1.0, aspect: float = 16 / 9) -> dict:
    """Resolve a shot's camera to {location, lens} plus either target or rotation (XYZ radians).

    Heads map cast handles to the world Head bone head and
    facings to the root heading in degrees; doors map door objects to world
    points; hands, when given, map handles to the point between their hands, whose
    height pov_hands looks down to; faces map handles to the face centre and pitches to
    the sine of the face's look above level, both from rig_heads. With a subject the
    camera frames its head and faces it, scaled by ROLE_SCALE, never lower than
    MIN_CAMERA_Z above origin; face_xcu aims at the face centre from straight in front
    of the body (bodies: the root heading in degrees), so a head turned aside still reads
    frontal, and takes the head's look line when the face pitches below DOWN_PITCH or the
    head looks more than BODY_TURN_DEG away from the body, back over the shoulder;
    it only drops, by how far the look pitches below DOWN_PITCH (down to LOWEST_PITCH),
    so a face looking down hard is still seen from the front; medium aims MEDIUM_DROP_M below
    the head bone, or MEDIUM_LIFT_M above it when the shot zooms_in, so a punch_in keeps the whole head;
    two_shot frames the subject and the partner (_two_shot) with TWO_SHOT_ABOVE_M over the taller head, or
    TWO_SHOT_ZOOM_ABOVE_M when the shot zooms_in, aspect being the picture width over height. Without
    one it frames target with bearing and distance_scale.
    A camera_override replaces the preset; its pos is room metres from origin.
    """
    override = shot.get("camera_override")
    if override is not None:
        return {"location": _add(origin, override["pos"]),
                "rotation": tuple(math.radians(a) for a in override["rot"]), "lens": override["lens"]}
    preset = shot["camera"]
    roles = cast_roles(shot)
    subject = shot.get("subject")
    if preset == "two_shot":
        fitted = framed_cast(shot, {subject: heads[subject], shot["partner"]: heads[shot["partner"]]}
                             if "frame" not in shot else heads)
        return _two_shot(heads[subject], heads[shot["partner"]], facings[subject], facings[shot["partner"]],
                         max(ROLE_SCALE[roles[handle]] for handle in fitted), origin, aspect,
                         TWO_SHOT_ZOOM_ABOVE_M if zooms_in(shot) else TWO_SHOT_ABOVE_M,
                         list(fitted.values()) if "frame" in shot else None)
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
        if (preset == "face_xcu" and bodies and not (pitches and pitches.get(subject, 0.0) < DOWN_PITCH)
                and abs((facings[subject] - bodies[subject] + 180.0) % 360.0 - 180.0) <= BODY_TURN_DEG):
            bearing = bodies[subject] + 180.0
        distance_scale = ROLE_SCALE[roles[subject]]
        if preset == "face_xcu":
            target = faces[subject] if faces else face_point(head, distance_scale)
        elif preset == "medium":
            lift = MEDIUM_LIFT_M if zooms_in(shot) else -MEDIUM_DROP_M
            target = (head[0], head[1], head[2] + lift * distance_scale)
        else:
            target = (head[0], head[1], origin[2] + (head[2] - origin[2]) * BODY_AIM)
    if target is None:
        raise ValueError(f'{shot["id"]}: a {preset} camera needs a subject or a target')
    offset, lens = camera_framing(preset, bearing, distance_scale)
    if preset == "face_xcu" and pitches and pitches.get(subject, 0.0) < DOWN_PITCH:
        below = math.asin(max(LOWEST_PITCH, pitches[subject])) - math.asin(DOWN_PITCH)
        offset = (offset[0], offset[1], offset[2] + math.hypot(offset[0], offset[1]) * math.tan(below))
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


def _two_shot(a, b, facing_a, facing_b, scale, origin, aspect, above, framed=None):
    """Look at the pair across the line between their heads, from the side they face (from the room centre
    when they face each other or away), far enough back that both heads with TWO_SHOT_BODY_M either side,
    ``above`` metres over the taller and TWO_SHOT_BELOW_M below the lower one fill TWO_SHOT_MARGIN of the
    frame. Framed heads, when given, take the pair's place in that fit; the camera still looks across the
    line between the pair."""
    line = _flat_unit(_sub(b, a))
    across = (-line[1], line[0], 0.0)
    looks = [(-math.sin(math.radians(h)), math.cos(math.radians(h))) for h in (facing_a, facing_b)]
    facing = sum(l[0] * across[0] + l[1] * across[1] for l in looks)
    if framed is None:
        centre, half_span, fitted = _mul(_add(a, b), 0.5), math.dist(a[:2], b[:2]) / 2, (a, b)
    else:
        along = [sum(x * y for x, y in zip(_sub(head, a)[:2], line[:2])) for head in framed]
        side = sum(sum(x * y for x, y in zip(_sub(head, a)[:2], across[:2])) for head in framed) / len(framed)
        centre = _add(a, _mul(line, (min(along) + max(along)) / 2), _mul(across, side))
        half_span, fitted = (max(along) - min(along)) / 2, framed
    toward = facing if abs(facing) > 0.2 else sum(x * y for x, y in zip(_sub(origin, centre)[:2], across[:2]))
    if toward < 0:
        across = _mul(across, -1.0)
    top = max(head[2] for head in fitted) + above * scale
    low = min(head[2] for head in fitted) - TWO_SHOT_BELOW_M * scale
    target = (centre[0], centre[1], (top + low) / 2)
    tan_h = HALF_SENSOR_MM / TWO_SHOT_LENS * TWO_SHOT_MARGIN
    half_w = half_span + TWO_SHOT_BODY_M * scale
    distance = max(half_w / (tan_h * aspect), (top - low) / 2 / tan_h)
    return {"location": _add(target, _mul(across, distance)), "target": target, "lens": TWO_SHOT_LENS}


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


def _view_axes(location, target):
    ahead = _sub(target, location)
    ahead = _mul(ahead, 1.0 / math.sqrt(sum(a * a for a in ahead)))
    side = _flat_unit((ahead[1], -ahead[0], 0.0))
    up = (side[1] * ahead[2] - side[2] * ahead[1], side[2] * ahead[0] - side[0] * ahead[2],
          side[0] * ahead[1] - side[1] * ahead[0])
    return ahead, side, up


def wide_spread(plan: dict, points, aspect: float):
    """The bounds of the points in front of a plan's camera in its picture as (left, right,
    bottom, top), where the frame edges are -1 and 1; points behind the camera (_behind), such
    as the cast walking out past it, are left out, and with none in front the bounds are
    infinite."""
    ahead, side, up = _view_axes(plan["location"], plan["target"])
    tan_h = HALF_SENSOR_MM / plan["lens"]
    tan_w = tan_h * aspect
    xs, ys = [], []
    for point in points:
        rel = _sub(point, plan["location"])
        depth = sum(a * b for a, b in zip(rel, ahead))
        if depth <= 1e-6:
            continue
        xs.append(sum(a * b for a, b in zip(rel, side)) / depth / tan_w)
        ys.append(sum(a * b for a, b in zip(rel, up)) / depth / tan_h)
    if not xs:
        return (-math.inf, math.inf, -math.inf, math.inf)
    return min(xs), max(xs), min(ys), max(ys)


def _behind(plan, points) -> int:
    ahead, _, _ = _view_axes(plan["location"], plan["target"])
    return sum(1 for point in points if sum(a * b for a, b in zip(_sub(point, plan["location"]), ahead)) <= 1e-6)


def _overflow(plan, points, aspect):
    return max(abs(v) for v in wide_spread(plan, points, aspect))


def aim_at_spread(plan: dict, points, aspect: float) -> dict:
    """Turn a plan, in place, so the centre of the points' bounds in its picture sits in
    the middle of the frame; the target keeps its distance from the camera."""
    for _ in range(WIDE_AIM_PASSES):
        left, right, bottom, top = wide_spread(plan, points, aspect)
        if not math.isfinite(left):
            return plan
        ahead, side, up = _view_axes(plan["location"], plan["target"])
        tan_h = HALF_SENSOR_MM / plan["lens"]
        x, y = (left + right) / 2 * tan_h * aspect, (bottom + top) / 2 * tan_h
        turned = _add(ahead, _mul(side, x), _mul(up, y))
        reach = math.dist(plan["location"], plan["target"]) / math.sqrt(sum(a * a for a in turned))
        plan = dict(plan, target=_add(plan["location"], _mul(turned, reach)))
    return plan


def fit_lens(plan: dict, points, aspect: float, lowest: float, highest: float) -> dict:
    """A plan aimed at the points (aim_at_spread) with the lens, between lowest and
    highest, that brings the outermost point to WIDE_MARGIN of the frame."""
    aimed = aim_at_spread(plan, points, aspect)
    overflow = _overflow(aimed, points, aspect)
    if not math.isfinite(overflow):
        return aimed
    return dict(aimed, lens=min(highest, max(lowest, aimed["lens"] * WIDE_MARGIN / max(overflow, 1e-6))))


def best_wide(candidates, points, aspect, blocked=lambda plan: False) -> dict:
    """The candidate plan that keeps every point inside WIDE_MARGIN of the frame, else
    inside the frame, with the cast biggest (lens over distance to the points' centre),
    a plan that blocked says cannot see the whole cast, or that stands nearer than
    WIDE_NEAR_M to a point, ranking after one that can, and among those the one with
    fewer points behind it first; when none keeps the points in, the one that crops least."""
    centre = tuple((min(p[i] for p in points) + max(p[i] for p in points)) / 2 for i in range(3))

    def rank(plan):
        overflow = _overflow(plan, points, aspect)
        size = plan["lens"] / max(1e-6, math.dist(plan["location"], centre))
        ahead, _, _ = _view_axes(plan["location"], plan["target"])
        nearest = min(sum(a * b for a, b in zip(_sub(point, plan["location"]), ahead)) for point in points)
        hidden = 1 if nearest < WIDE_NEAR_M or blocked(plan) else 0
        behind = _behind(plan, points)
        if overflow <= WIDE_MARGIN + 1e-6:
            return (hidden, behind, 0, -size)
        if overflow <= 1.0:
            return (hidden, behind, 1, -size)
        return (hidden, behind, 2, overflow)

    return min(candidates, key=rank)


def wide_framing(room: dict, points, aspect: float) -> dict:
    """Frame a wide shot on its cast from the room's wide camera: ``{location, target, lens}``.

    Room is the manifest wide camera ({location, target, lens} on a vertical SENSOR_MM
    sensor), points are the cast's mesh corners over the shot (cast_points) and aspect
    is the picture width over height. With no points the room camera stays. Otherwise
    the camera keeps the room camera's direction and lens, stands on the line through
    the centre of the points' bounding box and, from the distance where the frame
    spans WIDE_MIN_SPAN_M across, backs off in WIDE_STEP_M steps, aimed so the points'
    bounds sit in the middle of the picture (aim_at_spread), until every point is
    inside WIDE_MARGIN of the frame. It never rises above the room camera, and that
    cap wins over the span. When the cast does not fit under the cap, best_wide picks
    among wide_candidates.
    """
    points = [tuple(p) for p in points]
    if not points:
        return room
    location, lens = room["location"], room["lens"]
    ahead, _, _ = _view_axes(location, room["target"])
    centre = tuple((min(p[i] for p in points) + max(p[i] for p in points)) / 2 for i in range(3))
    tan_w = HALF_SENSOR_MM / lens * aspect
    farthest = (location[2] - centre[2]) / -ahead[2] if ahead[2] < 0 else math.dist(location, centre)
    distance = min(WIDE_MIN_SPAN_M / (2 * tan_w), farthest)
    while True:
        plan = aim_at_spread({"location": _add(centre, _mul(ahead, -distance)), "target": centre, "lens": lens},
                             points, aspect)
        if _overflow(plan, points, aspect) <= WIDE_MARGIN and not _behind(plan, points):
            return plan
        if distance >= farthest:
            break
        distance = min(farthest, distance + WIDE_STEP_M)
    return best_wide(wide_candidates(room, plan, points, aspect), points, aspect)


def wide_candidates(room: dict, placed: dict, points, aspect: float) -> list:
    """Fallback wides, each aimed at the points with its lens fitted to WIDE_MARGIN
    (fit_lens) up to WIDE_MAX_LENS_RATIO of the room lens: placed, down to
    WIDE_MIN_LENS_RATIO of the room lens (or its own lens when that is lower); the room
    camera down to MIN_LENS_MM."""
    floor, ceiling = room["lens"] * WIDE_MIN_LENS_RATIO, room["lens"] * WIDE_MAX_LENS_RATIO
    return [fit_lens(placed, points, aspect, min(floor, placed["lens"]), ceiling),
            fit_lens(dict(room), points, aspect, MIN_LENS_MM, ceiling)]


def frame_wide(scene, room: dict, points, aspect: float, solid, name: str = "", sights=()) -> dict:
    """The wide camera for a shot. Points are the cast's mesh corners (cast_points),
    sights (scene frame, point) pairs, the cast's faces (rig_heads), that the camera
    must see past solid as the room stands at that frame. wide_framing,
    kept clear of the room by clear_sightline without swings, joins wide_candidates
    and best_wide picks one, ranking a camera that cannot see every sight after those
    that can. A cast that still crops, or that no camera sees whole, prints a WARN
    line. The scene is left at the frame it was on. No points: the room camera.
    """
    points = [tuple(p) for p in points]
    if not points:
        return room
    import bpy
    from mathutils import Vector

    cleared = clear_sightline(scene, wide_framing(room, points, aspect), solid, swings=())

    frames = {}
    for frame, sight in sights:
        frames.setdefault(frame, []).append(Vector(sight))
    seen = {}

    def blocked(plan):
        key = tuple(plan["location"])
        if key not in seen:
            seen[key] = False
            for frame, faces in sorted(frames.items()):
                scene.frame_set(frame)
                depsgraph = bpy.context.evaluated_depsgraph_get()
                if any(_blocked_at(scene, depsgraph, face, Vector(key), solid) is not None for face in faces):
                    seen[key] = True
                    break
        return seen[key]

    current = scene.frame_current
    plan = best_wide(wide_candidates(room, cleared, points, aspect), points, aspect, blocked)
    overflow = _overflow(plan, points, aspect)
    behind = _behind(plan, points)
    if overflow > 1.0 or behind or blocked(plan):
        print(f"WARN frame_wide {name}: the cast reaches {overflow:.2f} of the half frame"
              + (f", {behind} of its points stand behind the camera" if behind else "")
              + (" and the room hides a face from the camera" if blocked(plan) else ""))
    scene.frame_set(current)
    return plan


DOOR_HEIGHT_M = 2.1


def exit_points(shot: dict, room: dict) -> list:
    """Points a wide keeps in frame for each cast member it fits (framed_cast) whose path ends on a door's mark
    of the room.

    A door with an ``aperture`` (centre, width, height, normal) gives the corners of its
    opening; without one, the mark and the door leaf's pivot, each from the floor to
    DOOR_HEIGHT_M.
    """
    doors = {door["marks"][shot["room"]]: door for door in room.get("doors", {}).values()
             if shot["room"] in door.get("marks", {})}
    points = []
    for entry in framed_cast(shot, {entry.get("id", entry["role"]): entry for entry in shot["cast"]}).values():
        mark = (entry.get("path") or [{}])[-1].get("mark")
        aperture = doors.get(mark, {}).get("aperture")
        if aperture is not None:
            cx, cy, cz = aperture["centre"]
            nx, ny = aperture["normal"][:2]
            length = math.hypot(nx, ny)
            ax, ay = -ny / length * aperture["width"] / 2, nx / length * aperture["width"] / 2
            points += [(cx + side * ax, cy + side * ay, cz + up * aperture["height"] / 2)
                       for side in (-1, 1) for up in (-1, 1)]
            continue
        leaf = room.get("objects", {}).get(mark, {})
        if mark in doors or leaf.get("door"):
            bases = [tuple(room["floor_marks"][mark]["location"][:2])]
            bases += [tuple(part["pivot"][:2]) for part in leaf.get("parts", ())]
            points += [(x, y, z) for x, y in bases for z in (0.0, DOOR_HEIGHT_M)]
    return points


def cast_points(scene, rigs, start: int, frames: int, props=()) -> list:
    """World corners of the evaluated bounding boxes of every rendered mesh under the
    rigs and the props over a shot, sampled every HEAD_SAMPLE_STEP frames."""
    import bpy
    from mathutils import Vector

    points = []
    for f in sorted({*range(0, frames, HEAD_SAMPLE_STEP), frames - 1}):
        scene.frame_set(bf(start + f))
        depsgraph = bpy.context.evaluated_depsgraph_get()
        for owner in (*rigs.values(), *props):
            for child in owner.children_recursive:
                if child.type != "MESH" or child.hide_render:
                    continue
                evaluated = child.evaluated_get(depsgraph)
                points += [tuple(evaluated.matrix_world @ Vector(corner)) for corner in evaluated.bound_box]
    return points


def _doorway(door, origin):
    inward = _flat_unit(_sub(origin, door))
    right = (inward[1], -inward[0], 0.0)
    back, side, height, aim = DOORWAY_OFFSET
    location = _add(door, _mul(inward, back), _mul(right, -side))
    location = (location[0], location[1], origin[2] + height)
    return {"location": location, "target": (door[0], door[1], origin[2] + aim),
            "lens": CAMERA_FRAMING["doorway"][1]}


def rig_heads(scene, rigs, start: int, frames: int) -> dict:
    """Sample the rigs over a shot: ``{heads, facings, bodies, hands, faces, pitches}``, each by
    handle, and ``sights``, every sampled face as (scene frame, point).

    Heads are the mean world Head bone head; facings the heading (degrees) the face looks
    along, from the Head bone, so a clip that turns the head away from the body still
    gets the camera in front of the face (a face that mostly looks up or down, lying on
    the floor, takes the rig's heading instead); bodies the cast root's heading (the rig's parent) on
    the shot's last sampled frame; hands the mean point between the hands;
    faces the mean face centre, FACE_LIFT_M up the tilted head; pitches the mean sine of
    the look above level. Rigs map cast handles to armatures whose rest pose faces +Y.
    """
    from mathutils import Vector

    forward = {handle: rig.data.bones[HEAD_BONE].matrix_local.to_3x3().inverted() @ Vector((0.0, 1.0, 0.0))
               for handle, rig in rigs.items()}
    sums = {key: {handle: Vector() for handle in rigs} for key in ("heads", "hands", "faces", "looks")}
    pitch = {handle: 0.0 for handle in rigs}
    sights = []
    sampled = sorted({*range(0, frames, HEAD_SAMPLE_STEP), frames - 1})
    for f in sampled:
        scene.frame_set(bf(start + f))
        for handle, rig in rigs.items():
            bone = rig.pose.bones[HEAD_BONE]
            turn = rig.matrix_world.to_3x3() @ bone.matrix.to_3x3()
            head = rig.matrix_world @ bone.head
            sums["heads"][handle] += head
            face = head + (turn @ Vector((0.0, 1.0, 0.0))).normalized() * FACE_LIFT_M * rig.matrix_world.to_scale().z
            sums["faces"][handle] += face
            sights.append((bf(start + f), tuple(face)))
            sums["hands"][handle] += sum((rig.matrix_world @ rig.pose.bones[name].head for name in HAND_BONES.values()),
                                         Vector()) / len(HAND_BONES)
            look = (turn @ forward[handle]).normalized()
            sums["looks"][handle] += Vector((look.x, look.y, 0.0))
            pitch[handle] += look.z
    bodies = {handle: math.degrees(math.atan2(-axis.x, axis.y)) % 360.0
              for handle, axis in ((h, (r.parent or r).matrix_world.to_3x3() @ Vector((0.0, 1.0, 0.0)))
                                   for h, r in rigs.items())}
    facings = {}
    for handle, look in sums["looks"].items():
        if look.length < LEVEL_LOOK * len(sampled):
            look = rigs[handle].matrix_world.to_3x3() @ Vector((0.0, 1.0, 0.0))
        facings[handle] = math.degrees(math.atan2(-look.x, look.y)) % 360.0
    mean = {key: {handle: tuple(v / len(sampled)) for handle, v in sums[key].items()}
            for key in ("heads", "hands", "faces")}
    return {**mean, "facings": facings, "bodies": bodies, "pitches": {handle: p / len(sampled) for handle, p in pitch.items()},
            "sights": sights}


def body_meshes(objects) -> list:
    """The meshes of a character other than its arms (most weight off shoulder, arm and hand bones)."""
    objects = list(objects)
    arms = _weighted(objects, lambda name: any(part in name for part in ARM_GROUP_PARTS))
    return [obj for obj in objects if obj not in arms]


def _weighted(objects, wanted) -> list:
    out = []
    for obj in objects:
        groups = {group.index for group in obj.vertex_groups if wanted(group.name)}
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


def clear_sightline(scene, plan: dict, solid, swings=SWING_DEG) -> dict:
    """Keep a planned camera out of walls and furniture between it and its target.

    Solid names the room's objects. When the line from the plan's anchor (its target
    unless it names one) to the camera, or to one of four points SIGHT_CONE of the
    distance around the camera (the edge of the view near the lens), hits one, the camera moves in to SIGHT_MARGIN_M
    before the hit and widens its lens so the subject keeps its size. When that leaves
    less than MIN_KEEP of the distance, it swings round the anchor by the smallest
    angle in swings that keeps MIN_KEEP, else to the clearest one.
    """
    import bpy
    from mathutils import Matrix, Vector

    if "target" not in plan:
        return plan
    depsgraph = bpy.context.evaluated_depsgraph_get()
    target, home = Vector(plan.get("anchor", plan["target"])), Vector(plan["location"])
    reach = (home - target).length

    def fit(location):
        line = (location - target).normalized()
        side = line.cross(Vector((0.0, 0.0, 1.0)))
        side = side.normalized() if side.length > 1e-6 else Vector((1.0, 0.0, 0.0))
        up = side.cross(line)
        spread = SIGHT_CONE * reach
        ends = [location] + [location + v * spread for v in (side, -side, up, -up)]
        hits = [hit for hit in (_blocked_at(scene, depsgraph, target, end, solid) for end in ends) if hit is not None]
        if not hits:
            return location, 1.0
        hit = min(hits)
        kept = max(0.0, hit - SIGHT_MARGIN_M)
        return target + (location - target).normalized() * kept, kept / reach

    location, keep = fit(home)
    if keep < MIN_KEEP:
        best = (keep, location)
        for degrees in swings:
            turned, kept = fit(target + Matrix.Rotation(math.radians(degrees), 3, "Z") @ (home - target))
            if kept >= MIN_KEEP:
                best = (kept, turned)
                break
            best = max(best, (kept, turned), key=lambda option: option[0])
        keep, location = best
    return dict(plan, location=tuple(location), lens=max(MIN_LENS_MM, plan["lens"] * keep))


def _bounds_centre(obj):
    from mathutils import Vector

    corners = [child.matrix_world @ Vector(corner) for child in obj.children_recursive if child.type == "MESH"
               for corner in child.bound_box]
    return sum(corners, Vector()) / len(corners) if corners else obj.matrix_world.translation.copy()


def _fit(scene, location, points):
    """The look at the points' mean from location and the lens that keeps them inside
    POV_MARGIN of the frame, or None when one of them is behind the camera."""
    from mathutils import Vector

    target = sum(points, Vector()) / len(points)
    turn = (target - location).to_track_quat("-Z", "Y")
    back = turn.inverted()
    half_h = HALF_SENSOR_MM
    half_w = half_h * window_aspect(scene)
    spread_x = spread_y = 1e-6
    for point in points:
        seen = back @ (point - location)
        if seen.z > -POV_NEAR_M:
            return None
        spread_x = max(spread_x, abs(seen.x / seen.z))
        spread_y = max(spread_y, abs(seen.y / seen.z))
    return turn, min(POV_MARGIN * half_w / spread_x, POV_MARGIN * half_h / spread_y)


def pov_framing(scene, plan: dict, rig, props, start: int, frames: int, solid, name: str = "") -> dict:
    """Frame a pov_hands shot on what the hands do: ``{location, rotation, lens}``.

    The camera starts at the planned eye. Over the shot it samples both hands, the arms
    (hand to shoulder, ARM_STEPS points) and the visible props (their bounding-box
    centre). Places step back from the samples by POV_BACK_STEP_M up to
    POV_BACK_MAX_M and, crouching, drop by POV_DROP_STEP_M down to POV_CROUCH_ABOVE_M
    above the lowest prop (the hands without props). A place must fit every sample
    inside POV_MARGIN of the frame at a lens no wider than MIN_LENS_MM. The first place,
    least crouched and least stepped back, that meets the strictest rule left wins:

    1. standing at eye height, the look dips at most POV_STEEP_DEG[0] below level,
       both arms come in from the bottom, as in first person (followed from the hand
       to the shoulder, each ends where it leaves the frame or passes the lens, or at
       the shoulder, lower than its hand and lower than ARM_EDGE_Y of the half height)
       and room objects hide at most half the prop samples;
    2. the same, crouched;
    3. the same with the dip allowed up to each further POV_STEEP_DEG in turn;
    4. the arms may come in from elsewhere;
    5. the place that shows the most prop samples.

    Below rule 1 it prints a ``WARN pov_framing <name>:`` line naming what it relaxed.
    It aims at the samples' mean with the longest lens that keeps them in.
    """
    import bpy
    from mathutils import Vector

    sampled = sorted({*range(0, frames, HEAD_SAMPLE_STEP), frames - 1})
    hands, stuff, arms = [], [], []
    for f in sampled:
        scene.frame_set(bf(start + f))
        grip = {side: rig.matrix_world @ rig.pose.bones[bone].head for side, bone in HAND_BONES.items()}
        hands += grip.values()
        arms += [(grip[side], rig.matrix_world @ rig.pose.bones[bone].head) for side, bone in SHOULDER_BONES.items()]
        stuff += [(f, _bounds_centre(obj)) for obj in props if not obj.hide_render]

    def shown(location):
        if not stuff:
            return 1.0
        seen = 0
        for f in sorted({f for f, _ in stuff}):
            scene.frame_set(bf(start + f))
            depsgraph = bpy.context.evaluated_depsgraph_get()
            seen += sum(_blocked_at(scene, depsgraph, location, point, solid) is None for g, point in stuff if g == f)
        return seen / len(stuff)

    def from_below(location, turn, lens):
        back = turn.inverted()
        tan_h = HALF_SENSOR_MM / lens
        tan_w = tan_h * window_aspect(scene)
        for hand, shoulder in arms:
            path = []
            for i in range(ARM_STEPS + 1):
                seen = back @ (hand.lerp(shoulder, i / ARM_STEPS) - location)
                if seen.z > -POV_NEAR_M:
                    break
                path.append((seen.x / -seen.z / tan_w, seen.y / -seen.z / tan_h))
                if abs(path[-1][0]) > 1.0 or abs(path[-1][1]) > 1.0:
                    break
            if not path or path[-1][1] >= min(ARM_EDGE_Y, path[0][1]):
                return False
        return True

    eye = Vector(plan["location"])
    points = hands + [point for _, point in stuff]
    centre = sum(points, Vector()) / len(points)
    away = Vector((eye.x - centre.x, eye.y - centre.y, 0.0))
    away = away.normalized() if away.length > 1e-6 else Vector((0.0, -1.0, 0.0))
    floor = min(point.z for point in ([point for _, point in stuff] or hands)) + POV_CROUCH_ABOVE_M
    drops = max(0, math.floor((eye.z - floor) / POV_DROP_STEP_M + 1e-9))
    places = []
    for drop in range(drops + 1):
        for step in range(round(POV_BACK_MAX_M / POV_BACK_STEP_M) + 1):
            location = eye + away * (step * POV_BACK_STEP_M) - Vector((0.0, 0.0, drop * POV_DROP_STEP_M))
            fit = _fit(scene, location, points)
            if fit is None or fit[1] < MIN_LENS_MM:
                continue
            look = centre - location
            lens = max(MIN_LENS_MM, min(plan["lens"], fit[1]))
            places.append({"location": location, "fit": fit, "crouch": drop > 0,
                           "below": from_below(location, fit[0], lens),
                           "down": math.degrees(math.atan2(-look.z, math.hypot(look.x, look.y)))})
    shares = {}

    def share(place):
        key = tuple(place["location"])
        if key not in shares:
            shares[key] = shown(place["location"])
        return shares[key]

    rules = [([], lambda p: not p["crouch"] and p["down"] <= POV_STEEP_DEG[0] and p["below"] and share(p) >= 0.5),
             (["crouched"], lambda p: p["down"] <= POV_STEEP_DEG[0] and p["below"] and share(p) >= 0.5)]
    rules += [(["crouched", f"look down to {limit:g} deg"],
               lambda p, limit=limit: p["down"] <= limit and p["below"] and share(p) >= 0.5)
              for limit in POV_STEEP_DEG[1:]]
    rules.append((["crouched", f"look down to {POV_STEEP_DEG[-1]:g} deg", "arms not from the bottom"],
                  lambda p: p["down"] <= POV_STEEP_DEG[-1] and share(p) >= 0.5))
    chosen, relaxed = None, []
    for relaxed, rule in rules:
        chosen = next((place for place in places if rule(place)), None)
        if chosen is not None:
            break
    if chosen is None and places:
        chosen = max(places, key=lambda p: (share(p), p["below"], -p["down"]))
        relaxed = ["everything: the room hides the props most of the shot"]
    if chosen is None:
        relaxed = ["everything: nothing fits the frame, plain eye"]
        chosen = {"location": eye, "crouch": False, "below": False, "down": 90.0,
                  "fit": ((centre - eye).to_track_quat("-Z", "Y"), MIN_LENS_MM)}
    if relaxed:
        relaxed = [item for item in relaxed if item != "crouched" or chosen["crouch"]]
        print(f"WARN pov_framing {name}: relaxed {', '.join(relaxed)}; look down {chosen['down']:.0f} deg, "
              f"props show {share(chosen):.0%}, arms from the bottom: {chosen['below']}", flush=True)
    location, (turn, lens) = chosen["location"], chosen["fit"]
    lens = max(MIN_LENS_MM, min(plan["lens"], lens))
    return {"location": tuple(location), "rotation": tuple(turn.to_euler()), "lens": lens}


def make_camera(scene, shot: dict, target=None, *, start: int = 0, heads=None, facings=None, doors=None,
                origin=(0.0, 0.0, 0.0), bearing: float = 0.0, distance_scale: float = 1.0, collection=None,
                solid=None, hands=None, faces=None, pitches=None, bodies=None, aspect: str = "vertical"):
    """Create the camera of a shot dict and key its move and impulses (camera_track) on every frame of the shot.

    Heads and facings come from rig_heads over the shot; doors map door objects
    to world points, origin is the room floor centre in world metres (see
    plan_camera). Solid, when given, names the room objects a subject camera
    (not a doorway) must see past (clear_sightline). Start is the zero-based episode start frame. Assign
    the camera to the scene or bind it with clock.bind_cameras.
    """
    import bpy
    from mathutils import Euler, Quaternion, Vector

    _, _, width, height = frame_window(aspect)
    plan = plan_camera(shot, target=target, heads=heads, facings=facings, doors=doors, hands=hands, faces=faces,
                       pitches=pitches, bodies=bodies, origin=origin, bearing=bearing, distance_scale=distance_scale,
                       aspect=width / height)
    if solid is not None and "subject" in shot and shot["camera"] != "doorway":
        plan = clear_sightline(scene, plan, solid, FACE_SWING_DEG if shot["camera"] == "face_xcu" else SWING_DEG)
    keys = camera_track(shot, scene.render.fps, lens=plan["lens"], aspect=width / height)
    name = f'{shot["id"]} {shot["camera"]}'
    data = bpy.data.cameras.new(name)
    lens = plan["lens"]
    data.lens = lens
    data.sensor_fit, sensor, data.shift_x, data.shift_y = camera_sensor_shift(aspect)
    if data.sensor_fit == "HORIZONTAL":
        data.sensor_width = sensor
    else:
        data.sensor_height = sensor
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
    for local_f, (right, up, zoom, yaw, pitch) in keys.items():
        turned = rotation @ Quaternion((0.0, 1.0, 0.0), yaw) @ Quaternion((1.0, 0.0, 0.0), pitch)
        camera.location = home + rotation @ Vector((right, up, 0))
        camera.rotation_euler = turned.to_euler("XYZ", camera.rotation_euler)
        data.lens = lens * zoom
        for owner, path in ((camera, "location"), (camera, "rotation_euler"), (data, "lens")):
            owner.keyframe_insert(data_path=path, frame=bf(start + local_f))
    camera.location = home
    camera.rotation_euler = rotation.to_euler()
    data.lens = lens
    return camera


def head_boxes(scene, camera, heads: dict, start: int, frames: int) -> dict:
    """Each head's box in render pixels on every frame of a shot (head_boxes_cut without the cut frames)."""
    return head_boxes_cut(scene, camera, heads, start, frames)[0]


def head_boxes_cut(scene, camera, heads: dict, start: int, frames: int, *, clip: bool = True) -> tuple[dict, dict]:
    """Each head's box in render pixels on every frame of a shot, after the camera's moves and impulses:
    ``{handle: [[x0, y0, x1, y1] or None, …]}`` by local frame, y down from the top, and the local frames on
    which each head is cut at the render's edge (``{handle: [frame, …]}``). Heads map handles to a head mesh
    object name or a tuple of them (cast.head_parts), boxed together. Only vertices past the camera's clip start
    count, and the box is clipped to the render (with clip false it keeps its full extent past the edges); a head
    behind the camera, hidden from it or wholly out of the render is None, and a head with vertices behind the clip
    start or a box past an edge is cut. The scene is left at the shot's first frame."""
    import bpy
    from bpy_extras.object_utils import world_to_camera_view

    width = scene.render.resolution_x * scene.render.resolution_percentage / 100
    height = scene.render.resolution_y * scene.render.resolution_percentage / 100
    near = camera.data.clip_start
    boxes = {handle: [] for handle in heads}
    cut = {handle: [] for handle in heads}
    for f in range(frames):
        scene.frame_set(bf(start + f))
        depsgraph = bpy.context.evaluated_depsgraph_get()
        for handle, names in heads.items():
            seen = []
            for name in (names,) if isinstance(names, str) else names:
                obj = bpy.data.objects[name]
                if obj.hide_render or not obj.visible_camera:
                    continue
                evaluated = obj.evaluated_get(depsgraph)
                mesh = evaluated.to_mesh()
                seen += [world_to_camera_view(scene, camera, evaluated.matrix_world @ v.co) for v in mesh.vertices]
                evaluated.to_mesh_clear()
            front = [p for p in seen if p.z > near]
            if not front:
                boxes[handle].append(None)
                continue
            xs, ys = [p.x * width for p in front], [(1 - p.y) * height for p in front]
            x0, y0, x1, y1 = max(min(xs), 0.0), max(min(ys), 0.0), min(max(xs), width), min(max(ys), height)
            if x0 >= x1 or y0 >= y1:
                boxes[handle].append(None)
                continue
            whole = (min(xs), min(ys), max(xs), max(ys))
            boxes[handle].append([round(v, 1) for v in ((x0, y0, x1, y1) if clip else whole)])
            if len(front) < len(seen) or (x0, y0, x1, y1) != whole:
                cut[handle].append(f)
    scene.frame_set(bf(start))
    return boxes, cut


def _place(lo: float, hi: float, low: float, high: float, aim: float | None) -> float:
    """How far to move a span [lo, hi] so it sits in [low, high]: centred on aim (clamped so it fits) when aim is
    given, else the least move; a span longer than the room centres on it."""
    if hi - lo > high - low:
        return (low + high) / 2 - (lo + hi) / 2
    if aim is not None:
        return min(max(aim, low + (hi - lo) / 2), high - (hi - lo) / 2) - (lo + hi) / 2
    return low - lo if lo < low else high - hi if hi > high else 0.0


def _scale_lens(scene, camera, start: int, frames: int, k: float) -> None:
    data = camera.data
    planned = []
    for f in range(frames):
        scene.frame_set(bf(start + f))
        planned.append(data.lens)
    for f, lens in enumerate(planned):
        data.lens = lens * k
        data.keyframe_insert(data_path="lens", frame=bf(start + f))
    scene.frame_set(bf(start))


def _aimed_boxes(scene, camera, shot: dict, aimed: dict, start: int, zone, face: bool,
                 exits: dict, held: dict) -> tuple[list, list]:
    found, cut = head_boxes_cut(scene, camera, aimed, start, shot["frames"], clip=False)
    canvas = tuple(getattr(scene.render, f"resolution_{axis}") * scene.render.resolution_percentage / 100
                   for axis in "xy")
    shaking = jolt_frames(shot, scene.render.fps)
    tall, wide = [], []
    for handle, seen in found.items():
        if handle not in exits:
            outside = {f for f, b in enumerate(seen)
                       if b is not None and (b[0] < zone[0] or b[1] < zone[1] or b[2] > zone[2] or b[3] > zone[3])}
            exits[handle] = set() if face else exit_frames(seen, cut[handle], outside, canvas) - held.get(handle, set())
        leaving = exits[handle]
        kept = [b for f, b in enumerate(seen) if b is not None and f not in leaving and f not in shaking]
        tall += kept
        if kept and (face or handle in held or max(b[2] for b in kept) - min(b[0] for b in kept) <= zone[2] - zone[0]):
            wide += kept
    return tall, wide


def _span_fit(lo: float, hi: float, low: float, high: float, room: float) -> float:
    return room / (hi - lo) if hi - lo > high - low + AIM_TOLERANCE_PX else 1.0


def _put_shift(scene, camera, start: int, frames: int, base: list, deltas: dict, keyed: bool) -> bool:
    if not (deltas or keyed):
        camera.data.shift_x, camera.data.shift_y = base
        return False
    for f in range(frames):
        dx, dy = deltas.get(f, (0.0, 0.0))
        camera.data.shift_x, camera.data.shift_y = base[0] + dx, base[1] + dy
        for path in ("shift_x", "shift_y"):
            camera.data.keyframe_insert(data_path=path, frame=bf(start + f))
    scene.frame_set(bf(start))
    return True


def _anchor(scene, camera, subject: dict, start: int, frames: int, base: list, size: float, zooms: dict) -> dict:
    found, _ = head_boxes_cut(scene, camera, subject, start, frames, clip=False)
    width = scene.render.resolution_x * scene.render.resolution_percentage / 100
    height = scene.render.resolution_y * scene.render.resolution_percentage / 100
    cx, cy = width / 2 - base[0] * size, height / 2 + base[1] * size
    deltas, last = {}, (0.0, 0.0)
    for f, box in enumerate(next(iter(found.values()))):
        if box is not None:
            back = 1.0 / zooms.get(f, 1.0) - 1.0
            last = (-((box[0] + box[2]) / 2 - cx) * back / size, ((box[1] + box[3]) / 2 - cy) * back / size)
        deltas[f] = last
    return deltas


def _zone_failures(scene, camera, shot: dict, aimed: dict, start: int, style: dict) -> dict:
    boxes, cut = head_boxes_cut(scene, camera, aimed, start, shot["frames"])
    canvas = [getattr(scene.render, f"resolution_{axis}") * scene.render.resolution_percentage / 100 for axis in "xy"]
    entry = {"start": 0, "frames": shot["frames"], "heads": boxes, "cut": cut,
             "shake": sorted(jolt_frames(shot, scene.render.fps))}
    failing: dict = {}
    for e in zones.check({"canvas": canvas, "shots": {shot["id"]: entry}}, style):
        failing.setdefault(e["handle"], set()).add(e["frame"])
    return failing


def _aim_round(scene, camera, shot: dict, aimed: dict, start: int, zone, aim, min_lens: float, face: bool,
               held: dict, zooms: dict, base: list, keyed: bool) -> tuple[dict, list, bool]:
    result = {"move": [0.0, 0.0], "lens": 1.0, "clamped": False}
    frames = shot["frames"]
    width = scene.render.resolution_x * scene.render.resolution_percentage / 100
    height = scene.render.resolution_y * scene.render.resolution_percentage / 100
    size = max(width, height)
    x0, y0 = zone[0] + AIM_MARGIN_PX, zone[1] + AIM_MARGIN_PX
    x1, y1 = zone[2] - AIM_MARGIN_PX, zone[3] - AIM_MARGIN_PX
    deltas: dict = {}

    def anchor():
        nonlocal deltas, keyed
        if zooms:
            keyed = _put_shift(scene, camera, start, frames, base, {}, keyed)
            deltas = _anchor(scene, camera, {shot["subject"]: aimed[shot["subject"]]}, start, frames, base, size, zooms)
            keyed = _put_shift(scene, camera, start, frames, base, deltas, keyed)

    anchor()
    for _ in range(AIM_PASSES):
        tall, wide = _aimed_boxes(scene, camera, shot, aimed, start, zone, face, {}, held)
        if not tall:
            return result, base, keyed
        fit = _span_fit(min(b[1] for b in tall), max(b[3] for b in tall), zone[1], zone[3], y1 - y0)
        if wide:
            fit = min(fit, _span_fit(min(b[0] for b in wide), max(b[2] for b in wide), zone[0], zone[2], x1 - x0))
        lens = max(result["lens"] * fit, min_lens)
        if lens >= result["lens"] * (1.0 - AIM_FIT_SLACK):
            break
        _scale_lens(scene, camera, start, frames, lens / result["lens"])
        result["lens"] = lens
        anchor()
    exits: dict = {}
    for _ in range(AIM_PASSES):
        tall, wide = _aimed_boxes(scene, camera, shot, aimed, start, zone, face, exits, held)
        if not tall:
            break
        move_x = _place(min(b[0] for b in wide), max(b[2] for b in wide), x0, x1, None) if wide else 0.0
        move_y = _place(min(b[1] for b in tall), max(b[3] for b in tall), y0, y1, aim)
        if abs(move_x) < AIM_TOLERANCE_PX and abs(move_y) < AIM_TOLERANCE_PX:
            break
        if keyed:
            base = [base[0] - move_x / size, base[1] + move_y / size]
            keyed = _put_shift(scene, camera, start, frames, base, deltas, keyed)
        else:
            camera.data.shift_x -= move_x / size
            camera.data.shift_y += move_y / size
            base = [camera.data.shift_x, camera.data.shift_y]
        result["move"] = [result["move"][0] + move_x, result["move"][1] + move_y]
    tall, wide = _aimed_boxes(scene, camera, shot, aimed, start, zone, face, exits, held)
    slack = AIM_TOLERANCE_PX
    result["clamped"] = any(b[1] < zone[1] - slack or b[3] > zone[3] + slack for b in tall) or any(
        b[0] < zone[0] - slack or b[2] > zone[2] + slack for b in wide)
    return result, base, keyed


def _aim_pov(scene, camera, shot: dict, heads: dict, keep: dict, start: int, aspect: str, zone,
             min_lens: float) -> dict:
    result = {"move": [0.0, 0.0], "lens": 1.0, "clamped": False, "held": 0}
    style = json.loads(Path(look.STYLE_PATH).read_text(encoding="utf-8"))
    spec = style[preset(aspect)["frame_window"]]["title_box"]
    title = (spec["x"], spec["y"], spec["x"] + spec["w"], spec["y"] + spec["h"])
    frames = shot["frames"]
    shaking = jolt_frames(shot, scene.render.fps)
    size = max(scene.render.resolution_x, scene.render.resolution_y) * scene.render.resolution_percentage / 100

    def boxes(names):
        found = head_boxes_cut(scene, camera, names, start, frames, clip=False)[0] if names else {}
        return [b for seen in found.values() for f, b in enumerate(seen) if b is not None and f not in shaking]

    lens = 1.0
    while True:
        kept = boxes(keep)
        move = pov_shift(boxes(heads), kept, zone, title, AIM_MARGIN_PX)
        if move is not None or lens <= min_lens:
            break
        step = max(lens * POV_WIDEN, min_lens)
        _scale_lens(scene, camera, start, frames, step / lens)
        lens = step
    if move is None:
        if kept:
            span = (max(b[2] for b in kept) - min(b[0] for b in kept), max(b[3] for b in kept) - min(b[1] for b in kept))
            what = (f"the held props span {span[0]:.0f} x {span[1]:.0f} px against the {zone[2] - zone[0]:.0f} x "
                    f"{zone[3] - zone[1]:.0f} px zone, and every shift that keeps them in puts a head in the title box")
        else:
            what = "every shift puts a head in the title box"
        result.update(clamped=True, conflict=f"at lens x{lens:.3f} {what}; the view stays centred")
        if lens != 1.0:
            _scale_lens(scene, camera, start, frames, 1.0 / lens)
        return result
    camera.data.shift_x -= move[0] / size
    camera.data.shift_y += move[1] / size
    result.update(move=[move[0], move[1]], lens=lens)
    return result


def aim_shot(scene, camera, shot: dict, heads: dict, start: int, aspect: str, *, min_lens: float = 1.0,
             keep: dict | None = None) -> dict:
    """Keep a shot's heads in the face zone of a preset that frames a window (look.face_zone). Heads map handles
    to head meshes (head_boxes); the aimed heads are the subject of a face shot (FACE_AIMED with a subject, held
    in on every frame), else the ``frame`` list, else every head, over all the shot's frames but their exits
    (zones.exit_frames: a head walking in or out past the canvas edge, found again on every lens pass and once before
    the shifts, so a shift that pulls an exit frame back into the zone does not make it count) and its shake and whip
    frames (jolt_frames),
    boxed whole even past the canvas edge. A pov_hands shot frames the hands, not the heads: keep maps its held
    props (pov_props) to their meshes, and the camera moves by the least shift (pov_shift) that takes every visible
    head out of the title box while those props stay in the zone; only when no shift does, it widens its lens by
    POV_WIDEN a step down to min_lens, and when that fails too it keeps its centred view and planned lens and returns
    ``clamped`` with the numbers in ``conflict``.
    Outside a face shot, a head whose own sideways span over the shot is wider than the zone is crossing the
    picture: it counts for the height only. A span taller or wider than the zone first widens every lens key by
    one factor until it fits AIM_MARGIN_PX inside it, never below min_lens of the planned lens (lens_floor: RIG_MIN_LENS
    for a camera the rig planned, an override's floor for an authored one, 1 to keep it). The camera then shifts so the span is
    centred on look.face_aim_y (shift_y), moved just inside the margin when it needs room, and slides sideways by
    the least move into the margin (shift_x); a span wider than the room inside the margin but within the zone
    centres on the zone, and one still too big at the floor centres on it too. The view, moves and impulses stay.
    The placement is then checked as cf.rbx.zones checks the render (zones.check on the aimed heads' boxes cut at the
    canvas). When an aimed head fails it, the shot is aimed again from its planned lens and view, up to AIM_ROUNDS
    times, with every frame that failed so far held in: no exit, and a crossing head counts sideways too; a face
    shot then keys its shift so its zoom impulses (impulse_zoom) scale about the centre of its subject's head
    instead of the lens axis. A shot that passes is left as the first aim placed it, and one that still fails keeps
    the placement, of the first aim and the aims again, on which the fewest aimed-head frames fail the check.
    Returns ``{"move": [x, y] canvas pixels, right and down, "lens": factor, "clamped": the heads still leave the
    zone, "held": the frames the zones check made it hold in}``; nothing moves without a zone or heads."""
    zone, aim = face_zone(aspect), face_aim_y(aspect)
    result = {"move": [0.0, 0.0], "lens": 1.0, "clamped": False, "held": 0}
    if zone is None:
        return result
    if shot["camera"] == "pov_hands":
        return _aim_pov(scene, camera, shot, heads, keep or {}, start, aspect, zone, min_lens)
    face = shot["camera"] in FACE_AIMED and shot.get("subject") in heads
    wanted = [shot["subject"]] if face else shot.get("frame") or list(heads)
    aimed = {handle: heads[handle] for handle in wanted if handle in heads}
    if not aimed:
        return result
    home = [camera.data.shift_x, camera.data.shift_y]
    held: dict = {}
    runs = [({}, {})]
    found, base, keyed = _aim_round(scene, camera, shot, aimed, start, zone, aim, min_lens, face, {}, {},
                                    list(home), False)
    style = json.loads(Path(look.STYLE_PATH).read_text(encoding="utf-8"))
    zooms = impulse_zoom(shot, scene.render.fps) if face else {}
    counts = []

    def rerun(run):
        nonlocal found, base, keyed
        if found["lens"] != 1.0:
            _scale_lens(scene, camera, start, shot["frames"], 1.0 / found["lens"])
        keyed = _put_shift(scene, camera, start, shot["frames"], list(home), {}, keyed)
        found, base, keyed = _aim_round(scene, camera, shot, aimed, start, zone, aim, min_lens, face, run[0], run[1],
                                        list(home), keyed)

    while True:
        failing = _zone_failures(scene, camera, shot, aimed, start, style)
        counts.append(sum(len(frames) for frames in failing.values()))
        fresh = {handle: frames - held.get(handle, set()) for handle, frames in failing.items()}
        if not any(fresh.values()) or len(runs) > AIM_ROUNDS:
            break
        for handle, frames in fresh.items():
            held.setdefault(handle, set()).update(frames)
        runs.append(({handle: set(frames) for handle, frames in held.items()}, zooms))
        rerun(runs[-1])
    best = counts.index(min(counts))
    if best != len(runs) - 1:
        rerun(runs[best])
    return {**found, "held": sum(len(frames) for frames in runs[best][0].values())}


def contact_sheet(frames, out: Path | str, *, columns: int = 4, tile_width: int = 270) -> Path:
    """Tile picture-window stills (PNG or WebP) in input order using FFmpeg on PATH."""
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
