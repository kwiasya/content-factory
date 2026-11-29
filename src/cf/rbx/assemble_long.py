"""Build full-frame RbxLong render props from a validated long episode and its picture sequence."""

from __future__ import annotations

import json
from pathlib import Path

from cf.rbx import episode
from cf.rbx.blender.shots import INSERT_CANVAS, insert_motion

PHONE_BODY = (668, 1170)


def _frame_extension(frames_dir: Path, total: int) -> str:
    if not frames_dir.is_dir():
        raise ValueError(f"frames directory does not exist: {frames_dir}")
    files = [p for p in frames_dir.iterdir() if not p.name.startswith(".") and p.suffix.lower() in (".webp", ".png")]
    if len({p.suffix.lower() for p in files}) != 1:
        raise ValueError(f"{frames_dir}: expected a sequence in one format (.webp or .png)")
    numbers = set()
    for path in files:
        if not path.is_file() or not path.stem.isascii() or not path.stem.isdecimal():
            raise ValueError(f"{path}: expected a file named by episode frame")
        number = int(path.stem)
        if number in numbers:
            raise ValueError(f"{frames_dir}: duplicate frame {number}")
        numbers.add(number)
    expected = set(range(total))
    if numbers != expected:
        raise ValueError(f"{frames_dir}: expected frames 0-{total - 1}, missing {sorted(expected - numbers)[:10]}, "
                         f"outside the episode {sorted(numbers - expected)[:10]}")
    return files[0].suffix.lower()


def _phone_motions(shot: dict, fps: int, phone: tuple[float, float]) -> dict[int, list]:
    """Motion of each phone_screen insert of a shot by its index; inserts that run back to back are one phone
    held through, so they share one insert_motion path and its resting size."""
    phones = sorted((i for i, insert in enumerate(shot.get("inserts", [])) if insert["type"] == "phone_screen"),
                    key=lambda i: shot["inserts"][i]["at"])
    runs: list[list[int]] = []
    for i in phones:
        insert = shot["inserts"][i]
        if runs and shot["inserts"][runs[-1][-1]]["at"] + shot["inserts"][runs[-1][-1]]["frames"] == insert["at"]:
            runs[-1].append(i)
        else:
            runs.append([i])
    motions = {}
    for run in runs:
        first, last = shot["inserts"][run[0]], shot["inserts"][run[-1]]
        path = insert_motion(shot, first["at"], last["at"] + last["frames"] - first["at"], fps, phone=phone)
        for i in run:
            k = shot["inserts"][i]["at"] - first["at"]
            motions[i] = [list(m) for m in path[k:k + shot["inserts"][i]["frames"]]]
    return motions


def long_props(episode_dir: Path, frames_dir: Path, audio: Path | None, out: Path) -> Path:
    """Write renderer props to ``out`` with zero-based episode offsets and absolute asset paths."""
    source = episode.episode_path(episode_dir)
    doc = episode.load(source)
    if doc.get("layout") != "full" or doc.get("format") != "roblox-family-long":
        raise ValueError("rbxlong requires a full roblox-family-long episode")
    problems = episode.validate(doc).problems
    if problems:
        raise ValueError("\n".join(problems))

    picture = episode.format_style("roblox-family")["layout"]["picture"]
    phone = tuple(side * INSERT_CANVAS[1] / picture["h"] for side in PHONE_BODY)
    cards, pov_cards, inserts, starts = [], [], [], {}
    start = 0
    for shot in doc["shots"]:
        if "chapter" in shot:
            starts.setdefault(shot["chapter"], start)
        motions = _phone_motions(shot, doc["fps"], phone)
        for i, insert in enumerate(shot.get("inserts", [])):
            item = {"at": start + insert["at"], "frames": insert["frames"]}
            if "text" in insert:
                item["text"] = insert["text"]
            if insert["type"] == "chapter_card":
                cards.append(item)
                continue
            if insert["type"] == "pov_card":
                pov_cards.append({**item, "still": item["at"] + item["frames"]})
                continue
            item["type"] = insert["type"]
            if i in motions:
                item["motion"] = motions[i]
            if "image" in insert:
                image = (source.parent / insert["image"]).resolve()
                if not image.is_file():
                    raise ValueError(f"{shot['id']}: insert image does not exist: {image}")
                item["image"] = str(image)
            inserts.append(item)
        start += shot["frames"]

    frames_dir = Path(frames_dir).resolve()
    chapters = [{"id": c["id"], "title": c.get("pov", c.get("title")), "start_frame": starts[c["id"]]}
                for c in doc.get("chapters", [])]
    props = {
        "frames": str(frames_dir), "frame_ext": _frame_extension(frames_dir, start),
        "fps": doc["fps"], "total_frames": start, "chapters": chapters, "cards": cards, "pov_cards": pov_cards,
        "inserts": inserts,
        "audio": str(Path(audio).resolve()) if audio else None,
    }
    out = Path(out)
    out.write_text(json.dumps(props, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return out
