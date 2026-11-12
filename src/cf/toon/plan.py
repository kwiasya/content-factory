"""``cf-toon-plan/1``: where every rendered clip, still and sound of one aspect goes on the Resolve timeline.

A function of the timeline (``cf-toon-timeline/1``), the engine's render index (``cf-toon-render-index/1``)
and the channel count of each audio file; the assembler only executes it. ``srt_text`` writes the verbatim lines.
"""

from __future__ import annotations

import json
import subprocess
import wave
from fractions import Fraction
from pathlib import Path

from cf.toon import SCHEMAS
from cf.toon.schema import STILL_MAX_F

VIDEO_TRACKS = {"1": "PICTURE", "2": "TRANSITIONS", "3": "CARDS", "4": "CAPTIONS"}
AUDIO_TRACKS = {"1": "VO", "2": "SFX", "3": "MUSIC"}
BINS = ("picture", "cards", "transitions", "captions", "audio", "subtitles", "timelines")
PROJECT_COLOR = {"colorScienceMode": "davinciYRGB", "separateColorSpaceAndGamma": "0",
                 "colorSpaceTimeline": "Rec.709 Gamma 2.4", "colorSpaceOutput": "Rec.709 Gamma 2.4"}
PROJECT_COLOR_SOURCE = "S12 chosen yrgb (tests/smoke/out/S12_toon_color_alpha.json)"
PROJECT_SETTINGS_ORDER = ("timelineResolutionWidth", "timelineResolutionHeight", "timelineFrameRate",
                          "colorScienceMode", "separateColorSpaceAndGamma", "colorSpaceTimeline", "colorSpaceOutput")
TIMELINE_SETTINGS_ORDER = ("useCustomSettings", "timelineResolutionWidth", "timelineResolutionHeight",
                           "timelineFrameRate")
PROJECT_ASPECT = "9x16"
MONO_ON_STEREO_DB = -3.01


class PlanError(ValueError):
    """The render index does not match the timeline, or a placement breaks a Resolve rule."""


def _placement(id_: str, kind: str, file: str, track_type: str, track_index: int, record_offset: int,
               duration: int | None, src_start: int, src_end: int | None, *, still: bool = False,
               volume_db: float | None = None, fades: dict | None = None) -> dict:
    channel_db = None
    if kind == "vo":
        channel_db = 0.0
    elif track_type == "audio":
        channel_db = MONO_ON_STEREO_DB if _channels(id_, file) == 1 else 0.0
        if volume_db is not None or channel_db:
            volume_db = round((volume_db or 0) + channel_db, 2)
    return {
        "id": id_, "kind": kind, "file": file, "track_type": track_type, "track_index": track_index,
        "media_type": 1 if track_type == "video" else 2, "record_offset": record_offset, "duration": duration,
        "src_start": src_start, "src_end": src_end, "still": still, "volume_db": volume_db, "channel_db": channel_db,
        "fades": fades,
    }


def _channels(id_: str, file: str) -> int:
    """Channel count of an audio file: the WAV header, else (float or extensible WAV, other formats) ffprobe."""
    if file.lower().endswith(".wav"):
        try:
            with wave.open(file, "rb") as w:
                return w.getnchannels()
        except (OSError, EOFError, wave.Error):
            pass
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=channels",
                              "-of", "csv=p=0", file], capture_output=True, text=True, check=True).stdout
        return int(out.strip())
    except (OSError, ValueError, subprocess.CalledProcessError) as e:
        raise PlanError(f"{id_}: cannot read the channels of {file} ({type(e).__name__}: {e})") from None


def _entry(entries: dict, entry_id: str, frames: int, canvas: dict) -> dict:
    e = entries.get(entry_id)
    if e is None:
        raise PlanError(f"{entry_id}: missing from the render index")
    if e.get("frames") != frames:
        raise PlanError(f"{entry_id}: {e.get('frames')} frames in the render index, the timeline needs {frames}")
    if (e.get("width"), e.get("height")) != (canvas["width"], canvas["height"]):
        raise PlanError(f"{entry_id}: {e.get('width')}x{e.get('height')}, the aspect is "
                        f"{canvas['width']}x{canvas['height']}")
    return e


