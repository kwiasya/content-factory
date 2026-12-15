"""YouTube covers from ``cover/cover.json`` (``cf-cover/1``): a canvas-size PNG master, the thumbnail JPEG, a compare sheet.

Each variant takes one source frame (a file or ``{"video": REL, "frame": N}``), crops a box of it back to the canvas or
places it scaled on a ``bg`` colour, then draws its layers in order: hand-drawn marker ``loop``s and marker ``hook``s
(white text with a halo and a soft shadow). Colours ``white``, ``accent`` and ``halo`` and the font come from the
Format's ``style.json``; a variant's ``font`` (a file, a face index, the face's family) replaces it. Without one, a
variant whose text the style's font lacks takes the default font of the missing characters' script (``SCRIPT_FONTS``);
a font that still lacks a character is refused. A hook whose text has a script outside ``BASIC_SCRIPTS`` is shaped with
raqm in the direction of its first strong character, which Pillow finds only when fribidi is on the library path;
without it those variants are refused, never drawn unjoined. A hook's text box must stay clear of every ``keep_out``
zone (YouTube's duration badge by default) and inside a ``keep_in`` zone. The drawing is ported from
``duke-build-long/cover/build-cover.py`` with the same PIL operations in the same order, so it reproduces those covers
pixel for pixel. ``docs/youtube.md``.
"""
from __future__ import annotations

import json
import math
import random
import subprocess
import tempfile
import unicodedata
from pathlib import Path

from fontTools import unicodedata as fu
from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFilter, ImageFont, features

from cf.youtube.spec import resolve

SCHEMA = "cf-cover/1"
REPO_ROOT = Path(__file__).resolve().parents[3]
FONTS_ROOT = REPO_ROOT / "overlays" / "public"
BADGE = [0.80, 0.82, 1.0, 1.0]
JPEG_MAX_BYTES = 2_000_000
JPEG_Q_START, JPEG_Q_MIN, JPEG_Q_STEP, JPEG_Q_FULL_CHROMA = 92, 70, 4, 88
BASIC_SCRIPTS = {"Latn", "Cyrl", "Grek", "Zyyy", "Zinh", "Hani", "Hira", "Kana", "Hang", "Bopo"}
HIRAGINO = ("/System/Library/Fonts/ヒラギノ角ゴシック W8.ttc", 0)
SCRIPT_FONTS = {
    "Beng": (str(FONTS_ROOT / "fonts" / "NotoSansBengali-Bold.ttf"), 0),
    "Guru": (str(FONTS_ROOT / "fonts" / "NotoSansGurmukhi-Bold.ttf"), 0),
    "Hebr": (str(FONTS_ROOT / "fonts" / "NotoSansHebrew-Bold.ttf"), 0),
    "Mlym": (str(FONTS_ROOT / "fonts" / "NotoSansMalayalam-Bold.ttf"), 0),
    "Taml": (str(FONTS_ROOT / "fonts" / "NotoSansTamil-Bold.ttf"), 0),
    "Telu": (str(FONTS_ROOT / "fonts" / "NotoSansTelugu-Bold.ttf"), 0),
    "Arab": ("/System/Library/Fonts/GeezaPro.ttc", 1),
    "Deva": ("/System/Library/Fonts/Kohinoor.ttc", 3),
    "Hang": ("/System/Library/Fonts/AppleSDGothicNeo.ttc", 6),
    "Hani": HIRAGINO, "Hira": HIRAGINO, "Kana": HIRAGINO,
}
UNDRAWN = {"Zs", "Cc", "Cf"}
RAQM_HINT = "brew install libraqm, then run with DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib"
ANCHORS = {"top-left": (0, 0), "top-right": (1, 0), "bottom-left": (0, 1), "bottom-right": (1, 1), "center": (0.5, 0.5)}


class CoverError(ValueError):
    pass


def _rgb(hex_colour: str) -> tuple[int, int, int]:
    h = hex_colour.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def colours(style: dict) -> dict[str, tuple[int, int, int]]:
    c = style["color"]
    return {"white": _rgb(c["marker_white"]), "accent": _rgb(c["marker"]), "halo": _rgb(c["marker_halo"])}


def load_style(ref: str) -> dict:
    p = Path(ref.split("#", 1)[0]).expanduser()
    return json.loads((p if p.is_absolute() else REPO_ROOT / p).read_text())


