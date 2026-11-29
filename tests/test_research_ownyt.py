"""Own YouTube videos with Analytics: the V11 tables, Video folders with ``video.json youtube.video_id``, the voice
clock, the retention maths, the Reporting API reach rows, sync and report over fake transports, and the CLI.
No network."""

import contextlib
import io
import json
import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from cf.research import cli, ownyt, quota, ytanalytics, ytauth
from cf.research import store as st

FIX = Path(__file__).parent / "fixtures" / "research" / "yt"
NOW = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)
A, B, C, D = "AAAAAAAAAA1", "BBBBBBBBBB2", "CCCCCCCCCC3", "DDDDDDDDDD4"


def fx(name: str):
    p = FIX / name
    return json.loads(p.read_text()) if p.suffix == ".json" else p.read_text()


VO = {"voice": "narrator", "duration": 100.0, "offset_s": 0.0, "lines": [
    {"id": "l01", "text": "Opening line.", "start": 0.5, "end": 20.0, "beat": "0.1", "part": "intro"},
    {"id": "l02", "text": "Second line.", "start": 20.5, "end": 44.2, "beat": "1.1", "part": "intro"},
    {"id": "l03", "text": "The rule line.", "start": 44.6, "end": 70.0, "beat": "2.1", "part": "rule"},
    {"id": "l04", "text": "Closing line.", "start": 70.5, "end": 90.0, "beat": "3.1", "part": "close"}]}


def write_video(root: Path, slug: str, vid: str | None, fmt: str = "game-mechanics-short", vo: str | None = "paths",
                lang: str = "en") -> Path:
    d = root / "videos" / slug
    (d / "plates").mkdir(parents=True)
    meta = {"schema": "cf-video/1", "slug": slug, "format": fmt, "language": lang}
    if vid:
        meta["youtube"] = {"video_id": vid}
    if vo == "paths":
        meta["paths"] = {"vo": {lang: f"plates/vo-{lang}-final.json", "v1": {lang: "plates/vo-old.json"}}}
        (d / "plates" / f"vo-{lang}-final.json").write_text(json.dumps(VO))
        (d / "plates" / "vo-old.json").write_text(json.dumps({"lines": [{"id": "old", "start": 0, "end": 99}]}))
    elif vo == "plain":
        (d / "plates" / f"vo-{lang}.json").write_text(json.dumps(VO))
    elif vo == "episode":
        (d / "episode.json").write_text(json.dumps({"fps": 30, "shots": [
            {"id": "s01", "frames": 300}, {"id": "s02", "frames": 1200}, {"id": "s03", "frames": 1500}]}))
    (d / "video.json").write_text(json.dumps(meta))
    return d


def video_item(vid: str, published: str, seconds: int = 100) -> dict:
    return {"id": vid, "snippet": {"channelId": "UCown", "channelTitle": "Own", "title": f"video {vid}",
                                   "publishedAt": published},
            "contentDetails": {"duration": f"PT{seconds // 60}M{seconds % 60}S"},
            "statistics": {"viewCount": "1000", "likeCount": "10", "commentCount": "3"}}


class FakeData:
    """``videos.list`` over the API key: returns the items it knows (a private video is absent)."""

    def __init__(self, items: dict[str, dict]):
        self.items = items
        self.calls: list[tuple[str, dict]] = []

    def __call__(self, method, params):
        self.calls.append((method, params))
        assert method == "videos.list"
        return {"items": [self.items[i] for i in params["id"].split(",") if i in self.items]}


