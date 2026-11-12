"""S11: Library Asset cues the way cf.build places them (docs/script-schema.md, Assets).

Generates its own media with ffmpeg into tests/smoke/out/S11/ (no Pack, no external clips) and records:
tracks up to V4/A3; an mp3 on A3 (start/end, clip FPS, AudioVolume -7.3 / +12 / +20 read back); a 512x512
ProRes 4444 disc on V4 with ZoomX 0.4444, Pan 0, Tilt 120 and a still (centroid -> the Tilt sign, diameter
-> whether scaleToFit upscales a small item); a png appended for 45 frames, laid at the still duration and
trimmed with ResolveDriver.trim_item_end_verified (``png_offsets``, ``png_trim_render``: the last planned
frame shows it, the next does not), and one appended for 200 frames; a VP9 webm with alpha (import, alpha
mode, transparency in a still); a 1280x720 mp4 meme with stereo sound as a video and an audio append (audio
track spill); what one Pan and one Tilt unit move in px per canvas (2160x3840 ``units_portrait``, 3840x2160
``units_landscape``), source shape (square disc, 512x1024 tall, 1024x512 wide ellipse) and zoom; a fractional
Tilt read back; and ``7_transform_lands``: the disc, ellipses and a 1280x720 ellipse placed with the
cf.assets.transform values of style.json pos boxes on both canvases, each centroid within 2 px of its box
centre.

PASS when the tracks, the mp3, the disc (with the Tilt sign recorded either way), the png trim, the meme and
every transform landing hold; the webm facts are recorded.
"""

import subprocess
import time
from pathlib import Path
from typing import Any

from _common import FPS, OUT_DIR, driver, run, try_call

W, H = 2160, 3840
MEDIA = OUT_DIR / "S11"
DISC = "color=c=red:s=512x512:d={d}:r=30,format=rgba,geq=r='255':g='0':b='0':a='if(lte(hypot(X-255.5,Y-255.5),256),255,0)'"
ELLIPSE = ("color=c=red:s={w}x{h}:d=2:r=30,format=rgba,geq=r='255':g='0':b='0':"
           "a='if(lte(hypot((X-{cx})/{rx},(Y-{cy})/{ry}),1),255,0)'")


def ff(*args: str) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-nostdin", *args], check=True)


