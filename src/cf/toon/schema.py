"""Validators for ``cf-rig/1`` and ``cf-episode/1`` against the Deadprint tokens (``docs/toon.md``).

``check_path`` loads an episode (file, or a Video folder with ``toon/episode.json``, or a folder
with ``episode.json``), its rigs and the style, and returns ``Findings``: problems fail, warnings do not.
"""

from __future__ import annotations

import copy
import json
import re
import unicodedata
import wave
from dataclasses import dataclass, field
from itertools import pairwise
from pathlib import Path
from typing import Any

from cf.toon import SCHEMAS, rigcheck, tokens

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
LOCATION_KEYS = {"size", "palette", "planes"}
SCENE_KEY_FILLS = ("sky", "haze")
POWER_ONLY = ("tint", "key_deg")
PURE = ("#000000", "#FFFFFF")
HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")
COUNT_NUMBER = re.compile(r"^[0-9][0-9,.:]*$")
ZERO_WIDTH = {"\u200b", "\u200c", "\u200d", "\u2060", "\ufeff"}
CARD_TEXT = ("header", "body", "chip", "foot")
CHIP_KINDS = ("rule", "title")
FOOT_KINDS = ("rule",)
CARD_KINDS = ("title", "label", "count", "rule")
CARD_OUT = ("cut", "peel")
CARD_ANCHORS = ("world", "screen")
BEATS = (None, "punchline")
FACE_SETS = {"eyes": "eyes", "brows": "brows", "mouth": "mouths", "gaze": "gaze", "hands": "hands"}

RIG_KEYS = {"schema", "id", "kind", "height_H", "palette", "views", "poses", "defaults", "contact", "cycles"}
RIG_KINDS = ("civilian", "hero", "threat", "animal", "prop")
RIG_SHAPES = ("capsule", "bean", "rect", "ellipse", "wedge", "path", "poly")
RIG_LINES = ("outer", "inner", "prop", "none")
PROP_LINES = ("prop", "none")
RIG_FILLS = ("skin", "skin.shade", "hair", "cast", "cast.dark", "paper", "paper_shade", "ink", "ink_soft", "eye_white")
LEAD_FILLS = ("cast", "cast.dark", "paper", "ink", "ink_soft", "skin", "skin.shade", "hair", "eye_white")
PART_DIRS = ("up", "down", "center")
PART_ROLES = ("head", "torso")
SHADE_RANGE = (0, 2)
FACE_KEYS = {"part": None, "eyes": 2, "eye_wh": 2, "pupil_r": None, "brow_y": None, "brow_wh": 2, "mouth": 2,
             "mouth_scale": None}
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
    elif kind == "prop":
        if "height_H" in d:
            v.append("a prop rig has no height_H")
    elif not _num(d.get("height_H")):
        v.append(f"{kind} rig: height_H missing")
    elif kind == "animal":
        if d["height_H"] <= 0:
            v.append(f"animal rig: height_H {d['height_H']} must be > 0")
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
        v += _check_view(vname, view, style, palette, all_parts, kind)
    if not v and kind in RIG_KINDS:
        v += rigcheck.check_units(d)
    v += _check_rig_extras(d, style, poses_of(d))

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


def poses_of(d: dict) -> dict:
    return d.get("poses") if isinstance(d.get("poses"), dict) else {}


def _check_rig_extras(d: dict, style: dict, poses: dict) -> list[str]:
    v: list[str] = []
    contact = d.get("contact")
    if contact is not None and not (isinstance(contact, list) and len(contact) == 2
                                    and all(_num(x) and x > 0 for x in contact)):
        v.append(f"contact {contact!r} must be [rx, ry] u, both > 0")
    cycles = d.get("cycles")
    if cycles is None:
        return v
    if not isinstance(cycles, dict):
        return v + ["cycles: want {name: {period_f, poses, stride_u}}"]
    step = style["deadprint"]["steps"]["character"]
    for name, cyc in cycles.items():
        where = f"cycle {name}"
        if not isinstance(cyc, dict) or not isinstance(cyc.get("poses"), list) or not cyc["poses"]:
            v.append(f"{where}: needs a non-empty poses list")
            continue
        for pose in cyc["poses"]:
            if pose not in poses:
                v.append(f"{where}: pose {pose!r} not in the rig's poses")
        period = cyc.get("period_f")
        unit = step * len(cyc["poses"])
        if not (_int(period) and period > 0 and period % unit == 0):
            v.append(f"{where}: period_f {period!r} must be a multiple of steps.character x poses ({unit})")
        if not _num(cyc.get("stride_u")) or cyc["stride_u"] < 0:
            v.append(f"{where}: stride_u must be a number >= 0")
    return v