class FakeYTA:
    """Analytics ``reports.query`` and the Reporting API: ``views[video_id]`` varies the totals."""

    def __init__(self, views: dict[str, int] | None = None, jobs: dict | None = None):
        self.views = views or {}
        self.jobs = jobs if jobs is not None else fx("jobs.json")
        self.calls: list[tuple[str, dict]] = []

    def __call__(self, method, params):
        self.calls.append((method, dict(params or {})))
        if method == "yta.query":
            vid = params["filters"].split("==", 1)[1]
            if params.get("dimensions") == "elapsedVideoTimeRatio":
                return fx("retention.json")
            t = fx("totals.json")
            t["rows"][0][0] = self.views.get(vid, t["rows"][0][0])
            return t
        if method == "ytr.jobs.list":
            return self.jobs
        if method == "ytr.jobs.create":
            return {"id": "job-new", "reportTypeId": params["reportTypeId"], "name": params["name"]}
        if method == "ytr.reports.list":
            return fx("reports.json") if params["jobId"] == "job-reach-1" else {}
        if method == "ytr.download":
            return fx(f"reach-{params['url'].rsplit('/', 1)[1].split('?')[0]}.csv")
        raise AssertionError(method)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "local"
        self.store = st.open_store(Path(self.tmp.name) / "factory.db", create=True)
        self.env = mock.patch.dict(os.environ, {"CF_LOCAL_ROOT": str(self.root), "CF_PERSON": "tester"})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.store.close()
        self.tmp.cleanup()


class SchemaTest(Base):
    def test_v11_adds_the_youtube_analytics_and_comment_tables(self):
        self.assertEqual(st.SCHEMA_VERSION, 11)
        for t in ("yt_analytics", "yt_reach", "yt_report", "comment"):
            self.assertIn(t, self.store.tables())


class FoldersTest(Base):
    def test_own_videos_are_the_folders_with_a_youtube_video_id(self):
        write_video(self.root, "duke-mirror", A)
        write_video(self.root, "not-uploaded", None)
        (self.root / "videos" / "broken").mkdir(parents=True)
        (self.root / "videos" / "broken" / "video.json").write_text("{not json")
        got = ownyt.own_videos()
        self.assertEqual([(v.slug, v.video_id, v.format_id, v.language) for v in got],
                         [("duke-mirror", A, "game-mechanics-short", "en")])

    def test_the_voice_clock_is_paths_vo_of_the_language_then_plates_then_episode_shots(self):
        d = write_video(self.root, "a", A, vo="paths")
        c = ownyt.voice_clock(d, "en")
        self.assertEqual((c.source, c.kind, [s.id for s in c.segments]),
                         ("plates/vo-en-final.json", "vo", ["l01", "l02", "l03", "l04"]))
        d = write_video(self.root, "b", B, vo="plain")
        self.assertEqual(ownyt.voice_clock(d, "en").source, "plates/vo-en.json")
        d = write_video(self.root, "c", C, vo="episode")
        c = ownyt.voice_clock(d, "en")
        self.assertEqual((c.kind, [(s.id, s.start, s.end) for s in c.segments]),
                         ("shot", [("s01", 0.0, 10.0), ("s02", 10.0, 50.0), ("s03", 50.0, 100.0)]))
        self.assertIsNone(ownyt.voice_clock(write_video(self.root, "d", D, vo=None), "en"))

    def test_the_clock_offset_moves_every_line(self):
        d = write_video(self.root, "a", A, vo="plain")
        (d / "plates" / "vo-en.json").write_text(json.dumps({**VO, "offset_s": 0.15}))
        self.assertEqual(ownyt.voice_clock(d, "en").segments[0].start, 0.65)


