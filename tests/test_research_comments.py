"""Read-only comments: ``commentThreads.list`` over the API key, the ``comment`` rows, the targets (a video, a
Watchlist's top YouTube References, the own Video folders), the heuristic summary of questions and corrections,
and the drafts file. Nothing is ever posted. No network."""

import contextlib
import io
import json
import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from cf.research import cli, comments, quota, youtube
from cf.research import store as st
from cf.research import watchlist as wl

FIX = Path(__file__).parent / "fixtures" / "research" / "yt"
NOW = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)
A, B = "AAAAAAAAAA1", "BBBBBBBBBB2"


def fx(name):
    return json.loads((FIX / name).read_text())


def video_item(vid, published="2026-11-20T10:00:00Z", channel="UCown"):
    return {"id": vid, "snippet": {"channelId": channel, "channelTitle": "C", "title": f"video {vid}",
                                   "publishedAt": published},
            "contentDetails": {"duration": "PT1M40S"},
            "statistics": {"viewCount": "1000", "likeCount": "10", "commentCount": "7"}}


class FakeYT:
    def __init__(self, disabled=()):
        self.disabled = set(disabled)
        self.calls: list[tuple[str, dict]] = []

    def __call__(self, method, params):
        self.calls.append((method, dict(params)))
        if method == "videos.list":
            return {"items": [video_item(i) for i in params["id"].split(",")]}
        assert method == "commentThreads.list"
        if params["videoId"] in self.disabled:
            raise youtube.YouTubeError("commentThreads.list: HTTP 403: comments are disabled (commentsDisabled)")
        if params["videoId"] != A:
            return {"items": []}
        return fx("comments-p2.json") if params.get("pageToken") == "PAGE2" else fx("comments-p1.json")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = st.open_store(Path(self.tmp.name) / "factory.db", create=True)

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()


class ApiTest(Base):
    def test_comment_threads_list_asks_plain_text_100_a_page_and_costs_a_unit(self):
        t = FakeYT()
        youtube.comment_threads_list(self.store, A, transport=t)
        self.assertEqual(t.calls[0], ("commentThreads.list", {
            "part": "snippet", "videoId": A, "maxResults": 100, "order": "relevance", "textFormat": "plainText",
            "pageToken": None}))
        self.assertEqual({m.method: m.units for m in quota.usage(self.store).by_method}, {"commentThreads.list": 1})


class FetchTest(Base):
    def test_fetch_stores_text_likes_and_replies_following_pages(self):
        r = comments.fetch(self.store, [A], pages=2, transport=FakeYT(), now=NOW)
        self.assertEqual((r.threads, r.new, r.errors), (7, 7, []))
        row = self.store.one("SELECT * FROM comment WHERE external_id = 'Ug00004'")
        self.assertEqual((row["likes"], row["reply_count"], row["author"]), (25, 4, "@viewer4"))
        self.assertTrue(row["text"].startswith("Actually"))
        again = comments.fetch(self.store, [A], pages=2, transport=FakeYT(), now=NOW)
        self.assertEqual(again.new, 0)
        self.assertEqual(self.store.one("SELECT COUNT(*) AS n FROM comment")["n"], 7)

    def test_pages_cap_the_calls(self):
        t = FakeYT()
        r = comments.fetch(self.store, [A], pages=1, transport=t, now=NOW)
        self.assertEqual(r.threads, 4)
        self.assertEqual(sum(1 for m, _ in t.calls if m == "commentThreads.list"), 1)

    def test_comments_off_is_noted_and_the_rest_go_on(self):
        r = comments.fetch(self.store, [B, A], pages=2, transport=FakeYT(disabled=[B]), now=NOW)
        self.assertEqual(r.threads, 7)
        self.assertEqual(len(r.errors), 1)
        self.assertIn(B, r.errors[0])

    def test_an_unknown_video_gets_its_row_from_videos_list_first(self):
        t = FakeYT()
        comments.fetch(self.store, [A], pages=1, transport=t, now=NOW)
        self.assertEqual(t.calls[0][0], "videos.list")
        self.assertIsNotNone(self.store.one("SELECT id FROM video WHERE external_id = ?", (A,)))


