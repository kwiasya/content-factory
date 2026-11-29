"""The narration clock of a narrated episode (``docs/rbx-episode.md``, Narration): voice first, picture after.

``resolve`` lays the episode's narration items (script lines timed by a ``cf-toon-words/1`` file, and meme slots)
end to end and gives every shot its start and length: shot 0 and each shot with a ``cut`` anchor are flexible and
start where the anchor resolves; every other shot keeps its authored ``frames``. ``write`` puts those lengths into
``episode.json`` and the slot cues of ``sound.json``. validate, clock, mix, SRT and cues all call ``resolve``, so
there is no clock file to go stale.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from cf.rbx.episode import format_style
from cf.toon.schema import text_sha, word_key

WORDS_SCHEMA = "cf-toon-words/1"


@dataclass
class Clock:
    shots: dict[str, tuple[int, int, bool]] = field(default_factory=dict)
    lines: dict[str, dict] = field(default_factory=dict)
    slots: dict[str, dict] = field(default_factory=dict)
    end_f: int = 0
    problems: list[str] = field(default_factory=list)


def _read(path: Path, what: str, problems: list[str]) -> dict | None:
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        problems.append(f"narration {what} {path} does not exist")
        return None
    except (OSError, ValueError) as e:
        problems.append(f"narration {what} {path} cannot be read ({e})")
        return None
    if not isinstance(doc, dict):
        problems.append(f"narration {what} {path} is not a JSON object")
        return None
    return doc


def spoken(line: dict) -> str:
    """The text a script line's take says, whose ``text_sha`` the words file records: ``say``, else ``text``."""
    return str(line.get("say", line.get("text", "")))


def words_file(doc: dict, episode_dir: Path) -> Path:
    return Path(episode_dir) / doc["narration"]["words"]


def _line(lid: str, script: dict, words: dict, start: int, tokens: dict, problems: list[str]) -> dict | None:
    entry = words.get(lid)
    if lid not in script:
        problems.append(f"narration line {lid!r} is not in the script")
        return None
    if not isinstance(entry, dict) or not isinstance(entry.get("words"), list) or not entry["words"]:
        problems.append(f"narration line {lid}: the words file has no words for it; align its take")
        return None
    if entry.get("text_sha") != text_sha(spoken(script[lid])):
        problems.append(f"narration line {lid}: the words file is stale (the line's text changed); align its take "
                        f"again")
        return None
    ws = entry["words"]
    src_from = max(0, ws[0]["at_f"] - tokens["pre_roll_f"])
    src_to = ws[-1]["end_f"] + tokens["post_roll_f"]
    shift = start - src_from
    return {"start_f": start, "end_f": start + src_to - src_from, "file": entry.get("file"), "src_from_f": src_from,
            "src_to_f": src_to, "words": [(w["w"], w["at_f"] + shift, w["end_f"] + shift) for w in ws]}


def _anchor(cut: dict, clock: Clock) -> int | None:
    edge = cut.get("edge", "start")
    offset = cut.get("offset_f", 0)
    if "slot" in cut:
        slot = clock.slots.get(cut["slot"])
        if slot is None:
            clock.problems.append(f"cut slot {cut['slot']!r} is not a narration slot")
            return None
        return (slot["end_f"] if edge == "end" else slot["start_f"]) + offset
    line = clock.lines.get(cut["line"])
    if line is None:
        clock.problems.append(f"cut line {cut['line']!r} is not a narration line")
        return None
    if "word" not in cut:
        return (line["end_f"] if edge == "end" else line["start_f"]) + offset
    nth = cut.get("nth", 1)
    hits = [w for w in line["words"] if word_key(w[0]) == word_key(cut["word"])]
    if len(hits) < nth:
        clock.problems.append(f"cut word {cut['word']!r} (nth {nth}) is not in line {cut['line']} "
                              f"({len(hits)} found)")
        return None
    return hits[nth - 1][2 if edge == "end" else 1] + offset


