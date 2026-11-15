import base64

import pytest

from cf.toon import compile as tc, schema
from test_toon_compile import demo_doc, write_episode


PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Wl6GJ8AAAAASUVORK5CYII=")


def episode_with_art(tmp_path, src="paint.png"):
    doc = demo_doc()
    doc["locations"]["kitchen"]["planes"]["stage"].append({
        "type": "image", "src": src, "x": 100, "y": 200,
        "w": 800, "h": 1200, "fill": "paper", "tag": "painted-set",
    })
    return write_episode(tmp_path, doc)


def test_painted_art_is_portable_and_content_changes_invalidate_the_timeline(tmp_path):
    art = tmp_path / "paint.png"
    art.write_bytes(PNG)
    path = episode_with_art(tmp_path)
    first = tc.compile_episode(path)
    item = first["locations"]["kitchen"]["planes"]["stage"][-1]
    assert item["src"] == "data:image/png;base64," + base64.b64encode(PNG).decode()
    assert "tag" not in item
    art.write_bytes(PNG + b"revised artwork")
    assert tc.compile_episode(path)["source_hash"] != first["source_hash"]


@pytest.mark.parametrize("src,data,problem", [
    ("missing.png", None, "not found"),
    ("paint.png", b"not a raster image", "PNG, JPEG or WebP"),
    ("https://example.com/paint.png", None, "not found"),
])
def test_bad_artwork_is_rejected_before_rendering(tmp_path, src, data, problem):
    if data is not None:
        (tmp_path / src).write_bytes(data)
    path = episode_with_art(tmp_path, src)
    assert any(problem in p for p in schema.check_path(path).problems)


def test_actor_can_be_clipped_behind_a_painted_table(tmp_path):
    doc = demo_doc()
    actor = doc["scenes"][0]["shots"][0]["actors"][0]
    actor["clip"] = [0, 0, 1500, 1400]
    path = write_episode(tmp_path, doc)
    compiled = tc.compile_episode(path)
    assert compiled["shots"][0]["actors"][0]["clip"] == [0, 0, 1500, 1400]


@pytest.mark.parametrize("clip", [[0, 0, 0, 1400], [0, 0, 1500], "table"])
def test_invalid_actor_clip_is_rejected(tmp_path, clip):
    doc = demo_doc()
    doc["scenes"][0]["shots"][0]["actors"][0]["clip"] = clip
    path = write_episode(tmp_path, doc)
    assert any("clip must be" in p for p in schema.check_path(path).problems)
