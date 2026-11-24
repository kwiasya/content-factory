"""Face zones of a full-screen Short: ``framing.json`` (cf-rbx-framing/1), the check and the zone sheet.

A full render writes ``renders/vNN/framing.json``: the canvas, the frame window and, per shot, its first
episode frame, length, camera and each cast member's head box ``[x0, y0, x1, y1]`` in canvas pixels (y down)
on every local frame, or null where the head is not on screen. ``check`` fails a frame whose face box enters
the title box (style.json ``layout_full.title_box``) or leaves the face keep-in (``safe_zone.face_keep_in``).
``sheet`` draws one mid-frame per shot with the title box, the UI keep-outs (``safe_zone``) and the face boxes.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

SCHEMA = "cf-rbx-framing/1"
STYLE_PATH = Path(__file__).resolve().parents[3] / "formats" / "roblox-family" / "style.json"
TILE_W = 270
COLUMNS = 4
TITLE_COLOR = (255, 214, 0)
KEEP_OUT_COLOR = (255, 40, 40, 70)
KEEP_IN_COLOR = (80, 160, 255)
FACE_OK = (40, 230, 90)
FACE_BAD = (255, 40, 40)
LINE_PX = 4


def load_style(path: Path | str = STYLE_PATH) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_framing(path: Path, canvas, window, shots: dict) -> Path:
    """Write framing.json, keeping the shots of an earlier framing.json at path that this render did not build."""
    path = Path(path)
    doc = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    kept = doc.get("shots", {}) if doc.get("schema") == SCHEMA and doc.get("canvas") == list(canvas) else {}
    merged = dict(sorted({**kept, **shots}.items(), key=lambda item: item[1]["start"]))
    x, y, w, h = window
    doc = {"schema": SCHEMA, "canvas": list(canvas), "frame_window": {"x": x, "y": y, "w": w, "h": h},
           "shots": merged}
    path.write_text(json.dumps(doc, separators=(",", ":")) + "\n", encoding="utf-8")
    return path


def _box(spec: dict) -> tuple[float, float, float, float]:
    return spec["x"], spec["y"], spec["x"] + spec["w"], spec["y"] + spec["h"]


def zones(style: dict, canvas=(1080, 1920)) -> dict:
    """The title box and the face keep-in as (x0, y0, x1, y1) and the UI keep-outs as a list of them."""
    width, height = canvas
    safe = style["safe_zone"]
    keep = safe["face_keep_in"]
    rail = safe["right_rail"]
    return {
        "title": _box(style["layout_full"]["title_box"]),
        "keep_in": (keep["x0"], keep["y0"], keep["x1"], keep["y1"]),
        "keep_out": [(0, 0, width, safe["top"]), (0, height - safe["bottom"], width, height),
                     (0, 0, safe["left"], height), (width - safe["right"], 0, width, height),
                     (width - rail["width"], rail["from_y"], width, height)],
    }


def check(framing: dict, style: dict) -> list[dict]:
    """Every frame on which a face box enters the title box or leaves the face keep-in, by episode frame."""
    found = zones(style, framing["canvas"])
    tx0, ty0, tx1, ty1 = found["title"]
    kx0, ky0, kx1, ky1 = found["keep_in"]
    failures = []
    for shot_id, shot in framing["shots"].items():
        for handle, boxes in shot["heads"].items():
            for f, box in enumerate(boxes):
                if box is None:
                    continue
                x0, y0, x1, y1 = box
                if x0 < kx0 or y0 < ky0 or x1 > kx1 or y1 > ky1:
                    failures.append({"shot": shot_id, "frame": shot["start"] + f, "handle": handle,
                                     "reason": "leaves the face keep-in", "box": box})
                if min(x1, tx1) > max(x0, tx0) and min(y1, ty1) > max(y0, ty0):
                    failures.append({"shot": shot_id, "frame": shot["start"] + f, "handle": handle,
                                     "reason": "enters the title box", "box": box})
    return sorted(failures, key=lambda e: (e["frame"], e["handle"], e["reason"]))


def lines(failures: list[dict]) -> list[str]:
    """One line per shot, cast member and reason, with its runs of consecutive episode frames."""
    runs: dict[tuple, list[list[int]]] = {}
    for e in failures:
        spans = runs.setdefault((e["shot"], e["handle"], e["reason"]), [])
        if spans and spans[-1][1] == e["frame"] - 1:
            spans[-1][1] = e["frame"]
        else:
            spans.append([e["frame"], e["frame"]])
    out = []
    for (shot, handle, reason), spans in sorted(runs.items(), key=lambda item: item[1][0][0]):
        text = ", ".join(f"{a}" if a == b else f"{a}-{b}" for a, b in spans)
        out.append(f"{shot} frame{'s' if len(spans) > 1 or spans[0][0] != spans[0][1] else ''} {text}: "
                   f"{handle} {reason}")
    return out


def _stills(framing: dict, mids: list[int], mp4: Path | None, frames_dir: Path | None, tmp: Path) -> list[Path]:
    if mp4 is not None:
        select = "+".join(f"eq(n\\,{n})" for n in mids)
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-i", str(mp4), "-vf",
                        f"select={select}", "-fps_mode", "passthrough", str(tmp / "%04d.png")],
                       check=True, timeout=300)
        stills = sorted(tmp.glob("*.png"))
        if len(stills) != len(mids):
            raise ValueError(f"{mp4}: holds {len(stills)} of the {len(mids)} shot mid-frames; is it this render?")
        return stills
    stills = []
    for n in mids:
        found = [frames_dir / f"{n:04d}{ext}" for ext in (".png", ".webp")] if frames_dir else []
        stills.append(next((p for p in found if p.is_file()), None))
    return stills


def sheet(framing: dict, style: dict, out: Path, *, mp4: Path | None = None, frames_dir: Path | None = None,
          failures: list[dict] | None = None) -> Path:
    """Draw the zone sheet: one tile per shot at its mid-frame, from the mp4 (or the render's stills, or grey),
    with the UI keep-outs shaded, the face keep-in, the title box and each face box, red on a failing frame."""
    from PIL import Image, ImageDraw

    width, height = framing["canvas"]
    found = zones(style, framing["canvas"])
    bad = {(e["frame"], e["handle"]) for e in failures or ()}
    shots = sorted(framing["shots"].items(), key=lambda item: item[1]["start"])
    mids = [shot["start"] + shot["frames"] // 2 for _, shot in shots]
    tile_h = round(TILE_W * height / width)
    columns = min(COLUMNS, len(shots)) or 1
    rows = -(-len(shots) // columns)
    board = Image.new("RGB", (columns * TILE_W, max(1, rows) * tile_h), (0, 0, 0))
    with TemporaryDirectory(prefix=".zones-") as tmp:
        stills = _stills(framing, mids, mp4, frames_dir, Path(tmp)) if shots else []
        for i, ((shot_id, shot), mid, still) in enumerate(zip(shots, mids, stills)):
            if still is None:
                picture = Image.new("RGB", (width, height), (60, 60, 60))
            else:
                with Image.open(still) as image:
                    picture = image.convert("RGB").resize((width, height))
            shade = Image.new("RGBA", (width, height), (0, 0, 0, 0))
            draw = ImageDraw.Draw(shade)
            for box in found["keep_out"]:
                draw.rectangle(box, fill=KEEP_OUT_COLOR)
            picture = Image.alpha_composite(picture.convert("RGBA"), shade).convert("RGB")
            draw = ImageDraw.Draw(picture)
            draw.rectangle(found["keep_in"], outline=KEEP_IN_COLOR, width=LINE_PX)
            draw.rectangle(found["title"], outline=TITLE_COLOR, width=LINE_PX)
            local = mid - shot["start"]
            for handle, boxes in shot["heads"].items():
                box = boxes[local] if local < len(boxes) else None
                if box is not None:
                    color = FACE_BAD if (mid, handle) in bad else FACE_OK
                    draw.rectangle(box, outline=color, width=LINE_PX * 2)
                    draw.text((box[0], box[3] + 6), handle, fill=color, font_size=36)
            draw.text((24, 24), f"{shot_id} f{mid} {shot.get('camera', '')}", fill=(255, 255, 255), font_size=48,
                      stroke_width=3, stroke_fill=(0, 0, 0))
            board.paste(picture.resize((TILE_W, tile_h)), ((i % columns) * TILE_W, (i // columns) * tile_h))
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    board.save(out)
    return out
