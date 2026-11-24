"""cf.publish: Instagram queue, YouTube Shorts playlist folders, the Shorts text, older copies to the Trash."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

from cf import publish as pub


class PublishTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.root, self.trash = base / "ready", base / "Trash"
        self.reel = base / "videos" / "r"
        (self.reel / "out").mkdir(parents=True)
        self.script = {"title": "Пляж — колечко", "caption": "manifested it. literally 👌",
                       "hashtags": ["#beachday", "#Shorts"], "location_tag": "Praia"}
        self._write_script()
        real_trash = pub._to_trash
        trashed = lambda p: real_trash(p, self.trash)  # noqa: E731
        self.patches = [mock.patch.object(pub, "_orientation", return_value="вертикаль"),
                        mock.patch.object(pub, "_duration_s", return_value=9.0),
                        mock.patch.object(pub, "_to_trash", side_effect=trashed)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self._tmp.cleanup()

    def _write_script(self):
        (self.reel / "script.json").write_text(json.dumps(self.script, ensure_ascii=False))

    def _render(self, *names):
        for n in names:
            (self.reel / "out" / n).write_bytes(n.encode())

    def test_instagram_goes_to_queue_with_no_music_file(self):
        self._render("r.mp4", "r.ambience.mp4")
        video, txt = pub.publish(self.reel, self.root)
        self.assertEqual(video, self.root / "Instagram" / "Очередь" / "Пляж — колечко (вертикаль).mp4")
        self.assertEqual(video.read_bytes(), b"r.ambience.mp4")
        self.assertEqual(txt.name, "Пляж — колечко — подпись к посту.txt")
        self.assertIn("Геотег: Praia", txt.read_text())

    def test_instagram_trashes_old_copies_in_queue_posted_and_flat_root(self):
        self._render("r.mp4")
        posted = self.root / "Instagram" / "Выложено"
        posted.mkdir(parents=True)
        (posted / "Пляж — колечко (вертикаль).mp4").write_bytes(b"old")
        (self.root / "Пляж — колечко — подпись к посту.txt").write_text("old")
        sibling = posted / "Пляж — колечко (с текстом) (вертикаль).mp4"
        sibling.write_bytes(b"other title")
        pub.publish(self.reel, self.root)
        self.assertFalse((posted / "Пляж — колечко (вертикаль).mp4").exists())
        self.assertFalse((self.root / "Пляж — колечко — подпись к посту.txt").exists())
        self.assertTrue(sibling.exists())
        self.assertEqual(sorted(p.name for p in self.trash.iterdir()),
                         ["Пляж — колечко (вертикаль).mp4", "Пляж — колечко — подпись к посту.txt"])

    def test_shorts_needs_a_music_render(self):
        self._render("r.mp4")  # main render without an .ambience one: no proof it has music
        with self.assertRaises(SystemExit):
            pub.publish(self.reel, self.root, platform="shorts", playlist="Travel Memes")

    def test_shorts_needs_a_known_playlist(self):
        self._render("r.shorts.mp4")
        with self.assertRaises(SystemExit):
            pub.publish(self.reel, self.root, platform="shorts")
        with self.assertRaises(SystemExit):
            pub.publish(self.reel, self.root, platform="shorts", playlist="Очередь")

    def test_shorts_goes_to_playlist_from_script_and_moves_between_playlists(self):
        self._render("r.mp4", "r.shorts.mp4", "r.shorts.normalized.mp4")
        self.script["youtube_playlist"] = "City Walks"
        self._write_script()
        video, txt = pub.publish(self.reel, self.root, platform="shorts")
        self.assertEqual(video, self.root / "YouTube Shorts" / "City Walks" / "Пляж — колечко (shorts).mp4")
        self.assertEqual(video.read_bytes(), b"r.shorts.normalized.mp4")
        self.assertEqual(txt.name, "Пляж — колечко — shorts.txt")
        video2, _ = pub.publish(self.reel, self.root, platform="shorts", playlist="Travel Memes")
        self.assertEqual(video2.parent.name, "Travel Memes")
        self.assertFalse(video.exists())
        self.assertFalse((self.root / "Instagram").exists())

    def test_shorts_main_render_counts_as_music_when_ambience_exists(self):
        self._render("r.normalized.mp4", "r.ambience.normalized.mp4")
        video, _ = pub.publish(self.reel, self.root, platform="shorts", playlist="Day In My Life")
        self.assertEqual(video.read_bytes(), b"r.normalized.mp4")

    def test_shorts_text(self):
        text = pub.shorts_text(self.script, "Europe Travel Vlogs")
        self.assertIn("Плейлист: Europe Travel Vlogs", text)
        self.assertIn("manifested it. literally 👌", text)
        self.assertTrue(text.rstrip().endswith("#beachday #Shorts"))  # #shorts not repeated
        self.script.update(youtube_title="x " * 80, youtube_description="Longer text for YouTube")
        text = pub.shorts_text(self.script)
        title = text.split("\n")[1]
        self.assertLessEqual(len(title), pub.YT_TITLE_MAX)
        self.assertTrue(title.endswith("…"))
        self.assertIn("Longer text for YouTube", text)
        self.assertNotIn("manifested", text)
        self.assertNotIn("Плейлист", text)


NAME = "Duke Nukem 3D lies to you six times"
PARTS = [{"key": "intro", "order": 0, "card_f": None}, {"key": "rule", "order": 1, "card_f": 1873},
         {"key": "lie1", "order": 2, "card_f": 5998}]
TITLES = {"intro": "The mirror is a hole", "rule": "The rule", "lie1": "Lie 1/6: Walls that move"}


class YouTubeStageTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.root, self.trash, self.v = base / "ready", base / "Trash", base / "videos" / "duke"
        for d in ("renders", "subtitles", "dub/ru", "dub/de", "cover", "build"):
            (self.v / d).mkdir(parents=True)
        (self.v / "video.json").write_text(json.dumps({"slug": "duke", "fps": 30, "channel": "how-games-really-work"}))
        (self.v / "renders" / "up.mp4").write_bytes(b"mp4")
        for lang in ("ru", "de"):
            (self.v / "dub" / lang / f"duke-dub-{lang}.wav").write_bytes(lang.encode())
        (self.v / "subtitles" / "duke-en.srt").write_text("1\n00:00:00,600 --> 00:00:02,000\nHello.\n")
        for k in "abc":
            Image.new("RGB", (1280, 720)).save(self.v / "cover" / f"c-{k}.jpg")
        (self.v / "build" / "props.json").write_text(json.dumps({"parts": PARTS}))
        langs = {lang: {"title": NAME if lang == "en" else f"{NAME} {lang}",
                        "description": f"About ({lang}).\n\nChapters\n{{chapters}}",
                        "hashtags": ["#DukeNukem3D"], "chapters": {k: f"{t} {lang}" for k, t in TITLES.items()}}
                 for lang in ("en", "ru", "de")}
        self.spec = {"schema": "cf-youtube/1", "video": "renders/up.mp4", "master": "en",
                     "srt": {"en": "subtitles/duke-en.srt", "names": {}},
                     "dubs": {"ru": "dub/ru/duke-dub-ru.wav", "de": "dub/de/duke-dub-de.wav"},
                     "covers": [f"cover/c-{k}.jpg" for k in "abc"],
                     "chapters": {"props": "build/props.json"}, "languages": langs,
                     "notes": ["End screen from 15:07"]}
        self._write()
        self.orientation, self.duration = "горизонталь", 919.0
        self.patches = [mock.patch.object(pub, "_orientation", side_effect=lambda p: self.orientation),
                        mock.patch.object(pub, "_duration_s", side_effect=lambda p: self.duration),
                        mock.patch.dict(os.environ, {"CF_TRASH": str(self.trash)})]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self._tmp.cleanup()

    def _write(self):
        (self.v / "publish.json").write_text(json.dumps(self.spec, ensure_ascii=False))

    def _video_tree(self):
        return sorted((str(p.relative_to(self.v)), p.stat().st_mtime_ns) for p in self.v.rglob("*"))

    def stage(self, **kw):
        return pub.publish(self.v, self.root, platform="youtube", **kw)

    def test_long_layout_and_names(self):
        (self.v / "subtitles" / "duke-ru.srt").write_text("1\n00:00:00,600 --> 00:00:02,000\nПривет.\n", encoding="utf-8")
        self.spec["srt"]["ru"] = "subtitles/duke-ru.srt"
        self._write()
        before = self._video_tree()
        staged = self.stage()
        folder = self.root / "YouTube" / "how-games-really-work" / NAME
        self.assertEqual(sorted(p.name for p in folder.iterdir()), sorted([
            f"{NAME}.mp4", f"{NAME} — субтитры EN.srt", f"{NAME} — субтитры RU.srt", f"{NAME} — дорожка DE.wav", f"{NAME} — дорожка RU.wav",
            f"{NAME} — обложка a.jpg", f"{NAME} — обложка b.jpg", f"{NAME} — обложка c.jpg",
            f"{NAME} — текст EN.txt", f"{NAME} — текст RU.txt", f"{NAME} — текст DE.txt",
            f"{NAME} — как загрузить.txt"]))
        self.assertEqual(sorted(staged), sorted(folder.iterdir()))
        self.assertEqual(sorted(p.name for p in folder.parent.iterdir()), [NAME])
        en = (folder / f"{NAME} — текст EN.txt").read_text()
        self.assertIn(f"Название (до 100 знаков):\n{NAME}\n", en)
        self.assertIn("Chapters\n0:00 The mirror is a hole en\n1:02 The rule en\n3:19 Lie 1/6: Walls that move en", en)
        self.assertTrue(en.rstrip().endswith("#DukeNukem3D"))
        self.assertIn("1:02 The rule ru", (folder / f"{NAME} — текст RU.txt").read_text())
        howto = (folder / f"{NAME} — как загрузить.txt").read_text()
        for needle in (f"{NAME}.mp4", "субтитры EN.srt", "дорожка RU.wav", "обложка a.jpg", "End screen from 15:07"):
            self.assertIn(needle, howto)
        self.assertIn(f"Субтитры — Studio → Субтитры → Добавить язык → язык → Загрузить файл (с таймкодами): "
                      f"EN — {NAME} — субтитры EN.srt; RU — {NAME} — субтитры RU.srt.", howto)
        self.assertIn("Без субтитров: DE.", howto)
        self.assertEqual((folder / f"{NAME} — субтитры RU.srt").read_text(encoding="utf-8"),
                         "1\n00:00:00,600 --> 00:00:02,000\nПривет.\n")
        self.assertEqual((folder / f"{NAME} — дорожка RU.wav").read_bytes(), b"ru")
        self.assertEqual(self._video_tree(), before)

    def test_short_folder_and_mp4_suffix(self):
        self.spec["chapters"] = False
        self.spec["srt"] = False
        self.spec["dubs"] = {}
        self.spec["languages"] = {"en": {"title": NAME, "description": "Short.", "hashtags": ["#Duke"]}}
        self._write()
        self.orientation, self.duration = "вертикаль", 50.0
        self.stage()
        folder = self.root / "YouTube" / "how-games-really-work" / f"{NAME} (shorts)"
        self.assertTrue((folder / f"{NAME} (shorts).mp4").is_file())
        self.assertFalse(any("субтитры" in p.name or "дорожка" in p.name for p in folder.iterdir()))
        self.assertTrue((folder / f"{NAME} — текст EN.txt").read_text().rstrip().endswith("#Duke #shorts"))
        self.assertIn("srt: false", (folder / f"{NAME} — как загрузить.txt").read_text())

    def test_no_srt_row_when_waived(self):
        self.spec["srt"] = False
        self._write()
        self.stage()
        howto = (self.root / "YouTube" / "how-games-really-work" / NAME / f"{NAME} — как загрузить.txt").read_text()
        self.assertNotIn("Субтитры —", howto)
        self.assertNotIn("Без субтитров", howto)
        self.assertIn("srt: false (без субтитров)", howto)

    def test_hardlink_same_inode_and_copy_flag(self):
        src = self.v / "renders" / "up.mp4"
        self.stage()
        mp4 = self.root / "YouTube" / "how-games-really-work" / NAME / f"{NAME}.mp4"
        self.assertEqual(mp4.stat().st_ino, src.stat().st_ino)
        self.stage(copy=True)
        self.assertNotEqual(mp4.stat().st_ino, src.stat().st_ino)
        self.assertEqual(mp4.read_bytes(), b"mp4")
        with mock.patch.object(pub.os, "link", side_effect=OSError(18, "Cross-device link")):
            self.stage()
        self.assertNotEqual(mp4.stat().st_ino, src.stat().st_ino)
        self.assertEqual(mp4.read_bytes(), b"mp4")

    def test_rerun_trashes_old_folder(self):
        self.stage()
        self.stage()
        self.assertEqual([p.name for p in self.trash.iterdir()], [NAME])
        self.assertTrue((self.trash / NAME / f"{NAME}.mp4").is_file())
        self.assertTrue((self.root / "YouTube" / "how-games-really-work" / NAME / f"{NAME}.mp4").is_file())

    def test_failure_keeps_old_folder(self):
        self.stage()
        folder = self.root / "YouTube" / "how-games-really-work" / NAME
        old = sorted(p.name for p in folder.iterdir())
        real_link, calls = os.link, []

        def flaky(src, dst):
            calls.append(src)
            if len(calls) == 3:
                raise OSError(5, "Input/output error")
            return real_link(src, dst)

        with mock.patch.object(pub.os, "link", side_effect=flaky), self.assertRaises(OSError):
            self.stage()
        self.assertEqual(sorted(p.name for p in folder.iterdir()), old)
        self.assertEqual(sorted(p.name for p in folder.parent.iterdir()), [NAME])
        self.assertFalse(self.trash.exists())

    def test_long_must_be_horizontal(self):
        self.orientation = "вертикаль"
        with self.assertRaises(SystemExit) as e:
            self.stage()
        self.assertIn("wider", str(e.exception))
        self.assertFalse(self.root.exists())

    def test_needs_channel(self):
        (self.v / "video.json").write_text(json.dumps({"slug": "duke", "fps": 30}))
        with self.assertRaises(SystemExit) as e:
            self.stage()
        self.assertIn("channel", str(e.exception))
        self.assertFalse(self.root.exists())


class ShortsLoudnessRuleTest(unittest.TestCase):
    def test_shorts_cut_is_checked_as_music(self):
        from cf import render_check as rc

        self.assertTrue(rc.music_cut(Path("out/meme-x.shorts.mp4")))
        self.assertTrue(rc.music_cut(Path("out/meme-x.shorts.normalized.mp4")))
        self.assertFalse(rc.music_cut(Path("out/meme-x.mp4")))


if __name__ == "__main__":
    unittest.main()
