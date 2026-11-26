"""Check and derive an episode's timing against the action library, without Blender.

Locomotion clips record ``travel_mps`` (their foot speed at role scale 1.0); a clip
with no ``speed`` of its own on a moving root plays at the speed that matches its
path (:func:`derive_speeds`). Clips with ``grab_f``/``release_f`` markers say on
which frame a hand closes on or lets go of a prop; :func:`timing_warnings` flags
prop switches and path speeds that disagree with them.
"""

from __future__ import annotations

import copy
import json
import math
from pathlib import Path

from cf.rbx import plan
from cf.rbx.actions import ACTION_FPS, GRAB, RELEASE, ActionLibrary
from cf.rbx.episode import ROLE_SCALE

SPEED_TOLERANCE = 0.2
GRAB_TOLERANCE_FRAMES = 2
STILL_MPS = 0.1
DERIVED_SPEED = (0.5, 2.5)
SET_MANIFESTS = {"house": Path("sets") / "manifest.json", "family_home": Path("sets") / "family_home" / "manifest.json",
                 "town": Path("sets") / "town" / "manifest.json"}


def _legs(entry: dict, marks: dict, fps: int) -> list[tuple[float, float, float]]:
    """(start frame, end frame, metres per second) of each path leg."""
    points = [(0, plan.point(entry, marks))] + [(p["at"], plan.point(p, marks)) for p in entry.get("path", ())]
    return [(a0, a1, math.dist(p0, p1) * fps / (a1 - a0)) for (a0, p0), (a1, p1) in zip(points, points[1:])]


def _items(entry: dict) -> list[dict]:
    if "clip" not in entry:
        return []
    return [entry] if isinstance(entry["clip"], str) else entry["clip"]


def _windows(entry: dict, frames: int) -> list[tuple[dict, int, int]]:
    items = _items(entry)
    starts = [0] if isinstance(entry.get("clip"), str) else [item["at"] for item in items]
    return [(item, start, end) for item, start, end in zip(items, starts, starts[1:] + [frames])]


def _active(entry: dict, frames: int, f: float) -> dict | None:
    return next((item for item, start, end in _windows(entry, frames) if start <= f < end), None)


def derive_speeds(entry: dict, marks: dict, library: ActionLibrary, fps: int, frames: int) -> dict:
    """A copy of a cast entry whose locomotion clips without ``speed`` match its path speed.

    Each such clip plays at the duration-weighted path speed of the legs whose middle
    falls in its window, divided by its ``travel_mps`` at the role's scale.
    """
    entry = copy.deepcopy(entry)
    legs = _legs(entry, marks, fps)
    scale = ROLE_SCALE[entry["role"]]
    for item, start, end in _windows(entry, frames):
        travel = library.entries[item["clip"]].travel_mps
        if "speed" in item or not travel:
            continue
        mine = [(a1 - a0, mps) for a0, a1, mps in legs if start <= (a0 + a1) / 2 < end]
        moving = sum(d for d, mps in mine if mps > STILL_MPS)
        if moving:
            item["speed"] = round(sum(d * mps for d, mps in mine if mps > STILL_MPS) / moving / (travel * scale), 3)
    return entry


def _marker_frames(entry: dict, library: ActionLibrary, fps: int, frames: int, name: str, hand: str) -> list[float]:
    out = []
    for item, start, end in _windows(entry, frames):
        speed = float(item.get("speed", 1))
        skip = item.get("from", 0)
        for marker in library.entries[item["clip"]].markers:
            if marker.name == name and marker.hand == hand:
                f = start + (marker.frame * fps / ACTION_FPS - skip) / speed
                if start <= f < end:
                    out.append(f)
    return out


def _states(prop: dict) -> list[dict]:
    return prop["states"] if "states" in prop else [{"at": 0, **prop}]


def _holder(state: dict) -> tuple[str, str] | None:
    return (state["held_by"], state.get("hand", "right")) if "held_by" in state else None


