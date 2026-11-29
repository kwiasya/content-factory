"""Turn a validated cf-rbx-episode/1 shot into per-frame values, without Blender.

The episode builder (``cf.rbx.blender.build``) keys these values in Blender. Frames
are shot-local unless a name says otherwise. Room coordinates follow
``docs/rbx-episode.md``: metres from the room floor centre, ``facing`` in degrees
counter-clockwise from +Y.
"""

from __future__ import annotations

import math
import random

from cf.rbx.episode import BODY_ROLES, POS_FACING_DEG, ROLE_SCALE, SET_STATE_TWEEN_S, SPIN_STATES
from cf.rbx.motion import DESK_CHAIR_RPS, LP_RPS, spin

BLEND_FRAMES = 3
TURN_FRAMES = 6

SENSOR_MM = 36.0


def heading(dx: float, dy: float) -> float:
    """The ``facing`` in degrees of a move by (dx, dy) in room metres."""
    return math.degrees(math.atan2(-dx, dy)) % 360.0


def _turn(start: float, end: float, t: float) -> float:
    delta = (end - start + 180.0) % 360.0 - 180.0
    return (start + delta * t) % 360.0


def point(place: dict, marks: dict) -> tuple[float, float]:
    if "mark" in place:
        x, y = marks[place["mark"]]["location"][:2]
    else:
        x, y = place["pos"][:2]
    return float(x), float(y)


def root_track(entry: dict, marks: dict, frames: int) -> list[tuple[float, float, float]]:
    """(x, y, facing) of a cast root on every shot frame.

    ``marks`` is the room's ``floor_marks`` from the house manifest. The root moves in a
    straight line at an even speed along each ``path`` leg and faces the leg it walks,
    from frame 0; after the last point it turns to ``facing`` over ``TURN_FRAMES``, or
    keeps the last leg's heading. Without a path it holds its rest facing: ``facing``,
    else the start mark's ``facing_deg``, else ``POS_FACING_DEG``.
    """
    start = point(entry, marks)
    if "facing" in entry:
        rest = float(entry["facing"])
    elif "mark" in entry:
        rest = float(marks[entry["mark"]]["facing_deg"])
    else:
        rest = float(POS_FACING_DEG)
    points = [(0, start)] + [(p["at"], point(p, marks)) for p in entry.get("path", ())]
    if len(points) == 1:
        return [(*start, rest)] * frames
    legs, face = [], rest
    for (a0, p0), (a1, p1) in zip(points, points[1:]):
        if p1 != p0:
            face = heading(p1[0] - p0[0], p1[1] - p0[1])
        legs.append((a0, p0, a1, p1, face))
    end_at, end = points[-1]
    final = rest if "facing" in entry else face
    track = []
    for f in range(frames):
        if f < end_at:
            a0, p0, a1, p1, face = next(leg for leg in legs if f < leg[2])
            t = (f - a0) / (a1 - a0)
            track.append((p0[0] + (p1[0] - p0[0]) * t, p0[1] + (p1[1] - p0[1]) * t, face))
        else:
            track.append((*end, _turn(legs[-1][4], final, min(1.0, (f - end_at) / TURN_FRAMES))))
    return track


def clip_segments(entry: dict) -> list[dict]:
    """The clips a cast entry plays as ``[{clip, at, from, speed}]``; a pose is one segment."""
    if "pose" in entry:
        return [{"pose": entry["pose"], "at": 0, "from": 0, "speed": 1.0}]
    clip = entry["clip"]
    items = [{"clip": clip, "at": 0, "from": entry.get("from", 0), "speed": entry.get("speed", 1)}] \
        if isinstance(clip, str) else clip
    return [{"clip": item["clip"], "at": item["at"], "from": item.get("from", 0),
             "speed": float(item.get("speed", 1))} for item in items]


SETTLE_F = 0
SETTLE_BLEND_F = 6
SETTLE_HOLD_TAGS = {"floor", "fall", "kneel", "crouch", "lie"}


