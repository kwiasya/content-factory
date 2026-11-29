"""Load the per-role manifests under the Roblox family channel's cast directory.

The schema is ``cf-rbx-character/1``. All asset paths in a manifest are relative
to the cast directory. Use ``load_character`` before handing a role to Blender.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import struct
from pathlib import Path, PurePosixPath
from typing import Any

from cf.rbx import series_root
from cf.rbx.episode import BODY_ROLES, BONES, SKELETON

SCHEMA = "cf-rbx-character/1"
DEFAULT_OUTFIT = "default"
HEAD_BONE = "mixamorig:Head"
BODY_HEIGHT_M = 1.8
FRONT_AXIS = "+Y"
CLOTHING_UV = "ClassicClothing"
FACE_UV = "FaceDecalUV"
CLOTHING_SIZE = (585, 559)
FACE_SIZE = (512, 512)

TORSO = {
    "R": (165, 74, 64, 128), "F": (231, 74, 128, 128),
    "L": (361, 74, 64, 128), "B": (427, 74, 128, 128),
    "U": (231, 8, 128, 64), "D": (231, 204, 128, 64),
}
RIGHT = {
    "L": (19, 355, 64, 128), "B": (85, 355, 64, 128),
    "R": (151, 355, 64, 128), "F": (217, 355, 64, 128),
    "U": (217, 289, 64, 64), "D": (217, 485, 64, 64),
}
LEFT = {
    "F": (308, 355, 64, 128), "L": (374, 355, 64, 128),
    "B": (440, 355, 64, 128), "R": (506, 355, 64, 128),
    "U": (308, 289, 64, 64), "D": (308, 485, 64, 64),
}

PALETTES = {
    "big_bro": {"tee": "#191d24", "edge": "#292e36", "trousers": "#6f7985", "waist": "#5b6572",
                "stitch": "#949eaa", "boots": "#222831", "sole": "#181e25"},
    "lil_bro": {"tee": "#f5d800", "edge": "#d0a900", "trousers": "#ffd739", "waist": "#e4b822",
                "stitch": "#ffe674", "boots": "#e8a500", "sole": "#bc710c"},
    "mom": {"tee": "#36a362", "edge": "#225e3c", "trousers": "#34608c", "waist": "#27486d",
            "stitch": "#5c82a6", "boots": "#f4e4ce", "sole": "#beab90", "stripe": "#d5edc5"},
    "dad": {"tee": "#657445", "edge": "#444f30", "trousers": "#645d52", "waist": "#544d43",
            "stitch": "#877e6b", "boots": "#34332c", "sole": "#24231e",
            "camo": ("#4b5733", "#343f2f", "#8b8b56", "#a49a6b")},
}

GROOM = {"dad": "#3a281c"}
GROOM_GAP_PX = 6
GROOM_INK = .05
MOUSTACHE_ALPHA = .99
MOUSTACHE = ((256, 242), (284, 240), (302, 250), (306, 272), (292, 274), (276, 264), (256, 268),
             (236, 264), (220, 274), (206, 272), (210, 250), (228, 240))

BASE_MESH = "bases/bacon/roblox-bacon-hair.glb"
FACE_CENTER_Z = .46
FACE_SPAN = 1.04
FACE_EYES_TOP_V = 1 - 150 / FACE_SIZE[1]
FRINGE_CLEAR_V = .84
FRINGE_TOP_V = .95
FRINGE_HALF_U = .33
FRINGE_EDGE_U = .04
FRINGE_EDGE_M = .04
BASE_SHA256 = "5683e05eaf1e8d2a91d1a82915e6ea5a0098033ec201454d3509b9a4b0e30e0b"


class CastError(ValueError):
    """The cast manifest or one of its assets is invalid."""


def default_cast_root() -> Path:
    return series_root() / "cast"


def asset_path(cast_root: Path, value: Any) -> Path:
    """Resolve a manifest asset, keeping both the path and symlink target inside the cast."""
    if not isinstance(value, str) or not value or re.search(r"[:\\\x00]", value) or value.startswith(("/", "~")):
        raise CastError(f"expected a cast-relative path, got {value!r}")
    relative = PurePosixPath(value)
    if not relative.parts or ".." in relative.parts:
        raise CastError(f"expected a cast-relative path, got {value!r}")
    root = cast_root.resolve()
    path = (root / relative).resolve()
    if not path.is_relative_to(root):
        raise CastError(f"asset escapes the cast directory: {value!r}")
    return path


def _object(value: Any, field: str, required: str, optional: str = "") -> dict:
    if not isinstance(value, dict):
        raise CastError(f"{field}: expected an object")
    required_keys = set(required.split())
    missing = required_keys - value.keys()
    unknown = value.keys() - required_keys - set(optional.split())
    if missing or unknown:
        raise CastError(f"{field}: missing {sorted(missing)}, unknown {sorted(unknown)}")
    return value


def _text(value: Any, field: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise CastError(f"{field}: expected non-empty text")


def _number(value: Any, field: str, *, positive: bool = False) -> None:
    if (
        type(value) not in (int, float)
        or not -math.inf < value < math.inf
        or (positive and value <= 0)
    ):
        raise CastError(f"{field}: expected a {'positive ' if positive else ''}finite number")


def _list(value: Any, field: str, size: int | None = None) -> list:
    if not isinstance(value, list) or (size is not None and len(value) != size):
        raise CastError(f"{field}: expected a list" + (f" with {size} items" if size is not None else ""))
    return value


def _match(value: Any, field: str, pattern: str) -> None:
    if not isinstance(value, str) or re.fullmatch(pattern, value) is None:
        raise CastError(f"{field}: invalid value {value!r}")


def _equals(value: Any, field: str, expected: str) -> None:
    if value != expected:
        raise CastError(f"{field}: expected {expected!r}, got {value!r}")


def _attachment(value: Any, field: str, *, skinned: bool, outfits: dict | None = None) -> str | None:
    if skinned and isinstance(value, dict) and value.get("mount") == "skinned_base":
        attachment = _object(value, field, "id mount mesh_node")
        _text(attachment["id"], f"{field}.id")
        _equals(attachment["mesh_node"], f"{field}.mesh_node", "Object_46")
        return None
    attachment = _object(value, field, "id mount mesh_path bone translation rotation_degrees_xyz scale",
                         "outfits" if outfits is not None else "")
    if "outfits" in attachment:
        ids = _list(attachment["outfits"], f"{field}.outfits")
        if not ids or any(not isinstance(o, str) or o not in outfits for o in ids) or len(set(ids)) != len(ids):
            raise CastError(f"{field}.outfits: expected distinct outfit ids from skin.outfits, got {ids!r}")
    _text(attachment["id"], f"{field}.id")
    _equals(attachment["mount"], f"{field}.mount", "bone")
    bone = attachment["bone"]
    if not isinstance(bone, str) or bone not in BONES:
        raise CastError(f"{field}.bone: unknown Mixamo bone {bone!r}")
    for field_name in ("translation", "rotation_degrees_xyz"):
        name = f"{field}.{field_name}"
        for coordinate in _list(attachment[field_name], name, 3):
            _number(coordinate, name)
    _number(attachment["scale"], f"{field}.scale", positive=True)
    return attachment["mesh_path"]


def _check_png(path: Path, size: tuple[int, int]) -> None:
    with path.open("rb") as file:
        header = file.read(26)
    if len(header) != 26 or header[:16] != b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR":
        raise CastError(f"{path}: expected a PNG")
    if struct.unpack(">II", header[16:24]) != size:
        raise CastError(f"{path}: expected a {size[0]}×{size[1]} PNG")


def validate_character(doc: Any, cast_root: Path, *, role: str | None = None) -> None:
    """Validate the manifest, asset paths, image dimensions and source rig hash.

    Raise ``CastError`` on the first problem. Loading and validation need no Blender
    or image-library imports.
    """
    doc = _object(doc, "character", "schema id role base_body skin hair accessories colors face_set voice_set credits")
    _equals(doc["schema"], "schema", SCHEMA)
    if doc["role"] not in BODY_ROLES:
        raise CastError(f"role: unknown body role {doc['role']!r}")
    if role is not None:
        _equals(doc["role"], "role", role)
    _equals(doc["id"], "id", doc["role"])

    base = _object(doc["base_body"], "base_body", "path sha256 skeleton head_bone normal_height front_axis")
    _equals(base["skeleton"], "base_body.skeleton", SKELETON)
    _equals(base["head_bone"], "base_body.head_bone", HEAD_BONE)
    _equals(base["front_axis"], "base_body.front_axis", FRONT_AXIS)
    _equals(base["sha256"], "base_body.sha256", BASE_SHA256)
    _number(base["normal_height"], "base_body.normal_height", positive=True)
    if base["normal_height"] != BODY_HEIGHT_M:
        raise CastError(f"base_body.normal_height must be the series body height {BODY_HEIGHT_M} m")
    skin = _object(doc["skin"], "skin", "uv_layer outfits")
    _equals(skin["uv_layer"], "skin.uv_layer", CLOTHING_UV)
    outfits = skin["outfits"]
    if not isinstance(outfits, dict) or DEFAULT_OUTFIT not in outfits:
        raise CastError(f"skin.outfits: expected a map with a {DEFAULT_OUTFIT!r} outfit")
    textures = []
    for outfit_id, outfit in outfits.items():
        _match(outfit_id, "skin.outfits", r"[a-z0-9][a-z0-9_-]*")
        outfit = _object(outfit, f"skin.outfits.{outfit_id}", "shirt pants")
        textures.extend((outfit["shirt"], outfit["pants"]))
    face = _object(doc["face_set"], "face_set", "id uv_layer fallback", "under")
    _match(face["id"], "face_set.id", r"[a-z][a-z0-9_-]*")
    _equals(face["uv_layer"], "face_set.uv_layer", FACE_UV)
    if doc["voice_set"] is not None:
        _match(doc["voice_set"], "voice_set", r"[a-z][a-z0-9_-]*")

    colors = _object(doc["colors"], "colors", "skin", "hair_ramp")
    _match(colors["skin"], "colors.skin", r"#[0-9a-fA-F]{6}")
    if "hair_ramp" in colors:
        for color in _list(colors["hair_ramp"], "colors.hair_ramp", 3):
            _match(color, "colors.hair_ramp", r"#[0-9a-fA-F]{6}")

    attachments = []
    if doc["hair"] is not None:
        path = _attachment(doc["hair"], "hair", skinned=True)
        if path is not None:
            attachments.append(path)
        elif "hair_ramp" not in colors:
            raise CastError("colors.hair_ramp: required for skinned base hair")
    attachments.extend(
        _attachment(entry, f"accessories[{index}]", skinned=False, outfits=outfits)
        for index, entry in enumerate(_list(doc["accessories"], "accessories"))
    )

    base_path = asset_path(cast_root, base["path"])
    credited_base = False
    for index, value in enumerate(_list(doc["credits"], "credits")):
        field = f"credits[{index}]"
        credit = _object(value, field, "assets title author source license changes", "license_url")
        for key in credit.keys() - {"assets"}:
            _text(credit[key], f"{field}.{key}")
        assets = [asset_path(cast_root, path) for path in _list(credit["assets"], f"{field}.assets")]
        if not assets:
            raise CastError(f"{field}.assets: expected at least one asset")
        if base_path in assets and credit["license"] == "CC-BY-4.0":
            _equals(credit.get("license_url"), f"{field}.license_url", "https://creativecommons.org/licenses/by/4.0/")
            credited_base = True
    if not credited_base:
        raise CastError("credits: the base body needs a CC-BY-4.0 credit")

    try:
        with base_path.open("rb") as file:
            if hashlib.file_digest(file, "sha256").hexdigest() != base["sha256"]:
                raise CastError(f"{base_path}: rig hash differs from the calibrated Bacon source")
        faces = [face[key] for key in ("fallback", "under") if key in face]
        for value, size in [*((texture, CLOTHING_SIZE) for texture in textures), *((f, FACE_SIZE) for f in faces)]:
            _check_png(asset_path(cast_root, value), size)
        for value in attachments:
            path = asset_path(cast_root, value)
            with path.open("rb") as file:
                if file.read(4) != b"glTF":
                    raise CastError(f"{path}: expected a GLB attachment")
    except OSError as error:
        raise CastError(str(error)) from error


def outfit_textures(doc: dict, outfit: str | None = None) -> dict:
    """Return the ``{"shirt", "pants"}`` paths of a validated manifest's outfit; None is the default."""
    outfits = doc["skin"]["outfits"]
    outfit = outfit or DEFAULT_OUTFIT
    if outfit not in outfits:
        raise CastError(f"{doc['role']}: unknown outfit {outfit!r}, have {sorted(outfits)}")
    return outfits[outfit]