def _check_shape(where: str, shape: dict) -> list[str]:
    kind = shape.get("type")
    if kind not in RIG_SHAPES:
        return [f"{where}: shape type {kind!r} not in {'|'.join(RIG_SHAPES)}"]
    if kind == "poly":
        pts = shape.get("pts")
        if not (isinstance(pts, list) and len(pts) >= 3
                and all(isinstance(p, list) and len(p) == 2 and all(map(_num, p)) for p in pts)):
            return [f"{where}: poly needs pts, at least 3 points [x, y]"]
        if not (_num(shape.get("r", 0)) and shape.get("r", 0) >= 0):
            return [f"{where}: poly r must be >= 0"]
        return []
    if kind == "path":
        try:
            rigcheck.path_points(shape.get("d") if isinstance(shape.get("d"), str) else "")
        except rigcheck.RigShapeError as e:
            return [f"{where}: path {e}"]
        return []
    if kind == "rect" and "r" in shape and not (_num(shape["r"]) and shape["r"] >= 0):
        return [f"{where}: rect r {shape['r']!r} must be >= 0"]
    return []


def _check_face_slot(vname: str, view: dict, parts: dict, kind: Any, style: dict) -> list[str]:
    face = view.get("face")
    if kind == "prop":
        return [f"view {vname}: a prop rig has no face"] if face is not None else []
    if not isinstance(face, dict):
        return [f"view {vname}: face missing"]
    v: list[str] = []
    where = f"view {vname} face"
    for key in sorted(set(face) - set(FACE_KEYS)):
        v.append(f"{where}: unknown key {key}")
    part = parts.get(face.get("part"))
    if not isinstance(part, dict) or part.get("role") != "head":
        v.append(f"{where}: part {face.get('part')} is not the view's head part (role head)")
    for key, n in FACE_KEYS.items():
        val = face.get(key)
        if key in ("part", "eyes"):
            continue
        if n is None and not _num(val):
            v.append(f"{where}: {key} must be a number")
        elif n is not None and not (isinstance(val, list) and len(val) == n and all(map(_num, val))):
            v.append(f"{where}: {key} must be {'[w, h]' if key.endswith('_wh') else '[x, y]'}")
    eyes = face.get("eyes")
    if not (isinstance(eyes, list) and len(eyes) == 2):
        v.append(f"{where}: eyes must be two [x, y] points")
    else:
        for eye in eyes:
            if eye is None:
                if vname != "profile":
                    v.append(f"{where}: an eye may be null only in the profile view")
            elif not (isinstance(eye, list) and len(eye) == 2 and all(map(_num, eye))):
                v.append(f"{where}: eye {eye!r} must be [x, y] or null")
        if eyes == [None, None]:
            v.append(f"{where}: at least one eye")
    max_w = style["deadprint"]["character"]["mouth_max_w_u"]
    scale = face.get("mouth_scale")
    if _num(scale) and not 0 < scale * max_w <= max_w:
        v.append(f"{where}: mouth_scale {scale} draws the widest mouth at {scale * max_w:g} u "
                 f"(mouth_max_w_u {max_w})")
    return v


