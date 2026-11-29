"""cf.youtube packaging: title vs cover words (R12-08), A/B titles that reword one title (R14-12), title previews."""
import io
import json
import unicodedata
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from PIL import Image

from cf.youtube import check, packaging
from cf.youtube.__main__ import main
from cf.youtube.packaging import PARAPHRASE_MIN
from test_youtube_upload import NAME, Fixture


def hook(*lines):
    """A cover hook layer; each line is a list of (text, colour) runs."""
    return {"hook": {"lines": [[list(r) for r in runs] for runs in lines], "centre": [100, 100], "size": 100}}


class WordsTest(unittest.TestCase):
    def test_case_and_stopwords_per_language(self):
        self.assertEqual(packaging.content_words("Duke Nukem 3D lies to YOU six times", "en"),
                         {"duke", "nukem", "3d", "lies", "six", "times"})
        self.assertEqual(packaging.content_words("Зеркало в Duke Nukem 3D — не зеркало", "ru"),
                         {"зеркало", "duke", "nukem", "3d"})
        self.assertEqual(packaging.content_words("Der Raum ist ein Loch und die Wand", "de"), {"raum", "loch", "wand"})

    def test_marks_stay_inside_words(self):
        self.assertEqual(packaging.content_words("एक नियम", "hi"), {"एक", "नियम"})

    def test_nfc_and_yo_fold_before_comparing(self):
        nfd = unicodedata.normalize("NFD", "ещё йод")
        self.assertEqual(packaging.content_words(nfd, "ru"), {"еще", "йод"})
        self.assertEqual(packaging.content_words("ЁЛКА", "ru"), packaging.content_words("елка", "ru"))
        self.assertEqual(packaging.content_words("всё её", "ru"), set())

    def test_languages_without_spaces_are_skipped(self):
        self.assertEqual(packaging.content_words("一つの部屋", "ja"), set())


class CutTest(unittest.TestCase):
    def test_word_boundary(self):
        title = "One rule explains almost every famous Duke Nukem 3D bug"
        self.assertEqual(packaging.cut(title, 40), "One rule explains almost every famous…")
        self.assertEqual(packaging.cut(title, 60), title)

    def test_space_right_at_the_limit_and_no_space(self):
        self.assertEqual(packaging.cut("aaa bbb", 3), "aaa…")
        self.assertEqual(packaging.cut("aaa bbb", 7), "aaa bbb")
        self.assertEqual(packaging.cut("a" * 50, 40), "a" * 40 + "…")

    def test_wide_characters_count_two_and_cut_inside_a_cjk_run(self):
        self.assertEqual(packaging.cut("あ" * 50, 40), "あ" * 20 + "…")
        title = "Duke Nukem 3Dの有名なバグは、ほぼすべて一つのルールで説明できる"
        self.assertEqual(packaging.cut(title, 40), "Duke Nukem 3Dの有名なバグは、ほぼすべて…")
        self.assertEqual(packaging.cut("毁灭公爵3D的著名漏洞几乎都可以用一条规则来解释", 20), "毁灭公爵3D的著名漏洞…")

    def test_hangul_breaks_at_spaces(self):
        title = "Duke Nukem 3D의 유명한 버그는 거의 다 규칙 하나로 설명된다"
        self.assertEqual(packaging.cut(title, 40), "Duke Nukem 3D의 유명한 버그는 거의 다…")


