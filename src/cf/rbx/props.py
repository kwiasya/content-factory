"""Read the Roblox family prop library (``cf-rbx-props/1``) without Blender.

``channels/roblox-family/props/manifest.json`` lists each prop an episode may name:
its model file (relative to the manifest), its size across in metres at role scale
1.0, the grip per hand (offset in metres and XYZ Euler degrees in the hand bone's
space) and its credit (title, author, licence, source). A model's origin is its
bottom centre. ``cf.rbx.blender.prop_library`` rebuilds the manifest from
``CATALOGUE``: downloads and original models with credit in glTF ``asset.extras``.
An optional sibling ``extras.json`` (``"schema": "cf-rbx-prop-extras/1"``; a file without it
is read the same, another schema is refused) maps prop IDs to ``carry``, ``lod_file``, ``vehicle`` and ``screen``.
A carrier may define its local ``carry`` point in metres. Pass ``prefer_lod=True``
to load the optional decimated model at the same size and grip. A ``vehicle`` gives
the model's ``nose`` axis (``+X``, ``-X``, ``+Y`` or ``-Y``), its horizontal ``axle``
axis across the nose (``X`` or ``Y``), ``wheel_radius_m`` at size_m and ``wheels``:
one list of model object names per wheel, the parts that roll together. A ``screen`` names the model's
UV-mapped mesh (``object``) that an episode's ``screens`` entries drive, and its ``uv_bounds``
(u_min, v_min, u_max, v_max), as a room screen in a set manifest.
"""

from __future__ import annotations

import json
import math
import re
import struct
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from cf.rbx import series_root
from cf.rbx.episode import HANDS, ID

SCHEMA = "cf-rbx-props/1"
EXTRAS_SCHEMA = "cf-rbx-prop-extras/1"
FIELDS = {"id", "file", "size_m", "grip", "title", "author", "licence", "source"}
CATALOGUE = {
    "burger": ("cheezburger_roblox.glb", .36),
    "ps5": ("ps5.glb", .58),
    "dualsense": ("dualsense-controller.glb", .285),
    "iphone": ("iphone-17-pro.glb", .26),
    "rc_truck": ("rc-short-course-truck.glb", .80),
    "game_case": ("plain-game-case.glb", .245),
    "transmitter": (None, .24),
    "paintbrush": (None, .27),
    "paint_tray": (None, .44),
    "plate": (None, .48),
    "cloche": (None, .38),
    "sponge": (None, .15),
    "basketball": (None, .30),
    "dishes": (None, .38),
    "tea_towel": (None, .23),
    "short_cable": (None, .50),
    "cable_plug": (None, .10),
    "plate_2": (None, .48),
    "plate_3": (None, .48),
    "plate_4": (None, .48),
    "iphone_2": ("iphone-17-pro.glb", .26),
    "tv_remote": (None, .28),
    "tv_remote_2": (None, .28),
    "router": (None, .38),
    "hot_sauce": (None, .30),
    "letter": (None, .24),
    "tray": (None, .46),
    "chalk": (None, .09),
    "driver_car": (None, 5.4),
    "police_car": (None, 5.4),
    "teacher_glasses": ("teacher_glasses.glb", .397),
    "teacher_glasses_cracked": ("teacher_glasses_cracked.glb", .397),
    "laptop": ("laptop.glb", .46),
    "coffee_cup": ("cup-coffee.glb", .14),
    "nameplate": (None, .32),
    "folder": (None, .34),
}
_FLAGS = re.compile("[\U0001F1E6-\U0001F1FF]")


@dataclass(frozen=True)
class Grip:
    offset: tuple[float, float, float]
    rotation_deg: tuple[float, float, float]


@dataclass(frozen=True)
class Vehicle:
    nose: str
    axle: str
    wheel_radius_m: float
    wheels: tuple[tuple[str, ...], ...]


@dataclass(frozen=True)
class Screen:
    object: str
    uv_bounds: tuple[float, float, float, float]