def settle_clip(spec) -> str | None:
    """The idle loop a one-shot settles into, by the posture it ends in; None when it holds its end.

    A seated clip settles into the seated idle, which shares its root (floor_fidget on the floor); a standing
    clip settles into ``idle``, and one that ends with the body off its root (``root_offset``) has the root
    carried after it (``root_carry``)."""
    tags = set(spec.tags)
    if spec.loop or not getattr(spec, "settle", True):
        return None
    if "sit" in tags:
        return "floor_fidget" if "floor" in tags else "sit_chair_idle" if "chair" in tags else "sit_idle"
    if tags & SETTLE_HOLD_TAGS:
        return None
    return "idle"


def _one_shot_end(segment: dict, spec, fps: int) -> int:
    length = (spec.frame_range[1] - spec.frame_range[0]) * fps / 30
    return segment["at"] + math.ceil((length - segment["from"]) / segment["speed"])


def settled_segments(entry: dict, library, fps: int, frames: int) -> list[dict]:
    """``clip_segments`` with each one-shot followed by its posture's idle from its last frame, when no later
    clip starts first and the shot lasts that long. ``hold: true`` on the item (or on the entry for a single
    clip) keeps the end pose; so do clips ``settle_clip`` holds. A clip that follows a one-shot, the settle
    included, crossfades in over ``SETTLE_BLEND_F`` frames (at 30 fps) as ``blend``."""
    segments = clip_segments(entry)
    if "pose" in entry:
        return segments
    items = [entry] if isinstance(entry["clip"], str) else entry["clip"]
    settle = round(SETTLE_F * fps / 30)
    blend = round(SETTLE_BLEND_F * fps / 30)
    out, after_one_shot = [], False
    for i, (segment, item) in enumerate(zip(segments, items)):
        out.append(dict(segment, blend=blend) if after_one_shot else segment)
        spec = library.entries[segment["clip"]]
        after_one_shot = not spec.loop
        target = settle_clip(spec)
        if target is None or item.get("hold"):
            continue
        at = _one_shot_end(segment, spec, fps) + settle
        if at < (segments[i + 1]["at"] if i + 1 < len(segments) else frames):
            out.append({"clip": target, "at": at, "from": 0, "speed": 1.0, "blend": blend})
    return out


def root_carry(segments: list[dict], library, frames: int, track: list | None = None) -> list[tuple[float, float]]:
    """How far the root moves, in metres in its own frame (+Y the facing), on every frame so that a clip
    blending in after one that left the body off its root (``root_offset``) keeps the body where it is. A seated
    one-shot after a seated clip shares its root and carries nothing. With the shot's ``root_track``, each walk
    along it (a run of frames where the root moves) takes back the carry over its length, so the walk starts
    from the carried root and still ends on its mark."""
    carry = [(0.0, 0.0)] * frames
    for i in range(1, len(segments)):
        spec = library.entries[segments[i].get("clip") or segments[i]["pose"]]
        before = library.entries[segments[i - 1].get("clip") or segments[i - 1]["pose"]]
        if not spec.loop and "sit" in set(before.tags) | set(spec.tags):
            continue
        end = before.root_offset or (0.0, 0.0)
        rest = (spec.root_offset or (0.0, 0.0)) if spec.loop else (0.0, 0.0)
        dx, dy = end[0] - rest[0], end[1] - rest[1]
        if dx or dy:
            carry = [(x + dx * clip_influence(segments, i, f), y + dy * clip_influence(segments, i, f))
                     for f, (x, y) in enumerate(carry)]
    if track is None:
        return carry
    moving = [f > 0 and track[f][:2] != track[f - 1][:2] for f in range(frames)]
    f = 1
    while f < frames:
        if not moving[f]:
            f += 1
            continue
        start = f - 1
        while f < frames and moving[f]:
            f += 1
        end, (bx, by) = f - 1, carry[start]
        carry = [(x - bx * min(1.0, max(0.0, (g - start) / (end - start))),
                  y - by * min(1.0, max(0.0, (g - start) / (end - start)))) for g, (x, y) in enumerate(carry)]
    return carry


