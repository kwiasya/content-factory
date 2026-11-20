"""``cf-rbx-episode/1``: the episode file of the Roblox family Format and its frozen names (``docs/rbx-episode.md``).

The names below are the contract between the lanes (cast and rig, faces, house, actions, look, title and
inserts, sound): a lane reads them from here and never keeps its own copy. ``check_path`` loads an episode
(a file, or a Video folder holding ``episode.json``) and returns ``Findings``: problems fail, warnings do not.
"""

from __future__ import annotations

import json
import re
import statistics
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from cf.rbx import SCHEMAS

SERIES = ("roblox-family",)
FPS = (30, 60)
LAYOUTS = ("letterbox",)

FAMILY_ROLES = ("big_bro", "lil_bro", "mom", "dad", "grandma")
GUEST_ROLES = ("noob", "c00lkid", "roblox_guest")
ROLES = FAMILY_ROLES + GUEST_ROLES

SKELETON = "bacon_hair"
GLB_ROOT_JOINTS = ("GLTF_created_0_rootJoint", "_rootJoint_5")
BONES = {
    "mixamorig:Hips": "mixamorig:Hips_01_20",
    "mixamorig:Spine": "mixamorig:Spine_02_21",
    "mixamorig:Spine1": "mixamorig:Spine1_03_22",
    "mixamorig:Spine2": "mixamorig:Spine2_04_23",
    "mixamorig:Neck": "mixamorig:Neck_05_24",
    "mixamorig:Head": "mixamorig:Head_06_25",
    "mixamorig:HeadTop_End": "mixamorig:HeadTop_End_07_26",
    "mixamorig:LeftShoulder": "mixamorig:LeftShoulder_08_27",
    "mixamorig:LeftArm": "mixamorig:LeftArm_09_28",
    "mixamorig:LeftForeArm": "mixamorig:LeftForeArm_010_29",
    "mixamorig:LeftHand": "mixamorig:LeftHand_011_30",
    "mixamorig:LeftHandIndex1": "mixamorig:LeftHandIndex1_012_31",
    "mixamorig:LeftHandIndex2": "mixamorig:LeftHandIndex2_013_32",
    "mixamorig:LeftHandIndex3": "mixamorig:LeftHandIndex3_014_33",
    "mixamorig:LeftHandIndex4": "mixamorig:LeftHandIndex4_015_34",
    "mixamorig:RightShoulder": "mixamorig:RightShoulder_016_35",
    "mixamorig:RightArm": "mixamorig:RightArm_017_36",
    "mixamorig:RightForeArm": "mixamorig:RightForeArm_018_37",
    "mixamorig:RightHand": "mixamorig:RightHand_019_38",
    "mixamorig:RightHandIndex1": "mixamorig:RightHandIndex1_020_39",
    "mixamorig:RightHandIndex2": "mixamorig:RightHandIndex2_021_40",
    "mixamorig:RightHandIndex3": "mixamorig:RightHandIndex3_022_41",
    "mixamorig:RightHandIndex4": "mixamorig:RightHandIndex4_00_42",
    "mixamorig:LeftUpLeg": "mixamorig:LeftUpLeg_023_43",
    "mixamorig:LeftLeg": "mixamorig:LeftLeg_024_44",
    "mixamorig:LeftFoot": "mixamorig:LeftFoot_025_45",
    "mixamorig:LeftToeBase": "mixamorig:LeftToeBase_026_46",
    "mixamorig:LeftToe_End": "mixamorig:LeftToe_End_027_47",
    "mixamorig:RightUpLeg": "mixamorig:RightUpLeg_028_48",
    "mixamorig:RightLeg": "mixamorig:RightLeg_029_49",
    "mixamorig:RightFoot": "mixamorig:RightFoot_030_50",
    "mixamorig:RightToeBase": "mixamorig:RightToeBase_031_51",
    "mixamorig:RightToe_End": "mixamorig:RightToe_End_032_52",
}

FACE_KEYS_EP1 = (
    "neutral", "smile", "grin_smug", "side_eye", "suspicious", "shocked", "scream", "cry",
    "angry", "furious", "nervous_sweat", "evil_grin", "void_eyes", "drool", "chewing", "begging",
)
FACE_KEYS = FACE_KEYS_EP1 + (
    "smirk", "sob", "laugh", "wink", "sleepy", "sleeping", "pain", "disgust",
    "confused", "proud", "love", "sick", "dizzy", "blank",
)

