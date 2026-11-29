"""Face zones of a full-screen Short: ``framing.json`` (cf-rbx-framing/1), the check and the zone sheet.

A full render writes ``renders/vNN/framing.json``: the canvas, the frame window and, per shot, its first
episode frame, length, camera and each cast member's head box ``[x0, y0, x1, y1]`` in canvas pixels (y down)
on every local frame, or null where the head is not on screen, and ``cut``: per cast member, the local frames on
which its head is cut at the canvas edge, and optionally ``skip``: the cast members the check leaves out (an ots shot's
``over`` head; shots.unchecked_heads), and ``title_only``: the cast members checked for the title box alone (every head
of a pov_hands shot; shots.title_only_heads). ``check`` fails a frame whose face box enters the title box
(style.json ``layout_full.title_box``) or leaves the face keep-in (``safe_zone.face_keep_in``), apart from exits.
``sheet`` draws one mid-frame per shot with the title box, the UI keep-outs (``safe_zone``) and the face boxes.
Each episode reads its Format's ``style.json`` (``episode_style``); an untitled Format (``episode.UNTITLED_FORMATS``)
burns no title, so its layouts have no title box and nothing is checked or drawn for one.
"""

from __future__ import annotations

import json
import statistics
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from cf.rbx.episode import UNTITLED_FORMATS

SCHEMA = "cf-rbx-framing/1"
FORMATS = Path(__file__).resolve().parents[3] / "formats"
DEFAULT_FORMAT = "roblox-family"
STYLE_PATH = FORMATS / DEFAULT_FORMAT / "style.json"
TILE_W = 270
COLUMNS = 4
TITLE_COLOR = (255, 214, 0)
KEEP_OUT_COLOR = (255, 40, 40, 70)
KEEP_IN_COLOR = (80, 160, 255)
FACE_OK = (40, 230, 90)
FACE_BAD = (255, 40, 40)
LINE_PX = 4
CLIPPED_PX = 0.5
EXIT_BACKTRACK_PX = 1.0
EXIT_SPAN_PX = 24.0
EXIT_SPAN_HEIGHTS = 0.15
PARKED_FRAMES = 6
PARKED_SPAN_PX = 6.0


def load_style(path: Path | str = STYLE_PATH) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def episode_style(episode: dict) -> dict:
    """The style.json of the episode's Format (roblox-family for a version 1 file without one); an untitled
    Format's layouts lose their title box."""
    fmt = episode.get("format", DEFAULT_FORMAT)
    style = load_style(FORMATS / fmt / "style.json")
    if fmt in UNTITLED_FORMATS:
        for layout in style.values():
            if isinstance(layout, dict):
                layout.pop("title_box", None)
    return style


def write_framing(path: Path, canvas, window, shots: dict) -> Path:
    """Write framing.json, keeping the shots of an earlier framing.json at path that this render did not build.

    The read, merge and write hold an exclusive lock on ``.framing.lock`` beside it and the file is replaced whole,
    so the parts of a split render (``cf.rbx render --jobs``) can each merge their shots."""
    import fcntl
    import os

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path.with_name(".framing.lock"), "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        doc = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        kept = doc.get("shots", {}) if doc.get("schema") == SCHEMA and doc.get("canvas") == list(canvas) else {}
        merged = dict(sorted({**kept, **shots}.items(), key=lambda item: item[1]["start"]))
        x, y, w, h = window
        doc = {"schema": SCHEMA, "canvas": list(canvas), "frame_window": {"x": x, "y": y, "w": w, "h": h},
               "shots": merged}
        staged = path.with_name(f".{path.name}.{os.getpid()}")
        staged.write_text(json.dumps(doc, separators=(",", ":")) + "\n", encoding="utf-8")
        staged.replace(path)
    return path


def framed_shots(path: Path, canvas) -> set[str]:
    """The shot ids an earlier framing.json at path holds for this canvas (none without one)."""
    path = Path(path)
    if not path.is_file():
        return set()
    doc = json.loads(path.read_text(encoding="utf-8"))
    return set(doc.get("shots", {})) if doc.get("schema") == SCHEMA and doc.get("canvas") == list(canvas) else set()


def _box(spec: dict) -> tuple[float, float, float, float]:
    return spec["x"], spec["y"], spec["x"] + spec["w"], spec["y"] + spec["h"]