def carried_track(track: list[tuple[float, float, float]], carry: list[tuple[float, float]]) -> list:
    """``root_track`` moved by ``root_carry``, turned into the room by each frame's facing."""
    out = []
    for (x, y, facing), (dx, dy) in zip(track, carry):
        turn = math.radians(facing)
        out.append((x + dx * math.cos(turn) - dy * math.sin(turn), y + dx * math.sin(turn) + dy * math.cos(turn),
                    facing))
    return out


CALM_CLIPS = {"idle", "sit_idle", "sit_chair_idle"}
CAMERA_SCALE = {"face_xcu": 0.6, "ots": 1.0, "pov_hands": 1.0, "medium": 1.25, "two_shot": 1.25, "floor": 1.4,
                "doorway": 1.6, "wide": 1.8}
STRONG_FACES = {"shocked", "scream", "scream_open", "scream_closed", "angry", "angry_open", "furious", "laugh",
                "void_eyes"}
BLINKS = {"neutral": "blink", **{face: f"{face}_blink" for face in (
    "smirk", "grin_smug", "nervous_sweat", "side_eye", "suspicious", "confused", "evil_grin", "begging")}}
BLINK_F = 3
_BLINK_PAIRS = {**BLINKS, **{blink: face for face, blink in BLINKS.items()}}
BLINK_GAP_F = (60, 120)
BLINK_FIRST_F = 60
BLINK_CLEAR_F = 6
BLINK_MIN_F = 36
BREATH_S = (1.4, 1.6)
SWAY_S = (4.2, 5.4)
SWAY_EASE_F = 8
HELD_LEAD_F = 4
GLANCE_SCALE = {"face_xcu": 0.25}
STEADY_CAMERAS = {"face_xcu"}
TURN_GAP_F = (42, 68)
TURN_EASE_F = 10
TURN_DEG = (10.0, 15.0)
POP = (0.45, 0.85, 1.0, 1.0, 0.82, 0.58, 0.36, 0.18, 0.06)
POP_DEG = {"Head": -10.0, "Spine2": -6.0}


FACE_FILL_SCALE = {"face_xcu": 1.0, "pov_hands": 1.0, "medium": 0.45, "two_shot": 0.45}


def face_fill_scale(camera: str) -> float | None:
    """The share of the look's face fill power a camera preset gets, or None for no face fill."""
    return FACE_FILL_SCALE.get(camera)


def blink_pair(key: str) -> str | None:
    """The other face of ``key``'s blink pair (``BLINKS``, either way round), or None."""
    return _BLINK_PAIRS.get(key)


def blink_faces(faces: list[dict], frames: int, fps: int, seed: int, quiet=()) -> list[dict]:
    """``faces`` with each face's blink (``BLINKS``) flashed for ``BLINK_F`` frames every 2–4 s (at 30 fps)
    while that face shows, never within ``BLINK_CLEAR_F`` frames of a face switch or of a ``quiet`` frame
    (a punch_in), and never in a stretch shorter than ``BLINK_MIN_F``, where a blink reads as a face switch.
    Each longer stretch blinks first within ``BLINK_FIRST_F`` frames, so every one that can fit a blink does."""
    rng = random.Random(seed)
    scale = fps / 30
    length, clear = round(BLINK_F * scale), round(BLINK_CLEAR_F * scale)
    first, gap = round(BLINK_FIRST_F * scale), [round(g * scale) for g in BLINK_GAP_F]
    shortest = round(BLINK_MIN_F * scale)
    starts = sorted(face["at"] for face in faces)
    out = list(faces)
    for a, b in zip(starts, starts[1:] + [frames]):
        key = keyed(faces, a, "key")
        last = b - length - (clear if b < frames else 1)
        if key not in BLINKS or b - a < shortest or last < a + clear:
            continue
        t = a + rng.randint(clear, min(first, last - a))
        while t <= last:
            hit = [q for q in quiet if t - clear <= q <= t + length - 1 + clear]
            if hit:
                t = max(hit) + clear + 1
                continue
            out += [{"key": BLINKS[key], "at": t}, {"key": key, "at": t + length}]
            t += rng.randint(*gap)
    return sorted(out, key=lambda face: face["at"])


