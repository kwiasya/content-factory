import json
from pathlib import Path

from PIL import Image

from cf.rbx.screens_cli import build_screens


def test_library_draws_each_beat_at_its_surface_size(tmp_path):
    build_screens(tmp_path)
    manifest = json.loads((tmp_path / "screens.json").read_text())
    tv_ids = {
        "tv_start",
        "tv_sleep",
        "tv_race_ready",
        "tv_connect",
        "tv_lights_3",
        "tv_lights_2",
        "tv_lights_1",
        "tv_lights_go",
        "tv_score_1_1",
        "tv_score_2_1_win",
        *(f"tv_race_{n:02d}" for n in range(1, 13)),
    }
    expected = {
        **dict.fromkeys(tv_ids, (1280, 720)),
        **dict.fromkeys(("phone_cam_ui", "phone_hall", "phone_eye"), (630, 1368)),
        **dict.fromkeys((f"easel_{n}" for n in range(1, 5)), (1100, 840)),
        "cover_gti_vi": (720, 900),
    }
    assert manifest.keys() == expected.keys()
    for key, size in expected.items():
        assert manifest[key] == {"png": f"{key}.png", "size": list(size)}
        with Image.open(tmp_path / manifest[key]["png"]) as img:
            assert img.size == size
            assert img.format == "PNG"
            assert img.convert("RGB").getbbox()
            if key == "phone_cam_ui":
                assert img.getpixel((315, 684))[-1] == 0
                assert img.getchannel("A").getextrema() == (0, 255)
    with Image.open(tmp_path / "contact-sheet.png") as sheet:
        assert sheet.width > 1000 and sheet.height > 1000


def test_all_visible_copy_and_library_sources_use_the_invented_title(tmp_path, monkeypatch):
    from PIL import ImageDraw

    from cf.rbx import screens_art, screens_cli

    # Capture text at the final rasterization boundary, including dynamic labels.
    calls = []
    original_text = ImageDraw.ImageDraw.text

    def record_text(draw, xy, text, *args, **kwargs):
        calls.append(text)
        return original_text(draw, xy, text, *args, **kwargs)

    monkeypatch.setattr(ImageDraw.ImageDraw, "text", record_text)
    labels = {}
    for key in screens_art.SCREEN_SIZES:
        calls.clear()
        screens_art.draw_screen(key)
        labels[key] = tuple(calls)
    calls.clear()
    path = build_screens(tmp_path)
    material = [
        Path(screens_art.__file__).read_text(),
        Path(screens_cli.__file__).read_text(),
        Path(__file__).read_text(),
        path.read_text(),
        *calls,
        *(label for group in labels.values() for label in group),
    ]
    for string in material:
        for excluded in ("GT" + "A", "Rock" + "star"):
            assert excluded.casefold() not in string.casefold()
    for key, values in labels.items():
        if key.startswith("tv_") or key == "cover_gti_vi":
            assert "GTI VI" in values, key
    assert "PRESS START" in labels["tv_start"]
    assert {"SLEEP", "Z"} <= set(labels["tv_sleep"])
    assert {"NIGHT", "RUN", "RACE READY"} <= set(labels["tv_race_ready"])
    assert {"CONNECT", "CONTROLLER", "0%"} <= set(labels["tv_connect"])
    for state in ("3", "2", "1", "go"):
        assert state.upper() in labels[f"tv_lights_{state}"]
    assert {"1–1", "FINAL LAP"} <= set(labels["tv_score_1_1"])
    assert {"2–1", "WIN"} <= set(labels["tv_score_2_1_win"])
