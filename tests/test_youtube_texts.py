"""cf.youtube: publish.json contract, chapters from GameLong props, upload texts and the read-only check."""
import copy
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from PIL import Image

from cf import publish as pub
from cf.youtube import chapters, check, texts
from cf.youtube.__main__ import main

PROPS = {"durationInFrames": 27570, "parts": [
    {"key": "intro", "order": 0, "from_f": 0, "card_f": None},
    {"key": "rule", "order": 1, "from_f": 1948, "card_f": 1873},
    {"key": "lie1", "order": 2, "from_f": 6058, "card_f": 5998},
    {"key": "recap", "order": 3, "from_f": 19333, "card_f": None},
    {"key": "lie6", "order": 4, "from_f": 19590, "card_f": 19530},
    {"key": "outro", "order": 5, "from_f": 26996, "card_f": None}]}
TITLES = {"intro": "The mirror is a hole", "rule": "The rule", "lie1": "Lie 1/6: Walls that move",
          "lie6": "Lie 6/6: The mirror"}
VIDEO_S = 919.0
CHANNEL_DEFAULTS = {"schema": "cf-youtube-channel/1", "channel_name": "MADVIL", "links_block": "Links: https://example.com",
                    "default_tags": ["mad"], "playlists": ["How Games Really Work"], "age_restriction": False,
                    "paid_promotion": False, "collaborators": [], "auto_chapters": False, "auto_places": False,
                    "auto_concepts": True, "caption_certification": "never aired on US TV", "license": "Standard",
                    "embedding": True, "notify_subscribers": True, "remixing": "Allow video and audio remixing",
                    "category": "Gaming", "comments": "On", "show_likes": True,
                    "end_screen_elements": ["Subscribe"]}


def lang(title, chapters_titles=None):
    d = {"title": title, "description": "Intro text.\n\nChapters\n{chapters}\n\nSources", "hashtags": ["#DukeNukem3D"]}
    if chapters_titles is not None:
        d["chapters"] = chapters_titles
    return d


