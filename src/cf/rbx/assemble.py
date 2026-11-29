"""Turn an episode and its rendered frames into props for ``overlays/rbxshort.mjs``.

The props name the Short's layout: letterbox (a 1080x1290 picture between bands) or full (a 1080x1920 picture,
whose frame window, the old 1290 px view inside it, rbxshort reads from style.json ``layout_full``).

The builder renders one still per episode frame into one directory, named by the
zero-based episode frame: PNG for the vertical preset (``0000.png``, ``0001.png`` …),
lossless WebP for landscape (``0000.webp`` …), never both in one directory. The assembler counts
insert frames from episode frame 0, so each insert's shot-local ``at`` gains the
sum of the earlier shots' ``frames``. A frames directory that does not hold
exactly frames 0 to N - 1 (N = the sum of the shots' frames) is refused.

A narrated episode (``roblox-world``) burns no title (``title`` null) and takes its shot starts from the narration
clock (``cf.rbx.narration.resolve``). Each shot bubble becomes ``{at, frames, shot, role, emoji, head}``: ``at`` the
episode frame, ``frames`` how long it shows (``episode.shown_frames``: a later bubble on the same role replaces it
in place), ``shot`` its shot id, ``role`` the cast handle, ``head`` its role's head box per shown frame from the
render's ``framing.json`` (next to the frames directory), null where the head is off screen. A bubble is refused
when ``framing.json`` is missing, disagrees with the clock, or has the head off screen on every frame of the bubble.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from cf.rbx import narration
from cf.rbx.episode import NARRATED_FORMATS, is_long, shown_frames

FRAME = re.compile(r"^(\d+)\.(?:png|webp)$")
STILLS = (".png", ".webp")


def check_frames(frames_dir: Path, total: int) -> None:
    """Refuse a frames directory that is not exactly 0..total-1, without renumbering."""
    names = sorted(p.name for p in Path(frames_dir).iterdir() if p.suffix.lower() in STILLS
                   and not p.name.startswith("."))
    if len({Path(name).suffix.lower() for name in names}) > 1:
        raise ValueError(f"{frames_dir}: expected stills in one format (.png or .webp)")
    strays = [name for name in names if not FRAME.match(name)]
    if strays:
        raise ValueError(f"{frames_dir}: stills not named by episode frame: {strays[:5]}")
    numbers = {int(FRAME.match(name).group(1)) for name in names}
    missing = sorted(set(range(total)) - numbers)
    extra = sorted(numbers - set(range(total)))
    if missing or extra:
        raise ValueError(f"{frames_dir}: expected frames 0-{total - 1}; "
                         f"missing {missing[:10]}{'…' if len(missing) > 10 else ''}, "
                         f"outside the episode {extra[:10]}{'…' if len(extra) > 10 else ''}")


def _starts(episode: dict, episode_dir: Path) -> dict[str, int]:
    if episode.get("format") not in NARRATED_FORMATS:
        starts, at = {}, 0
        for shot in episode["shots"]:
            starts[shot["id"]] = at
            at += shot["frames"]
        return starts
    clock = narration.resolve(episode, episode_dir)
    if clock.problems:
        raise ValueError("narration clock: " + "; ".join(clock.problems))
    return {sid: start for sid, (start, _, _) in clock.shots.items()}


def bubble_props(episode: dict, starts: dict[str, int], framing_path: Path) -> list[dict]:
    """The shots' bubbles at episode frames, each with its role's head boxes from ``framing_path``."""
    shots = [shot for shot in episode["shots"] if shot.get("bubbles")]
    if not shots:
        return []
    if not framing_path.is_file():
        raise ValueError(f"bubbles need the render's framing.json; {framing_path} does not exist")
    framing = json.loads(framing_path.read_text(encoding="utf-8"))["shots"]
    bubbles = []
    for shot in shots:
        sid, start = shot["id"], starts[shot["id"]]
        entry = framing.get(sid)
        if entry is None:
            raise ValueError(f"{sid}: framing.json has no entry for the shot; render it again")
        if (entry["start"], entry["frames"]) != (start, shot["frames"]):
            raise ValueError(f"{sid}: framing.json has it at frame {entry['start']} for {entry['frames']} frames; "
                             f"the clock at {start} for {shot['frames']}; render it again")
        for j, (bubble, shown) in enumerate(zip(shot["bubbles"], shown_frames(shot["bubbles"]))):
            boxes = entry["heads"].get(bubble["role"])
            if boxes is None:
                raise ValueError(f"{sid} bubbles[{j}]: framing.json has no head for {bubble['role']}")
            head = boxes[bubble["at_f"]:bubble["at_f"] + shown]
            if all(box is None for box in head):
                raise ValueError(f"{sid} bubbles[{j}]: {bubble['role']}'s head is off screen on every frame of the "
                                 f"bubble")
            bubbles.append({"at": start + bubble["at_f"], "frames": shown, "shot": sid, "role": bubble["role"],
                            "emoji": bubble["emoji"], "head": head})
    return sorted(bubbles, key=lambda b: b["at"])


def assembler_props(episode: dict, episode_dir: Path, frames_dir: Path, audio: Path | None) -> dict:
    """Props for rbxshort.mjs with absolute paths; checks the frames directory first."""
    if is_long(episode):
        raise ValueError("rbxshort assembles Shorts; long uses rbxlong")
    check_frames(frames_dir, sum(shot["frames"] for shot in episode["shots"]))
    starts = _starts(episode, Path(episode_dir))
    inserts = []
    for shot in episode["shots"]:
        start = starts[shot["id"]]
        for insert in shot.get("inserts", ()):
            item = {"type": insert["type"], "at": start + insert["at"], "frames": insert["frames"]}
            if "text" in insert:
                item["text"] = insert["text"]
            if "image" in insert:
                image = (Path(episode_dir) / insert["image"]).resolve()
                if not image.is_file():
                    raise ValueError(f"{shot['id']}: phone_screen image {image} does not exist")
                item["image"] = str(image)
            inserts.append(item)
    if episode.get("format") in NARRATED_FORMATS:
        bubbles = bubble_props(episode, starts, Path(frames_dir).parent / "framing.json")
        return {"format": episode["format"], "title": None, "layout": episode["layout"],
                "frames": str(Path(frames_dir).resolve()), "fps": episode["fps"], "inserts": inserts,
                "bubbles": bubbles, "audio": str(Path(audio).resolve()) if audio else None}
    return {"title": episode["title"], "layout": episode.get("layout", "letterbox"),
            "frames": str(Path(frames_dir).resolve()), "fps": episode["fps"], "inserts": inserts,
            "audio": str(Path(audio).resolve()) if audio else None}


def write_props(episode: dict, episode_dir: Path, frames_dir: Path, audio: Path | None, out: Path) -> Path:
    props = assembler_props(episode, episode_dir, frames_dir, audio)
    out.write_text(json.dumps(props, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return out