def _check_view(vname: str, view: Any, style: dict, palette: dict, all_parts: set[str], kind: Any) -> list[str]:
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
        v += _check_shape(where, shape)
        if part.get("line") not in RIG_LINES:
            v.append(f"{where}: line {part.get('line')!r} not in {'|'.join(RIG_LINES)}")
        elif kind == "prop" and part["line"] not in PROP_LINES:
            v.append(f"{where}: line {part['line']} on a prop rig (only {'|'.join(PROP_LINES)})")
        if part.get("dir") not in PART_DIRS:
            v.append(f"{where}: dir {part.get('dir')!r} not in {'|'.join(PART_DIRS)}")
        if "rot" in part and not _num(part["rot"]):
            v.append(f"{where}: rot must be a number (degrees)")
        if "shade" in part and not (_num(part["shade"]) and SHADE_RANGE[0] <= part["shade"] <= SHADE_RANGE[1]):
            v.append(f"{where}: shade {part['shade']!r} outside {list(SHADE_RANGE)}")
        if "role" in part and part["role"] not in PART_ROLES:
            v.append(f"{where}: role {part['role']!r} not in {'|'.join(PART_ROLES)}")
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
    roles = [p.get("role") for p in view["parts"]]
    heads, torsos = roles.count("head"), roles.count("torso")
    if kind != "prop" and heads != 1:
        v.append(f"view {vname}: {heads} head parts (role head), want one")
    if torsos > 1:
        v.append(f"view {vname}: {torsos} torso parts (role torso), want at most one")
    by_id = {p.get("id"): p for p in view["parts"]}
    v += _check_face_slot(vname, view, by_id, kind, style)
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
    char = style["deadprint"]["character"]
    for sname, slot in (view.get("slots") or {}).items():
        where = f"view {vname} slot {sname}"
        if slot.get("part") not in parents:
            v.append(f"{where}: part {slot.get('part')!r} not found")
        if slot.get("set") != "hands":
            v.append(f"{where}: set {slot.get('set')!r}; slots are hands only (eyes, brows and mouth are the face)")
            continue
        if slot.get("style") not in char["hand_styles"]:
            v.append(f"{where}: style {slot.get('style')!r} not in {'|'.join(char['hand_styles'])}")
        if not (_num(slot.get("size_u")) and slot["size_u"] > 0):
            v.append(f"{where}: size_u must be > 0")
        if not (isinstance(slot.get("at"), list) and len(slot["at"]) == 2 and all(map(_num, slot["at"]))):
            v.append(f"{where}: at must be [x, y]")
        fill = slot.get("fill")
        try:
            if not isinstance(fill, str) or (fill not in RIG_FILLS and not fill.startswith("costume.")):
                raise tokens.TokenError(f"{fill!r} is not a rig fill token")
            tokens.color(style, fill, rig_palette=palette)
        except tokens.TokenError as e:
            v.append(f"{where}: fill {fill}: {e}")
    box = view.get("face_box")
    if kind != "prop" and not (isinstance(box, list) and len(box) == 4 and all(map(_num, box))):
        v.append(f"view {vname}: face_box must be [u, v, w, h] in the head part's frame")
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


def normalize_text(text: str) -> str:
    out = []
    for ch in text:
        if ch in ZERO_WIDTH:
            continue
        out.append(" " if ch in "\t\n" or unicodedata.category(ch) in ("Zs", "Zl", "Zp") else ch)
    return re.sub(" +", " ", unicodedata.normalize("NFC", "".join(out))).strip()


def _text_fields(ep: dict):
    for _, shot in iter_shots(ep):
        if not isinstance(shot, dict):
            continue
        sid = shot.get("id")
        for n, c in enumerate(shot.get("captions") or [], 1):
            for f in ("text", "key"):
                yield f"{sid}.c{n}", c, f
        for n, k in enumerate(shot.get("cards") or [], 1):
            for f in CARD_TEXT:
                yield f"{sid}.k{n}", k, f
        for n, ln in enumerate(shot.get("lines") or [], 1):
            yield f"{sid}.l{n}", ln, "text"


def normalize_episode(ep: dict) -> tuple[dict, list[str]]:
    out = copy.deepcopy(ep)
    changed: list[str] = []
    try:
        fields = list(_text_fields(out))
    except (AttributeError, TypeError):
        return out, changed
    for where, item, f in fields:
        if isinstance(item, dict) and isinstance(item.get(f), str):
            clean = normalize_text(item[f])
            if clean != item[f]:
                changed.append(f"{where}.{f}")
                item[f] = clean
    return out, changed


def _control_chars(ep: dict) -> list[str]:
    v: list[str] = []
    try:
        fields = list(_text_fields(ep))
    except (AttributeError, TypeError):
        return v
    for where, item, f in fields:
        text = item.get(f) if isinstance(item, dict) else None
        if isinstance(text, str):
            bad = sorted({f"U+{ord(ch):04X}" for ch in text if unicodedata.category(ch) in ("Cc", "Cf")})
            if bad:
                v.append(f"{where}: {f} has control or format characters {', '.join(bad)}")
    return v


def load_locations(ep: dict, base: Path | None) -> tuple[dict, list[str]]:
    raw = ep.get("locations") if isinstance(ep.get("locations"), dict) else {}
    out: dict[str, Any] = {}
    v: list[str] = []
    for lid, loc in raw.items():
        if not isinstance(loc, str):
            out[lid] = loc
            continue
        if base is None:
            v.append(f"location {lid}: file {loc} needs the episode folder")
            continue
        try:
            data = read_json(base / loc)
        except EpisodeError as e:
            v.append(f"location {lid}: file {loc} not found or unreadable ({e})")
            continue
        if not isinstance(data, dict):
            v.append(f"location {lid}: file {loc} is not a JSON object")
            continue
        out[lid] = data
    return out, v


