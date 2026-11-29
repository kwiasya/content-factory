"""Shot-local and episode frames are zero-based. Blender frames are one-based."""

from __future__ import annotations

from cf.rbx.episode import load


def bf(master_f: int) -> int:
    """Convert an episode frame to a Blender frame."""
    return master_f + 1


def frame_list(value: str) -> set[int]:
    """Episode frames from a comma-separated list of frames and first-last ranges, e.g. ``0,15,40-45``."""
    frames = set()
    for part in value.split(","):
        first, dash, last = part.strip().partition("-")
        if not first.isdecimal() or (dash and not last.isdecimal()):
            raise ValueError(f"frames {value!r}: expected frames and ranges like 0,15,40-45")
        first, last = int(first), int(last) if dash else int(first)
        if last < first:
            raise ValueError(f"frames {value!r}: range {first}-{last} runs backwards")
        frames.update(range(first, last + 1))
    return frames


def mf(blender_f: int) -> int:
    """Convert a Blender frame to an episode frame."""
    return blender_f - 1


class Clock:
    """Compute half-open episode frame ranges from a validated episode dict."""

    def __init__(self, episode: dict):
        self.fps = episode["fps"]
        self.shots = {}
        self._spans = {}
        frame = 0
        for shot in episode["shots"]:
            shot_id = shot["id"]
            end = frame + shot["frames"]
            self.shots[shot_id] = shot
            self._spans[shot_id] = (frame, end)
            frame = end
        self.order = tuple(self.shots)
        self.frames = frame

    @classmethod
    def from_path(cls, path):
        return cls(load(path))

    def span(self, shot_id: str) -> tuple[int, int]:
        return self._spans[shot_id]

    def at(self, shot_id: str, local_f: int) -> int:
        start, end = self.span(shot_id)
        if not 0 <= local_f < end - start:
            raise ValueError(f"{shot_id}: local frame {local_f} is outside the shot")
        return start + local_f

    def bat(self, shot_id: str, local_f: int) -> int:
        return bf(self.at(shot_id, local_f))

    def bspan(self, shot_id: str) -> tuple[int, int]:
        """Inclusive Blender frame range."""
        start, end = self.span(shot_id)
        return bf(start), bf(end - 1)


def bind_cameras(scene, plan) -> None:
    """Replace camera cuts with (episode start frame, shot id, camera) triples."""
    for marker in list(scene.timeline_markers):
        if marker.camera is not None:
            scene.timeline_markers.remove(marker)
    for start, shot_id, camera in plan:
        scene.timeline_markers.new(shot_id, frame=bf(start)).camera = camera
    scene.frame_set(scene.frame_current, subframe=scene.frame_subframe)