def _calm_of(spec) -> str | None:
    tags = set(spec.tags)
    if not spec.loop or "fidget" not in tags or "floor" in tags:
        return None
    if "sit" in tags:
        return "sit_chair_idle" if "chair" in tags else "sit_idle"
    return "idle"


def steady_entry(entry: dict, library, camera: str) -> dict:
    """The cast entry as a close-up (``STEADY_CAMERAS``) plays it: a fidget loop gives way to its posture's
    calm idle, whose head stays near the middle of the frame; other cameras and clips play as written."""
    if camera not in STEADY_CAMERAS or "pose" in entry:
        return entry
    if isinstance(entry["clip"], str):
        calm = _calm_of(library.entries[entry["clip"]])
        return dict(entry, clip=calm) if calm else entry
    items = [dict(item, clip=_calm_of(library.entries[item["clip"]]) or item["clip"]) for item in entry["clip"]]
    return dict(entry, clip=items)


def _lying(spec) -> bool:
    tags = set(spec.tags)
    return bool(tags & {"fall", "lie"}) or ("floor" in tags and "sit" not in tags)


def held_weights(segments: list[dict], library, frames: int, fps: int) -> list[float]:
    """How much of each frame's body is a one-shot held past its last frame (easing in over
    ``SETTLE_BLEND_F`` frames at 30 fps from ``HELD_LEAD_F`` frames before it), or a pose; a body lying on the
    floor (tagged ``fall``, ``lie``, or ``floor`` without ``sit``) is not, so it only breathes."""
    blend, lead = round(SETTLE_BLEND_F * fps / 30), round(HELD_LEAD_F * fps / 30)
    out = []
    for f in range(frames):
        total, above = 0.0, 1.0
        for i in reversed(range(len(segments))):
            w = clip_influence(segments, i, f)
            segment = segments[i]
            spec = library.entries[segment.get("clip") or segment["pose"]]
            if _lying(spec):
                held = 0.0
            elif "pose" in segment:
                held = 1.0
            else:
                held = 0.0 if spec.loop else _smoothstep((f - _one_shot_end(segment, spec, fps) + lead + 1) / (blend + 1))
            total += held * w * above
            above *= 1.0 - w
        out.append(total)
    return out


def calm_weights(segments: list[dict], frames: int) -> list[float]:
    """How much of each frame's body comes from a calm idle loop (``CALM_CLIPS``) in the clip stack."""
    out = []
    for f in range(frames):
        total, above = 0.0, 1.0
        for i in reversed(range(len(segments))):
            w = clip_influence(segments, i, f)
            total += (segments[i].get("clip") in CALM_CLIPS) * w * above
            above *= 1.0 - w
        out.append(total)
    return out


