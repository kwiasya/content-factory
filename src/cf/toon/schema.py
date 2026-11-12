"""Validators for ``cf-rig/1`` and ``cf-episode/1`` against the Deadprint tokens (``docs/toon.md``).

``check_path`` loads an episode (file, or a Video folder with ``toon/episode.json``, or a folder
with ``episode.json``), its rigs and the style, and returns ``Findings``: problems fail, warnings do not.
"""

from __future__ import annotations

import json
import re
import wave
from dataclasses import dataclass, field
from itertools import pairwise
from pathlib import Path
from typing import Any

from cf.toon import SCHEMAS, tokens

ASPECTS = {"9x16": "portrait", "16x9": "landscape"}
SLUG = re.compile(r"^[a-z0-9-]+$")
REGISTERS = ("flat", "splash")
TRANSITIONS = ("cut", "ink_wipe", "panel_slide", "halftone_dither", "spot_flash")
TRANSITION_TIMING = {"ink_wipe": "ink_wipe", "spot_flash": "flash"}
MOVE_FIELDS = {
    "push": ("at_f", "dur_f", "to_zoom"),
    "pan": ("at_f", "dur_f", "to_x", "to_y"),
    "whip": ("at_f",),
    "snap_zoom": ("at_f",),
    "shake": ("at_f",),
}
MOVE_TIMING = {"whip": "whip", "snap_zoom": "snap_zoom", "shake": "shake"}
PLANES = ("sky", "far", "mid", "stage", "fg")
ACTOR_PLANES = ("stage", "mid", "fg")
LOCATION_SHAPES = ("rect", "ellipse", "path")
SCENE_KEY_FILLS = ("sky", "haze")
CARD_KINDS = ("title", "label", "count", "rule")
CARD_OUT = ("cut", "peel")
CARD_ANCHORS = ("world", "screen")
BEATS = (None, "punchline")
FACE_SETS = {"eyes": "eyes", "brows": "brows", "mouth": "mouths"}

RIG_KEYS = {"schema", "id", "kind", "height_H", "palette", "views", "poses", "defaults"}
RIG_KINDS = ("civilian", "hero", "threat")
RIG_SHAPES = ("capsule", "bean", "rect", "ellipse", "wedge", "path")
RIG_LINES = ("outer", "inner", "prop", "none")
RIG_FILLS = ("skin", "skin.shade", "hair", "cast", "paper", "paper_shade", "ink", "ink_soft", "eye_white")
LEAD_FILLS = ("cast", "paper", "ink", "ink_soft", "skin", "skin.shade", "hair", "eye_white")
SLOT_SETS = ("eyes", "brows", "mouths", "hands")
POSE_KEYS = ("rot", "scale", "dx", "dy")
DEFAULT_SETS = {"eyes": "eyes", "brows": "brows", "mouth": "mouths", "hands": "hands"}
STILL_MAX_F = 150
VO_RATE = 48000
VOICE_ENGINES = ("chatterbox",)
VOICE_RANGES = {"exaggeration": (0, 2), "cfg_weight": (0, 1), "temperature": (0.05, 2)}
VOICE_KEYS = {"engine", "prompt", "seed", *VOICE_RANGES}


class EpisodeError(ValueError):
    """The episode or a rig file cannot be read at all."""


@dataclass
class Findings:
    problems: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass
class Loaded:
    path: Path
    episode: dict
    rigs: dict[str, dict]
    problems: list[str]


