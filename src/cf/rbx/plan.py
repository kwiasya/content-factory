"""Turn a validated cf-rbx-episode/1 shot into per-frame values, without Blender.

The episode builder (``cf.rbx.blender.build``) keys these values in Blender. Frames
are shot-local unless a name says otherwise. Room coordinates follow
``docs/rbx-episode.md``: metres from the room floor centre, ``facing`` in degrees
counter-clockwise from +Y.
"""

from __future__ import annotations

import math

from cf.rbx.episode import FAMILY_ROLES, POS_FACING_DEG, SET_STATE_TWEEN_S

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


def clip_influence(segments: list[dict], index: int, f: int) -> float:
    """Weight of segment ``index`` on frame ``f``: each later clip fades in over BLEND_FRAMES."""
    at = segments[index]["at"]
    if index == 0:
        return 1.0
    if f < at:
        return 0.0
    return min(1.0, (f - at + 1) / (BLEND_FRAMES + 1))


SEATED_HIPS_M = 0.42
SEAT_HEIGHT_M = {"family_home": {"sofa": 0.469, "seat_big": 0.459, "seat_lil": 0.459, "seat_mom": 0.459,
                                 "seat_dad": 0.459}}


def seat_lift(entry: dict, set_id: str, library, frames: int) -> list[float]:
    """Metres to raise a cast root on each shot frame so a seated clip (tagged ``sit``) sits on its seat.

    The seated clips put the hips at SEATED_HIPS_M; a seat mark of the set (SEAT_HEIGHT_M), where the
    entry stands or its path ends, is that much higher. The lift follows the seated clips' weight
    in the clip stack, so it eases in with the sit and out with the next clip.
    """
    path = entry.get("path") or [entry]
    seat = SEAT_HEIGHT_M.get(set_id, {}).get(path[-1].get("mark"))
    if seat is None:
        return [0.0] * frames
    segments = clip_segments(entry)
    seated = [("sit" in library.entries[s.get("clip") or s["pose"]].tags) for s in segments]
    lift = []
    for f in range(frames):
        weight, above = 0.0, 1.0
        for i in reversed(range(len(segments))):
            w = clip_influence(segments, i, f)
            if seated[i]:
                weight += w * above
            above *= 1.0 - w
        lift.append((seat - SEATED_HIPS_M) * weight)
    return lift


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


def unbuildable(shots: list[dict], faces: dict) -> list[str]:
    """Why the builder cannot build these shots: guest roles, and face keys without a decal file.

    ``faces`` maps face keys to decal paths (the faces manifest).
    """
    guests = sorted({f'{shot["id"]} {entry["role"]}' for shot in shots for entry in shot["cast"]
                     if entry["role"] not in FAMILY_ROLES})
    keys = {face["key"] for shot in shots for entry in shot["cast"] for face in entry.get("faces", ())}
    missing = sorted(key for key in keys if key not in faces or not faces[key].is_file())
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


def room_camera(camera: dict, picture_size: tuple[int, int]) -> dict:
    """A manifest room camera as ``{location, target, lens}`` on a vertical SENSOR_MM sensor."""
    width, height = picture_size
    lens = camera["lens_mm"]
    if camera["sensor_fit"] == "HORIZONTAL":
        lens = lens * SENSOR_MM / (camera["sensor_width_mm"] * height / width)
    return {"location": tuple(camera["location"]), "target": tuple(camera["target"]), "lens": lens}
