"""Face zones of a full-screen Short: ``framing.json`` (cf-rbx-framing/1), the check and the zone sheet.

A full render writes ``renders/vNN/framing.json``: the canvas, the frame window and, per shot, its first
episode frame, length, camera and each cast member's head box ``[x0, y0, x1, y1]`` in canvas pixels (y down)
on every local frame, or null where the head is not on screen, and ``cut``: per cast member, the local frames on
which its head is cut at the canvas edge. ``check`` fails a frame whose face box enters the title box
(style.json ``layout_full.title_box``) or leaves the face keep-in (``safe_zone.face_keep_in``), apart from exits.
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
EXIT_MOVE_PX = 3.0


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


def _order(e: dict) -> tuple:
    return e["frame"], e["handle"], e["reason"]


def _edge(box, canvas) -> int:
    """The canvas edge a box lies nearest, or past: 0 left, 1 top, 2 right, 3 bottom."""
    x0, y0, x1, y1 = box
    width, height = canvas
    gaps = (x0, y0, width - x1, height - y1)
    return gaps.index(min(gaps))


def _gap(box, edge: int, canvas) -> float:
    return box[edge] if edge < 2 else canvas[edge - 2] - box[edge]


def exit_frames(boxes: list, cut: list[int], failing, canvas) -> set[int]:
    """The local frames on which a head is leaving or entering the frame. Boxes are the head's per-frame boxes
    (None off screen), ``cut`` the frames it is cut at the canvas edge on, failing the frames it fails on. A
    failing cut frame counts when the head's side away from the edge it is cut at (zones._edge) moves at least
    EXIT_MOVE_PX from a neighbouring frame; from each run of cut frames the failing frames before it count while
    the head closes on that edge by at least EXIT_MOVE_PX a frame, and the failing frames after it while the head
    draws away by as much. A head parked by the edge or sitting cut off does not count, and none counts when the
    cut frames or the counted frames take more than half the shot (a head sitting cut off)."""
    frames = len(boxes)
    if not cut or 2 * len(cut) > frames:
        return set()
    failing, cut_at, found = set(failing), set(cut), set()

    def moved(f: int, edge: int) -> bool:
        side = edge + 2 if edge < 2 else edge - 2
        near = [boxes[g] for g in (f - 1, f + 1) if 0 <= g < frames and boxes[g] is not None]
        return any(abs(b[side] - boxes[f][side]) >= EXIT_MOVE_PX for b in near)

    def closing(f: int, g: int, edge: int) -> bool:
        return boxes[f] is not None and _gap(boxes[f], edge, canvas) - _gap(boxes[g], edge, canvas) >= EXIT_MOVE_PX

    for f in sorted(cut_at & failing):
        if boxes[f] is None:
            continue
        edge = _edge(boxes[f], canvas)
        if moved(f, edge):
            found.add(f)
        for step in (-1, 1):
            g = f
            while g + step in failing and g + step not in cut_at and closing(g + step, g, edge):
                g += step
                found.add(g)
    return found if 2 * len(found) <= frames else set()


def classify(framing: dict, style: dict) -> tuple[list[dict], list[dict]]:
    """Failures and listed frames by episode frame. A frame whose face box enters the title box or leaves the face
    keep-in fails, unless it lies inside a shake or whip impulse (the shot's ``shake`` frames, reason ``shake``) or
    exit_frames counts it as the head leaving or entering the frame (reason ``exit``); an exit frame still fails for
    entering the title box unless the head is cut on it. Listed frames are not problems."""
    found = zones(style, framing["canvas"])
    tx0, ty0, tx1, ty1 = found["title"]
    kx0, ky0, kx1, ky1 = found["keep_in"]
    failures, exits = [], []
    for shot_id, shot in framing["shots"].items():
        for handle, boxes in shot["heads"].items():
            found_reasons = {}
            for f, box in enumerate(boxes):
                if box is None:
                    continue
                x0, y0, x1, y1 = box
                reasons = []
                if x0 < kx0 or y0 < ky0 or x1 > kx1 or y1 > ky1:
                    reasons.append("leaves the face keep-in")
                if min(x1, tx1) > max(x0, tx0) and min(y1, ty1) > max(y0, ty0):
                    reasons.append("enters the title box")
                if reasons:
                    found_reasons[f] = (box, reasons)
            shaking = set(shot.get("shake", []))
            cut = shot.get("cut", {}).get(handle, [])
            leaving = exit_frames(boxes, cut, found_reasons, framing["canvas"])
            for f, (box, reasons) in sorted(found_reasons.items()):
                if f in shaking:
                    exits.append({"shot": shot_id, "frame": shot["start"] + f, "handle": handle,
                                  "reason": "shake", "box": box})
                    continue
                if f in leaving:
                    if "leaves the face keep-in" in reasons or f in cut:
                        exits.append({"shot": shot_id, "frame": shot["start"] + f, "handle": handle,
                                      "reason": "exit", "box": box})
                    reasons = [] if f in cut else [r for r in reasons if r == "enters the title box"]
                failures += [{"shot": shot_id, "frame": shot["start"] + f, "handle": handle, "reason": reason,
                              "box": box} for reason in reasons]
    return sorted(failures, key=_order), sorted(exits, key=_order)


def check(framing: dict, style: dict) -> list[dict]:
    """Every frame on which a face box enters the title box or leaves the face keep-in, by episode frame, apart from
    exits (classify)."""
    return classify(framing, style)[0]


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


def _still(frames_dir: Path | None, n: int) -> Path | None:
    found = [frames_dir / f"{n:04d}{ext}" for ext in (".png", ".webp")] if frames_dir else []
    return next((p for p in found if p.is_file()), None)


def tiles(framing: dict, frames_dir: Path | None = None) -> list[dict]:
    """Each shot's tile in order of start: ``{shot, start, frames, mid, frame, still}``. Without frames_dir the
    tile is the mid-frame (still None, the mp4's frame); with it, the rendered still nearest the mid-frame within
    the shot (an earlier one on a tie), or still None when the shot has none."""
    out = []
    for shot_id, shot in sorted(framing["shots"].items(), key=lambda item: item[1]["start"]):
        start, frames = shot["start"], shot["frames"]
        mid = start + frames // 2
        frame, still = mid, None
        if frames_dir is not None:
            for n in sorted(range(start, start + frames), key=lambda n: (abs(n - mid), n)):
                still = _still(frames_dir, n)
                if still is not None:
                    frame = n
                    break
        out.append({"shot": shot_id, "start": start, "frames": frames, "mid": mid, "frame": frame, "still": still})
    return out


def tile_lines(found: list[dict]) -> list[str]:
    """What each still-frame tile shows: a still away from the mid-frame, or the frames a shot without one needs."""
    out = []
    for tile in found:
        if tile["still"] is None:
            out.append(f"{tile['shot']} tile: no still in frames {tile['start']}-{tile['start'] + tile['frames'] - 1}; "
                       f"render --frames {tile['mid']} for it")
        elif tile["frame"] != tile["mid"]:
            out.append(f"{tile['shot']} tile: frame {tile['frame']} (nearest still to mid-frame {tile['mid']})")
    return out


def _mp4_stills(mids: list[int], mp4: Path, tmp: Path) -> list[Path]:
    select = "+".join(f"eq(n\\,{n})" for n in mids)
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-i", str(mp4), "-vf",
                    f"select={select}", "-fps_mode", "passthrough", str(tmp / "%04d.png")],
                   check=True, timeout=300)
    stills = sorted(tmp.glob("*.png"))
    if len(stills) != len(mids):
        raise ValueError(f"{mp4}: holds {len(stills)} of the {len(mids)} shot mid-frames; is it this render?")
    return stills


def sheet(framing: dict, style: dict, out: Path, *, mp4: Path | None = None, frames_dir: Path | None = None,
          failures: list[dict] | None = None) -> Path:
    """Draw the zone sheet: one tile per shot at its mid-frame from the mp4, or at its nearest rendered still
    (tiles), grey when the shot has none,
    with the UI keep-outs shaded, the face keep-in, the title box and each face box, red on a failing frame."""
    from PIL import Image, ImageDraw

    width, height = framing["canvas"]
    found = zones(style, framing["canvas"])
    bad = {(e["frame"], e["handle"]) for e in failures or ()}
    found_tiles = tiles(framing, None if mp4 is not None else frames_dir)
    tile_h = round(TILE_W * height / width)
    columns = min(COLUMNS, len(found_tiles)) or 1
    rows = -(-len(found_tiles) // columns)
    board = Image.new("RGB", (columns * TILE_W, max(1, rows) * tile_h), (0, 0, 0))
    with TemporaryDirectory(prefix=".zones-") as tmp:
        if mp4 is not None and found_tiles:
            stills = _mp4_stills([tile["frame"] for tile in found_tiles], mp4, Path(tmp))
        else:
            stills = [tile["still"] for tile in found_tiles]
        for i, (tile, still) in enumerate(zip(found_tiles, stills)):
            shot_id, shot, mid = tile["shot"], framing["shots"][tile["shot"]], tile["frame"]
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
