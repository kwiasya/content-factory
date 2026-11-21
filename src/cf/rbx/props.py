"""Read the Roblox family prop library (``cf-rbx-props/1``) without Blender.

``channels/roblox-family/props/manifest.json`` lists each prop an episode may name:
its model file (relative to the manifest), its size across in metres at role scale
1.0, the grip per hand (offset in metres and XYZ Euler degrees in the hand bone's
space) and its credit (title, author, licence, source). A model's origin is its
bottom centre. ``cf.rbx.blender.prop_library`` rebuilds the manifest from
``CATALOGUE``: Sketchfab downloads whose glTF ``asset.extras`` carry the credit.
"""

from __future__ import annotations

import json
import re
import struct
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from cf.rbx import series_root
from cf.rbx.episode import HANDS, ID

SCHEMA = "cf-rbx-props/1"
FIELDS = {"id", "file", "size_m", "grip", "title", "author", "licence", "source"}
CATALOGUE = {"burger": ("cheezburger_roblox.glb", 0.36)}
_FLAGS = re.compile("[\U0001F1E6-\U0001F1FF]")


@dataclass(frozen=True)
class Grip:
    offset: tuple[float, float, float]
    rotation_deg: tuple[float, float, float]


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


def props_path() -> Path:
    return series_root() / "props" / "manifest.json"


def _vector(value, where: str) -> tuple[float, float, float]:
    if not (isinstance(value, list) and len(value) == 3 and all(type(v) in (int, float) for v in value)):
        raise ValueError(f"{where} must be [x, y, z]")
    return tuple(float(v) for v in value)


def _prop(raw, directory: Path) -> PropSpec:
    if not isinstance(raw, dict) or set(raw) != FIELDS:
        raise ValueError(f"a prop needs exactly the fields {sorted(FIELDS)}")
    where = f"prop {raw['id']!r}"
    if not (isinstance(raw["id"], str) and ID.fullmatch(raw["id"])):
        raise ValueError(f"{where}: invalid id")
    file = PurePosixPath(raw["file"]) if isinstance(raw["file"], str) else None
    if file is None or file.is_absolute() or ".." in file.parts or not (directory / file).is_file():
        raise ValueError(f"{where}: file must name a model inside {directory}")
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
    return PropSpec(raw["id"], directory / file, float(raw["size_m"]), grip,
                    raw["title"], raw["author"], raw["licence"], raw["source"])


def load_props(path: Path | str | None = None) -> dict[str, PropSpec]:
    path = Path(path).expanduser() if path is not None else props_path()
    doc = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict) or doc.get("schema") != SCHEMA or not isinstance(doc.get("props"), list):
        raise ValueError(f"{path}: expected {SCHEMA} with a props list")
    props = {}
    for raw in doc["props"]:
        prop = _prop(raw, path.parent)
        if prop.id in props:
            raise ValueError(f"{path}: duplicate prop id {prop.id!r}")
        props[prop.id] = prop
    return props


def glb_credit(path: Path | str) -> dict[str, str]:
    """Title, author, licence and source from a glb's ``asset.extras`` (as Sketchfab writes them)."""
    data = Path(path).read_bytes()
    magic, _, _, length, kind = struct.unpack_from("<4sIIII", data)
    if magic != b"glTF" or kind != 0x4E4F534A:
        raise ValueError(f"{path}: not a binary glTF")
    extras = json.loads(data[20:20 + length])["asset"].get("extras", {})
    credit = {field: " ".join(_FLAGS.sub("", str(extras.get(key, ""))).split())
              for field, key in (("title", "title"), ("author", "author"), ("licence", "license"),
                                 ("source", "source"))}
    missing = [field for field, value in credit.items() if not value]
    if missing:
        raise ValueError(f"{path}: no {', '.join(missing)} in asset.extras")
    return credit
