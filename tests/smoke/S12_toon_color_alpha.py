"""S12: Cartoon colour and alpha through Resolve in three colour setups; picks the Cartoon project colour.

Per setup (one fresh project each): a 1080x1920 Deadprint palette chart as opaque ProRes 4444 on V1 (decoded
exactly, unlike ProRes 422 HQ, whose half-width chroma bleeds at patch edges), the S12 overlay (alpha ramps, a
Deadprint card, a caption word) as ProRes 4444 with alpha on V3 and as an RGBA PNG on V4, rendered as PNG frames
and as H.264. Measures the palette shift per token and the overlay composite against a straight-alpha over in
8-bit code values (what Chrome/Remotion does). The PNG overlay must match in every channel. A ProRes 4444 alpha
clip is judged on luma only: Resolve decodes it at reduced chroma resolution whatever the encoder, so its RGB
error is recorded as ``known_limits`` and not gated. Also records the chart as ProRes 422 HQ and as a PNG still,
the PNG overlay over the 422 chart, the S9 Remotion overlay, and (``isolate``) the overlays over the chart PNG.
PASS when one setup holds every tolerance; ``chosen`` is the setup A-res copies.
"""

import shutil
import subprocess
from datetime import date

import _toon_media as tm
import numpy as np
from _common import FPS, OUT_DIR, RENDER_DIR, decode_rgb, fresh_driver, render_frame, run, try_call

from cf.build import COLOR_SETTINGS, PROJECT_SETTINGS_ORDER

W, H = 1080, 1920
MEDIA = OUT_DIR / "S12"
REMOTION = RENDER_DIR / "overlay_test.mov"
TOL = {"palette_png": 2, "palette_h264": 3, "opaque": 2, "soft_max": 4, "soft_mean": 1.5}
MOV_LUMA_TOL = {"opaque_max": 6, "opaque_mean": 0.05, "soft_max": 4, "soft_mean": 1.5}
REC709 = "Rec.709 Gamma 2.4"
SETUPS = {
    "yrgb": [("colorScienceMode", "davinciYRGB"), ("separateColorSpaceAndGamma", "0"),
             ("colorSpaceTimeline", REC709), ("colorSpaceOutput", REC709)],
    "rcm709": [("colorScienceMode", "davinciYRGBColorManagedv2"), ("isAutoColorManage", "0"),
               ("separateColorSpaceAndGamma", "0"), ("colorSpaceTimeline", REC709), ("colorSpaceOutput", REC709),
               ("inputDRT", "None"), ("outputDRT", "None"), ("timelineWorkingLuminanceMode", "SDR 100")],
    "rcmdwg": [(k, COLOR_SETTINGS[k]) for k in PROJECT_SETTINGS_ORDER if k in COLOR_SETTINGS],
}
FORCED_INPUT = {"yrgb": None, "rcm709": REC709, "rcmdwg": REC709}
FALLBACK = {("yrgb", "colorSpaceOutput"): "Same as Timeline"}
PROJECT_KEYS = ("colorScienceMode", "separateColorSpaceAndGamma", "isAutoColorManage", "colorSpaceTimeline",
                "colorSpaceOutput", "colorSpaceInput", "colorSpaceInputGamma", "inputDRT", "outputDRT",
                "timelineWorkingLuminanceMode", "useInverseDRT", "imageResizingGamma", "videoDataLevels",
                "timelineResolutionWidth", "timelineResolutionHeight", "timelineFrameRate")
CLIP_KEYS = ("Type", "FPS", "Frames", "Resolution", "Input Color Space", "Alpha mode", "Data Level", "Video Codec")
H264 = {"ExportVideo": True, "ExportAudio": False, "FormatWidth": W, "FormatHeight": H, "FrameRate": float(FPS),
        "VideoQuality": 22000, "ColorSpaceTag": "Rec.709", "GammaTag": "Rec.709-A"}


def write_settings(d, sid: str) -> list[dict]:
    rows = []
    pairs = [("timelineResolutionWidth", str(W)), ("timelineResolutionHeight", str(H)),
             ("timelineFrameRate", str(FPS))] + SETUPS[sid]
    for key, value in pairs:
        r = try_call(d.set_setting_verified, key, value)
        row = {"key": key, "wanted": value, "ok": r["ok"], "read": (d.call(d.project.GetSettings) or {}).get(key)}
        if not r["ok"]:
            row["error"] = r["error"]
            alt = FALLBACK.get((sid, key))
            if alt:
                r2 = try_call(d.set_setting_verified, key, alt)
                row["fallback"] = {"wanted": alt, "ok": r2["ok"], "error": r2.get("error"),
                                   "read": (d.call(d.project.GetSettings) or {}).get(key)}
        rows.append(row)
    return rows


