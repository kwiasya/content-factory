"""A recording fake of the Resolve object graph that ``cf.resolve_driver.ResolveDriver`` drives.

Behaviour follows ``docs/resolve-rules.md``: a png still lays ``still_frames`` whatever ``endFrame`` says, a
subtitle clip lays its cues at the timeline start + round(t x fps) and only when the timeline is empty,
``GetSourceEndFrame`` reads the exclusive end but at most the clip's last frame (live, 21.2), track enable
works only on the current timeline and reads False on any other (live, 21.2), frame
arguments on a subtitle clip raise, timeline markers take an offset from the start, a project's
``timelineFrameRate`` reads back as a float and is locked once the project has a timeline. Every call lands
in one shared ``calls`` log as ``(object label, method, args)``.

Knobs: ``still_frames``, ``late={file path: frames}``, ``reject_setting={key}`` (project, timeline and render
settings return False and keep the old value), ``existing_timelines`` (names created in the project first),
``clip_frames={file path: frames}``, ``after_append={n: hook(project, infos)}`` (runs after the nth
AppendToTimeline), ``stuck_page`` (OpenPage does nothing), ``first_audio`` (the sub-type of a new timeline's A1;
``AddTrack('audio')`` without one adds a mono track).
"""

from __future__ import annotations

import itertools
import re
from pathlib import Path
from typing import Any

import cv2
import numpy as np

START = 108000
_ids = itertools.count(1)


def _srt_cues(path: Path, fps: int) -> list[tuple[int, int, str]]:
    out = []
    for block in re.split(r"\n\s*\n", path.read_text(encoding="utf-8").strip()):
        lines = block.splitlines()
        m = re.match(r"(\d+):(\d+):(\d+),(\d+) --> (\d+):(\d+):(\d+),(\d+)", lines[1])
        h1, m1, s1, ms1, h2, m2, s2, ms2 = (int(x) for x in m.groups())
        t1 = h1 * 3600 + m1 * 60 + s1 + ms1 / 1000
        t2 = h2 * 3600 + m2 * 60 + s2 + ms2 / 1000
        out.append((round(t1 * fps), round(t2 * fps), " ".join(lines[2:])))
    return out


class Fake:
    def __init__(self, world: "World", label: str):
        self._w, self._label = world, label

    def _log(self, method: str, *args: Any) -> None:
        self._w.calls.append((self._label, method, args))


class World:
    def __init__(self, *, still_frames: int = 150, late: dict | None = None, reject_setting: set | None = None,
                 existing_timelines: list[str] | None = None, clip_frames: dict | None = None,
                 project: str | None = None, after_append: dict | None = None, stuck_page: bool = False,
                 first_audio: str = "stereo"):
        self.first_audio = first_audio
        self.calls: list[tuple[str, str, tuple]] = []
        self.after_append = dict(after_append or {})
        self.appends = 0
        self.stuck_page = stuck_page
        self.still_frames = still_frames
        self.late = dict(late or {})
        self.reject_setting = set(reject_setting or ())
        self.clip_frames = dict(clip_frames or {})
        self.resolve = FakeResolve(self)
        self.page = "edit"
        self.projects: dict[str, FakeProject] = {}
        self.current: FakeProject | None = None
        if project:
            self.current = self.projects[project] = FakeProject(self, project)
            for name in existing_timelines or []:
                self.current.media_pool.CreateEmptyTimeline(name)
            self.calls.clear()

    def methods(self, label: str | None = None) -> list[str]:
        return [m for lb, m, _ in self.calls if label is None or lb == label]


class FakeResolve(Fake):
    def __init__(self, world):
        super().__init__(world, "resolve")
        self.pm = FakeProjectManager(world)
        self.storage = FakeMediaStorage(world)

    def GetProjectManager(self):
        return self.pm

    def GetMediaStorage(self):
        self._log("GetMediaStorage")
        return self.storage

    def GetCurrentPage(self):
        self._log("GetCurrentPage")
        return self._w.page

    def OpenPage(self, page):
        self._log("OpenPage", page)
        if self._w.stuck_page:
            return False
        self._w.page = page
        return True


