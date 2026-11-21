import json

from PIL import Image, ImageChops
import pytest

from cf.rbx.episode import FACE_KEYS, FACE_KEYS_EP1
from cf.rbx.faces_art import write_library


@pytest.fixture(scope="module")
def library(tmp_path_factory):
    output = tmp_path_factory.mktemp("faces")
    manifest = write_library(output)
    assert manifest == output / "manifest.json"
    return output, json.loads(manifest.read_text(encoding="utf-8"))


def test_manifest_covers_frozen_episode_keys(library):
    _, manifest = library
    assert manifest["schema"] == "cf-rbx-faces/1"
    entries = manifest["faces"]
    base_keys = tuple(e["key"] for e in entries if "variant_of" not in e)
    assert base_keys[:len(FACE_KEYS_EP1)] == FACE_KEYS_EP1
    assert {"pain", "dizzy", "confused", "proud"} <= set(base_keys) <= set(FACE_KEYS)
    assert len({e["key"] for e in entries}) == len(entries)
    for entry in entries:
        assert entry["file"] == f'{entry["key"]}.png'
        assert entry["source"] == "own, code-drawn"
        assert entry["tags"] and all(isinstance(tag, str) and tag for tag in entry["tags"])
        assert entry["mouth"] in {"open", "closed"}
        if "variant_of" in entry:
            assert entry["variant_of"] in FACE_KEYS_EP1
            assert entry["key"] == f'{entry["variant_of"]}_{entry["mouth"]}'
            assert entry["key"] not in FACE_KEYS


def test_decals_are_distinct_rgba_art_with_clear_edges(library):
    output, manifest = library
    face_pixels = set()
    for entry in manifest["faces"]:
        with Image.open(output / entry["file"]) as decal:
            assert decal.format == "PNG"
            assert decal.size == (512, 512)
            assert decal.mode == "RGBA"
            alpha = decal.getchannel("A")
            assert alpha.getextrema() == (0, 255)
            assert any(alpha.histogram()[1:255])
            left, top, right, bottom = alpha.getbbox()
            assert 32 <= left < right <= 480
            assert 32 <= top < bottom <= 480
            face_pixels.add(decal.tobytes())
    assert len(face_pixels) == len(manifest["faces"])


def test_mouth_swaps_keep_upper_face_registered(library):
    output, manifest = library
    entries = {e["key"]: e for e in manifest["faces"]}
    assert entries["scream_open"]["mouth"] == "open"
    assert entries["scream_closed"]["mouth"] == "closed"
    for variant in (e for e in entries.values() if "variant_of" in e):
        base = entries[variant["variant_of"]]
        with (
            Image.open(output / base["file"]) as original,
            Image.open(output / variant["file"]) as alternate,
        ):
            difference = ImageChops.difference(original, alternate)
            assert difference.getbbox(alpha_only=False)[1] >= 252


def test_contact_sheets_show_each_decal_at_128_pixels(library):
    output, manifest = library
    with (
        Image.open(output / "contact-sheet.png") as plain,
        Image.open(output / "contact-sheet-yellow-128.png") as heads,
    ):
        assert plain.size == heads.size
        for i, entry in enumerate(manifest["faces"]):
            row, column = divmod(i, 5)
            x, y = 34 + column * 160, 52 + row * 166
            tile = (x, y, x + 128, y + 128)
            assert plain.getpixel((x, y)) != heads.getpixel((x, y))
            with Image.open(output / entry["file"]) as decal:
                expected = Image.new("RGBA", (128, 128), "#ffd544")
                expected.alpha_composite(decal.resize((128, 128), Image.Resampling.LANCZOS))
            assert heads.crop(tile).tobytes() == expected.convert("RGB").tobytes()
