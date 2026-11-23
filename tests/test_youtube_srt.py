"""cf.youtube.srt: EN SRT cues from the final clock's display words, 2 lines of 42, tail and gap, half-up timestamps."""
import io
import json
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


if __name__ == "__main__":
    unittest.main()
