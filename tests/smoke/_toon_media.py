"""Generated media for the Cartoon smoke tests S12-S16, every colour taken from formats/cartoon/style.json."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
STYLE_PATH = ROOT / "formats" / "cartoon" / "style.json"
PATCH, GUTTER = 100, 12
FONT_CANDIDATES = (
    Path.home() / "Library/Fonts/SofiaSansExtraCondensed-Black.ttf",
    Path("/Library/Fonts/SofiaSansExtraCondensed-Black.ttf"),
    ROOT / ".venv/lib/python3.12/site-packages/matplotlib/mpl-data/fonts/ttf/DejaVuSans-Bold.ttf",
    Path("/Users/madvil2/Projects/content-factory/.venv/lib/python3.12/site-packages/matplotlib/mpl-data/fonts/ttf/"
         "DejaVuSans-Bold.ttf"),
)
BT709 = ["-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709"]
TO_709 = "scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int"


def load_style() -> dict:
    return json.loads(STYLE_PATH.read_text(encoding="utf-8"))


def rgb(hex_: str) -> tuple[int, int, int]:
    h = hex_.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def palette_tokens(style: dict | None = None) -> list[tuple[str, str]]:
    dp = (style or load_style())["deadprint"]
    c = dp["color"]
    cp = c["character_palette"]
    rows: list[tuple[str, str]] = [(k, c[k]) for k in ("paper", "paper_shade", "ink", "ink_soft")]
    rows += [(k, v) for k, v in c["semantic"].items()]
    rows += list(zip(c["cast_ink_names"], c["cast_inks"]))
    for s in cp["skin"]:
        rows += [(f"skin.{s['name']}.base", s["base"]), (f"skin.{s['name']}.shade", s["shade"])]
    rows += [(f"hair.{k}", v["color"]) for k, v in cp["hair"].items()]
    rows += [(f"costume.{k}", v) for k, v in cp["civilian_costume"].items()]
    rows += [("eye_white", cp["eye_white"]), ("tongue", cp["tongue"])]
    for key, sk in dp["scene_keys"].items():
        if "sky" in sk:
            rows += [(f"sky.{key}.{i}", v) for i, v in enumerate(sk["sky"])]
            rows.append((f"haze.{key}", sk["haze"]))
    seen: set[str] = set()
    out = []
    for name, hex_ in rows:
        if hex_.upper() not in seen:
            seen.add(hex_.upper())
            out.append((name, hex_.upper()))
    return out


def layout(w: int, h: int, n: int) -> list[tuple[int, int, int]]:
    """(token index, x, y) of every patch: the tokens tiled in rows across the whole frame."""
    cols = (w - GUTTER) // (PATCH + GUTTER)
    rows = (h - GUTTER) // (PATCH + GUTTER)
    return [((r * cols + c) % n, GUTTER + c * (PATCH + GUTTER), GUTTER + r * (PATCH + GUTTER))
            for r in range(rows) for c in range(cols)]


def chart_rgb(w: int, h: int, tokens: list[tuple[str, str]]) -> np.ndarray:
    names = dict(tokens)
    img = np.empty((h, w, 3), np.uint8)
    img[:] = rgb(names["paper_shade"])
    for i, x, y in layout(w, h, len(tokens)):
        img[y:y + PATCH, x:x + PATCH] = rgb(tokens[i][1])
    return img


def first_patches(w: int, h: int, tokens: list[tuple[str, str]]) -> dict[str, tuple[int, int]]:
    out: dict[str, tuple[int, int]] = {}
    for i, x, y in layout(w, h, len(tokens)):
        out.setdefault(tokens[i][0], (x, y))
    return out


def patch_error(frame: np.ndarray, tokens: list[tuple[str, str]]) -> dict:
    """Per token: mean of the centre 60x60 of its first patch minus the token, and the max |shift|."""
    h, w = frame.shape[:2]
    per = {}
    for name, (x, y) in first_patches(w, h, tokens).items():
        m = frame[y + 20:y + 80, x + 20:x + 80].reshape(-1, 3).astype(float).mean(axis=0)
        want = np.array(rgb(dict(tokens)[name]), float)
        per[name] = [round(float(v), 2) for v in m - want]
    worst = max(per, key=lambda k: max(abs(v) for v in per[k]))
    return {"max": round(max(abs(v) for v in per[worst]), 2), "worst": worst, "per_token": per}


def ff(*args: str) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-nostdin", *args], check=True)


def save_png(img: np.ndarray, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(img, "RGBA" if img.shape[2] == 4 else "RGB").save(path)
    return path


def chart_png(w: int, h: int, tokens: list[tuple[str, str]], path: Path) -> Path:
    return save_png(chart_rgb(w, h, tokens), path)


PRORES = {"422hq": ["-profile:v", "3", "-pix_fmt", "yuv422p10le"],
          "4444": ["-profile:v", "4444", "-pix_fmt", "yuv444p10le"],
          "4444a": ["-profile:v", "4444", "-pix_fmt", "yuva444p10le"]}


def still_mov(png: Path, path: Path, frames: int = 60, kind: str = "422hq") -> Path:
    codec = PRORES[kind]
    ff("-loop", "1", "-framerate", "30", "-i", str(png), "-frames:v", str(frames), "-vf", TO_709,
       "-c:v", "prores_ks", *codec, *BT709, str(path))
    return path


def chart_mov(w: int, h: int, tokens: list[tuple[str, str]], out_dir: Path, frames: int = 60) -> tuple[Path, Path]:
    png = chart_png(w, h, tokens, out_dir / f"chart-{w}x{h}.png")
    return png, still_mov(png, out_dir / f"chart-{w}x{h}.mov", frames)


def font(size: int) -> tuple[ImageFont.FreeTypeFont, str]:
    for p in FONT_CANDIDATES:
        if p.exists():
            return ImageFont.truetype(str(p), size), p.name
    raise FileNotFoundError("no caption font found")


def downsample(big: np.ndarray, k: int) -> np.ndarray:
    """Box downsample a straight-alpha RGBA image by k (premultiplied average), back to straight alpha."""
    f = big.astype(np.float64)
    a = f[..., 3:4] / 255.0
    pre = np.concatenate([f[..., :3] * a, a], axis=2)
    h, w = big.shape[0] // k, big.shape[1] // k
    pre = pre.reshape(h, k, w, k, 4).mean(axis=(1, 3))
    alpha = pre[..., 3:4]
    col = np.where(alpha > 0, pre[..., :3] / np.maximum(alpha, 1e-9), 0)
    return np.concatenate([np.clip(np.round(col), 0, 255), np.round(alpha * 255)], axis=2).astype(np.uint8)


def overlay_rgba(w: int, h: int, tokens: list[tuple[str, str]] | None = None) -> tuple[np.ndarray, dict]:
    """The S12 overlay (straight alpha) and its regions {name: (x0, y0, x1, y1)}."""
    tokens = tokens or palette_tokens()
    names = dict(tokens)
    paper, ink, key = rgb(names["paper"]), rgb(names["ink"]), rgb(names["key"])
    img = np.zeros((h, w, 4), np.uint8)
    regions: dict[str, tuple[int, int, int, int]] = {}
    rows: dict[str, list[int]] = {}
    for i, x, y in layout(w, h, len(tokens)):
        rows.setdefault(tokens[i][0], [])
        if y not in rows[tokens[i][0]]:
            rows[tokens[i][0]].append(y)
    band_rows = {"ink": rows["ink"][0], "cobalt": next(y for y in rows["cobalt"] if y != rows["ink"][0])}
    ramp = np.round(np.arange(w) * 255.0 / (w - 1)).astype(np.uint8)
    for label, row_token, fill in (("ramp_paper_over_ink", "ink", paper), ("ramp_key_over_cobalt", "cobalt", key)):
        y0 = band_rows[row_token] - GUTTER // 2
        y1 = y0 + PATCH + GUTTER
        img[y0:y1, :, :3] = fill
        img[y0:y1, :, 3] = ramp[None, :]
        regions[label] = (0, y0, w, y1)

    k = 4
    big = Image.new("RGBA", (w * k, h * k), (0, 0, 0, 0))
    dr = ImageDraw.Draw(big)
    cx0, cy0, cx1, cy1 = 140, 620, 940, 1000
    dr.rounded_rectangle([(cx0 + 8) * k, (cy0 + 8) * k, (cx1 + 8) * k, (cy1 + 8) * k], radius=28 * k,
                         fill=ink + (255,))
    dr.rounded_rectangle([cx0 * k, cy0 * k, cx1 * k, cy1 * k], radius=28 * k, fill=paper + (255,),
                         outline=ink + (255,), width=5 * k)
    regions["card"] = (cx0 - 4, cy0 - 4, cx1 + 16, cy1 + 16)
    fnt, font_name = font(170 * k)
    tx, ty = 150 * k, 1180 * k
    dr.text((tx + 5 * k, ty + 5 * k), "SMOKE", font=fnt, fill=ink + (255,), stroke_width=8 * k,
            stroke_fill=ink + (255,))
    dr.text((tx, ty), "SMOKE", font=fnt, fill=paper + (255,), stroke_width=8 * k, stroke_fill=ink + (255,))
    small = downsample(np.asarray(big), k)
    box = np.argwhere(small[1100:, :, 3] > 0)
    regions["caption"] = (int(box[:, 1].min()) - 2, 1100 + int(box[:, 0].min()) - 2, int(box[:, 1].max()) + 3,
                          1100 + int(box[:, 0].max()) + 3)
    m = small[..., 3] > 0
    img[m] = small[m]
    return img, {"regions": regions, "font": font_name}


def expected_composite(bg_rgb: np.ndarray, rgba: np.ndarray) -> np.ndarray:
    a = rgba[..., 3:4].astype(np.float64) / 255.0
    out = a * rgba[..., :3].astype(np.float64) + (1.0 - a) * bg_rgb.astype(np.float64)
    return np.clip(np.round(out), 0, 255).astype(np.uint8)


def composite_error(got: np.ndarray, bg: np.ndarray, rgba: np.ndarray, regions: dict) -> dict:
    """|got - expected_composite(bg, rgba)| over the regions, split into opaque, soft and clear pixels."""
    diff = np.abs(got.astype(int) - expected_composite(bg, rgba).astype(int)).max(axis=2)
    mask = np.zeros(diff.shape, bool)
    for x0, y0, x1, y1 in regions.values():
        mask[max(y0, 0):y1, max(x0, 0):x1] = True
    luma = np.abs((got.astype(float) - expected_composite(bg, rgba).astype(float)) @ np.array([0.2126, 0.7152, 0.0722]))
    alpha = rgba[..., 3]
    out = {}
    for label, sel in (("opaque", alpha == 255), ("soft", (alpha > 0) & (alpha < 255)), ("clear", alpha == 0)):
        v = diff[mask & sel]
        y = luma[mask & sel]
        out[label] = {"n": int(v.size), "max": int(v.max()) if v.size else 0,
                      "mean": round(float(v.mean()), 3) if v.size else 0.0,
                      "p99": float(np.percentile(v, 99)) if v.size else 0.0,
                      "luma_max": round(float(y.max()), 2) if y.size else 0.0,
                      "luma_mean": round(float(y.mean()), 3) if y.size else 0.0}
    per_region = {}
    for name, (x0, y0, x1, y1) in regions.items():
        sub = diff[max(y0, 0):y1, max(x0, 0):x1]
        sa = alpha[max(y0, 0):y1, max(x0, 0):x1]
        soft = sub[(sa > 0) & (sa < 255)]
        per_region[name] = {"max": int(sub[sa > 0].max()) if (sa > 0).any() else 0,
                            "soft_mean": round(float(soft.mean()), 3) if soft.size else 0.0}
    out["per_region"] = per_region
    return out


def overlay_media(w: int, h: int, tokens: list[tuple[str, str]], out_dir: Path) -> tuple[Path, Path, np.ndarray, dict]:
    img, meta = overlay_rgba(w, h, tokens)
    png = save_png(img, out_dir / "overlay.png")
    return png, still_mov(png, out_dir / "overlay.mov", 60, "4444a"), img, meta


BITS = 10
BLOCK = 96
BAR_BOTTOM = 104


def barcode_rgb(i: int, w: int, h: int, tokens: list[tuple[str, str]]) -> np.ndarray:
    names = dict(tokens)
    img = np.empty((h, w, 3), np.uint8)
    img[:] = rgb(names["paper_shade"])
    bits = [(i >> b) & 1 for b in range(BITS)]
    bits.append(sum(bits) % 2)
    y = h - BLOCK - BAR_BOTTOM
    for b, on in enumerate(bits):
        x = 12 + b * BLOCK
        img[y:y + BLOCK, x:x + BLOCK] = rgb(names["paper"]) if on else (0, 0, 0)
    return img


def read_barcode(frame: np.ndarray) -> int | None:
    """The frame number painted by barcode_mov, or None for a frame that is not a valid barcode (black, other)."""
    h, w = frame.shape[:2]
    ref_w, ref_h = (1080, 1920) if h > w else (1920, 1080)
    sx, sy = w / ref_w, h / ref_h
    y = int((ref_h - BAR_BOTTOM - BLOCK / 2) * sy)
    if frame[int(8 * sy), int(w - 8 * sx)].max() < 128:
        return None
    bits = []
    for b in range(BITS + 1):
        x = int((12 + b * BLOCK + BLOCK / 2) * sx)
        v = frame[y - 8:y + 8, x - 8:x + 8].reshape(-1, 3).astype(float).mean()
        bits.append(1 if v > 128 else 0)
    if sum(bits[:BITS]) % 2 != bits[BITS]:
        return None
    return sum(bit << k for k, bit in enumerate(bits[:BITS]))


def barcode_mov(n: int, w: int, h: int, tokens: list[tuple[str, str]], path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = b"".join(barcode_rgb(i, w, h, tokens).tobytes() for i in range(n))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-nostdin", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s",
                    f"{w}x{h}", "-r", "30", "-i", "-", "-vf", TO_709, "-c:v", "prores_ks", "-profile:v", "3",
                    "-pix_fmt", "yuv422p10le", *BT709, str(path)], input=raw, check=True)
    return path


def wav(path: Path, seconds: float = 1.0) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    ff("-f", "lavfi", "-i", f"sine=f=1000:d={seconds}:sample_rate=48000", "-c:a", "pcm_s16le", str(path))
    return path


def srt_time(t: float) -> str:
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def write_srt(path: Path, cues: list[tuple[float, float, str]]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    body = "".join(f"{i}\n{srt_time(a)} --> {srt_time(b)}\n{text}\n\n" for i, (a, b, text) in enumerate(cues, 1))
    path.write_text(body, encoding="utf-8")
    return path


SIZE_KEYS = ("timelineResolutionWidth", "timelineResolutionHeight", "timelineFrameRate")


def project_colour(out_dir: Path) -> tuple[str, dict]:
    """The S12 ``chosen`` project settings, or the S12 ``yrgb`` read-back when S12 failed."""
    s12 = json.loads((out_dir / "S12_toon_color_alpha.json").read_text(encoding="utf-8"))
    if s12.get("chosen"):
        return "s12_chosen", s12["chosen"]["project_settings"]
    return "s12_failed_yrgb", s12["setups"]["yrgb"]["chosen_candidate"]["project_settings"]


def setup_project(d, out_dir: Path, w: int = 1080, h: int = 1920, fps: int = 30) -> dict:
    """Write size, frame rate and the S12 colour settings one key per call, each read back."""
    from _common import try_call

    source, colour = project_colour(out_dir)
    pairs = [("timelineResolutionWidth", str(w)), ("timelineResolutionHeight", str(h)),
             ("timelineFrameRate", str(fps))] + [(k, v) for k, v in colour.items() if k not in SIZE_KEYS]
    return {"colour_source": source, "writes": {k: try_call(d.set_setting_verified, k, v) for k, v in pairs}}


def _self_check() -> None:
    import tempfile

    tokens = palette_tokens()
    assert len(tokens) > 30, len(tokens)
    chart = chart_rgb(1080, 1920, tokens)
    assert patch_error(chart, tokens)["max"] == 0
    ov, meta = overlay_rgba(1080, 1920, tokens)
    comp = expected_composite(chart, ov)
    ref = np.asarray(Image.alpha_composite(Image.fromarray(chart).convert("RGBA"), Image.fromarray(ov, "RGBA")))
    ref = ref[..., :3]
    assert np.abs(comp.astype(int) - ref.astype(int)).max() <= 1
    opaque, clear = ov[..., 3] == 255, ov[..., 3] == 0
    assert (comp[opaque] == ov[..., :3][opaque]).all() and (comp[clear] == chart[clear]).all()
    soft = (ov[..., 3] > 0) & (ov[..., 3] < 255)
    assert soft.sum() > 1000, soft.sum()
    assert composite_error(comp, chart, ov, meta["regions"])["soft"]["max"] == 0
    for w, h in ((1080, 1920), (1920, 1080), (540, 960)):
        for i in (0, 1, 37, 89, 1023):
            fr = barcode_rgb(i, 1080 if h > w else 1920, 1920 if h > w else 1080, tokens)
            if (w, h) == (540, 960):
                fr = np.asarray(Image.fromarray(fr).resize((540, 960), Image.BOX))
            assert read_barcode(fr) == i, (w, h, i, read_barcode(fr))
    assert read_barcode(np.zeros((1920, 1080, 3), np.uint8)) is None
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        _, mov = chart_mov(1080, 1920, tokens, t, 2)
        _, omov, _, _ = overlay_media(1080, 1920, tokens, t)
        bar = barcode_mov(3, 1080, 1920, tokens, t / "bar.mov")
        from _common import decode_rgb

        dec = decode_rgb(mov, 1080, 1920)[0]
        assert patch_error(dec, tokens)["max"] <= 1, patch_error(dec, tokens)["max"]
        assert [read_barcode(f) for f in decode_rgb(bar, 1080, 1920)] == [0, 1, 2]
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(omov), "-frames:v", "1", "-vf",
                              "scale=in_color_matrix=bt709:in_range=tv:out_range=pc,format=rgba", "-f", "rawvideo",
                              "-"], capture_output=True, check=True).stdout
        back = np.frombuffer(raw, np.uint8).reshape(1920, 1080, 4)
        assert np.abs(back.astype(int) - ov.astype(int)).max() <= 2
        write_srt(t / "x.srt", [(0.5, 1.5, "ONE TWO"), (3.5, 4.0, "line a\nline b")])
        assert "00:00:03,500 --> 00:00:04,000\nline a\nline b" in (t / "x.srt").read_text()
    print(f"OK ({len(tokens)} tokens, font {meta['font']}, {int(soft.sum())} soft pixels)")


if __name__ == "__main__":
    _self_check()
