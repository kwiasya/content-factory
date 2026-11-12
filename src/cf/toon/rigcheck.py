"""Rig geometry in rest pose: part boxes, forward kinematics and the unit mapping of ``cf-rig/1``.

1 u is 1 location px at actor scale 1 and the head is H = 100 u. ``check_units`` checks one Rig's views
against that mapping (``docs/toon.md``, ``cf-rig/1``).
"""

from __future__ import annotations

import math
import re

Box = tuple[float, float, float, float]
Matrix = tuple[float, float, float, float, float, float]

PATH_TOKEN = re.compile(r"[A-Za-z]|-?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
PATH_ARGS = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "Q": 4, "Z": 0}
HEAD_TOL = 0.08
TOP_TOL = 0.03
FEET_TOL_U = 6
FACE_BOX_TOL_U = 10


class RigShapeError(ValueError):
    """A shape whose bounds cannot be computed."""


def path_points(d: str) -> list[tuple[float, float]]:
    tokens = PATH_TOKEN.findall(d or "")
    if "".join(tokens) != re.sub(r"[\s,]+", "", d or ""):
        raise RigShapeError(f"path d {d!r} has characters that are not commands or numbers")
    points: list[tuple[float, float]] = []
    x = y = 0.0
    i = 0
    cmd = None
    while i < len(tokens):
        tok = tokens[i]
        if tok.isalpha():
            if tok not in PATH_ARGS:
                raise RigShapeError(f"path command {tok!r} is not allowed (only absolute {' '.join(PATH_ARGS)})")
            cmd = tok
            i += 1
            if cmd == "Z":
                continue
        elif cmd is None or cmd == "Z":
            raise RigShapeError(f"path d {d!r} has a number without a command")
        n = PATH_ARGS[cmd]
        args = tokens[i:i + n]
        if len(args) < n or any(a.isalpha() for a in args):
            raise RigShapeError(f"path command {cmd} needs {n} numbers")
        vals = [float(a) for a in args]
        i += n
        if cmd == "H":
            x = vals[0]
            points.append((x, y))
        elif cmd == "V":
            y = vals[0]
            points.append((x, y))
        else:
            pts = list(zip(vals[0::2], vals[1::2], strict=True))
            points += pts
            x, y = pts[-1]
            if cmd == "M":
                cmd = "L"
    if not points:
        raise RigShapeError("path d has no points")
    return points


def _bounds(points: list[tuple[float, float]]) -> Box:
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def part_bbox(shape: dict, direction: str) -> Box:
    kind = shape.get("type")
    if kind == "path":
        return _bounds(path_points(shape.get("d", "")))
    if kind == "poly":
        return _bounds([(p[0], p[1]) for p in shape["pts"]])
    w = max(shape.get("w", 0), shape.get("w2", 0)) if kind == "wedge" else shape.get("w", 0)
    h = shape.get("h", 0)
    top = {"up": -h, "down": 0, "center": -h / 2}[direction]
    return -w / 2, top, w / 2, top + h


def _mul(a: Matrix, b: Matrix) -> Matrix:
    return (
        a[0] * b[0] + a[2] * b[1],
        a[1] * b[0] + a[3] * b[1],
        a[0] * b[2] + a[2] * b[3],
        a[1] * b[2] + a[3] * b[3],
        a[0] * b[4] + a[2] * b[5] + a[4],
        a[1] * b[4] + a[3] * b[5] + a[5],
    )


def _local(part: dict) -> Matrix:
    r = math.radians(part.get("rot", 0))
    c, s = math.cos(r), math.sin(r)
    return c, s, -s, c, part["pivot"][0], part["pivot"][1]


def rest_matrices(view: dict) -> dict[str, Matrix]:
    by_id = {p["id"]: p for p in view["parts"]}
    out: dict[str, Matrix] = {}

    def world(pid: str) -> Matrix:
        if pid not in out:
            part = by_id[pid]
            parent = part.get("parent")
            out[pid] = _mul(world(parent), _local(part)) if parent else _local(part)
        return out[pid]

    for pid in by_id:
        world(pid)
    return out


def _apply(m: Matrix, x: float, y: float) -> tuple[float, float]:
    return m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]


def world_bboxes(view: dict) -> dict[str, Box]:
    mats = rest_matrices(view)
    out: dict[str, Box] = {}
    for part in view["parts"]:
        x0, y0, x1, y1 = part_bbox(part["shape"], part.get("dir", "up"))
        m = mats[part["id"]]
        out[part["id"]] = _bounds([_apply(m, x, y) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))])
    return out


def head_part(view: dict) -> dict | None:
    heads = [p for p in view["parts"] if p.get("role") == "head"]
    return heads[0] if len(heads) == 1 else None


def head_metrics(view: dict) -> dict[str, float]:
    head = head_part(view)
    if head is None:
        raise RigShapeError("view has no single head part")
    boxes = world_bboxes(view)
    children: dict[str, list[str]] = {}
    for p in view["parts"]:
        children.setdefault(p.get("parent"), []).append(p["id"])
    subtree = [head["id"]]
    for pid in subtree:
        subtree += children.get(pid, [])
    top = boxes[head["id"]][1]
    bottom = max(boxes[pid][3] for pid in subtree)
    return {"top": round(top, 6), "height": round(bottom - top, 6)}


def check_units(rig: dict) -> list[str]:
    if rig.get("kind") == "prop":
        return []
    v: list[str] = []
    want_top = rig["height_H"] * 100
    for vname, view in rig["views"].items():
        try:
            boxes = world_bboxes(view)
            head = head_part(view)
            if head is None:
                continue
            metrics = head_metrics(view)
        except (RigShapeError, KeyError, TypeError, IndexError, ValueError) as e:
            v.append(f"view {vname}: cannot place the parts ({e})")
            continue
        if abs(metrics["height"] - 100) > 100 * HEAD_TOL:
            v.append(f"view {vname}: head {head['id']} is {metrics['height']:g} u tall, H is 100 u "
                     f"(+-{HEAD_TOL:.0%})")
        if abs(-metrics["top"] - want_top) > want_top * TOP_TOL:
            v.append(f"view {vname}: head top at {-metrics['top']:g} u above the feet, height_H "
                     f"{rig['height_H']:g} needs {want_top:g} u (+-{TOP_TOL:.0%})")
        outer = [boxes[p["id"]][3] for p in view["parts"] if p.get("line") == "outer"]
        if outer and abs(max(outer)) > FEET_TOL_U:
            v.append(f"view {vname}: the lowest outer part ends at y {max(outer):g}, the feet are at 0 "
                     f"(+-{FEET_TOL_U} u)")
        box = view.get("face_box")
        if isinstance(box, list) and len(box) == 4:
            hx0, hy0, hx1, hy1 = part_bbox(head["shape"], head.get("dir", "up"))
            u, vv, w, h = box
            t = FACE_BOX_TOL_U
            if u < hx0 - t or vv < hy0 - t or u + w > hx1 + t or vv + h > hy1 + t:
                v.append(f"view {vname}: face_box {box} is outside the head {head['id']} box "
                         f"[{hx0:g}, {hy0:g}, {hx1 - hx0:g}, {hy1 - hy0:g}] (+-{t} u, head frame)")
    return v
