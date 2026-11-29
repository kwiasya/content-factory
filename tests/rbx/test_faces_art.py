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
    base_keys = tuple(e["key"] for e in entries if "variant_of" not in e and "blink_of" not in e)
    assert base_keys[:len(FACE_KEYS_EP1)] == FACE_KEYS_EP1
    assert {"pain", "dizzy", "confused", "proud", "sleeping", "laugh", "smirk"} <= set(base_keys) <= set(FACE_KEYS)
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


def test_new_faces_read_as_their_expression(library):
    output, manifest = library
    entries = {e["key"]: e for e in manifest["faces"]}
    assert entries["sleeping"]["mouth"] == "closed"
    assert entries["laugh"]["mouth"] == "open"
    assert entries["smirk"]["mouth"] == "closed"

    def left_eye_height(key):
        with Image.open(output / entries[key]["file"]) as decal:
            top, bottom = decal.getchannel("A").crop((150, 150, 250, 260)).getbbox()[1::2]
            return bottom - top

    assert left_eye_height("sleeping") < 0.75 * left_eye_height("neutral")
    with Image.open(output / "sleeping.png") as sleeping:
        assert sleeping.convert("RGB").getbbox()
        colours = {c for _, c in sleeping.convert("RGBA").getcolors(1 << 20) if c[3] == 255}
    assert (0x71, 0xd6, 0xff, 255) in colours
    with Image.open(output / "laugh.png") as laugh:
        laugh_colours = {c for _, c in laugh.convert("RGBA").getcolors(1 << 20) if c[3] == 255}
    assert (0xf0, 0x87, 0x92, 255) in laugh_colours
    with Image.open(output / "smirk.png") as smirk:
        alpha = smirk.getchannel("A")
        left = sum(alpha.crop((128, 280, 256, 380)).histogram()[200:])
        right = sum(alpha.crop((256, 280, 384, 380)).histogram()[200:])
    assert right > 1.3 * left


def test_blink_closes_the_neutral_eyes_and_keeps_its_mouth(library):
    output, manifest = library
    entries = {e["key"]: e for e in manifest["faces"]}
    blink = entries["blink"]
    assert blink["blink_of"] == "neutral" and blink["mouth"] == "closed" and "blink" not in FACE_KEYS
    with Image.open(output / "neutral.png") as neutral, Image.open(output / "blink.png") as closed:
        top, bottom = ImageChops.difference(neutral, closed).getbbox(alpha_only=False)[1::2]
        assert 160 <= top and bottom <= 260


def test_every_calm_face_has_a_blink_that_only_closes_its_eyes(library):
    from cf.rbx.plan import BLINKS

    output, manifest = library
    entries = {e["key"]: e for e in manifest["faces"]}
    assert {"neutral", "smirk", "grin_smug", "nervous_sweat", "side_eye", "suspicious", "confused", "evil_grin",
            "begging"} <= set(BLINKS)
    for face, blink in BLINKS.items():
        entry = entries[blink]
        assert entry["blink_of"] == face and entry["mouth"] == entries[face]["mouth"] and blink not in FACE_KEYS
        with Image.open(output / entries[face]["file"]) as base, Image.open(output / entry["file"]) as closed:
            box = ImageChops.difference(base, closed).getbbox(alpha_only=False)
            assert box is not None and box[3] <= 300, (blink, box)


def _shapes(image):
    import numpy as np
    from PIL import ImageDraw

    ink = np.asarray(image)[..., 3] > 32
    marks = Image.fromarray((ink * 255).astype("uint8")).copy()
    shapes = []
    while True:
        left = np.argwhere(np.asarray(marks) == 255)
        if not len(left):
            return shapes
        y, x = left[0]
        ImageDraw.floodfill(marks, (int(x), int(y)), 128, thresh=0)
        shape = np.asarray(marks) == 128
        shapes.append(shape)
        marks = Image.fromarray(np.where(shape, 0, np.asarray(marks)).astype("uint8")).copy()


def test_a_blink_leaves_every_stroke_of_the_lower_face_pixel_for_pixel(library):
    import numpy as np
    from cf.rbx.plan import BLINKS

    output, manifest = library
    entries = {e["key"]: e for e in manifest["faces"]}
    for face, blink in BLINKS.items():
        with Image.open(output / entries[face]["file"]) as base, Image.open(output / entries[blink]["file"]) as closed:
            changed = np.any(np.asarray(base) != np.asarray(closed), axis=2)
            lower = [shape for shape in _shapes(base) if np.argwhere(shape)[:, 0].mean() >= 280]
            assert lower, blink
            for shape in lower:
                assert not (changed & shape).any(), (blink, np.argwhere(changed & shape)[:3])


def test_wink_shuts_one_eye_keeps_the_other_open_and_smiles_on_one_side(library):
    output, manifest = library
    entries = {e["key"]: e for e in manifest["faces"]}
    assert entries["wink"]["mouth"] == "closed" and "wink" in entries["wink"]["tags"]
    assert "variant_of" not in entries["wink"] and "blink_of" not in entries["wink"]

    def through(key, x):
        import numpy as np

        with Image.open(output / entries[key]["file"]) as decal:
            column = np.asarray(decal.convert("RGBA"))[196:250, x]
        return int((column[:, 3] > 200).sum()), int(((column[:, 3] == 255) & (column[:, :3].min(axis=1) > 240)).sum())

    assert through("wink", 190)[0] < 0.5 * through("neutral", 188)[0] and through("wink", 190)[1] == 0
    assert through("wink", 318)[1] > 10
    with Image.open(output / "wink.png") as wink, Image.open(output / "smirk.png") as smirk:
        alpha = wink.getchannel("A")
        assert sum(alpha.crop((256, 280, 384, 380)).histogram()[200:]) > 1.3 * sum(
            alpha.crop((128, 280, 256, 380)).histogram()[200:])
        assert ImageChops.difference(wink, smirk).getbbox() is not None
