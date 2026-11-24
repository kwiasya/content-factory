"""Turn an episode and its rendered frames into props for ``overlays/rbxshort.mjs``.

The props name the Short's layout: letterbox (a 1080x1290 picture between bands) or full (a 1080x1920 picture,
with the frame window, the old 1290 px view inside it, from style.json ``layout_full``).

The builder renders one still per episode frame into one directory, named by the
zero-based episode frame: PNG for the vertical preset (``0000.png``, ``0001.png`` …),
lossless WebP for landscape (``0000.webp`` …), never both in one directory. The assembler counts
insert frames from episode frame 0, so each insert's shot-local ``at`` gains the
sum of the earlier shots' ``frames``. A frames directory that does not hold
exactly frames 0 to N - 1 (N = the sum of the shots' frames) is refused.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from cf.rbx.blender import look
from cf.rbx.episode import full_short, is_long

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


def assembler_props(episode: dict, episode_dir: Path, frames_dir: Path, audio: Path | None) -> dict:
    """Props for rbxshort.mjs with absolute paths; checks the frames directory first."""
    if is_long(episode):
        raise ValueError("rbxshort assembles Shorts; long uses rbxlong")
    check_frames(frames_dir, sum(shot["frames"] for shot in episode["shots"]))
    inserts, start = [], 0
    for shot in episode["shots"]:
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
        start += shot["frames"]
    props = {"title": episode["title"], "layout": episode.get("layout", "letterbox"),
             "frames": str(Path(frames_dir).resolve()), "fps": episode["fps"], "inserts": inserts,
             "audio": str(Path(audio).resolve()) if audio else None}
    if full_short(episode):
        x, y, w, h = look.frame_window(look.picture_key(episode))
        props["frame_window"] = {"x": x, "y": y, "w": w, "h": h}
    return props


def write_props(episode: dict, episode_dir: Path, frames_dir: Path, audio: Path | None, out: Path) -> Path:
    props = assembler_props(episode, episode_dir, frames_dir, audio)
    out.write_text(json.dumps(props, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return out