def shaping(text: str, lang: str | None) -> dict | None:
    """raqm's layout arguments for a text with a script outside ``BASIC_SCRIPTS``, else None (the basic layout).

    The direction is the first strong character's (right to left for Hebrew and Arabic letters); ``lang`` is passed on
    as raqm's language."""
    if all(fu.script(c) in BASIC_SCRIPTS for c in text):
        return None
    strong = next((unicodedata.bidirectional(c) for c in text if unicodedata.bidirectional(c) in ("L", "R", "AL")), "L")
    kw = {"direction": "rtl" if strong in ("R", "AL") else "ltr"}
    if lang:
        kw["language"] = lang
    return kw


def _hook_text(layer: dict) -> str:
    return "".join(t for parts in layer["hook"]["lines"] for t, _ in parts)


def _variant_text(variant: dict) -> str:
    return "".join(_hook_text(layer) for layer in variant.get("layers", []) if "hook" in layer)


def hook(img, lines, centre, size, font_path, halo, line_gap=0.98, align="center", font_index=0, lang=None):
    """lines: list of [(text, colour), ...] left to right on screen; centre: (x, y) of the block. Returns the text box.

    A text that ``shaping`` marks is laid out with raqm; every other text keeps the basic layout."""
    kw = shaping("".join(t for parts in lines for t, _ in parts), lang)
    if kw is not None:
        font = ImageFont.truetype(font_path, size, index=font_index, layout_engine=ImageFont.Layout.RAQM)
    else:
        font = ImageFont.truetype(font_path, size, index=font_index, layout_engine=ImageFont.Layout.BASIC)
        kw = {}
    stroke = max(6, round(size * 0.075))
    asc, _ = font.getmetrics()
    lh = round(size * line_gap)
    total = lh * (len(lines) - 1) + asc
    top = centre[1] - total // 2
    shadow = Image.new("L", img.size, 0)
    sd = ImageDraw.Draw(shadow)
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    widths_all = [[d.textlength(t, font=font, **kw) for t, _ in parts] for parts in lines]
    block_w = max(sum(w) for w in widths_all)
    boxes = []
    for i, (parts, widths) in enumerate(zip(lines, widths_all, strict=True)):
        lw = sum(widths)
        x = centre[0] - (lw / 2 if align == "center" else block_w / 2)
        y = top + i * lh
        for (t, c), w in zip(parts, widths, strict=True):
            off = round(size * 0.04)
            sd.text((x + off, y + off * 1.6), t, font=font, fill=200, stroke_width=stroke, **kw)
            d.text((x, y), t, font=font, fill=c, stroke_width=stroke, stroke_fill=halo, **kw)
            boxes.append(d.textbbox((x, y), t, font=font, stroke_width=stroke, **kw))
            x += w
    shadow = shadow.filter(ImageFilter.GaussianBlur(round(size * 0.09)))
    img.paste(Image.new("RGB", img.size, halo), (0, 0), shadow.point(lambda v: int(v * 0.55)))
    img.paste(layer, (0, 0), layer)
    return (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))


def marker_loop(img, cx, cy, rx, ry, accent, halo, width=24, seed=7):
    """A hand-drawn marker loop (a bit more than one turn, wobbly) with the dark halo."""
    rnd = random.Random(seed)
    pts = []
    n = 200
    a0 = math.radians(-60)
    phases = [rnd.uniform(0, 6.28) for _ in range(3)]
    for k in range(n + 1):
        t = k / n
        a = a0 + t * math.radians(385)
        wob = 1 + 0.025 * math.sin(3 * a + phases[0]) + 0.015 * math.sin(5 * a + phases[1])
        grow = 1 + 0.06 * t
        pts.append((cx + rx * wob * grow * math.cos(a), cy + ry * wob * grow * math.sin(a)))
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    halo_w = width + 2 * round(width * 0.4)
    for w, c in ((halo_w, (*halo, int(255 * 0.72))), (width, (*accent, 255))):
        d.line(pts, fill=c, width=w, joint="curve")
        for p in (pts[0], pts[-1]):
            d.ellipse([p[0] - w / 2, p[1] - w / 2, p[0] + w / 2, p[1] + w / 2], fill=c)
    img.paste(layer, (0, 0), layer)


def crop_to_canvas(img, box, canvas):
    """Crop a box and scale it back to the canvas."""
    return img.crop(tuple(box)).resize(tuple(canvas), Image.LANCZOS)


