"""``cf-rbx-episode/1``, ``/2`` and ``/3``: the episode file of the Roblox family Formats and its frozen names
(``docs/rbx-episode.md``).

The names below are the contract between the lanes (cast and rig, faces, house, actions, look, title and
inserts, sound): a lane reads them from here and never keeps its own copy. ``check_path`` loads an episode
(a file, or a Video folder holding ``episode.json``) and returns ``Findings``: problems fail, warnings do not.
"""

from __future__ import annotations

import json
import math
import re
import statistics
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from cf.rbx import SCHEMAS

REPO_ROOT = Path(__file__).resolve().parents[3]

SCHEMA_V1 = SCHEMAS["episode_v1"]
SCHEMA_V2 = SCHEMAS["episode_v2"]
SCHEMA_V3 = SCHEMAS["episode"]
SCHEMA_VERSIONS = (SCHEMA_V1, SCHEMA_V2, SCHEMA_V3)

SERIES = ("roblox-family",)
FPS = (30, 60)
LAYOUTS = ("letterbox", "full")
FORMAT_LAYOUT = {"roblox-family": ("letterbox", "full"), "roblox-family-long": ("full",), "roblox-world": ("full",)}
FORMAT_ASPECT = {"roblox-family": "vertical", "roblox-family-long": "landscape", "roblox-world": "vertical"}
CHAPTER_FORMATS = ("roblox-family-long",)
UNTITLED_FORMATS = ("roblox-world",)
NARRATED_FORMATS = ("roblox-world",)
STRUCTURES = ("chain", "compilation")
FORMATS = tuple(FORMAT_LAYOUT)
FORMATS_V2 = ("roblox-family", "roblox-family-long")
LONG_FORMATS = ("roblox-family-long",)
ASPECTS = ("vertical", "landscape")

FAMILY_ROLES = ("big_bro", "lil_bro", "mom", "dad", "grandma")
GUEST_ROLES = ("noob", "c00lkid", "roblox_guest")
ROLES = FAMILY_ROLES + GUEST_ROLES
TOWN_ROLES = ("mailman", "granny", "seller", "customer", "cop", "driver", "teacher", "kid", "neighbour", "narrator")
ROLES_V3 = ROLES + TOWN_ROLES
BODY_ROLES = FAMILY_ROLES + TOWN_ROLES
REPEATABLE_ROLES = GUEST_ROLES + ("kid", "neighbour", "customer")
ROLE_SCALE = {"big_bro": 1.0, "lil_bro": 0.72, "mom": 1.0, "dad": 1.12, "grandma": 1.0,
              "noob": 1.0, "c00lkid": 1.0, "roblox_guest": 1.0,
              "mailman": 1.0, "granny": 0.95, "seller": 1.0, "customer": 1.0, "cop": 1.0, "driver": 1.0,
              "teacher": 1.0, "kid": 0.72, "neighbour": 1.0, "narrator": 1.0}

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
FACE_VARIANTS = (
    "suspicious_open", "scream_open", "scream_closed", "cry_closed", "angry_open",
    "nervous_sweat_open", "drool_closed", "chewing_open", "begging_open",
)

SETS = {
    "house": ("living_room", "kitchen", "bedroom", "bathroom", "hallway", "yard"),
    "family_home": ("living", "lil", "kitchen", "hall", "mom", "big", "dad"),
    "town": ("town_street", "kiosk", "road", "classroom", "it_room", "cafe", "lil_bro_house"),
}
SETS_V2 = ("house", "family_home")
ROOM_MARKS = {
    "kitchen": ("fridge_front", "kitchen_door", "table", "counter", "center"),
    "living_room": ("sofa_front", "sofa_side", "tv_cabinet", "living_door", "center"),
}
ROOM_SLOTS = {
    "kitchen": ("fridge_shelf", "table_top", "counter_top"),
    "living_room": ("sofa_cushion", "tv_cabinet_inside", "coffee_table_top"),
}
ROOM_OBJECTS = {
    "kitchen": {"fridge_door": ("closed", "open"), "kitchen_door": ("closed", "open")},
    "living_room": {
        "sofa_cushion": ("down", "up"),
        "tv_cabinet_doors": ("closed", "open"),
        "living_door": ("closed", "open"),
    },
}
DOORS = ("kitchen_door", "living_door")

DOOR_STATES = ("open", "closed")
FAMILY_HOME_DOORS = {
    "lounge_passage": ("living", "hall"),
    "lil_door": ("lil", "hall"),
    "big_door": ("hall", "big"),
    "mom_door": ("hall", "mom"),
    "dad_door": ("hall", "dad"),
    "kitchen_door": ("kitchen", "hall"),
    "tv_room_opening": ("living", "lil"),
    "bath_door": ("hall",),
}
FAMILY_HOME_OPENINGS = ("tv_room_opening",)
FAMILY_HOME_MARKS = {
    "living": ("keepaway", "sofa_arm", "sofa", "rug", "lounge_passage", "tv_room_opening", "living_switch"),
    "lil": ("desk", "arrives", "lil_door", "tv_room_opening", "lil_switch"),
    "kitchen": ("kitchen_door", "sink", "seat_big", "seat_lil", "seat_mom", "seat_dad"),
    "hall": ("lounge_passage", "lil_door", "kitchen_door", "mom_door", "big_door", "dad_door", "bath_door"),
    "mom": ("mom_door", "easel", "window", "center"),
    "big": ("big_door", "desk_chair", "hoop", "center"),
    "dad": ("dad_door", "turntable", "deck_side", "center"),
}
FAMILY_HOME_OBJECTS = {
    "living": {"lounge_passage": DOOR_STATES},
    "lil": {"lil_door": DOOR_STATES},
    "kitchen": {"kitchen_door": DOOR_STATES},
    "hall": {**{door: DOOR_STATES for door in ("lounge_passage", "lil_door", "kitchen_door", "mom_door", "big_door",
                                               "dad_door")}, "bath_door": DOOR_STATES[::-1]},
    "mom": {"mom_door": DOOR_STATES},
    "big": {"big_door": DOOR_STATES, "desk_chair": ("rest", "spin"), "hoop_net": ("still", "swish")},
    "dad": {"dad_door": DOOR_STATES, "lp": ("stopped", "spinning")},
}
SPIN_STATES = {"desk_chair": "spin", "lp": "spinning"}
FAMILY_HOME_SLOTS = {
    "living": ("tv_cabinet_top",),
    "lil": ("desk_top",),
    "hall": ("shoe_bench_top",),
    "kitchen": ("place_big", "place_lil", "place_mom", "place_dad", "table_center", "sink_counter", "counter_top"),
    "mom": ("drawing_table_top",),
    "big": ("desk_top", "hoop_rim"),
    "dad": ("listening_desk_top", "lp"),
}
FAMILY_HOME_SCREENS = {"living": ("tv",), "mom": ("canvas",)}
TOWN_MARKS = {
    "town_street": ("mailbox", "porch", "sidewalk_a", "sidewalk_b", "window_1", "window_2", "door_1", "door_2"),
    "kiosk": ("counter", "seller"),
    "road": ("stop", "car_window", "police_car"),
    "classroom": ("board", "desk_teacher", "desk_a", "desk_b"),
    "it_room": ("desk", "boss_seat"),
    "cafe": ("table", "seat_a", "seat_b"),
    "lil_bro_house": ("front_door_1", "front_door_2", "window_a", "window_b",
                      *(f"crowd_{n}" for n in range(1, 9)), "narrator"),
}
TOWN_SLOTS = {"kiosk": ("counter_top",), "classroom": ("desk_a_top", "desk_b_top"),
              "it_room": ("desk_front", "desk_left", "desk_right")}
TOWN_OBJECTS: dict[str, dict[str, tuple[str, ...]]] = {}
TOWN_DOORS: dict[str, tuple[str, ...]] = {}
TOWN_SCREENS = {"classroom": ("board",), "it_room": ("monitor",)}
SET_MARKS = {"house": ROOM_MARKS, "family_home": FAMILY_HOME_MARKS, "town": TOWN_MARKS}
SET_SLOTS = {"house": ROOM_SLOTS, "family_home": FAMILY_HOME_SLOTS, "town": TOWN_SLOTS}
SET_OBJECTS = {"house": ROOM_OBJECTS, "family_home": FAMILY_HOME_OBJECTS, "town": TOWN_OBJECTS}
SET_DOORS = {
    "house": {room: tuple(d for d in DOORS if d in objects) for room, objects in ROOM_OBJECTS.items()},
    "family_home": {room: tuple(d for d, rooms in FAMILY_HOME_DOORS.items() if room in rooms)
                    for room in SETS["family_home"]},
    "town": TOWN_DOORS,
}
SET_SCREENS = {"house": {}, "family_home": FAMILY_HOME_SCREENS, "town": TOWN_SCREENS}
SCREEN_PROPS = ("laptop",)
SET_STATE_TWEEN_S = 1 / 3
POS_FACING_DEG = 180
LIGHTS = ("day", "night", "dark")
LIGHTS_V1 = LIGHTS[:2]

CAMERAS = ("wide", "floor", "face_xcu", "ots", "pov_hands", "doorway")
SHOT_CAMERAS = CAMERAS + ("medium", "two_shot")
SHOT_CAMERAS_V3 = SHOT_CAMERAS + ("window_out",)
CAMERA_ROOMS = {"window_out": (("family_home", "kitchen"),)}
CAMERA_SUBJECT_REQUIRED = ("face_xcu", "ots", "pov_hands", "medium", "two_shot")
FRAMED_CAMERAS = ("wide", "two_shot")
CAMERA_MOVES = ("drift", "push", "none")
IMPULSES = ("shake", "snap_zoom", "punch_in", "whip", "push")
MAX_IMPULSES = 3
IMPULSE_GAP_F = 8
HANDS = ("right", "left")
BODY_SPOTS = ("back_pocket", "front_pocket", "belt")
BODY_SPOTS_V3 = BODY_SPOTS + ("eyes",)
INSERTS = ("phone_screen", "shatter_card", "day_night", "time_card", "chapter_card", "pov_card")
INSERTS_V1 = INSERTS[:4]
INSERT_TEXT = {"time_card": True, "phone_screen": False, "chapter_card": True, "pov_card": True}
CHAPTER_CARD_FRAMES = 36
CARD_MAX_WORDS = 4
POV_CARD_FRAMES = (30, 75)
POV_MAX_WORDS = 8
POV_OPENER = "POV:"
INSERT_IMAGE = ("phone_screen",)
SOUND_KINDS = ("bed", "hit", "interjection", "stinger", "sfx")