def deadpan_from_f(shot: dict) -> int | None:
    if shot.get("beat") != "punchline":
        return None
    ends = [x["at_f"] + x["dur_f"] for kind in ("lines", "captions", "cards") for x in shot.get(kind) or []]
    return max(ends, default=0)


def splash_rim(scene: dict, style: dict) -> str | None:
    if scene.get("register") != "splash":
        return None
    return scene.get("rim_ink", style["deadprint"]["splash"]["rim_ink"])


def flash_ink(t: dict, cast: dict, rigs: dict, style: dict) -> tuple[str, str] | None:
    """The spot_flash ink as ("print", semantic name) or ("cast", cast ink name); None when it names neither."""
    ink = t.get("ink")
    if not isinstance(ink, str):
        return None
    if ink.startswith("cast:"):
        cid = ink.split(":", 1)[1]
        name = ((rigs.get(cid) or {}).get("palette") or {}).get("cast_ink") if cid in cast else None
        return ("cast", name) if name else None
    return ("print", ink) if ink in style["deadprint"]["color"]["semantic"] else None


def validate_episode(d: dict, style: dict, rigs: dict[str, dict], *, base: Path | None = None) -> Findings:
    v: list[str] = []
    w: list[str] = []
    dp = style["deadprint"]
    canvas_fps = style["canvas"]["fps"]
    d, changed = normalize_episode(d)
    w += [f"{field}: text normalised (Unicode NFC, one plain space, no zero-width characters)" for field in changed]
    v += _control_chars(d)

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

    locations, loc_problems = load_locations(d, base)
    v += loc_problems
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
        if scene.get("register") == "splash":
            if scene.get("location") is not None:
                v.append(f"{sc}: a splash scene draws a burst, not a plate: want location null, "
                         f"got {scene.get('location')!r}")
            rim = scene.get("rim_ink")
            if rim is not None and rim not in dp["color"]["semantic"]:
                v.append(f"{sc}: rim_ink {rim!r} is not a semantic ink ({', '.join(dp['color']['semantic'])})")
        else:
            if scene.get("location") not in locations:
                v.append(f"{sc}: unknown location {scene.get('location')!r}")
            if "rim_ink" in scene:
                v.append(f"{sc}: rim_ink is only for a splash scene")
        if scene.get("key") != "power":
            for f in POWER_ONLY:
                if f in scene:
                    v.append(f"{sc}: {f} is only for the power key")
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
            lo, hi = keys["power"]["tint_range"]
            if "tint" in scene and not (_num(scene["tint"]) and lo <= scene["tint"] <= hi):
                v.append(f"{sc}: tint {scene['tint']!r} outside scene_keys.power.tint_range [{lo}, {hi}]")
            if "key_deg" in scene and not _num(scene["key_deg"]):
                v.append(f"{sc}: key_deg must be a number (compass bearing, 0 = from the top)")
    v += _check_locations(locations, scenes, style)
    w += _check_sky_stops(scenes, style)
    v += _check_splash_exits(scenes)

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
    for index, (scene, shot) in enumerate(iter_shots(d)):
        sid = shot["id"]
        start = starts.get(sid, 0)
        live = not isinstance(sl, list) or not sl or sid in sl
        try:
            v += _check_transition(shot, index, start, style, fps, flash_at, prev, live, cast, rigs)
            prev = (sid, start + shot["dur_f"]) if live else None
            t = shot.get("transition_in") or {}
            if t.get("kind") == "spot_flash":
                flash_at = (sid, start)
            extra = [flash_ink(t, cast, rigs, style)] if t.get("kind") == "spot_flash" else []
            rim = splash_rim(scene, style)
            if rim in dp["color"]["semantic"]:
                extra.append(("print", rim))
            v += _check_camera(shot, aspects, style)
            v += _check_actors(shot, cast, rigs, style, w)
            v += _check_speaking_heads(shot, aspects, style)
            v += _check_spot_inks(shot, rigs, style, [x for x in extra if x])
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


def world_color(style: dict, hex_: str, plane: str, scene_key: str) -> str:
    dp = style["deadprint"]
    key = dp["scene_keys"][scene_key]
    out = tokens.mix(hex_, key["haze"], dp["planes"][plane]["haze"]) if "haze" in key else hex_
    tint = key.get("tint")
    return tokens.mix(out, tint[0], tint[1]) if tint else out