class Fixture(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.v = Path(self._tmp.name) / "vid"
        for d in ("renders", "subtitles", "dub/ru", "cover", "build"):
            (self.v / d).mkdir(parents=True)
        (self.v / "video.json").write_text(json.dumps({"slug": "vid", "fps": 30, "channel": "how-games-really-work",
                                                       "game": {"title": "Duke Nukem 3D"}}))
        defaults = Path(self._tmp.name) / "channels" / "how-games-really-work" / "youtube.json"
        defaults.parent.mkdir(parents=True)
        defaults.write_text(json.dumps(CHANNEL_DEFAULTS))
        (self.v / "renders" / "up.mp4").write_bytes(b"mp4")
        (self.v / "dub" / "ru" / "dub-ru.wav").write_bytes(b"wav")
        (self.v / "build" / "props.json").write_text(json.dumps(PROPS))
        (self.v / "subtitles" / "en.srt").write_text("1\n00:00:00,600 --> 00:00:06,200\nDuke Nukem 3D's mirror\nisn't a mirror.\n")
        Image.new("RGB", (1280, 720), (10, 20, 30)).save(self.v / "cover" / "a.jpg", quality=90)
        self.spec = {"schema": "cf-youtube/1", "video": "renders/up.mp4", "master": "en",
                     "srt": {"en": "subtitles/en.srt", "names": {}}, "dubs": {"ru": "dub/ru/dub-ru.wav"},
                     "covers": ["cover/a.jpg"], "chapters": {"props": "build/props.json", "first": "intro"},
                     "languages": {"en": lang("Duke Nukem 3D lies to you six times", TITLES),
                                   "ru": lang("Duke Nukem 3D обманывает тебя шесть раз",
                                              {k: f"RU {t}" for k, t in TITLES.items()})},
                     "upload": {"end_screen": {"start_s": 900}}}
        self.durations = {}
        self.orientation = "горизонталь"
        self.patches = [mock.patch.object(pub, "_duration_s", side_effect=lambda p: self.durations.get(Path(p).name, VIDEO_S)),
                        mock.patch.object(pub, "_orientation", side_effect=lambda p: self.orientation),
                        mock.patch.dict(os.environ, {"CF_LOCAL_ROOT": self._tmp.name})]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self._tmp.cleanup()

    def problems(self, spec=None):
        return [str(p) for p in check.check(self.v, spec or self.spec)]

    def assertProblem(self, needle, spec=None):
        found = self.problems(spec)
        self.assertTrue(any(needle in p for p in found), found)


class ChaptersTest(Fixture):
    def test_chapters_from_props_floor_and_skip_null_cards(self):
        self.assertEqual(chapters.chapters_from_props(PROPS, 30, "intro"),
                         [(0, "intro"), (62, "rule"), (199, "lie1"), (651, "lie6")])
        self.assertEqual(chapters.lines(chapters.chapters_from_props(PROPS, 30, "intro"), TITLES),
                         ["0:00 The mirror is a hole", "1:02 The rule", "3:19 Lie 1/6: Walls that move",
                          "10:51 Lie 6/6: The mirror"])

    def test_first_chapter_at_zero(self):
        found = [str(p) for p in chapters.problems([(5, "a"), (20, "b"), (40, "c")], 100.0)]
        self.assertTrue(any("0:00" in p for p in found), found)

    def test_chapter_under_10s_fails(self):
        found = [str(p) for p in chapters.problems([(0, "a"), (9, "b"), (40, "c")], 100.0)]
        self.assertTrue(any("'a' runs 9 s" in p for p in found), found)
        found = [str(p) for p in chapters.problems([(0, "a"), (20, "b"), (40, "c")], 49.5)]
        self.assertTrue(any("c" in p and "10 s" in p for p in found), found)
        spec = copy.deepcopy(self.spec)
        spec["chapters"] = {"list": [{"at_s": 0, "key": "intro"}, {"at_s": 9, "key": "rule"}, {"at_s": 300, "key": "lie1"}]}
        self.assertProblem("rule", spec)

    def test_fewer_than_three_chapters_fails(self):
        found = [str(p) for p in chapters.problems([(0, "a"), (20, "b")], 100.0)]
        self.assertTrue(any("3" in p for p in found), found)

    def test_hour_format(self):
        self.assertEqual(chapters.format_ts(0), "0:00")
        self.assertEqual(chapters.format_ts(62), "1:02")
        self.assertEqual(chapters.format_ts(3599), "59:59")
        self.assertEqual(chapters.format_ts(3600), "1:00:00")
        self.assertEqual(chapters.format_ts(3725), "1:02:05")


class TextsTest(Fixture):
    def test_description_placeholder_exactly_once(self):
        block = lang("T")
        self.assertEqual(texts.description(block, ["0:00 A", "1:00 B"]),
                         "Intro text.\n\nChapters\n0:00 A\n1:00 B\n\nSources")
        for bad in ("No chapters here.", "{chapters}\n{chapters}"):
            with self.assertRaises(texts.TextError):
                texts.description({"title": "T", "description": bad}, ["0:00 A"])
        spec = copy.deepcopy(self.spec)
        spec["languages"]["ru"]["description"] = "Нет глав."
        self.assertProblem("ru", spec)

    def test_title_limit_and_angle_brackets(self):
        self.assertEqual(self.problems(), [])
        spec = copy.deepcopy(self.spec)
        spec["languages"]["en"]["title"] = "x" * 101
        self.assertProblem("100", spec)
        spec = copy.deepcopy(self.spec)
        spec["languages"]["en"]["title"] = ""
        self.assertProblem("title", spec)
        spec = copy.deepcopy(self.spec)
        spec["languages"]["en"]["description"] += "\na <b> tag"
        self.assertProblem("<", spec)
        spec = copy.deepcopy(self.spec)
        spec["languages"]["en"]["hashtags"] = ["DukeNukem3D"]
        self.assertProblem("#", spec)

    def test_languages_must_match_dubs(self):
        spec = copy.deepcopy(self.spec)
        spec["dubs"]["de"] = "dub/ru/dub-ru.wav"
        self.assertProblem("de", spec)
        spec = copy.deepcopy(self.spec)
        del spec["languages"]["en"]
        self.assertProblem("en", spec)

    def test_auto_dub_language_needs_no_dub(self):
        spec = copy.deepcopy(self.spec)
        spec["languages"]["nl"] = lang("Duke Nukem 3D liegt zes keer", {k: f"NL {t}" for k, t in TITLES.items()})
        self.assertProblem("'nl' has texts but no dub", spec)
        spec["auto_dub"] = ["nl"]
        self.assertEqual(self.problems(spec), [])

    def test_auto_dub_shape_and_conflicts(self):
        for value in ("nl", ["ru"], ["en"], ["fr"], ["ru", "ru"], [""]):
            with self.subTest(auto_dub=value):
                spec = copy.deepcopy(self.spec)
                spec["auto_dub"] = value
                found = [p for p in check.check(self.v, spec) if p.where.startswith("auto_dub")]
                self.assertTrue(found, self.problems(spec))

    def test_missing_srt_key_fails_but_false_waives(self):
        spec = copy.deepcopy(self.spec)
        del spec["srt"]
        self.assertProblem("srt", spec)
        spec["srt"] = False
        self.assertEqual(self.problems(spec), [])
        spec = copy.deepcopy(self.spec)
        del spec["dubs"]
        self.assertProblem("dubs", spec)

    def test_dub_duration_must_equal_video(self):
        self.durations["dub-ru.wav"] = VIDEO_S - 0.034
        self.assertProblem("dub-ru.wav")
        self.durations["dub-ru.wav"] = VIDEO_S - 0.02
        self.assertEqual(self.problems(), [])

    def test_short_gets_hashtag_shorts_once(self):
        self.assertEqual(texts.hashtags({"hashtags": ["#Duke", "#Shorts"]}, short=True), ["#Duke", "#Shorts"])
        self.assertEqual(texts.hashtags({"hashtags": ["#Duke"]}, short=True), ["#Duke", "#shorts"])
        self.assertEqual(texts.hashtags({"hashtags": ["#Duke"]}, short=False), ["#Duke"])


class CheckTest(Fixture):
    def test_srt_and_covers_are_checked(self):
        (self.v / "subtitles" / "en.srt").write_text("1\n00:00:00,600 --> 00:00:06,200\n" + "x" * 43 + "\n")
        self.assertProblem("42")
        (self.v / "subtitles" / "en.srt").write_text("1\n00:15:00,000 --> 00:15:30,000\nlate\n")
        self.assertProblem("end")
        (self.v / "subtitles" / "en.srt").write_text("1\n00:00:00,600 --> 00:00:06,200\nok\n")
        Image.new("RGB", (1280, 700)).save(self.v / "cover" / "a.jpg")
        self.assertProblem("1280")

    def test_long_must_be_wide_short_vertical(self):
        self.orientation = "вертикаль"
        self.assertProblem("wider")
        spec = copy.deepcopy(self.spec)
        spec["chapters"] = False
        for b in spec["languages"].values():
            b["description"] = "Short text."
            b.pop("chapters")
        self.durations["up.mp4"] = 200.0
        self.durations["dub-ru.wav"] = 200.0
        self.assertProblem("180", spec)

    def test_cli_chapters_and_check(self):
        (self.v / "publish.json").write_text(json.dumps(self.spec))
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(["chapters", str(self.v)]), 0)
        self.assertIn("0:00 RU The mirror is a hole", out.getvalue())
        self.assertIn("10:51 Lie 6/6: The mirror", out.getvalue())
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(["check", str(self.v)]), 0)
        self.assertEqual(out.getvalue(), "ok\n")
        self.spec["languages"]["en"]["title"] = "x" * 101
        (self.v / "publish.json").write_text(json.dumps(self.spec))
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(["check", str(self.v)]), 1)