def _num(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _int(x: Any) -> bool:
    return isinstance(x, int) and not isinstance(x, bool)


def episode_path(path: Path | str) -> Path:
    path = Path(path)
    if path.is_dir():
        for candidate in (path / "toon" / "episode.json", path / "episode.json"):
            if candidate.is_file():
                return candidate
        raise EpisodeError(f"{path}: no toon/episode.json or episode.json")
    return path


def read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise EpisodeError(f"{path}: not found") from None
    except json.JSONDecodeError as e:
        raise EpisodeError(f"{path}: not JSON ({e})") from None


def load(path: Path | str) -> Loaded:
    path = episode_path(path)
    ep = read_json(path)
    if not isinstance(ep, dict):
        raise EpisodeError(f"{path}: not a JSON object")
    rigs: dict[str, dict] = {}
    problems: list[str] = []
    cast = ep.get("cast")
    if isinstance(cast, dict):
        for cid, entry in cast.items():
            rig_ref = entry.get("rig") if isinstance(entry, dict) else None
            if voice_only(entry):
                continue
            if not isinstance(rig_ref, str):
                problems.append(f"cast.{cid}: rig path missing")
                continue
            try:
                rig = read_json(path.parent / rig_ref)
            except EpisodeError as e:
                problems.append(f"cast.{cid}: {e}")
                continue
            if isinstance(rig, dict):
                rigs[cid] = rig
            else:
                problems.append(f"cast.{cid}: rig is not a JSON object")
    return Loaded(path, ep, rigs, problems)


def voice_only(entry: Any) -> bool:
    return isinstance(entry, dict) and "rig" in entry and entry["rig"] is None


def check_path(path: Path | str, style: dict | None = None) -> Findings:
    style = style if style is not None else tokens.load_style()
    loaded = load(path)
    out = Findings(list(loaded.problems), [])
    for cid, rig in loaded.rigs.items():
        f = validate_rig(rig, style)
        out.problems += [f"rig {cid}: {p}" for p in f.problems]
        out.warnings += [f"rig {cid}: {w}" for w in f.warnings]
    f = validate_episode(loaded.episode, style, loaded.rigs, base=loaded.path.parent)
    out.problems += f.problems
    out.warnings += f.warnings
    return out


def validate_rig(d: dict, style: dict) -> Findings:
    v: list[str] = []
    w: list[str] = []
    dp = style["deadprint"]
    char = dp["character"]
    cpal = dp["color"]["character_palette"]
    for key in sorted(set(d) - RIG_KEYS):
        v.append(f"unknown key {key}")
    if d.get("schema") != SCHEMAS["rig"]:
        v.append(f"schema {d.get('schema')!r}, want {SCHEMAS['rig']}")
    if not isinstance(d.get("id"), str) or not SLUG.match(d.get("id") or ""):
        v.append(f"id {d.get('id')!r} is not a slug [a-z0-9-]+")
    kind = d.get("kind")
    heights = char["heights_H"]
    if kind not in RIG_KINDS:
        v.append(f"kind {kind!r} not in {'|'.join(RIG_KINDS)}")
    elif not _num(d.get("height_H")):
        v.append("height_H missing")
    elif kind == "threat":
        if d["height_H"] < heights["threat_min"]:
            v.append(f"height_H {d['height_H']} below heights_H.threat_min {heights['threat_min']}")
    elif d["height_H"] != heights[kind]:
        v.append(f"height_H {d['height_H']} != heights_H.{kind} {heights[kind]}")

    palette = d.get("palette") if isinstance(d.get("palette"), dict) else {}
    if not isinstance(d.get("palette"), dict):
        v.append("palette missing")
    skins = {t["name"]: t for t in cpal["skin"]}
    if palette.get("skin") not in skins:
        v.append(f"palette.skin {palette.get('skin')!r} not in {sorted(skins)}")
    elif skins[palette["skin"]].get("status") == "proposed":
        w.append(f"palette.skin {palette['skin']} is proposed (prove it at the style-frame gate)")
    hair = palette.get("hair")
    if hair is not None and hair not in cpal["hair"]:
        v.append(f"palette.hair {hair!r} not in {sorted(cpal['hair'])}")
    elif hair is not None and cpal["hair"][hair].get("status") == "proposed":
        w.append(f"palette.hair {hair} is proposed (prove it at the style-frame gate)")
    for name in palette.get("costume") or []:
        if name not in cpal["civilian_costume"]:
            v.append(f"palette.costume {name!r} not in civilian_costume")
    cast_ink = palette.get("cast_ink")
    if cast_ink is not None and cast_ink not in dp["color"]["cast_ink_names"]:
        v.append(f"palette.cast_ink {cast_ink!r} not in {dp['color']['cast_ink_names']}")

    views = d.get("views") if isinstance(d.get("views"), dict) else {}
    if not views:
        v.append("views missing")
    all_parts: set[str] = set()
    for vname, view in views.items():
        if vname not in char["views"]:
            v.append(f"view {vname} not in {char['views']}")
        v += _check_view(vname, view, style, palette, all_parts)

    poses = d.get("poses") if isinstance(d.get("poses"), dict) else {}
    for pname, pose in poses.items():
        if not isinstance(pose, dict):
            v.append(f"pose {pname}: not an object")
            continue
        for part, xf in pose.items():
            if part not in all_parts:
                v.append(f"pose {pname}: unknown part {part}")
            for key in (xf if isinstance(xf, dict) else {}):
                if key not in POSE_KEYS:
                    v.append(f"pose {pname}.{part}: unknown key {key} (only {', '.join(POSE_KEYS)})")

    defaults = d.get("defaults") if isinstance(d.get("defaults"), dict) else {}
    if defaults.get("view") not in views:
        v.append(f"defaults.view {defaults.get('view')!r} not in the rig's views")
    if defaults.get("pose") not in poses:
        v.append(f"defaults.pose {defaults.get('pose')!r} not in the rig's poses")
    for key, set_name in DEFAULT_SETS.items():
        if defaults.get(key) not in face_set(style, set_name):
            v.append(f"defaults.{key}: {defaults.get(key)!r} not in {set_name}")
    return Findings(v, w)


def _check_view(vname: str, view: Any, style: dict, palette: dict, all_parts: set[str]) -> list[str]:
    v: list[str] = []
    if not isinstance(view, dict) or not isinstance(view.get("parts"), list):
        return [f"view {vname}: parts missing"]
    parents: dict[str, Any] = {}
    for part in view["parts"]:
        pid = part.get("id")
        where = f"{vname}.{pid}"
        if pid in parents:
            v.append(f"view {vname}: duplicate part id {pid}")
        parents[pid] = part.get("parent")
        shape = part.get("shape") if isinstance(part.get("shape"), dict) else {}
        if shape.get("type") not in RIG_SHAPES:
            v.append(f"{where}: shape type {shape.get('type')!r} not in {'|'.join(RIG_SHAPES)}")
        if part.get("line") not in RIG_LINES:
            v.append(f"{where}: line {part.get('line')!r} not in {'|'.join(RIG_LINES)}")
        if not (isinstance(part.get("pivot"), list) and len(part["pivot"]) == 2 and all(map(_num, part["pivot"]))):
            v.append(f"{where}: pivot must be [x, y]")
        fill = part.get("fill")
        if not isinstance(fill, str) or (fill not in RIG_FILLS and not fill.startswith("costume.")):
            v.append(f"{where}: fill {fill!r} is not a rig fill token")
            continue
        if palette.get("cast_ink") and fill not in LEAD_FILLS:
            v.append(f"{where}: fill {fill} is not allowed on a lead ({', '.join(LEAD_FILLS)})")
            continue
        try:
            tokens.color(style, fill, rig_palette=palette)
        except tokens.TokenError as e:
            v.append(f"{where}: fill {fill}: {e}")
    all_parts.update(p for p in parents if isinstance(p, str))
    roots = [p for p, parent in parents.items() if parent is None]
    if len(roots) != 1:
        v.append(f"view {vname}: {len(roots)} root parts, want one")
    for pid, parent in parents.items():
        if parent is not None and parent not in parents:
            v.append(f"{vname}.{pid}: parent {parent} not found")
    reported: set[str] = set()
    for pid in parents:
        seen: list[str] = []
        cur = pid
        while cur is not None and cur in parents:
            if cur in seen:
                loop = frozenset(seen[seen.index(cur):])
                if not reported & loop:
                    v.append(f"view {vname}: parent cycle through {', '.join(sorted(loop))}")
                    reported |= loop
                break
            seen.append(cur)
            cur = parents[cur]
    for sname, slot in (view.get("slots") or {}).items():
        if slot.get("part") not in parents:
            v.append(f"view {vname} slot {sname}: part {slot.get('part')!r} not found")
        if slot.get("set") not in SLOT_SETS:
            v.append(f"view {vname} slot {sname}: unknown set {slot.get('set')!r}")
    box = view.get("face_box")
    if not (isinstance(box, list) and len(box) == 4 and all(map(_num, box))):
        v.append(f"view {vname}: face_box must be [u, v, w, h]")
    return v


def face_set(style: dict, set_name: str) -> list[str]:
    char = style["deadprint"]["character"]
    if set_name == "mouths":
        return char["mouths"]["lip_sync"] + char["mouths"]["acting"]
    return char["sets"][set_name]


def episode_aspects(ep: dict) -> list[str]:
    return [a for a in ep.get("aspects") or [] if a in ASPECTS]


def iter_shots(ep: dict) -> list[tuple[dict, dict]]:
    return [(scene, shot) for scene in ep.get("scenes") or [] for shot in scene.get("shots") or []]


def record_frames(ep: dict) -> dict[str, int]:
    record = ep.get("record") or {}
    out: dict[str, int] = {}
    cursor = 0
    for _, shot in iter_shots(ep):
        start = record.get(shot["id"], cursor)
        out[shot["id"]] = start
        cursor = start + shot["dur_f"]
    return out


def caption_lines(text: str, max_chars: int) -> list[str]:
    lines: list[str] = []
    cur = ""
    for word in text.split():
        if cur and len(cur) + 1 + len(word) > max_chars:
            lines.append(cur)
            cur = word
        else:
            cur = f"{cur} {word}" if cur else word
    if cur:
        lines.append(cur)
    return lines


def key_span(text: str, key: str) -> tuple[int, int] | None:
    if not key:
        return None
    for m in re.finditer(r"\S+", text):
        word = m.group()
        lead, end = 0, len(word)
        while lead < end and not word[lead].isalnum():
            lead += 1
        while end > lead and not word[end - 1].isalnum():
            end -= 1
        if word[lead:end] == key:
            return m.start() + lead, m.start() + end
    return None


def transition_gap(tid: str, prev_id: str, prev_end: int, cut: int) -> str | None:
    if prev_end == cut:
        return None
    return f"{tid}: {prev_id} ends at {prev_end}, not at the cut {cut}; a transition needs adjacent shots"


def caption_aspects(caption: dict, ep: dict) -> list[str]:
    return list(caption.get("aspects") or episode_aspects(ep))


def card_words(card: dict) -> int:
    return len(str(card.get("header") or "").split()) + len(str(card.get("body") or "").split())


def transition_dur(style: dict, transition: dict) -> int:
    if "dur_f" in transition:
        return transition["dur_f"]
    return tokens.timing(style, TRANSITION_TIMING[transition["kind"]])


def move_end(style: dict, move: dict) -> int:
    if move["kind"] in MOVE_TIMING:
        return move["at_f"] + tokens.timing(style, MOVE_TIMING[move["kind"]])
    return move["at_f"] + move["dur_f"]


def _strings(x: Any, path: str):
    if isinstance(x, str):
        yield path, x
    elif isinstance(x, dict):
        for k, val in x.items():
            yield from _strings(val, f"{path}.{k}" if path else str(k))
    elif isinstance(x, list):
        for i, val in enumerate(x):
            yield from _strings(val, f"{path}[{i}]")


def validate_episode(d: dict, style: dict, rigs: dict[str, dict], *, base: Path | None = None) -> Findings:
    v: list[str] = []
    w: list[str] = []
    dp = style["deadprint"]
    canvas_fps = style["canvas"]["fps"]

    if d.get("schema") != SCHEMAS["episode"]:
        v.append(f"schema {d.get('schema')!r}, want {SCHEMAS['episode']}")
    if not isinstance(d.get("id"), str) or not SLUG.match(d["id"]):
        v.append(f"id {d.get('id')!r} is not a slug [a-z0-9-]+")
    if d.get("format") != "cartoon":
        v.append(f"format {d.get('format')!r}, want cartoon")
    if d.get("fps") != canvas_fps:
        v.append(f"fps {d.get('fps')} != style fps {canvas_fps}")
    aspects = d.get("aspects")
    if not isinstance(aspects, list) or not aspects:
        v.append("aspects: want a non-empty list")
        aspects = []
    for a in aspects:
        if a not in ASPECTS:
            v.append(f"aspects: unknown aspect {a!r} (have {', '.join(ASPECTS)})")
    if len(set(aspects)) != len(aspects):
        v.append("aspects: duplicates")
    aspects = episode_aspects(d)
    fps = d.get("fps") if _int(d.get("fps")) and d.get("fps") > 0 else canvas_fps

    cast = d.get("cast") if isinstance(d.get("cast"), dict) else {}
    if not isinstance(d.get("cast"), dict):
        v.append("cast missing")
    for cid, entry in cast.items():
        v += _check_voice(cid, entry.get("voice") if isinstance(entry, dict) else None, base)
    by_ink: dict[str, list[str]] = {}
    for cid in cast:
        ink = ((rigs.get(cid) or {}).get("palette") or {}).get("cast_ink")
        if ink:
            by_ink.setdefault(ink, []).append(cid)
    for ink, members in by_ink.items():
        if len(members) > 1:
            v.append(f"cast ink {ink} shared by {', '.join(members)}")

    locations = d.get("locations") if isinstance(d.get("locations"), dict) else {}
    scenes = d.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        v.append("scenes: want a non-empty list")
        return Findings(v, w)
    for scene in scenes:
        if not isinstance(scene, dict) or not isinstance(scene.get("shots"), list) or not scene["shots"]:
            v.append(f"scene {scene.get('id') if isinstance(scene, dict) else scene!r}: shots missing")
            return Findings(v, w)
        for shot in scene["shots"]:
            if not isinstance(shot, dict) or not isinstance(shot.get("id"), str) or not _int(shot.get("dur_f")):
                v.append(f"scene {scene.get('id')}: every shot needs a string id and an int dur_f")
                return Findings(v, w)

    keys = dp["scene_keys"]
    scene_ids: set[str] = set()
    for scene in scenes:
        sc = scene.get("id")
        if sc in scene_ids:
            v.append(f"duplicate scene id {sc}")
        scene_ids.add(sc)
        if scene.get("location") not in locations:
            v.append(f"{sc}: unknown location {scene.get('location')!r}")
        if scene.get("register") not in REGISTERS:
            v.append(f"{sc}: register {scene.get('register')!r} not in {'|'.join(REGISTERS)}")
        key = scene.get("key")
        if key not in keys:
            v.append(f"{sc}: scene key {key!r} not in scene_keys ({', '.join(keys)})")
        elif key == "power":
            if scene.get("register") != "splash":
                v.append(f"{sc}: scene key power needs register splash")
            tint = scene.get("tint_ink")
            if tint not in cast or not ((rigs.get(tint) or {}).get("palette") or {}).get("cast_ink"):
                v.append(f"{sc}: scene key power needs tint_ink naming a cast member with a cast ink")
    v += _check_locations(locations, scenes, style)

    shot_ids: list[str] = []
    for _, shot in iter_shots(d):
        if shot["id"] in shot_ids:
            v.append(f"duplicate shot id {shot['id']}")
        if not SLUG.match(shot["id"]):
            v.append(f"shot id {shot['id']!r} is not a slug [a-z0-9-]+")
        shot_ids.append(shot["id"])
        if shot["dur_f"] <= 0:
            v.append(f"{shot['id']}: dur_f {shot['dur_f']} must be > 0")

    record = d.get("record")
    if record is not None:
        if not isinstance(record, dict) or not all(_int(x) and x >= 0 for x in record.values()):
            v.append("record: want {shot id: record_f >= 0}")
            record = {}
        for sid in record:
            if sid not in shot_ids:
                v.append(f"record: unknown shot {sid}")
        cursor = 0
        prev = None
        for _, shot in iter_shots(d):
            start = record.get(shot["id"], cursor)
            if start < cursor:
                v.append(f"record: {shot['id']} at {start} overlaps {prev} (ends {cursor})")
            cursor = start + shot["dur_f"]
            prev = shot["id"]
    sl = d.get("slice")
    if sl is not None:
        if not isinstance(sl, list) or not sl:
            v.append("slice: want a non-empty list of shot ids")
        else:
            for sid in sl:
                if sid not in shot_ids:
                    v.append(f"slice: unknown shot {sid}")
    try:
        starts = record_frames(dict(d, record=record if isinstance(record, dict) else None))
    except (TypeError, KeyError):
        starts = {}
    duration = max((starts.get(s["id"], 0) + s["dur_f"] for _, s in iter_shots(d)), default=0)

    caption_spans: dict[str, list[tuple[int, int, str]]] = {a: [] for a in aspects}
    card_spans: list[tuple[int, int, str]] = []
    flash_at: tuple[str, int] | None = None
    prev: tuple[str, int] | None = None
    for index, (_, shot) in enumerate(iter_shots(d)):
        sid = shot["id"]
        start = starts.get(sid, 0)
        live = not isinstance(sl, list) or not sl or sid in sl
        try:
            v += _check_transition(shot, index, start, style, fps, flash_at, prev, live)
            prev = (sid, start + shot["dur_f"]) if live else None
            t = shot.get("transition_in") or {}
            if t.get("kind") == "spot_flash":
                flash_at = (sid, start)
            v += _check_camera(shot, aspects, style)
            v += _check_actors(shot, cast, rigs, style)
            v += _check_spot_inks(shot, rigs, style)
            v += _check_lines(shot, cast, base, fps, w)
            v += _check_sfx(shot, base)
            v += _check_captions_and_cards(shot, d, style, start, duration, caption_spans, card_spans)
            v += _check_beat(shot, aspects, style)
        except (KeyError, TypeError, ValueError, AttributeError, tokens.TokenError) as e:
            v.append(f"{sid}: malformed shot ({type(e).__name__}: {e})")
        for a in aspects:
            preset = ASPECTS[a]
            pace = style["pacing"]["shot_s"].get(preset)
            if pace and shot["dur_f"] > 0:
                secs = shot["dur_f"] / fps
                if not pace["min"] <= secs <= pace["max"]:
                    w.append(f"{sid} {a}: {secs:.1f} s outside pacing.shot_s.{preset} "
                             f"[{pace['min']}, {pace['max']}]")

    for a, spans in caption_spans.items():
        spans.sort()
        for (s0, e0, c0), (s1, e1, c1) in pairwise(spans):
            if s1 < e0:
                v.append(f"{c0} and {c1} overlap in {a}")
        for cs, ce, cid in spans:
            for ks, ke, kid in card_spans:
                if cs < ke and ks < ce:
                    v.append(f"{cid} overlaps card {kid} in {a} (one text source at a time)")

    v += _check_music(d, base, duration)
    for path, text in _strings(d, ""):
        if "!" in text:
            v.append(f"{path}: exclamation mark '!' is not allowed")
        lowered = text.lower()
        for word in tokens.HYPE_WORDS:
            if word.lower() in lowered:
                w.append(f"{path}: hype word {word!r}")
    return Findings(v, w)


def _check_locations(locations: dict, scenes: list, style: dict) -> list[str]:
    v: list[str] = []
    for lid, loc in locations.items():
        size = loc.get("size") if isinstance(loc, dict) else None
        if not (isinstance(size, list) and len(size) == 2 and all(_num(x) and x > 0 for x in size)):
            v.append(f"location {lid}: size must be [w, h]")
        planes = loc.get("planes") if isinstance(loc, dict) and isinstance(loc.get("planes"), dict) else {}
        scene_keys = [s.get("key") for s in scenes if isinstance(s, dict) and s.get("location") == lid]
        for plane, shapes in planes.items():
            if plane not in PLANES:
                v.append(f"location {lid}: unknown plane {plane}")
            for i, shape in enumerate(shapes or []):
                where = f"location {lid}.{plane}[{i}]"
                if shape.get("type") not in LOCATION_SHAPES:
                    v.append(f"{where}: shape type {shape.get('type')!r} not in {'|'.join(LOCATION_SHAPES)}")
                fill = shape.get("fill")
                if fill == "sky":
                    continue
                try:
                    if fill == "haze":
                        for key in scene_keys:
                            tokens.color(style, fill, scene_key=key)
                    elif fill in tokens.NEUTRALS and fill != "ink" or str(fill).startswith("civilian."):
                        tokens.color(style, fill)
                    else:
                        raise tokens.TokenError(f"{fill!r} is not a world fill (sky, haze, paper, "
                                                "paper_shade, ink_soft, civilian.<name>)")
                except tokens.TokenError as e:
                    v.append(f"{where}: {e}")
    return v


def _check_transition(shot: dict, index: int, start: int, style: dict, fps: int,
                      flash_at: tuple[str, int] | None, prev: tuple[str, int] | None, live: bool) -> list[str]:
    v: list[str] = []
    sid = shot["id"]
    t = shot.get("transition_in") or {"kind": "cut"}
    kind = t.get("kind")
    if kind not in TRANSITIONS:
        return [f"{sid}: unknown transition {kind!r} (have {', '.join(TRANSITIONS)})"]
    if index == 0 and kind != "cut":
        v.append(f"{sid}: the first shot's transition_in must be cut, got {kind}")
    if kind != "cut" and prev is not None and live:
        gap = transition_gap(f"t-{sid}", prev[0], prev[1], start)
        if gap:
            v.append(gap)
    if kind in ("panel_slide", "halftone_dither") and "dur_f" not in t:
        v.append(f"{sid}: {kind} needs dur_f")
    if "dur_f" in t and not (_int(t["dur_f"]) and t["dur_f"] > 0):
        v.append(f"{sid}: transition dur_f must be an int > 0")
    if "chip" in t and kind != "panel_slide":
        v.append(f"{sid}: only panel_slide carries a chip")
    if kind == "spot_flash" and flash_at is not None:
        gap = tokens.timing(style, "flash_min_gap_s") * fps
        if start - flash_at[1] < gap:
            v.append(f"{sid}: spot_flash {start - flash_at[1]} frames after the one at {flash_at[0]} "
                     f"(min {gap:g})")
    return v


def _check_camera(shot: dict, aspects: list[str], style: dict) -> list[str]:
    v: list[str] = []
    sid = shot["id"]
    camera = shot.get("camera") if isinstance(shot.get("camera"), dict) else {}
    for a in aspects:
        cam = camera.get(a)
        if not isinstance(cam, dict):
            v.append(f"{sid}: camera missing for {a}")
            continue
        if not all(_num(cam.get(k)) for k in ("x", "y", "zoom")) or cam["zoom"] <= 0:
            v.append(f"{sid}: camera {a} needs numeric x, y and zoom > 0")
            continue
        move = cam.get("move")
        if move is None:
            continue
        if isinstance(move, list):
            v.append(f"{sid}: camera {a}: one move per shot per aspect (got a list of {len(move)})")
            continue
        kind = move.get("kind") if isinstance(move, dict) else None
        if kind not in MOVE_FIELDS:
            v.append(f"{sid}: camera {a}: unknown move {kind!r}")
            continue
        missing = [f for f in MOVE_FIELDS[kind] if not _num(move.get(f))]
        if missing:
            v.append(f"{sid}: camera {a} {kind} needs {', '.join(missing)}")
            continue
        if kind == "push":
            lo, hi = tokens.timing(style, "push_pct")
            pct = (move["to_zoom"] / cam["zoom"] - 1) * 100
            if not lo <= abs(pct) <= hi:
                v.append(f"{sid}: camera {a} push {abs(pct):.1f} % outside push_pct [{lo}, {hi}]")
        if kind in ("push", "pan") and move["dur_f"] <= 0:
            v.append(f"{sid}: camera {a} {kind} dur_f must be > 0")
        end = move_end(style, move)
        if move["at_f"] < 0 or end > shot["dur_f"]:
            v.append(f"{sid}: camera {a} {kind} at_f {move['at_f']} ends at {end}, "
                     f"past the shot end ({shot['dur_f']})")
    return v


def _check_face(face: Any, where: str, style: dict) -> list[str]:
    v: list[str] = []
    for key, value in (face or {}).items():
        if key not in FACE_SETS:
            v.append(f"{where}: unknown face key {key}")
        elif value not in face_set(style, FACE_SETS[key]):
            v.append(f"{where}: face {key} {value!r} not in {FACE_SETS[key]}")
    return v


def _check_actors(shot: dict, cast: dict, rigs: dict, style: dict) -> list[str]:
    v: list[str] = []
    sid = shot["id"]
    for i, actor in enumerate(shot.get("actors") or []):
        where = f"{sid}.actors[{i}]"
        cid = actor.get("cast")
        if cid not in cast:
            v.append(f"{where}: unknown cast {cid!r}")
            continue
        if voice_only(cast[cid]):
            v.append(f"{where}: cast {cid} has no rig (voice only) and cannot act")
            continue
        if actor.get("plane", "stage") not in ACTOR_PLANES:
            v.append(f"{where}: plane {actor.get('plane')!r} not in {'|'.join(ACTOR_PLANES)}")
        if not all(_num(actor.get(k)) for k in ("x", "y")):
            v.append(f"{where}: needs numeric x and y")
        if not _num(actor.get("scale", 1.0)) or actor.get("scale", 1.0) <= 0:
            v.append(f"{where}: scale must be > 0")
        rig = rigs.get(cid)
        if rig is None:
            continue
        states = [("", actor)] + [(f".keys[{k}]", key) for k, key in enumerate(actor.get("keys") or [])]
        for suffix, state in states:
            if "view" in state and state["view"] not in (rig.get("views") or {}):
                v.append(f"{where}{suffix}: view {state['view']!r} not in rig {cid} views")
            if "pose" in state and state["pose"] not in (rig.get("poses") or {}):
                v.append(f"{where}{suffix}: pose {state['pose']!r} not in rig {cid} poses")
            v += _check_face(state.get("face"), f"{where}{suffix}", style)
        last = -1
        for k, key in enumerate(actor.get("keys") or []):
            at = key.get("at_f")
            if not _int(at) or not 0 <= at < shot["dur_f"]:
                v.append(f"{where}.keys[{k}]: at_f {at!r} outside the shot")
            elif at < last:
                v.append(f"{where}.keys[{k}]: keys must be sorted by at_f")
            else:
                last = at
    return v


def _check_spot_inks(shot: dict, rigs: dict, style: dict) -> list[str]:
    limits = style["deadprint"]["color"]["spot_inks"]
    sid = shot["id"]
    cast_inks = {((rigs.get(a.get("cast")) or {}).get("palette") or {}).get("cast_ink")
                 for a in shot.get("actors") or []} - {None}
    print_inks = {x.get("ink") for x in (shot.get("captions") or []) + (shot.get("cards") or [])}
    print_inks &= set(style["deadprint"]["color"]["semantic"])
    v: list[str] = []
    if len(cast_inks) > limits["cast_max_per_shot"]:
        v.append(f"{sid}: {len(cast_inks)} cast inks (max {limits['cast_max_per_shot']})")
    if len(print_inks) > limits["print_max_per_shot"]:
        v.append(f"{sid}: {len(print_inks)} semantic inks in captions and cards "
                 f"(max {limits['print_max_per_shot']})")
    if len(cast_inks) + len(print_inks) > limits["total_max_per_shot"]:
        v.append(f"{sid}: {len(cast_inks) + len(print_inks)} spot inks (max {limits['total_max_per_shot']})")
    return v


def _check_file(ref: Any, where: str, base: Path | None) -> list[str]:
    if not isinstance(ref, str) or not ref:
        return [f"{where}: file missing"]
    if base is not None and not (base / ref).is_file():
        return [f"{where}: file {ref} not found"]
    return []


def _check_voice(cid: str, voice: Any, base: Path | None) -> list[str]:
    where = f"cast.{cid}.voice"
    if voice is None:
        return []
    if not isinstance(voice, dict):
        return [f"{where}: want null or an object"]
    v = [f"{where}: unknown key {key}" for key in sorted(set(voice) - VOICE_KEYS)]
    if voice.get("engine", "chatterbox") not in VOICE_ENGINES:
        v.append(f"{where}: engine {voice['engine']!r} not in {'|'.join(VOICE_ENGINES)}")
    for key, (lo, hi) in VOICE_RANGES.items():
        if key in voice and not (_num(voice[key]) and lo <= voice[key] <= hi):
            v.append(f"{where}: {key} {voice[key]!r} outside [{lo}, {hi}]")
    if "seed" in voice and not _int(voice["seed"]):
        v.append(f"{where}: seed {voice['seed']!r} is not an int")
    if voice.get("prompt") is not None:
        v += _check_file(voice["prompt"], f"{where}.prompt", base)
    return v


def _check_vo(ref: str, where: str, dur_f: Any, fps: int, base: Path | None) -> list[str]:
    if base is None or not _int(dur_f):
        return []
    try:
        with wave.open(str(base / ref), "rb") as wav:
            rate, frames = wav.getframerate(), wav.getnframes()
    except (wave.Error, EOFError, OSError) as e:
        return [f"{where}: {ref} is not a PCM WAV ({e or type(e).__name__})"]
    if rate != VO_RATE:
        return [f"{where}: {ref} is {rate} Hz, want {VO_RATE}"]
    want = dur_f * VO_RATE / fps
    if frames != want:
        return [f"{where}: {ref} has {frames} samples, dur_f {dur_f} needs {want:g} at {VO_RATE} Hz"]
    return []


def _check_lines(shot: dict, cast: dict, base: Path | None, fps: int, warnings: list[str]) -> list[str]:
    v: list[str] = []
    sid = shot["id"]
    for n, line in enumerate(shot.get("lines") or [], 1):
        where = f"{sid}.l{n}"
        if line.get("cast") not in cast:
            v.append(f"{where}: unknown cast {line.get('cast')!r}")
        if not isinstance(line.get("text"), str) or not line["text"].strip():
            v.append(f"{where}: text missing")
        if not (_int(line.get("at_f")) and _int(line.get("dur_f")) and line["at_f"] >= 0 and line["dur_f"] > 0):
            v.append(f"{where}: needs int at_f >= 0 and dur_f > 0")
        if line.get("vo") is None:
            warnings.append(f"{where}: no vo (nothing placed on the VO track)")
        else:
            found = _check_file(line["vo"], f"{where} vo", base)
            v += found or _check_vo(line["vo"], f"{where} vo", line.get("dur_f"), fps, base)
    return v


def _check_sfx(shot: dict, base: Path | None) -> list[str]:
    v: list[str] = []
    sid = shot["id"]
    for n, sfx in enumerate(shot.get("sfx") or [], 1):
        where = f"{sid}.sfx{n}"
        v += _check_file(sfx.get("file"), where, base)
        if not _int(sfx.get("at_f")) or not 0 <= sfx["at_f"] < shot["dur_f"]:
            v.append(f"{where}: at_f outside the shot")
        if not _num(sfx.get("db")):
            v.append(f"{where}: db missing")
    return v


def _check_music(d: dict, base: Path | None, duration: int) -> list[str]:
    v: list[str] = []
    for n, m in enumerate(d.get("music") or [], 1):
        where = f"music m{n}"
        v += _check_file(m.get("file"), where, base)
        if not (_int(m.get("record_f")) and _int(m.get("dur_f")) and m["record_f"] >= 0 and m["dur_f"] > 0):
            v.append(f"{where}: needs int record_f >= 0 and dur_f > 0")
        elif m["record_f"] + m["dur_f"] > duration:
            v.append(f"{where}: runs past the episode end ({m['record_f'] + m['dur_f']} > {duration})")
        if not _num(m.get("db")):
            v.append(f"{where}: db missing")
        for key in ("fade_in_f", "fade_out_f"):
            if key in m and not (_int(m[key]) and m[key] >= 0):
                v.append(f"{where}: {key} must be an int >= 0")
    return v


def _check_captions_and_cards(shot: dict, ep: dict, style: dict, start: int, duration: int,
                              caption_spans: dict, card_spans: list) -> list[str]:
    v: list[str] = []
    sid = shot["id"]
    dp = style["deadprint"]
    cap_tok = dp["type"]["caption"]
    semantic = dp["color"]["semantic"]
    for n, c in enumerate(shot.get("captions") or [], 1):
        cid = f"{sid}.c{n}"
        text = c.get("text") or ""
        words = text.split()
        if not 1 <= len(words) <= cap_tok["max_words"]:
            v.append(f"{cid}: {len(words)} words (1 to {cap_tok['max_words']})")
        lines = caption_lines(text, cap_tok["max_chars_line"])
        for line in lines:
            if len(line) > cap_tok["max_chars_line"]:
                v.append(f"{cid}: line {line!r} is {len(line)} chars (max {cap_tok['max_chars_line']})")
        if len(lines) > cap_tok["max_lines"]:
            v.append(f"{cid}: {len(lines)} lines (max {cap_tok['max_lines']})")
        if text != text.upper():
            v.append(f"{cid}: caption text must be all caps")
        if not isinstance(c.get("key"), str) or key_span(text, c["key"]) is None:
            v.append(f"{cid}: key {c.get('key')!r} is not one of its words")
        if c.get("ink") not in semantic:
            v.append(f"{cid}: ink {c.get('ink')!r} is not a semantic ink ({', '.join(semantic)})")
        at, dur = c.get("at_f"), c.get("dur_f")
        if not (_int(at) and _int(dur) and at >= 0 and dur > 0):
            v.append(f"{cid}: needs int at_f >= 0 and dur_f > 0")
            continue
        hold = tokens.caption_hold(style, len(words))
        if dur < hold:
            v.append(f"{cid}: dur_f {dur} below the caption hold {hold}")
        if dur > STILL_MAX_F:
            v.append(f"{cid}: dur_f {dur} over {STILL_MAX_F} frames, the most a PNG still lays "
                     "(docs/resolve-rules.md)")
        if at >= shot["dur_f"]:
            v.append(f"{cid}: at_f {at} starts after the shot end ({shot['dur_f']})")
        if start + at + dur > duration:
            v.append(f"{cid}: runs past the episode end ({start + at + dur} > {duration})")
        for a in caption_aspects(c, ep):
            if a not in caption_spans:
                v.append(f"{cid}: aspect {a!r} is not an episode aspect")
            else:
                caption_spans[a].append((start + at, start + at + dur, cid))
    shot_cards: list[tuple[int, int, str]] = []
    for n, k in enumerate(shot.get("cards") or [], 1):
        kid = f"{sid}.k{n}"
        if k.get("kind") not in CARD_KINDS:
            v.append(f"{kid}: kind {k.get('kind')!r} not in {'|'.join(CARD_KINDS)}")
        if k.get("out", "cut") not in CARD_OUT:
            v.append(f"{kid}: out {k.get('out')!r} not in {'|'.join(CARD_OUT)}")
        if k.get("anchor", "screen") not in CARD_ANCHORS:
            v.append(f"{kid}: anchor {k.get('anchor')!r} not in {'|'.join(CARD_ANCHORS)}")
        if not isinstance(k.get("header"), str) or not k["header"].strip():
            v.append(f"{kid}: header missing")
        body = k.get("body")
        if body is not None and (not isinstance(body, str)
                                 or (any(ch.isalpha() for ch in body) and body == body.upper())):
            v.append(f"{kid}: body must be sentence case, not all caps")
        ink = k.get("ink")
        if tokens.is_fill_only(style, ink):
            v.append(f"{kid}: ink {ink} is fill only, never a slab")
        elif ink not in semantic:
            v.append(f"{kid}: ink {ink!r} is not a semantic ink ({', '.join(semantic)})")
        at, dur = k.get("at_f"), k.get("dur_f")
        if not (_int(at) and _int(dur) and at >= 0 and dur > 0):
            v.append(f"{kid}: needs int at_f >= 0 and dur_f > 0")
            continue
        hold = tokens.card_hold(style, card_words(k))
        if dur < hold:
            v.append(f"{kid}: dur_f {dur} below the card hold {hold}")
        if at + dur > shot["dur_f"]:
            v.append(f"{kid}: ends at {at + dur}, past the shot end ({shot['dur_f']})")
        card_spans.append((start + at, start + at + dur, kid))
        shot_cards.append((at, at + dur, kid))
    shot_cards.sort()
    for (_, e0, k0), (s1, _, k1) in pairwise(shot_cards):
        if s1 < e0:
            v.append(f"{k0} and {k1} overlap")
    return v


def _check_beat(shot: dict, aspects: list[str], style: dict) -> list[str]:
    sid = shot["id"]
    beat = shot.get("beat")
    if beat not in BEATS:
        return [f"{sid}: beat {beat!r} not in null|punchline"]
    if beat != "punchline":
        return []
    v: list[str] = []
    hold = tokens.timing(style, "deadpan_hold_min")
    ends = [x["at_f"] + x["dur_f"] for kind in ("lines", "captions", "cards") for x in shot.get(kind) or []]
    tail = max(ends, default=0)
    if shot["dur_f"] - tail < hold:
        v.append(f"{sid}: punchline deadpan hold {shot['dur_f'] - tail} frames after the last text (min {hold})")
    for a in aspects:
        move = ((shot.get("camera") or {}).get(a) or {}).get("move")
        if isinstance(move, dict) and move.get("kind") in MOVE_FIELDS and move_end(style, move) > tail:
            v.append(f"{sid}: camera {a} {move['kind']} moves inside the deadpan hold")
    return v