SETS = {"house": ("living_room", "kitchen", "bedroom", "bathroom", "hallway", "yard")}
CAMERAS = ("wide", "floor", "face_xcu", "ots", "pov_hands", "doorway")
IMPULSES = ("shake", "snap_zoom")
INSERTS = ("phone_screen", "shatter_card", "day_night", "time_card")
INSERT_TEXT = {"time_card": True, "phone_screen": False}
SOUND_KINDS = ("bed", "hit", "interjection", "stinger")

TITLE_OPENERS = ("POV: ", "When ")
TITLE_EMOJI = ("\U0001F480", "\U0001F62D")
LENGTH_S = (38.0, 45.0)
MEDIAN_SHOT_S = (1.2, 1.8)
OPENING_CAMERA = "face_xcu"

ID = re.compile(r"^[a-z0-9][a-z0-9_-]*$")

EPISODE_KEYS = ({"schema", "series", "title", "fps", "layout", "shots"}, {"notes"})
SHOT_KEYS = ({"id", "set", "room", "camera", "frames", "cast"}, {"impulse", "props", "inserts", "sound", "notes"})
CAST_KEYS = ({"role"}, {"clip", "pose", "faces", "mark", "pos", "facing", "notes"})
FACE_ENTRY_KEYS = ({"key", "at"}, set())
IMPULSE_KEYS = ({"kind", "at"}, set())
PROP_KEYS = ({"id"}, {"mark", "pos", "held_by", "notes"})
INSERT_KEYS = ({"type", "at", "frames"}, {"text", "notes"})
SOUND_KEYS = ({"kind", "at"}, {"role", "hint"})


class EpisodeError(ValueError):
    """The episode file cannot be read at all."""


@dataclass
class Findings:
    problems: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def episode_path(path: Path | str) -> Path:
    path = Path(path)
    if path.is_dir():
        candidate = path / "episode.json"
        if candidate.is_file():
            return candidate
        raise EpisodeError(f"{path}: no episode.json")
    return path


def load(path: Path | str) -> dict:
    path = episode_path(path)
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise EpisodeError(f"{path}: not found") from None
    except json.JSONDecodeError as e:
        raise EpisodeError(f"{path}: not JSON ({e})") from None
    if not isinstance(doc, dict):
        raise EpisodeError(f"{path}: not a JSON object")
    return doc


def check_path(path: Path | str) -> Findings:
    return validate(load(path))


def _int(x: Any) -> bool:
    return isinstance(x, int) and not isinstance(x, bool)