class FakeProjectManager(Fake):
    def __init__(self, world):
        super().__init__(world, "pm")

    def GetCurrentProject(self):
        return self._w.current

    def GetProjectListInCurrentFolder(self):
        self._log("GetProjectListInCurrentFolder")
        return list(self._w.projects)

    def LoadProject(self, name):
        self._log("LoadProject", name)
        self._w.current = self._w.projects.get(name)
        return self._w.current

    def CreateProject(self, name):
        self._log("CreateProject", name)
        if name in self._w.projects:
            return None
        self._w.current = self._w.projects[name] = FakeProject(self._w, name)
        return self._w.current

    def SaveProject(self):
        self._log("SaveProject")
        return True


class FakeProject(Fake):
    def __init__(self, world, name):
        super().__init__(world, "project")
        self.name = name
        self.settings: dict[str, Any] = {"timelineResolutionWidth": "1920", "timelineResolutionHeight": "1080",
                                         "timelineFrameRate": 24.0, "colorScienceMode": "davinciYRGB"}
        self.timelines: list[FakeTimeline] = []
        self.current_timeline: FakeTimeline | None = None
        self.media_pool = FakeMediaPool(world, self)
        self.render_mode = 1
        self.format_codec = {"format": "mov", "codec": "ProRes422HQ"}
        self.render_settings: dict[str, Any] = {}
        self.jobs: list[dict] = []
        self.rendered: list[Path] = []

    def GetName(self):
        return self.name

    def GetSettings(self):
        self._log("GetSettings")
        return dict(self.settings)

    def SetSettings(self, kv):
        self._log("SetSettings", kv)
        ((key, value),) = kv.items()
        if key in self._w.reject_setting:
            return False
        if key == "timelineFrameRate":
            if self.timelines:
                return False
            value = float(value)
        self.settings[key] = value
        return True

    def GetMediaPool(self):
        return self.media_pool

    def GetTimelineCount(self):
        return len(self.timelines)

    def GetTimelineByIndex(self, i):
        return self.timelines[i - 1]

    def SetCurrentTimeline(self, tl):
        self._log("SetCurrentTimeline", tl.name)
        self.current_timeline = tl
        return True

    def GetCurrentTimeline(self):
        self._log("GetCurrentTimeline")
        return self.current_timeline

    def SetCurrentRenderMode(self, mode):
        self._log("SetCurrentRenderMode", mode)
        self._w.page = "deliver"
        self.render_mode = mode
        return True

    def SetCurrentRenderFormatAndCodec(self, fmt, codec):
        self._log("SetCurrentRenderFormatAndCodec", fmt, codec)
        self.format_codec = {"format": fmt, "codec": codec}
        return True

    def GetCurrentRenderFormatAndCodec(self):
        return dict(self.format_codec)

    def SetRenderSettings(self, kv):
        self._log("SetRenderSettings", kv)
        if set(kv) & self._w.reject_setting:
            return False
        self.render_settings.update(kv)
        return True

    def AddRenderJob(self):
        self._log("AddRenderJob")
        rs = self.render_settings
        job = {"JobId": f"job-{next(_ids)}", "TimelineName": self.current_timeline.name,
               "TargetDir": rs.get("TargetDir"), "OutputFilename": f"{rs.get('CustomName')}.mp4",
               "FormatWidth": rs.get("FormatWidth"), "FormatHeight": rs.get("FormatHeight")}
        self.jobs.append(job)
        return job["JobId"]

    def GetRenderJobList(self):
        return [dict(j) for j in self.jobs]

    def DeleteRenderJob(self, job_id):
        self._log("DeleteRenderJob", job_id)
        self.jobs = [j for j in self.jobs if j["JobId"] != job_id]
        return True

    def StartRendering(self, job_ids):
        self._log("StartRendering", job_ids)
        for j in self.jobs:
            if j["JobId"] in job_ids:
                out = Path(j["TargetDir"]) / j["OutputFilename"]
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_bytes(b"")
                self.rendered.append(out)
        return True

    def GetRenderJobStatus(self, job_id):
        return {"JobStatus": "Complete", "CompletionPercentage": 100}

    def StopRendering(self):
        self._log("StopRendering")