def zones(style: dict, canvas=(1080, 1920)) -> dict:
    """The title box (None without one) and the face keep-in as (x0, y0, x1, y1) and the UI keep-outs as a list of
    them."""
    width, height = canvas
    safe = style["safe_zone"]
    keep = safe["face_keep_in"]
    rail = safe["right_rail"]
    return {
        "title": _box(style["layout_full"]["title_box"]) if "title_box" in style["layout_full"] else None,
        "keep_in": (keep["x0"], keep["y0"], keep["x1"], keep["y1"]),
        "keep_out": [(0, 0, width, safe["top"]), (0, height - safe["bottom"], width, height),
                     (0, 0, safe["left"], height), (width - safe["right"], 0, width, height),
                     (width - rail["width"], rail["from_y"], width, height)],
    }


def _order(e: dict) -> tuple:
    return e["frame"], e["handle"], e["reason"]


def _gap(box, edge: int, canvas) -> float:
    return box[edge] if edge < 2 else canvas[edge - 2] - box[edge]


def _centre(box, axis: int) -> float:
    return (box[axis] + box[axis + 2]) / 2


def _span(boxes: list, frames: list[int], axis: int) -> float:
    values = [_centre(boxes[f], axis) for f in frames]
    return max(values) - min(values)


def _runs(frames: list[int]) -> list[list[int]]:
    runs: list[list[int]] = []
    for f in frames:
        if runs and runs[-1][-1] == f - 1:
            runs[-1].append(f)
        else:
            runs.append([f])
    return runs


def _parked(boxes: list, window: list[int], side: int | None) -> set[int]:
    def still(first: int, last: int) -> bool:
        frames = window[max(first - 1, 0):last + 1]
        sides = [] if side is None else [boxes[f][side] for f in frames]
        return (all(_span(boxes, frames, axis) < PARKED_SPAN_PX for axis in (0, 1))
                and (not sides or max(sides) - min(sides) < PARKED_SPAN_PX))

    found: set[int] = set()
    for i in range(len(window)):
        j = i
        while j + 1 < len(window) and still(i, j + 1):
            j += 1
        if j - i + 1 >= PARKED_FRAMES:
            found.update(window[i:j + 1])
    return found


def _approach(boxes: list, window: list[int], side: int | None) -> set[int]:
    if side is None:
        axis = max((0, 1), key=lambda a: (_span(boxes, window, a), -a))
        p = [_centre(boxes[f], axis) for f in window]
    else:
        p = [boxes[f][side] for f in window]
    kept: set[int] = set()
    for order in (list(range(len(p))), list(range(len(p) - 1, -1, -1))):
        way = 0
        kept.add(order[0])
        for a, b in zip(order, order[1:]):
            if not way and abs(p[b] - p[order[0]]) >= 2:
                way = 1 if p[b] > p[order[0]] else -1
            if way and (p[b] - p[a]) * way < -EXIT_BACKTRACK_PX:
                break
            kept.add(b)
    return {window[i] for i in kept}