@dataclass(frozen=True)
class PropSpec:
    id: str
    file: Path
    size_m: float
    grip: dict[str, Grip]
    title: str
    author: str
    licence: str
    source: str
    carry: tuple[float, float, float] | None = None
    lod_file: Path | None = None
    vehicle: Vehicle | None = None
    screen: Screen | None = None


def props_path() -> Path:
    return series_root() / "props" / "manifest.json"


def _vector(value, where: str) -> tuple[float, float, float]:
    if not (isinstance(value, list) and len(value) == 3
            and all(type(v) in (int, float) and math.isfinite(v) for v in value)):
        raise ValueError(f"{where} must be [x, y, z]")
    return tuple(float(v) for v in value)


VEHICLE_FIELDS = {"nose", "axle", "wheel_radius_m", "wheels"}
NOSE_HEADING = {"+Y": 0.0, "-X": 90.0, "-Y": 180.0, "+X": 270.0}
NOSES = ("+X", "-X", "+Y", "-Y")


def _vehicle(raw, where: str) -> Vehicle:
    if not isinstance(raw, dict) or raw.keys() != VEHICLE_FIELDS:
        raise ValueError(f"{where}: vehicle needs exactly {sorted(VEHICLE_FIELDS)}")
    if raw["nose"] not in NOSES:
        raise ValueError(f"{where}: vehicle nose must be one of {list(NOSES)}")
    if raw["axle"] not in ("X", "Y") or raw["axle"] == raw["nose"][1]:
        raise ValueError(f"{where}: vehicle axle must be the horizontal axis across the nose")
    radius = raw["wheel_radius_m"]
    if type(radius) not in (int, float) or not (math.isfinite(radius) and radius > 0):
        raise ValueError(f"{where}: vehicle wheel_radius_m must be a positive number of metres")
    wheels = raw["wheels"]
    if not (isinstance(wheels, list) and wheels and all(
            isinstance(w, list) and w and all(isinstance(n, str) and n for n in w) for w in wheels)):
        raise ValueError(f"{where}: vehicle wheels must be non-empty lists of object names")
    names = [n for w in wheels for n in w]
    if len(set(names)) != len(names):
        raise ValueError(f"{where}: vehicle wheels name an object twice")
    return Vehicle(raw["nose"], raw["axle"], float(radius), tuple(tuple(w) for w in wheels))


SCREEN_FIELDS = {"object", "uv_bounds"}


def _screen(raw, where: str) -> Screen:
    if not isinstance(raw, dict) or raw.keys() != SCREEN_FIELDS:
        raise ValueError(f"{where}: screen needs exactly {sorted(SCREEN_FIELDS)}")
    if not (isinstance(raw["object"], str) and raw["object"].strip()):
        raise ValueError(f"{where}: screen object must name a mesh of the model")
    bounds = raw["uv_bounds"]
    if not (isinstance(bounds, list) and len(bounds) == 4
            and all(type(v) in (int, float) and math.isfinite(v) for v in bounds)
            and bounds[0] < bounds[2] and bounds[1] < bounds[3]):
        raise ValueError(f"{where}: screen uv_bounds must be [u_min, v_min, u_max, v_max] with min below max")
    return Screen(raw["object"], tuple(float(v) for v in bounds))


def _model_path(raw, directory: Path, where: str) -> Path:
    file = PurePosixPath(raw) if isinstance(raw, str) else None
    if file is None or file.is_absolute() or ".." in file.parts or not (directory / file).is_file():
        raise ValueError(f"{where} must name a model inside {directory}")
    return directory / file


