"""S15: ``Timeline.ExportFrame`` as the frame check for cf.toon (21.2).

A 1080x1920 timeline: a 90-frame barcode clip (each frame paints its own number) on V1 at start+10, the S12
overlay PNG on V4 at start+40 for 20 frames. 20 shuffled offsets exported to files, once from the Edit page and
once right after a render, each decoded back to its frame number (black before the clip, refused past the
timeline end); three of them compared with a PNG render and
with playhead + ExportCurrentFrameAsStill; the overlay composite at offset 50; maxDimension, region of interest
and encodedString; TimelineItem.ExportFrame and ExportThumbnails recorded. PASS when every barcode is right in
both runs and ExportFrame matches the render within 1; else cf.toon checks frames with playhead stills.
"""

import base64
import random
import time
from datetime import date

import _toon_media as tm
import cv2
import numpy as np
from _common import FPS, OUT_DIR, fresh_driver, render_frame, run, try_call

from cf.build import timecode

W, H = 1080, 1920
MEDIA = OUT_DIR / "S15"
CLIP_AT, CLIP_LEN = 10, 90
OV_AT, OV_LEN = 40, 20
TOL = {"opaque": 2, "soft_max": 4, "soft_mean": 1.5}


def read_rgb(path) -> np.ndarray | None:
    img = cv2.imread(str(path), cv2.IMREAD_COLOR)
    return None if img is None else img[..., ::-1].copy()


def export(d, tl, off: int, name: str, opts: dict | None = None) -> tuple[dict, np.ndarray | None]:
    path = MEDIA / f"{name}.png"
    path.unlink(missing_ok=True)
    res = d.call(tl.ExportFrame, off, {"outputType": "file", "filePath": str(path), **(opts or {})}, timeout=60)
    return dict(res or {}), read_rgb(path)


def expected_code(off: int) -> int | None:
    return off - CLIP_AT if CLIP_AT <= off < CLIP_AT + CLIP_LEN else None


def sweep(d, tl, offsets: list[int], tag: str, length: int) -> dict:
    rows = []
    tc_before = d.call(tl.GetCurrentTimecode)
    page = d.call(d.resolve.GetCurrentPage)
    t0 = time.monotonic()
    for off in offsets:
        res, img = export(d, tl, off, f"{tag}-{off:03d}")
        code = tm.read_barcode(img) if img is not None else "no file"
        black = img is not None and int(img.max()) <= 16
        want = expected_code(off)
        if off >= length:
            ok = res.get("success") is False and bool(res.get("error"))
        else:
            ok = code == want if want is not None else black
        rows.append({"offset": off, "result": res, "code": code, "black": black, "expected": want, "ok": ok})
    return {"page": page, "tc_before": tc_before, "tc_after": d.call(tl.GetCurrentTimecode),
            "seconds": round(time.monotonic() - t0, 2), "rows": rows, "right": sum(r["ok"] for r in rows),
            "n": len(rows)}


def still(d, tl, frame: int, path) -> np.ndarray | None:
    d.call(d.resolve.OpenPage, "edit")
    path.unlink(missing_ok=True)
    d.call(tl.SetCurrentTimecode, timecode(frame - 30, FPS))
    time.sleep(1.0)
    d.call(tl.SetCurrentTimecode, timecode(frame, FPS))
    for _ in range(3):
        if d.call(d.project.ExportCurrentFrameAsStill, str(path), timeout=60) and path.exists():
            break
        time.sleep(1.0)
    return read_rgb(path)


def maxdiff(a, b) -> int | None:
    if a is None or b is None or a.shape != b.shape:
        return None
    return int(np.abs(a.astype(int) - b.astype(int)).max())