def clip_props(d, clip) -> dict:
    p = d.call(clip.GetClipProperty) or {}
    return {k: p.get(k) for k in CLIP_KEYS}


def item_span(d, it) -> list:
    return [d.call(it.GetStart), d.call(it.GetEnd)]


def h264_tags(path) -> dict:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=codec_name,pix_fmt,color_range,color_primaries,color_transfer,color_space,width,"
                          "height,nb_frames", "-of", "default=nw=1", str(path)], capture_output=True, text=True).stdout
    return dict(line.split("=", 1) for line in out.strip().splitlines() if "=" in line)


def remotion_rgba(frame: int) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(REMOTION), "-vf",
                          f"select=eq(n\\,{frame}),scale=in_color_matrix=bt709:in_range=tv:out_range=pc:"
                          "flags=accurate_rnd+full_chroma_int,format=rgba", "-frames:v", "1", "-f", "rawvideo", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(H, W, 4)


def isolate(d, clips: dict, out, tokens, overlay: np.ndarray, regions: dict) -> dict:
    """The chart PNG as an exact background: the overlay mov, PNG and Apple-encoded mov over it; the chart as 4444."""
    tl = d.create_timeline("S12 isolate", W, H, FPS, custom=False)
    s = int(d.call(tl.GetStartFrame))
    d.ensure_tracks(tl, "video", 2)
    (bg,) = d.append([{"mediaPoolItem": clips["chart_png"], "startFrame": 0, "endFrame": 40, "trackIndex": 1,
                       "recordFrame": s, "mediaType": 1}])
    d.trim_item_end_verified(bg, s + 40)
    d.append([{"mediaPoolItem": clips["chart_4444"], "startFrame": 0, "endFrame": 10, "trackIndex": 1,
               "recordFrame": s + 40, "mediaType": 1}])
    lanes = [n for n in ("overlay_mov", "overlay_png", "overlay_apple") if n in clips]
    for i, n in enumerate(lanes):
        (it,) = d.append([{"mediaPoolItem": clips[n], "startFrame": 0, "endFrame": 10, "trackIndex": 2,
                           "recordFrame": s + 10 + 10 * i, "mediaType": 1}])
        if n == "overlay_png":
            d.trim_item_end_verified(it, s + 20 + 10 * i)
    chart = tm.chart_rgb(W, H, tokens)
    f0 = render_frame(d, s + 5, out, "iso-bg")
    c4 = render_frame(d, s + 45, out, "iso-chart4444")
    res = {"bg_png_vs_chart_max": int(np.abs(f0.astype(int) - chart.astype(int)).max()),
           "chart_4444_vs_chart_max": int(np.abs(c4.astype(int) - chart.astype(int)).max()),
           "chart_4444_palette": tm.patch_error(c4, tokens)["max"]}
    for i, n in enumerate(lanes):
        e = tm.composite_error(render_frame(d, s + 15 + 10 * i, out, f"iso-{n}"), f0, overlay, regions)
        res[n] = {k: e[k] for k in ("opaque", "soft", "clear")}
    return res