def make_media() -> dict[str, Path]:
    MEDIA.mkdir(parents=True, exist_ok=True)
    m = {k: MEDIA / v for k, v in {"mp3": "tone.mp3", "wav": "tone.wav", "disc": "disc.mov", "png": "disc.png",
                                   "webm": "disc.webm", "meme": "meme.mp4", "base": "base.mp4",
                                   "tall": "ellipse-512x1024.mov", "wide": "ellipse-1024x512.mov",
                                   "meme_ellipse": "ellipse-1280x720.mov", "base_land": "base-land.mp4"}.items()}
    ff("-f", "lavfi", "-i", "sine=f=1000:d=0.4", "-c:a", "libmp3lame", str(m["mp3"]))
    ff("-f", "lavfi", "-i", "sine=f=1000:d=1", "-c:a", "pcm_s16le", str(m["wav"]))
    ff("-f", "lavfi", "-i", DISC.format(d=2), "-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le",
       str(m["disc"]))
    ff("-f", "lavfi", "-i", DISC.format(d=1), "-frames:v", "1", str(m["png"]))
    ff("-f", "lavfi", "-i", DISC.format(d=2), "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", str(m["webm"]))
    ff("-f", "lavfi", "-i", "testsrc=s=1280x720:d=2:r=30", "-f", "lavfi", "-i", "sine=f=500:d=2", "-ac", "2",
       "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(m["meme"]))
    for key, (w, h) in (("tall", (512, 1024)), ("wide", (1024, 512)), ("meme_ellipse", (1280, 720))):
        ff("-f", "lavfi", "-i", ELLIPSE.format(w=w, h=h, cx=w / 2 - 0.5, cy=h / 2 - 0.5, rx=w / 2, ry=h / 2),
           "-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le", str(m[key]))
    ff("-f", "lavfi", "-i", f"color=c=0x808080:s={W}x{H}:d=40:r=30", "-c:v", "libx264", "-pix_fmt", "yuv420p",
       str(m["base"]))
    ff("-f", "lavfi", "-i", f"color=c=0x808080:s={H}x{W}:d=40:r=30", "-c:v", "libx264", "-pix_fmt", "yuv420p",
       str(m["base_land"]))
    return m


def still(d, tl, frame: int, path: Path) -> dict:
    from cf.build import timecode

    page = d.call(d.resolve.GetCurrentPage)
    if page not in ("edit", "color"):
        d.call(d.resolve.OpenPage, "edit")
    tc = timecode(frame, FPS)
    path.unlink(missing_ok=True)
    d.call(tl.SetCurrentTimecode, tc)
    ok = False
    for _ in range(3):
        ok = d.call(d.project.ExportCurrentFrameAsStill, str(path), timeout=60)
        if ok and path.exists():
            break
        time.sleep(1.0)
    return {"timecode": tc, "playhead": d.call(tl.GetCurrentTimecode), "returned": ok, "exists": path.exists()}


def red_disc(path: Path) -> dict | None:
    import cv2
    import numpy as np

    img = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if img is None:
        return None
    b, g, r = img[..., 0].astype(int), img[..., 1].astype(int), img[..., 2].astype(int)
    ys, xs = np.nonzero((r > 180) & (g < 90) & (b < 90))
    if not len(xs):
        return {"size": [img.shape[1], img.shape[0]], "red_pixels": 0}
    return {"size": [img.shape[1], img.shape[0]], "red_pixels": int(len(xs)),
            "centroid": [round(float(xs.mean()), 1), round(float(ys.mean()), 1)],
            "diameter_x": int(xs.max() - xs.min() + 1), "diameter_y": int(ys.max() - ys.min() + 1),
            "box": [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]}


def pixel(path: Path, x: int, y: int) -> list[int] | None:
    import cv2

    img = cv2.imread(str(path), cv2.IMREAD_COLOR)
    return None if img is None else [int(v) for v in img[y, x][::-1]]


def fresh_still(d, tl, start: int, frame: int, path: Path) -> dict | None:
    from cf.build import timecode

    d.call(tl.SetCurrentTimecode, timecode(start, FPS))
    time.sleep(1.0)
    still(d, tl, frame, path)
    return red_disc(path)


def shot(d, tl, start: int, clip, at: int, zoom: float, props: dict, path: Path) -> dict | None:
    (it,) = d.append([{"mediaPoolItem": clip, "startFrame": 0, "endFrame": 20, "mediaType": 1, "trackIndex": 2,
                       "recordFrame": start + at}])
    d.set_item_property_verified(it, "ZoomX", zoom)
    for key, val in props.items():
        d.set_item_property_verified(it, key, val)
    return fresh_still(d, tl, start, start + at + 10, path)


def unit_probe(d, name: str, w: int, h: int, clips: dict, runs: list[tuple[str, float]],
               value: float) -> tuple[dict, Any, int]:
    tl = d.create_timeline(name, w, h, FPS)
    start = int(d.call(tl.GetStartFrame))
    base = clips["base"] if w < h else clips["base_land"]
    d.append([{"mediaPoolItem": base, "startFrame": 0, "endFrame": 1200, "mediaType": 1, "trackIndex": 1,
               "recordFrame": start}])
    d.ensure_tracks(tl, "video", 2)
    out = {"canvas": [w, h], "mismatch": (d.call(tl.GetSettings) or {}).get("timelineInputResMismatchBehavior")}
    at = 30
    for src, zoom in runs:
        tag = f"{src}@{zoom}"
        ref = shot(d, tl, start, clips[src], at, zoom, {}, MEDIA / f"{name}-{tag}-ref.png") or {}
        up = shot(d, tl, start, clips[src], at + 30, zoom, {"Tilt": value}, MEDIA / f"{name}-{tag}-tilt.png") or {}
        at += 60
        row = {"ref_box": ref.get("box"), "tilt_box": up.get("box"),
               "ref_centroid": ref.get("centroid"), "tilt_centroid": up.get("centroid")}
        if ref.get("box") and up.get("box"):
            dy = ref["box"][3] - up["box"][3]
            row.update(dy_px=dy, tilt_px_per_unit=round(dy / value, 4))
        if zoom < 1:
            right = shot(d, tl, start, clips[src], at, zoom, {"Pan": value}, MEDIA / f"{name}-{tag}-pan.png") or {}
            at += 30
            row["pan_box"] = right.get("box")
            if ref.get("box") and right.get("box"):
                dx = right["box"][0] - ref["box"][0]
                row.update(dx_px=dx, pan_px_per_unit=round(dx / value, 4))
        out[tag] = row
    return out, tl, start


def transform_lands(d, tl, start: int, canvas: str, clips: dict, sizes: dict, cases: list[tuple[str, str]]) -> dict:
    import json

    from cf import assets as ca
    from cf import canvas as cv

    style = json.loads((ca.REPO_ROOT / "style.json").read_text())
    c = cv.resolve(style, None if canvas == "portrait" else canvas)
    out = {"canvas": [c.width, c.height]}
    at = 600
    for src, pos in cases:
        w, h = sizes[src]
        box = ca.pos_box(style, c, pos)
        tr = ca.transform(w, h, box, c.width, c.height)
        (it,) = d.append([{"mediaPoolItem": clips[src], "startFrame": 0, "endFrame": 20, "mediaType": 1,
                           "trackIndex": 2, "recordFrame": start + at}])
        if not (d.call(it.GetProperties) or {}).get("ZoomGang"):
            d.set_item_property_verified(it, "ZoomGang", True)
        for key in ("ZoomX", "ZoomY", "Pan", "Tilt"):
            d.set_item_property_verified(it, key, tr[key])
        got = fresh_still(d, tl, start, start + at + 10, MEDIA / f"land-{canvas}-{src}-{pos}.png") or {}
        at += 30
        s = min(box.w / w, box.h / h)
        want = [box.x + box.w / 2 - 0.5, box.y + box.h / 2 - 0.5]
        size = [round(w * s, 1), round(h * s, 1)]
        row = {"source": [w, h], "pos": pos, "transform": tr, "expected_centroid": want, "expected_size": size,
               "centroid": got.get("centroid"), "size": [got.get("diameter_x"), got.get("diameter_y")]}
        if got.get("centroid"):
            row["off_px"] = [round(got["centroid"][i] - want[i], 1) for i in (0, 1)]
            row["lands"] = all(abs(x) <= 2 for x in row["off_px"])
            row["size_within_1pct"] = all(abs(got[k] - e) <= 0.01 * e for k, e in zip(("diameter_x", "diameter_y"),
                                                                                       size))
        else:
            row["lands"] = False
        out[f"{src}@{pos}"] = row
    return out


def item_row(d, it) -> dict:
    return {"name": d.call(it.GetName), "start": d.call(it.GetStart), "end": d.call(it.GetEnd),
            "duration": d.call(it.GetDuration)}


def body(rec):
    m = make_media()
    d = driver()
    tl = d.create_timeline("S11", W, H, FPS)
    start = int(d.call(tl.GetStartFrame))
    rec["mismatch"] = (d.call(tl.GetSettings) or {}).get("timelineInputResMismatchBehavior")
    base, mp3, disc, png, meme = d.import_media([m["base"], m["mp3"], m["disc"], m["png"], m["meme"]],
                                                bin_name="S11")
    d.append([{"mediaPoolItem": base, "startFrame": 0, "endFrame": 1200, "mediaType": 1, "trackIndex": 1,
               "recordFrame": start}])

    # 1. tracks.
    rec["tracks"] = {"video": d.ensure_tracks(tl, "video", 4, {4: "assets"}),
                     "audio": d.ensure_tracks(tl, "audio", 3, {2: "music", 3: "sfx"}, sub_type="stereo")}
    ok1 = rec["tracks"] == {"video": 4, "audio": 3}

    # 2. mp3 on A3.
    rec["mp3_clip"] = {k: (d.call(mp3.GetClipProperty) or {}).get(k) for k in ("FPS", "Frames", "Duration")}
    (a,) = d.append([{"mediaPoolItem": mp3, "startFrame": 0, "endFrame": 12, "mediaType": 2, "trackIndex": 3,
                      "recordFrame": start + 15}])
    rec["mp3_item"] = item_row(d, a)
    vols = {}
    for v in (-7.3, 12.0, 20.0, 31.0):
        vols[str(v)] = {"returned": d.call(a.SetProperties, {"AudioVolume": v}),
                        "read": (d.call(a.GetProperties) or {}).get("AudioVolume")}
    rec["mp3_AudioVolume"] = vols
    ok2 = (rec["mp3_item"]["start"], rec["mp3_item"]["end"]) == (start + 15, start + 27) and \
        abs(float(vols["-7.3"]["read"]) + 7.3) < 0.05 and abs(float(vols["12.0"]["read"]) - 12.0) < 0.05

    # 3. the ProRes disc on V4.
    rec["disc_clip"] = {k: (d.call(disc.GetClipProperty) or {}).get(k) for k in ("FPS", "Frames", "Alpha mode",
                                                                                  "Resolution")}
    (v,) = d.append([{"mediaPoolItem": disc, "startFrame": 0, "endFrame": 45, "mediaType": 1, "trackIndex": 4,
                      "recordFrame": start + 30}])
    rec["disc_item"] = item_row(d, v)
    before = d.call(v.GetProperties) or {}
    rec["disc_before"] = {k: before.get(k) for k in ("ZoomX", "ZoomY", "ZoomGang", "Pan", "Tilt")}
    writes = {}
    for key, val in (("ZoomGang", True), ("ZoomX", 0.4444), ("Pan", 0.0), ("Tilt", 120.0)):
        writes[key] = {"returned": d.call(v.SetProperties, {key: val}), "read": (d.call(v.GetProperties) or {}).get(key)}
    rec["disc_writes"] = writes
    after = d.call(v.GetProperties) or {}
    rec["disc_after"] = {k: after.get(k) for k in ("ZoomX", "ZoomY", "ZoomGang", "Pan", "Tilt")}
    f = MEDIA / "disc-still.png"
    rec["disc_still"] = still(d, tl, start + 52, f)
    got = red_disc(f) or {}
    rec["disc_measured"] = got
    expect_d = 512 * min(W / 512, H / 512) * 0.4444
    rec["disc_expected_diameter_if_upscaled"] = round(expect_d, 1)
    if got.get("centroid"):
        cy = got["centroid"][1]
        rec["tilt_up_positive"] = abs(cy - (H / 2 - 120)) < abs(cy - (H / 2 + 120))
        rec["small_item_upscaled_by_scaleToFit"] = abs(got["diameter_x"] - expect_d) <= 0.02 * expect_d
        rec["base_scale_measured"] = round(got["diameter_x"] / 512 / 0.4444, 4)
    ok3 = (rec["disc_item"]["start"], rec["disc_item"]["end"]) == (start + 30, start + 75) and \
        abs(float(after.get("ZoomX") or 0) - 0.4444) < 1e-3 and abs(float(after.get("Tilt") or 0) - 120) < 0.5 \
        and "tilt_up_positive" in rec

    # 4. the png still.
    rec["png_clip"] = {k: (d.call(png.GetClipProperty) or {}).get(k) for k in ("Frames", "Duration", "FPS",
                                                                                "Alpha mode")}
    offsets = ("GetStart", "GetEnd", "GetDuration", "GetLeftOffset", "GetRightOffset")
    (p45,) = d.append([{"mediaPoolItem": png, "startFrame": 0, "endFrame": 45, "mediaType": 1, "trackIndex": 4,
                        "recordFrame": start + 100}])
    rec["png_offsets"] = {"appended_45": {k: d.call(getattr(p45, k)) for k in offsets}}
    trim = try_call(d.trim_item_end_verified, p45, start + 145)
    rec["png_offsets"]["trim_item_end_verified"] = {"ok": trim["ok"], "end": trim.get("value"),
                                                    "error": trim.get("error")}
    rec["png_offsets"]["trimmed"] = {k: d.call(getattr(p45, k)) for k in offsets}
    (p200,) = d.append([{"mediaPoolItem": png, "startFrame": 0, "endFrame": 200, "mediaType": 1, "trackIndex": 4,
                         "recordFrame": start + 500}])
    rec["png_offsets"]["appended_200"] = {k: d.call(getattr(p200, k)) for k in offsets}
    rec["png_trim_render"] = {
        "last": (fresh_still(d, tl, start, start + 144, MEDIA / "png-last.png") or {}).get("red_pixels", 0),
        "after": (fresh_still(d, tl, start, start + 145, MEDIA / "png-after.png") or {}).get("red_pixels", 0)}
    trimmed = rec["png_offsets"]["trimmed"]
    ok4 = trim["ok"] and (trimmed["GetStart"], trimmed["GetEnd"], trimmed["GetDuration"]) == (start + 100, start + 145, 45) and \
        rec["png_trim_render"]["last"] > 0 and rec["png_trim_render"]["after"] == 0

    # 5. the VP9 webm.
    imp = try_call(d.import_media, [m["webm"]], "S11")
    rec["webm_import"] = {"ok": imp["ok"], "error": imp.get("error")}
    if imp["ok"]:
        webm = imp["value"][0]
        rec["webm_clip"] = {k: (d.call(webm.GetClipProperty) or {}).get(k) for k in ("FPS", "Frames", "Alpha mode",
                                                                                      "Video Codec", "Resolution")}
        app = try_call(d.append, [{"mediaPoolItem": webm, "startFrame": 0, "endFrame": 30, "mediaType": 1,
                                   "trackIndex": 4, "recordFrame": start + 360}])
        rec["webm_item"] = item_row(d, app["value"][0]) if app["ok"] else app
        if app["ok"]:
            f = MEDIA / "webm-still.png"
            rec["webm_still"] = still(d, tl, start + 370, f)
            rec["webm_corner_rgb"] = pixel(f, 20, (H - W) // 2 + 20)
            rec["webm_disc_measured"] = red_disc(f)
            corner = rec["webm_corner_rgb"] or [0, 0, 0]
            rec["webm_alpha_kept"] = all(abs(c - 128) < 24 for c in corner)

    # 6. the mp4 meme: picture and sound in two appends.
    n_audio_before = int(d.call(tl.GetTrackCount, "audio"))
    (mv,) = d.append([{"mediaPoolItem": meme, "startFrame": 0, "endFrame": 60, "mediaType": 1, "trackIndex": 4,
                       "recordFrame": start + 420}])
    ma = d.append([{"mediaPoolItem": meme, "startFrame": 0, "endFrame": 60, "mediaType": 2, "trackIndex": 3,
                    "recordFrame": start + 420}])
    rec["meme_video"] = item_row(d, mv)
    rec["meme_audio"] = [item_row(d, x) for x in ma]
    rec["meme_clip"] = {k: (d.call(meme.GetClipProperty) or {}).get(k) for k in ("FPS", "Frames", "Audio Ch",
                                                                                  "Audio Codec")}
    rec["audio_tracks"] = {"before": n_audio_before, "after": int(d.call(tl.GetTrackCount, "audio"))}
    ok6 = (rec["meme_video"]["start"], rec["meme_video"]["end"]) == (start + 420, start + 480) and \
        bool(ma) and (rec["meme_audio"][0]["start"], rec["meme_audio"][0]["end"]) == (start + 420, start + 480)
    ps = d.call(d.project.GetSetting) or {}
    rec["project_still_keys"] = sorted(k for k in ps if "still" in k.lower() or "duration" in k.lower())

    keys = ("disc", "tall", "wide", "meme_ellipse", "base_land")
    clips = dict(zip(keys, d.import_media([m[k] for k in keys], bin_name="S11")), base=base)
    sizes = {"disc": (512, 512), "tall": (512, 1024), "wide": (1024, 512), "meme_ellipse": (1280, 720)}
    runs = [(src, z) for src in ("disc", "tall", "wide") for z in (0.4444, 1.0)]
    rec["units_portrait"], ptl, pstart = unit_probe(d, "S11-tilt", W, H, clips, runs, 480.0)
    lands = {"portrait": transform_lands(d, ptl, pstart, "portrait", clips, sizes,
                                         [("disc", "center"), ("tall", "bottom-left"), ("tall", "top-right"),
                                          ("wide", "top"), ("meme_ellipse", "center")])}
    rec["units_landscape"], ltl, lstart = unit_probe(d, "S11-land", H, W, clips,
                                                     [("disc", 0.4444), ("disc", 1.0), ("wide", 0.4444),
                                                      ("tall", 0.4444)], 480.0)
    lands["landscape"] = transform_lands(d, ltl, lstart, "landscape", clips, sizes,
                                         [("disc", "bottom-left"), ("tall", "top-right"), ("wide", "top")])
    rec["transform_lands"] = lands
    ok7 = all(row["lands"] for side in lands.values() for k, row in side.items() if k != "canvas")
    (frac,) = d.append([{"mediaPoolItem": disc, "startFrame": 0, "endFrame": 10, "mediaType": 1, "trackIndex": 2,
                         "recordFrame": int(d.call(d.call(d.project.GetCurrentTimeline).GetStartFrame)) + 1100}])
    rec["tilt_fractional_readback"] = {"returned": d.call(frac.SetProperties, {"Tilt": 213.3}),
                                       "read": (d.call(frac.GetProperties) or {}).get("Tilt")}
    d.save()
    rec["holds"] = {"1_tracks": ok1, "2_mp3": ok2, "3_disc": ok3, "4_png_trim": ok4, "6_meme": ok6,
                    "7_transform_lands": ok7}
    return "PASS" if ok1 and ok2 and ok3 and ok4 and ok6 and ok7 else "FAIL"


run("S11_library_assets", body)