def _prop(raw, directory: Path, extras: dict, prefer_lod: bool) -> PropSpec:
    if not isinstance(raw, dict) or raw.keys() != FIELDS:
        raise ValueError(f"a prop needs exactly the fields {sorted(FIELDS)}")
    where = f"prop {raw['id']!r}"
    if not (isinstance(raw["id"], str) and ID.fullmatch(raw["id"])):
        raise ValueError(f"{where}: invalid id")
    file = _model_path(raw["file"], directory, f"{where}: file")
    options = extras.get(raw["id"], {})
    if not isinstance(options, dict) or options.keys() - {"carry", "lod_file", "vehicle", "screen"}:
        raise ValueError(f"{where}: extras accepts only carry, lod_file, vehicle and screen")
    vehicle = _vehicle(options["vehicle"], where) if "vehicle" in options else None
    screen = _screen(options["screen"], where) if "screen" in options else None
    lod = _model_path(options["lod_file"], directory, f"{where}: lod_file") if "lod_file" in options else None
    carry = _vector(options["carry"], f"{where}: carry") if "carry" in options else None
    if type(raw["size_m"]) not in (int, float) or raw["size_m"] <= 0:
        raise ValueError(f"{where}: size_m must be a positive number of metres")
    if not isinstance(raw["grip"], dict) or set(raw["grip"]) != set(HANDS):
        raise ValueError(f"{where}: grip needs one entry per hand {list(HANDS)}")
    grip = {}
    for hand, value in raw["grip"].items():
        if not isinstance(value, dict) or set(value) != {"offset", "rotation_deg"}:
            raise ValueError(f"{where}: grip.{hand} needs offset and rotation_deg")
        grip[hand] = Grip(_vector(value["offset"], f"{where} grip.{hand}.offset"),
                          _vector(value["rotation_deg"], f"{where} grip.{hand}.rotation_deg"))
    for field in ("title", "author", "licence", "source"):
        if not (isinstance(raw[field], str) and raw[field].strip()):
            raise ValueError(f"{where}: {field} must be non-empty text")
    return PropSpec(raw["id"], lod if prefer_lod and lod else file, float(raw["size_m"]), grip,
                    raw["title"], raw["author"], raw["licence"], raw["source"], carry, lod, vehicle, screen)


def load_props(path: Path | str | None = None, *, prefer_lod: bool = False) -> dict[str, PropSpec]:
    path = Path(path).expanduser() if path is not None else props_path()
    doc = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict) or doc.get("schema") != SCHEMA or not isinstance(doc.get("props"), list):
        raise ValueError(f"{path}: expected {SCHEMA} with a props list")
    sidecar = path.with_name("extras.json")
    extras = json.loads(sidecar.read_text(encoding="utf-8")) if sidecar.exists() else {}
    if not isinstance(extras, dict):
        raise ValueError(f"{sidecar}: expected an object keyed by prop id")
    if extras.pop("schema", EXTRAS_SCHEMA) != EXTRAS_SCHEMA:
        raise ValueError(f"{sidecar}: expected schema {EXTRAS_SCHEMA}")
    props = {}
    for raw in doc["props"]:
        prop = _prop(raw, path.parent, extras, prefer_lod)
        if prop.id in props:
            raise ValueError(f"{path}: duplicate prop id {prop.id!r}")
        props[prop.id] = prop
    return props


def glb_credit(path: Path | str) -> dict[str, str]:
    """Title, author, licence and source from a glb's ``asset.extras`` (as Sketchfab writes them)."""
    with Path(path).open("rb") as stream:
        header = stream.read(20)
        if len(header) != 20:
            raise ValueError(f"{path}: not a binary glTF")
        magic, version, _, length, kind = struct.unpack("<4sIIII", header)
        if magic != b"glTF" or version != 2 or kind != 0x4E4F534A:
            raise ValueError(f"{path}: not a binary glTF")
        extras = json.loads(stream.read(length))["asset"].get("extras", {})
    credit = {}
    for field, key in (("title", "title"), ("author", "author"), ("licence", "license"), ("source", "source")):
        value = extras.get(key)
        credit[field] = " ".join(_FLAGS.sub("", value).split()) if isinstance(value, str) else ""
    missing = [field for field, value in credit.items() if not value]
    if missing:
        raise ValueError(f"{path}: no {', '.join(missing)} in asset.extras")
    if credit["licence"].split()[0] not in {"CC-BY-4.0", "CC0", "CC0-1.0", "original"}:
        raise ValueError(f"{path}: unsupported prop licence {credit['licence']!r}")
    return credit