class FakeFolder(Fake):
    def __init__(self, world, name):
        super().__init__(world, f"folder:{name}")
        self.name = name
        self.uid = f"folder-{next(_ids)}"
        self.subs: list[FakeFolder] = []
        self.clips: list[FakeMediaPoolItem] = []

    def GetName(self):
        return self.name

    def GetUniqueId(self):
        return self.uid

    def GetSubFolderList(self):
        return list(self.subs)

    def GetClipList(self):
        return list(self.clips)


class FakeMediaPoolItem(Fake):
    def __init__(self, world, path: str, kind: str, frames: Any, name: str | None = None, cues=None):
        super().__init__(world, f"clip:{Path(path).name if path else name}")
        self.path, self.kind, self.frames = path, kind, frames
        self.name = name or Path(path).name
        self.cues = cues or []

    def GetName(self):
        return self.name

    def GetClipProperty(self):
        return {"File Path": self.path, "Type": self.kind, "Frames": self.frames, "File Name": self.name}


def _clip_for(world: World, path: str, fps: int) -> FakeMediaPoolItem:
    ext = Path(path).suffix.lower()
    if ext == ".srt":
        return FakeMediaPoolItem(world, path, "Subtitle", "", cues=_srt_cues(Path(path), fps))
    if ext == ".png":
        return FakeMediaPoolItem(world, path, "Still", "1")
    if ext in (".wav", ".mp3"):
        return FakeMediaPoolItem(world, path, "Audio", str(world.clip_frames.get(path, "")))
    return FakeMediaPoolItem(world, path, "Video", str(world.clip_frames.get(path, 1000)))


class FakeMediaStorage(Fake):
    def __init__(self, world):
        super().__init__(world, "storage")

    def AddItemListToMediaPool(self, items):
        self._log("AddItemListToMediaPool", [i["media"] for i in items])
        return self._w.current.media_pool.ImportMedia([i["media"] for i in items], log=False)


class FakeMediaPool(Fake):
    def __init__(self, world, project):
        super().__init__(world, "mp")
        self.project = project
        self.root = FakeFolder(world, "Master")
        self.current = self.root

    def GetRootFolder(self):
        return self.root

    def AddSubFolder(self, parent, name):
        self._log("AddSubFolder", parent.name, name)
        f = FakeFolder(self._w, name)
        parent.subs.append(f)
        return f

    def SetCurrentFolder(self, folder):
        self._log("SetCurrentFolder", folder.name)
        self.current = folder
        return True

    def GetCurrentFolder(self):
        return self.current

    def ImportMedia(self, paths, log=True):
        if log:
            self._log("ImportMedia", list(paths))
        fps = int(float(self.project.settings["timelineFrameRate"]))
        out = []
        for p in paths:
            if not Path(p).is_file():
                return []
            clip = _clip_for(self._w, str(p), fps)
            self.current.clips.append(clip)
            out.append(clip)
        return out

    def CreateEmptyTimeline(self, name):
        self._log("CreateEmptyTimeline", name)
        if any(t.name == name for t in self.project.timelines):
            return None
        tl = FakeTimeline(self._w, self.project, name, self.current)
        self.project.timelines.append(tl)
        self.current.clips.append(FakeMediaPoolItem(self._w, "", "Timeline", "", name=name))
        self.project.current_timeline = tl
        return tl

    def DeleteTimelines(self, timelines):
        self._log("DeleteTimelines", [t.name for t in timelines])
        for t in timelines:
            self.project.timelines.remove(t)
            t.folder.clips = [c for c in t.folder.clips if not (c.kind == "Timeline" and c.name == t.name)]
        return True

    def AppendToTimeline(self, infos):
        self._log("AppendToTimeline", [{k: (v.name if k == "mediaPoolItem" else v) for k, v in i.items()}
                                       for i in infos])
        tl = self.project.current_timeline
        out = [tl.lay(dict(i)) for i in infos]
        self._w.appends += 1
        hook = self._w.after_append.pop(self._w.appends, None)
        if hook:
            hook(self.project, infos)
        return out