def save(img, out: Path, stem: str, thumb) -> tuple[Image.Image, int, int]:
    """The PNG master and the thumbnail JPEG under 2 MB; returns (thumbnail, JPEG bytes, JPEG quality)."""
    img.save(out / f"{stem}-4k.png", optimize=True)
    small = img.resize(tuple(thumb), Image.LANCZOS)
    jpg = out / f"{stem}.jpg"
    q = JPEG_Q_START
    while True:
        small.save(jpg, quality=q, subsampling=0 if q >= JPEG_Q_FULL_CHROMA else 2, optimize=True, progressive=True)
        if jpg.stat().st_size < JPEG_MAX_BYTES or q <= JPEG_Q_MIN:
            break
        q -= JPEG_Q_STEP
    return small, jpg.stat().st_size, q


def compare(rows, out: Path, font_path: str, canvas, thumb, zones) -> None:
    """Every thumbnail at full size and at a quarter, with the keep-out zones outlined on the full one."""
    pad, lab = 24, 40
    tw, th = thumb
    qw, qh = tw // 4, th // 4
    f = ImageFont.truetype(font_path, 26, layout_engine=ImageFont.Layout.BASIC)
    sheet = Image.new("RGB", (pad * 3 + tw + qw, len(rows) * (th + lab + pad) + pad), (24, 24, 24))
    d = ImageDraw.Draw(sheet)
    k = tw / canvas[0]
    for i, (key, small) in enumerate(rows):
        y = pad + i * (th + lab + pad)
        d.text((pad, y), f"{key}  {tw} px", font=f, fill=(230, 230, 230))
        d.text((pad * 2 + tw, y), f"{key}  {qw} px", font=f, fill=(230, 230, 230))
        sheet.paste(small, (pad, y + lab))
        sheet.paste(small.resize((qw, qh), Image.LANCZOS), (pad * 2 + tw, y + lab))
        for z in zones:
            bx = [pad + v * k for v in z[::2]], [y + lab + v * k for v in z[1::2]]
            d.rectangle([bx[0][0], bx[1][0], bx[0][1] - 1, bx[1][1] - 1], outline=(255, 220, 0), width=2)
    sheet.save(out / "compare.png", optimize=True)


def _zones(fracs, canvas) -> list[tuple[int, int, int, int]]:
    w, h = canvas
    return [(int(w * a), int(h * b), int(w * c), int(h * d)) for a, b, c, d in fracs]


def _overlaps(box, zone) -> bool:
    return box[0] < zone[2] and box[2] > zone[0] and box[1] < zone[3] and box[3] > zone[1]


def _inside(box, zone) -> bool:
    return box[0] >= zone[0] and box[1] >= zone[1] and box[2] <= zone[2] and box[3] <= zone[3]


def _source(video_dir: Path, src, tmp: Path) -> Image.Image:
    if isinstance(src, dict):
        frame = tmp / f"frame-{int(src['frame'])}.png"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(resolve(video_dir, src["video"])),
                        "-vf", f"select=eq(n\\,{int(src['frame'])})", "-frames:v", "1", str(frame)],
                       check=True, capture_output=True)
        path = frame
    else:
        path = resolve(video_dir, src)
    with Image.open(path) as im:
        return im.convert("RGB")


def _missing(path: str, index: int, text: str) -> list[str]:
    """The characters of ``text`` the face has no glyph for, in order, once each; spaces and controls are skipped."""
    tt = TTFont(path, fontNumber=index) if path.lower().endswith((".ttc", ".otc")) else TTFont(path)
    cmap = tt.getBestCmap()
    return list(dict.fromkeys(c for c in text if unicodedata.category(c) not in UNDRAWN and ord(c) not in cmap))


def _script_font(key: str, default: str, text: str) -> tuple[str, int]:
    """The style's font when it covers ``text``, else the one ``SCRIPT_FONTS`` font for the characters it lacks."""
    missing = _missing(default, 0, text)
    if not missing:
        return default, 0
    scripts = ", ".join(sorted({fu.script(c) for c in missing}))
    found = {SCRIPT_FONTS.get(fu.script(c)) for c in missing}
    if len(found) != 1 or None in found:
        raise CoverError(f"variant {key}: the style font lacks {''.join(missing)} ({scripts}) and no one default "
                         "font covers them: give the variant a font")
    path, index = found.pop()
    if not Path(path).is_file():
        raise CoverError(f"variant {key}: the default font {path} for {scripts} is not on this machine: "
                         "give the variant a font")
    lacks = _missing(path, index, text)
    if lacks:
        raise CoverError(f"variant {key}: the default font {path} face {index} lacks {''.join(lacks)}: "
                         "give the variant a font")
    return path, index