def _smoothstep(t: float) -> float:
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def idle_layer(entry: dict, segments: list[dict], frames: int, fps: int, seed: int, camera: str,
               library=None) -> dict:
    """Per-frame bone turns in degrees, ``{bone: [(pitch forward, yaw left, roll right), ...]}`` in the bone's
    local axes, laid over a cast member's clips.

    The chest breathes and the head nods a quarter beat later on every frame, one bob every 1.4–1.6 s
    (``BREATH_S``), so one of them is always moving; while a calm idle loop plays
    (``calm_weights``) the upper body sways its weight and the head glances to alternate sides by 10–15°
    every 42–68 frames (at 30 fps), in a close-up only a quarter as far (``GLANCE_SCALE``); a held end pose or a pose (``held_weights``, given the ``library``) sways
    too but does not glance. The sway eases in and out over ``SWAY_EASE_F`` frames. Amplitudes scale with the
    camera (``CAMERA_SCALE``) so the layer reads in a wide. ``"idle": false`` on the entry turns all of this off. A switch to a strong face
    (``STRONG_FACES``) after frame 0 throws the head and chest back over 2 frames, holds them for 2 and eases them home over 5 (``POP``, 9 frames at 30 fps) either way.
    """
    rng = random.Random(seed)
    scale = fps / 30
    size = CAMERA_SCALE.get(camera, 1.0)
    out = {bone: [[0.0, 0.0, 0.0] for _ in range(frames)] for bone in ("Spine", "Spine2", "Head")}
    if entry.get("idle", True):
        calm = calm_weights(segments, frames)
        held = held_weights(segments, library, frames, fps) if library is not None else [0.0] * frames
        swaying, step = [calm[0] + held[0]], 1 / (SWAY_EASE_F * scale)
        for f in range(1, frames):
            swaying.append(swaying[-1] + max(-step, min(step, calm[f] + held[f] - swaying[-1])))
        breath, sway = (rng.uniform(*period) * fps for period in (BREATH_S, SWAY_S))
        phases = [rng.uniform(0, 2 * math.pi) for _ in range(2)]
        turns, side, t, previous = [], rng.choice((-1, 1)), 0, 0.0
        while t < frames:
            t += rng.randint(round(TURN_GAP_F[0] * scale), round(TURN_GAP_F[1] * scale))
            target = side * rng.uniform(*TURN_DEG) * GLANCE_SCALE.get(camera, min(size, 1.3))
            turns.append((t, previous, target))
            side, previous = -side, target
        for f in range(frames):
            out["Spine2"][f][0] += 1.5 * size * math.sin(2 * math.pi * f / breath + phases[0])
            out["Head"][f][0] += 1.2 * size * math.cos(2 * math.pi * f / breath + phases[0])
            out["Spine"][f][2] += 2.0 * size * swaying[f] * math.sin(2 * math.pi * f / sway + phases[1])
            yaw = 0.0
            for at, start, target in turns:
                if f >= at:
                    yaw = start + (target - start) * _smoothstep((f - at) / (TURN_EASE_F * scale))
            out["Head"][f][1] += yaw * calm[f]
    strength, last = min(size, 1.5), None
    for face in entry.get("faces", ()):
        if face["at"] > 0 and face["key"] in STRONG_FACES and face["key"] != last:
            for k in range(round(len(POP) * scale)):
                f = face["at"] + k
                if f < frames:
                    for bone, degrees in POP_DEG.items():
                        out[bone][f][0] += degrees * POP[int(k / scale)] * strength
        last = face["key"]
    return {bone: [tuple(v) for v in track] for bone, track in out.items()}


def clip_influence(segments: list[dict], index: int, f: int) -> float:
    """Weight of segment ``index`` on frame ``f``: each later clip fades in over its ``blend`` frames,
    else BLEND_FRAMES."""
    at = segments[index]["at"]
    if index == 0:
        return 1.0
    if f < at:
        return 0.0
    return min(1.0, (f - at + 1) / (segments[index].get("blend", BLEND_FRAMES) + 1))


SEATED_HIPS_M = 0.42
SEAT_HEIGHT_M = {"family_home": {"sofa": 0.469, "seat_big": 0.459, "seat_lil": 0.459, "seat_mom": 0.459,
                                 "seat_dad": 0.459},
                 "town": {"stop": 0.42, "police_car": 0.42, "desk_a": 0.34, "desk_b": 0.34, "desk": 0.459,
                          "seat_a": 0.46, "seat_b": 0.46, "boss_seat": 0.459}}
SEAT_FOOTPRINT_M = {"family_home": {"Lounge sofa": 0.469}}


def _inside(xy, polygon) -> bool:
    x, y = xy
    hit = False
    for (x0, y0), (x1, y1) in zip(polygon, polygon[1:] + polygon[:1]):
        if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
            hit = not hit
    return hit