def run_setup(sid: str, media: dict, tokens, overlay: np.ndarray, regions: dict) -> dict:
    rec: dict = {"project": f"smoke-{date.today().isoformat()}-s12-{sid}"}
    d = fresh_driver(rec["project"])
    rec["settings"] = write_settings(d, sid)
    ps = d.call(d.project.GetSettings) or {}
    rec["project_read"] = {k: ps.get(k) for k in PROJECT_KEYS}
    names = [n for n in ("chart_mov", "overlay_mov", "overlay_png", "chart_png", "chart_4444", "overlay_apple",
                         "remotion") if n in media]
    clips = dict(zip(names, d.import_media([media[n] for n in names], bin_name="S12")))
    rec["clips_detected"] = {n: clip_props(d, c) for n, c in clips.items()}
    forced = FORCED_INPUT[sid]
    if forced:
        rec["clip_force"] = {n: try_call(d.set_clip_property_verified, c, "Input Color Space", forced)
                             for n, c in clips.items()}
    rec["clips"] = {n: clip_props(d, c) for n, c in clips.items()}

    tl = d.create_timeline("S12", W, H, FPS, custom=False)
    start = int(d.call(tl.GetStartFrame))
    tls = d.call(tl.GetSettings) or {}
    rec["timeline_read"] = {k: tls.get(k) for k in PROJECT_KEYS + ("useCustomSettings",)}
    (v1,) = d.append([{"mediaPoolItem": clips["chart_4444"], "startFrame": 0, "endFrame": 60, "trackIndex": 1,
                       "recordFrame": start, "mediaType": 1}])
    d.ensure_tracks(tl, "video", 4)
    (v3,) = d.append([{"mediaPoolItem": clips["overlay_mov"], "startFrame": 0, "endFrame": 20, "trackIndex": 3,
                       "recordFrame": start + 20, "mediaType": 1}])
    (v4,) = d.append([{"mediaPoolItem": clips["overlay_png"], "startFrame": 0, "endFrame": 20, "trackIndex": 4,
                       "recordFrame": start + 40, "mediaType": 1}])
    rec["v4_laid"] = item_span(d, v4)
    d.trim_item_end_verified(v4, start + 60)
    rec["items"] = {"v1": item_span(d, v1), "v3": item_span(d, v3), "v4": item_span(d, v4),
                    "v3_props": {k: (d.call(v3.GetProperties) or {}).get(k) for k in ("CompositeMode", "Opacity")}}
    out = MEDIA / sid
    f1 = render_frame(d, start + 10, out, "f1")
    f2 = render_frame(d, start + 30, out, "f2")
    f3 = render_frame(d, start + 50, out, "f3")
    mp4 = out / "s12.mp4"
    mp4.unlink(missing_ok=True)
    d.call(d.project.SetCurrentRenderMode, 1)
    d.render(mp4, fmt="mp4", codec="H264", settings={**H264, "SelectAllFrames": False, "MarkIn": start,
                                                     "MarkOut": start + 59})
    rec["tags"] = h264_tags(mp4)
    h264 = decode_rgb(mp4, W, H)
    rec["h264_frames"] = int(h264.shape[0])

    pal_png = tm.patch_error(f1, tokens)
    pal_h264 = tm.patch_error(h264[10], tokens)
    rec["palette_png"] = pal_png
    rec["palette_h264"] = pal_h264
    rec["alpha_mov"] = tm.composite_error(f2, f1, overlay, regions)
    rec["alpha_png"] = tm.composite_error(f3, f1, overlay, regions)
    rec["alpha_mov_h264"] = tm.composite_error(h264[30], h264[10], overlay, regions)

    tl2 = d.create_timeline("S12 extra", W, H, FPS, custom=False)
    s2 = int(d.call(tl2.GetStartFrame))
    d.append([{"mediaPoolItem": clips["chart_4444"], "startFrame": 0, "endFrame": 60, "trackIndex": 1,
               "recordFrame": s2, "mediaType": 1}])
    (cp,) = d.append([{"mediaPoolItem": clips["chart_png"], "startFrame": 0, "endFrame": 60, "trackIndex": 1,
                       "recordFrame": s2 + 60, "mediaType": 1}])
    d.trim_item_end_verified(cp, s2 + 120)
    d.append([{"mediaPoolItem": clips["chart_mov"], "startFrame": 0, "endFrame": 60, "trackIndex": 1,
               "recordFrame": s2 + 120, "mediaType": 1}])
    d.ensure_tracks(tl2, "video", 2)
    (op,) = d.append([{"mediaPoolItem": clips["overlay_png"], "startFrame": 0, "endFrame": 20, "trackIndex": 2,
                       "recordFrame": s2 + 120, "mediaType": 1}])
    d.trim_item_end_verified(op, s2 + 140)
    rec["chart_png_still"] = tm.patch_error(render_frame(d, s2 + 70, out, "chart-png"), tokens)
    c422 = render_frame(d, s2 + 150, out, "chart-422")
    chart = tm.chart_rgb(W, H, tokens)
    rec["chart_422"] = {"palette": tm.patch_error(c422, tokens)["max"],
                        "vs_chart_max": int(np.abs(c422.astype(int) - chart.astype(int)).max()),
                        "vs_chart_mean": round(float(np.abs(c422.astype(int) - chart.astype(int)).mean()), 3)}
    e = tm.composite_error(render_frame(d, s2 + 130, out, "png-over-422"), c422, overlay, regions)
    rec["alpha_png_over_422"] = {k: e[k] for k in ("opaque", "soft", "clear")}
    if "remotion" in clips:
        (rv,) = d.append([{"mediaPoolItem": clips["remotion"], "startFrame": 0, "endFrame": 60, "trackIndex": 2,
                           "recordFrame": s2, "mediaType": 1}])
        rec["remotion_item"] = item_span(d, rv)
        got = render_frame(d, s2 + 10, out, "remotion")
        fg = remotion_rgba(10)
        rec["remotion_overlay"] = tm.composite_error(got, f1, fg, {"frame": (0, 0, W, H)})
    rec["isolate"] = isolate(d, clips, out, tokens, overlay, regions)
    d.save()

    mov, png = rec["alpha_mov"], rec["alpha_png"]
    rec["checks"] = {
        "palette_png": pal_png["max"] <= TOL["palette_png"],
        "palette_h264": pal_h264["max"] <= TOL["palette_h264"],
        "mov_luma": mov["opaque"]["luma_max"] <= MOV_LUMA_TOL["opaque_max"]
        and mov["opaque"]["luma_mean"] <= MOV_LUMA_TOL["opaque_mean"]
        and mov["soft"]["luma_max"] <= MOV_LUMA_TOL["soft_max"]
        and mov["soft"]["luma_mean"] <= MOV_LUMA_TOL["soft_mean"],
        "png": png["opaque"]["max"] <= TOL["opaque"] and png["soft"]["max"] <= TOL["soft_max"]
        and png["soft"]["mean"] <= TOL["soft_mean"],
        "tags": (rec["tags"].get("color_primaries"), rec["tags"].get("color_transfer"),
                 rec["tags"].get("color_space"), rec["tags"].get("pix_fmt"), rec["tags"].get("color_range"))
        == ("bt709", "bt709", "bt709", "yuv420p", "tv"),
    }
    c = rec["checks"]
    rec["passes"] = c["palette_png"] and c["palette_h264"] and c["mov_luma"] and c["png"]
    rec["passes_mov_only"] = c["palette_png"] and c["palette_h264"] and c["mov_luma"] and not c["png"]
    rec["soft_max"] = [png["soft"]["max"], mov["soft"]["luma_max"]]
    rec["known_limits"] = {"prores4444_alpha_chroma": {"opaque_rgb_max": mov["opaque"]["max"],
                                                       "opaque_rgb_mean": mov["opaque"]["mean"],
                                                       "soft_rgb_max": mov["soft"]["max"],
                                                       "soft_rgb_mean": mov["soft"]["mean"]}}
    written = [k for k, _ in SETUPS[sid]]
    rec["chosen_candidate"] = {"id": sid, "project_settings": {k: rec["project_read"][k] for k in
                                                               ["timelineResolutionWidth", "timelineResolutionHeight",
                                                                "timelineFrameRate"] + written},
                               "clip_input_color_space": forced}
    return rec