def _tc(frame: int, fps: int) -> str:
    ms = int(Fraction(frame * 1000, fps) + Fraction(1, 2))
    h, rem = divmod(ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def srt_text(timeline: dict, aspect: str) -> str:
    fps = timeline["fps"]
    cues = sorted(timeline["lines"], key=lambda ln: (ln["record_f"], ln["id"]))
    blocks = [f"{n}\n{_tc(ln['record_f'], fps)} --> {_tc(ln['record_f'] + ln['dur_f'], fps)}\n{ln['text']}\n"
              for n, ln in enumerate(cues, 1)]
    return "\n".join(blocks)


def plan_aspect(timeline: dict, index: dict, aspect: str, *, timeline_name: str, project: str,
                project_color: dict[str, str], style: dict, color_source: str = "caller") -> dict:
    if timeline.get("schema") != SCHEMAS["timeline"]:
        raise PlanError(f"timeline schema {timeline.get('schema')!r}, want {SCHEMAS['timeline']}")
    if index.get("schema") != SCHEMAS["render_index"]:
        raise PlanError(f"render index schema {index.get('schema')!r}, want {SCHEMAS['render_index']}")
    if index.get("source_hash") != timeline["source_hash"]:
        raise PlanError(f"render index source_hash {index.get('source_hash')} does not match the timeline "
                        f"{timeline['source_hash']}: render again")
    if aspect not in timeline["aspects"]:
        raise PlanError(f"aspect {aspect} is not in the timeline ({', '.join(timeline['aspects'])})")
    canvas = timeline["aspects"][aspect]
    fps = timeline["fps"]
    handles = timeline["handles_f"]
    entries = {e["id"]: e for e in index.get("entries") or []}
    out: list[dict] = []

    for shot in timeline["shots"]:
        if not shot["in_slice"]:
            continue
        span = shot["render_f"][1] - shot["render_f"][0]
        args = (shot["record_f"], shot["dur_f"], handles, handles + shot["dur_f"])
        e = _entry(entries, f"{shot['id']}.picture.{aspect}", span, canvas)
        out.append(_placement(f"{shot['id']}.picture", "picture", e["file"], "video", 1, *args))
        if shot["has_cards"]:
            e = _entry(entries, f"{shot['id']}.cards.{aspect}", span, canvas)
            out.append(_placement(f"{shot['id']}.cards", "cards", e["file"], "video", 3, *args))
    for t in timeline["transitions"]:
        e = _entry(entries, f"{t['id']}.{aspect}", t["dur_f"], canvas)
        out.append(_placement(t["id"], "transition", e["file"], "video", 2, t["record_f"], t["dur_f"], 0, t["dur_f"]))
    for c in timeline["captions"]:
        if aspect not in c["aspects"]:
            continue
        if c["dur_f"] > STILL_MAX_F:
            raise PlanError(f"{c['id']}: {c['dur_f']} frames; a PNG still lays at most {STILL_MAX_F} "
                            "(docs/resolve-rules.md)")
        e = _entry(entries, f"{c['id']}.{aspect}", 1, canvas)
        out.append(_placement(c["id"], "caption", e["file"], "video", 4, c["record_f"], c["dur_f"], 0, c["dur_f"],
                              still=True))
    for ln in timeline["lines"]:
        if ln["vo"] is not None:
            out.append(_placement(ln["id"], "vo", ln["vo"], "audio", 1, ln["record_f"], ln["dur_f"], 0, ln["dur_f"]))
    for x in timeline["sfx"]:
        out.append(_placement(x["id"], "sfx", x["file"], "audio", 2, x["record_f"], None, 0, None, volume_db=x["db"]))
    for m in timeline["music"]:
        out.append(_placement(m["id"], "music", m["file"], "audio", 3, m["record_f"], m["dur_f"], 0, m["dur_f"],
                              volume_db=m["db"], fades={"FadeIn": m["fade_in_f"], "FadeOut": m["fade_out_f"]}))
    out.sort(key=lambda p: (p["track_type"], p["track_index"], p["record_offset"], p["id"]))

    toon_dir = Path(index["timeline"]).parent
    episode = timeline["episode"]
    size = f"{canvas['width']}x{canvas['height']}"
    bitrate = style["render"]["bitrate_mbps"]
    if size not in bitrate:
        raise PlanError(f"style.json render.bitrate_mbps has no entry for {size}")
    project_aspect = PROJECT_ASPECT if PROJECT_ASPECT in timeline["aspects"] else next(iter(timeline["aspects"]))
    project_canvas = timeline["aspects"][project_aspect]
    settings = dict(project_color)
    settings.update({"timelineResolutionWidth": str(project_canvas["width"]),
                     "timelineResolutionHeight": str(project_canvas["height"]),
                     "timelineFrameRate": str(fps)})
    timeline_settings = {
        "useCustomSettings": "1", "timelineResolutionWidth": str(canvas["width"]),
        "timelineResolutionHeight": str(canvas["height"]), "timelineFrameRate": str(fps)}
    return {
        "schema": SCHEMAS["plan"],
        "episode": episode,
        "aspect": aspect,
        "project": project,
        "timeline": timeline_name,
        "source_hash": timeline["source_hash"],
        "canvas": {"width": canvas["width"], "height": canvas["height"], "fps": fps},
        "project_settings": settings,
        "project_color_source": color_source,
        "timeline_settings": timeline_settings,
        "tracks": {"video": dict(VIDEO_TRACKS), "audio": dict(AUDIO_TRACKS)},
        "bins": {b: f"{episode} {b}" for b in BINS},
        "placements": out,
        "markers": [{"offset_f": m["offset_f"], "color": m["color"], "name": m["name"], "note": m["note"],
                     "custom_data": json.dumps(m["custom"], sort_keys=True)} for m in timeline["markers"]],
        "srt": {"file": str(toon_dir / f"{episode}-{aspect}.srt"), "cues": len(timeline["lines"])},
        "render": {"out": str(toon_dir.parent / "out" / f"{timeline_name.replace(' ', '-')}.mp4"),
                   "preset": f"cf-toon-{size}", "video_kbps": round(float(bitrate[size]) * 1000)},
    }
