"""cf.youtube upload: the Studio field registry, its resolution from publish.json and the channel defaults, `fields`."""
import io
import json
import os
import re
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from PIL import Image

from cf import publish as pub
from cf.youtube import check, upload
from cf.youtube.__main__ import main

DOC = Path(__file__).resolve().parents[1] / "docs" / "youtube-upload.md"
LINKS = "Instagram: https://instagram.com/example\nTelegram: https://t.me/example"
DEFAULTS = {"schema": "cf-youtube-channel/1", "channel_name": "MADVIL", "links_block": LINKS, "default_tags": ["mad", "madvil2", "madvil"],
            "playlists": ["How Games Really Work"], "made_for_kids": False,
            "age_restriction": False, "paid_promotion": False, "collaborators": [], "auto_chapters": False,
            "auto_places": False, "auto_concepts": True,
            "caption_certification": "This content has never aired on television in the U.S.",
            "license": "Standard YouTube License", "embedding": True, "notify_subscribers": True,
            "remixing": "Allow video and audio remixing", "category": "Gaming",
            "comments": "On; moderation Basic; who Anyone; sort Top", "show_likes": True,
            "end_screen_elements": ["Video: previous in the series", "Video: Best for viewer", "Subscribe"]}
PROPS = {"parts": [{"key": "intro", "order": 0, "card_f": None}, {"key": "rule", "order": 1, "card_f": 1873},
                   {"key": "lie1", "order": 2, "card_f": 5998}]}
TITLES = {"intro": "The mirror is a hole", "rule": "The rule", "lie1": "Lie 1/6: Walls that move"}
NAME = "Duke Nukem 3D lies to you six times"
LONG_ONLY = {"A12", "A30", "A31", "B5", "B7", "C2"}
COVERS = [f"{NAME} — обложка {k}.jpg" for k in "abc"]
INELIGIBLE = "; expected status while Private: Ineligible (not public)"


