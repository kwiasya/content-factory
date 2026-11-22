import json
from pathlib import Path

from PIL import Image

from cf.rbx.screens_cli import build_screens

PHONE_NEW = ("phone_grade_f_lil", "phone_grade_f_big", "phone_wifi_spinner", "phone_no_wifi", "phone_wifi_full",
             "phone_mom_eta_5_00", "phone_mom_eta_0_30", "phone_dad_video")
TV_NEW = ("tv_fishing", "tv_cartoons", "tv_credits")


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
        **dict.fromkeys(("phone_cam_ui", "phone_hall", "phone_eye", *PHONE_NEW), (630, 1368)),
        **dict.fromkeys(TV_NEW, (1280, 720)),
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

    calls = []
    original_text = ImageDraw.ImageDraw.text

    def record_text(draw, xy, text, *args, **kwargs):
        """Capture the text Pillow actually draws, including dynamic labels."""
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
        if (key.startswith("tv_") or key == "cover_gti_vi") and key not in TV_NEW:
            assert "GTI VI" in values, key
    assert "PRESS START" in labels["tv_start"]
    assert {"SLEEP", "Z"} <= set(labels["tv_sleep"])
    assert {"NIGHT", "RUN", "RACE READY"} <= set(labels["tv_race_ready"])
    assert {"CONNECT", "CONTROLLER", "0%"} <= set(labels["tv_connect"])
    for state in ("3", "2", "1", "go"):
        assert state.upper() in labels[f"tv_lights_{state}"]
    assert {"1–1", "FINAL LAP"} <= set(labels["tv_score_1_1"])
    assert {"2–1", "WIN"} <= set(labels["tv_score_2_1_win"])


def _drawn_text(monkeypatch, key):
    from PIL import ImageDraw

    from cf.rbx import screens_art

    calls = []
    original_text = ImageDraw.ImageDraw.text

    def record_text(draw, xy, text, *args, **kwargs):
        calls.append(text)
        return original_text(draw, xy, text, *args, **kwargs)

    monkeypatch.setattr(ImageDraw.ImageDraw, "text", record_text)
    image = screens_art.draw_screen(key).convert("RGB")
    monkeypatch.undo()
    return image, calls


def _has_colour(image, hex_colour, tolerance=12):
    from PIL import ImageColor

    target = ImageColor.getrgb(hex_colour)
    return any(max(abs(a - b) for a, b in zip(colour, target)) <= tolerance
               for _, colour in image.getcolors(1 << 22))


def test_lbf_long_02_screens_carry_icons_and_numbers_not_words(monkeypatch):
    allowed = {"F", "5:00", "0:30"}
    images = {}
    for key in (*PHONE_NEW, *TV_NEW):
        image, calls = _drawn_text(monkeypatch, key)
        assert set(calls) <= allowed, key
        images[key] = image
        assert len(image.getcolors(1 << 22)) > 8, key
    assert _drawn_text(monkeypatch, "phone_grade_f_lil")[1].count("F") == 1
    assert _drawn_text(monkeypatch, "phone_grade_f_big")[1].count("F") == 1
    assert "5:00" in _drawn_text(monkeypatch, "phone_mom_eta_5_00")[1]
    assert "0:30" in _drawn_text(monkeypatch, "phone_mom_eta_0_30")[1]
    assert _has_colour(images["phone_grade_f_lil"], "#cc5017")
    assert not _has_colour(images["phone_grade_f_lil"], "#604129")
    assert _has_colour(images["phone_grade_f_big"], "#604129")
    assert not _has_colour(images["phone_grade_f_big"], "#cc5017")
    for eta in ("phone_mom_eta_5_00", "phone_mom_eta_0_30"):
        assert _has_colour(images[eta], "#d8452a")
    assert _has_colour(images["phone_dad_video"], "#cc5017")
    assert len({images[k].tobytes() for k in (*PHONE_NEW, *TV_NEW)}) == len(PHONE_NEW) + len(TV_NEW)
    credits = images["tv_credits"].convert("L")
    assert sum(credits.histogram()[:40]) > 0.7 * 1280 * 720
    water = images["tv_fishing"].crop((0, 400, 1280, 720)).resize((1, 1), Image.Resampling.BOX).getpixel((0, 0))
    assert water[2] > water[0] + 40
