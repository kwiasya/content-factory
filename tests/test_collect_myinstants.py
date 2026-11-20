import importlib.util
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