class RetentionTest(unittest.TestCase):
    def curve(self):
        return ytanalytics.table(fx("retention.json"))

    def test_hook_loss_drops_and_middle_slope(self):
        s = ownyt.curve_stats(self.curve(), 100.0)
        self.assertEqual(s["hook_window_s"], 30.0)
        self.assertAlmostEqual(s["start"], 1.0)
        self.assertAlmostEqual(s["at_hook"], 0.71)
        self.assertAlmostEqual(s["hook_loss_pts"], 29.0)
        drops = s["drops"]
        self.assertEqual(len(drops), 5)
        self.assertEqual([(d["from_s"], d["to_s"]) for d in drops[:2]], [(45.0, 46.0), (95.0, 96.0)])
        self.assertAlmostEqual(drops[0]["lost_pts"], 8.0)
        # 0:30 → 90 s: 59 steps of 0.002 and the cliff of 0.08, over 60 s
        self.assertAlmostEqual(s["middle_slope_pts_per_min"], 19.8, places=1)
        self.assertAlmostEqual(s["relative_at_hook"], 0.62)

    def test_a_short_under_30_s_uses_its_whole_length_as_the_hook_window(self):
        s = ownyt.curve_stats(self.curve(), 20.0)
        self.assertEqual(s["hook_window_s"], 20.0)
        self.assertIsNone(s["middle_slope_pts_per_min"])

    def test_no_curve_gives_no_stats(self):
        self.assertIsNone(ownyt.curve_stats([], 100.0))
        self.assertIsNone(ownyt.curve_stats(self.curve(), None))

    def test_a_drop_maps_to_the_line_under_its_middle_or_the_pause_after_one(self):
        segs = [ownyt.Segment(**{k: l.get(k) for k in ("id", "start", "end", "beat", "part", "text")})
                for l in VO["lines"]]
        clock = ownyt.Clock("plates/vo-en.json", "vo", segs)
        self.assertEqual(ownyt.locate(clock, 45.0, 46.0)["id"], "l03")
        self.assertEqual(ownyt.locate(clock, 45.0, 46.0)["beat"], "2.1")
        gap = ownyt.locate(clock, 44.0, 44.8)
        self.assertEqual((gap["id"], gap["where"]), ("l02", "pause after"))
        tail = ownyt.locate(clock, 95.0, 96.0)
        self.assertEqual((tail["id"], tail["where"]), ("l04", "after the last line"))


class ReachTest(unittest.TestCase):
    def test_reach_csv_rows_with_iso_days_and_ctr_as_a_ratio(self):
        rows = ytanalytics.parse_reach_csv(fx("reach-r1.csv"))
        self.assertEqual(rows[0], {"day": "2026-11-20", "video_id": A, "impressions": 1000, "ctr": 0.05,
                                   "ctr_raw": 0.05, "ctr_scale": "ratio"})

    def test_the_ctr_scale_is_decided_once_per_file(self):
        head = "date,channel_id,video_id,video_thumbnail_impressions,video_thumbnail_impressions_ctr\n"
        rows = ytanalytics.parse_reach_csv(head + "20261120,UC,X,10,0.8\n20261121,UC,X,10,4.5\n")
        self.assertEqual([(r["ctr"], r["ctr_raw"], r["ctr_scale"]) for r in rows],
                         [(0.008, 0.8, "percent"), (0.045, 4.5, "percent")])
        rows = ytanalytics.parse_reach_csv(head + "20261120,UC,X,10,0.8\n20261121,UC,X,10,0.045\n")
        self.assertEqual({r["ctr_scale"] for r in rows}, {"ratio"})
        self.assertEqual(rows[0]["ctr"], 0.8)

    def test_merge_says_the_v11_tables_are_not_merged(self):
        from cf.research import merge
        for t in ("yt_analytics", "yt_reach", "yt_report", "comment"):
            self.assertIn(t, merge.__doc__)
            self.assertNotIn(t, merge.TABLES)