class WarningsTest(Fixture):
    def setUp(self):
        super().setUp()
        self.cover = {"schema": "cf-cover/1", "stem": "c", "variants": [
            {"id": "a", "layers": [hook([("SIX ", "accent"), ("LIES", "white")])]},
            {"id": "b", "layers": [{"loop": {"cx": 1}}, hook([("THE MIRROR", "white")], [("IS A HOLE", "accent")])]},
            {"id": "c", "layers": [hook([("6", "accent")])]},
            {"id": "a", "lang": "ru", "layers": [hook([("ШЕСТЬ ", "accent"), ("ОБМАНОВ", "white")])]},
            {"id": "a", "lang": "de", "layers": [hook([("DER RAUM", "white")])]}]}
        Image.new("RGB", (1280, 720)).save(self.v / "cover" / "c-a-ru.jpg")
        Image.new("RGB", (1280, 720)).save(self.v / "cover" / "c-a-de.jpg")
        self.spec["covers"] = {"en": ["cover/c-a.jpg", "cover/c-b.jpg", "cover/c-c.jpg"],
                               "ru": ["cover/c-a-ru.jpg"], "de": ["cover/c-a-de.jpg"]}
        self.spec["languages"]["ru"]["title"] = "Duke Nukem 3D обманывает тебя шесть раз"
        self.spec["languages"]["de"]["title"] = "Der Spiegel in Duke Nukem 3D ist ein Loch"
        self.write_cover()

    def write_cover(self):
        (self.v / "cover" / "cover.json").write_text(json.dumps(self.cover, ensure_ascii=False), encoding="utf-8")

    def warnings(self):
        return [str(p) for p in check.warnings(self.v, self.spec)]

    def test_title_sharing_cover_words_warns_per_language(self):
        found = self.warnings()
        en = [w for w in found if w.startswith("languages.en.title:")]
        self.assertEqual(len(en), 1, found)
        self.assertIn("a: lies, six", en[0])
        self.assertNotIn("b:", en[0])
        self.assertIn("R12-08", en[0])
        self.assertTrue(any(w.startswith("languages.ru.title:") and "a: шесть" in w for w in found), found)
        self.assertFalse(any(w.startswith("languages.de") for w in found), found)
        self.assertEqual(self.problems(), [])

    def test_shared_covers_count_for_every_language(self):
        self.spec["covers"] = ["cover/c-a.jpg", "cover/c-b.jpg"]
        self.spec["languages"]["de"]["title"] = "Six Lügen in Duke Nukem 3D"
        found = self.warnings()
        self.assertTrue(any(w.startswith("languages.de.title:") and "a: six" in w for w in found), found)

    def test_no_overlap_no_warning(self):
        self.spec["languages"]["en"]["title"] = "Duke Nukem 3D tells you the wrong story"
        self.spec["languages"]["ru"]["title"] = "Duke Nukem 3D говорит неправду"
        self.assertEqual(self.warnings(), [])

    def test_ab_titles_are_checked_against_master_covers(self):
        self.spec["upload"]["ab_titles"] = [NAME, "The mirror in Duke Nukem 3D", "Duke Nukem 3D keeps one room"]
        found = self.warnings()
        self.assertTrue(any(w.startswith("upload.ab_titles title 2:") and "b: mirror" in w for w in found), found)
        self.assertFalse(any(w.startswith("upload.ab_titles title 3") for w in found), found)
        self.assertFalse(any(w.startswith("upload.ab_titles title 1") for w in found), found)

    def test_paired_mode_compares_title_i_with_cover_i_only(self):
        self.spec["upload"]["ab_titles"] = [NAME, "Duke Nukem 3D in one picture", "The mirror in Duke Nukem 3D"]
        found = self.warnings()
        self.assertFalse(any(w.startswith("upload.ab_titles title 3") for w in found), found)
        self.cover["variants"][2]["layers"] = [hook([("ONE PICTURE", "white")])]
        self.write_cover()
        found = self.warnings()
        self.assertFalse(any(w.startswith("upload.ab_titles title 2") for w in found), found)
        en = [w for w in found if w.startswith("languages.en.title:")]
        self.assertEqual(len(en), 1, found)
        self.assertIn("(a: lies, six)", en[0])

    def test_without_pairing_every_cover_counts(self):
        self.spec["languages"]["en"]["title"] = "The mirror tells six lies"
        found = [w for w in self.warnings() if w.startswith("languages.en.title:")]
        self.assertEqual(len(found), 1)
        self.assertIn("a: lies, six; b: mirror", found[0])

    def test_ab_titles_that_reword_one_title_warn(self):
        self.spec["upload"]["ab_titles"] = [NAME, "Six times Duke Nukem 3D lies to you", "Duke Nukem 3D keeps one room"]
        found = self.warnings()
        para = [w for w in found if w.startswith("upload.ab_titles: titles")]
        self.assertEqual(len(para), 1, found)
        self.assertIn("titles 1 and 2 share 100%", para[0])
        self.assertIn(f"{packaging.PARAPHRASE_MIN:.0%}", para[0])
        self.assertIn("R14-12", para[0])

    def test_game_name_does_not_make_a_paraphrase(self):
        self.spec["languages"]["en"]["title"] = "Duke Nukem 3D lies"
        self.spec["covers"]["en"] = ["cover/c-a.jpg", "cover/c-b.jpg"]
        self.spec["upload"]["ab_titles"] = ["Duke Nukem 3D lies", "Duke Nukem 3D cheats"]
        self.assertFalse(any(w.startswith("upload.ab_titles: titles") for w in self.warnings()))
        self.spec["upload"]["game"] = "Doom"
        self.assertTrue(any(w.startswith("upload.ab_titles: titles 1 and 2 share 60%") for w in self.warnings()))

    def test_words_in_every_one_of_three_titles_are_ignored(self):
        self.spec["upload"]["game"] = "Doom"
        self.spec["languages"]["en"]["title"] = "Duke Nukem 3D lies"
        self.spec["upload"]["ab_titles"] = ["Duke Nukem 3D lies", "Duke Nukem 3D cheats", "Duke Nukem 3D one room"]
        self.assertFalse(any(w.startswith("upload.ab_titles: titles") for w in self.warnings()))

    def test_every_bad_cover_shape_is_one_warning(self):
        bad_variants = [{"id": "a", "layers": None}, {"id": "a", "layers": [{"hook": "SIX LIES"}]},
                        {"id": "a", "layers": [{"hook": {"lines": [[[]]]}}]}, {"id": "a", "layers": ["hook"]},
                        {"id": "a", "layers": [{"hook": {"lines": None}}]},
                        {"id": "a", "layers": [{"hook": {"lines": [[[3, "white"]]]}}]}, "a", {"layers": []}]
        shapes = [*({"stem": "c", "variants": [v]} for v in bad_variants), [1, 2], {"stem": "c", "variants": None},
                  {"stem": 3, "variants": []}]
        for cover in shapes:
            with self.subTest(cover=cover):
                (self.v / "cover" / "cover.json").write_text(json.dumps(cover), encoding="utf-8")
                found = self.warnings()
                self.assertEqual(len(found), 1, found)
                self.assertTrue(found[0].startswith("cover/cover.json:"), found)
                self.assertIn("not compared", found[0])
        (self.v / "cover" / "cover.json").write_text("{", encoding="utf-8")
        self.assertEqual(len(self.warnings()), 1)

    def test_cli_check_with_bad_cover_spec_keeps_ok_and_exit(self):
        self.cover["variants"][0]["layers"] = None
        self.write_cover()
        (self.v / "publish.json").write_text(json.dumps(self.spec, ensure_ascii=False), encoding="utf-8")
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(["check", str(self.v)]), 0)
        lines = out.getvalue().splitlines()
        self.assertEqual(lines[-1], "ok")
        self.assertEqual(len(lines), 2, lines)
        self.assertTrue(lines[0].startswith("WARN cover/cover.json:"), lines)

    def test_stale_cover_spec_warns_once(self):
        self.cover["stem"] = "old"
        self.write_cover()
        found = self.warnings()
        self.assertEqual(len(found), 1, found)
        self.assertIn("cover/cover.json", found[0])
        self.assertIn("old", found[0])

    def test_no_cover_spec_no_warning(self):
        (self.v / "cover" / "cover.json").unlink()
        self.assertEqual(self.warnings(), [])

    def test_cli_check_prints_warn_lines_then_ok(self):
        (self.v / "publish.json").write_text(json.dumps(self.spec, ensure_ascii=False), encoding="utf-8")
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(["check", str(self.v)]), 0)
        lines = out.getvalue().splitlines()
        self.assertEqual(lines[-1], "ok")
        self.assertTrue(lines[:-1] and all(x.startswith("WARN ") for x in lines[:-1]), lines)

    def test_cli_check_with_a_problem_still_warns_and_exits_1(self):
        self.spec["languages"]["en"]["title"] = "six lies " + "x" * 100
        (self.v / "publish.json").write_text(json.dumps(self.spec, ensure_ascii=False), encoding="utf-8")
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(["check", str(self.v)]), 1)
        self.assertNotIn("ok", out.getvalue().splitlines())
        self.assertIn("WARN languages.en.title:", out.getvalue())