class Fixture(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.local, self.v = base / "local", base / "local" / "videos" / "duke"
        for d in ("renders", "subtitles", "dub/ru", "dub/de", "cover", "build"):
            (self.v / d).mkdir(parents=True)
        self.video_json = {"slug": "duke", "fps": 30, "channel": "how-games-really-work",
                           "game": {"title": "Duke Nukem 3D"}}
        self.write_video_json()
        (self.v / "renders" / "up.mp4").write_bytes(b"mp4")
        for lang in ("ru", "de"):
            (self.v / "dub" / lang / f"dub-{lang}.wav").write_bytes(lang.encode())
        (self.v / "subtitles" / "en.srt").write_text("1\n00:00:00,600 --> 00:00:02,000\nHello.\n")
        (self.v / "subtitles" / "ru.srt").write_text("1\n00:00:00,600 --> 00:00:02,000\nПривет.\n", encoding="utf-8")
        for k in "abc":
            Image.new("RGB", (1280, 720)).save(self.v / "cover" / f"c-{k}.jpg")
        (self.v / "build" / "props.json").write_text(json.dumps(PROPS))
        langs = {lang: {"title": NAME if lang == "en" else f"{NAME} {lang}",
                        "description": f"About ({lang}).\n\nChapters\n{{chapters}}",
                        "hashtags": ["#DukeNukem3D"], "chapters": {k: f"{t} {lang}" for k, t in TITLES.items()}}
                 for lang in ("en", "ru", "de")}
        self.spec = {"schema": "cf-youtube/1", "video": "renders/up.mp4", "master": "en",
                     "srt": {"en": "subtitles/en.srt", "ru": "subtitles/ru.srt", "names": {}},
                     "dubs": {"ru": "dub/ru/dub-ru.wav", "de": "dub/de/dub-de.wav"},
                     "covers": [f"cover/c-{k}.jpg" for k in "abc"],
                     "chapters": {"props": "build/props.json"}, "languages": langs,
                     "upload": {"tags": ["duke nukem 3d", "build engine"], "end_screen": {"start_s": 907},
                                "pinned_comment": "Which lie got you?"}}
        self.defaults = json.loads(json.dumps(DEFAULTS))
        self.write_defaults()
        self.orientation, self.duration = "горизонталь", 919.0
        self.patches = [mock.patch.object(pub, "_orientation", side_effect=lambda p: self.orientation),
                        mock.patch.object(pub, "_duration_s", side_effect=lambda p: self.duration),
                        mock.patch.dict(os.environ, {"CF_LOCAL_ROOT": str(self.local)})]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self._tmp.cleanup()

    def write_video_json(self):
        (self.v / "video.json").write_text(json.dumps(self.video_json))

    def write_defaults(self):
        p = self.local / "channels" / "how-games-really-work" / "youtube.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(self.defaults))

    def make_short(self):
        self.spec.update(chapters=False, srt=False, dubs={}, covers=["cover/c-a.jpg"])
        self.spec["languages"] = {"en": {"title": NAME, "description": "Short.", "hashtags": ["#Duke"]}}
        self.spec["upload"] = {"related_video": "Duke Nukem 3D lies to you six times"}
        self.orientation, self.duration = "вертикаль", 50.0

    def rows(self):
        return {r.field.key: r for r in upload.resolve(self.v, self.spec, self.defaults)}

    def fields(self, *args):
        (self.v / "publish.json").write_text(json.dumps(self.spec, ensure_ascii=False))
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(["fields", str(self.v), *args])
        return code, buf.getvalue()

    def problems(self):
        return [str(p) for p in check.check(self.v, self.spec)]

    def gaps(self):
        return [str(p) for p in upload.gaps(self.v, self.spec)]


class RegistryTest(unittest.TestCase):
    def test_doc_field_rows_equal_the_registry(self):
        rows = re.findall(r"^\| ([ABC]\d+) \| ([^|]+) \| ([^|]+) \| ([^|]+) \|", DOC.read_text(), flags=re.MULTILINE)
        self.assertEqual([tuple(x.strip() for x in r) for r in rows],
                         [(f.key, f.page, f.label, f.applies) for f in upload.FIELDS])

    def test_keys_run_in_phase_order(self):
        keys = [f.key for f in upload.FIELDS]
        self.assertEqual(keys, [f"A{i}" for i in range(34)] + [f"B{i}" for i in range(1, 9)]
                         + [f"C{i}" for i in range(1, 5)])


class ResolveTest(Fixture):
    def test_long_lists_every_row_resolved(self):
        rows = self.rows()
        self.assertEqual(list(rows), [f.key for f in upload.FIELDS if f.key != "A28"])
        self.assertEqual([k for k, r in rows.items() if r.missing], [])
        self.assertEqual(rows["A0"].value, f"{NAME}.mp4")
        self.assertEqual(rows["A1"].value, NAME)
        self.assertEqual(rows["A2"].field.label, "Test & compare")
        self.assertEqual(rows["A2"].value, "skip: set up after processing as B7 (Test & compare)")
        self.assertIn(f"{NAME} — текст EN.txt", rows["A3"].value)
        self.assertIn("links_block", rows["A3"].value)
        self.assertEqual(rows["A4"].value, f"{NAME} — обложка a.jpg")
        self.assertEqual(rows["A5"].value, "How Games Really Work")
        self.assertEqual(rows["A6"].value, "No, it's not made for kids")
        self.assertEqual(rows["A6"].source, "channel defaults made_for_kids")
        self.assertEqual(rows["A10"].value, "No")
        self.assertEqual(rows["A12"].value, "off")
        self.assertEqual(rows["A14"].value, "on")
        self.assertEqual(rows["A15"].value, "mad, madvil2, madvil, duke nukem 3d, build engine")
        self.assertEqual(rows["A24"].value, "Gaming")
        self.assertEqual(rows["A25"].value, "Duke Nukem 3D")
        self.assertEqual(rows["A25"].source, "video.json game.title")
        self.assertEqual(rows["A29"].value, f"{NAME} — субтитры EN.srt")
        self.assertEqual(rows["A30"].value,
                         ("from 15:07: Import from video → the channel's latest video before this one (pick it in Studio's list); "
                          "check it against the end card, change only the start time if Studio allows it"))
        self.assertEqual(rows["A30"].source, "publish.json upload.end_screen.start_s")
        self.assertEqual(rows["A31"].value, "none")
        self.assertIn("Private", rows["A33"].value)
        self.assertEqual(rows["B7"].value, "Thumbnail only: " + ", ".join(COVERS) + INELIGIBLE)
        self.assertEqual(rows["B7"].source, "publish.json upload.ab_titles + covers")
        self.assertEqual(rows["C2"].value, "confirm the test status changes from Ineligible to running "
                                           "(read the listed titles and test thumbnails; never press A/B Testing)")
        self.assertEqual(rows["C3"].value, "Which lie got you?")

    def test_test_and_compare_is_set_up_in_phase_b_in_the_mode_the_titles_and_covers_give(self):
        self.assertEqual(upload.FIELDS[[f.key for f in upload.FIELDS].index("B7")].phase, "B")
        self.spec["upload"]["ab_titles"] = [NAME, "Duke lies six times", "Six lies in Duke Nukem 3D"]
        self.assertEqual(self.rows()["B7"].value,
                         f"Title and thumbnail: 1 {NAME} + {COVERS[0]}; 2 Duke lies six times + {COVERS[1]}; "
                         f"3 Six lies in Duke Nukem 3D + {COVERS[2]}" + INELIGIBLE)
        self.spec["covers"] = ["cover/c-a.jpg"]
        self.assertEqual(self.rows()["B7"].value,
                         f"Title only: {NAME} | Duke lies six times | Six lies in Duke Nukem 3D" + INELIGIBLE)
        del self.spec["upload"]["ab_titles"]
        rows = self.rows()
        self.assertEqual(rows["B7"].value, "skip: no upload.ab_titles and fewer than 2 covers")
        self.assertEqual(rows["C2"].value, "skip: no test (B7 skipped)")

    def test_readback_retries_only_what_this_run_set_and_reports_other_drift(self):
        b1 = self.rows()["B1"].value
        self.assertNotRegex(b1, r"(?i)\bfix\b")
        self.assertIn("retry only a field this run set that Studio did not save", b1)
        self.assertIn("report any other drift and leave it", b1)

    def test_upload_block_wins_over_defaults(self):
        self.spec["upload"].update(playlists=["Build engine"], game="Duke Nukem 3D: Atomic Edition")
        rows = self.rows()
        self.assertEqual(rows["A5"].value, "How Games Really Work, Build engine")
        self.assertEqual(rows["A25"].value, "Duke Nukem 3D: Atomic Edition")
        self.assertEqual(rows["A25"].source, "publish.json upload.game")

    def test_short_rows(self):
        self.make_short()
        keys = [r.field.key for r in upload.resolve(self.v, self.spec, self.defaults)]
        self.assertIn("A28", keys)
        self.assertFalse(LONG_ONLY & set(keys))
        rows = self.rows()
        self.assertEqual(rows["A0"].value, f"{NAME} (shorts).mp4")
        self.assertEqual(rows["A28"].value, NAME)
        self.assertEqual(rows["A2"].value, "skip: a Short has no Test & compare")
        self.assertIn("skip", rows["A29"].value)

    def test_long_has_no_related_video_row(self):
        self.assertNotIn("A28", self.rows())

    def test_languages_carry_text_srt_and_dub(self):
        langs = {r.lang: r for r in upload.languages(self.v, self.spec)}
        self.assertEqual(list(langs), ["en", "de", "ru"])
        self.assertEqual(langs["ru"].text, f"{NAME} — текст RU.txt")
        self.assertEqual(langs["ru"].srt, f"{NAME} — субтитры RU.srt")
        self.assertEqual(langs["ru"].dub, f"{NAME} — дорожка RU.wav")
        self.assertIsNone(langs["de"].srt)
        self.assertIsNone(langs["en"].dub)

    def test_missing_values_are_unresolved(self):
        del self.video_json["game"]
        self.write_video_json()
        del self.spec["upload"]["end_screen"]
        del self.defaults["category"]
        missing = {k: r.missing for k, r in self.rows().items() if r.missing}
        self.assertEqual(sorted(missing), ["A24", "A25", "A30"])
        self.assertIn("category", missing["A24"])
        self.assertIn("upload.game", missing["A25"])
        self.assertIn("upload.end_screen", missing["A30"])

    def test_playlists_need_the_channel_default(self):
        del self.defaults["playlists"]
        self.spec["upload"]["playlists"] = ["Build engine"]
        self.assertIn("playlists", self.rows()["A5"].missing)

    def test_short_goes_to_the_channel_playlist_too(self):
        self.make_short()
        self.assertEqual(self.rows()["A5"].value, "How Games Really Work")

    def test_made_for_kids_missing_is_asked_of_the_author(self):
        del self.defaults["made_for_kids"]
        row = self.rows()["A6"]
        self.assertIsNone(row.missing)
        self.assertEqual(row.source, "author")
        self.assertIn("ask the author", row.value)

    def test_game_title_only_for_gaming(self):
        del self.video_json["game"]
        self.write_video_json()
        self.assertTrue(self.rows()["A25"].missing)
        self.defaults["category"] = "Education"
        self.assertNotIn("A25", self.rows())

    def test_localized_thumbnails_read_as_file_names(self):
        (self.v / "cover" / "de.jpg").write_bytes((self.v / "cover" / "c-a.jpg").read_bytes())
        self.spec["covers"] = {"en": ["cover/c-a.jpg", "cover/c-b.jpg"], "de": ["cover/de.jpg"]}
        self.assertEqual(self.rows()["B5"].value, f"DE — {NAME} — обложка a DE.jpg")

    def test_auto_dub_language_gets_texts_and_cover_but_no_dub_step(self):
        self.spec["languages"]["nl"] = {"title": f"{NAME} nl", "description": "Over (nl).\n\nChapters\n{chapters}",
                                        "hashtags": ["#DukeNukem3D"],
                                        "chapters": {k: f"{t} nl" for k, t in TITLES.items()}}
        for lang in ("de", "nl"):
            (self.v / "cover" / f"{lang}.jpg").write_bytes((self.v / "cover" / "c-a.jpg").read_bytes())
        self.spec["covers"] = {"en": ["cover/c-a.jpg"], "de": ["cover/de.jpg"], "nl": ["cover/nl.jpg"]}
        self.spec["auto_dub"] = ["nl"]
        langs = {r.lang: r for r in upload.languages(self.v, self.spec)}
        self.assertTrue(langs["nl"].auto_dub)
        self.assertIsNone(langs["nl"].dub)
        self.assertFalse(langs["ru"].auto_dub)
        rows = self.rows()
        self.assertIn(f"NL — {NAME} — текст NL.txt", rows["B2"].value)
        self.assertIn(f"NL — {NAME} — обложка a NL.jpg", rows["B5"].value)
        b4 = rows["B4"].value
        self.assertTrue(b4.startswith("remove the auto-dub first; "), b4)
        self.assertIn(f"DE — {NAME} — дорожка DE.wav", b4)
        self.assertIn(f"RU — {NAME} — дорожка RU.wav", b4)
        self.assertNotIn("NL —", b4)
        self.assertTrue(b4.endswith("keep YouTube's auto-dub (upload nothing, remove nothing): NL"), b4)
        code, out = self.fields()
        self.assertEqual(code, 0, out)

    def test_b4_with_no_dubs_and_auto_dub(self):
        self.spec["dubs"] = {}
        self.spec["auto_dub"] = ["ru", "de"]
        self.assertEqual(self.rows()["B4"].value,
                         "no dubs of ours (dubs: {}); keep YouTube's auto-dub (upload nothing, remove nothing): DE, RU")

    def test_no_defaults_leaves_channel_fields_unresolved(self):
        rows = {r.field.key: r for r in upload.resolve(self.v, self.spec, None)}
        self.assertTrue(rows["A24"].missing)
        self.assertTrue(rows["A3"].missing)
        self.assertIsNone(rows["A1"].missing)


class FieldsCommandTest(Fixture):
    def test_long_prints_every_row_and_exits_0(self):
        code, out = self.fields()
        self.assertEqual(code, 0, out)
        for f in upload.FIELDS:
            if f.key != "A28":
                self.assertRegex(out, rf"(?m)^{f.key} ")
        self.assertNotRegex(out, r"(?m)^A28 ")
        self.assertIn("Gaming", out)

    def test_short_lists_a28_and_no_long_only_rows(self):
        self.make_short()
        code, out = self.fields()
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r"(?m)^A28 ")
        for k in LONG_ONLY:
            self.assertNotRegex(out, rf"(?m)^{k} ")

    def test_unresolved_exits_1_naming_each_field(self):
        del self.video_json["game"]
        self.write_video_json()
        del self.defaults["category"]
        self.write_defaults()
        code, out = self.fields()
        self.assertEqual(code, 1)
        self.assertRegex(out, r"(?m)^A24 .*нужно заполнить")
        self.assertRegex(out, r"(?m)^A25 .*нужно заполнить")

    def test_missing_channel_defaults_exits_1(self):
        (self.local / "channels" / "how-games-really-work" / "youtube.json").unlink()
        code, out = self.fields()
        self.assertEqual(code, 1)
        self.assertIn("no channel defaults at", out)
        self.assertIn("channels/how-games-really-work/youtube.json", out)

    def test_json(self):
        code, out = self.fields("--json")
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data["fields"][0], {"key": "A0", "phase": "A", "page": "Upload", "label": "Select files",
                                             "value": f"{NAME}.mp4", "source": "publish.json video",
                                             "missing": None})
        self.assertEqual(data["problems"], [])
        self.assertEqual(data["gaps"], [])


