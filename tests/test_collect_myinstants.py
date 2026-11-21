import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("collect_myinstants", ROOT / "tools" / "collect_myinstants.py")
collect = importlib.util.module_from_spec(spec)
spec.loader.exec_module(collect)

LIST = """
<div class="instants result-page">
<div class="instant">
<button class="small-button" onclick="play('/media/sounds/faaah.mp3', 'loader-502601', 'faaah-63455')" type="button"></button>
<a href="/en/instant/faaah-63455/" class="instant-link link-secondary">FAAAH</a>
<div class="result-page-instant-sharebox" style="margin-top: 8px;">
</div></div>
<div class="instant">
<button class="small-button" onclick="play('/media/sounds/tom-jerry_x1.mp3', 'loader-2', 'tj-2')" type="button"></button>
<a href="/en/instant/tj-2/" class="instant-link link-secondary">Tom &amp; Jerry</a>
<div class="result-page-instant-sharebox">
</div></div>
<div class="instant"><a href="/en/instant/broken/" class="instant-link">no play</a>
<div class="result-page-instant-sharebox"></div></div>
</div>
"""

INSTANT = ('<meta name="description" content="Listen &amp; share FAAAH. Faaaah by Taileons. #Funny #MEME . '
           '4,187,829 views. Uploaded by SpicyIceCream. Find more instant sound buttons on Myinstants!"/>')


def test_parse_list_reads_title_page_and_mp3_and_skips_blocks_without_play():
    assert collect.parse_list(LIST) == [
        {"title": "FAAAH", "page_url": "https://www.myinstants.com/en/instant/faaah-63455/",
         "mp3_url": "https://www.myinstants.com/media/sounds/faaah.mp3"},
        {"title": "Tom & Jerry", "page_url": "https://www.myinstants.com/en/instant/tj-2/",
         "mp3_url": "https://www.myinstants.com/media/sounds/tom-jerry_x1.mp3"},
    ]


def test_parse_instant_reads_views_and_uploader():
    info = collect.parse_instant(INSTANT)
    assert info["views"] == 4187829
    assert info["uploader"] == "SpicyIceCream"
    assert info["description"].startswith("Listen & share FAAAH.")


def test_audio_checks_and_slug():
    assert collect.is_audio(b"ID3\x04", ".mp3")
    assert collect.is_audio(b"\xff\xfb\x90\x00", ".mp3")
    assert not collect.is_audio(b"<htm", ".mp3")
    assert collect.sound_ext("https://www.myinstants.com/media/sounds/a.MP3") == ".mp3"
    assert collect.sound_ext("https://www.myinstants.com/media/sounds/a.php") is None
    assert collect.slug("Tom-Jerry_x1") == "tom-jerry-x1"
    assert collect.free_rel("sfx/a.mp3", {"sfx/a.mp3", "sfx/a-2.mp3"}) == "sfx/a-3.mp3"


AUDIO = {"a": b"ID3aaaa", "b": b"ID3bbbb", "c": b"ID3aaaa", "evil": b"<html>"}


def fake_site(lists: dict[str, list[tuple[str, str]]], calls: list[str]):
    def page(items):
        return "".join(f"<div class=\"instant\"><button onclick=\"play('/media/sounds/{s}.mp3', 'l', 'x')\"></button>"
                       f'<a href="/en/instant/{s}/" class="instant-link">{t}</a>'
                       f'<div class="result-page-instant-sharebox"></div>' for s, t in items)

    def get(self, url, limit=collect.MAX_BYTES):
        calls.append(url)
        if "/media/sounds/" in url:
            return 200, AUDIO[url.rsplit("/", 1)[1][:-4]]
        if "/instant/" in url:
            return 200, b'<meta name="description" content="x. 1,234 views. Uploaded by U. Find more"/>'
        if "page=" in url:
            return 404, b""
        for key, items in lists.items():
            if key in url:
                return (200, page(items).encode()) if items is not None else (503, b"")
        return 404, b""
    return get


def run(monkeypatch, pack: Path, lists, calls) -> dict:
    monkeypatch.setattr(collect.Client, "get", fake_site(lists, calls))
    collect.main(["--pack-root", str(pack), "--list", "categories/memes/us", "--delay", "0"])
    return {str(f.relative_to(pack)): f.read_bytes() for f in pack.rglob("*") if f.is_file()}


def test_rerun_on_an_unchanged_site_downloads_nothing_and_keeps_the_pack_byte_identical(monkeypatch, tmp_path):
    lists = {"search": [("a", "A"), ("b", "B"), ("c", "C dup"), ("evil", "E")], "categories": [("b", "B")]}
    calls: list[str] = []
    first = run(monkeypatch, tmp_path, lists, calls)
    calls.clear()
    second = run(monkeypatch, tmp_path, lists, calls)
    assert [c for c in calls if "/media/" in c and not c.endswith("evil.mp3")] == []
    assert second == first
    rows = {r["rel"]: r for r in json.loads(first["MANIFEST.json"])["rows"]}
    assert rows["sfx/a.mp3"]["ranks"] == {"search:meme": 1}
    assert [x["mp3_url"] for x in rows["sfx/a.mp3"]["aliases"]] == ["https://www.myinstants.com/media/sounds/c.mp3"]


def test_a_list_that_fails_to_load_keeps_its_old_ranks(monkeypatch, tmp_path):
    calls: list[str] = []
    lists = {"search": [("a", "A")], "categories": [("b", "B")]}
    run(monkeypatch, tmp_path, lists, calls)
    lists["categories"] = None
    after = run(monkeypatch, tmp_path, lists, calls)
    rows = {r["rel"]: r for r in json.loads(after["MANIFEST.json"])["rows"]}
    assert rows["sfx/b.mp3"]["ranks"] == {"list:categories/memes/us": 1}