class DocTest(unittest.TestCase):
    def test_doc_states_the_paraphrase_threshold(self):
        doc = (Path(__file__).resolve().parents[1] / "docs" / "youtube.md").read_text(encoding="utf-8")
        self.assertIn(f"sharing {PARAPHRASE_MIN * 100:.0f} % or more of their content words", doc)
        self.assertIn("the game name", doc)
        self.assertIn("East Asian Wide", doc)
        self.assertIn(f"about {packaging.PREVIEW_LIMITS[0]} characters", doc)


class PreviewTest(Fixture):
    def test_fields_prints_a_preview_per_language_and_ab_title(self):
        self.spec["languages"]["ru"]["title"] = "Одно правило объясняет почти все известные баги Duke Nukem 3D"
        self.spec["upload"]["ab_titles"] = [NAME, "Six lies"]
        self.spec["covers"] = ["cover/c-a.jpg", "cover/c-b.jpg"]
        code, out = self.fields()
        self.assertEqual(code, 0, out)
        self.assertIn(f"title preview en ({len(NAME)}): 40 → {NAME} | 60 → {NAME}", out)
        self.assertIn("title preview ru (61): 40 → Одно правило объясняет почти все… | 60 → Одно правило объясняет "
                      "почти все известные баги Duke Nukem…", out)
        self.assertIn("title preview en ab 2 (8): 40 → Six lies | 60 → Six lies", out)
        self.assertNotIn("title preview en ab 1", out)

    def test_fields_json_carries_the_previews(self):
        code, out = self.fields("--json")
        self.assertEqual(code, 0, out)
        data = json.loads(out)
        self.assertEqual(data["title_preview"][0], {"where": "en", "chars": len(NAME), "40": NAME, "60": NAME})


if __name__ == "__main__":
    unittest.main()