class FakeTimeline(Fake):
    def __init__(self, world, project, name, folder):
        super().__init__(world, f"timeline:{name}")
        self.project, self.name, self.folder = project, name, folder
        self.own: dict[str, Any] = {"useCustomSettings": "0"}
        self.tracks: dict[str, list[list[FakeTimelineItem]]] = {"video": [[]], "audio": [[]], "subtitle": []}
        self.track_names: dict[tuple[str, int], str] = {}
        self.sub_types: dict[tuple[str, int], str] = {("audio", 1): world.first_audio}
        self.markers: dict[int, dict] = {}
        self.exported: list[tuple[int, str]] = []
        self.enabled: dict[tuple[str, int], bool] = {}

    def GetName(self):
        return self.name

    def SetName(self, name):
        self._log("SetName", name)
        if any(t.name == name for t in self.project.timelines if t is not self):
            return False
        self.name = name
        return True

    def GetStartFrame(self):
        return START

    def GetEndFrame(self):
        ends = [it.end for lane in self.tracks.values() for track in lane for it in track]
        return max(ends, default=START)

    def GetSettings(self):
        self._log("GetSettings")
        if self.own.get("useCustomSettings") == "1":
            return {**self.project.settings, **self.own}
        return {**self.project.settings, "useCustomSettings": self.own.get("useCustomSettings", "0")}

    def SetSettings(self, kv):
        self._log("SetSettings", kv)
        ((key, value),) = kv.items()
        if key in self._w.reject_setting:
            return False
        if key != "useCustomSettings" and self.own.get("useCustomSettings") != "1":
            return False
        self.own[key] = float(value) if key == "timelineFrameRate" else value
        return True

    def GetTrackCount(self, kind):
        return len(self.tracks[kind])

    def AddTrack(self, kind, sub_type=None):
        self._log("AddTrack", kind)
        self.tracks[kind].append([])
        if kind == "audio":
            self.sub_types[(kind, len(self.tracks[kind]))] = sub_type or "mono"
        return True

    def GetTrackSubType(self, kind, idx):
        return self.sub_types.get((kind, idx), "") if kind == "audio" and idx <= len(self.tracks[kind]) else ""

    def SetTrackName(self, kind, idx, name):
        self._log("SetTrackName", kind, idx, name)
        self.track_names[(kind, idx)] = name
        return True

    def GetTrackName(self, kind, idx):
        return self.track_names.get((kind, idx), f"{kind[0].upper()}{idx}")

    def GetIsTrackLocked(self, kind, idx):
        return False

    def SetTrackEnable(self, kind, idx, on):
        self._log("SetTrackEnable", kind, idx, on)
        if self.project.current_timeline is not self:
            return False
        self.enabled[(kind, idx)] = bool(on)
        return True

    def GetIsTrackEnabled(self, kind, idx):
        if self.project.current_timeline is not self:
            return False
        return self.enabled.get((kind, idx), True)

    def GetItemListInTrack(self, kind, idx):
        lane = self.tracks[kind]
        return sorted(lane[idx - 1], key=lambda it: it.start) if idx <= len(lane) else None

    def AddMarker(self, frame, color, name, note, duration, custom_data=""):
        self._log("AddMarker", frame, color, name)
        if frame in self.markers:
            return False
        self.markers[frame] = {"color": color, "duration": duration, "note": note, "name": name,
                               "customData": custom_data}
        return True

    def GetMarkers(self):
        return {k: dict(v) for k, v in self.markers.items()}

    def ExportFrame(self, offset, opts):
        self._log("ExportFrame", offset)
        if offset >= self.GetEndFrame() - START:
            return {"success": False, "error": "frameOffset is out of range for the timeline"}
        s = self.GetSettings()
        w, h = int(s["timelineResolutionWidth"]), int(s["timelineResolutionHeight"])
        cv2.imwrite(opts["filePath"], np.zeros((h, w, 3), np.uint8))
        self.exported.append((offset, opts["filePath"]))
        return {"success": True, "width": w, "height": h}

    def ExportThumbnails(self, offsets, opts):
        self._log("ExportThumbnails", list(offsets))
        cv2.imwrite(opts["filePath"], np.zeros((64, 64, 3), np.uint8))
        return {"success": True}

    def _all_items(self):
        return [it for lane in self.tracks.values() for track in lane for it in track]

    def lay(self, info: dict):
        clip: FakeMediaPoolItem = info.pop("mediaPoolItem")
        if clip.kind == "Subtitle":
            if info:
                raise RuntimeError("Resolve crashed: frame arguments on a subtitle clip")
            base = START if not self._all_items() else self.GetEndFrame()
            if not self.tracks["subtitle"]:
                self.tracks["subtitle"].append([])
            items = [FakeTimelineItem(self._w, clip, base + a, base + b, 0, b - a, name=text)
                     for a, b, text in clip.cues]
            self.tracks["subtitle"][0].extend(items)
            return items[0] if items else None
        kind = "audio" if info.get("mediaType") == 2 or clip.kind == "Audio" else "video"
        idx = int(info.get("trackIndex", 1))
        lane = self.tracks[kind]
        if idx > len(lane):
            return None
        src_start = int(info.get("startFrame", 0))
        if "endFrame" in info:
            src_end = int(info["endFrame"])
        else:
            frames = clip.frames or self._w.clip_frames.get(clip.path, 30)
            src_end = int(frames)
        dur = self._w.still_frames if clip.kind == "Still" else src_end - src_start
        start = int(info.get("recordFrame", max((it.end for it in lane[idx - 1]), default=START)))
        start += self._w.late.get(clip.path, 0)
        it = FakeTimelineItem(self._w, clip, start, start + dur, src_start, src_start + dur,
                              right=1691851 if clip.kind == "Still" else 0)
        lane[idx - 1].append(it)
        return it


