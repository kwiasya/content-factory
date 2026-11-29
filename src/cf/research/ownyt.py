"""The Author's own YouTube videos: Analytics snapshots over time and a retention report on the voice clock.

Own videos are the Video folders ``<local root>/videos/<slug>/`` whose ``video.json`` has ``youtube.video_id``
(``/upload-youtube`` writes it at B8). ``sync`` makes, per video: ``videos.list`` over the API key (title, publish
date, length, a ``snapshot``; a Private video is not returned: its row keeps the voice clock's length), two Analytics
``reports.query`` calls with the owner's OAuth (totals: views, average view duration and percentage; the retention
curve by ``elapsedVideoTimeRatio``), then reads the new reports of the Reporting API job ``channel_reach_basic_a1``
(created on the first run; Google fills it within 48 hours, the 30 days before included) into ``yt_reach`` and
stores one ``yt_analytics`` row with impressions and CTR summed over the days of the same range as the views
(the days found and the job's creation are kept with it). A failed or empty Analytics answer stores no row, so the
last good one stays; a token failure midway ends the run with what was read (``stopped``). ``dry_run`` reads only
the folders.

``report`` reads each video's latest snapshot: hook loss (points of the audience lost in the first 30 s, the whole
video when shorter), the 5 steepest drops (points per second between two curve points), the middle slope (points
lost per minute from 0:30 to 90 % of the runtime). Each drop is mapped to the voice line (``id``, ``beat``, ``part``)
under its middle on the Video's final voice clock: ``video.json paths.vo.<language>``, else
``plates/vo-<language>.json`` (``lines[].start/end`` plus ``offset_s``); a wordless Video maps to the shots of
``episode.json``. No good or bad thresholds: every number is set against the same numbers of the ``band`` (10)
own videos of the same Format published last before it (R14-01): their median, and this video's rank among them,
1 = best. Each video shows its newest snapshot that holds data.
"""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import median

from cf.research import env, ingest, quota, youtube, ytanalytics, ytauth
from cf.research.kinds import video_kind
from cf.research.store import Store, local_root, now_iso, person

HOOK_S = 30.0
MIDDLE_END = 0.9  # the middle slope stops at 90 % of the runtime (end screen, outro)
TOP_DROPS = 5
BAND = 10
REPORT_PAGES = 20
TOTALS = "views,averageViewDuration,averageViewPercentage"
RETENTION = "audienceWatchRatio,relativeRetentionPerformance"
# metric -> True when higher is better (for the rank inside the band; no threshold anywhere)
BAND_METRICS = {"views": True, "avg_view_pct": True, "impressions_ctr": True, "relative_at_hook": True,
                "hook_loss_pts": False, "middle_slope_pts_per_min": False}


class OwnYouTubeError(Exception):
    """An own-video request that cannot be carried out; the message says why."""


# --- Video folders and the voice clock ----------------------------------------------

@dataclass(frozen=True)
class OwnVideo:
    slug: str
    video_id: str
    format_id: str | None
    language: str
    dir: str


@dataclass(frozen=True)
class Segment:
    id: str
    start: float
    end: float
    beat: str | None = None
    part: str | None = None
    text: str | None = None


@dataclass(frozen=True)
class Clock:
    source: str  # path inside the Video folder
    kind: str  # vo: voice lines; shot: episode shots
    segments: list[Segment]
    duration: float | None = None


