"""S13: versioned Cartoon timelines, two aspects in one project, named and locked tracks.

One project (the S12 ``chosen`` colour settings, or the S12 ``yrgb`` read-back when S12 failed) at 1080x1920.
Raw ``MediaPool.CreateEmptyTimeline`` in a ``timelines`` bin: ``S13 9x16 b001`` (project settings), ``S13 16x9 b001``
(custom 1920x1080), each with V1-V4 / A1-A3 named, a chart of its aspect on V1 and a 1 s 48 kHz WAV on A1;
then ``S13 9x16 b002`` and a check that b001 is unchanged. Track lock on b002, one render per timeline at its own
size, switching timelines. PASS when both aspects render at their size with the right picture, b001 survives
b002, and names and locks read back.
"""

import json
import subprocess
from datetime import date

import _toon_media as tm
from _common import FPS, OUT_DIR, decode_rgb, fresh_driver, run, try_call

MEDIA = OUT_DIR / "S13"
VIDEO_NAMES = {1: "PICTURE", 2: "TRANSITIONS", 3: "CARDS", 4: "CAPTIONS"}
AUDIO_NAMES = {1: "VO", 2: "SFX", 3: "MUSIC"}
CHECK_TOKENS = ("paper", "ink", "key")
SETTING_KEYS = ("timelineResolutionWidth", "timelineResolutionHeight", "timelineFrameRate", "useCustomSettings",
                "colorScienceMode", "colorSpaceTimeline", "colorSpaceOutput", "separateColorSpaceAndGamma",
                "timelineWorkingLuminanceMode", "inputDRT", "outputDRT")


def snapshot(d, tl) -> dict:
    out = {"name": d.call(tl.GetName), "tracks": {}}
    for kind in ("video", "audio"):
        for i in range(1, int(d.call(tl.GetTrackCount, kind)) + 1):
            items = d.call(tl.GetItemListInTrack, kind, i) or []
            out["tracks"][f"{kind}{i}"] = {"name": d.call(tl.GetTrackName, kind, i),
                                           "items": [[d.call(it.GetName), d.call(it.GetStart), d.call(it.GetEnd)]
                                                     for it in items]}
    st = d.call(tl.GetSettings) or {}
    out["settings"] = {k: st.get(k) for k in SETTING_KEYS}
    return out


def fill(d, tl, chart, wav) -> dict:
    d.call(d.project.SetCurrentTimeline, tl)
    start = int(d.call(tl.GetStartFrame))
    tracks = {"video": d.ensure_tracks(tl, "video", 4, VIDEO_NAMES),
              "audio": d.ensure_tracks(tl, "audio", 3, AUDIO_NAMES, sub_type="stereo")}
    (v,) = d.append([{"mediaPoolItem": chart, "startFrame": 0, "endFrame": 60, "trackIndex": 1, "recordFrame": start,
                      "mediaType": 1}])
    (a,) = d.append([{"mediaPoolItem": wav, "startFrame": 0, "endFrame": 30, "trackIndex": 1,
                      "recordFrame": start + 10, "mediaType": 2}])
    names = {f"video{i}": d.call(tl.GetTrackName, "video", i) for i in VIDEO_NAMES} | {
        f"audio{i}": d.call(tl.GetTrackName, "audio", i) for i in AUDIO_NAMES}
    return {"start": start, "tracks": tracks, "names": names, "v1": [d.call(v.GetStart), d.call(v.GetEnd)],
            "a1": [d.call(a.GetStart), d.call(a.GetEnd)]}


def render(d, tl, w: int, h: int, tokens, tag: str) -> dict:
    d.call(d.project.SetCurrentTimeline, tl)
    start = int(d.call(tl.GetStartFrame))
    mp4 = MEDIA / f"{tag}.mp4"
    mp4.unlink(missing_ok=True)
    d.call(d.project.SetCurrentRenderMode, 1)
    d.render(mp4, fmt="mp4", codec="H264",
             settings={"SelectAllFrames": False, "MarkIn": start, "MarkOut": start + 59, "ExportVideo": True,
                       "ExportAudio": True, "FormatWidth": w, "FormatHeight": h, "FrameRate": float(FPS),
                       "VideoQuality": 22000, "ColorSpaceTag": "Rec.709", "GammaTag": "Rec.709-A"})
    probe = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                       "stream=width,height", "-of", "json", str(mp4)],
                                      capture_output=True, text=True).stdout)["streams"][0]
    pw, ph = int(probe["width"]), int(probe["height"])
    out = {"file": str(mp4), "ffprobe": [pw, ph]}
    if (pw, ph) == (w, h):
        err = tm.patch_error(decode_rgb(mp4, w, h)[10], tokens)
        out["tokens"] = {k: err["per_token"][k] for k in CHECK_TOKENS}
        out["picture_ok"] = all(max(abs(v) for v in out["tokens"][k]) <= 3 for k in CHECK_TOKENS)
    else:
        out["picture_ok"] = False
    return out


