"""``python -m cf.toon look``: pixel checks of Toon stills against the Deadprint rules (``docs/toon.md``)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from cf.toon import tokens

SPOT_DE = 0.03
SPOT_SHARE = 0.0015
CHROMA_SLACK = 0.005
SHEET_PAD = 24
SHEET_LABEL = 40
FACE_LINE = 3


def load_rgb(path: str | Path) -> np.ndarray:
    return np.asarray(Image.open(path).convert("RGB"), dtype=np.uint8)


def _pure(px: np.ndarray) -> dict[str, int]:
    flat = px.reshape(-1, 3)
    return {"#000000": int(np.all(flat == 0, axis=1).sum()), "#FFFFFF": int(np.all(flat == 255, axis=1).sum())}


def oklab(px: np.ndarray) -> np.ndarray:
    """OKLab of sRGB uint8 pixels (``tokens.oklch`` vectorised), shape ``(..., 3)``."""
    c = px.astype(np.float64) / 255
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    lms = lin @ np.array([[0.4122214708, 0.5363325363, 0.0514459929],
                          [0.2119034982, 0.6806995451, 0.1073969566],
                          [0.0883024619, 0.2817188376, 0.6299787005]]).T
    return np.cbrt(lms) @ np.array([[0.2104542553, 0.7936177850, -0.0040720468],
                                    [1.9779984951, -2.4285922050, 0.4505937099],
                                    [0.0259040371, 0.7827717662, -0.8086757660]]).T


def _hex_rgb(hex_: str) -> np.ndarray:
    if not re.fullmatch(r"#[0-9A-Fa-f]{6}", hex_):
        raise tokens.TokenError(f"{hex_!r} is not a #RRGGBB colour")
    return np.array([int(hex_[i:i + 2], 16) for i in (1, 3, 5)], dtype=np.uint8)


def spot_tokens(style: dict) -> dict[str, str]:
    color_ = style["deadprint"]["color"]
    return {**color_["semantic"], **dict(zip(color_["cast_ink_names"], color_["cast_inks"], strict=True))}


def key_tint(style: dict, key: str) -> tuple[str, float]:
    """The tint of scene key ``key``; ``power:<cast ink>`` is the power key at its default tint."""
    keys = style["deadprint"]["scene_keys"]
    name, _, ink = key.partition(":")
    if name not in keys:
        raise tokens.TokenError(f"unknown scene key {name!r} (have {sorted(keys)})")
    if name == "power":
        if not ink:
            raise tokens.TokenError("the power key needs its cast ink: power:<cast ink>")
        return tokens.cast_ink(style, ink), keys["power"]["default_tint"]
    tint = keys[name]["tint"]
    return tint[0], tint[1]


def spot_shares(lab: np.ndarray, style: dict, key: str | None = None) -> dict[str, float]:
    flat = lab.reshape(-1, 3)
    tint = key_tint(style, key) if key else None
    out = {}
    for name, hex_ in spot_tokens(style).items():
        targets = [hex_] + ([tokens.mix(hex_, *tint)] if tint else [])
        hit = np.zeros(len(flat), dtype=bool)
        for t in targets:
            hit |= np.linalg.norm(flat - oklab(_hex_rgb(t)), axis=1) <= SPOT_DE
        out[name] = float(hit.mean())
    return out


def sky_stops(style: dict, key: str) -> list[str] | None:
    """The key's two sky stops as the engine paints them on the sky plane; None for a key without a sky."""
    dp = style["deadprint"]
    name = key.partition(":")[0]
    sky = dp["scene_keys"].get(name, {}).get("sky")
    if not sky:
        return None
    entry = dp["scene_keys"][name]
    tint0, tint1 = key_tint(style, key)
    out = []
    for stop in sky:
        hazed = tokens.mix(stop, entry["haze"], dp["planes"]["sky"]["haze"]) if entry.get("haze") else stop
        out.append(tokens.mix(hazed, tint0, tint1))
    return out