def _pose_kind(tags) -> str | None:
    if "sit" in tags:
        return "sit"
    if "fall" in tags or "floor" in tags:
        return "lie"
    return None


def seat_lift(entry: dict, set_id: str, library, frames: int, room: dict | None = None,
              fps: int = 30) -> list[float]:
    """Metres to raise a cast root on each shot frame so a seated or lying body rests on the furniture.

    A seated clip (tagged ``sit``) puts the hips at SEATED_HIPS_M times the role's ``ROLE_SCALE``; on a seat mark of the set
    (SEAT_HEIGHT_M), where the entry stands or its path ends, the root rises by the seat height
    minus that, never sinking below the floor. A lying clip (tagged ``fall`` or ``floor``) lies at floor height; when the body lands
    on the seat mark, or (with the room) inside a seat footprint (SEAT_FOOTPRINT_M) at the end point
    plus the clip's ``root_offset``, the root rises to the seat top. Each lift follows its clip's
    weight in the settled clip stack (``settled_segments``), so it eases in and out with the body's crossfade.
    """
    end = (entry.get("path") or [entry])[-1]
    seat = SEAT_HEIGHT_M.get(set_id, {}).get(end.get("mark"))
    segments = settled_segments(entry, library, fps, frames)
    marks = room["floor_marks"] if room else {}
    lifts = []
    for segment in segments:
        spec = library.entries[segment.get("clip") or segment["pose"]]
        kind = _pose_kind(spec.tags)
        lift = 0.0
        if kind == "sit" and seat is not None:
            lift = max(0.0, seat - SEATED_HIPS_M * ROLE_SCALE.get(entry.get("role"), 1.0))
        elif kind == "lie":
            lift = seat or 0.0
            if room and set_id in SEAT_FOOTPRINT_M and ("mark" not in end or end["mark"] in marks):
                x, y = point(end, marks)
                offset = getattr(spec, "root_offset", None) or (0.0, 0.0)
                turn = math.radians(root_track(entry, marks, frames)[-1][2])
                landing = (x + offset[0] * math.cos(turn) - offset[1] * math.sin(turn),
                           y + offset[0] * math.sin(turn) + offset[1] * math.cos(turn))
                lift = max([lift] + [height for name, height in SEAT_FOOTPRINT_M[set_id].items()
                                     if name in room.get("footprints", {})
                                     and _inside(landing, [tuple(v) for v in room["footprints"][name]])])
        lifts.append(lift)
    if not any(lifts):
        return [0.0] * frames
    out = []
    for f in range(frames):
        total, above = 0.0, 1.0
        for i in reversed(range(len(segments))):
            w = clip_influence(segments, i, f)
            total += lifts[i] * w * above
            above *= 1.0 - w
        out.append(total)
    return out


def clip_elapsed(segment: dict, f: int) -> float:
    """Episode frames into the clip on shot frame ``f``, after ``from`` and ``speed``."""
    return segment["from"] + max(0, f - segment["at"]) * segment["speed"]


def keyed(entries: list[dict], f: int, field: str):
    """The value of a frame-keyed list (sorted by ``at``) that holds on frame ``f``."""
    value = entries[0][field]
    for entry in entries:
        if entry["at"] > f:
            break
        value = entry[field]
    return value


def has_decal(key: str, faces: dict) -> bool:
    """Whether a face key has a drawn decal: listed in ``faces`` (the faces manifest) with its file on disk."""
    return key in faces and faces[key].is_file()


def unbuildable(shots: list[dict], faces: dict) -> list[str]:
    """Why the builder cannot build these shots: guest roles, and face keys without a decal file.

    ``faces`` maps face keys to decal paths (the faces manifest).
    """
    guests = sorted({f'{shot["id"]} {entry["role"]}' for shot in shots for entry in shot["cast"]
                     if entry["role"] not in BODY_ROLES})
    keys = {face["key"] for shot in shots for entry in shot["cast"] for face in entry.get("faces", ())}
    missing = sorted(key for key in keys if not has_decal(key, faces))
    reasons = [f"guest role not buildable yet: {guest}" for guest in guests]
    if missing:
        reasons.append(f"no face decal drawn yet for: {', '.join(missing)}")
    return reasons