def _check_world_palette(lid: str, loc: dict, scene_keys: list, style: dict) -> list[str]:
    v: list[str] = []
    color_ = style["deadprint"]["color"]
    palette = loc.get("palette")
    if palette is None:
        return v
    if not isinstance(palette, dict):
        return [f"location {lid}: palette must be {{name: \"#RRGGBB\"}}"]
    for name, hex_ in palette.items():
        if not isinstance(hex_, str) or not HEX.match(hex_):
            v.append(f"location {lid}: palette.{name} {hex_!r} is not #RRGGBB")
        elif hex_.upper() in PURE:
            v.append(f"location {lid}: palette.{name} is {hex_.upper()}; pure black and white never appear")
    planes = loc.get("planes") if isinstance(loc.get("planes"), dict) else {}
    for plane, shapes in planes.items():
        if plane not in PLANES:
            continue
        limit_name = "sky_chroma_max" if plane == "sky" else "world_chroma_max"
        for i, shape in enumerate(shapes or []):
            fill = shape.get("fill") if isinstance(shape, dict) else None
            name = fill.split(".", 1)[1] if isinstance(fill, str) and fill.startswith("world.") else None
            hex_ = palette.get(name) if name else None
            if not isinstance(hex_, str) or not HEX.match(hex_):
                continue
            for key in dict.fromkeys(scene_keys):
                if key not in style["deadprint"]["scene_keys"]:
                    continue
                out = world_color(style, hex_, plane, key)
                chroma = tokens.oklch(out)[1]
                if chroma > color_[limit_name]:
                    v.append(f"location {lid}.{plane}[{i}]: {fill} {hex_} is {out} on the {plane} plane under {key}, "
                             f"OKLCH chroma {chroma:.3f} over {limit_name} {color_[limit_name]}")
    return v


def _check_sky_stops(scenes: list, style: dict) -> list[str]:
    w: list[str] = []
    dp = style["deadprint"]
    limit = dp["color"]["sky_chroma_max"]
    used = dict.fromkeys(s.get("key") for s in scenes if isinstance(s, dict) and s.get("location") is not None)
    for key in used:
        sky = (dp["scene_keys"].get(key) or {}).get("sky") if isinstance(key, str) else None
        for i, stop in enumerate(sky or []):
            out = world_color(style, stop, "sky", key)
            chroma = tokens.oklch(out)[1]
            if chroma > limit:
                w.append(f"scene key {key}: sky[{i}] {stop} is {out} after the tint, OKLCH chroma {chroma:.3f} "
                         f"over sky_chroma_max {limit} (a problem after the style-frame gate)")
    return w


def _check_locations(locations: dict, scenes: list, style: dict) -> list[str]:
    v: list[str] = []
    for lid, loc in locations.items():
        if not isinstance(loc, dict):
            v.append(f"location {lid}: want an object or a path to a location file")
            continue
        for key in sorted(set(loc) - LOCATION_KEYS):
            v.append(f"location {lid}: unknown key {key}")
        size = loc.get("size")
        if not (isinstance(size, list) and len(size) == 2 and all(_num(x) and x > 0 for x in size)):
            v.append(f"location {lid}: size must be [w, h]")
        planes = loc.get("planes") if isinstance(loc.get("planes"), dict) else {}
        scene_keys = [s.get("key") for s in scenes if isinstance(s, dict) and s.get("location") == lid]
        palette = loc.get("palette") if isinstance(loc.get("palette"), dict) else {}
        v += _check_world_palette(lid, loc, scene_keys, style)
        for plane, shapes in planes.items():
            if plane not in PLANES:
                v.append(f"location {lid}: unknown plane {plane}")
            for i, shape in enumerate(shapes or []):
                where = f"location {lid}.{plane}[{i}]"
                if shape.get("type") not in LOCATION_SHAPES:
                    v.append(f"{where}: shape type {shape.get('type')!r} not in {'|'.join(LOCATION_SHAPES)}")
                if "r" in shape and not (_num(shape["r"]) and shape["r"] >= 0):
                    v.append(f"{where}: r {shape['r']!r} must be >= 0")
                if "opacity" in shape and not (_num(shape["opacity"]) and 0 <= shape["opacity"] <= 1):
                    v.append(f"{where}: opacity {shape['opacity']!r} outside [0, 1]")
                if "blur" in shape and not (_num(shape["blur"]) and shape["blur"] >= 0):
                    v.append(f"{where}: blur {shape['blur']!r} must be >= 0 px")
                fill = shape.get("fill")
                if fill == "sky":
                    continue
                try:
                    if isinstance(fill, str) and fill.startswith("world."):
                        tokens.color(style, fill, location_palette=palette)
                    elif fill == "haze":
                        for key in scene_keys:
                            tokens.color(style, fill, scene_key=key)
                    elif fill in tokens.NEUTRALS and fill != "ink" or str(fill).startswith("civilian."):
                        tokens.color(style, fill)
                    else:
                        raise tokens.TokenError(f"{fill!r} is not a world fill (sky, haze, paper, "
                                                "paper_shade, ink_soft, civilian.<name>, world.<palette name>)")
                except tokens.TokenError as e:
                    v.append(f"{where}: {e}")
    return v