def _near_segment(flat: np.ndarray, a: np.ndarray, b: np.ndarray) -> np.ndarray:
    d = b - a
    t = np.clip(((flat - a) @ d) / max(float(d @ d), 1e-12), 0, 1)
    return np.linalg.norm(flat - (a + t[:, None] * d), axis=1) <= SPOT_DE


def plate_chroma(lab: np.ndarray, style: dict, key: str | None = None) -> tuple[dict, list[str]]:
    """World chroma p95 without the key's sky (pixels near its tinted gradient), the sky's own p95, and p99.5 over
    the whole plate."""
    color_ = style["deadprint"]["color"]
    flat = lab.reshape(-1, 3)
    c = np.hypot(flat[:, 1], flat[:, 2])
    stops = sky_stops(style, key) if key else None
    sky = (_near_segment(flat, *(oklab(_hex_rgb(h)) for h in stops)) if stops else np.zeros(len(flat), dtype=bool))
    world = c[~sky] if (~sky).any() else np.zeros(1)
    got = {"p95": float(np.percentile(world, 95)), "p99.5": float(np.percentile(c, 99.5))}
    limits = {"p95": color_["world_chroma_max"] + CHROMA_SLACK, "p99.5": color_["sky_chroma_max"] + CHROMA_SLACK}
    if sky.any():
        got["sky_p95"] = float(np.percentile(c[sky], 95))
        limits["sky_p95"] = color_["sky_chroma_max"] + CHROMA_SLACK
    problems = [f"plate chroma {k} {got[k]:.3f} over {limits[k]:.3f}" for k in got if got[k] > limits[k]]
    out = {k: round(v, 5) for k, v in got.items()}
    out["sky_share"] = round(float(sky.mean()), 5)
    return out, problems


def rules(path: str | Path, style: dict, *, plate_only: bool = False, key: str | None = None) -> dict:
    px = load_rgb(path)
    pure = _pure(px)
    problems = [f"{n} pixels exactly {hex_}" for hex_, n in pure.items() if n]
    lab = oklab(px)
    shares = spot_shares(lab, style, key)
    inks = sorted(n for n, s in shares.items() if s >= SPOT_SHARE)
    limit = style["deadprint"]["color"]["spot_inks"]["total_max_per_shot"]
    if len(inks) > limit:
        problems.append(f"{len(inks)} spot inks over {SPOT_SHARE:.2%} of the frame (max {limit}): {', '.join(inks)}")
    out = {"file": str(path), "key": key, "pure": pure, "spot_inks": inks,
           "spot_shares": {n: round(s, 5) for n, s in shares.items() if s}}
    if plate_only:
        out["chroma"], more = plate_chroma(lab, style, key)
        problems += more
    return {**out, "ok": not problems, "problems": problems}


def probe(path: str | Path, x: int, y: int, expect: str, tol: int, style: dict) -> dict:
    want = expect.upper() if expect.startswith("#") else tokens.color(style, expect)
    target = _hex_rgb(want).astype(int)
    px = load_rgb(path)
    h, w = px.shape[:2]
    if not (0 <= x < w and 0 <= y < h):
        raise ValueError(f"{path}: pixel {x},{y} is outside the {w}x{h} image")
    got = px[y, x]
    diff = int(np.abs(got.astype(int) - target).max())
    return {"file": str(path), "at": [x, y], "pixel": "#" + "".join(f"{v:02X}" for v in got), "expect": want,
            "diff": diff, "tol": tol, "ok": diff <= tol}


def luma(path: str | Path, box: list[int] | None = None) -> dict:
    px = load_rgb(path)
    h, w = px.shape[:2]
    x, y, bw, bh = box or [0, 0, w, h]
    if bw <= 0 or bh <= 0 or x < 0 or y < 0 or x + bw > w or y + bh > h:
        raise ValueError(f"{path}: box {x},{y},{bw},{bh} is not inside the {w}x{h} image")
    return {"file": str(path), "box": [x, y, bw, bh], "L": round(float(oklab(px[y:y + bh, x:x + bw])[..., 0].mean()), 5)}