def worn(accessory: dict, outfit: str | None = None) -> bool:
    """Whether a manifest accessory is worn in ``outfit`` (None: the default); one without ``outfits`` always is."""
    outfits = accessory.get("outfits")
    return outfits is None or (outfit or DEFAULT_OUTFIT) in outfits


def load_character(role: str, *, cast_root: Path | str | None = None) -> dict:
    """Read and validate ``characters/<role>/character.json``."""
    if role not in BODY_ROLES:
        raise CastError(f"unknown body role {role!r}")
    root = Path(cast_root).expanduser() if cast_root is not None else default_cast_root()
    path = asset_path(root, f"characters/{role}/character.json")
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        validate_character(doc, root, role=role)
    except (OSError, UnicodeError, ValueError) as error:
        raise CastError(f"{path}: {error}") from error
    return doc


def _shade(color: str, amount: int) -> tuple[int, int, int, int]:
    return tuple(max(0, min(255, int(color[i:i + 2], 16) + amount)) for i in (1, 3, 5)) + (255,)


def _fabric(size: tuple[int, int], dye: str, seed: int):
    import random

    from PIL import Image

    width, height = size
    rng = random.Random(seed)
    image = Image.new("RGBA", size)
    image.putdata([_shade(dye, round(1.6 * math.sin(x * .24) + rng.choice((-2, -1, 0, 1, 2))))
                   for _ in range(height) for x in range(width)])
    return image