def body(rec):
    MEDIA.mkdir(parents=True, exist_ok=True)
    tokens = tm.palette_tokens()
    _, chart_v = tm.chart_mov(1080, 1920, tokens, MEDIA)
    _, chart_h = tm.chart_mov(1920, 1080, tokens, MEDIA)
    wav = tm.wav(MEDIA / "tone-48k.wav")
    d = fresh_driver(f"smoke-{date.today().isoformat()}-s13")
    rec["project_settings"] = tm.setup_project(d, OUT_DIR)
    cv, ch, w = d.import_media([chart_v, chart_h, wav], bin_name="media")
    rec["wav_clip"] = {k: (d.call(w.GetClipProperty) or {}).get(k) for k in ("Type", "FPS", "Frames", "Sample Rate",
                                                                              "Audio Ch")}
    mp = d.media_pool()
    bin_ = d.get_or_create_bin("timelines")
    rec["set_folder"] = d.call(mp.SetCurrentFolder, bin_)

    v1 = d.call(mp.CreateEmptyTimeline, "S13 9x16 b001")
    st = d.call(v1.GetSettings) or {}
    rec["v_b001_settings"] = {k: st.get(k) for k in SETTING_KEYS}
    h1 = d.call(mp.CreateEmptyTimeline, "S13 16x9 b001")
    d.call(d.project.SetCurrentTimeline, h1)
    rec["h_b001_writes"] = {k: try_call(d.set_setting_verified, k, v, h1)
                            for k, v in (("useCustomSettings", "1"), ("timelineResolutionWidth", "1920"),
                                         ("timelineResolutionHeight", "1080"), ("timelineFrameRate", str(FPS)))}
    st = d.call(h1.GetSettings) or {}
    rec["h_b001_settings"] = {k: st.get(k) for k in SETTING_KEYS}

    rec["fill"] = {"v_b001": fill(d, v1, cv, w), "h_b001": fill(d, h1, ch, w)}
    before = snapshot(d, v1)
    rec["v_b001_before"] = before
    v2 = d.call(mp.CreateEmptyTimeline, "S13 9x16 b002")
    rec["fill"]["v_b002"] = fill(d, v2, cv, w)
    after = snapshot(d, v1)
    rec["v_b001_after"] = after
    rec["b001_unchanged"] = before == after
    rec["timeline_count"] = d.call(d.project.GetTimelineCount)
    rec["bin_clips"] = [d.call(c.GetName) for c in d.call(bin_.GetClipList) or []]

    d.call(d.project.SetCurrentTimeline, v2)
    start2 = int(d.call(v2.GetStartFrame))
    lock = {"returned": d.call(v2.SetTrackLock, "video", 1, True), "locked": d.call(v2.GetIsTrackLocked, "video", 1)}
    n_before = len(d.call(v2.GetItemListInTrack, "video", 1) or [])
    app = d.call(mp.AppendToTimeline, [{"mediaPoolItem": cv, "startFrame": 0, "endFrame": 10, "trackIndex": 1,
                                        "recordFrame": start2 + 70, "mediaType": 1}])
    lock["append_returned"] = [repr(x) for x in app] if app else app
    lock["v1_items_before"] = n_before
    lock["v1_items_after"] = len(d.call(v2.GetItemListInTrack, "video", 1) or [])
    lock["unlock_returned"] = d.call(v2.SetTrackLock, "video", 1, False)
    lock["locked_after_unlock"] = d.call(v2.GetIsTrackLocked, "video", 1)
    rec["lock"] = lock
    if lock["v1_items_after"] > n_before:
        for it in (d.call(v2.GetItemListInTrack, "video", 1) or [])[n_before:]:
            d.call(v2.DeleteClips, [it])
        rec["lock"]["v1_items_after_cleanup"] = len(d.call(v2.GetItemListInTrack, "video", 1) or [])

    rec["render"] = {"v_b001": render(d, v1, 1080, 1920, tokens, "v_b001"),
                     "h_b001": render(d, h1, 1920, 1080, tokens, "h_b001"),
                     "v_b002": render(d, v2, 1080, 1920, tokens, "v_b002")}
    st = d.call(h1.GetSettings) or {}
    rec["h_b001_settings_after_render"] = {k: st.get(k) for k in SETTING_KEYS}
    switches = []
    for tl in (v1, h1, v2, h1, v1):
        ok = d.call(d.project.SetCurrentTimeline, tl)
        switches.append([ok, d.call(d.call(d.project.GetCurrentTimeline).GetName)])
    rec["switches"] = switches
    d.save()

    names_ok = all(f["names"] == {**{f"video{i}": n for i, n in VIDEO_NAMES.items()},
                                  **{f"audio{i}": n for i, n in AUDIO_NAMES.items()}} for f in rec["fill"].values())
    custom_ok = rec["h_b001_settings_after_render"]["timelineResolutionWidth"] == "1920" and \
        rec["h_b001_settings_after_render"]["timelineResolutionHeight"] == "1080"
    aspects_ok = all(r["picture_ok"] for r in rec["render"].values()) and custom_ok
    lock_ok = lock["locked"] is True and lock["locked_after_unlock"] is False
    switch_ok = [s[1] for s in switches] == ["S13 9x16 b001", "S13 16x9 b001", "S13 9x16 b002", "S13 16x9 b001",
                                             "S13 9x16 b001"]
    rec["holds"] = {"names": names_ok, "aspects": aspects_ok, "b001_unchanged": rec["b001_unchanged"],
                    "count_3": rec["timeline_count"] == 3, "lock": lock_ok, "switch": switch_ok}
    rec["layout"] = "one-project" if aspects_ok else "project-per-aspect"
    return "PASS" if all(rec["holds"].values()) else "FAIL"


run("S13_toon_timelines", body)