class SyncTest(Base):
    def setUp(self):
        super().setUp()
        write_video(self.root, "a", A)
        self.data = FakeData({A: video_item(A, "2026-11-10T10:00:00Z")})
        self.yta = FakeYTA()

    def sync(self, **kw):
        return ownyt.sync(self.store, data_transport=self.data, transport=self.yta, **{"now": NOW, **kw})

    def test_sync_stores_a_snapshot_with_retention_totals_and_reach(self):
        r = self.sync()
        self.assertEqual((r.videos, r.with_retention, r.reach_reports, r.errors), (1, 1, 2, []))
        row = self.store.one("SELECT * FROM yt_analytics")
        self.assertEqual((row["views"], row["avg_view_s"], row["avg_view_pct"], row["slug"], row["format_id"],
                          row["owner"], row["start_date"], row["end_date"]),
                         (1234, 48.0, 47.9, "a", "game-mechanics-short", "tester", "2026-11-10", "2026-11-29"))
        self.assertEqual(row["impressions"], 4000)
        self.assertAlmostEqual(row["impressions_ctr"], (1000 * 0.05 + 3000 * 0.03) / 4000)
        self.assertEqual(len(json.loads(row["retention"])), 100)
        v = self.store.one("SELECT own, duration_s FROM video WHERE external_id = ?", (A,))
        self.assertEqual((v["own"], v["duration_s"]), (1, 100.0))
        # the other channel video in the report is kept by its id
        self.assertEqual(self.store.one("SELECT impressions FROM yt_reach WHERE video_external_id = 'ZZZZZZZZZZ9'")
                         ["impressions"], 50)

    def test_queries_ask_one_video_from_its_publish_day(self):
        self.sync()
        q = [p for m, p in self.yta.calls if m == "yta.query"]
        self.assertEqual({p["filters"] for p in q}, {f"video=={A}"})
        self.assertEqual({p["ids"] for p in q}, {"channel==MINE"})
        ret = next(p for p in q if p.get("dimensions"))
        self.assertEqual(ret["metrics"], "audienceWatchRatio,relativeRetentionPerformance")
        self.assertEqual((ret["startDate"], ret["endDate"]), ("2026-11-10", "2026-11-29"))

    def test_a_second_sync_downloads_no_report_twice(self):
        self.sync()
        r = self.sync(now=datetime(2026, 11, 29, 13, 0, tzinfo=timezone.utc))
        self.assertEqual(r.reach_reports, 0)
        self.assertEqual(sum(1 for m, _ in self.yta.calls if m == "ytr.download"), 2)
        self.assertEqual(self.store.one("SELECT COUNT(*) AS n FROM yt_analytics")["n"], 2)

    def test_a_newer_backfill_report_replaces_the_day(self):
        self.sync()
        later = {"reports": [{"id": "r3", "jobId": "job-reach-1", "startTime": "2026-11-21T08:00:00Z",
                              "createTime": "2026-11-25T10:00:00Z", "downloadUrl": "https://x/reports/r3?alt=media"}]}
        csv = "date,channel_id,video_id,video_thumbnail_impressions,video_thumbnail_impressions_ctr\n" \
              "20261121,UCown,AAAAAAAAAA1,3500,0.04\n"
        yta = self.yta

        def t(method, params):
            if method == "ytr.reports.list":
                return later
            if method == "ytr.download":
                return csv
            return yta(method, params)
        ownyt.sync(self.store, data_transport=self.data, transport=t, now=NOW)
        self.assertEqual(self.store.one("SELECT impressions FROM yt_reach WHERE video_external_id = ? "
                                        "AND day = '2026-11-21'", (A,))["impressions"], 3500)

    def test_the_reach_job_is_created_when_missing(self):
        self.yta.jobs = {"jobs": []}
        r = self.sync()
        create = [p for m, p in self.yta.calls if m == "ytr.jobs.create"]
        self.assertEqual(create, [{"reportTypeId": "channel_reach_basic_a1", "name": "cf-research reach"}])
        self.assertTrue(r.reach_job_created)
        self.assertIn("48", " ".join(r.notes))

    def test_a_private_video_keeps_a_row_and_takes_its_length_from_the_voice_clock(self):
        self.data.items = {}
        r = self.sync()
        self.assertEqual(r.videos, 1)
        self.assertTrue(any("videos.list" in e for e in r.errors))
        self.assertEqual(self.store.one("SELECT duration_s FROM video WHERE external_id = ?", (A,))["duration_s"], 100.0)

    def test_a_failed_query_stores_no_row_and_the_report_keeps_the_last_good_one(self):
        self.sync()

        def failing(m, p):
            if m == "yta.query":
                raise ytanalytics.AnalyticsError("yta.query: HTTP 500: backendError")
            return self.yta(m, p)
        r = ownyt.sync(self.store, data_transport=self.data, transport=failing,
                       now=datetime(2026, 11, 30, 12, tzinfo=timezone.utc))
        self.assertTrue(any("backendError" in e for e in r.errors))
        self.assertFalse(any("no Analytics rows yet" in e for e in r.errors))
        self.assertEqual(self.store.one("SELECT COUNT(*) AS n FROM yt_analytics")["n"], 1)
        v = ownyt.report(self.store).videos[0]
        self.assertEqual((v.views, v.hook_loss_pts, v.taken_at), (1234, 29.0, "2026-11-29T12:00:00Z"))

    def test_the_report_skips_a_newer_row_without_data(self):
        self.sync()
        vid = self.store.one("SELECT id FROM video WHERE external_id = ?", (A,))["id"]
        with self.store.transaction() as c:
            c.execute("INSERT INTO yt_analytics (video_id, taken_at, retention) VALUES (?, '2026-12-01T00:00:00Z', "
                      "'[]')", (vid,))
        self.assertEqual(ownyt.report(self.store).videos[0].taken_at, "2026-11-29T12:00:00Z")

    def test_impressions_cover_the_views_window_and_say_which_days(self):
        self.sync(since="2026-11-21")
        row = self.store.one("SELECT impressions, impressions_ctr, reach_from, reach_to, reach_job_created, ctr_scale "
                             "FROM yt_analytics")
        self.assertEqual((row["impressions"], row["reach_from"], row["reach_to"]), (3000, "2026-11-21", "2026-11-21"))
        self.assertAlmostEqual(row["impressions_ctr"], 0.03)
        self.assertEqual((row["reach_job_created"], row["ctr_scale"]), ("2026-11-01T10:00:00Z", "ratio"))
        v = ownyt.report(self.store).videos[0]
        self.assertEqual((v.reach_from, v.reach_to, v.ctr_scale), ("2026-11-21", "2026-11-21", "ratio"))
        self.assertEqual(v.reach_covers_from, "2026-10-02")  # 30 days before the job's creation

    def test_jobs_are_read_page_by_page(self):
        pages = {None: {"jobs": [{"id": "x", "reportTypeId": "channel_basic_a2"}], "nextPageToken": "P2"},
                 "P2": fx("jobs.json")}
        yta = self.yta

        def t(m, p):
            if m == "ytr.jobs.list":
                return pages[p.get("pageToken")]
            return yta(m, p)
        r = ownyt.sync(self.store, data_transport=self.data, transport=t, now=NOW)
        self.assertEqual((r.reach_job, r.reach_job_created, r.reach_reports), ("job-reach-1", False, 2))

    def test_an_auth_failure_midway_ends_with_the_partial_result(self):
        yta = self.yta

        def t(m, p):
            if m == "ytr.download":
                raise ytauth.AuthError("token endpoint: HTTP 400: invalid_grant; run yt-auth")
            return yta(m, p)
        r = ownyt.sync(self.store, data_transport=self.data, transport=t, now=NOW)
        self.assertIn("invalid_grant", r.stopped)
        self.assertEqual(r.calls["videos.list"], 1)
        self.assertIsNotNone(self.store.one("SELECT id FROM video WHERE external_id = ?", (A,)))

    def test_calls_are_charged_to_the_analytics_bucket(self):
        self.sync()
        used = {m.method: m.calls for m in quota.usage(self.store, now=NOW).by_method}
        self.assertEqual(used["yta.query"], 2)
        self.assertEqual(used["ytr.download"], 2)
        self.assertEqual(quota.cost("yta.query"), ("analytics", 1))

    def test_dry_run_calls_nothing_and_lists_the_plan(self):
        def boom(*a):
            raise AssertionError("no call in a dry run")
        r = ownyt.sync(self.store, dry_run=True, data_transport=boom, transport=boom, now=NOW)
        self.assertTrue(r.dry_run)
        self.assertEqual(r.planned["videos"][0]["video_id"], A)
        self.assertEqual(r.planned["videos"][0]["clock"], "plates/vo-en-final.json")
        self.assertEqual(r.planned["calls"]["yta.query"], 2)
        self.assertEqual(self.store.one("SELECT COUNT(*) AS n FROM yt_analytics")["n"], 0)

    def test_no_token_stops_before_any_call(self):
        with mock.patch.dict(os.environ, {"CF_YT_TOKEN_FILE": str(Path(self.tmp.name) / "none.env")}):
            os.environ.pop(ytauth.REFRESH_VAR, None)
            with self.assertRaises(ytauth.AuthError) as cm:
                ownyt.sync(self.store, data_transport=self.data, now=NOW)
        self.assertIn("yt-auth", str(cm.exception))
        self.assertEqual(self.data.calls, [])

    def test_no_video_folder_with_an_id_is_an_error(self):
        empty = Path(self.tmp.name) / "empty"
        with self.assertRaises(ownyt.OwnYouTubeError):
            ownyt.sync(self.store, root=empty, data_transport=self.data, transport=self.yta, now=NOW)