def _font(video_dir: Path, variant: dict, key: str, default: str) -> tuple[str, int]:
    """The variant's ``font`` (file, index, family) checked against the file and the text, else the script's font."""
    f = variant.get("font")
    text = _variant_text(variant)
    if f is None:
        return _script_font(key, default, text)
    path, index = resolve(video_dir, f["file"]), int(f.get("index", 0))
    if not path.is_file():
        raise CoverError(f"variant {key}: font file {path} not found")
    try:
        face = ImageFont.truetype(str(path), 10, index=index)
    except OSError as e:
        raise CoverError(f"variant {key}: font {path} has no face {index} ({e})") from e
    name = " ".join(face.getname())
    if "family" in f and f["family"] != name:
        raise CoverError(f"variant {key}: font {path} face {index} is {name!r}, not {f['family']!r}")
    missing = _missing(str(path), index, text)
    if missing:
        raise CoverError(f"variant {key}: font {path} face {index} lacks {''.join(missing)}")
    return str(path), index


def _base(img: Image.Image, variant: dict, canvas, palette) -> Image.Image:
    w, h = canvas
    if "crop" in variant:
        return crop_to_canvas(img, variant["crop"], canvas)
    if "place" in variant:
        pl = variant["place"]
        out = Image.new("RGB", (w, h), palette[pl.get("bg", "halo")])
        k = pl["scale"]
        ms = img.resize((round(w * k), round(h * k)), Image.LANCZOS)
        ax, ay = ANCHORS[pl.get("anchor", "bottom-right")]
        out.paste(ms, (round((w - ms.width) * ax), round((h - ms.height) * ay)))
        return out
    return img if img.size == (w, h) else img.resize((w, h), Image.LANCZOS)


def build(video_dir: Path, spec: dict, out: Path, only: set[str] | None = None) -> dict[str, dict]:
    """Write every (or each ``only``) variant, compare.png and cover-report.json; returns the report."""
    if spec.get("schema") != SCHEMA:
        raise CoverError(f"cover spec schema must be {SCHEMA!r}, got {spec.get('schema')!r}")
    canvas, thumb, stem = spec["canvas"], spec["thumb"], spec["stem"]
    style = load_style(spec["style"])
    palette = colours(style)
    font_path = str(FONTS_ROOT / style["fonts"]["caption"]["file"])
    keep_out = _zones(spec.get("keep_out", [BADGE]), canvas)
    keep_in = _zones(spec.get("keep_in", [[0, 0, 1, 1]]), canvas)
    variants = [v for v in spec["variants"] if only is None or v["id"] in only]
    if only and not variants:
        raise CoverError(f"no variant {', '.join(sorted(only))} in the cover spec")
    keys = [v["id"] + (f"-{v['lang']}" if v.get("lang") else "") for v in variants]
    fonts = [_font(video_dir, v, key, font_path) for v, key in zip(variants, keys, strict=True)]
    shaped = [key for v, key in zip(variants, keys, strict=True)
              if any(shaping(_hook_text(layer), v.get("lang")) is not None
                     for layer in v.get("layers", []) if "hook" in layer)]
    if shaped and not features.check("raqm"):
        raise CoverError(f"variants {', '.join(shaped)} need complex-script shaping and Pillow has no raqm: {RAQM_HINT}")
    out.mkdir(parents=True, exist_ok=True)
    report, rows = {}, []
    with tempfile.TemporaryDirectory() as tmp:
        for v, key, (v_font, v_index) in zip(variants, keys, fonts, strict=True):
            img = _base(_source(video_dir, v["src"], Path(tmp)), v, canvas, palette)
            boxes = []
            for layer in v.get("layers", []):
                if "loop" in layer:
                    marker_loop(img, accent=palette["accent"], halo=palette["halo"], **layer["loop"])
                else:
                    h = dict(layer["hook"])
                    lines = [[(t, palette[c]) for t, c in parts] for parts in h.pop("lines")]
                    boxes.append(hook(img, lines, tuple(h.pop("centre")), h.pop("size"), v_font, palette["halo"],
                                      font_index=v_index, lang=v.get("lang"), **h))
            small, size, q = save(img, out, f"{stem}-{key}", thumb)
            box = (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes),
                   max(b[3] for b in boxes)) if boxes else None
            report[key] = {"text_box": list(box) if box else None,
                           "clear": box is None or not any(_overlaps(box, z) for z in keep_out),
                           "inside": box is None or any(_inside(box, z) for z in keep_in),
                           "jpeg_bytes": size, "jpeg_quality": q}
            rows.append((key, small))
    compare(rows, out, font_path, canvas, thumb, keep_out)
    (out / "cover-report.json").write_text(json.dumps(report, indent=1) + "\n")
    return report