TITLE_OPENERS = ("POV: ", "When ")
TITLE_EMOJI = ("\U0001F480", "\U0001F62D")
LENGTH_S = (38.0, 45.0)
MEDIAN_SHOT_S = (1.2, 1.8)
OPENING_CAMERA = "face_xcu"

ID = re.compile(r"^[a-z0-9][a-z0-9_-]*$")

EPISODE_KEYS = ({"schema", "series", "title", "fps", "layout", "shots"}, {"notes"})
EPISODE_KEYS_V2 = ({"schema", "series", "format", "aspect", "fps", "layout", "shots"},
                   {"title", "chapters", "structure", "part", "notes"})
EPISODE_KEYS_V3 = (EPISODE_KEYS_V2[0], EPISODE_KEYS_V2[1] | {"narration"})
NARRATION_KEYS = ({"script", "words", "voice", "lead_in_f", "tail_f", "items"}, {"gap_f"})
LINE_ITEM_KEYS = ({"line"}, {"gap_before_f"})
SLOT_ITEM_KEYS = ({"slot", "ref", "tag", "dur_f"}, {"kind", "gap_before_f"})
SLOT_KINDS = ("hit", "interjection", "stinger", "sfx")
LINE_CUT_KEYS = ({"line"}, {"word", "nth", "edge", "offset_f"})
SLOT_CUT_KEYS = ({"slot"}, {"edge", "offset_f"})
CUT_EDGES = ("start", "end")
BUBBLE_KEYS = ({"role", "emoji", "at_f", "dur_f"}, set())
CHAPTER_KEYS = ({"id", "title", "card"}, set())
POV_CHAPTER_KEYS = ({"id", "pov"}, set())
SHOT_KEYS = (
    {"id", "set", "room", "camera", "frames", "cast"},
    {"subject", "over", "door", "camera_override", "impulse", "light", "set_state", "props", "inserts", "sound",
     "notes"},
)
SHOT_KEYS_V2 = (SHOT_KEYS[0], SHOT_KEYS[1] | {"chapter", "screens", "hold", "cables", "impulses",
                                                       "camera_move", "partner", "frame"})
SHOT_KEYS_V3 = (SHOT_KEYS_V2[0], SHOT_KEYS_V2[1] | {"cut", "bubbles", "pov_level"})
CABLE_KEYS = ({"prop", "port_prop", "length_m"}, {"pop_frame"})
SCREEN_KEYS = ({"surface", "image", "at"}, set())
CAST_KEYS = (
    {"role"},
    {"id", "outfit", "clip", "from", "speed", "hold", "idle", "pose", "faces", "mark", "pos", "path", "facing",
     "look_at", "notes"},
)
CLIP_KEYS = ({"clip", "at"}, {"from", "speed", "hold"})
FROZEN_MAX_F = 12
STILL_MAX_F = 15
PATH_KEYS = ({"at"}, {"mark", "pos"})
PROP_PATH_KEYS = ({"at"}, {"mark", "pos", "reverse"})
FACE_ENTRY_KEYS = ({"key", "at"}, set())
IMPULSE_KEYS = ({"kind", "at"}, set())
OVERRIDE_KEYS = ({"pos", "rot", "lens"}, set())
SET_STATE_KEYS = ({"object", "state", "at"}, set())
SET_STATE_KEYS_V2 = (SET_STATE_KEYS[0], {"ease_out_s"})
PROP_KEYS = ({"id"}, {"mark", "slot", "pos", "held_by", "hand", "visible", "states", "notes"})
PROP_KEYS_V2 = (PROP_KEYS[0], PROP_KEYS[1] | {"path", "vehicle", "on", "worn_by", "spot", "facing", "with",
                                              "rotation_deg"})
PROP_STATE_KEYS = ({"at"}, {"mark", "slot", "pos", "held_by", "hand", "visible"})
PROP_PLACES = ("mark", "slot", "pos", "held_by")
PROP_PLACES_V2 = PROP_PLACES + ("on", "worn_by")
PROP_STATE_KEYS_V2 = (PROP_STATE_KEYS[0], PROP_STATE_KEYS[1] | {"on", "worn_by", "spot", "with", "rotation_deg"})
HOLD_HANDS = HANDS + ("both",)
WITH_KEYS = ({"held_by", "hand"}, set())
INSERT_KEYS = ({"type", "at", "frames"}, {"text", "image", "notes"})
SOUND_KEYS = ({"kind", "at"}, {"role", "offscreen", "hint"})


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
    except UnicodeDecodeError as e:
        raise EpisodeError(f"{path}: not UTF-8 ({e})") from None
    except json.JSONDecodeError as e:
        raise EpisodeError(f"{path}: not JSON ({e})") from None
    if not isinstance(doc, dict):
        raise EpisodeError(f"{path}: not a JSON object")
    return doc


def check_path(path: Path | str, library=None, faces_manifest: Path | None = None) -> Findings:
    """Validate the episode at path; without a library, the series action library when it loads. Face keys are
    checked against the drawn decals of ``faces_manifest`` (the series ``faces/manifest.json`` by default); a
    manifest that does not load leaves a warning instead. A narration is checked against its script and words
    files in the episode's folder."""
    if library is None:
        from cf.rbx.actions import load_library

        try:
            library = load_library()
        except (OSError, ValueError):
            library = None
    if faces_manifest is None:
        from cf.rbx import series_root

        faces_manifest = series_root() / "faces" / "manifest.json"
    try:
        doc = json.loads(Path(faces_manifest).read_text(encoding="utf-8"))
        faces = {face["key"]: Path(faces_manifest).parent / face["file"] for face in doc["faces"]}
    except (OSError, ValueError, KeyError, TypeError) as e:
        found = validate(load(path), library=library, base=episode_path(path).parent)
        found.warnings.append(f"faces manifest {faces_manifest} could not be read ({e}); face keys are not checked "
                              f"against drawn decals")
        return found
    return validate(load(path), library=library, faces=faces, base=episode_path(path).parent)


def _int(x: Any) -> bool:
    return isinstance(x, int) and not isinstance(x, bool)