def _num(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _one_of(values) -> str:
    return ", ".join(str(v) for v in values)


class _Check:
    def __init__(self) -> None:
        self.f = Findings()

    def bad(self, where: str, msg: str) -> None:
        self.f.problems.append(f"{where}: {msg}" if where else msg)

    def warn(self, where: str, msg: str) -> None:
        self.f.warnings.append(f"{where}: {msg}" if where else msg)

    def obj(self, d: Any, where: str, keys: tuple[set[str], set[str]]) -> bool:
        if not isinstance(d, dict):
            self.bad(where, f"must be an object, got {type(d).__name__}")
            return False
        required, optional = keys
        for k in sorted(required - d.keys()):
            self.bad(where, f"missing field {k!r}")
        for k in sorted(d.keys() - required - optional):
            self.bad(where, f"unknown field {k!r} (allowed: {_one_of(sorted(required | optional))})")
        return True

    def enum(self, d: dict, key: str, values, where: str) -> bool:
        if key not in d:
            return False
        if d[key] not in values:
            self.bad(where, f"{key} {d[key]!r} is not one of {_one_of(values)}")
            return False
        return True

    def ident(self, d: dict, key: str, where: str) -> bool:
        if key not in d:
            return False
        v = d[key]
        if not isinstance(v, str) or not ID.match(v):
            self.bad(where, f"{key} {v!r} must be a lowercase id (a-z, 0-9, _ and -)")
            return False
        return True

    def frame(self, d: dict, key: str, where: str, frames: int | None, *, end: bool = False) -> bool:
        if key not in d:
            return False
        v = d[key]
        if not _int(v) or v < 0:
            self.bad(where, f"{key} {v!r} must be a whole frame number >= 0")
            return False
        if frames is not None and (v > frames if end else v >= frames):
            self.bad(where, f"{key} {v} is outside the shot's {frames} frames")
            return False
        return True

    def notes(self, d: dict, key: str, where: str) -> None:
        if key in d and not isinstance(d[key], str):
            self.bad(where, f"{key} must be a string")

    def place(self, d: dict, where: str, choices: tuple[str, ...]) -> None:
        given = [k for k in choices if k in d]
        if len(given) != 1:
            self.bad(where, f"give exactly one of {_one_of(choices)}" + (f", got {_one_of(given)}" if given else ""))
        if "mark" in d:
            self.ident(d, "mark", where)
        if "pos" in d:
            p = d["pos"]
            if not (isinstance(p, list) and len(p) == 2 and all(_num(x) for x in p)):
                self.bad(where, f"pos {p!r} must be [x, y] in metres on the room floor")


def validate(doc: dict) -> Findings:
    c = _Check()
    if not c.obj(doc, "", EPISODE_KEYS):
        return c.f
    if "schema" in doc and doc["schema"] != SCHEMAS["episode"]:
        c.bad("", f"schema {doc['schema']!r} must be {SCHEMAS['episode']!r}")
    c.enum(doc, "series", SERIES, "")
    c.enum(doc, "layout", LAYOUTS, "")
    c.notes(doc, "notes", "")
    fps = doc.get("fps")
    fps_ok = c.enum(doc, "fps", FPS, "")
    _title(c, doc.get("title"))
    shots = doc.get("shots")
    if "shots" in doc and not (isinstance(shots, list) and shots):
        c.bad("", "shots must be a non-empty list")
        return c.f
    if not shots:
        return c.f
    seen: set[str] = set()
    lengths: list[int] = []
    for i, shot in enumerate(shots):
        n = _shot(c, shot, i, seen)
        if n is not None:
            lengths.append(n)
    if fps_ok and len(lengths) == len(shots):
        _pacing(c, shots, lengths, fps)
    return c.f


def _title(c: _Check, title: Any) -> None:
    if title is None:
        return
    if not isinstance(title, str) or not title.strip():
        c.bad("", "title must be a non-empty string")
        return
    if "\n" in title or "\r" in title:
        c.bad("", "title must be one line; the title band wraps it")
        return
    if not title.startswith(TITLE_OPENERS):
        c.warn("", f"title {title!r} does not open with {' or '.join(repr(o) for o in TITLE_OPENERS)}")
    if not title.rstrip().endswith(TITLE_EMOJI):
        c.warn("", f"title {title!r} does not end with {' or '.join(TITLE_EMOJI)}")


def _shot(c: _Check, shot: Any, i: int, seen: set[str]) -> int | None:
    sid = shot.get("id") if isinstance(shot, dict) else None
    where = f"shots[{i}]" + (f" {sid}" if isinstance(sid, str) else "")
    if not c.obj(shot, where, SHOT_KEYS):
        return None
    if c.ident(shot, "id", where):
        if sid in seen:
            c.bad(where, f"id {sid!r} is used by an earlier shot")
        seen.add(sid)
    if c.enum(shot, "set", tuple(SETS), where):
        c.enum(shot, "room", SETS[shot["set"]], where)
    c.enum(shot, "camera", CAMERAS, where)
    c.notes(shot, "notes", where)
    frames = shot.get("frames")
    if "frames" in shot and not (_int(frames) and frames > 0):
        c.bad(where, f"frames {frames!r} must be a whole number > 0")
        frames = None
    if "impulse" in shot:
        imp = shot["impulse"]
        w = f"{where} impulse"
        if c.obj(imp, w, IMPULSE_KEYS):
            c.enum(imp, "kind", IMPULSES, w)
            c.frame(imp, "at", w, frames)
    roles = _cast(c, shot.get("cast"), where, frames)
    _props(c, shot.get("props", []), where, roles)
    _inserts(c, shot.get("inserts", []), where, frames)
    _sound(c, shot.get("sound", []), where, frames, roles)
    return frames


def _cast(c: _Check, cast: Any, where: str, frames: int | None) -> set[str]:
    roles: set[str] = set()
    if cast is None:
        return roles
    if not isinstance(cast, list):
        c.bad(where, "cast must be a list")
        return roles
    for j, entry in enumerate(cast):
        w = f"{where} cast[{j}]"
        if not c.obj(entry, w, CAST_KEYS):
            continue
        role = entry.get("role")
        if c.enum(entry, "role", ROLES, w):
            w = f"{where} cast[{j}] {role}"
            if role in roles:
                c.bad(w, "role appears twice in this shot")
            roles.add(role)
        motion = [k for k in ("clip", "pose") if k in entry]
        if len(motion) != 1:
            c.bad(w, "give exactly one of clip, pose" + (", got both" if len(motion) == 2 else ""))
        for k in motion:
            c.ident(entry, k, w)
        c.place(entry, w, ("mark", "pos"))
        if "facing" in entry and not (_num(entry["facing"]) and 0 <= entry["facing"] < 360):
            c.bad(w, f"facing {entry['facing']!r} must be degrees in [0, 360)")
        c.notes(entry, "notes", w)
        if "faces" in entry:
            _faces(c, entry["faces"], w, frames)
        elif role in FAMILY_ROLES:
            c.bad(w, "missing field 'faces' (a family role shows a face key from frame 0)")
    return roles


def _faces(c: _Check, faces: Any, where: str, frames: int | None) -> None:
    if not (isinstance(faces, list) and faces):
        c.bad(where, "faces must be a non-empty list of {key, at}")
        return
    last = -1
    for k, face in enumerate(faces):
        w = f"{where} faces[{k}]"
        if not c.obj(face, w, FACE_ENTRY_KEYS):
            continue
        c.enum(face, "key", FACE_KEYS, w)
        if not c.frame(face, "at", w, frames):
            continue
        at = face["at"]
        if k == 0 and at != 0:
            c.bad(w, f"the first face key must be at frame 0, got {at}")
        if at <= last:
            c.bad(w, f"at {at} must be later than the previous face key's {last}")
        last = at


def _props(c: _Check, props: Any, where: str, roles: set[str]) -> None:
    if not isinstance(props, list):
        c.bad(where, "props must be a list")
        return
    ids: set[str] = set()
    for j, prop in enumerate(props):
        w = f"{where} props[{j}]"
        if not c.obj(prop, w, PROP_KEYS):
            continue
        if c.ident(prop, "id", w):
            if prop["id"] in ids:
                c.bad(w, f"id {prop['id']!r} appears twice in this shot")
            ids.add(prop["id"])
        c.place(prop, w, ("mark", "pos", "held_by"))
        if "held_by" in prop and prop["held_by"] not in roles:
            c.bad(w, f"held_by {prop['held_by']!r} is not in this shot's cast ({_one_of(sorted(roles)) or 'empty'})")
        c.notes(prop, "notes", w)


def _inserts(c: _Check, inserts: Any, where: str, frames: int | None) -> None:
    if not isinstance(inserts, list):
        c.bad(where, "inserts must be a list")
        return
    for j, ins in enumerate(inserts):
        w = f"{where} inserts[{j}]"
        if not c.obj(ins, w, INSERT_KEYS):
            continue
        kind = ins.get("type")
        if c.enum(ins, "type", INSERTS, w):
            w = f"{where} inserts[{j}] {kind}"
            if "text" in ins and kind not in INSERT_TEXT:
                c.bad(w, f"text is only for {_one_of(INSERT_TEXT)}")
            if INSERT_TEXT.get(kind) and "text" not in ins:
                c.bad(w, "missing field 'text'")
        if "text" in ins and not (isinstance(ins["text"], str) and ins["text"].strip()):
            c.bad(w, "text must be a non-empty string")
        c.notes(ins, "notes", w)
        at_ok = c.frame(ins, "at", w, frames)
        n = ins.get("frames")
        if "frames" in ins and not (_int(n) and n > 0):
            c.bad(w, f"frames {n!r} must be a whole number > 0")
        elif at_ok and frames is not None and "frames" in ins and ins["at"] + n > frames:
            c.bad(w, f"at {ins['at']} + frames {n} runs past the shot's {frames} frames")


def _sound(c: _Check, cues: Any, where: str, frames: int | None, roles: set[str]) -> None:
    if not isinstance(cues, list):
        c.bad(where, "sound must be a list")
        return
    for j, cue in enumerate(cues):
        w = f"{where} sound[{j}]"
        if not c.obj(cue, w, SOUND_KEYS):
            continue
        kind = cue.get("kind")
        c.enum(cue, "kind", SOUND_KINDS, w)
        c.frame(cue, "at", w, frames)
        if kind == "interjection":
            if "role" not in cue:
                c.bad(w, "an interjection names the role that makes it")
            elif cue["role"] not in roles:
                c.bad(w, f"role {cue['role']!r} is not in this shot's cast ({_one_of(sorted(roles)) or 'empty'})")
        elif "role" in cue:
            c.bad(w, "role is only for an interjection")
        if "hint" in cue and not isinstance(cue["hint"], str):
            c.bad(w, "hint must be a string")


def _pacing(c: _Check, shots: list, lengths: list[int], fps: int) -> None:
    total = sum(lengths) / fps
    lo, hi = LENGTH_S
    if not lo <= total <= hi:
        c.warn("", f"length {total:.2f} s is outside {lo:g}-{hi:g} s")
    median = statistics.median(lengths) / fps
    lo, hi = MEDIAN_SHOT_S
    if not lo <= median <= hi:
        c.warn("", f"median shot {median:.2f} s is outside {lo:g}-{hi:g} s")
    first = shots[0]
    if first.get("camera") != OPENING_CAMERA:
        c.warn("shots[0]", f"camera {first.get('camera')!r}: frame 0 opens on {OPENING_CAMERA} in motion")