def _check_splash_exits(scenes: list) -> list[str]:
    v: list[str] = []
    for scene, nxt in pairwise(scenes):
        if scene.get("register") != "splash":
            continue
        first = nxt["shots"][0]
        kind = (first.get("transition_in") or {"kind": "cut"}).get("kind")
        if kind != "cut":
            v.append(f"{first['id']}: the Shot after the Splash scene {scene.get('id')} must enter with cut, got {kind}")
        if nxt.get("register") != "flat":
            v.append(f"{first['id']}: the Shot after the Splash scene {scene.get('id')} must be in a flat scene "
                     f"({nxt.get('id')} is {nxt.get('register')})")
    if scenes and scenes[-1].get("register") == "splash":
        v.append(f"the episode ends in the Splash scene {scenes[-1].get('id')}; Splash ends on a cut back to Flat")
    return v


def _check_transition(shot: dict, index: int, start: int, style: dict, fps: int,
                      flash_at: tuple[str, int] | None, prev: tuple[str, int] | None, live: bool,
                      cast: dict, rigs: dict) -> list[str]:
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
    if kind == "spot_flash":
        if t.get("ink") is None:
            v.append(f"{sid}: spot_flash needs an ink (a semantic ink or cast:<id>)")
        elif flash_ink(t, cast, rigs, style) is None:
            v.append(f"{sid}: spot_flash ink {t['ink']!r} is neither a semantic ink nor cast:<id> of a cast member "
                     "with a cast ink")
    elif "ink" in t:
        v.append(f"{sid}: only spot_flash carries an ink")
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


def _track_keys(actor: dict, field_: str) -> list[dict]:
    return [k for k in actor.get("keys") or [] if _int(k.get("at_f")) and _num(k.get(field_))]


def track(actor: dict, field_: str, f: float) -> float:
    """The engine's ``track`` (``steps.ts``): the base value until the first key, linear between keys, then the last."""
    pts = _track_keys(actor, field_)
    if not pts or f < pts[0]["at_f"]:
        return actor[field_]
    for a, b in zip(pts[::-1], [None, *pts[::-1]][:-1], strict=True):
        if f < a["at_f"]:
            continue
        if b is None:
            return a[field_]
        return a[field_] + (b[field_] - a[field_]) * (f - a["at_f"]) / (b["at_f"] - a["at_f"])
    return actor[field_]


def _worst_speed(actor: dict, start: int, end: int, want: float) -> tuple[float, int, int]:
    cuts = sorted({start, end, *(k["at_f"] for k in _track_keys(actor, "x") if start < k["at_f"] < end)})
    worst = None
    for a, b in pairwise(cuts):
        speed = abs(track(actor, "x", b - 1e-6) - track(actor, "x", a)) / (b - a)
        if worst is None or abs(speed - want) > abs(worst[0] - want):
            worst = (speed, a, b)
    return worst


def _check_cycles(where: str, actor: dict, rig: dict, shot: dict, style: dict, warnings: list[str]) -> list[str]:
    v: list[str] = []
    cycles = actor.get("cycles")
    if cycles is None:
        return v
    if not isinstance(cycles, list):
        return [f"{where}: cycles must be a list of {{name, at_f, dur_f}}"]
    rig_cycles = rig.get("cycles") if isinstance(rig.get("cycles"), dict) else {}
    end = -1
    for c, cyc in enumerate(cycles):
        cw = f"{where}.cycles[{c}]"
        name = cyc.get("name") if isinstance(cyc, dict) else None
        at, dur = (cyc.get("at_f"), cyc.get("dur_f")) if isinstance(cyc, dict) else (None, None)
        if name not in rig_cycles:
            v.append(f"{cw}: cycle {name!r} not in rig {actor.get('cast')} cycles")
        if not (_int(at) and _int(dur) and at >= 0 and dur > 0):
            v.append(f"{cw}: needs int at_f >= 0 and dur_f > 0")
            continue
        if at + dur > shot["dur_f"]:
            v.append(f"{cw}: runs to {at + dur}, outside the shot ({shot['dur_f']})")
        if at < end:
            v.append(f"{cw}: starts at {at} and overlaps the cycle before it (ends {end}); cycles are sorted and apart")
        end = max(end, at + dur)
        if name in rig_cycles and _num(actor.get("x")):
            spec = rig_cycles[name]
            if not (_int(spec.get("period_f")) and spec["period_f"] > 0 and _num(spec.get("stride_u"))):
                continue
            want = spec["stride_u"] * actor.get("scale", 1.0) / spec["period_f"]
            got, a, b = _worst_speed(actor, at, at + dur, want)
            if (want == 0 and got > 1e-9) or (want > 0 and abs(got - want) > 0.2 * want):
                warnings.append(f"{cw}: foot slide: x moves {got:.2f} px/frame from {a} to {b}, cycle {name} walks "
                                f"{want:.2f} (stride_u x scale / period_f, +-20%)")
    return v