def _num(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _vec(x: Any, n: int) -> bool:
    return isinstance(x, list) and len(x) == n and all(_num(v) for v in x)


def _one_of(values) -> str:
    return ", ".join(str(v) for v in values)


def _where(i: int, shot: Any) -> str:
    sid = shot.get("id") if isinstance(shot, dict) else None
    return f"shots[{i}]" + (f" {sid}" if isinstance(sid, str) else "")


def screen_image(shot: dict, surface: str, frame: int, room: dict, *, episode_dir: Path,
                 manifest_dir: Path) -> Path | None:
    """The image ``surface`` shows on ``frame`` of ``shot``: its latest ``screens`` entry at or before the frame,
    under episode_dir, else the room manifest's ``screens.<surface>.default``, under manifest_dir (None when the
    manifest gives none)."""
    shown = [e for e in shot.get("screens", ()) if e["surface"] == surface and e["at"] <= frame]
    if shown:
        return Path(episode_dir) / max(shown, key=lambda e: e["at"])["image"]
    default = room.get("screens", {}).get(surface, {}).get("default")
    return Path(manifest_dir) / default if default else None


def _inside(path: Any) -> bool:
    return (isinstance(path, str) and bool(path.strip()) and not Path(path).is_absolute()
            and ".." not in Path(path).parts)


def format_style(fmt: str) -> dict:
    """``formats/<fmt>/style.json``; EpisodeError when it cannot be read."""
    path = REPO_ROOT / "formats" / fmt / "style.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise EpisodeError(f"no Format style {path}: {e}") from None


def pacing(fmt: str | None) -> dict:
    """The Format's ``pacing`` tokens (``length_s``, ``median_shot_s``, optional ``max_hold_s`` and
    ``opening_camera``, null for none); a Format without them, and an episode 1 file, keep ``LENGTH_S``,
    ``MEDIAN_SHOT_S`` and ``OPENING_CAMERA``."""
    tokens = format_style(fmt).get("pacing", {}) if fmt else {}
    return {"length_s": tuple(tokens.get("length_s", LENGTH_S)),
            "median_shot_s": tuple(tokens.get("median_shot_s", MEDIAN_SHOT_S)),
            "max_hold_s": tokens.get("max_hold_s"),
            "opening_camera": tokens.get("opening_camera", OPENING_CAMERA)}


@dataclass
class _Shot:
    where: str
    frames: int | None
    room: str | None
    cast: dict[str, str]
    set: str | None = None


class _Check:
    def __init__(self, v2: bool = False, v3: bool = False) -> None:
        self.f = Findings()
        self.v2 = v2
        self.v3 = v3
        self.narrated = False
        self.lines: list[str] = []
        self.slots: list[str] = []
        self.bubble: dict | None = None
        self.fmt: str | None = None
        self.compilation = False
        self.fps: int | None = None
        self.faces: dict | None = None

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

    def lst(self, d: dict, key: str, where: str, *, nonempty: bool = False) -> list:
        v = d.get(key, [])
        if not isinstance(v, list) or (nonempty and not v):
            self.bad(where, f"{key} must be a {'non-empty ' if nonempty else ''}list")
            return []
        return v

    def enum(self, d: dict, key: str, values, where: str) -> bool:
        if key not in d:
            return False
        v = d[key]
        if not isinstance(v, (str, int)) or isinstance(v, bool) or v not in values:
            self.bad(where, f"{key} {v!r} is not one of {_one_of(values)}")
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

    def frame(self, d: dict, key: str, where: str, frames: int | None) -> bool:
        if key not in d:
            return False
        v = d[key]
        if not _int(v) or v < 0:
            self.bad(where, f"{key} {v!r} must be a whole frame number >= 0")
            return False
        if frames is not None and v >= frames:
            self.bad(where, f"{key} {v} is outside the shot's {frames} frames")
            return False
        return True

    def keyed(self, items: list, where: str, frames: int | None, *, first_zero: bool, label: str) -> None:
        last = -1
        for k, item in enumerate(items):
            if not isinstance(item, dict) or not self.frame(item, "at", f"{where}[{k}]", frames):
                continue
            at = item["at"]
            if first_zero and k == 0 and at != 0:
                self.bad(f"{where}[{k}]", f"the first {label} must be at frame 0, got {at}")
            if at <= last:
                self.bad(f"{where}[{k}]", f"at {at} must be later than the previous {label}'s {last}")
            last = at

    def notes(self, d: dict, key: str, where: str) -> None:
        if key in d and not isinstance(d[key], str):
            self.bad(where, f"{key} must be a string")

    def handle(self, d: dict, key: str, where: str, shot: _Shot, *, what: str = "cast") -> bool:
        if key not in d:
            return False
        v = d[key]
        if not isinstance(v, str) or v not in shot.cast:
            self.bad(where, f"{key} {v!r} is not in this shot's {what} ({_one_of(sorted(shot.cast)) or 'empty'})")
            return False
        return True

    def _with(self, d: dict, where: str, shot: _Shot) -> None:
        if "held_by" not in d:
            self.bad(where, "with is only for held_by")
            return
        if d.get("hand") == "both":
            self.bad(where, "with names the second hand, so hand is right or left")
        second, w = d["with"], f"{where} with"
        if not self.obj(second, w, WITH_KEYS):
            return
        self.handle(second, "held_by", w, shot)
        if self.enum(second, "hand", HANDS, w) and (second["held_by"], second["hand"]) == (
                d["held_by"], d.get("hand", "right")):
            self.bad(where, "with names the same hand twice")

    def place(self, d: dict, where: str, choices: tuple[str, ...], shot: _Shot) -> None:
        given = [k for k in choices if k in d]
        if len(given) != 1:
            self.bad(where, f"give exactly one of {_one_of(choices)}" + (f", got {_one_of(given)}" if given else ""))
        for key, tables in (("mark", SET_MARKS), ("slot", SET_SLOTS)):
            if key in d and self.ident(d, key, where) and shot.room is not None:
                names = tables[shot.set].get(shot.room, ())
                if d[key] not in names:
                    self.bad(where, f"{key} {d[key]!r} is not a {key} of {shot.room} ({_one_of(names) or 'none yet'})")
        if "pos" in d and not _vec(d["pos"], 2):
            self.bad(where, f"pos {d['pos']!r} must be [x, y] in metres on the room floor")
        if "held_by" in d:
            self.handle(d, "held_by", where, shot)
        if "hand" in d:
            if "held_by" not in d:
                self.bad(where, "hand is only for held_by")
            self.enum(d, "hand", HOLD_HANDS if self.v2 else HANDS, where)
        if "with" in d:
            self._with(d, where, shot)
        if "rotation_deg" in d:
            if "on" not in d:
                self.bad(where, "rotation_deg is only for on")
            elif not _vec(d["rotation_deg"], 3):
                self.bad(where, f"rotation_deg must be [x, y, z] degrees, got {d['rotation_deg']!r}")
        if "worn_by" in d:
            self.handle(d, "worn_by", where, shot)
            if "spot" not in d:
                self.bad(where, f"worn_by needs spot ({_one_of(BODY_SPOTS_V3 if self.v3 else BODY_SPOTS)})")
        if "spot" in d:
            if "worn_by" not in d:
                self.bad(where, "spot is only for worn_by")
            self.enum(d, "spot", BODY_SPOTS_V3 if self.v3 else BODY_SPOTS, where)


def validate(doc: dict, library=None, faces: dict | None = None, base: Path | None = None) -> Findings:
    """Problems and warnings of an episode dict. With an ActionLibrary it also warns on a one-shot frozen on its
    last frame over FROZEN_MAX_F frames and on a run over STILL_MAX_F frames where nothing moves: no path leg, no
    one-shot playing, no blend into a later clip or settle loop (plan.settled_segments), no loop outside
    plan.CALM_CLIPS (a face_xcu plays its fidget as the calm idle, plan.steady_entry), no strong-face take pop, no
    impulse (a punch_in only for its snap and FROZEN_MAX_F frames of its hold) and no camera push (a drift does not
    count). A shot without cast but with an insert, set_state or impulse passes. With ``faces`` (face key to decal
    path, the faces manifest) a face key whose decal is not drawn is a problem. With ``base``, the episode's folder,
    a narration is checked against its script and words files there (``cf.rbx.narration``)."""
    schema = doc.get("schema") if isinstance(doc, dict) else None
    v3 = schema == SCHEMA_V3
    v2 = schema == SCHEMA_V2 or v3
    c = _Check(v2, v3)
    c.faces = faces
    if not c.obj(doc, "", EPISODE_KEYS_V3 if v3 else EPISODE_KEYS_V2 if v2 else EPISODE_KEYS):
        return c.f
    if "schema" in doc and doc["schema"] not in SCHEMA_VERSIONS:
        c.bad("", f"schema {doc['schema']!r} must be {' or '.join(repr(v) for v in SCHEMA_VERSIONS)}")
    c.enum(doc, "series", SERIES, "")
    layout_ok = c.enum(doc, "layout", LAYOUTS if v2 else LAYOUTS[:1], "")
    c.notes(doc, "notes", "")
    fps = doc.get("fps")
    fps_ok = "fps" in doc and _int(fps) and c.enum(doc, "fps", FPS, "")
    c.fps = fps if fps_ok else None
    if "fps" in doc and not _int(fps):
        c.bad("", f"fps {fps!r} must be a whole number, one of {_one_of(FPS)}")
    fmt = None
    if v2:
        fmt = c.fmt = _format(c, doc, layout_ok)
        _structure(c, doc)
    if v3:
        _narration(c, doc)
    untitled = doc.get("format") in UNTITLED_FORMATS
    burned = not v2 or (not untitled and (doc.get("layout") == "letterbox"
                                          or (doc.get("layout") == "full" and not is_long(doc))))
    if v2 and burned and "title" not in doc:
        c.bad("", f"missing field 'title' (the {doc.get('layout')} Short burns it)")
    if burned:
        _title(c, doc.get("title"))
    elif "title" in doc and untitled:
        c.bad("", f"format {doc['format']} burns no title; the upload carries it")
    elif "title" in doc:
        c.bad("", "title is burned only in a Short; a long episode has none (the upload carries the title)")
    chapters = _chapters(c, doc) if v2 else None
    shots = doc.get("shots")
    if "shots" in doc and not (isinstance(shots, list) and shots):
        c.bad("", "shots must be a non-empty list")
        return c.f
    if not shots:
        return c.f
    seen: set[str] = set()
    lengths: list[int] = []
    for i, shot in enumerate(shots):
        n = _shot(c, shot, i, seen, chapters)
        if n is not None:
            lengths.append(n)
    if chapters:
        _chapter_order(c, shots, chapters)
    if fps_ok and len(lengths) == len(shots) and (fmt or not v2):
        try:
            tokens = pacing(fmt)
        except EpisodeError as e:
            c.bad("", str(e))
        else:
            _pacing(c, shots, lengths, fps, tokens, part="part" in doc, compilation=c.compilation)
    if len(lengths) == len(shots):
        _day_night(c, shots)
    if c.compilation:
        _under_cards(c, shots)
    if base is not None and c.narrated and fmt in NARRATED_FORMATS:
        _narration_files(c, doc, Path(base))
    if library is not None and not c.f.problems:
        for i, shot in enumerate(shots):
            _action_kinds(c, shot, _where(i, shot), library)
    if library is not None and not c.f.problems:
        for i, shot in enumerate(shots):
            _motion(c, shot, _where(i, shot), library, fps)
    return c.f


def is_long(doc: dict) -> bool:
    """Whether an episode is a long one (format roblox-family-long), not a Short in either layout."""
    return doc.get("format") in LONG_FORMATS


def full_short(doc: dict) -> bool:
    """Whether an episode is a full-screen vertical Short: layout full on a Short format."""
    return doc.get("layout") == "full" and not is_long(doc)


def _format(c: _Check, doc: dict, layout_ok: bool) -> str | None:
    c.enum(doc, "aspect", ASPECTS, "")
    if "part" in doc and not (isinstance(doc["part"], str) and doc["part"].strip()):
        c.bad("", "part must say which part of the episode this cut holds")
    if not c.enum(doc, "format", FORMATS if c.v3 else FORMATS_V2, ""):
        return None
    fmt = doc["format"]
    if layout_ok and doc["layout"] not in FORMAT_LAYOUT[fmt]:
        c.bad("", f"layout {doc['layout']!r} must be {' or '.join(repr(v) for v in FORMAT_LAYOUT[fmt])} for format {fmt}")
    if doc.get("layout") == "letterbox" and doc.get("aspect") == "landscape":
        c.bad("", "the letterbox layout is vertical; aspect must be 'vertical'")
    if doc.get("aspect") in ASPECTS and doc["aspect"] != FORMAT_ASPECT[fmt]:
        c.bad("", f"aspect {doc['aspect']!r} must be {FORMAT_ASPECT[fmt]!r} for format {fmt}")
    if "chapters" in doc and fmt not in CHAPTER_FORMATS:
        c.bad("", f"chapters are only for format {_one_of(CHAPTER_FORMATS)}")
    if fmt in NARRATED_FORMATS:
        try:
            c.bubble = format_style(fmt)["bubble"]
        except (EpisodeError, KeyError) as e:
            c.bad("", f"no bubble tokens for format {fmt}: {e}")
    return fmt


def _structure(c: _Check, doc: dict) -> None:
    """A compilation is a run of separate gags: a long episode with one chapter per gag."""
    if not c.enum(doc, "structure", STRUCTURES, "") or doc["structure"] != "compilation":
        return
    c.compilation = True
    if c.fmt is not None and c.fmt not in CHAPTER_FORMATS:
        c.bad("", f"a compilation is only for format {_one_of(CHAPTER_FORMATS)}")
    if "chapters" not in doc:
        c.bad("", "a compilation needs chapters, one per gag")


def _pov_text(c: _Check, text: Any, where: str) -> None:
    if not isinstance(text, str) or not text.strip():
        return
    if "\n" in text or "\r" in text:
        c.bad(where, "pov must be one line; the card wraps it")
        return
    words = text.split()
    if words[0] == POV_OPENER:
        words = words[1:]
    if not words or words[-1] not in TITLE_EMOJI or not 1 <= len(words) - 1 <= POV_MAX_WORDS:
        c.bad(where, f"pov {text!r} must be {POV_MAX_WORDS} words or fewer after an optional {POV_OPENER!r}, "
                     f"then {' or '.join(TITLE_EMOJI)}")


def _card_text(c: _Check, text: Any, where: str) -> None:
    if not isinstance(text, str) or not text.strip():
        return
    words = text.split()
    if words[-1] not in TITLE_EMOJI or not 1 <= len(words) - 1 <= CARD_MAX_WORDS:
        c.bad(where, f"card {text!r} must be {CARD_MAX_WORDS} words or fewer, then {' or '.join(TITLE_EMOJI)}")


def _chapters(c: _Check, doc: dict) -> dict[str, dict] | None:
    if "chapters" not in doc:
        return None
    out: dict[str, dict] = {}
    for k, ch in enumerate(c.lst(doc, "chapters", "", nonempty=True)):
        w = f"chapters[{k}]"
        if not c.obj(ch, w, POV_CHAPTER_KEYS if c.compilation else CHAPTER_KEYS):
            continue
        if c.ident(ch, "id", w):
            if ch["id"] in out:
                c.bad(w, f"id {ch['id']!r} is used by an earlier chapter")
            out[ch["id"]] = ch
            w = f"chapters[{k}] {ch['id']}"
        for key in ("title", "card", "pov"):
            if key in ch and not (isinstance(ch[key], str) and ch[key].strip()):
                c.bad(w, f"{key} must be a non-empty string")
        _card_text(c, ch.get("card"), w)
        _pov_text(c, ch.get("pov"), w)
    return out


def _chapter_order(c: _Check, shots: list, chapters: dict[str, dict]) -> None:
    """Shots run through the chapters in their listed order, and each chapter shows its card once: a
    chapter_card, or in a compilation a pov_card on frame 0 of the chapter's first shot."""
    order = list(chapters)
    kind = "pov_card" if c.compilation else "chapter_card"
    last = -1
    cards = {cid: 0 for cid in order}
    for i, shot in enumerate(shots):
        if not isinstance(shot, dict) or not isinstance(shot.get("chapter"), str) or shot["chapter"] not in chapters:
            continue
        k = order.index(shot["chapter"])
        if k < last:
            c.bad(f"shots[{i}] {shot.get('id')}", f"chapter {shot['chapter']!r} comes after "
                                                  f"chapter {order[last]!r}; shots keep the chapters' order")
        opens = k > last
        last = max(last, k)
        inserts = shot.get("inserts")
        for j, ins in enumerate(inserts if isinstance(inserts, list) else ()):
            if not (isinstance(ins, dict) and ins.get("type") == kind):
                continue
            cards[shot["chapter"]] += 1
            if c.compilation and not (opens and ins.get("at") == 0):
                c.bad(f"{_where(i, shot)} inserts[{j}] pov_card",
                      "a pov_card opens its gag: frame 0 of the chapter's first shot")
    used = {s["chapter"] for s in shots if isinstance(s, dict) and isinstance(s.get("chapter"), str)}
    for cid in order:
        if cid not in used:
            c.bad(f"chapter {cid}", "has no shots")
        elif cards[cid] != 1:
            c.bad(f"chapter {cid}", f"shows {cards[cid]} {kind} inserts; give it exactly one")


def _under_cards(c: _Check, shot_list: list) -> None:
    """A pov_card is drawn over its shot's moving picture, so the action starts under it; only another insert
    waits for the card's end."""
    for i, shot in enumerate(shot_list):
        inserts = shot.get("inserts") if isinstance(shot.get("inserts"), list) else []
        cards = [ins for ins in inserts if isinstance(ins, dict) and ins.get("type") == "pov_card"
                 and _int(ins.get("at")) and _int(ins.get("frames"))]
        if not cards:
            continue
        lo, end = cards[0]["at"], cards[0]["at"] + cards[0]["frames"]
        for j, ins in enumerate(inserts):
            if isinstance(ins, dict) and ins is not cards[0] and _int(ins.get("at")) and ins["at"] < end:
                c.warn(_where(i, shot), f"inserts[{j}] at {ins['at']} under the pov_card (frames {lo}-{end - 1}); "
                                        f"start it at frame {end} or later")


def _day_night(c: _Check, shots: list) -> None:
    """A day_night insert straddles its shot's cut into a next shot with the other light."""
    for i, shot in enumerate(shots):
        inserts = shot.get("inserts")
        for j, ins in enumerate(inserts if isinstance(inserts, list) else ()):
            if not (isinstance(ins, dict) and ins.get("type") == "day_night"
                    and _int(ins.get("at")) and _int(ins.get("frames"))):
                continue
            w = f"{_where(i, shot)} inserts[{j}] day_night"
            after = shots[i + 1] if i + 1 < len(shots) else None
            if after is None:
                c.bad(w, "needs a next shot to cut to")
                continue
            name = after["id"] if isinstance(after.get("id"), str) else f"shots[{i + 1}]"
            if after.get("light", "day") == shot.get("light", "day"):
                c.bad(w, f"the next shot {name} must have the other light")
            spill = ins["at"] + ins["frames"] - shot["frames"]
            if spill > after["frames"]:
                c.bad(w, f"runs {spill} frames into {name}, which has {after['frames']}")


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


def _shot(c: _Check, shot: Any, i: int, seen: set[str], chapters: dict | None) -> int | None:
    sid = shot.get("id") if isinstance(shot, dict) else None
    where = _where(i, shot)
    if not c.obj(shot, where, SHOT_KEYS_V3 if c.v3 else SHOT_KEYS_V2 if c.v2 else SHOT_KEYS):
        return None
    if c.ident(shot, "id", where):
        if sid in seen:
            c.bad(where, f"id {sid!r} is used by an earlier shot")
        seen.add(sid)
    room = None
    sets = tuple(SETS) if c.v3 else SETS_V2 if c.v2 else ("house",)
    if c.enum(shot, "set", sets, where) and c.enum(shot, "room", SETS[shot["set"]], where):
        room = shot["room"]
    c.enum(shot, "light", LIGHTS if c.v2 else LIGHTS_V1, where)
    c.notes(shot, "notes", where)
    if "hold" in shot and not (isinstance(shot["hold"], str) and shot["hold"].strip()):
        c.bad(where, "hold must give the reason for the long hold")
    if chapters is not None:
        if "chapter" not in shot:
            c.bad(where, "missing field 'chapter' (the episode has chapters)")
        else:
            c.enum(shot, "chapter", tuple(chapters), where)
    elif "chapter" in shot:
        c.bad(where, "chapter needs the episode's chapters")
    frames = shot.get("frames")
    if "frames" in shot and not (_int(frames) and frames > 0):
        c.bad(where, f"frames {frames!r} must be a whole number > 0")
        frames = None
    s = _Shot(where, frames, room, {}, shot["set"] if room else None)
    _cast(c, shot, s)
    _camera(c, shot, s)
    _set_state(c, shot, s)
    _props(c, shot, s)
    _screens(c, shot, s)
    _cables(c, shot, s)
    _inserts(c, shot, s, chapters)
    _sound(c, shot, s)
    _cut(c, shot, i, s)
    _bubbles(c, shot, s)
    return frames


def _cables(c: _Check, shot: dict, s: _Shot) -> None:
    ids = {p["id"] for p in shot.get("props", ()) if isinstance(p, dict) and isinstance(p.get("id"), str)}
    for j, item in enumerate(c.lst(shot, "cables", s.where)):
        w = f"{s.where} cables[{j}]"
        if not c.obj(item, w, CABLE_KEYS):
            continue
        for key in ("prop", "port_prop"):
            if c.ident(item, key, w) and item[key] not in ids:
                c.bad(w, f"{key} {item[key]!r} is not a prop of this shot")
        if item.get("prop") is not None and item.get("prop") == item.get("port_prop"):
            c.bad(w, f"the cable joins the {item['prop']} to itself")
        if "length_m" in item and not (_num(item["length_m"]) and math.isfinite(item["length_m"])
                                       and item["length_m"] > 0):
            c.bad(w, f"length_m {item['length_m']!r} must be metres > 0")
        c.frame(item, "pop_frame", w, s.frames)


def _screens(c: _Check, shot: dict, s: _Shot) -> None:
    items = c.lst(shot, "screens", s.where)
    listed = {p["id"] for p in shot.get("props", ()) if isinstance(p, dict) and p.get("id") in SCREEN_PROPS}
    surfaces = (*SET_SCREENS[s.set].get(s.room, ()), *sorted(listed)) if s.room else ()
    per_surface: dict[str, list] = {}
    for j, item in enumerate(items):
        w = f"{s.where} screens[{j}]"
        if not c.obj(item, w, SCREEN_KEYS):
            continue
        if "image" in item and not _inside(item["image"]):
            c.bad(w, f"image {item['image']!r} must be a path inside the episode folder")
        surface = item.get("surface")
        if s.room is None or "surface" not in item:
            continue
        if not isinstance(surface, str) or surface not in surfaces:
            c.bad(w, f"surface {surface!r} is not a screen of {s.room} or of a prop in this shot "
                     f"({_one_of(surfaces) or 'none'})")
            continue
        per_surface.setdefault(surface, []).append(item)
    for surface, entries in per_surface.items():
        c.keyed(entries, f"{s.where} screens {surface}", s.frames, first_zero=False, label="screen change")


def _camera(c: _Check, shot: dict, s: _Shot) -> None:
    where = s.where
    if "impulse" in shot:
        imp = shot["impulse"]
        w = f"{where} impulse"
        if c.obj(imp, w, IMPULSE_KEYS):
            c.enum(imp, "kind", IMPULSES, w)
            c.frame(imp, "at", w, s.frames)
    if "impulses" in shot:
        _impulses(c, shot, s)
    override = "camera_override" in shot
    if override:
        w = f"{where} camera_override"
        o = shot["camera_override"]
        if c.obj(o, w, OVERRIDE_KEYS):
            if "pos" in o and not _vec(o["pos"], 3):
                c.bad(w, "pos must be [x, y, z] in room metres")
            if "rot" in o and not _vec(o["rot"], 3):
                c.bad(w, "rot must be [x, y, z] Euler degrees")
            if "lens" in o and not (_num(o["lens"]) and o["lens"] > 0):
                c.bad(w, "lens must be a focal length in mm > 0")
    c.enum(shot, "camera_move", CAMERA_MOVES, where)
    if not c.enum(shot, "camera", SHOT_CAMERAS_V3 if c.v3 else SHOT_CAMERAS if c.v2 else CAMERAS, where):
        return
    cam = shot["camera"]
    rooms = CAMERA_ROOMS.get(cam)
    if rooms and s.room is not None and (s.set, s.room) not in rooms:
        c.bad(where, f"camera {cam} is only for {_one_of(f'{a} {b}' for a, b in rooms)}")
    if "pov_level" in shot:
        if shot["pov_level"] is not True:
            c.bad(where, "pov_level is true or left out")
        elif cam != "pov_hands":
            c.bad(where, "pov_level is only for camera pov_hands")
    if "subject" in shot:
        c.handle(shot, "subject", where, s)
    elif cam in CAMERA_SUBJECT_REQUIRED and not override:
        c.bad(where, f"camera {cam} needs a subject (the cast member it frames)")
    if cam == "ots":
        if "over" in shot:
            if c.handle(shot, "over", where, s) and shot["over"] == shot.get("subject"):
                c.bad(where, "over and subject must be different cast members")
        elif not override:
            c.bad(where, "camera ots needs over (whose shoulder)")
    elif "over" in shot:
        c.bad(where, "over is only for camera ots")
    if cam == "doorway":
        if "door" in shot:
            if s.room is not None:
                doors = SET_DOORS[s.set].get(s.room, ())
                if not isinstance(shot["door"], str) or shot["door"] not in doors:
                    c.bad(where, f"door {shot['door']!r} is not a door of {s.room} ({_one_of(doors) or 'none yet'})")
        elif not override:
            c.bad(where, "camera doorway needs door (the door it frames)")
    elif "door" in shot:
        c.bad(where, "door is only for camera doorway")
    if cam == "two_shot":
        if "partner" in shot:
            if c.handle(shot, "partner", where, s) and shot["partner"] == shot.get("subject"):
                c.bad(where, "partner and subject must be different cast members")
        elif not override:
            c.bad(where, "camera two_shot needs partner (the second cast member it frames)")
    elif "partner" in shot:
        c.bad(where, "partner is only for camera two_shot")
    if "frame" in shot:
        if cam not in FRAMED_CAMERAS:
            c.bad(where, f"frame is only for camera {' or '.join(FRAMED_CAMERAS)}")
        elif override:
            c.bad(where, "frame does nothing with camera_override")
        elif cam == "wide" and "subject" in shot:
            c.bad(where, "frame needs a wide without a subject")
        named = set()
        for handle in c.lst(shot, "frame", where, nonempty=True):
            if not isinstance(handle, str) or handle not in s.cast:
                c.bad(where, f"frame {handle!r} is not in this shot's cast ({_one_of(sorted(s.cast)) or 'empty'})")
            elif handle in named:
                c.bad(where, f"frame names {handle!r} twice")
            else:
                named.add(handle)


def _impulses(c: _Check, shot: dict, s: _Shot) -> None:
    if "impulse" in shot:
        c.bad(s.where, "give impulse or impulses, not both")
    items = c.lst(shot, "impulses", s.where, nonempty=True)
    if len(items) > MAX_IMPULSES:
        c.bad(s.where, f"impulses holds {len(items)}; give at most {MAX_IMPULSES}")
    gap = IMPULSE_GAP_F * (c.fps or FPS[0]) // FPS[0]
    last = punch = None
    for k, imp in enumerate(items):
        w = f"{s.where} impulses[{k}]"
        if not (c.obj(imp, w, IMPULSE_KEYS) and c.frame(imp, "at", w, s.frames)):
            continue
        c.enum(imp, "kind", IMPULSES, w)
        if imp.get("kind") == "punch_in":
            if punch is not None:
                c.bad(w, f"a second punch_in would stack on the one at {punch}; give one punch_in per shot")
            punch = imp["at"]
        if last is not None and imp["at"] < last + gap:
            c.bad(w, f"at {imp['at']} must come {gap} frames or more after the previous impulse's {last}")
        last = imp["at"]


def _cast(c: _Check, shot: dict, s: _Shot) -> None:
    if "cast" not in shot:
        return
    cast = shot["cast"]
    if not isinstance(cast, list):
        c.bad(s.where, "cast must be a list")
        return
    entries = []
    for j, entry in enumerate(cast):
        w = f"{s.where} cast[{j}]"
        if not c.obj(entry, w, CAST_KEYS):
            continue
        if not c.enum(entry, "role", ROLES_V3 if c.v3 else ROLES, w):
            entries.append((w, entry, None))
            continue
        role = entry["role"]
        handle = role
        if "id" in entry and c.ident(entry, "id", w):
            handle = entry["id"]
            if role in FAMILY_ROLES:
                c.bad(w, f"id is only for guests; {role} appears at most once")
            elif role not in REPEATABLE_ROLES:
                c.bad(w, f"id is only for a role that repeats ({_one_of(REPEATABLE_ROLES)}); {role} appears at "
                         f"most once")
            elif handle in ROLES:
                c.bad(w, f"id {handle!r} must not be a role name")
        w = f"{s.where} cast[{j}] {handle}"
        if handle in s.cast:
            c.bad(w, "appears twice in this shot" + ("; give each guest its own id" if role in REPEATABLE_ROLES
                                                     else ""))
        s.cast[handle] = role
        entries.append((w, entry, handle))
    starts: dict[str, list[str]] = {}
    for w, entry, handle in entries:
        if isinstance(entry.get("mark"), str):
            starts.setdefault(entry["mark"], []).append(handle or str(entry.get("role")))
    for mark, who in starts.items():
        if len(who) > 1:
            c.warn(s.where, f"{_one_of(who)} start on the same mark {mark!r}")
    for w, entry, handle in entries:
        _cast_entry(c, entry, w, handle, s)


def _cast_entry(c: _Check, entry: dict, w: str, handle: str | None, s: _Shot) -> None:
    motion = [k for k in ("clip", "pose") if k in entry]
    if len(motion) != 1:
        c.bad(w, "give exactly one of clip, pose" + (", got both" if len(motion) == 2 else ""))
    if "pose" in entry:
        c.ident(entry, "pose", w)
    simple = isinstance(entry.get("clip"), str)
    for k in ("from", "speed"):
        if k in entry and not simple:
            c.bad(w, f"{k} goes with a single clip id; in a clip list it goes on each item")
    if simple:
        c.ident(entry, "clip", w)
        _clip_timing(c, entry, w)
    elif "clip" in entry:
        clips = entry["clip"] if isinstance(entry["clip"], list) else []
        if not clips:
            c.bad(w, f"clip {entry['clip']!r} must be a clip id or a non-empty list of {{clip, at}}")
        for k, item in enumerate(clips):
            wk = f"{w} clip[{k}]"
            if c.obj(item, wk, CLIP_KEYS):
                c.ident(item, "clip", wk)
                _clip_timing(c, item, wk)
        c.keyed(clips, f"{w} clip", s.frames, first_zero=True, label="clip")
    if "outfit" in entry:
        c.ident(entry, "outfit", w)
    c.place(entry, w, ("mark", "pos"), s)
    if "path" in entry:
        _path(c, entry, w, s)
    if "facing" in entry and not (_num(entry["facing"]) and 0 <= entry["facing"] < 360):
        c.bad(w, f"facing {entry['facing']!r} must be degrees in [0, 360)")
    if "look_at" in entry and c.handle(entry, "look_at", w, s) and entry["look_at"] == handle:
        c.bad(w, "look_at names the character itself")
    c.notes(entry, "notes", w)
    if "idle" in entry and not isinstance(entry["idle"], bool):
        c.bad(w, "idle must be true or false")
    if "faces" in entry:
        _faces(c, entry["faces"], w, s.frames)
    elif entry.get("role") in BODY_ROLES:
        kind = "family" if entry["role"] in FAMILY_ROLES else "town"
        c.bad(w, f"missing field 'faces' (a {kind} role shows a face key from frame 0)")


def _path(c: _Check, d: dict, w: str, s: _Shot, *, prop: bool = False) -> None:
    path = c.lst(d, "path", w, nonempty=True)
    for k, point in enumerate(path):
        wk = f"{w} path[{k}]"
        if c.obj(point, wk, PROP_PATH_KEYS if prop else PATH_KEYS):
            c.place(point, wk, ("mark", "pos"), s)
            if point.get("at") == 0:
                c.bad(wk, "at 0 is the start mark; a path point comes later")
            if prop and "reverse" in point:
                if point["reverse"] is not True:
                    c.bad(wk, "reverse must be true or left out")
                elif d.get("vehicle") is not True:
                    c.bad(wk, "reverse is only for a vehicle")
    c.keyed(path, f"{w} path", s.frames, first_zero=False, label="path point")


def _action_kinds(c: _Check, shot: dict, where: str, library) -> None:
    for k, entry in enumerate(shot["cast"]):
        who = f"{where} cast[{k}] {entry.get('id', entry['role'])}"
        clip = entry.get("clip")
        if "pose" in entry:
            uses = [(who, "pose", entry["pose"])]
        elif isinstance(clip, str):
            uses = [(who, "clip", clip)]
        else:
            uses = [(f"{who} clip[{j}]", "clip", item["clip"]) for j, item in enumerate(clip or ())]
        for w, kind, action_id in uses:
            spec = library.entries.get(action_id)
            if spec is None:
                c.bad(w, f"{action_id!r} is not in the action library")
            elif spec.kind != kind:
                c.bad(w, f"{action_id!r} is a {spec.kind}, not a {kind}; give it as {spec.kind}")


def _motion(c: _Check, shot: dict, where: str, library, fps: int) -> None:
    from cf.rbx.blender.shots import PUNCH_F, camera_track
    from cf.rbx.plan import (BLEND_FRAMES, CALM_CLIPS, POP, STRONG_FACES, clip_segments, settle_clip,
                             settled_segments, steady_entry)

    frames = shot["frames"]
    moving = [False] * frames
    if not shot["cast"] and (shot.get("inserts") or shot.get("set_state") or shot.get("impulses")
                             or "impulse" in shot):
        return
    camera = dict(shot, camera_move=shot.get("camera_move") if shot.get("camera_move") == "push" else "none")
    track = camera_track(camera, fps, lens=35.0, aspect=16 / 9)
    for f in range(1, frames):
        if track and track[f] != track[f - 1]:
            moving[f - 1] = moving[f] = True
    for impulse in shot.get("impulses") or ([shot["impulse"]] if "impulse" in shot else []):
        if impulse["kind"] == "punch_in":
            hold = round((PUNCH_F + FROZEN_MAX_F) * fps / FPS[0])
            for f in range(impulse["at"], min(frames, impulse["at"] + hold)):
                moving[f] = True
    pop = round(len(POP) * fps / FPS[0])
    for k, entry in enumerate(shot["cast"]):
        path = entry.get("path")
        for f in range(path[-1]["at"] if path else 0):
            moving[f] = True
        last = None
        for face in entry.get("faces", ()):
            if face["at"] > 0 and face["key"] in STRONG_FACES and face["key"] != last:
                for f in range(face["at"], min(frames, face["at"] + pop)):
                    moving[f] = True
            last = face["key"]
        if "pose" in entry:
            continue
        entry = steady_entry(entry, library, shot["camera"])
        items = [entry] if isinstance(entry["clip"], str) else entry["clip"]
        originals = clip_segments(entry)
        segments, j, item = settled_segments(entry, library, fps, frames), -1, entry
        for i, segment in enumerate(segments):
            if j + 1 < len(originals) and (segment["clip"], segment["at"]) == (originals[j + 1]["clip"],
                                                                                originals[j + 1]["at"]):
                j, item = j + 1, items[j + 1]
            start = segment["at"]
            end = segments[i + 1]["at"] if i + 1 < len(segments) else frames
            if i:
                for f in range(start, min(end, start + segment.get("blend", BLEND_FRAMES))):
                    moving[f] = True
            spec = library.entries[segment["clip"]]
            if spec.loop:
                for f in range(start, end if segment["clip"] not in CALM_CLIPS else start):
                    moving[f] = True
                continue
            length = (spec.frame_range[1] - spec.frame_range[0]) * fps / FPS[0]
            stop = min(end, start + math.ceil((length - segment["from"]) / segment["speed"]))
            held = item.get("hold") is True or settle_clip(spec) is None
            for f in range(start, stop if held else end):
                moving[f] = True
            if held and end - stop > FROZEN_MAX_F:
                name = "clip" if item is entry else f"clip[{j}]"
                c.warn(f"{where} cast[{k}] {entry.get('id', entry['role'])}",
                       f"{name} {segment['clip']!r} freezes on its last frame for {end - stop} frames "
                       f"({stop}-{end - 1})")
    f = 0
    while f < frames:
        if moving[f]:
            f += 1
            continue
        run = f
        while f < frames and not moving[f]:
            f += 1
        if f - run > STILL_MAX_F:
            c.warn(where, f"no cast member moves for {f - run} frames ({run}-{f - 1})")


def _clip_timing(c: _Check, d: dict, w: str) -> None:
    if "from" in d and not (_int(d["from"]) and d["from"] >= 0):
        c.bad(w, f"from {d['from']!r} must be a whole frame number >= 0 into the clip")
    if "speed" in d and not (_num(d["speed"]) and d["speed"] > 0):
        c.bad(w, f"speed {d['speed']!r} must be a number > 0")
    if "hold" in d and d["hold"] is not True:
        c.bad(w, "hold must be true or left out")


def _faces(c: _Check, faces: Any, where: str, frames: int | None) -> None:
    from cf.rbx.plan import has_decal

    if not (isinstance(faces, list) and faces):
        c.bad(where, "faces must be a non-empty list of {key, at}")
        return
    for k, face in enumerate(faces):
        if c.obj(face, f"{where} faces[{k}]", FACE_ENTRY_KEYS):
            known = c.enum(face, "key", FACE_KEYS + FACE_VARIANTS, f"{where} faces[{k}]")
            if known and c.faces is not None and not has_decal(face["key"], c.faces):
                c.bad(f"{where} faces[{k}]", f"face {face['key']!r} has no drawn decal in the faces manifest")
    c.keyed(faces, f"{where} faces", frames, first_zero=True, label="face key")


def _set_state(c: _Check, shot: dict, s: _Shot) -> None:
    items = c.lst(shot, "set_state", s.where)
    objects = SET_OBJECTS[s.set].get(s.room, {}) if s.room else {}
    per_object: dict[str, list] = {}
    for j, item in enumerate(items):
        w = f"{s.where} set_state[{j}]"
        if not c.obj(item, w, SET_STATE_KEYS_V2 if c.v2 else SET_STATE_KEYS):
            continue
        obj = item.get("object")
        if s.room is None or "object" not in item:
            continue
        if not isinstance(obj, str) or obj not in objects:
            c.bad(w, f"object {obj!r} is not an object of {s.room} ({_one_of(objects) or 'none yet'})")
            continue
        w = f"{s.where} set_state[{j}] {obj}"
        c.enum(item, "state", objects[obj], w)
        if "ease_out_s" in item:
            if not (_num(item["ease_out_s"]) and math.isfinite(item["ease_out_s"]) and item["ease_out_s"] >= 0):
                c.bad(w, f"ease_out_s {item['ease_out_s']!r} must be seconds >= 0")
            elif item.get("state") != SPIN_STATES.get(obj):
                c.bad(w, "ease_out_s is only for a spinning state (desk_chair spin, lp spinning)")
        per_object.setdefault(obj, []).append(item)
        at = item.get("at")
        if obj not in SPIN_STATES and _int(at) and 0 < at < s.frames:
            swing = round(SET_STATE_TWEEN_S * (c.fps or FPS[0]))
            if at + swing > s.frames - 1:
                c.warn(w, f"its {swing}-frame swing from {at} ends at {at + swing}, past the shot's last frame "
                          f"{s.frames - 1}; start it at {s.frames - 1 - swing} or earlier")
    for obj, entries in per_object.items():
        c.keyed(entries, f"{s.where} set_state {obj}", s.frames, first_zero=False, label="state change")


def _props(c: _Check, shot: dict, s: _Shot) -> None:
    props = c.lst(shot, "props", s.where)
    ids = [p["id"] for p in props if isinstance(p, dict) and isinstance(p.get("id"), str)]
    places = PROP_PLACES_V2 if c.v2 else PROP_PLACES
    seen: set[str] = set()
    carriers: dict[str, set[str]] = {}
    for j, prop in enumerate(props):
        w = f"{s.where} props[{j}]"
        if not c.obj(prop, w, PROP_KEYS_V2 if c.v2 else PROP_KEYS):
            continue
        if c.ident(prop, "id", w):
            if prop["id"] in seen:
                c.bad(w, f"id {prop['id']!r} appears twice in this shot")
            seen.add(prop["id"])
        placements = [prop]
        if "states" in prop:
            extra = [k for k in (*places, "hand", "spot", "visible") if k in prop]
            if extra:
                c.bad(w, f"give states or the single placement, not both (got states and {_one_of(extra)})")
            states = c.lst(prop, "states", w, nonempty=True)
            placements = []
            for k, st in enumerate(states):
                wk = f"{w} states[{k}]"
                if c.obj(st, wk, PROP_STATE_KEYS_V2 if c.v2 else PROP_STATE_KEYS):
                    c.place(st, wk, places, s)
                    _visible(c, st, wk)
                    _on(c, st, wk, prop.get("id"), ids)
                    placements.append(st)
            c.keyed(states, f"{w} states", s.frames, first_zero=True, label="state")
        else:
            c.place(prop, w, places, s)
            _visible(c, prop, w)
            _on(c, prop, w, prop.get("id"), ids)
        if isinstance(prop.get("id"), str):
            carriers.setdefault(prop["id"], set()).update(
                st["on"] for st in placements if isinstance(st.get("on"), str) and st["on"] in ids)
        if "path" in prop:
            if not any(k in prop for k in ("mark", "pos")) or "states" in prop:
                c.bad(w, "path starts from a single mark or pos")
            _path(c, prop, w, s, prop=True)
        if "vehicle" in prop and prop["vehicle"] is not True:
            c.bad(w, "vehicle is true or left out")
        if "facing" in prop:
            if not (_num(prop["facing"]) and 0 <= prop["facing"] < 360):
                c.bad(w, f"facing {prop['facing']!r} must be degrees in [0, 360)")
            elif any(k in prop for k in ("held_by", "on", "worn_by")):
                c.bad(w, "facing is for a prop on the floor or furniture, not one held or carried")
        c.notes(prop, "notes", w)
    _carry_loops(c, s, props, carriers)


def _on(c: _Check, d: dict, w: str, own: Any, ids: list[str]) -> None:
    if "on" not in d:
        return
    if d["on"] == own:
        c.bad(w, f"on {d['on']!r} names the prop itself")
    elif not isinstance(d["on"], str) or d["on"] not in ids:
        c.bad(w, f"on {d['on']!r} is not a prop in this shot ({_one_of(ids) or 'empty'})")


def _carry_loops(c: _Check, s: _Shot, props: list, carriers: dict[str, set[str]]) -> None:
    reported: set[str] = set()
    for j, prop in enumerate(props):
        start = prop.get("id") if isinstance(prop, dict) else None
        if not isinstance(start, str) or start in reported:
            continue
        chain, todo = [start], list(carriers.get(start, ()))
        while todo:
            nxt = todo.pop()
            if nxt == start:
                c.bad(f"{s.where} props[{j}] {start}", f"rides in a loop: {_one_of(chain)}")
                reported.update(chain)
                break
            if nxt not in chain:
                chain.append(nxt)
                todo.extend(carriers.get(nxt, ()))


def _visible(c: _Check, d: dict, w: str) -> None:
    if "visible" in d and not isinstance(d["visible"], bool):
        c.bad(w, f"visible {d['visible']!r} must be true or false")


def _inserts(c: _Check, shot: dict, s: _Shot, chapters: dict | None) -> None:
    for j, ins in enumerate(c.lst(shot, "inserts", s.where)):
        w = f"{s.where} inserts[{j}]"
        if not c.obj(ins, w, INSERT_KEYS):
            continue
        kind = ins.get("type")
        if c.enum(ins, "type", INSERTS if c.v2 else INSERTS_V1, w):
            w = f"{s.where} inserts[{j}] {kind}"
            if "text" in ins and kind not in INSERT_TEXT:
                c.bad(w, f"text is only for {_one_of(INSERT_TEXT)}")
            if INSERT_TEXT.get(kind) and "text" not in ins:
                c.bad(w, "missing field 'text'")
        if "text" in ins and not (isinstance(ins["text"], str) and ins["text"].strip()):
            c.bad(w, "text must be a non-empty string")
        if "image" in ins:
            image = ins["image"]
            if kind not in INSERT_IMAGE:
                c.bad(w, f"image is only for {_one_of(INSERT_IMAGE)}")
            elif not _inside(image):
                c.bad(w, f"image {image!r} must be a path inside the episode folder")
        if kind == "chapter_card":
            _chapter_card(c, ins, w, shot, chapters)
        if kind == "pov_card":
            _pov_card(c, ins, w, shot, chapters)
        c.notes(ins, "notes", w)
        at_ok = c.frame(ins, "at", w, s.frames)
        n = ins.get("frames")
        if "frames" in ins and not (_int(n) and n > 0):
            c.bad(w, f"frames {n!r} must be a whole number > 0")
        elif at_ok and s.frames is not None and "frames" in ins and kind == "day_night":
            if ins["at"] + n // 2 != s.frames:
                c.bad(w, f"the middle frame at + frames // 2 = {ins['at'] + n // 2} must be the cut, "
                         f"frame {s.frames}")
        elif at_ok and s.frames is not None and "frames" in ins and ins["at"] + n > s.frames:
            c.bad(w, f"at {ins['at']} + frames {n} runs past the shot's {s.frames} frames")
        elif at_ok and s.frames is not None and "frames" in ins and kind == "pov_card" and ins["at"] + n == s.frames:
            c.bad(w, f"at {ins['at']} + frames {n} covers the whole shot; the shot runs on past "
                     "its card")


def _pov_card(c: _Check, ins: dict, w: str, shot: dict, chapters: dict | None) -> None:
    lo, hi = POV_CARD_FRAMES
    if _int(ins.get("frames")) and not lo <= ins["frames"] <= hi:
        c.bad(w, f"frames {ins['frames']!r} must be {lo}-{hi}")
    if not c.compilation:
        c.bad(w, "a pov_card is only for a compilation (structure 'compilation')")
        return
    if not chapters:
        return
    chapter = shot.get("chapter")
    pov = chapters.get(chapter, {}).get("pov") if isinstance(chapter, str) else None
    if pov is not None and ins.get("text") != pov:
        c.bad(w, f"text {ins.get('text')!r} must be the pov of chapter {chapter}, {pov!r}")


def _chapter_card(c: _Check, ins: dict, w: str, shot: dict, chapters: dict | None) -> None:
    if c.compilation:
        c.bad(w, "a compilation opens each chapter on a pov_card, not a chapter_card")
        return
    if "frames" in ins and ins["frames"] != CHAPTER_CARD_FRAMES:
        c.bad(w, f"frames {ins['frames']!r} must be {CHAPTER_CARD_FRAMES}")
    if c.fmt is not None and c.fmt not in CHAPTER_FORMATS:
        c.bad(w, f"a chapter_card is only for format {_one_of(CHAPTER_FORMATS)}")
        return
    if chapters is None:
        c.bad(w, "a chapter_card needs the episode's chapters")
        return
    _card_text(c, ins.get("text"), w)
    chapter = shot.get("chapter")
    card = chapters.get(chapter, {}).get("card") if isinstance(chapter, str) else None
    if card is not None and ins.get("text") != card:
        c.bad(w, f"text {ins.get('text')!r} must be the card of chapter {shot['chapter']}, {card!r}")


def _sound(c: _Check, shot: dict, s: _Shot) -> None:
    for j, cue in enumerate(c.lst(shot, "sound", s.where)):
        w = f"{s.where} sound[{j}]"
        if not c.obj(cue, w, SOUND_KEYS):
            continue
        kind = cue.get("kind")
        c.enum(cue, "kind", SOUND_KINDS, w)
        c.frame(cue, "at", w, s.frames)
        if "offscreen" in cue and cue["offscreen"] is not True:
            c.bad(w, "offscreen is true or left out")
        if kind == "interjection":
            if "role" not in cue:
                c.bad(w, "an interjection names the role that makes it")
            elif cue.get("offscreen") is True:
                if c.enum(cue, "role", ROLES, w) and cue["role"] in s.cast:
                    c.bad(w, f"role {cue['role']!r} is in this shot; drop offscreen")
            elif not isinstance(cue["role"], str) or cue["role"] not in s.cast:
                c.bad(w, f"role {cue['role']!r} is not in this shot's cast "
                         f"({_one_of(sorted(s.cast)) or 'empty'}); set offscreen: true for a voice from outside")
        else:
            for k in ("role", "offscreen"):
                if k in cue:
                    c.bad(w, f"{k} is only for an interjection")
        if "hint" in cue and not isinstance(cue["hint"], str):
            c.bad(w, "hint must be a string")


def _pacing(c: _Check, shots: list, lengths: list[int], fps: int, tokens: dict, *, part: bool,
            compilation: bool = False) -> None:
    total = sum(lengths) / fps
    lo, hi = tokens["length_s"]
    if not part and not lo <= total <= hi:
        c.warn("", f"length {total:.2f} s is outside {lo:g}-{hi:g} s")
    median = statistics.median(lengths) / fps
    lo, hi = tokens["median_shot_s"]
    if not lo <= median <= hi:
        c.warn("", f"median shot {median:.2f} s is outside {lo:g}-{hi:g} s")
    hold = tokens["max_hold_s"]
    for i, (shot, n) in enumerate(zip(shots, lengths)):
        if hold is not None and n / fps > hold and "hold" not in shot:
            c.warn(_where(i, shot), f"holds {n / fps:.2f} s, over {hold:g} s; give hold its reason")
    first = shots[0]
    inserts = first.get("inserts")
    for j, ins in enumerate(inserts if isinstance(inserts, list) else ()):
        if isinstance(ins, dict) and ins.get("type") == "chapter_card" and ins.get("at") == 0:
            c.warn(f"{_where(0, first)} inserts[{j}] chapter_card", "frame 0 stays clean; start the card later")
    opening = tokens["opening_camera"]
    if not compilation and opening is not None and first.get("camera") != opening:
        c.warn("shots[0]", f"camera {first.get('camera')!r}: frame 0 opens on {opening} in motion")


def _narration(c: _Check, doc: dict) -> None:
    """The shape of a ``/3`` narration: its files, voice, lead-in and tail, and its items in reading order."""
    if "narration" not in doc:
        if c.fmt in NARRATED_FORMATS:
            c.bad("", f"missing field 'narration' (format {c.fmt} is narrated)")
        return
    if c.fmt is not None and c.fmt not in NARRATED_FORMATS:
        c.bad("", f"narration is only for format {_one_of(NARRATED_FORMATS)}")
    n, w = doc["narration"], "narration"
    if not c.obj(n, w, NARRATION_KEYS):
        return
    c.narrated = True
    for key in ("script", "words"):
        if key in n and not _inside(n[key]):
            c.bad(w, f"{key} {n[key]!r} must be a path inside the episode folder")
    if "voice" in n and not (isinstance(n["voice"], str) and n["voice"].strip()):
        c.bad(w, "voice must name the narrator voice")
    for key in ("lead_in_f", "tail_f", "gap_f"):
        if key in n and not (_int(n[key]) and n[key] >= 0):
            c.bad(w, f"{key} {n[key]!r} must be a whole number of frames >= 0")
    for k, item in enumerate(c.lst(n, "items", w, nonempty=True)):
        wk = f"narration items[{k}]"
        if not isinstance(item, dict) or ("line" in item) == ("slot" in item):
            c.bad(wk, "give exactly one of line, slot")
            continue
        if "line" in item:
            if not c.obj(item, wk, LINE_ITEM_KEYS):
                continue
            lid = item["line"]
            if not (isinstance(lid, str) and lid.strip()):
                c.bad(wk, f"line {lid!r} must be a script line id")
            elif lid in c.lines:
                c.bad(wk, f"line {lid!r} is read by an earlier item; each script line is read once")
            else:
                c.lines.append(lid)
        else:
            if not c.obj(item, wk, SLOT_ITEM_KEYS):
                continue
            if c.ident(item, "slot", wk):
                if item["slot"] in c.slots:
                    c.bad(wk, f"slot {item['slot']!r} is used by an earlier item")
                c.slots.append(item["slot"])
            if "ref" in item and not (isinstance(item["ref"], str) and refs_of(item["ref"]) == [item["ref"]]):
                c.bad(wk, f"ref {item['ref']!r} must be a Library ref, @<category>/<name>")
            if "tag" in item and not (isinstance(item["tag"], str) and item["tag"].strip()):
                c.bad(wk, "tag must name the meme sound")
            if "dur_f" in item and not (_int(item["dur_f"]) and item["dur_f"] > 0):
                c.bad(wk, f"dur_f {item['dur_f']!r} must be a whole number of frames > 0")
            c.enum(item, "kind", SLOT_KINDS, wk)
        if "gap_before_f" in item:
            if k == 0:
                c.bad(wk, "the first item starts at lead_in_f; gap_before_f is for a later item")
            elif not (_int(item["gap_before_f"]) and item["gap_before_f"] >= 0):
                c.bad(wk, f"gap_before_f {item['gap_before_f']!r} must be a whole number of frames >= 0")


def refs_of(text: str) -> list[str]:
    from cf.library import refs

    return refs.find(text)


def _cut(c: _Check, shot: dict, i: int, s: _Shot) -> None:
    """A cut anchor: the shot starts on a narration line or word, or a meme slot, plus ``offset_f``."""
    if "cut" not in shot:
        return
    w = f"{s.where} cut"
    if not c.narrated:
        c.bad(s.where, "cut needs the episode's narration")
        return
    if i == 0:
        c.bad(w, "the first shot starts the episode at frame 0; it takes no cut")
    cut = shot["cut"]
    if not isinstance(cut, dict) or ("line" in cut) == ("slot" in cut):
        c.bad(w, "give exactly one of line, slot")
        return
    if "line" in cut:
        if not c.obj(cut, w, LINE_CUT_KEYS):
            return
        if cut["line"] not in c.lines:
            c.bad(w, f"line {cut['line']!r} is not a narration line ({_one_of(c.lines) or 'none'})")
        if "word" in cut and not (isinstance(cut["word"], str) and cut["word"].strip()):
            c.bad(w, "word must be a word of the line")
        if "nth" in cut:
            if "word" not in cut:
                c.bad(w, "nth is only for word")
            elif not (_int(cut["nth"]) and cut["nth"] >= 1):
                c.bad(w, f"nth {cut['nth']!r} must be a whole number >= 1")
    else:
        if not c.obj(cut, w, SLOT_CUT_KEYS):
            return
        if cut["slot"] not in c.slots:
            c.bad(w, f"slot {cut['slot']!r} is not a narration slot ({_one_of(c.slots) or 'none'})")
    c.enum(cut, "edge", CUT_EDGES, w)
    if "offset_f" in cut and not _int(cut["offset_f"]):
        c.bad(w, f"offset_f {cut['offset_f']!r} must be a whole number of frames")


def _emoji_only(text: Any) -> bool:
    return (isinstance(text, str) and bool(text)
            and not any(ch.isspace() or unicodedata.category(ch)[0] in "LN" for ch in text))


def shown_frames(bubbles: list[dict]) -> list[int]:
    """How many frames each bubble shows: its ``dur_f``, cut at the ``at_f`` of the next bubble on the same role
    that starts while it is still up, which replaces it in place (a stack such as one, two, then three scrolls)."""
    out = []
    for b in bubbles:
        end = b["at_f"] + b["dur_f"]
        later = [o["at_f"] for o in bubbles if o["role"] == b["role"] and b["at_f"] < o["at_f"] < end]
        out.append((min(later) if later else end) - b["at_f"])
    return out


def _bubbles(c: _Check, shot: dict, s: _Shot) -> None:
    """Emoji bubbles over cast heads: emoji only, inside the shot, each one shown with the bubbles that replace it
    for at least ``min_dur_f``, at most ``max_on_screen`` roles at once (``style.json`` ``bubble``)."""
    if "bubbles" not in shot:
        return
    if c.bubble is None:
        c.bad(s.where, f"bubbles are only for format {_one_of(NARRATED_FORMATS)}")
        return
    tokens = c.bubble
    good = []
    for j, b in enumerate(c.lst(shot, "bubbles", s.where)):
        w = f"{s.where} bubbles[{j}]"
        if not c.obj(b, w, BUBBLE_KEYS):
            continue
        role_ok = c.handle(b, "role", w, s)
        emoji = b.get("emoji")
        if not (isinstance(emoji, list) and 1 <= len(emoji) <= tokens["max_emoji"]):
            c.bad(w, f"emoji must be a list of 1-{tokens['max_emoji']} emoji")
        else:
            for e in emoji:
                if not _emoji_only(e):
                    c.bad(w, f"emoji {e!r} must be emoji only: no letter, digit or space")
        at_ok = c.frame(b, "at_f", w, s.frames)
        if "dur_f" in b and not (_int(b["dur_f"]) and b["dur_f"] > 0):
            c.bad(w, f"dur_f {b['dur_f']!r} must be a whole number of frames > 0")
        elif role_ok and at_ok and "dur_f" in b:
            if any(o["role"] == b["role"] and o["at_f"] == b["at_f"] for _, o in good):
                c.bad(w, f"a second bubble on {b['role']} at frame {b['at_f']}")
                continue
            good.append((j, b))
    items = [b for _, b in good]
    shown = shown_frames(items)
    spans = []
    for (j, b), n in zip(good, shown):
        w = f"{s.where} bubbles[{j}]"
        lo, hi = b["at_f"], b["at_f"] + n
        if s.frames is not None and hi > s.frames:
            c.bad(w, f"at_f {lo} + dur_f {b['dur_f']} runs past the shot's {s.frames} frames")
        spans.append((lo, hi, b["role"]))
        replaced = any(o["role"] == b["role"] and m < o["dur_f"] and o["at_f"] + m == lo for o, m in zip(items, shown))
        if not replaced:
            k = len(spans) - 1
            chain_end = hi
            while shown[k] < items[k]["dur_f"]:
                cut = items[k]["at_f"] + shown[k]
                k = next(i for i, o in enumerate(items) if o["role"] == b["role"] and o["at_f"] == cut)
                chain_end = cut + shown[k]
            if chain_end - lo < tokens["min_dur_f"]:
                c.bad(w, f"shows {chain_end - lo} frames from {lo}; a bubble shows {tokens['min_dur_f']} frames or "
                         f"more, with the bubbles that replace it")
    for lo, _, _ in sorted(spans):
        up = {role for a, z, role in spans if a <= lo < z}
        if len(up) > tokens["max_on_screen"]:
            c.bad(s.where, f"{len(up)} bubbles on screen at frame {lo}; give at most {tokens['max_on_screen']}")
            break


def _narration_files(c: _Check, doc: dict, base: Path) -> None:
    """The narration against its script (every line read once, in order) and, once the takes are aligned, its
    words file: the shots' frames must be the narration clock's (``cf.rbx.narration.resolve``)."""
    from cf.rbx import narration

    n = doc["narration"]
    path = base / n["script"]
    try:
        script = json.loads(path.read_text(encoding="utf-8"))
        ids = [ln["id"] for ln in script["lines"]]
    except (OSError, ValueError, KeyError, TypeError) as e:
        c.bad("narration", f"script {path} cannot be read ({e})")
        return
    last = None
    for lid in c.lines:
        if lid not in ids:
            c.bad("narration", f"line {lid!r} is not in the script {n['script']}")
        elif last is not None and ids.index(lid) < ids.index(last):
            c.bad("narration", f"line {lid} comes after {last}; the items read the script in order")
        else:
            last = lid
    missing = [lid for lid in ids if lid not in c.lines]
    if missing:
        c.warn("narration", f"script lines {_one_of(missing)} are not read")
    words = narration.words_file(doc, base)
    if not words.is_file():
        c.warn("narration", f"narration not timed: {words} does not exist; align the takes, then run "
                            f"python -m cf.rbx clock {base} --write")
        return
    if c.f.problems:
        return
    clock = narration.resolve(doc, base)
    for p in clock.problems:
        c.bad("narration", p)
    for i, shot in enumerate(doc["shots"] if not clock.problems else ()):
        n_f = clock.shots[shot["id"]][1]
        if shot["frames"] != n_f:
            c.bad(_where(i, shot), f"frames {shot['frames']}, the narration clock gives {n_f}; run "
                                   f"python -m cf.rbx clock {base} --write")
