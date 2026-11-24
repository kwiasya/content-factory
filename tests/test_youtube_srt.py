"""cf.youtube.srt: SRT cues from a clock's display words, per-language layout profiles, tail and gap, half-up timestamps."""
import io
import json
import re
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path

from cf.youtube import srt
from cf.youtube.__main__ import main


def words(text, start=0.0, step=0.4, dur=0.3):
    out, t = [], start
    for w in text.split():
        out.append({"w": w, "s": round(t, 3), "e": round(t + dur, 3)})
        t += step
    return out


def tokens(toks, start=0.0, step=0.4, dur=0.3):
    return [{"w": w, "s": round(start + k * step, 3), "e": round(start + k * step + dur, 3)} for k, w in enumerate(toks)]


def ja_line(lid, toks, start=0.0):
    return {"id": lid, "speaker": "narrator", "text": "".join(toks), "words": tokens(toks, start)}


def line(lid, text, start=0.0, speaker="narrator", quote=False, **kw):
    d = {"id": lid, "text": text, "speaker": speaker, "words": words(text, start, **kw)}
    if quote:
        d["quote"] = True
    return d


class CueTest(unittest.TestCase):
    def test_cue_fits_two_lines_of_42(self):
        text = ("The engine under it is a clever little thing that draws every wall as a column, "
                "and it never once asks the card for real depth, because there is none at all here.")
        cues = srt.cues({"lines": [line("l1", text)]}, {})
        self.assertGreater(len(cues), 1)
        for c in cues:
            self.assertLessEqual(len(c.lines), 2)
            for x in c.lines:
                self.assertLessEqual(len(x), 42)
        self.assertEqual(" ".join(" ".join(c.lines) for c in cues), text)

    def test_breaks_prefer_sentence_then_clause(self):
        text = "Duke Nukem 3D looks like real 3D. It isn't, and the engine under it lies to you all the time."
        cues = srt.cues({"lines": [line("l1", text)]}, {})
        self.assertEqual(cues[0].lines, ["Duke Nukem 3D looks like real 3D."])
        c = srt.cues({"lines": [line("l1", "When the slope was on screen, the frame rate fell.")]}, {})
        self.assertEqual(c[0].lines, ["When the slope was on screen,", "the frame rate fell."])

    def test_quote_cue_named_from_map_and_default(self):
        clock = {"lines": [line("q1", "This trick was merely an unplanned feature.", speaker="richard-gray", quote=True),
                           line("q2", "That would have to be fake.", 10.0, speaker="ken-silverman", quote=True),
                           line("l3", "Back to the map.", 20.0)]}
        cues = srt.cues(clock, {"richard-gray": 'RICHARD "LEVELORD" GRAY'})
        self.assertTrue(cues[0].lines[0].startswith('RICHARD "LEVELORD" GRAY: This'), cues[0])
        self.assertTrue(cues[1].lines[0].startswith("KEN SILVERMAN: That"), cues[1])
        self.assertFalse(cues[2].lines[0].startswith("NARRATOR"))
        self.assertEqual(srt.speaker_name("todd-replogle", {}), "TODD REPLOGLE:")

    def test_end_is_tail_capped_by_next_start_minus_gap(self):
        a = {"id": "a", "speaker": "narrator", "words": [{"w": "One.", "s": 1.0, "e": 1.5}]}
        b = {"id": "b", "speaker": "narrator", "words": [{"w": "Two.", "s": 1.7, "e": 2.0}]}
        c = {"id": "c", "speaker": "narrator", "words": [{"w": "Three.", "s": 5.0, "e": 5.5}]}
        cues = srt.cues({"lines": [a, b, c]}, {})
        self.assertAlmostEqual(cues[0].end, 1.65)
        self.assertAlmostEqual(cues[1].end, 2.35)
        self.assertAlmostEqual(cues[2].end, 5.85)
        self.assertEqual([x.start for x in cues], [1.0, 1.7, 5.0])

    def test_text_is_display_words_not_say(self):
        ln = {"id": "l1", "speaker": "narrator", "text": "It ran on a 486-SX.", "say": "It ran on a four eighty six S X.",
              "words": [{"w": "It", "s": 0.0, "e": 0.2}, {"w": "ran", "s": 0.3, "e": 0.5}, {"w": "on", "s": 0.6, "e": 0.7},
                        {"w": "a", "s": 0.8, "e": 0.9}, {"w": "486-SX.", "s": 1.0, "e": 2.0}]}
        cues = srt.cues({"lines": [ln]}, {})
        self.assertEqual(cues[0].lines, ["It ran on a 486-SX."])

    def test_timestamp_rounds_half_up(self):
        text = srt.srt_text([srt.Cue(start=2.0025, end=3.0005, lines=["Hi."], line_id="l1"),
                             srt.Cue(start=3661.25, end=3662.0, lines=["A", "B"], line_id="l2")])
        self.assertEqual(text, "1\n00:00:02,003 --> 00:00:03,001\nHi.\n\n"
                               "2\n01:01:01,250 --> 01:01:02,000\nA\nB\n")

    def test_line_without_words_is_an_error(self):
        with self.assertRaises(srt.SrtError):
            srt.cues({"lines": [{"id": "l9", "speaker": "narrator", "text": "x", "words": []}]}, {})
        with self.assertRaises(srt.SrtError):
            srt.cues({"lines": [{"id": "l9", "speaker": "narrator", "words": [{"w": "x" * 43, "s": 0, "e": 1}]}]}, {})


