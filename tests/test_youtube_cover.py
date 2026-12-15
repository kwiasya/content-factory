"""cf.youtube.cover: thumbnails from cover.json (crop or place, marker loops, hooks), JPEG size, keep-out zones."""
import hashlib
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from PIL import Image, ImageDraw, ImageFont, features

from cf.youtube import cover
from cf.youtube.__main__ import main

GREEN, ORANGE = (0, 255, 0), (0xFF, 0x5A, 0x36)
CAVEAT = str(cover.FONTS_ROOT / "fonts" / "Caveat-Bold.ttf")
PTSANS = str(cover.FONTS_ROOT / "fonts" / "PTSans-Bold.ttf")
GEEZA, KOHINOOR = "/System/Library/Fonts/GeezaPro.ttc", "/System/Library/Fonts/Kohinoor.ttc"
NOTO_HEBREW = str(cover.FONTS_ROOT / "fonts" / "NotoSansHebrew-Bold.ttf")
COMPARE_PIXELS = "aa532c443f6cc445bfa1e39f58a8ca740c7680cb3baebb206e86c6d7a37208e1"
LATIN_PIXELS = {"a": "23e3b56fd6f61463289a7c88c92756da94adb8b497b08311dd41725a9242db8d",
                "c": "de76130e994df187e237b7ac813fd344db6216e8d42174bd94355c62cf2c1ee8"}


class CoverTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.v = Path(self._tmp.name) / "vid"
        (self.v / "cover" / "src").mkdir(parents=True)
        src = Image.new("RGB", (384, 216), (90, 90, 90))
        for x in range(0, 384, 16):
            for y in range(216):
                src.putpixel((x, y), (200, 40, 40))
        src.save(self.v / "cover" / "src" / "f.png")
        self.style = Path(self._tmp.name) / "style.json"
        self.style.write_text(json.dumps({
            "color": {"marker": "#00FF00", "marker_white": "#FFFFFF", "marker_halo": "#000000"},
            "fonts": {"caption": {"file": "fonts/PTSans-Bold.ttf"}}}))
        self.spec = {"schema": "cf-cover/1", "canvas": [768, 432], "thumb": [1280, 720], "stem": "vid-cover-v1",
                     "style": str(self.style), "keep_out": [[0.80, 0.82, 1.0, 1.0]], "keep_in": [[0, 0, 1, 1]],
                     "variants": [
                         {"id": "a", "src": "cover/src/f.png", "crop": [0, 14, 274, 168],
                          "layers": [{"loop": {"cx": 540, "cy": 220, "rx": 120, "ry": 150, "width": 8, "seed": 7}},
                                     {"hook": {"lines": [[["THE MIRROR", "white"]], [["IS A ", "white"], ["HOLE", "accent"]]],
                                               "centre": [220, 200], "size": 60}}]},
                         {"id": "c", "src": "cover/src/f.png", "place": {"scale": 0.8, "anchor": "bottom-right", "bg": "halo"},
                          "layers": [{"hook": {"lines": [[["6", "accent"]]], "centre": [110, 160], "size": 200}}]}]}
        self.spec_path = self.v / "cover" / "cover.json"
        self._write()

    def tearDown(self):
        self._tmp.cleanup()

    def _write(self):
        self.spec_path.write_text(json.dumps(self.spec))

    def _run(self, *extra):
        out = io.StringIO()
        with redirect_stdout(out):
            rc = main(["cover", str(self.v), *extra])
        return rc, out.getvalue()

    def _err(self):
        err = io.StringIO()
        with redirect_stderr(err), redirect_stdout(io.StringIO()):
            rc = main(["cover", str(self.v)])
        return rc, err.getvalue()

    def _pixels(self, key):
        with Image.open(self.v / "cover" / f"vid-cover-v1-{key}-4k.png") as im:
            return hashlib.sha256(im.tobytes()).hexdigest()

    def _hook_variant(self, text, lang, font, size=60):
        v = {"id": "h", "lang": lang, "src": "cover/src/f.png",
             "layers": [{"hook": {"lines": [[[text, "white"]]], "centre": [384, 216], "size": size}}]}
        if font is not None:
            v["font"] = font
        return v

    @staticmethod
    def _unshaped_width(path, index, text):
        font = ImageFont.truetype(path, 60, index=index, layout_engine=ImageFont.Layout.BASIC)
        box = ImageDraw.Draw(Image.new("RGB", (1, 1))).textbbox((0, 0), text, font=font, stroke_width=6)
        return box[2] - box[0]

    def _text_width(self, variant):
        self.spec["variants"] = [variant]
        self._write()
        rc, _ = self._run()
        self.assertEqual(rc, 0)
        box = json.loads((self.v / "cover" / "cover-report.json").read_text())[f"h-{variant['lang']}"]["text_box"]
        return box[2] - box[0]

    def test_jpg_is_thumb_size_under_2mb(self):
        rc, _ = self._run()
        self.assertEqual(rc, 0)
        for k in ("a", "c"):
            jpg = self.v / "cover" / f"vid-cover-v1-{k}.jpg"
            with Image.open(jpg) as im:
                self.assertEqual((im.format, im.size), ("JPEG", (1280, 720)))
            self.assertLess(jpg.stat().st_size, 2_000_000)
            with Image.open(self.v / "cover" / f"vid-cover-v1-{k}-4k.png") as im:
                self.assertEqual(im.size, (768, 432))
        self.assertTrue((self.v / "cover" / "compare.png").is_file())
        report = json.loads((self.v / "cover" / "cover-report.json").read_text())
        self.assertEqual(sorted(report), ["a", "c"])
        self.assertTrue(all(r["clear"] and r["inside"] for r in report.values()))

    def test_colour_names_from_style(self):
        self.assertEqual(cover.colours(json.loads(self.style.read_text())),
                         {"white": (255, 255, 255), "accent": GREEN, "halo": (0, 0, 0)})
        self._run("--only", "c")
        with Image.open(self.v / "cover" / "vid-cover-v1-c-4k.png") as im:
            px = {c for _, c in im.convert("RGB").getcolors(maxcolors=1 << 24)}
        self.assertIn(GREEN, px)
        self.assertNotIn(ORANGE, px)
        self.assertFalse((self.v / "cover" / "vid-cover-v1-a.jpg").exists())

    def test_text_in_keep_out_exits_1_but_writes_files(self):
        self.spec["variants"][0]["layers"][1]["hook"]["centre"] = [700, 400]
        self._write()
        rc, out = self._run()
        self.assertEqual(rc, 1)
        self.assertIn("a", out)
        self.assertTrue((self.v / "cover" / "vid-cover-v1-a.jpg").is_file())
        report = json.loads((self.v / "cover" / "cover-report.json").read_text())
        self.assertFalse(report["a"]["clear"])
        self.assertTrue(report["c"]["clear"])

    def test_deterministic_output(self):
        self._run("--out", str(self.v / "one"))
        self._run("--out", str(self.v / "two"))
        for name in ("vid-cover-v1-a-4k.png", "vid-cover-v1-a.jpg", "vid-cover-v1-c-4k.png", "compare.png"):
            self.assertEqual((self.v / "one" / name).read_bytes(), (self.v / "two" / name).read_bytes(), name)

    def test_per_language_variant_name(self):
        self.spec["variants"][1]["lang"] = "de"
        self._write()
        self._run()
        self.assertTrue((self.v / "cover" / "vid-cover-v1-c-de.jpg").is_file())
        self.assertTrue((self.v / "cover" / "vid-cover-v1-c-de-4k.png").is_file())
        self.assertIn("c-de", json.loads((self.v / "cover" / "cover-report.json").read_text()))

    def test_latin_cover_pixels_unchanged(self):
        self._run()
        self.assertEqual({k: self._pixels(k) for k in LATIN_PIXELS}, LATIN_PIXELS)
        with Image.open(self.v / "cover" / "compare.png") as im:
            self.assertEqual(hashlib.sha256(im.tobytes()).hexdigest(), COMPARE_PIXELS)

    def test_variant_font_replaces_the_style_font(self):
        self.spec["variants"][1]["font"] = {"file": PTSANS}
        self._write()
        self._run()
        self.assertEqual(self._pixels("c"), LATIN_PIXELS["c"])
        self.spec["variants"][1]["font"] = {"file": CAVEAT, "index": 0}
        self._write()
        self._run()
        self.assertNotEqual(self._pixels("c"), LATIN_PIXELS["c"])
        self.assertEqual(self._pixels("a"), LATIN_PIXELS["a"])

    def test_font_file_must_exist(self):
        self.spec["variants"][1]["font"] = {"file": "/nowhere/font.ttc", "index": 1}
        self._write()
        rc, err = self._err()
        self.assertEqual(rc, 1)
        self.assertIn("/nowhere/font.ttc", err)
        self.assertIn("variant c", err)
        self.assertFalse((self.v / "cover" / "vid-cover-v1-a.jpg").exists())

    def test_font_face_index_must_exist(self):
        self.spec["variants"][1]["font"] = {"file": PTSANS, "index": 5}
        self._write()
        rc, err = self._err()
        self.assertEqual(rc, 1)
        self.assertIn("face 5", err)
        self.assertFalse((self.v / "cover" / "vid-cover-v1-a.jpg").exists())

    def test_font_family_must_match_the_face(self):
        self.spec["variants"][1]["font"] = {"file": PTSANS, "family": "PT Sans Regular"}
        self._write()
        rc, err = self._err()
        self.assertEqual(rc, 1)
        self.assertIn("PT Sans Bold", err)
        self.assertIn("PT Sans Regular", err)

    def test_complex_script_without_raqm_is_refused(self):
        self.spec["variants"][1]["layers"][0]["hook"]["lines"] = [[["כולם", "white"]]]
        self._write()
        with mock.patch.object(cover.features, "check", return_value=False):
            rc, err = self._err()
        self.assertEqual(rc, 1)
        self.assertIn("raqm", err)
        self.assertFalse((self.v / "cover" / "vid-cover-v1-a.jpg").exists())

    def test_shaping_follows_the_text_script(self):
        for text in ("ALL DEAD", "ВСЕ", "全員なし", "모두", "1991"):
            with self.subTest(text=text):
                self.assertIsNone(cover.shaping(text, "xx"))
        for text in ("מתים", "موتى", "3 חדרים"):
            with self.subTest(text=text):
                self.assertEqual(cover.shaping(text, None), {"direction": "rtl"})
        for text in ("সবাই", "ਸਾਰੇ", "മരിച്ചു", "இறந்தனர்", "చనిపోయారు", "सब"):
            with self.subTest(text=text):
                self.assertEqual(cover.shaping(text, None), {"direction": "ltr"})
        self.assertEqual(cover.shaping("מתים", "he"), {"direction": "rtl", "language": "he"})

    @unittest.skipUnless(features.check("raqm"), "needs raqm")
    def test_hebrew_reads_right_to_left(self):
        def draw(text, engine, **kw):
            font = ImageFont.truetype(NOTO_HEBREW, 120, layout_engine=engine)
            im = Image.new("L", (900, 220), 0)
            ImageDraw.Draw(im).text((40, 30), text, font=font, fill=255, stroke_width=9, stroke_fill=128, **kw)
            return im.tobytes()

        shaped = draw("כולם", ImageFont.Layout.RAQM, **cover.shaping("כולם", "he"))
        self.assertEqual(shaped, draw("םלוכ", ImageFont.Layout.BASIC))

    @unittest.skipUnless(features.check("raqm"), "needs raqm")
    def test_indic_conjuncts_are_shaped(self):
        for lang, word, font in (("bn", "ক্ষ", "Bengali"), ("ml", "ക്ക", "Malayalam"), ("pa", "ਸ੍ਰ", "Gurmukhi"),
                                 ("ta", "க்ஷ", "Tamil"), ("te", "క్ష", "Telugu")):
            with self.subTest(lang=lang):
                path = str(cover.FONTS_ROOT / "fonts" / f"NotoSans{font}-Bold.ttf")
                unshaped = self._unshaped_width(path, 0, word)
                self.assertLess(self._text_width(self._hook_variant(word, lang, None)), unshaped * 0.9)

    @unittest.skipUnless(features.check("raqm"), "needs raqm")
    def test_script_default_font_when_style_font_lacks_glyphs(self):
        self.spec["variants"] = [self._hook_variant("מתים כולם", "he", None)]
        self._write()
        self.assertEqual(self._run()[0], 0)
        default = self._pixels("h-he")
        self.spec["variants"] = [self._hook_variant("מתים כולם", "he", {"file": NOTO_HEBREW})]
        self._write()
        self.assertEqual(self._run()[0], 0)
        self.assertEqual(self._pixels("h-he"), default)

    def test_font_lacking_a_character_is_refused(self):
        self.spec["variants"].append(self._hook_variant("כולם", "he", {"file": PTSANS}))
        self._write()
        rc, err = self._err()
        self.assertEqual(rc, 1)
        self.assertIn("variant h-he", err)
        self.assertIn("כ", err)
        self.assertFalse((self.v / "cover" / "vid-cover-v1-a.jpg").exists())

    def test_default_font_lacking_a_character_is_refused(self):
        cases = [("he", "5 גופות", "5", NOTO_HEBREW)]
        if Path(GEEZA).is_file():
            cases.append(("ar", "3 غرف", "3", GEEZA))
        for lang, text, lacks, font in cases:
            with self.subTest(lang=lang):
                self.spec["variants"] = [self._hook_variant(text, lang, None)]
                self._write()
                rc, err = self._err()
                self.assertEqual(rc, 1)
                self.assertIn(f"variant h-{lang}: the default font {font}", err)
                self.assertIn(f"lacks {lacks}:", err)
                self.assertIn("give the variant a font", err)
                self.assertFalse((self.v / "cover" / f"vid-cover-v1-h-{lang}.jpg").exists())

    def test_characters_from_two_scripts_are_refused(self):
        self.spec["variants"].append(self._hook_variant("שלום ক", "he", None))
        self._write()
        rc, err = self._err()
        self.assertEqual(rc, 1)
        self.assertIn("variant h-he", err)
        self.assertIn("Beng", err)
        self.assertIn("Hebr", err)
        self.assertIn("give the variant a font", err)
        self.assertFalse((self.v / "cover" / "vid-cover-v1-a.jpg").exists())

    def test_script_without_a_default_font_is_refused(self):
        self.spec["variants"].append(self._hook_variant("ა", "ka", None))
        self._write()
        rc, err = self._err()
        self.assertEqual(rc, 1)
        self.assertIn("variant h-ka", err)
        self.assertIn("give the variant a font", err)
        self.assertFalse((self.v / "cover" / "vid-cover-v1-a.jpg").exists())

    @unittest.skipUnless(features.check("raqm") and Path(GEEZA).is_file(), "needs raqm and Geeza Pro")
    def test_arabic_letters_join(self):
        word = "بقعة"
        unjoined = self._unshaped_width(GEEZA, 1, word)
        width = self._text_width(self._hook_variant(word, "ar", {"file": GEEZA, "index": 1}))
        self.assertLess(width, unjoined * 0.8)

    @unittest.skipUnless(features.check("raqm") and Path(KOHINOOR).is_file(), "needs raqm and Kohinoor")
    def test_devanagari_conjunct_forms(self):
        word = "क्ष"
        unshaped = self._unshaped_width(KOHINOOR, 3, word)
        width = self._text_width(self._hook_variant(word, "hi", {"file": KOHINOOR, "index": 3}))
        self.assertLess(width, unshaped * 0.8)


if __name__ == "__main__":
    unittest.main()