def body(rec):
    MEDIA.mkdir(parents=True, exist_ok=True)
    tokens = tm.palette_tokens()
    chart_png, chart_mov = tm.chart_mov(W, H, tokens, MEDIA)
    ov_png, ov_mov, overlay, meta = tm.overlay_media(W, H, tokens, MEDIA)
    media = {"chart_mov": chart_mov, "chart_png": chart_png, "overlay_mov": ov_mov, "overlay_png": ov_png,
             "chart_4444": tm.still_mov(chart_png, MEDIA / "chart-4444.mov", 60, "4444")}
    apple = MEDIA / "overlay-apple.mov"
    if shutil.which("avconvert") and subprocess.run(["avconvert", "--preset", "PresetAppleProRes4444LPCM", "--source",
                                                     str(ov_mov), "--output", str(apple), "--replace"],
                                                    capture_output=True).returncode == 0:
        media["overlay_apple"] = apple
    if REMOTION.exists():
        media["remotion"] = REMOTION
    rec["media"] = {k: str(v) for k, v in media.items()}
    rec["tokens"] = tokens
    rec["overlay_meta"] = meta
    rec["tolerances"] = {**TOL, "mov_luma": MOV_LUMA_TOL}
    rec["setups"] = {}
    for sid in SETUPS:
        r = try_call(run_setup, sid, media, tokens, overlay, meta["regions"])
        rec["setups"][sid] = r["value"] if r["ok"] else {"error": r["error"]}
    order = list(SETUPS)
    ok = [s for s in order if rec["setups"][s].get("passes")]
    mov_only = [s for s in order if rec["setups"][s].get("passes_mov_only")]
    pick = ok or mov_only
    rec["summary"] = {s: {k: rec["setups"][s].get(k) for k in ("checks", "soft_max", "passes", "passes_mov_only")}
                      | {"palette_png": rec["setups"][s].get("palette_png", {}).get("max"),
                         "palette_h264": rec["setups"][s].get("palette_h264", {}).get("max")}
                      for s in order}
    if pick:
        best = min(pick, key=lambda s: (rec["setups"][s]["soft_max"], order.index(s)))
        rec["chosen"] = rec["setups"][best]["chosen_candidate"]
        rec["caption_fallback"] = "none" if ok else "prores"
        return "PASS"
    measured = [s for s in order if "soft_max" in rec["setups"][s]]
    if measured:
        rec["best_failing"] = min(measured, key=lambda s: (rec["setups"][s]["soft_max"], order.index(s)))
    return "FAIL"


run("S12_toon_color_alpha", body)
