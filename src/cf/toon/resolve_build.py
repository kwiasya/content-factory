"""Build one Toon episode in Resolve from its ``cf-toon-plan/1`` files: a new versioned timeline per aspect, read back.

``prepare`` compiles the episode and renders its clips (no Resolve); ``build_episode`` plans each aspect under
the next free ``<episode> <aspect> b<NNN>`` name (one number for every aspect of a build), places it (``build_aspect``), reads it back (``read_back``) and
writes ``build-<timeline>.json``. Rules: ``docs/toon.md``, ``docs/resolve-rules.md`` (Cartoon assembly).
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from cf.resolve_driver import ResolveError, same_value
from cf.toon import compile as tc
from cf.toon import plan as tp
from cf.toon import schema, tokens

REPO_ROOT = tokens.REPO_ROOT
RENDER_TOON = REPO_ROOT / "overlays" / "render-toon.mjs"
RENDER_TIMEOUT_S = 3600
KIND_BIN = {"picture": "picture", "transition": "transitions", "cards": "cards", "caption": "captions",
            "vo": "audio", "sfx": "audio", "music": "audio"}
CANVAS_KEYS = ("timelineResolutionWidth", "timelineResolutionHeight", "timelineFrameRate")
AUDIO_SUB_TYPE = "stereo"
FAIL_AFTER_ENV = "CF_TOON_FAIL_AFTER"
FAILED_SUFFIX = " FAILED"


class ToonBuildError(RuntimeError):
    """The episode cannot be prepared or built: a repo video dir, a compile problem, a failed engine render."""


@dataclass(frozen=True)
class ToonDirs:
    video: Path
    toon: Path
    clips: Path
    out: Path
    subtitles: Path

    @classmethod
    def of(cls, video: Path | str) -> "ToonDirs":
        v = Path(video).expanduser().resolve()
        if v == REPO_ROOT or REPO_ROOT in v.parents:
            raise ToonBuildError(f"{v} is inside the repo ({REPO_ROOT}): build into a Video folder, "
                                 "e.g. ~/Movies/content-factory/videos/<slug>")
        toon = v / "toon"
        return cls(video=v, toon=toon, clips=toon / "clips", out=v / "out", subtitles=toon / "subtitles")


def dashed(name: str) -> str:
    return name.replace(" ", "-")


def next_version(existing: Iterable[str], episode: str, reports: Iterable[str] = ()) -> int:
    """One number past every version of ``episode`` in any aspect: timeline names (``… FAILED`` too) and
    ``build-<id>-<aspect>-b<NNN>.json`` report names, so a number is never reused."""
    aspects = "|".join(sorted(schema.ASPECTS))
    name = re.compile(rf"^{re.escape(episode)} (?:{aspects}) b(\d{{3,}})(?: FAILED)?$")
    report = re.compile(rf"^build-{re.escape(dashed(episode))}-(?:{aspects})-b(\d{{3,}})\.json$")
    taken = [int(m.group(1)) for n in existing if (m := name.match(n))]
    taken += [int(m.group(1)) for n in reports if (m := report.match(n))]
    return max(taken, default=0) + 1


def prepare(dirs: ToonDirs, episode: Path | None, aspects: list[str], *, node: str = "node",
            renderer: Path = RENDER_TOON) -> tuple[dict, dict]:
    episode = Path(episode) if episode else dirs.toon / "episode.json"
    dirs.toon.mkdir(parents=True, exist_ok=True)
    try:
        doc = tc.compile_episode(episode)
    except tc.CompileError as e:
        raise ToonBuildError(f"{episode}: {len(e.problems)} problem(s), first: {e.problems[0]}") from None
    timeline_path = dirs.toon / "timeline.json"
    tc.write(doc, timeline_path)
    aspect = aspects[0] if len(aspects) == 1 else "both"
    cmd = [node, str(Path(renderer).resolve()), "--timeline", str(timeline_path), "--out", str(dirs.clips),
           "--aspect", aspect, "--preview"]
    try:
        done = subprocess.run(cmd, cwd=Path(renderer).resolve().parent, capture_output=True, text=True,
                              timeout=RENDER_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        raise ToonBuildError(f"render-toon.mjs did not finish in {RENDER_TIMEOUT_S} s") from None
    if done.returncode != 0:
        lines = [ln for ln in (done.stderr or "").splitlines() if ln.strip()]
        raise ToonBuildError(f"render-toon.mjs exit {done.returncode}: {lines[-1] if lines else 'no stderr'}")
    try:
        return schema.read_json(timeline_path), schema.read_json(dirs.toon / "render-index.json")
    except schema.EpisodeError as e:
        raise ToonBuildError(str(e)) from None


def srt_cues(timeline: dict) -> list[tuple[int, int, str]]:
    lines = sorted(timeline["lines"], key=lambda ln: (ln["record_f"], ln["id"]))
    return [(ln["record_f"], ln["record_f"] + ln["dur_f"], ln["text"]) for ln in lines]


def _info(clip: Any, p: dict, start: int) -> dict:
    info: dict[str, Any] = {"mediaPoolItem": clip}
    if p["src_end"] is not None:
        info.update(startFrame=p["src_start"], endFrame=p["src_end"])
    info.update(recordFrame=start + p["record_offset"], trackIndex=p["track_index"], mediaType=p["media_type"])
    return info


def _require_current(d, name: str) -> None:
    cur = d.call(d.project.GetCurrentTimeline)
    got = d.call(cur.GetName) if cur is not None else None
    if got != name:
        raise ToonBuildError(f"current timeline is {got!r}, not {name!r}: nothing more is appended")


def _append_batch(d, name: str, batch: list[tuple[dict, dict]]) -> list[Any]:
    if not batch:
        return []
    _require_current(d, name)
    items = d.append([info for _, info in batch])
    if len(items) != len(batch) or any(it is None for it in items):
        ids = ", ".join(p["id"] for p, _ in batch)
        raise ResolveError(f"AppendToTimeline laid {items!r} for {ids}")
    return items


def _step(report: dict, name: str) -> None:
    report.setdefault("steps", []).append(name)
    if os.environ.get(FAIL_AFTER_ENV) == name:
        raise ToonBuildError(f"{FAIL_AFTER_ENV}={name}")


def build_aspect(d, plan: dict, dirs: ToonDirs, report: dict, *, srt_text: str) -> Any:
    """Place ``plan`` on a new timeline in its project; the caller holds ``resolve_lock()``.

    ``report["steps"]`` lists the steps done; ``CF_TOON_FAIL_AFTER=<step>`` (tests and live checks only) fails
    the build right after that step."""
    d.get_or_create_project(plan["project"])
    rows = report.setdefault("settings", [])
    for key in tp.PROJECT_SETTINGS_ORDER:
        if key in plan["project_settings"]:
            value = plan["project_settings"][key]
            rows.append({"target": "project", "key": key, "value": value, "read": d.set_setting_verified(key, value)})
    _step(report, "project_settings")
    bins = {kind: d.get_or_create_bin(name) for kind, name in plan["bins"].items()}
    clips: dict[str, Any] = {}
    for kind in dict.fromkeys(KIND_BIN.values()):
        files = list(dict.fromkeys(p["file"] for p in plan["placements"] if KIND_BIN[p["kind"]] == kind))
        if files:
            clips.update(zip(files, d.import_media(files, bin_name=plan["bins"][kind])))
    _step(report, "media")
    ps = plan["project_settings"]
    tl = d.create_timeline(plan["timeline"], ps["timelineResolutionWidth"], ps["timelineResolutionHeight"],
                           ps["timelineFrameRate"], custom=False, replace=False, folder=bins["timelines"])
    _step(report, "timeline")
    _require_current(d, plan["timeline"])
    for key in tp.TIMELINE_SETTINGS_ORDER:
        if key in plan["timeline_settings"]:
            value = plan["timeline_settings"][key]
            rows.append({"target": "timeline", "key": key, "value": value,
                         "read": d.set_setting_verified(key, value, target=tl)})
    _step(report, "timeline_settings")
    d.ensure_tracks(tl, "video", len(plan["tracks"]["video"]), {int(k): v for k, v in plan["tracks"]["video"].items()})
    d.ensure_tracks(tl, "audio", len(plan["tracks"]["audio"]), {int(k): v for k, v in plan["tracks"]["audio"].items()},
                    sub_type=AUDIO_SUB_TYPE)
    _step(report, "tracks")
    if plan["srt"]["cues"]:
        _place_subtitles(d, tl, plan, dirs, bins["subtitles"], srt_text)
        _step(report, "subtitles")
    start = int(d.call(tl.GetStartFrame))
    placed = report.setdefault("placed", [])
    stills = report.setdefault("stills", [])

    def lane(track_type: str, index: int) -> list[dict]:
        return [p for p in plan["placements"] if (p["track_type"], p["track_index"]) == (track_type, index)]

    for index in (1, 2, 3):
        batch = [(p, _info(clips[p["file"]], p, start)) for p in lane("video", index)]
        _append_batch(d, plan["timeline"], batch)
        placed += [p["id"] for p, _ in batch]
    _step(report, "video")
    for p in lane("video", 4):
        (item,) = _append_batch(d, plan["timeline"], [(p, _info(clips[p["file"]], p, start))])
        laid_end = int(d.call(item.GetEnd))
        end = d.trim_item_end_verified(item, start + p["record_offset"] + p["duration"])
        stills.append({"id": p["id"], "laid_end": laid_end, "end": end, "trimmed": laid_end != end})
        placed.append(p["id"])
    _step(report, "stills")
    for index in sorted({p["track_index"] for p in plan["placements"] if p["track_type"] == "audio"}):
        batch = [(p, _info(clips[p["file"]], p, start)) for p in lane("audio", index)]
        for (p, _), item in zip(batch, _append_batch(d, plan["timeline"], batch)):
            if p["volume_db"] is not None:
                d.set_item_property_verified(item, "AudioVolume", p["volume_db"])
            if p["fades"]:
                d.call(item.SetFades, p["fades"])
                got = d.call(item.GetFades) or {}
                if any(not same_value(v, got.get(k)) for k, v in p["fades"].items()):
                    raise ResolveError(f"{p['id']} fades: wrote {p['fades']}, read {got}")
            placed.append(p["id"])
    _step(report, "audio")
    for m in plan["markers"]:
        d.add_marker(tl, m["offset_f"], m["color"], m["name"], m["note"], 1, m["custom_data"])
    _step(report, "markers")
    d.save()
    _step(report, "saved")
    return tl


def _place_subtitles(d, tl, plan: dict, dirs: ToonDirs, folder: Any, srt_text: str) -> None:
    dirs.subtitles.mkdir(parents=True, exist_ok=True)
    srt = dirs.subtitles / f"{dashed(plan['timeline'])}.srt"
    srt.write_text(srt_text, encoding="utf-8")
    item = d.find_clip(srt)
    if item is None:
        mp = d.media_pool()
        d.call(mp.SetCurrentFolder, folder)
        imported = d.call(mp.ImportMedia, [str(srt)], timeout=60) or []
        item = imported[0] if len(imported) == 1 else None
    kind = (d.call(item.GetClipProperty) or {}).get("Type") if item is not None else None
    if kind != "Subtitle":
        raise ResolveError(f"ImportMedia({srt.name}) gave {kind!r}, not a Subtitle clip")
    if any(d.call(tl.GetItemListInTrack, t, i) for t in ("video", "audio")
           for i in range(1, int(d.call(tl.GetTrackCount, t)) + 1)):
        raise ResolveError(f"{plan['timeline']}: the subtitle clip must be appended to an empty timeline")
    _require_current(d, plan["timeline"])
    d.append([{"mediaPoolItem": item}])


def _norm(text: str | None) -> str:
    return re.sub(r"\s*(\r?\n| )\s*", "\n", (text or "").strip())


def read_back(d, tl, plan: dict, cues: list[tuple[int, int, str]]) -> list[str]:
    """Every difference between the timeline in Resolve and the plan, one string each (empty = equal)."""
    bad: list[str] = []
    start = int(d.call(tl.GetStartFrame))
    got = d.call(tl.GetSettings) or {}
    canvas = plan["canvas"]
    for key, want in zip(CANVAS_KEYS, (canvas["width"], canvas["height"], canvas["fps"])):
        if not same_value(want, got.get(key)):
            bad.append(f"timeline {key}: {got.get(key)!r}, plan {want!r}")
    for track_type, names in plan["tracks"].items():
        for idx, name in names.items():
            read = d.call(tl.GetTrackName, track_type, int(idx))
            if read != name:
                bad.append(f"{track_type} {idx} name: {read!r}, plan {name!r}")
            if track_type == "audio":
                sub = d.track_sub_type(tl, "audio", int(idx))
                if sub != AUDIO_SUB_TYPE:
                    bad.append(f"audio {idx} sub-type: {sub!r}, plan {AUDIO_SUB_TYPE!r}")
    lanes: dict[tuple[str, int], list[dict]] = {}
    for p in plan["placements"]:
        lanes.setdefault((p["track_type"], p["track_index"]), []).append(p)
    for track_type in plan["tracks"]:
        for idx in range(1, int(d.call(tl.GetTrackCount, track_type)) + 1):
            items = [it for it in d.call(tl.GetItemListInTrack, track_type, idx) or []
                     if d.call(it.GetMediaPoolItem) is not None]
            want = lanes.get((track_type, idx), [])
            if len(items) != len(want):
                bad.append(f"{track_type} {idx}: {len(items)} items, plan {len(want)}")
            by_start = {int(d.call(it.GetStart)): it for it in items}
            for p in want:
                bad += _check_item(d, by_start, p, start)
    bad += _check_markers(d, tl, plan)
    bad += _check_subtitles(d, tl, cues, start)
    return bad


def _check_item(d, by_start: dict, p: dict, start: int) -> list[str]:
    frame = start + p["record_offset"]
    it = by_start.get(frame)
    if it is None:
        return [f"{p['id']}: no item on {p['track_type']} {p['track_index']} starts at {p['record_offset']}"]
    bad = []
    if p["duration"] is not None and int(d.call(it.GetEnd)) != frame + p["duration"]:
        bad.append(f"{p['id']}: ends at {int(d.call(it.GetEnd)) - start}, plan {p['record_offset'] + p['duration']}")
    if p["track_type"] == "video" and not p["still"]:
        left = d.call(it.GetLeftOffset)
        src = (left, float(left) + int(d.call(it.GetDuration)))
        if not (same_value(p["src_start"], src[0]) and same_value(p["src_end"], src[1])):
            bad.append(f"{p['id']}: source {src[0]}..{src[1]:g}, plan {p['src_start']}..{p['src_end']}")
    path = (d.call(d.call(it.GetMediaPoolItem).GetClipProperty) or {}).get("File Path")
    if path != p["file"]:
        bad.append(f"{p['id']}: file {path!r}, plan {p['file']!r}")
    return bad


def _check_markers(d, tl, plan: dict) -> list[str]:
    got = {int(k): v for k, v in (d.call(tl.GetMarkers) or {}).items()}
    bad = []
    if len(got) != len(plan["markers"]):
        bad.append(f"markers: {len(got)}, plan {len(plan['markers'])}")
    for m in plan["markers"]:
        g = got.get(m["offset_f"])
        if g is None:
            bad.append(f"marker {m['name']} at {m['offset_f']}: missing")
            continue
        for key, want in (("color", m["color"]), ("name", m["name"]), ("note", m["note"]),
                          ("customData", m["custom_data"])):
            if g.get(key) != want:
                bad.append(f"marker {m['name']} at {m['offset_f']}: {key} {g.get(key)!r}, plan {want!r}")
    return bad


def _check_subtitles(d, tl, cues: list[tuple[int, int, str]], start: int) -> list[str]:
    tracks = int(d.call(tl.GetTrackCount, "subtitle") or 0)
    items = d.call(tl.GetItemListInTrack, "subtitle", 1) or [] if tracks else []
    got = [(int(d.call(it.GetStart)) - start, int(d.call(it.GetEnd)) - start, _norm(d.call(it.GetName)))
           for it in items]
    want = [(a, b, _norm(text)) for a, b, text in cues]
    if got == want:
        return []
    return [f"subtitle cues: {got}, plan {want}"]


def write_report(dirs: ToonDirs, plan: dict, plan_path: Path, engine_hash: str | None, report: dict,
                 mismatches: list[str]) -> Path:
    out = dirs.toon / f"build-{dashed(plan['timeline'])}.json"
    error = report.get("error")
    doc = {"plan": str(plan_path), "timeline": plan["timeline"], "project": plan["project"],
           "source_hash": plan["source_hash"], "engine_hash": engine_hash, "settings": report.get("settings", []),
           "placed": report.get("placed", []), "stills": report.get("stills", []), "steps": report.get("steps", []),
           "mismatches": mismatches, "error": error, "failed_timeline": report.get("failed_timeline"),
           "ok": not mismatches and error is None}
    tc.write(doc, out)
    return out


def _item_row(d, it, start: int) -> list:
    clip = d.call(it.GetMediaPoolItem)
    path = (d.call(clip.GetClipProperty) or {}).get("File Path") if clip is not None else None
    return [int(d.call(it.GetStart)) - start, int(d.call(it.GetEnd)) - start, d.call(it.GetLeftOffset),
            int(d.call(it.GetDuration)), path]


def snapshot(d, skip: Iterable[str] = ()) -> dict[str, dict[str, list]]:
    """Every item ``[start, end, left offset, duration, file path]`` (frames from the timeline start) per track,
    and every marker
    ``[frame, name, color]``, of each timeline in the current project except ``skip``."""
    skip = set(skip)
    out = {}
    for i in range(1, int(d.call(d.project.GetTimelineCount)) + 1):
        tl = d.call(d.project.GetTimelineByIndex, i)
        name = d.call(tl.GetName)
        if name in skip:
            continue
        start = int(d.call(tl.GetStartFrame))
        rows: dict[str, list] = {f"{kind} {n}": [_item_row(d, it, start)
                                                 for it in d.call(tl.GetItemListInTrack, kind, n) or []]
                                 for kind in ("video", "audio", "subtitle")
                                 for n in range(1, int(d.call(tl.GetTrackCount, kind) or 0) + 1)}
        rows["markers"] = [[int(f), m.get("name"), m.get("color")]
                           for f, m in sorted((d.call(tl.GetMarkers) or {}).items(), key=lambda kv: int(kv[0]))]
        out[name] = rows
    return out


def _show(row: list) -> str:
    return f"{row[0]}..{row[1]} left {row[2]} dur {row[3]} {row[4]}"


def changed_versions(before: dict, after: dict) -> list[str]:
    bad = []
    for name, tracks in before.items():
        now = after.get(name)
        if now is None:
            bad.append(f"{name} changed during the build: it is gone")
            continue
        head = f"{name} changed during the build:"
        for key in sorted(set(tracks) | set(now), key=lambda k: (k == "markers", k)):
            a, b = tracks.get(key, []), now.get(key, [])
            if len(a) != len(b):
                bad.append(f"{head} {key} {len(a)} -> {len(b)}" + ("" if key == "markers" else " items"))
            elif key == "markers":
                bad += [f"{head} marker at {x[0]} {x[1]} {x[2]} -> at {y[0]} {y[1]} {y[2]}"
                        for x, y in zip(a, b) if x != y]
            else:
                bad += [f"{head} {key} item {i} {_show(x)} -> {_show(y)}"
                        for i, (x, y) in enumerate(zip(a, b), 1) if x != y]
    return bad


def _mark_failed(d, name: str) -> tuple[str | None, str | None]:
    """Rename the half-built ``name`` to ``name FAILED``, read back; returns (new name, rename error)."""
    try:
        tl = d.find_timeline(name)
        if tl is None:
            return None, None
        failed = name + FAILED_SUFFIX
        d.call(tl.SetName, failed)
        got = d.call(tl.GetName)
        if got != failed:
            return None, f"SetName({failed!r}) reads {got!r}"
        return failed, None
    except Exception as e:
        return None, f"{type(e).__name__}: {e}"


def build_episode(d, dirs: ToonDirs, timeline: dict, index: dict, aspects: list[str]) -> list[dict]:
    """Plan, place, read back and report every aspect; the caller holds ``resolve_lock()``."""
    project = f"cf-toon-{timeline['episode']}"
    d.get_or_create_project(project)
    style = tokens.load_style()
    reports = []
    names = [d.call(d.call(d.project.GetTimelineByIndex, i).GetName)
             for i in range(1, int(d.call(d.project.GetTimelineCount)) + 1)]
    version = next_version(names, timeline["episode"], [p.name for p in dirs.toon.glob("build-*.json")])
    for aspect in aspects:
        name = f"{timeline['episode']} {aspect} b{version:03d}"
        plan = tp.plan_aspect(timeline, index, aspect, timeline_name=name, project=project,
                              project_color=tp.PROJECT_COLOR, style=style, color_source=tp.PROJECT_COLOR_SOURCE)
        plan_path = dirs.toon / f"plan-{dashed(name)}.json"
        tc.write(plan, plan_path)
        report: dict = {}
        skip = (name, name + FAILED_SUFFIX)
        before = snapshot(d, skip)
        mismatches: list[str] = []
        try:
            tl = build_aspect(d, plan, dirs, report, srt_text=tp.srt_text(timeline, aspect))
            mismatches += read_back(d, tl, plan, srt_cues(timeline))
        except BaseException as e:
            step = (report.get("steps") or ["start"])[-1]
            report["error"] = f"after {step}: {type(e).__name__}: {e}"
            if name not in names:
                report["failed_timeline"], rename_error = _mark_failed(d, name)
                if rename_error:
                    report["error"] += f"; rename to FAILED also failed: {rename_error}"
            if not isinstance(e, Exception):
                raise
            where = report.get("failed_timeline") or "not renamed"
            raise ToonBuildError(f"{name}: {report['error']} ({where}) -> "
                                 f"{dirs.toon / f'build-{dashed(name)}.json'}") from None
        finally:
            try:
                mismatches += changed_versions(before, snapshot(d, skip))
            except Exception as e:
                mismatches.append(f"other versions not checked: {type(e).__name__}: {e}")
            path = write_report(dirs, plan, plan_path, index.get("engine_hash"), report, mismatches)
        reports.append(json.loads(path.read_text(encoding="utf-8")) | {"report": str(path)})
    return reports