def tween_frames(fps: int) -> int:
    return round(SET_STATE_TWEEN_S * fps)


def set_state_keys(shot: dict, objects: dict, fps: int) -> dict:
    """Keys per furniture object: ``{object: [(frame, state), ...]}``, rest state at frame 0.

    ``objects`` is the room's ``objects`` from the house manifest. A change at frame 0 is
    set at once; a later change holds the old state on its ``at`` and reaches the new
    one ``tween_frames(fps)`` later.
    """
    keys = {}
    for change in shot.get("set_state", ()):
        name = change["object"]
        track = keys.setdefault(name, [(0, objects[name]["states"][0])])
        if change["at"] == 0:
            track[0] = (0, change["state"])
            continue
        previous = track[-1][1]
        track.append((change["at"], previous))
        track.append((change["at"] + tween_frames(fps), change["state"]))
    return keys


def wide_props(shot: dict) -> set[str]:
    """Ids of the props a wide fits along with the cast: those a cast member holds or wears in
    any state, those that move on a path, and those carried (on) by one of these. A prop that
    only sits on a mark or slot is set dressing and cannot pull the wide off the cast. A shot with
    ``frame`` fits only the props its framed cast holds or wears and those carried by these."""
    props = shot.get("props", ())
    framed = shot.get("frame")
    chosen = set()
    for prop in props:
        states = prop.get("states", [prop])
        if framed is not None:
            if any(s.get("held_by") in framed or s.get("worn_by") in framed for s in states):
                chosen.add(prop["id"])
        elif "path" in prop or any("held_by" in s or "worn_by" in s for s in states):
            chosen.add(prop["id"])
    grown = True
    while grown:
        grown = False
        for prop in props:
            if prop["id"] not in chosen and any(s.get("on") in chosen for s in prop.get("states", [prop])):
                chosen.add(prop["id"])
                grown = True
    return chosen


SPIN_RPS = {"desk_chair": DESK_CHAIR_RPS, "lp": LP_RPS}


def spin_keys(shot: dict, fps: int) -> dict:
    """Yaw keys in radians per spinning object: ``{object: [(frame, angle), ...]}``.

    An object whose ``set_state`` reaches its SPIN_STATES state turns at SPIN_RPS on
    every frame from that change through its next change or the shot's last frame,
    slowing to a stop over the change's ``ease_out_s`` (``motion.spin``). It starts at
    0 on frame 0 and holds its angle where it stops, so a later spin carries on from it.
    """
    keys = {}
    changes = {}
    for change in shot.get("set_state", ()):
        changes.setdefault(change["object"], []).append(change)
    for name, entries in changes.items():
        if name not in SPIN_STATES or not any(e["state"] == SPIN_STATES[name] for e in entries):
            continue
        angle, track = 0.0, [(0, 0.0)]
        for k, change in enumerate(entries):
            if change["state"] != SPIN_STATES[name]:
                continue
            end = entries[k + 1]["at"] if k + 1 < len(entries) else shot["frames"] - 1
            turns = spin(SPIN_RPS[name], change["at"], end, fps, change.get("ease_out_s", 0.0))
            track = [key for key in track if key[0] < change["at"]]
            track += [(change["at"] + f, angle + a) for f, a in enumerate(turns)]
            angle += turns[-1]
        keys[name] = track
    return keys


def room_camera(camera: dict, picture_size: tuple[int, int]) -> dict:
    """A manifest room camera as ``{location, target, lens}`` on a vertical SENSOR_MM sensor."""
    width, height = picture_size
    lens = camera["lens_mm"]
    if camera["sensor_fit"] == "HORIZONTAL":
        lens = lens * SENSOR_MM / (camera["sensor_width_mm"] * height / width)
    return {"location": tuple(camera["location"]), "target": tuple(camera["target"]), "lens": lens}
