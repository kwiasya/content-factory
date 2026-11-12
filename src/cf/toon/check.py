"""Gap between a bench reference and our compiled timeline (``python -m cf.toon.check <video>``).

``<video>/reference/reference.json`` (``cf-bench-reference/1``) holds the reference timing at its ``fps``:
``end_f``, ``cuts_f`` (Shot boundaries), ``soft_cuts_f`` (reference dissolves), ``vo`` (``n``, ``text``,
``start_f``, ``end_f``) and ``captions`` (``text``, ``start_f``, ``end_f``). ``gap`` compares it with
``<video>/toon/timeline.json`` (``cf-toon-timeline/1``) and gives one row per item:

- cut: the nearest Shot boundary; pass at ``|delta| <= 1`` frame, ``<= 3`` for a soft cut;
- vo: the line that starts the segment, matched in order by normalised text (a merged line matches its
  first segment, later segments are ``merged``); pass at ``|delta| <= 4``, fail when the line runs into the
  next one or no line starts the segment;
- caption: the count and each chunk's nearest start, informative only;
- an item whose reference span ends after ``end_f`` is ``extended`` and never fails;
- ``shifts`` (optional, ``[{at_f, by_f, note}]``) are planned re-timings: a reference item at or after ``at_f``
  is compared with its frame plus the summed ``by_f`` (``shift_f`` in the row), and its note says so.

The CLI writes ``<video>/reference/gap.md`` and ``gap.json``, prints the table and exits 1 on a failed
cut or vo row (2 when a file cannot be read).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from cf.toon import schema

SCHEMA = "cf-bench-reference/1"
CUT_TOL_F = 1
SOFT_CUT_TOL_F = 3
VO_TOL_F = 4


def _shift(ref: dict, f: int) -> tuple[int, str]:
    hits = [s for s in ref.get("shifts") or [] if f >= s["at_f"]]
    by = sum(s["by_f"] for s in hits)
    if not hits:
        return 0, ""
    return by, f"shifted {by:+d} on purpose ({'; '.join(s.get('note', '') for s in hits)})"


def _row(kind: str, item: str, ref_f: int, ours: str | None, ours_f: int | None, tol: int | None,
         status: str, note: str = "", shift: tuple[int, str] = (0, "")) -> dict:
    delta = None if ours_f is None else ours_f - ref_f - shift[0]
    note = "; ".join(x for x in (shift[1], note) if x)
    return {"kind": kind, "item": item, "ref_f": ref_f, "shift_f": shift[0], "ours": ours, "ours_f": ours_f,
            "delta_f": delta, "tol_f": tol, "status": status, "note": note}


def _extend(row: dict, ref_end: int, end_f: int) -> dict:
    if ref_end > end_f:
        row["status"] = "extended"
    return row


def _cut_rows(ref: dict, timeline: dict) -> list[dict]:
    shots = timeline["shots"]
    bounds = sorted({s["record_f"] for s in shots} | {s["record_f"] + s["dur_f"] for s in shots})
    soft = set(ref.get("soft_cuts_f") or [])
    rows = []
    for cut in ref["cuts_f"]:
        shift = _shift(ref, cut)
        want = cut + shift[0]
        b = min(bounds, key=lambda x: (abs(x - want), x))
        tol = SOFT_CUT_TOL_F if cut in soft else CUT_TOL_F
        status = "pass" if abs(b - want) <= tol else "fail"
        rows.append(_extend(_row("cut", "soft cut" if cut in soft else "cut", cut, None, b, tol, status,
                                 shift=shift), cut, ref["end_f"]))
    return rows


def normalise(text: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", "", text.lower()).split())


def _vo_rows(ref: dict, timeline: dict) -> list[dict]:
    lines = sorted(timeline.get("lines") or [], key=lambda x: (x["record_f"], x["id"]))
    rows = []
    i = 0
    cur, rest = None, ""
    for seg in ref.get("vo") or []:
        n = len(rows)
        item = f"vo {seg['n']}"
        text = normalise(seg["text"])
        shift = _shift(ref, seg["start_f"])
        line = lines[i] if i < len(lines) else None
        if cur is not None and rest.startswith(text):
            rest = rest[len(text):].strip()
            rows.append(_row("vo", item, seg["start_f"], cur["id"], None, None, "merged",
                             f"inside {cur['id']}", shift))
        elif line is not None and normalise(line["text"]).startswith(text):
            cur, rest = line, normalise(line["text"])[len(text):].strip()
            start = line["record_f"]
            status = "pass" if abs(start - seg["start_f"] - shift[0]) <= VO_TOL_F else "fail"
            note = ""
            nxt = lines[i + 1] if i + 1 < len(lines) else None
            over = 0 if nxt is None else start + line["dur_f"] - nxt["record_f"]
            if over > 0:
                status, note = "fail", f"runs {over} f into {nxt['id']}"
            rows.append(_row("vo", item, seg["start_f"], line["id"], start, VO_TOL_F, status, note, shift))
            i += 1
        else:
            rows.append(_row("vo", item, seg["start_f"], None, None, VO_TOL_F, "fail", "no line starts it", shift))
        _extend(rows[n], seg["end_f"], ref["end_f"])
    return rows


def _caption_rows(ref: dict, timeline: dict) -> list[dict]:
    ours = sorted(timeline.get("captions") or [], key=lambda x: (x["record_f"], x["id"]))
    refs = ref.get("captions") or []
    rows = [_row("caption count", "captions", len(refs), None, len(ours), None, "info")]
    for c in refs:
        shift = _shift(ref, c["start_f"])
        want = c["start_f"] + shift[0]
        near = min(ours, key=lambda x: (abs(x["record_f"] - want), x["record_f"]), default=None)
        row = _row("caption", c["text"], c["start_f"], near and near["id"], near and near["record_f"], None,
                   "info", near["text"] if near else "no caption", shift)
        rows.append(_extend(row, c["end_f"], ref["end_f"]))
    return rows


def failed(rows: list[dict]) -> list[dict]:
    return [r for r in rows if r["status"] == "fail"]


def gap(reference: dict, timeline: dict) -> list[dict]:
    return _cut_rows(reference, timeline) + _vo_rows(reference, timeline) + _caption_rows(reference, timeline)


COLUMNS = ("kind", "item", "ref_f", "shift_f", "ours", "ours_f", "delta_f", "tol_f", "status", "note")


def _cell(x) -> str:
    return "" if x is None else str(x).replace("|", "\\|")


def table(rows: list[dict]) -> str:
    out = ["| " + " | ".join(COLUMNS) + " |", "|" + "---|" * len(COLUMNS)]
    out += ["| " + " | ".join(_cell(r[c]) for c in COLUMNS) + " |" for r in rows]
    return "\n".join(out) + "\n"


def report_md(reference: dict, timeline: dict, rows: list[dict]) -> str:
    bad = failed(rows)
    head = [
        f"# Gap: {timeline.get('episode', '')} against the reference",
        "",
        f"- timeline `source_hash`: `{timeline.get('source_hash', '')}`",
        f"- reference ends at frame {reference['end_f']}, ours at {timeline['duration_f']} ({reference['fps']} fps)",
        f"- tolerances: cut ±{CUT_TOL_F}, soft cut ±{SOFT_CUT_TOL_F}, VO start ±{VO_TOL_F} frames; captions are"
        " informative; `extended` rows end after the reference end and never fail",
        *[f"- planned shift: {x['by_f']:+d} frames from reference frame {x['at_f']} ({x.get('note', '')})"
          for x in reference.get("shifts") or []],
        f"- failed rows: {len(bad)}",
        "",
    ]
    return "\n".join(head) + table(rows)


def _timeline_path(video: Path) -> Path:
    return video / "toon" / "timeline.json" if (video / "toon" / "timeline.json").is_file() else video / "timeline.json"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m cf.toon.check",
                                 description="Compare <video>/toon/timeline.json with <video>/reference/reference.json "
                                             "and write reference/gap.md and gap.json; exit 1 on a failed cut or VO row.")
    ap.add_argument("video", help="Video folder holding reference/reference.json and toon/timeline.json")
    args = ap.parse_args(argv)
    video = Path(args.video)
    try:
        reference = schema.read_json(video / "reference" / "reference.json")
        timeline = schema.read_json(_timeline_path(video))
    except schema.EpisodeError as e:
        print(e)
        return 2
    if reference.get("schema") != SCHEMA:
        print(f"{video / 'reference' / 'reference.json'}: schema {reference.get('schema')!r}, want {SCHEMA}")
        return 2
    rows = gap(reference, timeline)
    bad = failed(rows)
    (video / "reference" / "gap.md").write_text(report_md(reference, timeline, rows), encoding="utf-8")
    doc = {"schema": "cf-bench-gap/1", "source_hash": timeline.get("source_hash"), "failed": len(bad), "rows": rows}
    (video / "reference" / "gap.json").write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n",
                                                   encoding="utf-8")
    print(table(rows), end="")
    print(f"{len(bad)} failed rows")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
