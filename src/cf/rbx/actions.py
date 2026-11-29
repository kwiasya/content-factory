"""Read the Bacon Hair action catalogue without importing Blender.

Frames in the catalogue are zero-based and inclusive at 30 fps. A looping
action has a repeated seam key at the end of its range. Episode cast entries
can look up either a clip or a held pose through :meth:`ActionLibrary.resolve`.
For a composite clip, ``source_action`` lists its source takes in playback order,
joined with `` + ``.

A ``grab_f`` marker is the frame a hand closes on a prop or a handle, and a
``release_f`` marker the frame it lets go; ``hand`` says which hand. A looping
locomotion clip records ``travel_mps``, the speed in metres per second at
which its root must move at role scale 1.0 for the feet not to slide.
Clips never move the root. A clip that ends with the body off it (a jump back,
sitting, lying down) records ``root_offset``: the hips' floor position on its last
frame, in metres in the root's frame at role scale 1.0 (+Y is the facing).
A one-shot clip settles into its posture's idle after its end (``cf.rbx.plan.settled_segments``)
unless it records ``settle: false``, when its end pose is the point of the clip and holds.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Mapping

from cf.rbx import series_root
from cf.rbx.episode import BONES, FPS, HANDS, ID, SKELETON

SCHEMA = "cf-rbx-action-library/1"
ACTION_FPS = 30
GRAB = "grab_f"
RELEASE = "release_f"


def library_dir() -> Path:
    return series_root() / "actions"


@dataclass(frozen=True)
class Marker:
    """An action-local event, optionally located at a named joint's head."""

    name: str
    frame: int
    bone: str | None = None
    hand: str | None = None


@dataclass(frozen=True)
class ActionSpec:
    id: str
    kind: str
    action: str
    source_file: str
    source_action: str | None
    licence: str
    frame_range: tuple[int, int]
    loop: bool
    markers: tuple[Marker, ...]
    tags: tuple[str, ...]
    preview: str
    notes: str = ""
    travel_mps: float | None = None
    root_offset: tuple[float, float] | None = None
    settle: bool = True

    def frame_at(self, shot_frame: float, *, fps: int = ACTION_FPS) -> float:
        """Map frames since the clip started, at the episode fps, to the source.

        Loop clips wrap and one-shots hold. A fractional frame comes from a clip ``speed``.
        """
        if type(shot_frame) not in (int, float) or shot_frame < 0 or fps not in FPS:
            raise ValueError("expected a nonnegative shot frame at 30 or 60 fps")
        start, end = self.frame_range
        offset = shot_frame * ACTION_FPS / fps
        return start + (offset % (end - start) if self.loop else min(offset, end - start))


@dataclass(frozen=True)
class ActionLibrary:
    path: Path
    entries: Mapping[str, ActionSpec]

    @property
    def blend_path(self) -> Path:
        return self.path.with_name("actions.blend")

    def resolve(self, *, clip: str | None = None, pose: str | None = None) -> ActionSpec:
        """Resolve the clip/pose fields of an episode cast entry."""
        if (clip is None) == (pose is None):
            raise ValueError("provide exactly one clip or pose")
        kind, action_id = ("clip", clip) if clip is not None else ("pose", pose)
        entry = self.entries[action_id]
        if entry.kind != kind:
            raise ValueError(f"{action_id!r} is a {entry.kind}, expected a {kind}")
        return entry


def _read_entry(raw: dict) -> ActionSpec:
    action_id = raw["id"]
    kind = raw["kind"]
    start, end = raw["frame_range"]
    loop = raw["loop"]
    if not ID.fullmatch(action_id) or kind not in ("clip", "pose"):
        raise ValueError(f"invalid action id or kind for {action_id!r}")
    if (type(start) is not int or type(end) is not int or start != 0
            or end < start or (start == end) != (kind == "pose")
            or type(loop) is not bool or (loop and kind == "pose")):
        raise ValueError(f"{action_id}: invalid frame range or loop flag")
    markers = tuple(Marker(**marker) for marker in raw["markers"])
    if any(type(marker.frame) is not int or not start <= marker.frame <= end
           or not ID.fullmatch(marker.name)
           or (marker.bone is not None and marker.bone not in BONES)
           or (marker.hand is not None and marker.hand not in HANDS)
           or (marker.name in (GRAB, RELEASE) and marker.hand is None) for marker in markers):
        raise ValueError(f"{action_id}: invalid marker name, frame, bone, or hand")
    if len({(marker.name, marker.hand) for marker in markers}) != len(markers):
        raise ValueError(f"{action_id}: duplicate marker name")
    travel = raw.get("travel_mps")
    if travel is not None and (type(travel) not in (int, float) or travel <= 0 or not loop):
        raise ValueError(f"{action_id}: travel_mps must be a positive speed on a looping clip")
    offset = raw.get("root_offset")
    if offset is not None and (not isinstance(offset, list) or len(offset) != 2
                               or any(type(v) not in (int, float) for v in offset)):
        raise ValueError(f"{action_id}: root_offset must be [x, y] in metres")
    if "settle" in raw and (type(raw["settle"]) is not bool or loop or kind == "pose"):
        raise ValueError(f"{action_id}: settle must be true or false on a one-shot clip")
    return ActionSpec(**{**raw, "frame_range": (start, end), "markers": markers,
                         "tags": tuple(raw["tags"]),
                         "root_offset": tuple(offset) if offset is not None else None})


def load_library(path: str | Path | None = None) -> ActionLibrary:
    """Load a library.json path or a directory containing the catalogue."""
    path = Path(path).expanduser() if path is not None else library_dir()
    if path.is_dir():
        path = path / "library.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    if (not isinstance(doc, dict) or doc.get("schema") != SCHEMA
            or doc.get("skeleton") != SKELETON or doc.get("fps") != ACTION_FPS):
        raise ValueError(f"{path}: unexpected action library schema, skeleton, or frame rate")
    entries = {}
    for raw in doc["entries"]:
        entry = _read_entry(raw)
        if entry.id in entries:
            raise ValueError(f"{path}: duplicate action id {entry.id!r}")
        entries[entry.id] = entry
    return ActionLibrary(path, MappingProxyType(entries))


def quaternion_flips(keys: list[tuple[float, float, float, float]]) -> list[bool]:
    """Which ``(w, x, y, z)`` keys of one bone to negate so that each is on the same side as the one before
    and the first key has ``w`` positive, the side every other clip's start and the rest pose are on. Both signs are the same rotation, but a blend between
    two clips mixes the numbers and turns the long way round where their signs disagree."""
    flips, previous = [], None
    for key in keys:
        flip = previous is not None and sum(a * b for a, b in zip(key, previous)) < 0
        flips.append(flip)
        previous = tuple(-v for v in key) if flip else key
    if keys and (-keys[0][0] if flips[0] else keys[0][0]) < 0:
        flips = [not f for f in flips]
    return flips