def exit_frames(boxes: list, cut: list[int], failing, canvas) -> set[int]:
    """The local frames on which a head is leaving or entering the frame. Boxes are the head's per-frame boxes
    (None off screen), ``cut`` the frames it is cut on, failing the frames it fails on. Each run of consecutive cut
    frames with boxes opens a window, which takes in the failing uncut frames next to it while the head's gap to the
    edge it is clipped at (a gap of CLIPPED_PX or less; at a corner the edge across which its centre travels most over
    the run and the frames next to it) shrinks toward the run, give or take EXIT_BACKTRACK_PX a frame. A run cut only
    by the camera's clip start, at no canvas edge, is judged by its centre's travel alone: its window takes in the
    failing uncut frames next to it while the centre keeps travelling the run's way along the axis it travels most on,
    give or take as much. The window is an exit when the head's centre travels at least EXIT_SPAN_PX, or
    EXIT_SPAN_HEIGHTS of the head's median height, along the axis it travels most on, over the window, or over the
    window and the frames next to it when it is shorter than PARKED_FRAMES (a head crossing the edge in a frame or
    two). Inside an exit, a stretch of
    PARKED_FRAMES or more frames over which the centre, from the frame before the stretch, stays within PARKED_SPAN_PX
    on both axes, as does the head's side away from the edge (a cut box's centre moves at half the head's speed), is
    parked and does not count, nor does a frame off both monotone approaches: from the window's first frame forward
    and from its last frame backward, frames count while the head's side away from the edge (in a clip-start window
    its centre on the axis it travels most on) keeps the way of its first move of 2 px or more, give or take
    EXIT_BACKTRACK_PX a frame, up to the first frame that breaks it. None counts when the cut frames or the counted
    frames take more than half the shot (a head sitting cut off)."""
    frames = len(boxes)
    if not cut or 2 * len(cut) > frames:
        return set()
    failing, cut_at = set(failing), set(cut)
    need = max(EXIT_SPAN_PX, EXIT_SPAN_HEIGHTS * statistics.median(b[3] - b[1] for b in boxes if b is not None))
    found: set[int] = set()
    for run in _runs([f for f in sorted(cut_at) if 0 <= f < frames and boxes[f] is not None]):
        edges = sorted({e for f in run for e in range(4) if _gap(boxes[f], e, canvas) <= CLIPPED_PX})
        around = sorted(run + [g for g in (run[0] - 1, run[-1] + 1) if 0 <= g < frames and boxes[g] is not None])
        side = None
        if edges:
            edge = max(edges, key=lambda e: (_span(boxes, around, e % 2), -e))
            side = edge + 2 if edge < 2 else edge - 2

            def steady(g: int, step: int) -> bool:
                return _gap(boxes[g + step], edge, canvas) - _gap(boxes[g], edge, canvas) >= -EXIT_BACKTRACK_PX
        else:
            axis = max((0, 1), key=lambda a: (_span(boxes, around, a), -a))
            way = 1 if _centre(boxes[around[-1]], axis) >= _centre(boxes[around[0]], axis) else -1

            def steady(g: int, step: int) -> bool:
                return step * way * (_centre(boxes[g + step], axis) - _centre(boxes[g], axis)) >= -EXIT_BACKTRACK_PX
        window = list(run)
        for step, g in ((-1, run[0]), (1, run[-1])):
            while g + step in failing and g + step not in cut_at and boxes[g + step] is not None and steady(g, step):
                g += step
                window.append(g)
        window.sort()
        travel = window if len(window) >= PARKED_FRAMES else window + [
            g for g in (window[0] - 1, window[-1] + 1) if 0 <= g < frames and boxes[g] is not None]
        if max(_span(boxes, travel, axis) for axis in (0, 1)) >= need:
            found |= (failing & _approach(boxes, window, side)) - _parked(boxes, window, side)
    return found if 2 * len(found) <= frames else set()


def classify(framing: dict, style: dict) -> tuple[list[dict], list[dict]]:
    """Failures and listed frames by episode frame. A frame whose face box enters the title box or leaves the face
    keep-in fails, unless it lies inside a shake or whip impulse (the shot's ``shake`` frames, reason ``shake``) or
    exit_frames counts it as the head leaving or entering the frame (reason ``exit``); an exit frame still fails for
    entering the title box unless the head is cut on it. Listed frames are not problems."""
    found = zones(style, framing["canvas"])
    title = found["title"]
    kx0, ky0, kx1, ky1 = found["keep_in"]
    failures, exits = [], []
    for shot_id, shot in framing["shots"].items():
        skipped, title_only = set(shot.get("skip", ())), set(shot.get("title_only", ()))
        for handle, boxes in shot["heads"].items():
            if handle in skipped:
                continue
            found_reasons = {}
            for f, box in enumerate(boxes):
                if box is None:
                    continue
                x0, y0, x1, y1 = box
                reasons = []
                if handle not in title_only and (x0 < kx0 or y0 < ky0 or x1 > kx1 or y1 > ky1):
                    reasons.append("leaves the face keep-in")
                if title and min(x1, title[2]) > max(x0, title[0]) and min(y1, title[3]) > max(y0, title[1]):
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


def shot_lines(shot_id: str, entry: dict, style: dict, canvas) -> list[str]:
    """The problem lines (lines) of one shot's framing.json entry, checked as check checks a whole render."""
    return lines(check({"canvas": list(canvas), "shots": {shot_id: entry}}, style))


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
            if found["title"]:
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