def _check_speaking_heads(shot: dict, aspects: list[str], style: dict) -> list[str]:
    v: list[str] = []
    sid = shot["id"]
    mins = style["deadprint"]["character"]["speaking_head_min"]
    speakers = {ln.get("cast") for ln in shot.get("lines") or []
                if _int(ln.get("at_f")) and 0 <= ln["at_f"] < shot["dur_f"]}
    for i, actor in enumerate(shot.get("actors") or []):
        if actor.get("cast") not in speakers or actor.get("plane", "stage") == "fg":
            continue
        for a in aspects:
            preset = ASPECTS[a]
            canvas = style["canvases"][preset]
            ref_h = canvas["height"] * canvas["reference_width"] / canvas["width"]
            cam = (shot.get("camera") or {}).get(a) or {}
            if not _num(cam.get("zoom")) or not _num(actor.get("scale", 1.0)):
                continue
            ratio = 100 * actor.get("scale", 1.0) * cam["zoom"] / ref_h
            if ratio < mins[preset]:
                v.append(f"{sid}.actors[{i}]: {actor['cast']} speaks in {a} but the speaking head is {ratio:.3f} "
                         f"of the frame height (speaking_head_min {mins[preset]:.2f}); reframe")
    return v


def _check_actors(shot: dict, cast: dict, rigs: dict, style: dict, warnings: list[str]) -> list[str]:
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
            if "flip" in state and not isinstance(state["flip"], bool):
                v.append(f"{where}{suffix}: flip must be true or false")
            if suffix and "snap" in state and not isinstance(state["snap"], bool):
                v.append(f"{where}{suffix}: snap must be true or false")
            if suffix and "move_f" in state and not (_int(state["move_f"]) and state["move_f"] >= 0):
                v.append(f"{where}{suffix}: move_f {state['move_f']!r} must be an int >= 0")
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
        v += _check_cycles(where, actor, rig, shot, style, warnings)
    return v


def _check_spot_inks(shot: dict, rigs: dict, style: dict, extra: list[tuple[str, str]]) -> list[str]:
    limits = style["deadprint"]["color"]["spot_inks"]
    sid = shot["id"]
    cast_inks = {((rigs.get(a.get("cast")) or {}).get("palette") or {}).get("cast_ink")
                 for a in shot.get("actors") or []} - {None}
    cast_inks |= {name for layer, name in extra if layer == "cast"}
    print_inks = {x.get("ink") for x in (shot.get("captions") or []) + (shot.get("cards") or [])}
    print_inks |= {name for layer, name in extra if layer == "print"}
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


def _check_vo(ref: str, where: str, dur_f: Any, fps: int, base: Path | None, text: Any = None,
              voice: Any = None) -> list[str]:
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
    if not isinstance(text, str):
        return []
    from cf.toon import vo

    try:
        key = vo.line_key(text, voice, base)
    except (OSError, TypeError, AttributeError):
        return []
    try:
        lines = read_json(base / "vo" / "vo-index.json").get("lines") or {}
    except (EpisodeError, AttributeError):
        lines = {}
    took = next((e.get("key") for e in lines.values() if isinstance(e, dict) and e.get("file") == ref), None)
    if took is None and (m := re.fullmatch(r"vo/[^/]+-([0-9a-f]{8})-\d+f(?:-[0-9a-f]{6})?\.wav", ref)):
        took = m.group(1)
    if isinstance(took, str) and not key.startswith(took):
        return [f"{where}: {ref} was made from another text or voice (take key {took[:8]}, the line's is {key[:8]}): "
                "run python -m cf.toon.vo again"]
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
            voice = cast[line["cast"]].get("voice") if isinstance(cast.get(line.get("cast")), dict) else None
            v += found or _check_vo(line["vo"], f"{where} vo", line.get("dur_f"), fps, base, line.get("text"), voice)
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
        else:
            v += _check_card_header(kid, k, ep, style)
        v += _check_card_extras(kid, k, style)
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