def _json(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def videos_dir(root: Path | None = None) -> Path:
    return Path(root or local_root()) / "videos"


def own_videos(root: Path | None = None) -> list[OwnVideo]:
    """Video folders under ``<root>/videos`` (default: the local root) with ``video.json youtube.video_id``."""
    base = videos_dir(root)
    out = []
    for d in sorted(base.iterdir()) if base.is_dir() else []:
        meta = _json(d / "video.json")
        if not isinstance(meta, dict):
            continue
        vid = (meta.get("youtube") or {}).get("video_id") if isinstance(meta.get("youtube"), dict) else None
        if isinstance(vid, str) and vid.strip():
            out.append(OwnVideo(d.name, vid.strip(), meta.get("format"), meta.get("language") or "en", str(d)))
    return out


def _num(v) -> float | None:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def voice_clock(video_dir: str | Path, language: str = "en") -> Clock | None:
    """The final voice clock of a Video (module docstring), or None when it has none."""
    d = Path(video_dir)
    meta = _json(d / "video.json") or {}
    vo = (meta.get("paths") or {}).get("vo") if isinstance(meta.get("paths"), dict) else None
    named = vo.get(language) if isinstance(vo, dict) else vo
    for rel in [r for r in (named, f"plates/vo-{language}.json") if isinstance(r, str)]:
        data = _json(d / rel)
        if not isinstance(data, dict) or not isinstance(data.get("lines"), list):
            continue
        off = _num(data.get("offset_s")) or 0.0
        segs = [Segment(str(l["id"]), round(l["start"] + off, 3), round(l["end"] + off, 3), l.get("beat"),
                        l.get("part"), l.get("text"))
                for l in data["lines"] if isinstance(l, dict) and l.get("id") is not None
                and _num(l.get("start")) is not None and _num(l.get("end")) is not None]
        if segs:
            return Clock(rel, "vo", segs, _num(data.get("duration")))
    ep = _json(d / "episode.json")
    if isinstance(ep, dict) and isinstance(ep.get("shots"), list):
        fps = _num(ep.get("fps")) or _num(meta.get("fps")) or 30.0
        t, segs = 0.0, []
        for s in ep["shots"]:
            frames = _num(s.get("frames")) if isinstance(s, dict) else None
            if frames is None:
                return None
            segs.append(Segment(str(s.get("id")), round(t, 3), round(t + frames / fps, 3)))
            t += frames / fps
        if segs:
            return Clock("episode.json", "shot", segs, round(t, 3))
    return None


def locate(clock: Clock | None, t0: float, t1: float) -> dict | None:
    """The segment under the middle of ``[t0, t1]``, else the one before the pause it falls in."""
    if clock is None or not clock.segments:
        return None
    mid = (t0 + t1) / 2
    segs = clock.segments

    def out(s: Segment, where: str, **extra) -> dict:
        text = (s.text or "")[:80] or None
        return {"id": s.id, "beat": s.beat, "part": s.part, "text": text, "kind": clock.kind, "where": where,
                **extra}
    for s in segs:
        if s.start <= mid <= s.end:
            return out(s, "in")
    before = [i for i, s in enumerate(segs) if s.end < mid]
    if not before:
        return out(segs[0], "before the first line")
    i = before[-1]
    if i == len(segs) - 1:
        return out(segs[i], "after the last line")
    return out(segs[i], "pause after", next=segs[i + 1].id)


# --- retention maths ------------------------------------------------------------------

def _points(curve: list) -> list[tuple[float, float, float | None]]:
    pts = []
    for p in curve or []:
        if isinstance(p, dict):
            x, a, r = p.get("elapsedVideoTimeRatio"), p.get("audienceWatchRatio"), p.get("relativeRetentionPerformance")
        else:
            x, a, r = (list(p) + [None, None, None])[:3]
        if _num(x) is not None and _num(a) is not None:
            pts.append((float(x), float(a), _num(r)))
    return sorted(pts)


def _interp(pts: list[tuple[float, float]], t: float) -> float | None:
    if not pts:
        return None
    if t <= pts[0][0]:
        return pts[0][1]
    for (t0, v0), (t1, v1) in zip(pts, pts[1:]):
        if t0 <= t <= t1:
            return v0 if t1 == t0 else v0 + (v1 - v0) * (t - t0) / (t1 - t0)
    return pts[-1][1]


def curve_stats(curve: list, duration_s: float | None, hook_s: float = HOOK_S) -> dict | None:
    """Hook loss, the steepest drops and the middle slope of a retention curve (module docstring); points are
    ``audienceWatchRatio`` × 100. None without a curve or a length."""
    pts = _points(curve)
    if not pts or not duration_s:
        return None
    dur = float(duration_s)
    ta = [(x * dur, a) for x, a, _ in pts]
    tr = [(x * dur, r) for x, _, r in pts if r is not None]
    hook_w = min(hook_s, dur)
    start, at_hook = pts[0][1], _interp(ta, hook_w)
    drops = []
    for (x0, a0, _), (x1, a1, _) in zip(pts, pts[1:]):
        span = (x1 - x0) * dur
        lost = a0 - a1
        if lost > 0 and span > 0:
            drops.append({"from_s": round(x0 * dur, 1), "to_s": round(x1 * dur, 1), "lost_pts": round(lost * 100, 2),
                          "pts_per_s": round(lost * 100 / span, 3)})
    drops.sort(key=lambda d: (-d["pts_per_s"], d["from_s"]))
    end = MIDDLE_END * dur
    slope = per10 = None
    if end > hook_w:
        a_end = _interp(ta, end)
        slope = round((at_hook - a_end) * 100 / ((end - hook_w) / 60), 2)
        per10 = round((at_hook - a_end) * 100 / ((end - hook_w) / dur * 10), 2)
    rels = [r for _, r in tr]
    return {"duration_s": dur, "points": len(pts), "start": start, "end": pts[-1][1], "hook_window_s": hook_w,
            "at_hook": at_hook, "hook_loss_pts": round((start - at_hook) * 100, 2),
            "relative_at_hook": None if not tr else round(_interp(tr, hook_w), 3),
            "relative_median": None if not rels else round(median(rels), 3),
            "drops": drops[:TOP_DROPS], "middle_slope_pts_per_min": slope, "middle_slope_pts_per_10pct": per10}


# --- sync -----------------------------------------------------------------------------

@dataclass(frozen=True)
class YtSyncResult:
    taken_at: str | None
    videos: int
    with_retention: int = 0
    reach_reports: int = 0
    reach_job: str | None = None
    reach_job_created: bool = False
    calls: dict[str, int] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    stopped: str | None = None
    dry_run: bool = False
    planned: dict | None = None

    def to_dict(self) -> dict:
        return asdict(self)


def _plan(vids: list[OwnVideo]) -> dict:
    n = len(vids)
    token = env.yt_token_path()
    return {
        "videos": [{"slug": v.slug, "video_id": v.video_id, "format": v.format_id, "language": v.language,
                    "clock": (c.source if (c := voice_clock(v.dir, v.language)) else None), "dir": v.dir}
                   for v in vids],
        "calls": {"videos.list": math.ceil(n / youtube.MAX_IDS), "yta.query": 2 * n, "ytr.jobs.list": 1,
                  "ytr.reports.list": 1, "ytr.download": "one per new daily report"},
        "token": {"path": str(token), "present": bool(ytauth.refresh_token())},
        "api_key": bool(env.api_key()),
    }


def _date(ts: str | None) -> str | None:
    return (ts or "")[:10] or None


def sync(store: Store, *, root: Path | None = None, dry_run: bool = False, since: str | None = None,
         data_transport: youtube.Transport | None = None, transport: ytanalytics.Transport | None = None,
         now: datetime | None = None) -> YtSyncResult:
    """Store one Analytics snapshot of every own video (module docstring). ``since`` (YYYY-MM-DD) replaces the
    publish date as the start of the Analytics range. Raises ``ytauth.AuthError`` before any call without a token,
    ``QuotaExceeded`` when the plan does not fit; a refusal midway stops with ``stopped`` and keeps what was read."""
    vids = own_videos(root)
    if not vids:
        raise OwnYouTubeError(f"no Video folder under {videos_dir(root)} has video.json youtube.video_id "
                              "(written by /upload-youtube at B8)")
    if dry_run:
        return YtSyncResult(None, len(vids), dry_run=True, planned=_plan(vids))
    if transport is None:
        ytauth.access_token()
    plan = {"videos.list": math.ceil(len(vids) / youtube.MAX_IDS), "yta.query": 2 * len(vids),
            "ytr.jobs.list": 1, "ytr.reports.list": 1}
    quota.check(store, plan, now=now)
    now = now or datetime.now(timezone.utc)
    ts, today = now_iso(now), now.date().isoformat()
    calls: dict[str, int] = {}
    errors: list[str] = []
    notes: list[str] = []

    def count(method: str) -> None:
        calls[method] = calls.get(method, 0) + 1

    clocks = {v.video_id: voice_clock(v.dir, v.language) for v in vids}
    stopped = None
    reach = (None, False, 0, None)
    with_ret = 0
    try:
        _videos(store, vids, clocks, data_transport, ts, errors, count)
        reach = _reach(store, transport, ts, errors, notes, count)
        for v in vids:
            with_ret += _snapshot(store, v, since, today, ts, transport, errors, count, reach[3])
    except quota.QuotaExceeded as exc:
        stopped = str(exc)
    except ytauth.AuthError as exc:
        stopped = f"OAuth: {exc}"
    return YtSyncResult(ts, len(vids), with_ret, reach[2], reach[0], reach[1], calls, errors, notes, stopped)


def _videos(store, vids, clocks, data_transport, ts, errors, count) -> None:
    by_id = {v.video_id: v for v in vids}
    got: set[str] = set()
    ids = list(by_id)
    for i in range(0, len(ids), youtube.MAX_IDS):
        chunk = ids[i:i + youtube.MAX_IDS]
        try:
            count("videos.list")
            payload = youtube.videos_list(store, chunk, transport=data_transport)
        except youtube.YouTubeError as exc:
            errors.append(f"videos.list: {exc}")
            continue
        with store.transaction() as c:
            for item in payload.get("items") or []:
                sn = item.get("snippet") or {}
                cid = ingest._channel_id(c, sn["channelId"], sn.get("channelTitle"))
                ingest.upsert_video(c, {**ingest.video_row(item), "fetched_at": ts}, cid, 1)
                got.add(item["id"])
        ingest.ingest_snapshots(store, payload, taken_at=ts)
    with store.transaction() as c:
        for vid in ids:
            dur = clocks[vid].duration if clocks.get(vid) else None
            if vid in got:
                if dur:  # a length the Data API lacks (still processing) comes from the clock
                    c.execute("UPDATE video SET duration_s = COALESCE(duration_s, ?) WHERE platform = 'youtube' "
                              "AND external_id = ?", (dur, vid))
                continue
            errors.append(f"videos.list: {vid} ({by_id[vid].slug}) not returned (Private or removed): no title, "
                          "date or length from the Data API; the length comes from the voice clock")
            row = {"platform": "youtube", "external_id": vid, "url": ingest.video_url(vid), "fetched_at": ts}
            if dur:
                row.update(duration_s=dur, kind=video_kind(dur))
            ingest.upsert_video(c, row, None, 1)


def _reach(store, transport, ts, errors, notes, count) -> tuple[str | None, bool, int, str | None]:
    """Read the new reports of the reach job into ``yt_reach``; create the job when there is none. Returns the job
    id, whether it was created now, the reports read and the job's creation time."""
    try:
        job, token = None, None
        for _ in range(REPORT_PAGES):
            count("ytr.jobs.list")
            page = ytanalytics.jobs_list(store, page_token=token, transport=transport)
            job = next((j for j in page.get("jobs") or [] if j.get("reportTypeId") == ytanalytics.REACH_REPORT), None)
            token = page.get("nextPageToken")
            if job is not None or not token:
                break
        if job is None:
            count("ytr.jobs.create")
            job = ytanalytics.job_create(store, transport=transport)
            notes.append(f"created the Reporting API job {ytanalytics.REACH_REPORT} ({job.get('id')}): YouTube makes "
                         "its first reports within 48 hours, the 30 days before today included; impressions and "
                         "CTR stay empty until then")
            return job.get("id"), True, 0, job.get("createTime") or ts
        seen = {r["report_id"] for r in store.query("SELECT report_id FROM yt_report")}
        reports, token = [], None
        for _ in range(REPORT_PAGES):
            count("ytr.reports.list")
            page = ytanalytics.reports_list(store, job["id"], page_token=token, transport=transport)
            reports += page.get("reports") or []
            token = page.get("nextPageToken")
            if not token:
                break
        new = sorted((r for r in reports if r.get("id") not in seen and r.get("downloadUrl")),
                     key=lambda r: r.get("createTime") or "")
        for r in new:
            count("ytr.download")
            rows = ytanalytics.parse_reach_csv(ytanalytics.download(store, r["downloadUrl"], transport=transport))
            with store.transaction() as c:
                for x in rows:
                    c.execute("INSERT INTO yt_reach (video_external_id, day, impressions, ctr, ctr_raw, ctr_scale, "
                              "report_id, report_created) VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT "
                              "(video_external_id, day) DO UPDATE SET impressions = excluded.impressions, "
                              "ctr = excluded.ctr, ctr_raw = excluded.ctr_raw, ctr_scale = excluded.ctr_scale, "
                              "report_id = excluded.report_id, report_created = excluded.report_created WHERE "
                              "COALESCE(excluded.report_created, '') >= COALESCE(yt_reach.report_created, '')",
                              (x["video_id"], x["day"], x["impressions"], x["ctr"], x["ctr_raw"], x["ctr_scale"],
                               r["id"], r.get("createTime")))
                c.execute("INSERT OR IGNORE INTO yt_report (report_id, job_id, start_time, create_time, read_at) "
                          "VALUES (?, ?, ?, ?, ?)", (r["id"], job["id"], r.get("startTime"), r.get("createTime"), ts))
        return job["id"], False, len(new), job.get("createTime")
    except ytanalytics.AnalyticsError as exc:
        errors.append(f"reach: {exc}")
        return None, False, 0, None


def _snapshot(store, v: OwnVideo, since, today, ts, transport, errors, count, job_created: str | None) -> int:
    row = store.one("SELECT id, published_at FROM video WHERE platform = 'youtube' AND external_id = ?",
                    (v.video_id,))
    start = since or _date(row["published_at"]) or (datetime.fromisoformat(today) - timedelta(days=365)).date().isoformat()
    tot: dict = {}
    curve: list = []
    flt = f"video=={v.video_id}"
    try:
        count("yta.query")
        got = ytanalytics.table(ytanalytics.query(store, start=start, end=today, metrics=TOTALS, filters=flt,
                                                  transport=transport))
        tot = got[0] if got else {}
        count("yta.query")
        ret = ytanalytics.table(ytanalytics.query(store, start=start, end=today, metrics=RETENTION,
                                                  dimensions="elapsedVideoTimeRatio", filters=flt,
                                                  transport=transport))
        curve = [[r.get("elapsedVideoTimeRatio"), r.get("audienceWatchRatio"), r.get("relativeRetentionPerformance")]
                 for r in ret]
    except ytanalytics.AnalyticsError as exc:  # no row: the last good snapshot stays the newest with data
        errors.append(f"{v.slug}: {exc}; no snapshot stored")
        return 0
    if not tot and not curve:
        errors.append(f"{v.slug}: no Analytics rows yet (data comes 48-72 h after views; a Private video has none); "
                      "no snapshot stored")
        return 0
    reach = store.one("SELECT SUM(impressions) AS imp, SUM(impressions * ctr) AS clicks, "
                      "SUM(CASE WHEN ctr IS NOT NULL THEN impressions END) AS imp_ctr, MIN(day) AS d0, MAX(day) AS d1, "
                      "GROUP_CONCAT(DISTINCT ctr_scale) AS scales "
                      "FROM yt_reach WHERE video_external_id = ? AND day BETWEEN ? AND ?", (v.video_id, start, today))
    ctr = reach["clicks"] / reach["imp_ctr"] if reach["imp_ctr"] else None
    scales = sorted(set((reach["scales"] or "").split(",")) - {""})
    scale = None if not scales else scales[0] if len(scales) == 1 else "mixed"

    def f(x):
        return None if x is None else float(x)
    with store.transaction() as c:
        c.execute("INSERT INTO yt_analytics (video_id, taken_at, owner, slug, format_id, start_date, end_date, views, "
                  "avg_view_s, avg_view_pct, impressions, impressions_ctr, reach_from, reach_to, reach_job_created, "
                  "ctr_scale, retention) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                  "ON CONFLICT (video_id, taken_at) DO UPDATE SET "
                  "views = excluded.views, avg_view_s = excluded.avg_view_s, avg_view_pct = excluded.avg_view_pct, "
                  "impressions = excluded.impressions, impressions_ctr = excluded.impressions_ctr, "
                  "reach_from = excluded.reach_from, reach_to = excluded.reach_to, "
                  "reach_job_created = excluded.reach_job_created, ctr_scale = excluded.ctr_scale, "
                  "retention = excluded.retention",
                  (row["id"], ts, person(), v.slug, v.format_id, start, today,
                   None if tot.get("views") is None else int(tot["views"]), f(tot.get("averageViewDuration")),
                   f(tot.get("averageViewPercentage")), reach["imp"], ctr, reach["d0"], reach["d1"], job_created,
                   scale, json.dumps(curve)))
    return 1 if curve else 0


# --- report ---------------------------------------------------------------------------

@dataclass(frozen=True)
class YtVideo:
    video_id: str
    slug: str | None
    title: str | None
    url: str | None
    format_id: str | None
    published: str | None
    taken_at: str
    age_days: float | None
    duration_s: float | None
    views: int | None
    avg_view_s: float | None
    avg_view_pct: float | None
    impressions: int | None
    impressions_ctr: float | None
    clock: str | None
    hook_window_s: float | None = None
    hook_loss_pts: float | None = None
    relative_at_hook: float | None = None
    middle_slope_pts_per_min: float | None = None
    drops: list[dict] = field(default_factory=list)
    band: dict[str, dict] = field(default_factory=dict)
    reach_from: str | None = None  # the days the impressions and CTR cover (inside the views' range)
    reach_to: str | None = None
    reach_job_created: str | None = None
    reach_covers_from: str | None = None  # 30 days before the job's creation: no reach data before this day
    ctr_scale: str | None = None  # how the reach CSV's CTR was read: ratio, percent, mixed

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class YtReport:
    videos: list[YtVideo]
    band_size: int
    metrics: dict[str, str]

    def to_dict(self) -> dict:
        return asdict(self)


def _age(published: str | None, taken: str) -> float | None:
    if not published:
        return None
    p = datetime.fromisoformat(published.replace("Z", "+00:00"))
    t = datetime.fromisoformat(taken.replace("Z", "+00:00"))
    return round((t - p).total_seconds() / 86400, 1)


def _covers(job_created: str | None) -> str | None:
    """The first day reach data can exist: 30 days before the Reporting job was created."""
    if not job_created:
        return None
    return (datetime.fromisoformat(job_created.replace("Z", "+00:00")) - timedelta(days=30)).date().isoformat()


def _band(me: YtVideo, others: list[YtVideo]) -> dict[str, dict]:
    out = {}
    for m, higher in BAND_METRICS.items():
        vals = [getattr(o, m) for o in others if getattr(o, m) is not None]
        mine = getattr(me, m)
        rank = of = None
        if mine is not None:
            pool = sorted(vals + [mine], reverse=higher)
            rank, of = pool.index(mine) + 1, len(pool)
        out[m] = {"n": len(vals), "median": None if not vals else round(float(median(vals)), 4),
                  "rank": rank, "of": of, "higher_is_better": higher}
    return out


def report(store: Store, *, format_id: str | None = None, root: Path | None = None, band: int = BAND) -> YtReport:
    """The latest snapshot of every own YouTube video, newest first, with its retention numbers, drops on the voice
    clock and the band of the last ``band`` own videos of its Format. ``format_id`` keeps one Format."""
    rows = store.query(
        "SELECT a.*, v.external_id, v.title, v.url, v.published_at, v.duration_s FROM yt_analytics a "
        "JOIN video v ON v.id = a.video_id WHERE a.id = (SELECT id FROM yt_analytics WHERE video_id = a.video_id "
        "AND (views IS NOT NULL OR retention != '[]') ORDER BY taken_at DESC LIMIT 1)")
    folders = {v.video_id: v for v in own_videos(root)}
    vids = []
    for r in rows:
        f = folders.get(r["external_id"])
        clock = voice_clock(f.dir, f.language) if f else None
        dur = r["duration_s"] or (clock.duration if clock else None)
        s = curve_stats(json.loads(r["retention"] or "[]"), dur) or {}
        drops = [{**d, "line": locate(clock, d["from_s"], d["to_s"])} for d in s.get("drops") or []]
        vids.append(YtVideo(r["external_id"], r["slug"], r["title"], r["url"], r["format_id"],
                            _date(r["published_at"]), r["taken_at"], _age(r["published_at"], r["taken_at"]), dur,
                            r["views"], r["avg_view_s"], r["avg_view_pct"], r["impressions"], r["impressions_ctr"],
                            clock.source if clock else None, s.get("hook_window_s"), s.get("hook_loss_pts"),
                            s.get("relative_at_hook"), s.get("middle_slope_pts_per_min"), drops,
                            reach_from=r["reach_from"], reach_to=r["reach_to"],
                            reach_job_created=r["reach_job_created"], reach_covers_from=_covers(r["reach_job_created"]),
                            ctr_scale=r["ctr_scale"]))
    vids.sort(key=lambda v: v.published or "", reverse=True)  # newest first, unknown dates last
    out = []
    for v in vids:
        others = [o for o in vids if o is not v and v.format_id and o.format_id == v.format_id
                  and v.published and o.published and o.published < v.published][:band]  # newest first
        out.append(YtVideo(**{**asdict(v), "band": _band(v, others)}))
    if format_id is not None:
        out = [v for v in out if v.format_id == format_id]
    return YtReport(out, band, {m: "higher is better" if h else "lower is better" for m, h in BAND_METRICS.items()})