class ProfileTest(unittest.TestCase):
    def test_cells_count_wide_as_two(self):
        ja, en = srt.profile("ja"), srt.profile("en")
        self.assertEqual(srt.cells("鏡じゃない。", ja), 12)
        self.assertEqual(srt.cells("Duke 3Dの鏡", ja), 11)
        self.assertEqual(srt.cells("鏡じゃない。", en), 6)
        self.assertTrue(srt.fits("あ" * 16, ja))
        self.assertFalse(srt.fits("あ" * 17, ja))

    def test_ja_joins_without_spaces_breaks_between_tokens(self):
        toks = ["デューク・ニューケム3Dの", "鏡は", "本物の", "鏡じゃない。", "壁に", "あいた", "ただの", "穴で、", "その", "向こうに",
                "部屋が", "もう一つ", "描かれて", "いるだけだ。", "エンジンは", "同じ", "部屋を", "二度", "描いている。"]
        cues = srt.cues({"lines": [ja_line("l1", toks)]}, {}, prof=srt.profile("ja"))
        self.assertGreater(len(cues), 1)
        self.assertEqual("".join("".join(c.lines) for c in cues), "".join(toks))
        bounds = {sum(len(t) for t in toks[:k]) for k in range(len(toks) + 1)}
        pos = 0
        for c in cues:
            self.assertLessEqual(len(c.lines), 2)
            for x in c.lines:
                self.assertTrue(srt.fits(x, srt.profile("ja")), x)
                self.assertIn(pos, bounds)
                pos += len(x)
                self.assertIn(pos, bounds)

    def test_ja_latin_space_inside_token_stripped_at_line_edge(self):
        toks = ["あいうえおかきくけこ", "Duke ", "Nukem ", "さしすせそたちつてと。"]
        cues = srt.cues({"lines": [ja_line("l1", toks)]}, {}, prof=srt.profile("ja"))
        self.assertEqual([c.lines for c in cues], [["あいうえおかきくけこDuke", "Nukem さしすせそたちつてと。"]])

    def test_ja_prefers_break_after_kuten(self):
        toks = ["鏡じゃない。", "これは", "壁にあいた", "穴だ。"]
        cues = srt.cues({"lines": [ja_line("l1", toks)]}, {}, prof=srt.profile("ja"))
        self.assertEqual([c.lines for c in cues], [["鏡じゃない。", "これは壁にあいた穴だ。"]])

    def test_ru_sentence_ends_inside_guillemets_and_dash_is_a_clause(self):
        ru = srt.profile("ru")
        text = "Кен Силверман сказал: «Это не зеркало.» Это просто дыра в стене."
        self.assertEqual(srt.cues({"lines": [line("l1", text)]}, {}, prof=ru)[0].lines,
                         ["Кен Силверман сказал: «Это не зеркало.»", "Это просто дыра в стене."])
        self.assertNotEqual(srt.cues({"lines": [line("l1", text)]}, {})[0].lines[0][-1], "»")
        text = "Зеркало в этой игре вовсе не зеркало — это дыра в стене за ним."
        self.assertTrue(srt.cues({"lines": [line("l1", text)]}, {}, prof=ru)[0].lines[0].endswith("—"))
        self.assertFalse(srt.cues({"lines": [line("l1", text)]}, {})[0].lines[0].endswith("—"))

    def test_de_sentence_ends_inside_german_quotes(self):
        de = srt.profile("de")
        self.assertTrue(re.search(de.sentence, "Wände.“") and re.search(de.sentence, "ab.‘"))
        text = "Er sagte: „Es gibt hier keine Wände.“ Danach war es einfach ein Loch."
        self.assertEqual(srt.cues({"lines": [line("l1", text)]}, {}, prof=de)[0].lines,
                         ["Er sagte: „Es gibt hier keine Wände.“", "Danach war es einfach ein Loch."])

    def test_ar_question_and_comma_marks(self):
        ar = srt.profile("ar")
        self.assertTrue(re.search(ar.sentence, "اللعبة؟") and re.search(ar.comma, "لا،"))
        text = "هل هذه مرآة حقيقية في اللعبة؟ لا، إنها مجرد فتحة في الجدار."
        self.assertEqual(srt.cues({"lines": [line("l1", text)]}, {}, prof=ar)[0].lines[0], "هل هذه مرآة حقيقية في اللعبة؟")

    def test_hi_danda_ends_sentence(self):
        hi = srt.profile("hi")
        text = "यह दर्पण असली नहीं है। यह दीवार में एक छेद है, बस इतना।"
        self.assertEqual(srt.cues({"lines": [line("l1", text)]}, {}, prof=hi)[0].lines[0], "यह दर्पण असली नहीं है।")
        self.assertNotEqual(srt.cues({"lines": [line("l1", text)]}, {})[0].lines[0], "यह दर्पण असली नहीं है।")

    def test_unknown_language_uses_spaced_42(self):
        self.assertEqual(srt.profile("xx"), srt.profile("ru"))
        self.assertEqual((srt.profile("xx").joiner, srt.profile("xx").width, srt.profile("xx").wide), (" ", 42, False))

    def test_ja_token_wider_than_line_is_an_error(self):
        with self.assertRaises(srt.SrtError) as e:
            srt.cues({"lines": [ja_line("l7", ["あ" * 17])]}, {}, prof=srt.profile("ja"))
        self.assertIn("l7", str(e.exception))
        self.assertIn("32 cells", str(e.exception))