class ClassifyTest(unittest.TestCase):
    def test_questions_and_corrections_by_marks_and_words(self):
        c = comments.classify
        self.assertEqual(c("What engine did they use?"), {"question"})
        self.assertEqual(c("which engine was it made with"), {"question"})
        self.assertEqual(c("А как сделать такое зеркало"), {"question"})
        self.assertEqual(c("Actually it duplicates the sector."), {"correction"})
        self.assertEqual(c("На самом деле это была версия 1.3d"), {"correction"})
        self.assertEqual(c("Great video"), set())


class SummaryTest(Base):
    def setUp(self):
        super().setUp()
        comments.fetch(self.store, [A], pages=2, transport=FakeYT(), now=NOW)

    def test_repeated_questions_group_and_corrections_rank_by_likes(self):
        s = comments.summary(self.store, [A])
        self.assertTrue(s.heuristic)
        self.assertTrue(s.rules)
        self.assertEqual((s.comments, s.questions, s.corrections), (7, 4, 2))
        top = s.question_groups[0]
        self.assertEqual(top["size"], 3)  # the three "what/which engine ... mirror" questions
        self.assertEqual(top["example"], "What engine did they use for the mirror?")
        self.assertEqual(top["likes"], 16)
        self.assertEqual([c["id"] for c in s.corrections_top], ["Ug00004", "Ug00007"])
        self.assertIn("lc=Ug00004", s.corrections_top[0]["url"])

    def test_drafts_file_lists_groups_and_says_nothing_is_posted(self):
        s = comments.summary(self.store, [A])
        p = comments.write_drafts(s, Path(self.tmp.name) / "drafts.md")
        text = p.read_text()
        self.assertIn("nothing is posted", text.lower())
        self.assertIn("What engine did they use for the mirror?", text)


class TargetTest(Base):
    def test_a_video_id_or_url(self):
        self.assertEqual(comments.targets(self.store, f"https://youtu.be/{A}"), [A])
        self.assertEqual(comments.targets(self.store, A), [A])

    def test_a_watchlist_gives_its_top_youtube_references(self):
        wl.create(self.store, "duke", format_id="game-mechanics-short")
        from cf.research import ingest
        ingest.ingest_channels(self.store, {"items": [{"id": "UCref", "snippet": {"title": "Ref"},
                                                       "statistics": {}, "contentDetails": {}}]})
        with self.store.transaction() as c:
            c.execute("INSERT INTO watchlist_channel (watchlist_id, channel_id, added_at) SELECT w.id, ch.id, "
                      "'2026-11-01T00:00:00Z' FROM watchlist w, channel ch WHERE w.name = 'duke' AND "
                      "ch.external_id = 'UCref'")
        ingest.ingest_videos(self.store, {"items": [video_item(A, channel="UCref"),
                                                    video_item(B, published="2026-11-25T10:00:00Z", channel="UCref")]})
        ingest.ingest_snapshots(self.store, {"items": [video_item(A), video_item(B)]})
        self.assertEqual(sorted(comments.targets(self.store, "duke", top=5, now=NOW)), [A, B])
        self.assertEqual(len(comments.targets(self.store, "duke", top=1, now=NOW)), 1)

    def test_own_takes_the_video_folders(self):
        root = Path(self.tmp.name) / "local"
        d = root / "videos" / "a"
        d.mkdir(parents=True)
        (d / "video.json").write_text(json.dumps({"format": "f", "youtube": {"video_id": A}}))
        with mock.patch.dict(os.environ, {"CF_LOCAL_ROOT": str(root)}):
            self.assertEqual(comments.targets(self.store, None, own=True), [A])

    def test_nothing_to_resolve_is_an_error(self):
        with self.assertRaises(comments.CommentError):
            comments.targets(self.store, "no-such-watchlist")


class CliTest(Base):
    def test_comments_no_fetch_json_summarises_what_is_stored(self):
        comments.fetch(self.store, [A], pages=2, transport=FakeYT(), now=NOW)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main(["comments", A, "--no-fetch", "--json", "--db", str(self.store.path)])
        self.assertEqual(code, 0)
        got = json.loads(out.getvalue())
        self.assertTrue(got["summary"]["heuristic"])
        self.assertEqual(got["summary"]["question_groups"][0]["size"], 3)
        self.assertIsNone(got["fetch"])


if __name__ == "__main__":
    unittest.main()