class FakeTimelineItem(Fake):
    def __init__(self, world, clip, start, end, src_start, src_end, name=None, right=0):
        super().__init__(world, f"item:{name or clip.name}")
        self.clip, self.start, self.end = clip, start, end
        self.src_start, self.src_end = src_start, src_end
        self.name = name or clip.name
        self.right = right
        self.props: dict[str, Any] = {"AudioVolume": 0.0}
        self.fades: dict[str, int] = {"FadeIn": 0, "FadeOut": 0}

    def GetName(self):
        return self.name

    def GetStart(self):
        return self.start

    def GetEnd(self):
        return self.end

    def GetDuration(self):
        return self.end - self.start

    def GetSourceStartFrame(self):
        return self.src_start

    def GetSourceEndFrame(self):
        frames = int(self.clip.frames) if str(self.clip.frames).isdigit() else None
        return min(self.src_end, frames - 1) if frames else self.src_end

    def GetLeftOffset(self, *_):
        return self.src_start

    def GetRightOffset(self):
        return self.right

    def SetRightOffset(self, n):
        self._log("SetRightOffset", n)
        self.end -= n - self.right
        self.src_end -= n - self.right
        self.right = n
        return True

    def GetProperties(self):
        return dict(self.props)

    def SetProperties(self, kv):
        self._log("SetProperties", kv)
        self.props.update(kv)
        return True

    def SetFades(self, fades):
        self._log("SetFades", fades)
        self.fades.update(fades)
        return True

    def GetFades(self):
        return dict(self.fades)

    def GetMediaPoolItem(self):
        return self.clip

    def ExportFrame(self, offset, opts):
        self._log("ExportFrame", offset)
        s = self.clip._w.current.current_timeline.GetSettings()
        w, h = int(s["timelineResolutionWidth"]), int(s["timelineResolutionHeight"])
        cv2.imwrite(opts["filePath"], np.zeros((h, w, 3), np.uint8))
        return {"success": True, "width": w, "height": h}


def driver(world: World, timeout: float = 5.0):
    from cf.resolve_driver import ResolveDriver

    d = ResolveDriver(timeout=timeout)
    d.resolve = world.resolve
    d.project = world.current
    return d