def _check_card_header(kid: str, k: dict, ep: dict, style: dict) -> list[str]:
    v: list[str] = []
    dp = style["deadprint"]
    header = k["header"]
    words = header.split()
    if header != header.upper():
        v.append(f"{kid}: header {header!r} must be all caps (card header strips and slam titles)")
    if k.get("kind") == "title":
        slam = dp["type"]["slam"]
        if not 1 <= len(words) <= slam["max_words"]:
            v.append(f"{kid}: title header has {len(words)} words (1 to {slam['max_words']})")
        for a in episode_aspects(ep):
            limit = slam["max_chars_line"][ASPECTS[a]]
            lines = caption_lines(header, limit)
            for line in lines:
                if len(line) > limit:
                    v.append(f"{kid}: title line {line!r} is {len(line)} chars in {a} "
                             f"(type.slam.max_chars_line {limit})")
            if len(lines) > slam["max_lines"]:
                v.append(f"{kid}: title header takes {len(lines)} lines in {a} (max {slam['max_lines']})")
    elif k.get("kind") == "label":
        limit = dp["mg"]["card"]["label_max_words"]
        if not 1 <= len(words) <= limit:
            v.append(f"{kid}: label header has {len(words)} words (1 to {limit})")
    return v


def _check_card_extras(kid: str, k: dict, style: dict) -> list[str]:
    v: list[str] = []
    card_tok = style["deadprint"]["mg"]["card"]
    kind = k.get("kind")
    icon = k.get("icon")
    if icon is not None and icon not in card_tok["icons"]:
        v.append(f"{kid}: icon {icon!r} not in null|{'|'.join(card_tok['icons'])}")
    if icon is not None and kind != "rule":
        v.append(f"{kid}: only a rule card carries an icon")
    for f, kinds in (("chip", CHIP_KINDS), ("foot", FOOT_KINDS)):
        val = k.get(f)
        if val is None:
            continue
        if kind not in kinds:
            v.append(f"{kid}: a {kind} card carries no {f} (only {', '.join(kinds)})")
        if not isinstance(val, str) or not val:
            v.append(f"{kid}: {f} must be a non-empty string or null")
        elif len(val) > card_tok["chip_max_chars"]:
            v.append(f"{kid}: {f} {val!r} is {len(val)} chars (max {card_tok['chip_max_chars']})")
    number = k.get("number")
    if kind == "count":
        ok = (_int(number) or (isinstance(number, str) and COUNT_NUMBER.match(number)))
        if not ok:
            v.append(f"{kid}: count number {number!r} must be an int or a string of digits and , . :")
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
    timing = style["deadprint"]["timing_f"]
    hold = f"inside the deadpan hold [{tail}, {shot['dur_f']})"
    for i, actor in enumerate(shot.get("actors") or []):
        keys = actor.get("keys") or []
        for k, key in enumerate(keys):
            if not _int(key.get("at_f")):
                continue
            at = key["at_f"]
            where = f"{sid}.actors[{i}].keys[{k}]"
            if key.get("pose") is not None:
                moves = 0 if key.get("snap") is True else (
                    timing["anticipation"] + key.get("move_f", timing["pose_move"]) + timing["overshoot"])
                if at >= tail or at + moves > tail:
                    v.append(f"{where}: pose moves from {at} to {at + moves}, {hold}")
            if any(f in key for f in ("view", "flip", "face")) and at >= tail:
                v.append(f"{where}: changes view, flip or face at {at}, {hold}")
            for f in ("x", "y"):
                if not _num(key.get(f)) or not _num(actor.get(f)):
                    continue
                earlier = [x for x in _track_keys(actor, f) if x["at_f"] < at]
                if not earlier:
                    if key[f] != actor[f] and at >= tail:
                        v.append(f"{where}: {f} jumps at {at}, {hold}")
                elif earlier[-1][f] != key[f] and at > tail:
                    v.append(f"{where}: {f} moves from {earlier[-1]['at_f']} to {at}, {hold}")
        for c, cyc in enumerate(actor.get("cycles") or []):
            if _int(cyc.get("at_f")) and _int(cyc.get("dur_f")) and cyc["at_f"] + cyc["dur_f"] > tail:
                v.append(f"{sid}.actors[{i}].cycles[{c}]: cycle runs to {cyc['at_f'] + cyc['dur_f']}, {hold}")
    return v