def _scaled(img: Image.Image, height: int) -> Image.Image:
    if img.height == height:
        return img
    return img.resize((max(1, round(img.width * height / img.height)), height), Image.LANCZOS)


def sheet(pairs: list[tuple[str, str]], out: str | Path, style: dict) -> dict:
    """Each pair on one row, ours left and the reference right, both at the smaller of their heights."""
    color_ = style["deadprint"]["color"]
    rows = []
    for ours, ref in pairs:
        a, b = (Image.open(p).convert("RGB") for p in (ours, ref))
        h = min(a.height, b.height)
        rows.append((ours, ref, _scaled(a, h), _scaled(b, h)))
    width = max(SHEET_PAD * 3 + a.width + b.width for _, _, a, b in rows)
    height = SHEET_PAD + sum(SHEET_LABEL + a.height + SHEET_PAD for _, _, a, _ in rows)
    canvas = Image.new("RGB", (width, height), color_["paper"])
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.load_default(size=SHEET_LABEL * 3 // 4)
    y, placed = SHEET_PAD, []
    for ours, ref, a, b in rows:
        boxes = []
        for x, img, path in ((SHEET_PAD, a, ours), (SHEET_PAD * 2 + a.width, b, ref)):
            draw.text((x, y), Path(path).stem, fill=color_["ink"], font=font)
            canvas.paste(img, (x, y + SHEET_LABEL))
            boxes.append([x, y + SHEET_LABEL, img.width, img.height])
        placed.append({"ours": str(ours), "ref": str(ref), "labels": [Path(ours).stem, Path(ref).stem],
                       "ours_box": boxes[0], "ref_box": boxes[1]})
        y += SHEET_LABEL + a.height + SHEET_PAD
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out)
    return {"out": str(out), "size": [width, height], "pairs": placed}


def faces(boxes_doc: dict, png_path: str | Path, out: str | Path, style: dict) -> dict:
    """Draw the engine's face boxes (reference px, ``faces.mjs``) over a still of any size."""
    color_ = style["deadprint"]["color"]
    if not isinstance(boxes_doc.get("size"), list) or not isinstance(boxes_doc.get("boxes"), list):
        raise ValueError("boxes.json needs size [w, h] and boxes (faces.mjs output)")
    img = Image.open(png_path).convert("RGB")
    ref_w, ref_h = boxes_doc["size"]
    sx, sy = img.width / ref_w, img.height / ref_h
    draw = ImageDraw.Draw(img)
    scaled = []
    for b in boxes_doc["boxes"]:
        x, y, w, h = b["box"]
        box = [round(x * sx), round(y * sy), round(w * sx), round(h * sy)]
        draw.rectangle([box[0], box[1], box[0] + box[2] - 1, box[1] + box[3] - 1],
                       outline=color_["semantic"]["danger"], width=FACE_LINE)
        draw.text((box[0] + FACE_LINE * 2, box[1] + FACE_LINE * 2), b["cast"], fill=color_["semantic"]["danger"])
        scaled.append({"shot": b["shot"], "cast": b["cast"], "box": box})
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    img.save(out)
    return {"out": str(out), "file": str(png_path), "boxes": scaled}


def _style(args) -> dict:
    return tokens.load_style(Path(args.style) if args.style else None)


def _rules(args) -> tuple[int, dict, list[str]]:
    style = _style(args)
    frames = [rules(p, style, plate_only=args.plate_only, key=args.key) for p in args.png]
    text = []
    for f in frames:
        text.append(f"{f['file']}: {'ok' if f['ok'] else 'FAIL'} (spot inks: {', '.join(f['spot_inks']) or 'none'})")
        text += [f"  {p}" for p in f["problems"]]
    return (0 if all(f["ok"] for f in frames) else 1), {"frames": frames}, text


def _xy(value: str) -> tuple[int, int]:
    x, y = (int(v) for v in value.split(","))
    return x, y


