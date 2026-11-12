"""S14: an .srt as a subtitle track on 21.2 (placement, text read-back, render on and off).

The srt is imported and appended first with only ``mediaPoolItem`` (frame arguments crashed 21.1.1), then a
150-frame chart on V1. Three PNG renders mid cue 1: ExportSubtitle off; subtitle track disabled on the Edit page
and ExportSubtitle off; track on with ExportSubtitle and BurnIn. Records whether a SeparateFile render writes an
.srt next to the mp4. PASS when every cue lands within 1 frame, the text reads back, (a) equals (b) and (c)
differs; otherwise cf.toon ships the .srt as a sidecar only.
"""

import re
from datetime import date

import _toon_media as tm
import numpy as np
from _common import FPS, OUT_DIR, fresh_driver, render_frame, run, try_call

MEDIA = OUT_DIR / "S14"
CUES = [(0.5, 1.5, "ONE TWO"), (2.0, 3.0, "Привет мир"), (3.5, 4.0, "line a\nline b")]


def norm(s: str | None) -> str:
    return re.sub(r"\s*(\r?\n|\u2028)\s*", "\n", (s or "").strip())


def diff(x: np.ndarray, y: np.ndarray) -> int:
    return int(np.abs(x.astype(int) - y.astype(int)).max())


def sub_items(d, tl) -> list[dict]:
    out = []
    for i in range(1, int(d.call(tl.GetTrackCount, "subtitle") or 0) + 1):
        for it in d.call(tl.GetItemListInTrack, "subtitle", i) or []:
            out.append({"track": i, "start": d.call(it.GetStart), "end": d.call(it.GetEnd), "name": d.call(it.GetName)})
    return out


def body(rec):
    MEDIA.mkdir(parents=True, exist_ok=True)
    tokens = tm.palette_tokens()
    srt = tm.write_srt(MEDIA / "S14.srt", CUES)
    _, chart = tm.chart_mov(1080, 1920, tokens, MEDIA, 150)
    d = fresh_driver(f"smoke-{date.today().isoformat()}-s14")
    rec["project_settings"] = tm.setup_project(d, OUT_DIR)
    mp = d.media_pool()
    imported = d.call(mp.ImportMedia, [str(srt)], timeout=60)
    rec["import_returned"] = len(imported) if imported else imported
    if not imported:
        rec["fallback"] = {"subtitles": "sidecar"}
        return "FAIL"
    sub = imported[0]
    rec["srt_clip"] = {k: (d.call(sub.GetClipProperty) or {}).get(k) for k in ("Type", "Frames", "Duration", "FPS",
                                                                                 "Start TC", "File Name")}
    tl = d.create_timeline("S14", 1080, 1920, FPS, custom=False)
    start = int(d.call(tl.GetStartFrame))
    app = try_call(d.call, mp.AppendToTimeline, [{"mediaPoolItem": sub}])
    rec["append"] = {"ok": app["ok"], "error": app.get("error"),
                     "n": len(app["value"]) if app["ok"] and app["value"] else app.get("value")}
    rec["subtitle_tracks"] = d.call(tl.GetTrackCount, "subtitle")
    rec["items_first"] = sub_items(d, tl)
    (v,) = d.append([{"mediaPoolItem": d.import_media([chart], bin_name="S14")[0], "startFrame": 0, "endFrame": 150,
                      "trackIndex": 1, "recordFrame": start, "mediaType": 1}])
    rec["v1"] = [d.call(v.GetStart), d.call(v.GetEnd)]
    rec["items_after_v1"] = sub_items(d, tl)

    expected = [[start + round(a * FPS), start + round(b * FPS), text] for a, b, text in CUES]
    rec["expected"] = expected
    got = rec["items_after_v1"]
    placement = [abs(g["start"] - e[0]) <= 1 and abs(g["end"] - e[1]) <= 1 for g, e in zip(got, expected)]
    text_exact = [g["name"] == e[2] for g, e in zip(got, expected)]
    text_norm = [norm(g["name"]) == e[2] for g, e in zip(got, expected)]
    rec["placement"] = placement
    rec["text_exact"] = text_exact
    rec["text_normalized"] = text_norm
    rec["two_line_form"] = repr(got[2]["name"]) if len(got) > 2 else None

    mid = start + round((CUES[0][0] + CUES[0][1]) / 2 * FPS)
    rec["frame"] = mid
    fa = render_frame(d, mid, MEDIA, "a-off", {"ExportSubtitle": False})
    d.call(d.resolve.OpenPage, "edit")
    rec["disable"] = {"returned": d.call(tl.SetTrackEnable, "subtitle", 1, False),
                      "enabled_after": d.call(tl.GetIsTrackEnabled, "subtitle", 1)}
    fb = render_frame(d, mid, MEDIA, "b-disabled", {"ExportSubtitle": False})
    d.call(d.resolve.OpenPage, "edit")
    rec["enable"] = {"returned": d.call(tl.SetTrackEnable, "subtitle", 1, True),
                     "enabled_after": d.call(tl.GetIsTrackEnabled, "subtitle", 1)}
    fc = render_frame(d, mid, MEDIA, "c-burnin", {"ExportSubtitle": True, "SubtitleFormat": "BurnIn"})
    rec["a_vs_b_max"] = diff(fa, fb)
    rec["a_vs_c_max"] = diff(fa, fc)
    rec["c_changed_px"] = int((np.abs(fa.astype(int) - fc.astype(int)).max(axis=2) > 16).sum())

    sep = MEDIA / "separate"
    sep.mkdir(exist_ok=True)
    for f in sep.glob("*"):
        f.unlink()
    r = try_call(d.render, sep / "s14.mp4", None, "mp4", "H264",
                 {"SelectAllFrames": False, "MarkIn": start, "MarkOut": start + 149, "ExportVideo": True,
                  "ExportAudio": False, "FormatWidth": 1080, "FormatHeight": 1920, "ExportSubtitle": True,
                  "SubtitleFormat": "SeparateFile"})
    files = sorted(p.name for p in sep.glob("*"))
    srts = sorted(sep.glob("*.srt"))
    ttml = sorted(sep.glob("*.ttml"))
    rec["separate_file"] = {"render_ok": r["ok"], "error": r.get("error"), "files": files,
                            "srt_cues": len(re.findall(r"-->", srts[0].read_text(encoding="utf-8"))) if srts else 0,
                            "ttml_cues": len(re.findall(r"<p[ >]", ttml[0].read_text(encoding="utf-8"))) if ttml else 0,
                            "text": (srts or ttml)[0].read_text(encoding="utf-8") if srts or ttml else None}
    d.save()
    ok = rec["subtitle_tracks"] == 1 and len(got) == 3 and all(placement) and all(text_norm) and \
        rec["a_vs_b_max"] == 0 and rec["c_changed_px"] > 0
    rec["subtitles"] = "track" if ok else "sidecar"
    return "PASS" if ok else "FAIL"


run("S14_subtitles", body)
