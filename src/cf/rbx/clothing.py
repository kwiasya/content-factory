"""Classic Roblox shirts and pants for the town roles, dyed from fabric swatches generated locally.

``write_swatches`` renders each ``SWATCHES`` fabric with Z-Image Turbo in a running ComfyUI (``cf.toon.comfy``)
to ``<cast>/clothing/swatches/<name>.png``, with its provenance beside it. ``paint_outfit`` keeps the family's
flat, saturated look: every panel takes the outfit's own colour and the swatch adds only a faint weave, then
each costume's details (collars, apron, tie, vest, badge, hood) are drawn panel by panel on the 585×559 classic
template (``cast.TORSO``, ``RIGHT``, ``LEFT``). ``write_outfits(role)`` writes every outfit of ``OUTFITS[role]``:
``default`` to ``characters/<role>/textures/{shirt,pants}.png``, any other to ``textures/<outfit>/``; an outfit
given as another outfit's id wears that one's textures. Seeded swatch crops, so a rewrite is byte-stable.

Run ``python -m cf.rbx.clothing swatches`` (needs ComfyUI) and then ``python -m cf.rbx.clothing write [ROLE...]``.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

from cf.rbx.cast import CLOTHING_SIZE, LEFT, RIGHT, TORSO, CastError, asset_path, default_cast_root

SWATCH_SIZE = 512
DETAIL_SIZE = 256
SWATCH_PROMPT = ("Seamless macro photograph of plain {}, flat top-down view filling the whole frame, uniform "
                 "neutral mid grey, soft even light, no folds, no seams, no objects, no text")
SWATCHES = {
    "cotton": ("cotton t-shirt jersey fabric", 4101),
    "knit": ("chunky knitted wool sweater fabric", 4102),
    "denim": ("denim twill fabric", 4103),
    "twill": ("cotton twill trouser fabric", 4104),
    "fleece": ("brushed cotton fleece hoodie fabric", 4105),
    "tweed": ("wool tweed jacket fabric", 4106),
}
WEAVE = {"cotton": 2.5, "knit": 5., "denim": 4., "twill": 3., "fleece": 2.5, "tweed": 5.}


def _top(cloth, dye, sleeves="short", trim=None, **details):
    return {"cloth": cloth, "dye": dye, "sleeves": sleeves, "trim": trim or _darker(dye), **details}


def _bottom(cloth, dye, shoes, sole=None, **details):
    return {"cloth": cloth, "dye": dye, "shoes": shoes, "sole": sole or _darker(shoes, 30), **details}


def _darker(color, amount=40):
    return "#" + "".join(f"{max(0, int(color[i:i + 2], 16) - amount):02x}" for i in (1, 3, 5))


def _outfit(top, bottom):
    return {"shirt": top, "pants": bottom}


SCHOOL = _bottom("twill", "#3b3f4a", "#1d1d22")
OUTFITS = {
    "mailman": {"default": _outfit(_top("cotton", "#3d7bd8", collar="#2a5cad", pocket=True, buttons="#e8eef8"),
                                   _bottom("twill", "#26324f", "#2a2522"))},
    "granny": {"default": _outfit(_top("knit", "#b597e0", "long", cardigan="#f4ead8"),
                                  _bottom("twill", "#7d7f8c", "#6b4a33"))},
    "seller": {"default": _outfit(_top("cotton", "#5fb3e8", collar="#4a93c7", apron="#fafaf6", apron_trim="#d8343a"),
                                  _bottom("twill", "#3a3d46", "#222226", apron="#fafaf6"))},
    "customer": {"default": _outfit(_top("fleece", "#e23a3a", "long", hood=True),
                                    _bottom("denim", "#3c5f95", "#f0f0f0", "#c3c3c3"))},
    "cop": {"default": _outfit(_top("cotton", "#24345e", collar="#1a2647", pocket=True, badge="#f0c330",
                                    epaulettes=True),
                               _bottom("twill", "#1d2745", "#121214", belt="#121214"))},
    "driver": {"default": _outfit(_top("cotton", "#3aa55a", collar="#2b8346", buttons="#f2f2f2"),
                                  _bottom("denim", "#4a4f5c", "#5a3e2b"))},
    "teacher": {"default": _outfit(_top("tweed", "#8a5a34", "long", jacket="#f6f4ef", tie="#b0263a"),
                                   _bottom("twill", "#4a3a2c", "#2a1d14", belt="#2a1d14")),
                "bare_eyes": "default"},
    "kid": {"default": _outfit(_top("knit", "#2a4d9b", "long", sweater="#f6f6f6", crest="#f2c230"), SCHOOL),
            "classmate_a": _outfit(_top("knit", "#9b2a3d", "long", sweater="#f6f6f6", crest="#f2c230"), SCHOOL),
            "classmate_b": _outfit(_top("knit", "#2f8a4f", "long", sweater="#f6f6f6", crest="#f2c230"), SCHOOL),
            "it": "default",
            "suit": _outfit(_top("twill", "#1f2a4a", "long", jacket="#f6f4ef", tie="#c0283a"),
                            _bottom("twill", "#1f2a4a", "#111114", belt="#111114"))},
    "neighbour": {"default": _outfit(_top("cotton", "#f0a030", collar="#d0821a"),
                                     _bottom("denim", "#33558a", "#e6e6e6", "#bdbdbd")),
                  "waiter": _outfit(_top("cotton", "#f7f7f7", "long", trim="#dedede", vest="#1b1b1f",
                                         bow_tie="#151515"),
                                    _bottom("twill", "#18181c", "#0e0e0e", belt="#0e0e0e")),
                  "resident_1": _outfit(_top("knit", "#e06aa0", "long"),
                                        _bottom("twill", "#5a4a7a", "#efe7dd", "#c9bfb2")),
                  "resident_2": _outfit(_top("cotton", "#36b5b0", collar="#e9f7f5", buttons="#e9f7f5"),
                                        _bottom("twill", "#8a7a58", "#4a3424")),
                  "boss": _outfit(_top("twill", "#2f3440", "long", jacket="#f6f4ef", tie="#1f5fbf"),
                                  _bottom("twill", "#2a2e38", "#0e0e10", belt="#0e0e10")),
                  "date_a": _outfit(_top("cotton", "#e5577c", collar="#fbe3ea"),
                                    _bottom("twill", "#2b2b3a", "#c23b3b")),
                  "date_b": _outfit(_top("cotton", "#4a7fb8", "long", collar="#3a6596", buttons="#f2f2f2"),
                                    _bottom("twill", "#c2a878", "#5a3e2b"))},
    "narrator": {"default": _outfit(_top("fleece", "#5a6f8c", "long", hood=True),
                                    _bottom("denim", "#34496b", "#e8e8e8", "#c0c0c0"))},
}


def texture_paths(role: str, outfit: str) -> dict:
    """The cast-relative ``{"shirt", "pants"}`` paths ``write_outfits`` writes for ``outfit``."""
    entry = OUTFITS[role][outfit]
    if isinstance(entry, str):
        return texture_paths(role, entry)
    folder = f"characters/{role}/textures" + ("" if outfit == "default" else f"/{outfit}")
    return {kind: f"{folder}/{kind}.png" for kind in ("shirt", "pants")}


def write_swatches(client=None, *, cast_root: Path | str | None = None) -> list[Path]:
    """Render every missing ``SWATCHES`` fabric at 512×512 with Z-Image Turbo; return the written paths."""
    from cf.toon.comfy import ComfyClient, load_template, text_to_image, Z_IMAGE_T2I

    root = Path(cast_root).expanduser() if cast_root is not None else default_cast_root()
    client = client or ComfyClient()
    client.require_nodes(load_template(Z_IMAGE_T2I))
    written = []
    for name, (fabric, seed) in SWATCHES.items():
        out = asset_path(root, f"clothing/swatches/{name}.png")
        if not out.is_file():
            written.append(text_to_image(client, prompt=SWATCH_PROMPT.format(fabric), seed=seed, out=out,
                                         width=SWATCH_SIZE, height=SWATCH_SIZE))
    return written


def _detail(path: Path):
    """The swatch's weave as a 256×256 float map with mean 0 and unit spread, clipped at 2.5: shading, folds and
    seams wider than a few pixels are taken out, so only the weave is left."""
    import numpy as np
    from PIL import Image, ImageFilter

    with Image.open(path) as image:
        small = image.convert("L").resize((DETAIL_SIZE, DETAIL_SIZE), Image.Resampling.LANCZOS)
    gray = np.asarray(small, float) - np.asarray(small.filter(ImageFilter.GaussianBlur(4)), float)
    spread = gray.std() or 1.
    return np.clip((gray - gray.mean()) / spread, -2.5, 2.5)


def _cloth(size, dye, weave, detail, offset):
    import numpy as np
    from PIL import Image

    w, h = size
    reps = (h // DETAIL_SIZE + 2, w // DETAIL_SIZE + 2)
    tile = np.tile(detail, reps)
    oy, ox = offset[1] % DETAIL_SIZE, offset[0] % DETAIL_SIZE
    patch = tile[oy:oy + h, ox:ox + w]
    rgb = np.array([int(dye[i:i + 2], 16) for i in (1, 3, 5)], float)
    pixels = np.clip(np.round(rgb + weave * patch[..., None]), 0, 255).astype("uint8")
    alpha = np.full((h, w, 1), 255, "uint8")
    return Image.fromarray(np.concatenate([pixels, alpha], axis=2), "RGBA")


CLEAR = (0, 0, 0, 0)


def _shirt_panel(spec, zone, face, size, fill):
    from PIL import ImageDraw

    w, h = size
    image = fill(spec["dye"])
    draw = ImageDraw.Draw(image)
    trim = spec["trim"]
    if zone != "torso":
        if face in "FLRB":
            if spec["sleeves"] == "short":
                draw.rectangle((0, 51, w - 1, 55), trim)
                draw.rectangle((0, 56, w - 1, h - 1), CLEAR)
            else:
                draw.rectangle((0, h - 10, w - 1, h - 1), trim)
                if "vest" in spec or "jacket" in spec:
                    draw.rectangle((0, h - 14, w - 1, h - 11), spec.get("jacket", "#f6f4ef") if "jacket" in spec
                                   else trim)
        elif face == "D" and spec["sleeves"] == "short":
            draw.rectangle((0, 0, w - 1, h - 1), CLEAR)
        if face == "U" and spec.get("epaulettes"):
            draw.rectangle((8, 20, w - 9, 44), _darker(spec["dye"], 20))
            draw.ellipse((w // 2 - 4, 26, w // 2 + 4, 34), spec["badge"])
        return image
    if face == "U":
        draw.ellipse((w // 2 - 19, h // 2 - 17, w // 2 + 19, h // 2 + 17), CLEAR)
        if spec.get("hood"):
            draw.rectangle((0, h - 22, w - 1, h - 1), _darker(spec["dye"], 25))
        return image
    if face == "D":
        return image
    draw.rectangle((0, h - 7, w - 1, h - 1), trim)
    if "vest" in spec:
        vest = spec["vest"]
        if face == "F":
            draw.polygon([(0, 0), (40, 0), (w // 2, 60), (w - 41, 0), (w - 1, 0), (w - 1, h - 1), (0, h - 1)], vest)
            for y in (74, 92, 110):
                draw.ellipse((w // 2 - 3, y - 3, w // 2 + 3, y + 3), "#d9d9d9")
        else:
            draw.rectangle((0, 0, w - 1, h - 1), vest)
    if face in "FB" and "collar" in spec:
        depth = 16 if face == "F" else 8
        draw.ellipse((w // 2 - 24, -depth, w // 2 + 24, depth), spec["collar"])
        draw.ellipse((w // 2 - 19, -depth, w // 2 + 19, max(3, depth - 6)), CLEAR)
    if face != "F":
        if face == "B" and spec.get("hood"):
            draw.rounded_rectangle((14, -20, w - 15, 40), radius=20, fill=_darker(spec["dye"], 25))
            draw.rounded_rectangle((22, -20, w - 23, 30), radius=16, fill=_darker(spec["dye"], 45))
        if face == "B" and "apron" in spec:
            draw.line((20, 0, w - 21, h - 30), spec["apron"], 6)
            draw.line((w - 21, 0, 20, h - 30), spec["apron"], 6)
            draw.rectangle((0, h - 34, w - 1, h - 27), spec["apron"])
        if face in "LR" and "apron" in spec:
            draw.rectangle((0, h - 34, w - 1, h - 27), spec["apron"])
        if face in "LR" and "jacket" in spec:
            draw.line((w // 2, 0, w // 2, h - 1), _darker(spec["dye"], 18), 1)
        return image
    mid = w // 2
    if "buttons" in spec:
        draw.line((mid, 14, mid, h - 8), _darker(spec["dye"], 22), 2)
        for y in (30, 54, 78, 102):
            draw.ellipse((mid - 3 + 5, y - 3, mid + 3 + 5, y + 3), spec["buttons"])
    if spec.get("pocket"):
        draw.rectangle((78, 30, 106, 58), _darker(spec["dye"], 15))
        draw.rectangle((78, 30, 106, 37), _darker(spec["dye"], 30))
        if spec.get("badge"):
            draw.rectangle((22, 30, 50, 58), _darker(spec["dye"], 15))
            draw.rectangle((22, 30, 50, 37), _darker(spec["dye"], 30))
    if spec.get("badge"):
        cx, cy = 92, 50
        star = [(cx + (13 if i % 2 == 0 else 6) * math.cos(a), cy + (13 if i % 2 == 0 else 6) * math.sin(a))
                for i, a in ((i, -math.pi / 2 + i * math.pi / 5) for i in range(10))]
        draw.polygon(star, spec["badge"], outline=_darker(spec["badge"], 70))
    if "cardigan" in spec:
        draw.rectangle((mid - 14, 0, mid + 14, h - 8), spec["cardigan"])
        draw.line((mid - 15, 0, mid - 15, h - 1), _darker(spec["dye"], 35), 3)
        draw.line((mid + 15, 0, mid + 15, h - 1), _darker(spec["dye"], 35), 3)
        for y in (22, 46, 70, 94):
            draw.ellipse((mid + 18, y - 4, mid + 26, y + 4), spec["cardigan"])
        draw.rectangle((10, 74, 38, 100), _darker(spec["dye"], 18))
        draw.rectangle((w - 39, 74, w - 11, 100), _darker(spec["dye"], 18))
    if "jacket" in spec:
        shirt = spec["jacket"]
        draw.polygon([(mid - 30, 0), (mid + 30, 0), (mid + 4, 84), (mid - 4, 84)], shirt)
        draw.line([(mid - 30, 0), (mid - 2, 86)], _darker(spec["dye"], 45), 4)
        draw.line([(mid + 30, 0), (mid + 2, 86)], _darker(spec["dye"], 45), 4)
        draw.polygon([(mid - 6, 4), (mid + 6, 4), (mid + 4, 12), (mid - 4, 12)], spec["tie"])
        draw.polygon([(mid - 4, 12), (mid + 4, 12), (mid + 9, 66), (mid, 78), (mid - 9, 66)], spec["tie"])
        for y in (96, 114):
            draw.ellipse((mid - 4, y - 4, mid + 4, y + 4), _darker(spec["dye"], 50))
        draw.rectangle((86, 30, 108, 34), _darker(spec["dye"], 30))
    if "sweater" in spec:
        draw.polygon([(mid - 26, 0), (mid + 26, 0), (mid, 44)], _darker(spec["dye"], 35))
        draw.polygon([(mid - 20, 0), (mid + 20, 0), (mid, 34)], spec["sweater"])
        draw.polygon([(mid - 20, 0), (mid - 2, 0), (mid - 8, 14)], "#e2e2e2")
        draw.polygon([(mid + 20, 0), (mid + 2, 0), (mid + 8, 14)], "#e2e2e2")
        draw.polygon([(86, 46), (106, 46), (106, 62), (96, 70), (86, 62)], spec["crest"],
                     outline=_darker(spec["crest"], 80))
        draw.rectangle((0, h - 12, w - 1, h - 1), _darker(spec["dye"], 25))
    if spec.get("hood"):
        dark = _darker(spec["dye"], 30)
        draw.ellipse((mid - 30, -18, mid + 30, 20), dark)
        draw.ellipse((mid - 22, -18, mid + 22, 10), CLEAR)
        for x in (mid - 12, mid + 12):
            draw.line((x, 10, x, 46), "#f2f2f2", 3)
            draw.ellipse((x - 3, 44, x + 3, 50), "#f2f2f2")
        draw.polygon([(26, 78), (w - 27, 78), (w - 15, 112), (14, 112)], dark)
        draw.rectangle((0, h - 12, w - 1, h - 1), dark)
    if "apron" in spec:
        apron = spec["apron"]
        draw.line((24, 0, 34, 22), apron, 6)
        draw.line((w - 25, 0, w - 35, 22), apron, 6)
        draw.rounded_rectangle((26, 20, w - 27, h + 8), radius=6, fill=apron)
        draw.rectangle((26, 20, w - 27, 25), spec["apron_trim"])
        draw.rectangle((42, 70, w - 43, 98), _darker(apron, 18))
        draw.rectangle((0, h - 34, 26, h - 27), apron)
        draw.rectangle((w - 27, h - 34, w - 1, h - 27), apron)
    if "bow_tie" in spec:
        tie = spec["bow_tie"]
        draw.polygon([(mid - 18, 4), (mid - 3, 10), (mid - 18, 18)], tie)
        draw.polygon([(mid + 18, 4), (mid + 3, 10), (mid + 18, 18)], tie)
        draw.rectangle((mid - 4, 6, mid + 4, 15), tie)
    return image


def _pants_panel(spec, zone, face, size, fill):
    from PIL import ImageDraw

    w, h = size
    image = fill(spec["dye"])
    draw = ImageDraw.Draw(image)
    waist = spec.get("belt", _darker(spec["dye"], 25))
    if zone == "torso":
        if face in "FLRB":
            draw.rectangle((0, 0, w - 1, 109), CLEAR)
            draw.rectangle((0, 110, w - 1, 116), waist)
            if face == "F" and "belt" in spec:
                draw.rectangle((w // 2 - 7, 108, w // 2 + 7, 118), "#c9a43a")
        if face == "U":
            draw.rectangle((0, 0, w - 1, h - 1), CLEAR)
        return image
    if face in "FLRB":
        draw.rectangle((0, 0, w - 1, 4), waist)
        if face in "LR":
            draw.line((w // 2, 4, w // 2, 95), _darker(spec["dye"], 18), 1)
        if face == "F" and "apron" in spec:
            draw.rectangle((0, 0, w - 1, 58), spec["apron"])
            draw.line((0, 58, w - 1, 58), _darker(spec["apron"], 25), 2)
        draw.rectangle((0, 96, w - 1, h - 1), spec["shoes"])
        draw.line((0, 96, w - 1, 96), _darker(spec["shoes"], 25), 1)
        draw.rectangle((0, 120, w - 1, h - 1), spec["sole"])
    elif face == "D":
        draw.rectangle((0, 0, w - 1, h - 1), spec["sole"])
    return image


def paint_outfit(outfit: dict, swatches: Path) -> dict:
    """Paint one ``OUTFITS`` entry as transparent 585×559 classic shirt and pants ``{"shirt", "pants"}`` (Pillow
    RGBA), dyeing the fabric swatches in ``swatches``."""
    from PIL import Image

    images = {}
    for kind, painter in (("shirt", _shirt_panel), ("pants", _pants_panel)):
        spec = outfit[kind]
        detail = _detail(Path(swatches) / f"{spec['cloth']}.png")
        atlas = Image.new("RGBA", CLOTHING_SIZE)
        for zone, boxes in (("torso", TORSO), ("right", RIGHT), ("left", LEFT)):
            for face, (x, y, w, h) in boxes.items():
                def fill(dye, size=(w, h), offset=(x * 7 + y * 3, y * 5 + x)):
                    return _cloth(size, dye, WEAVE[spec["cloth"]], detail, offset)

                atlas.paste(painter(spec, zone, face, (w, h), fill), (x, y))
        images[kind] = atlas
    return images


def write_outfits(role: str, *, cast_root: Path | str | None = None) -> list[Path]:
    """Write every outfit of ``OUTFITS[role]`` that has its own textures; return the written paths."""
    if role not in OUTFITS:
        raise CastError(f"no town outfits for {role!r}")
    root = Path(cast_root).expanduser() if cast_root is not None else default_cast_root()
    written = []
    for outfit, entry in OUTFITS[role].items():
        if isinstance(entry, str):
            continue
        for kind, image in paint_outfit(entry, root / "clothing" / "swatches").items():
            path = asset_path(root, texture_paths(role, outfit)[kind])
            path.parent.mkdir(parents=True, exist_ok=True)
            image.save(path)
            written.append(path)
    return written


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if not args or args[0] not in ("swatches", "write"):
        print("usage: python -m cf.rbx.clothing swatches | write [ROLE...]", file=sys.stderr)
        return 2
    paths = write_swatches() if args[0] == "swatches" else [
        path for role in args[1:] or OUTFITS for path in write_outfits(role)]
    for path in paths:
        print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
