"""Shared setup for the Resolve smoke tests S1-S16.

Every test runs only inside a ``smoke-*`` project (``smoke-<today>`` by default), prints one of
PASS / FAIL / SKIP plus the raw values it read back, and writes them to
``tests/smoke/out/<test>.json``.
"""

from __future__ import annotations

import json
import os
import sys
import traceback
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from cf.resolve_driver import ResolveDriver, ResolveError, same_value  # noqa: E402,F401

PROJECT = f"smoke-{date.today().isoformat()}"
MEDIA_DIR = Path("/Users/anastasiiahlushchenko/Projects/Instagram/1")
HLG_CLIP = Path(os.environ.get("CF_SMOKE_HLG_CLIP", MEDIA_DIR / "IMG_0332.MOV"))  # iPhone HLG / Dolby Vision 1080p60, rotated
SDR_CLIP = Path(os.environ.get("CF_SMOKE_SDR_CLIP", MEDIA_DIR / "IMG_1621.mov"))  # iPhone SDR 4K30, rotated
OUT_DIR = Path(__file__).resolve().parent / "out"
RENDER_DIR = Path.home() / "Movies" / "content-factory" / "smoke"
FPS = 30


def driver(project: str = PROJECT) -> ResolveDriver:
    d = ResolveDriver(timeout=60)
    d.connect()
    d.get_or_create_project(project)
    return d


def fresh_driver(project: str) -> ResolveDriver:
    """A driver on a newly created ``smoke-*`` project: an earlier one of that name is deleted first."""
    if not project.startswith("smoke-"):
        raise ResolveError(f"fresh_driver only recreates smoke projects: {project!r}")
    d = ResolveDriver(timeout=60)
    d.connect()
    pm = d.call(d.resolve.GetProjectManager)
    if project in (d.call(pm.GetProjectListInCurrentFolder) or []):
        current = d.call(pm.GetCurrentProject)
        if current is not None and d.call(current.GetName) == project:
            d.call(pm.CloseProject, current, timeout=120)
        if not d.call(pm.DeleteProject, project, timeout=120):
            raise ResolveError(f"DeleteProject({project!r}) returned False")
    d.get_or_create_project(project)
    return d


def render_frame(d: ResolveDriver, frame: int, out_dir: Path, name: str, extra: dict | None = None):
    """Render one timeline frame of the current timeline as an 8-bit PNG; return it as HxWx3 uint8."""
    import cv2

    out_dir.mkdir(parents=True, exist_ok=True)
    for f in out_dir.glob(f"{name}*"):
        f.unlink()
    tl = d.call(d.project.GetCurrentTimeline)
    st = d.call(tl.GetSettings) or {}
    d.call(d.project.SetCurrentRenderMode, 1)
    d.render(out_dir / name, fmt="png", codec="RGB8",
             settings={"SelectAllFrames": False, "MarkIn": frame, "MarkOut": frame, "ExportAudio": False,
                       "ExportVideo": True, "FormatWidth": int(st["timelineResolutionWidth"]),
                       "FormatHeight": int(st["timelineResolutionHeight"]), **(extra or {})})
    png = sorted(out_dir.glob(f"{name}*.png"))[0]
    img = cv2.imread(str(png), cv2.IMREAD_COLOR)
    return img[..., ::-1].copy()


def decode_rgb(path: Path, w: int, h: int):
    """Every frame of a Rec.709 limited-range video as NxHxWx3 uint8 RGB (ffmpeg rgb24)."""
    import subprocess

    import numpy as np

    raw = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(path), "-vf",
                          "scale=in_color_matrix=bt709:in_range=tv:out_range=pc:flags=accurate_rnd+full_chroma_int,"
                          "format=rgb24", "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.uint8).reshape(-1, h, w, 3)


def media(d: ResolveDriver):
    """Return (hlg_item, sdr_item) MediaPoolItems, importing once."""
    return tuple(d.import_media([HLG_CLIP, SDR_CLIP]))


def try_call(fn, *args):
    """Call and capture result or exception text (for recording raw API behaviour)."""
    try:
        return {"ok": True, "value": fn(*args)}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}


def jsonable(x):
    if isinstance(x, dict):
        return {str(k): jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [jsonable(v) for v in x]
    if isinstance(x, (str, int, float, bool)) or x is None:
        return x
    return repr(x)


def run(name: str, body) -> None:
    """Run ``body(record)``; it returns 'PASS' / 'FAIL' / 'SKIP'. Prints and saves."""
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    record: dict = {}
    try:
        result = body(record)
    except Exception as exc:  # noqa: BLE001
        result = "FAIL"
        record["exception"] = f"{type(exc).__name__}: {exc}"
        record["traceback"] = traceback.format_exc()
    record = jsonable(record)
    (OUT_DIR / f"{name}.json").write_text(json.dumps({"result": result, **record}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"{name}: {result}")
    print(json.dumps(record, indent=2, ensure_ascii=False))
    sys.exit(0 if result in ("PASS", "SKIP") else 1)