class CheckUploadTest(Fixture):
    def test_ready_spec_is_ok(self):
        self.assertEqual(self.problems(), [])

    def test_missing_channel_defaults_is_a_gap_not_a_problem(self):
        (self.local / "channels" / "how-games-really-work" / "youtube.json").unlink()
        self.assertEqual(self.problems(), [])
        self.assertTrue(any("no channel defaults at" in p for p in self.gaps()), self.gaps())

    def test_missing_links_block_is_a_gap(self):
        del self.defaults["links_block"]
        self.write_defaults()
        self.assertEqual(self.problems(), [])
        self.assertTrue(any(p.startswith("A3") and "links_block" in p for p in self.gaps()), self.gaps())

    def test_unresolved_field_is_a_gap(self):
        del self.video_json["game"]
        self.write_video_json()
        del self.spec["upload"]["end_screen"]
        self.assertEqual(self.problems(), [])
        self.assertEqual(sorted(p.split(" ", 1)[0] for p in self.gaps()), ["A25", "A30"])

    def test_tags_without_hash_and_within_500(self):
        self.spec["upload"]["tags"] = ["#duke"]
        self.assertTrue(any("upload.tags" in p and "#" in p for p in self.problems()), self.problems())
        self.spec["upload"]["tags"] = [f"tag number {i}" for i in range(40)]
        self.assertTrue(any("upload.tags" in p and "500" in p for p in self.problems()), self.problems())

    def test_tag_length_counts_quotes_around_spaces_and_commas(self):
        self.assertEqual(upload.tags_length(["mad", "duke nukem"]), 3 + 1 + 12)

    def test_short_with_end_screen_ab_titles_or_cards_is_a_problem(self):
        self.make_short()
        self.spec["upload"]["end_screen"] = {"start_s": 40}
        self.assertTrue(any("end_screen" in p and "Short" in p for p in self.problems()), self.problems())
        del self.spec["upload"]["end_screen"]
        self.spec["upload"]["ab_titles"] = [NAME, "Duke lies six times"]
        self.assertTrue(any("upload.ab_titles" in p and "Short" in p for p in self.problems()), self.problems())
        del self.spec["upload"]["ab_titles"]
        self.spec["upload"]["cards"] = ["0:10 the long"]
        self.assertTrue(any("upload.cards" in p for p in self.problems()), self.problems())

    def test_upload_block_shape(self):
        self.spec["upload"]["tagz"] = ["x"]
        self.spec["upload"]["tags"] = "duke"
        found = self.problems()
        self.assertTrue(any("upload.tagz" in p for p in found), found)
        self.assertTrue(any("upload.tags" in p and "list" in p for p in found), found)

    def test_ab_titles_shape(self):
        self.spec["upload"]["ab_titles"] = [NAME, "b", "c"]
        self.assertEqual(self.problems(), [])
        self.spec["upload"]["ab_titles"] = [f" {NAME} ", "b", "c"]
        self.spec["languages"]["en"]["title"] = f"{NAME}  "
        self.assertEqual(self.problems(), [])
        self.spec["upload"]["ab_titles"] = [NAME, "Duke lies", " duke LIES "]
        self.assertTrue(any(p.startswith("upload.ab_titles") and "duplicate" in p for p in self.problems()),
                        self.problems())
        for bad in ([NAME], [NAME, "b", "c", "d"], NAME, [NAME, 3], [NAME, " "], [NAME, "x" * 101],
                    [NAME, "Duke <lies>"], ["Another title", NAME]):
            self.spec["upload"]["ab_titles"] = bad
            found = self.problems()
            self.assertTrue(any(p.startswith("upload.ab_titles") for p in found), (bad, found))
        self.spec["upload"]["ab_titles"] = ["Another title", NAME, "c"]
        self.assertTrue(any("master" in p for p in self.problems()), self.problems())
        del self.spec["upload"]["ab_titles"]
        self.assertEqual(self.problems(), [])

    def test_ab_titles_pair_with_the_master_covers(self):
        self.spec["upload"]["ab_titles"] = [NAME, "Duke lies six times"]
        found = self.problems()
        self.assertTrue(any(p.startswith("upload.ab_titles") and "2 titles" in p and "3 covers" in p
                            for p in found), found)
        self.spec["covers"] = ["cover/c-a.jpg", "cover/c-b.jpg"]
        self.assertEqual(self.problems(), [])
        self.spec["covers"] = ["cover/c-a.jpg"]
        self.assertEqual(self.problems(), [])
        self.spec["covers"] = {"en": ["cover/c-a.jpg", "cover/c-b.jpg", "cover/c-c.jpg"], "de": ["cover/c-a.jpg"]}
        self.assertTrue(any("3 covers" in p for p in self.problems()), self.problems())

    def test_channel_defaults_not_an_object_is_a_problem_line(self):
        (self.local / "channels" / "how-games-really-work" / "youtube.json").write_text("[1, 2]")
        found = self.problems()
        self.assertTrue(any(p.startswith("channel:") and "not a JSON object" in p for p in found), found)
        code, out = self.fields()
        self.assertEqual(code, 1)
        self.assertIn("not a JSON object", out)

    def test_channel_defaults_key_types(self):
        self.defaults.update(default_tags="mad", playlists="How Games Really Work", auto_concepts="yes",
                             category=7)
        self.write_defaults()
        found = self.problems()
        for key, kind in (("default_tags", "a list of strings"), ("playlists", "a non-empty list of strings"),
                          ("auto_concepts", "true or false"), ("category", "a non-empty string")):
            self.assertTrue(any(p.startswith("channel:") and f"{key} must be {kind}" in p for p in found), (key, found))

    def test_channel_name_is_required(self):
        del self.defaults["channel_name"]
        self.write_defaults()
        self.assertEqual(self.problems(), [])
        self.assertTrue(any(p.startswith("channel:") and "channel_name is missing" in p for p in self.gaps()),
                        self.gaps())

    def test_made_for_kids_is_optional(self):
        del self.defaults["made_for_kids"]
        self.write_defaults()
        self.assertEqual(self.gaps(), [])
        self.defaults["made_for_kids"] = "no"
        self.write_defaults()
        self.assertTrue(any("made_for_kids must be true or false" in p for p in self.problems()), self.problems())

    def test_end_screen_elements_are_no_longer_read(self):
        del self.defaults["end_screen_elements"]
        self.write_defaults()
        self.assertEqual(self.gaps(), [])
        self.defaults["end_screen_elements"] = []
        self.write_defaults()
        self.assertEqual(self.problems(), [])
        self.spec["upload"]["end_screen"] = {"start_s": 907, "elements": ["Video: Best for viewer"]}
        self.assertEqual(self.problems(), [])
        self.assertIn("from 15:07: Import from video", self.rows()["A30"].value)

    def test_links_block_in_plain_text(self):
        self.defaults["links_block"] = "1. TG: [https://t.me/x](https://t.me/x)"
        self.write_defaults()
        self.assertTrue(any("links_block" in p and "Markdown" in p for p in self.problems()), self.problems())

    def test_tag_without_comma(self):
        self.spec["upload"]["tags"] = ["duke, nukem"]
        self.assertTrue(any("upload.tags" in p and "comma" in p for p in self.problems()), self.problems())

    def test_links_block_without_angle_brackets(self):
        self.defaults["links_block"] = "Mail: <me@example.com>"
        self.write_defaults()
        self.assertTrue(any("links_block" in p and "< or >" in p for p in self.problems()), self.problems())

    def test_no_cards_on_any_video(self):
        self.spec["upload"]["cards"] = ["0:10 the long"]
        self.assertTrue(any("upload.cards" in p for p in self.problems()), self.problems())
        self.spec["upload"]["cards"] = []
        self.assertEqual(self.problems(), [])

    def test_end_screen_runs_5_to_20_s_before_the_end(self):
        for start, ok in ((907, True), (899, True), (914, True), (915, False), (898, False), (930, False)):
            self.spec["upload"]["end_screen"] = {"start_s": start}
            found = [p for p in self.problems() if "upload.end_screen" in p]
            self.assertEqual(found == [], ok, (start, found))

    def test_description_length_counts_links_block(self):
        en = self.spec["languages"]["en"]
        en["description"] = "x" * 3000 + "\n" + en["description"]
        self.assertEqual(self.problems(), [])
        self.defaults["links_block"] = "y" * 2000
        self.write_defaults()
        self.assertTrue(any("languages.en" in p and "5000" in p for p in self.problems()), self.problems())


if __name__ == "__main__":
    unittest.main()