def shot_warnings(shot: dict, marks: dict, library: ActionLibrary, fps: int) -> list[str]:
    """Path speeds and prop switches of one shot that disagree with its clips."""
    out = []
    frames = shot["frames"]
    cast = {}
    for entry in shot["cast"]:
        handle = entry.get("id", entry["role"])
        given = ["speed" in item for item, _, _ in _windows(entry, frames)]
        derived = derive_speeds(entry, marks, library, fps, frames)
        low, high = DERIVED_SPEED
        for (item, _, _), had in zip(_windows(derived, frames), given):
            if not had and "speed" in item and not low <= item["speed"] <= high:
                out.append(f'{handle} {item["clip"]} would play at {item["speed"]:.2f}x to keep up with its path '
                           f"(keep it within {low}-{high}x: give the path more frames or less distance)")
        entry = derived
        cast[handle] = entry
        for a0, a1, mps in _legs(entry, marks, fps):
            item = _active(entry, frames, (a0 + a1) / 2)
            travel = library.entries[item["clip"]].travel_mps if item else None
            if travel is None:
                if mps > STILL_MPS:
                    what = f'clip {item["clip"]}' if item else "a pose"
                    out.append(f"{handle} moves {mps:.2f} m/s on frames {a0}-{a1} while playing {what}, "
                               "which has no travel speed")
                continue
            clip = travel * ROLE_SCALE[entry["role"]] * float(item.get("speed", 1))
            if mps <= STILL_MPS or abs(mps / clip - 1) > SPEED_TOLERANCE:
                out.append(f'{handle} {item["clip"]} steps at {clip:.2f} m/s but the path moves {mps:.2f} m/s '
                           f"on frames {a0}-{a1}")
    for prop in shot.get("props", ()):
        states = _states(prop)
        for before, after in zip(states, states[1:]):
            events = []
            if _holder(after) and _holder(after) != _holder(before):
                events.append((GRAB, _holder(after)))
            if _holder(before) and _holder(after) != _holder(before):
                events.append((RELEASE, _holder(before)))
            for name, (handle, hand) in events:
                if handle not in cast:
                    continue
                marked = _marker_frames(cast[handle], library, fps, frames, name, hand)
                if marked and min(abs(after["at"] - f) for f in marked) > GRAB_TOLERANCE_FRAMES:
                    near = round(min(marked, key=lambda f: abs(after["at"] - f)))
                    out.append(f'{prop["id"]} switches at {after["at"]} but {handle}\'s {hand} hand '
                               f"{'grabs' if name == GRAB else 'lets go'} at {near}")
    return out


def _gaps(shot: dict, library: ActionLibrary, manifests: dict) -> list[str]:
    """What the shot's timing needs and this Mac lacks: clips, its room, marks or its set manifest."""
    manifest = manifests.get(shot["set"])
    where = f'{shot["set"]}/{shot["room"]}'
    rooms = manifest.get("rooms") if isinstance(manifest, dict) else None
    clips = sorted({item["clip"] for entry in shot["cast"] for item in _items(entry)
                    if item["clip"] not in library.entries})
    gaps = [f"clip {c}" for c in clips]
    if not isinstance(rooms, dict):
        return gaps + [f"the {shot['set']} set manifest"]
    room = rooms.get(shot["room"])
    if room is None:
        return gaps + [f"room {where}"]
    if not (isinstance(room, dict) and isinstance(room.get("floor_marks"), dict)):
        return gaps + [f"room {where} floor marks"]
    named = {m for entry in shot["cast"]
             for m in [entry.get("mark")] + [point.get("mark") for point in entry.get("path", ())] if m is not None}
    return gaps + [f"mark {where}/{m}" for m in sorted(named - room["floor_marks"].keys())]


def _sort_gaps(gaps: set[str]) -> list[str]:
    order = ("clip ", "room ", "mark ", "the ")
    return sorted(gaps, key=lambda g: (next(k for k, p in enumerate(order) if g.startswith(p)), g))


def timing_warnings(episode: dict, library: ActionLibrary, manifests: dict) -> list[str]:
    """Timing warnings of every shot, as ``"<shot>: <message>"``, against the room manifest of each shot's set
    (``manifests``: set id to manifest, or None when it is missing). The shots that need a clip, room, mark or set
    manifest that is missing, or a manifest or room of the wrong shape, are skipped and named, with what is
    missing, in one ``timing not checked`` warning at the end; every other shot is checked."""
    out, skipped, missing = [], [], set()
    for shot in episode["shots"]:
        gaps = _gaps(shot, library, manifests)
        if gaps:
            skipped.append(shot["id"])
            missing.update(gaps)
            continue
        marks = manifests[shot["set"]]["rooms"][shot["room"]]["floor_marks"]
        out += [f'{shot["id"]}: {w}' for w in shot_warnings(shot, marks, library, episode["fps"])]
    if skipped:
        out.append(f"timing not checked for {', '.join(skipped)}: missing {', '.join(_sort_gaps(missing))}")
    return out


def check_timing(episode: dict) -> list[str]:
    """Timing warnings against this Mac's action library and set manifests, or why they were skipped."""
    from cf.rbx import series_root
    from cf.rbx.actions import load_library

    try:
        library = load_library()
    except (OSError, ValueError) as e:
        return [f"timing not checked: {e}"]
    manifests = {}
    for set_id in {shot["set"] for shot in episode["shots"]}:
        try:
            manifests[set_id] = json.loads((series_root() / SET_MANIFESTS[set_id]).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            manifests[set_id] = None
    return timing_warnings(episode, library, manifests)
