"""cf.youtube.cover: thumbnails from cover.json (crop or place, marker loops, hooks), JPEG size, keep-out zones."""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from PIL import Image

from cf.youtube import cover
from cf.youtube.__main__ import main

GREEN, ORANGE = (0, 255, 0), (0xFF, 0x5A, 0x36)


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


if __name__ == "__main__":
    unittest.main()