class ReportTest(Base):
    def setUp(self):
        super().setUp()
        write_video(self.root, "a", A)
        write_video(self.root, "b", B, vo=None)
        write_video(self.root, "c", C, vo=None)
        write_video(self.root, "d", D, fmt="roblox-family", vo=None)
        items = {A: video_item(A, "2026-11-20T10:00:00Z"), B: video_item(B, "2026-11-10T10:00:00Z"),
                 C: video_item(C, "2026-11-01T10:00:00Z"), D: video_item(D, "2026-11-15T10:00:00Z")}
        ownyt.sync(self.store, data_transport=FakeData(items),
                   transport=FakeYTA(views={A: 1234, B: 500, C: 2000, D: 99_999}), now=NOW)

    def test_report_maps_drops_to_voice_lines_and_compares_with_the_same_format(self):
        r = ownyt.report(self.store)
        a = next(v for v in r.videos if v.video_id == A)
        self.assertEqual(a.drops[0]["line"]["id"], "l03")
        self.assertEqual(a.drops[0]["line"]["beat"], "2.1")
        self.assertEqual(a.clock, "plates/vo-en-final.json")
        band = a.band["views"]
        self.assertEqual((band["n"], band["median"], band["rank"], band["of"]), (2, 1250.0, 2, 3))
        self.assertEqual(a.band["hook_loss_pts"]["n"], 2)
        d = next(v for v in r.videos if v.video_id == D)
        self.assertEqual(d.band["views"]["n"], 0)
        self.assertIsNone(d.drops[0]["line"])
        self.assertEqual([v.video_id for v in r.videos], [A, D, B, C])  # newest first

    def test_the_band_holds_only_videos_published_before(self):
        r = ownyt.report(self.store)
        by = {v.video_id: v for v in r.videos}
        self.assertEqual(by[C].band["views"]["n"], 0)  # the oldest of its Format
        self.assertEqual((by[B].band["views"]["n"], by[B].band["views"]["median"]), (1, 2000.0))

    def test_report_keeps_one_format(self):
        r = ownyt.report(self.store, format_id="roblox-family")
        self.assertEqual([v.video_id for v in r.videos], [D])

    def test_the_band_takes_the_last_ten_of_the_format(self):
        r = ownyt.report(self.store, band=1)
        a = next(v for v in r.videos if v.video_id == A)
        self.assertEqual((a.band["views"]["n"], a.band["views"]["median"]), (1, 500.0))  # B, the newest other


class CliTest(Base):
    def run_cli(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main([*argv, "--db", str(self.store.path)])
        return code, out.getvalue()

    def test_own_sync_youtube_dry_run_json(self):
        write_video(self.root, "a", A)
        code, out = self.run_cli("own", "sync", "--platform", "youtube", "--dry-run", "--json")
        self.assertEqual(code, 0)
        got = json.loads(out)
        self.assertTrue(got["dry_run"])
        self.assertEqual(got["planned"]["videos"][0]["slug"], "a")

    def test_own_report_youtube_human(self):
        write_video(self.root, "a", A)
        ownyt.sync(self.store, data_transport=FakeData({A: video_item(A, "2026-11-20T10:00:00Z")}),
                   transport=FakeYTA(), now=NOW)
        code, out = self.run_cli("own", "report", "--platform", "youtube")
        self.assertEqual(code, 0)
        self.assertIn("l03", out)
        self.assertIn("29", out)
        self.assertIn("доля 0–1", out)  # the CTR scale assumed for the reach CSV
        self.assertIn("2026-11-20", out)  # the days the impressions cover


if __name__ == "__main__":
    unittest.main()