class MultiSrtTest(Fixture):
    def setUp(self):
        super().setUp()
        self.spec["languages"]["ja"] = copy.deepcopy(self.spec["languages"]["ru"])
        self.spec["dubs"]["ja"] = "dub/ru/dub-ru.wav"
        (self.v / "subtitles" / "ru.srt").write_text("1\n00:00:00,600 --> 00:00:06,200\nЗеркало в Duke Nukem 3D —\nне зеркало.\n",
                                                      encoding="utf-8")
        self.ja_srt("あ" * 16)
        self.spec["srt"].update({"ru": "subtitles/ru.srt", "ja": "subtitles/ja.srt"})

    def ja_srt(self, text):
        (self.v / "subtitles" / "ja.srt").write_text(f"1\n00:00:00,600 --> 00:00:06,200\n{text}\n", encoding="utf-8")

    def test_srt_needs_en(self):
        self.assertEqual(self.problems(), [])
        spec = copy.deepcopy(self.spec)
        del spec["srt"]["en"]
        self.assertProblem("srt: must be false or name the EN SRT as srt.en", spec)

    def test_srt_language_must_have_texts(self):
        spec = copy.deepcopy(self.spec)
        spec["srt"]["fr"] = "subtitles/ru.srt"
        self.assertProblem("srt.fr: no texts for this language in languages", spec)
        spec = copy.deepcopy(self.spec)
        spec["srt"]["ru"] = 3
        self.assertProblem("srt.ru: must be a path", spec)

    def test_srt_names_must_be_object(self):
        spec = copy.deepcopy(self.spec)
        spec["srt"]["names"] = ["KEN"]
        self.assertProblem("srt.names: must be an object", spec)

    def test_every_srt_is_checked_with_its_profile(self):
        self.ja_srt("あ" * 17)
        self.assertProblem("srt.ja ja.srt: cue 1 is over 2 lines of 32 cells (a full-width character is 2)")
        self.ja_srt("a" * 32)
        self.assertEqual(self.problems(), [])
        self.ja_srt("a" * 33)
        self.assertProblem("srt.ja ja.srt")
        (self.v / "subtitles" / "ru.srt").write_text("1\n00:00:00,600 --> 00:00:06,200\n" + "ж" * 43 + "\n", encoding="utf-8")
        self.assertProblem("srt.ru ru.srt: cue 1 is over 2 lines of 42 characters")

    def test_missing_other_language_srt_file(self):
        (self.v / "subtitles" / "ru.srt").unlink()
        self.assertProblem("srt.ru: ")
        self.assertTrue(any("ru.srt does not exist" in p for p in self.problems()))


if __name__ == "__main__":
    unittest.main()