def resolve(doc: dict, episode_dir: Path | str, words_path: Path | str | None = None) -> Clock:
    """The clock of ``doc``'s narration, with the words of ``words_path`` (default: ``narration.words`` under
    ``episode_dir``). Any problem leaves ``shots`` empty."""
    clock = Clock()
    narration = doc["narration"]
    style = format_style(doc["format"])
    tokens = style["narration"]
    min_shot = style["pacing"]["min_shot_f"]
    script_doc = _read(Path(episode_dir) / narration["script"], "script", clock.problems)
    words_doc = _read(Path(words_path) if words_path else words_file(doc, episode_dir), "words file", clock.problems)
    if script_doc is None or words_doc is None:
        return clock
    if words_doc.get("schema") != WORDS_SCHEMA or words_doc.get("fps") != doc["fps"]:
        clock.problems.append(f"narration words file is {words_doc.get('schema')!r} at fps {words_doc.get('fps')!r}; "
                              f"want {WORDS_SCHEMA} at the episode fps {doc['fps']}")
        return clock
    script = {ln["id"]: ln for ln in script_doc.get("lines", []) if isinstance(ln, dict) and "id" in ln}
    words = words_doc.get("lines") if isinstance(words_doc.get("lines"), dict) else {}
    gap = narration.get("gap_f", tokens["gap_f"])
    cursor = narration["lead_in_f"]
    for k, item in enumerate(narration["items"]):
        if k:
            cursor += item.get("gap_before_f", gap)
        if "line" in item:
            line = _line(item["line"], script, words, cursor, tokens, clock.problems)
            if line is None:
                continue
            clock.lines[item["line"]] = line
            cursor = line["end_f"]
        else:
            clock.slots[item["slot"]] = {"start_f": cursor, "end_f": cursor + item["dur_f"], "ref": item["ref"],
                                         "tag": item["tag"], "kind": item.get("kind", "hit")}
            cursor += item["dur_f"]
    clock.end_f = cursor + narration["tail_f"]
    if clock.problems:
        return clock
    shots = doc["shots"]
    flex = []
    for i, shot in enumerate(shots):
        if i == 0:
            flex.append((0, 0))
        elif "cut" in shot:
            at = _anchor(shot["cut"], clock)
            if at is not None:
                flex.append((i, at))
    if clock.problems:
        return clock
    out: dict[str, tuple[int, int, bool]] = {}
    for k, (i, start) in enumerate(flex):
        stop, nxt = (flex[k + 1][0], flex[k + 1][1]) if k + 1 < len(flex) else (len(shots), clock.end_f)
        fixed = shots[i + 1:stop]
        length = nxt - start - sum(s["frames"] for s in fixed)
        if length < min_shot:
            clock.problems.append(f"shots[{i}] {shots[i]['id']}: the narration clock gives it {length} frames, under "
                                  f"min_shot_f {min_shot}; move its cut or the next one")
        out[shots[i]["id"]] = (start, length, True)
        at = start + length
        for s in fixed:
            out[s["id"]] = (at, s["frames"], False)
            at += s["frames"]
    if not clock.problems:
        clock.shots = {s["id"]: out[s["id"]] for s in shots}
    return clock


def in_shot(clock: Clock, frame: int) -> tuple[str, int]:
    """The shot holding episode ``frame`` on the clock, and the frame in that shot."""
    sid, start = max(((sid, s[0]) for sid, s in clock.shots.items() if s[0] <= frame), key=lambda x: x[1])
    return sid, frame - start


def _dump(path: Path, doc: dict) -> None:
    Path(path).write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def words_ref(episode_dir: Path | str, words_path: Path | str) -> str:
    """``words_path`` as ``narration.words`` writes it: relative to the Video folder; ValueError outside it."""
    try:
        return Path(words_path).resolve().relative_to(Path(episode_dir).resolve()).as_posix()
    except ValueError:
        raise ValueError(f"{words_path}: the words file must be inside the Video folder {episode_dir}") from None


def write(doc_path: Path | str, clock: Clock, sound_path: Path | str | None = None, words: str | None = None) -> None:
    """Write the clock's shot lengths into ``doc_path`` (episode.json), with ``words`` (a ``words_ref``) also as
    ``narration.words``, the take the clock was timed by, and, with ``sound_path``, the ``shot`` and ``at`` of each
    cue there that names a narration ``slot``; nothing else changes. The clock has no problems."""
    doc = json.loads(Path(doc_path).read_text(encoding="utf-8"))
    if words is not None:
        doc["narration"]["words"] = words
    for shot in doc["shots"]:
        shot["frames"] = clock.shots[shot["id"]][1]
    _dump(Path(doc_path), doc)
    if sound_path is None:
        return
    sheet = json.loads(Path(sound_path).read_text(encoding="utf-8"))
    for cue in sheet.get("cues") or []:
        slot = clock.slots.get(cue.get("slot")) if isinstance(cue, dict) else None
        if slot is not None:
            cue["shot"], cue["at"] = in_shot(clock, slot["start_f"])
    _dump(Path(sound_path), sheet)