def _probe(args) -> tuple[int, dict, list[str]]:
    x, y = _xy(args.at)
    doc = probe(args.png, x, y, args.expect, args.tol, _style(args))
    line = f"{doc['file']} {x},{y}: {doc['pixel']} vs {doc['expect']} diff {doc['diff']} (tol {doc['tol']})"
    return (0 if doc["ok"] else 1), doc, [f"{line}: {'ok' if doc['ok'] else 'FAIL'}"]


def _luma(args) -> tuple[int, dict, list[str]]:
    box = [int(v) for v in args.box.split(",")] if args.box else None
    if box is not None and len(box) != 4:
        raise ValueError(f"--box {args.box!r}: want x,y,w,h")
    doc = luma(args.png, box)
    return 0, doc, [f"{doc['file']} {','.join(map(str, doc['box']))}: L {doc['L']:.3f}"]


def _sheet(args) -> tuple[int, dict, list[str]]:
    pairs = []
    for value in args.pair:
        ours, sep, ref = value.partition("=")
        if not sep or not ours or not ref:
            raise ValueError(f"--pair {value!r}: want OURS.png=REF.png")
        pairs.append((ours, ref))
    doc = sheet(pairs, args.out, _style(args))
    return 0, doc, [f"{doc['out']}: {len(pairs)} pairs, {doc['size'][0]}x{doc['size'][1]}"]


def _faces(args) -> tuple[int, dict, list[str]]:
    doc = faces(json.loads(Path(args.boxes).read_text(encoding="utf-8")), args.png, args.out, _style(args))
    return 0, doc, [f"{doc['out']}: {len(doc['boxes'])} face boxes"] + [
        f"  {b['shot']} {b['cast']} {','.join(map(str, b['box']))}" for b in doc["boxes"]]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m cf.toon look")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("rules", help="pure black or white, spot inks and plate chroma")
    r.add_argument("png", nargs="+")
    r.add_argument("--plate-only", action="store_true", help="a plate without characters or print: world chroma")
    r.add_argument("--key", help="the frame's scene key (power:<cast ink> for a power key): tinted inks count too")
    r.add_argument("--style", help="style.json (default formats/cartoon/style.json)")
    r.add_argument("--json", action="store_true")
    r.set_defaults(func=_rules)
    p = sub.add_parser("probe", help="one pixel against a hex colour or a colour token")
    p.add_argument("png")
    p.add_argument("--at", required=True, metavar="X,Y")
    p.add_argument("--expect", required=True, metavar="HEX|TOKEN")
    p.add_argument("--tol", type=int, default=2, help="largest per-channel difference, 0-255 (default 2)")
    p.add_argument("--style")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=_probe)
    lu = sub.add_parser("luma", help="mean OKLab lightness of the frame or a box")
    lu.add_argument("png")
    lu.add_argument("--box", metavar="X,Y,W,H")
    lu.add_argument("--json", action="store_true")
    lu.set_defaults(func=_luma)
    sh = sub.add_parser("sheet", help="labelled side-by-side pairs scaled to the same height")
    sh.add_argument("--pair", action="append", required=True, metavar="OURS.png=REF.png")
    sh.add_argument("--out", required=True)
    sh.add_argument("--style")
    sh.add_argument("--json", action="store_true")
    sh.set_defaults(func=_sheet)
    fa = sub.add_parser("faces", help="draw face boxes (formats/cartoon/style-frames/tools/faces.mjs) over a still")
    fa.add_argument("boxes")
    fa.add_argument("png")
    fa.add_argument("--out", required=True)
    fa.add_argument("--style")
    fa.add_argument("--json", action="store_true")
    fa.set_defaults(func=_faces)
    args = ap.parse_args(argv)
    try:
        code, doc, text = args.func(args)
    except (tokens.TokenError, ValueError, OSError) as e:
        print(e)
        return 2
    print(json.dumps(doc, indent=2, sort_keys=True) if args.json else "\n".join(text))
    return code


if __name__ == "__main__":
    sys.exit(main())