def body(rec):
    MEDIA.mkdir(parents=True, exist_ok=True)
    tokens = tm.palette_tokens()
    bar = tm.barcode_mov(CLIP_LEN, W, H, tokens, MEDIA / "barcode.mov")
    ov_png, _, overlay, meta = tm.overlay_media(W, H, tokens, MEDIA)
    d = fresh_driver(f"smoke-{date.today().isoformat()}-s15")
    rec["project_settings"] = tm.setup_project(d, OUT_DIR)
    clip, png = d.import_media([bar, ov_png], bin_name="S15")
    tl = d.create_timeline("S15", W, H, FPS, custom=False)
    start = int(d.call(tl.GetStartFrame))
    d.ensure_tracks(tl, "video", 4)
    (v1,) = d.append([{"mediaPoolItem": clip, "startFrame": 0, "endFrame": CLIP_LEN, "trackIndex": 1,
                       "recordFrame": start + CLIP_AT, "mediaType": 1}])
    (v4,) = d.append([{"mediaPoolItem": png, "startFrame": 0, "endFrame": OV_LEN, "trackIndex": 4,
                       "recordFrame": start + OV_AT, "mediaType": 1}])
    d.trim_item_end_verified(v4, start + OV_AT + OV_LEN)
    rec["items"] = {"v1": [d.call(v1.GetStart), d.call(v1.GetEnd)], "v4": [d.call(v4.GetStart), d.call(v4.GetEnd)]}

    rng = random.Random(15)
    offsets = rng.sample(range(0, 110), 20)
    rec["offsets"] = offsets
    d.call(d.resolve.OpenPage, "edit")
    length = int(d.call(tl.GetEndFrame)) - start
    rec["timeline_length"] = length
    rec["edit_page"] = sweep(d, tl, offsets, "edit", length)

    picks = [o for o in offsets if expected_code(o) is not None and not OV_AT <= o < OV_AT + OV_LEN][:2] + [OV_AT + 10]
    cmp = []
    for off in picks:
        _, ef = export(d, tl, off, f"cmp-ef-{off:03d}")
        rf = render_frame(d, start + off, MEDIA / "render", f"cmp-{off:03d}")
        st = still(d, tl, start + off, MEDIA / f"cmp-still-{off:03d}.png")
        cmp.append({"offset": off, "export_vs_render": maxdiff(ef, rf), "still_vs_render": maxdiff(st, rf),
                    "export_vs_still": maxdiff(ef, st)})
    rec["vs_render"] = cmp

    render_frame(d, start + 5, MEDIA / "render", "pre-deliver")
    rec["after_render"] = sweep(d, tl, rng.sample(offsets, len(offsets)), "deliver", length)

    d.call(d.resolve.OpenPage, "edit")
    off = OV_AT + 10
    _, with_ov = export(d, tl, off, "ov-on")
    dis = {"returned": d.call(v4.SetClipEnabled, False), "enabled": d.call(v4.GetClipEnabled)}
    _, bg = export(d, tl, off, "ov-off")
    d.call(v4.SetClipEnabled, True)
    rec["overlay"] = {"disable": dis, "re_enabled": d.call(v4.GetClipEnabled)}
    if with_ov is not None and bg is not None:
        e = tm.composite_error(with_ov, bg, overlay, meta["regions"])
        rec["overlay"]["composite"] = {k: e[k] for k in ("opaque", "soft", "clear")}
        rec["overlay"]["within_s12_tolerance"] = e["opaque"]["max"] <= TOL["opaque"] and \
            e["soft"]["max"] <= TOL["soft_max"] and e["soft"]["mean"] <= TOL["soft_mean"]

    full_res, full = export(d, tl, 30, "opt-full")
    small_res, small = export(d, tl, 30, "opt-max960", {"maxDimension": 960})
    roi_res, roi = export(d, tl, 30, "opt-roi", {"roiX": 0.25, "roiY": 0.25, "roiWidth": 0.5, "roiHeight": 0.5})
    enc = d.call(tl.ExportFrame, 30, {"outputType": "encodedString", "encodedImageFormat": "jpg"}, timeout=60) or {}
    enc_img = None
    if enc.get("data"):
        enc_img = cv2.imdecode(np.frombuffer(base64.b64decode(enc["data"]), np.uint8), cv2.IMREAD_COLOR)
    crop = full[H // 4:H // 4 + H // 2, W // 4:W // 4 + W // 2] if full is not None else None
    rec["options"] = {
        "full": {k: full_res.get(k) for k in ("success", "width", "height", "error")},
        "max960": {**{k: small_res.get(k) for k in ("success", "width", "height", "error")},
                   "file_size": list(small.shape[1::-1]) if small is not None else None},
        "roi": {**{k: roi_res.get(k) for k in ("success", "width", "height", "error")},
                "file_size": list(roi.shape[1::-1]) if roi is not None else None, "vs_crop_max": maxdiff(roi, crop)},
        "encoded_jpg": {"success": enc.get("success"), "width": enc.get("width"), "height": enc.get("height"),
                        "bytes": len(enc.get("data") or ""), "decodes": enc_img is not None,
                        "decoded_size": list(enc_img.shape[1::-1]) if enc_img is not None else None},
    }

    item_path = MEDIA / "item-v4.png"
    item_path.unlink(missing_ok=True)
    ir = try_call(d.call, v4.ExportFrame, 5, {"outputType": "file", "filePath": str(item_path)})
    item = cv2.imread(str(item_path), cv2.IMREAD_UNCHANGED)
    rec["item_export"] = {"result": ir, "channels": None if item is None else (item.shape[2] if item.ndim == 3 else 1),
                          "size": None if item is None else [item.shape[1], item.shape[0]]}
    if item is not None and item.ndim == 3 and item.shape[:2] == (H, W):
        rgb = item[..., :3][..., ::-1]
        rec["item_export"]["vs_overlay_rgb_where_opaque"] = int(np.abs(rgb.astype(int) - overlay[..., :3].astype(int))
                                                                [overlay[..., 3] == 255].max())
        rec["item_export"]["vs_timeline_frame"] = maxdiff(rgb, with_ov)
        ys, xs = np.nonzero(overlay[..., 3] == 0)
        rec["item_export"]["clear_pixel_rgb"] = [int(v) for v in rgb[ys[0], xs[0]]]
    thumbs = MEDIA / "thumbs.png"
    thumbs.unlink(missing_ok=True)
    tr = try_call(d.call, tl.ExportThumbnails, [0, 20, 50, {"frameOffset": 80, "label": "f80"}],
                  {"outputType": "file", "filePath": str(thumbs)})
    rec["thumbnails"] = {"result": tr, "file": thumbs.exists()}
    d.save()

    ok_sweeps = rec["edit_page"]["right"] == 20 and rec["after_render"]["right"] == 20
    ok_render = all(c["export_vs_render"] is not None and c["export_vs_render"] <= 1 for c in cmp)
    rec["holds"] = {"sweeps": ok_sweeps, "vs_render": ok_render}
    rec["frame_export"] = "export_frame" if ok_sweeps and ok_render else "playhead"
    return "PASS" if ok_sweeps and ok_render else "FAIL"


run("S15_export_frame", body)