def display(lang="ru", lines=None):
    return {"schema": "cf-display-clock/1", "language": lang, "source_clock": "dub/ru/vo-ru-on-en.json",
            "master_clock": "plates/vo-en.json", "words_from": "test",
            "lines": lines if lines is not None else [line("l1", "Привет, мир.")]}


class DisplayClockTest(unittest.TestCase):
    def test_display_problems_schema_language_text_and_times(self):
        self.assertEqual(srt.display_problems(display(), "ru"), [])
        no_schema = display()
        del no_schema["schema"]
        found = srt.display_problems(no_schema, "ru")
        self.assertEqual(len(found), 1)
        self.assertIn("cf-display-clock/1", found[0])
        self.assertTrue(any("language" in p for p in srt.display_problems(display("uk"), "ru")))
        bad_text = line("l2", "Привет, мир.")
        bad_text["text"] = "Привет, мир!"
        self.assertTrue(any("l2" in p for p in srt.display_problems(display(lines=[bad_text]), "ru")))
        spaced = line("l3", "Привет,  мир.")
        self.assertEqual(srt.display_problems(display(lines=[spaced]), "ru"), [])
        back = line("l4", "Раз два три.")
        back["words"][1]["s"] = back["words"][0]["s"] - 0.1
        self.assertTrue(any("l4" in p for p in srt.display_problems(display(lines=[back]), "ru")))
        inv = line("l5", "Раз два.")
        inv["words"][0]["e"] = inv["words"][0]["s"] - 0.1
        self.assertTrue(any("l5" in p for p in srt.display_problems(display(lines=[inv]), "ru")))
        ja = ja_line("l6", ["鏡じゃない。", "Duke ", "Nukem"])
        self.assertEqual(srt.display_problems(display("ja", [ja]), "ja"), [])
        ja["text"] = "鏡じゃない。 Duke Nukem"
        self.assertTrue(any("l6" in p for p in srt.display_problems(display("ja", [ja]), "ja")))

    def test_display_word_missing_a_field_is_a_problem(self):
        for key in ("w", "s", "e"):
            ln = line("l7", "Раз два.")
            del ln["words"][1][key]
            found = srt.display_problems(display(lines=[ln]), "ru")
            self.assertTrue(any("l7" in p and repr(key) in p for p in found), found)


class CliTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.v = Path(self._tmp.name) / "vid"
        (self.v / "plates").mkdir(parents=True)
        (self.v / "video.json").write_text(json.dumps({"slug": "vid", "paths": {"vo": {"en": "plates/vo-en.json"}}}))
        (self.v / "plates" / "vo-en.json").write_text(json.dumps({"lines": [line("l1", "Hello there.")]}))

    def tearDown(self):
        self._tmp.cleanup()

    def test_cli_refuses_overwrite_without_force(self):
        out = self.v / "subtitles" / "vid-en.srt"
        self.assertEqual(main(["srt", str(self.v)]), 0)
        self.assertTrue(out.read_text().startswith("1\n00:00:00,000 --> "))
        out.write_text("seen by the author")
        err = io.StringIO()
        with redirect_stderr(err):
            self.assertEqual(main(["srt", str(self.v)]), 1)
        self.assertEqual(out.read_text(), "seen by the author")
        self.assertIn("--force", err.getvalue())
        self.assertEqual(main(["srt", str(self.v), "--force"]), 0)
        self.assertIn("Hello there.", out.read_text())

    def test_cli_error_line_exit_1(self):
        (self.v / "plates" / "vo-en.json").write_text(json.dumps({"lines": [{"id": "l1", "speaker": "narrator"}]}))
        err = io.StringIO()
        with redirect_stderr(err):
            self.assertEqual(main(["srt", str(self.v)]), 1)
        self.assertEqual(len(err.getvalue().strip().splitlines()), 1)
        self.assertIn("l1", err.getvalue())

    def _ru(self, clock):
        (self.v / "dub" / "ru").mkdir(parents=True, exist_ok=True)
        (self.v / "dub" / "ru" / "vo-ru.json").write_text(json.dumps(clock, ensure_ascii=False))

    def test_cli_non_en_refuses_spoken_dub_clock(self):
        self._ru({"language": "ru", "lines": [line("l1", "Зеркало в Duke Nukem три-дэ.")]})
        err = io.StringIO()
        with redirect_stderr(err):
            self.assertEqual(main(["srt", str(self.v), "--lang", "ru", "--clock", "dub/ru/vo-ru.json"]), 1)
        self.assertEqual(len(err.getvalue().strip().splitlines()), 1)
        self.assertIn("cf-display-clock/1", err.getvalue())
        self.assertFalse((self.v / "subtitles" / "vid-ru.srt").exists())

    def test_cli_non_en_uses_paths_vo_display(self):
        err = io.StringIO()
        with redirect_stderr(err):
            self.assertEqual(main(["srt", str(self.v), "--lang", "ru"]), 1)
        self.assertIn("paths.vo_display.ru", err.getvalue())
        self._ru(display(lines=[line("l1", "Зеркало в Duke Nukem 3D.")]))
        (self.v / "video.json").write_text(json.dumps({"slug": "vid", "paths": {
            "vo": {"en": "plates/vo-en.json"}, "vo_display": {"ru": "dub/ru/vo-ru.json"}}}))
        self.assertEqual(main(["srt", str(self.v), "--lang", "ru"]), 0)
        self.assertIn("Зеркало в Duke Nukem 3D.", (self.v / "subtitles" / "vid-ru.srt").read_text(encoding="utf-8"))

    def test_cli_non_en_takes_speaker_and_quote_from_master(self):
        (self.v / "plates" / "vo-en.json").write_text(json.dumps({"lines": [
            line("l1", "Hello there."), line("l2", "It is a hole.", 2.0, speaker="ken", quote=True)]}))
        (self.v / "publish.json").write_text(json.dumps({"srt": {"en": "subtitles/vid-en.srt",
                                                                  "names": {"ken": "KEN SILVERMAN"}}}))
        bare = line("l2", "Это дыра.", 2.0)
        del bare["speaker"]
        self._ru(display(lines=[line("l1", "Привет.", quote=True), bare]))
        self.assertEqual(main(["srt", str(self.v), "--lang", "ru", "--clock", "dub/ru/vo-ru.json"]), 0)
        body = (self.v / "subtitles" / "vid-ru.srt").read_text(encoding="utf-8")
        self.assertIn("\nПривет.\n", body)
        self.assertIn("KEN SILVERMAN: Это дыра.", body)

    def test_cli_non_en_master_from_video_json_when_display_names_none(self):
        (self.v / "plates" / "vo-en.json").write_text(json.dumps({"lines": [
            line("l1", "It is a hole.", speaker="ken", quote=True)]}))
        clock = display(lines=[line("l1", "Это дыра.")])
        del clock["master_clock"]
        self._ru(clock)
        self.assertEqual(main(["srt", str(self.v), "--lang", "ru", "--clock", "dub/ru/vo-ru.json"]), 0)
        self.assertIn("KEN: Это дыра.", (self.v / "subtitles" / "vid-ru.srt").read_text(encoding="utf-8"))

    def test_cli_non_en_without_master_clock_fails(self):
        (self.v / "plates" / "vo-en.json").unlink()
        self._ru(display(lines=[line("l1", "Это дыра.")]))
        err = io.StringIO()
        with redirect_stderr(err):
            self.assertEqual(main(["srt", str(self.v), "--lang", "ru", "--clock", "dub/ru/vo-ru.json"]), 1)
        self.assertEqual(len(err.getvalue().strip().splitlines()), 1)
        self.assertIn("master clock", err.getvalue())
        self.assertFalse((self.v / "subtitles" / "vid-ru.srt").exists())

    def test_cli_non_en_line_missing_from_master_fails(self):
        self._ru(display(lines=[line("l9", "Это дыра.")]))
        err = io.StringIO()
        with redirect_stderr(err):
            self.assertEqual(main(["srt", str(self.v), "--lang", "ru", "--clock", "dub/ru/vo-ru.json"]), 1)
        self.assertEqual(len(err.getvalue().strip().splitlines()), 1)
        self.assertIn("l9", err.getvalue())

    def test_cli_ja_writes_srt(self):
        (self.v / "dub" / "ja").mkdir(parents=True)
        (self.v / "dub" / "ja" / "vo-ja.json").write_text(json.dumps(
            display("ja", [ja_line("l1", ["鏡じゃない。", "これは", "壁にあいた", "穴だ。"])]), ensure_ascii=False))
        self.assertEqual(main(["srt", str(self.v), "--lang", "ja", "--clock", "dub/ja/vo-ja.json"]), 0)
        body = (self.v / "subtitles" / "vid-ja.srt").read_text(encoding="utf-8")
        self.assertTrue(body.endswith("鏡じゃない。\nこれは壁にあいた穴だ。\n"), body)


if __name__ == "__main__":
    unittest.main()