def _shirt_panel(role: str, zone: str, face: str, size: tuple[int, int], colors: dict, seed: int):
    import random

    from PIL import ImageDraw

    w, h = size
    image = _fabric(size, colors["tee"], seed)
    draw = ImageDraw.Draw(image)
    if "stripe" in colors and face in "FLRB":
        for y in range(12, h, 18):
            draw.rectangle((0, y, w - 1, min(y + 5, h - 1)), colors["stripe"])
    if "camo" in colors and face in "FLRB":
        rng = random.Random(seed)
        for _ in range(23):
            cx, cy = rng.randint(-12, w + 12), rng.randint(-10, h + 10)
            rx, ry = rng.randint(7, 19), rng.randint(4, 11)
            points = [(cx + round(rx * math.cos(a) * rng.uniform(.55, 1.1)),
                       cy + round(ry * math.sin(a) * rng.uniform(.55, 1.1)))
                      for a in (j * math.tau / 8 for j in range(8))]
            draw.polygon(points, rng.choice(colors["camo"]))
    clear = (0, 0, 0, 0)
    if zone == "torso":
        if face in "FLRB":
            draw.line((0, h - 5, w, h - 5), colors["edge"], 2)
        if face in "FB":
            depth = 14 if face == "F" else 8
            draw.ellipse((w // 2 - 22, -depth, w // 2 + 22, depth), colors["edge"])
            draw.ellipse((w // 2 - 18, -depth, w // 2 + 18, max(3, depth - 5)), clear)
        if face == "F" and role == "lil_bro":
            draw.rounded_rectangle((81, 33, 102, 53), radius=3, fill="#ffe659", outline="#c59000", width=1)
            draw.line((83, 38, 100, 38), "#fff383", 1)
        if face == "U":
            draw.ellipse((w // 2 - 19, h // 2 - 17, w // 2 + 19, h // 2 + 17), clear)
    elif face in "FLRB":
        hem = 55
        draw.rectangle((0, hem - 4, w - 1, hem), colors["edge"])
        draw.line((0, hem - 5, w - 1, hem - 5), _shade(colors["tee"], 12), 1)
        draw.rectangle((0, hem + 1, w - 1, h - 1), clear)
    elif face == "D":
        draw.rectangle((0, 0, w - 1, h - 1), clear)
    return image


def _pants_panel(zone: str, face: str, size: tuple[int, int], colors: dict, seed: int):
    from PIL import ImageDraw

    w, h = size
    image = _fabric(size, colors["trousers"], seed)
    draw = ImageDraw.Draw(image)
    clear = (0, 0, 0, 0)
    if zone == "torso":
        if face in "FLRB":
            draw.rectangle((0, 0, w - 1, 111), clear)
            draw.line((0, 112, w - 1, 112), colors["waist"], 3)
        if face == "U":
            draw.rectangle((0, 0, w - 1, h - 1), clear)
        return image
    if face in "FLRB":
        draw.rectangle((0, 0, w - 1, 4), colors["waist"])
        if face in "LR":
            draw.line((w // 2, 4, w // 2, 92), colors["waist"], 1)
        if face == "F":
            draw.line([(1, 0), (7, 11), (12, 18), (w - 13, 18), (w - 8, 11), (w - 2, 0)], colors["waist"], 1)
        if face == "B":
            draw.line((20, 13, 20, 32, 42, 32, 42, 13, 20, 13), colors["waist"], 1)
        draw.rectangle((0, 91, w - 1, h - 1), colors["boots"])
        draw.line((0, 91, w - 1, 91), colors["stitch"], 1)
        if face == "F":
            for y in (100, 105, 110):
                draw.line((22, y, 42, y), _shade(colors["boots"], 20), 2)
        draw.rectangle((0, 120, w - 1, h - 1), colors["sole"])
    elif face == "D":
        draw.rectangle((0, 0, w - 1, h - 1), colors["sole"])
    return image


def paint_clothing(role: str) -> dict:
    """Paint the role's original shirt and pants as transparent 585×559 classic templates.

    Returns ``{"shirt": Image, "pants": Image}`` (Pillow RGBA). Seeded, so a rebuild is byte-stable.
    """
    from PIL import Image

    if role not in PALETTES:
        raise CastError(f"no clothing palette for {role!r}")
    colors = PALETTES[role]
    images = {}
    for kind in ("shirt", "pants"):
        atlas = Image.new("RGBA", CLOTHING_SIZE)
        for zone_index, (zone, boxes) in enumerate((("torso", TORSO), ("right", RIGHT), ("left", LEFT))):
            for face_index, (face, (x, y, w, h)) in enumerate(boxes.items()):
                seed = zone_index * len(boxes) + face_index
                piece = (_shirt_panel(role, zone, face, (w, h), colors, seed) if kind == "shirt"
                         else _pants_panel(zone, face, (w, h), colors, seed))
                atlas.paste(piece, (x, y))
        images[kind] = atlas
    return images


def paint_groom(role: str):
    """The role's facial hair as a face-decal-sized RGBA layer that sits under every face decal, or None.

    Dad's is jaw stubble (partly transparent, flecked) and a solid moustache between the two eye columns,
    above the top of an open mouth, so his face reads as an adult's in a close-up whatever expression is on top.
    """
    import random

    from PIL import Image, ImageDraw, ImageFilter

    color = GROOM.get(role)
    if color is None:
        return None
    size = FACE_SIZE[0]
    rgb = tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))
    jaw = Image.new("L", FACE_SIZE)
    draw = ImageDraw.Draw(jaw)
    draw.rounded_rectangle((70, 352, size - 70, size + 48), radius=90, fill=150)
    draw.ellipse((150, 300, size - 150, 420), fill=150)
    draw.ellipse((200, 330, size - 200, 372), fill=0)
    jaw = jaw.filter(ImageFilter.GaussianBlur(10))
    flecks = Image.new("L", FACE_SIZE)
    dots = ImageDraw.Draw(flecks)
    rng = random.Random(3)
    for _ in range(1400):
        x, y = rng.randint(60, size - 60), rng.randint(300, size)
        dots.ellipse((x - 2, y - 2, x + 2, y + 2), fill=90)
    flecks = Image.composite(flecks, Image.new("L", FACE_SIZE), jaw.point(lambda a: 255 if a > 60 else 0))
    image = Image.new("RGBA", FACE_SIZE)
    for alpha in (jaw, flecks):
        layer = Image.new("RGBA", FACE_SIZE, rgb + (0,))
        layer.putalpha(alpha)
        image.alpha_composite(layer)
    ImageDraw.Draw(image).polygon(MOUSTACHE, fill=rgb + (255,))
    return image


def clip_groom(groom, *faces):
    """``groom`` (a face-sized float RGBA array) with its ink cleared within ``GROOM_GAP_PX`` of the ink of any of
    ``faces``, so no expression ever touches Dad's facial hair; a face and its blink clip by both, so a blink leaves
    the groom as it was. When the faces take half the moustache, they take all of it, since a stub of one would
    read as a smudge. All arrays share one row order, as either PIL or Blender has it."""
    import numpy as np

    ink = np.any([np.asarray(face)[..., 3] > GROOM_INK for face in faces], axis=0)
    r = GROOM_GAP_PX
    padded = np.pad(ink, r)
    near = np.zeros_like(ink)
    h, w = ink.shape
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            if dx * dx + dy * dy <= r * r:
                near |= padded[r + dy:r + dy + h, r + dx:r + dx + w]
    out = np.array(groom, copy=True)
    moustache = out[..., 3] > MOUSTACHE_ALPHA
    out[..., 3][near] = 0
    if (out[..., 3] > MOUSTACHE_ALPHA).sum() * 2 < moustache.sum():
        out[..., 3][moustache] = 0
    return out


def write_clothing(role: str, *, cast_root: Path | str | None = None) -> list[Path]:
    """Write the default outfit, ``characters/<role>/textures/{shirt,pants}.png``, from ``paint_clothing``,
    and the role's ``groom.png`` from ``paint_groom`` when it has one."""
    root = Path(cast_root).expanduser() if cast_root is not None else default_cast_root()
    written = []
    images = paint_clothing(role)
    groom = paint_groom(role)
    if groom is not None:
        images["groom"] = groom
    for kind, image in images.items():
        path = asset_path(root, f"characters/{role}/textures/{kind}.png")
        path.parent.mkdir(parents=True, exist_ok=True)
        image.save(path)
        written.append(path)
    return written


if __name__ == "__main__":
    import sys

    for written in (write_clothing(role) for role in sys.argv[1:] or PALETTES):
        for path in written:
            print(path)


def _face_frame(lo, hi):
    return (lo[0] + hi[0]) / 2, lo[2] + FACE_CENTER_Z * (hi[2] - lo[2]), FACE_SPAN * (hi[0] - lo[0])


def face_v(z: float, lo, hi) -> float:
    """The face decal's v (0 the chin side, 1 the top) at height ``z`` on a head with bounds ``lo``, ``hi``."""
    _, center_z, span = _face_frame(lo, hi)
    return .5 + (z - center_z) / span


def _step(t: float) -> float:
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def lift_fringe(points: list, lo, hi) -> list:
    """Hair vertices ``(x, y, z)`` in the head's rest frame (+Y the face) with the locks hanging in front of
    the eyes squeezed up towards ``FRINGE_TOP_V`` until the lowest clears ``FRINGE_CLEAR_V`` on the face
    decal; hair beside or behind the face, and above the top, stays."""
    center_x, center_z, span = _face_frame(lo, hi)
    top, clear = (center_z + (v - .5) * span for v in (FRINGE_TOP_V, FRINGE_CLEAR_V))

    def weight(x, y):
        across = FRINGE_HALF_U + FRINGE_EDGE_U - abs(x - center_x) / span
        return _step(across / FRINGE_EDGE_U) * _step((y - hi[1] + FRINGE_EDGE_M) / FRINGE_EDGE_M)

    low = min((z for x, y, z in points if weight(x, y) > 0 and z < top), default=top)
    if low >= clear:
        return list(points)
    squeeze = (top - clear) / (top - low)
    out = []
    for x, y, z in points:
        w = weight(x, y) if z < top else 0.0
        out.append((x, y, z + w * ((top - (top - z) * squeeze) - z)) if w else (x, y, z))
    return out
