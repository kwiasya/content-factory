import json
import subprocess
from pathlib import Path

import pytest
from PIL import Image

from cf.rbx import __main__ as cli
from cf.rbx import zones

STYLE = Path(__file__).resolve().parent / "fixtures" / "style-full.json"
OK = [300, 700, 460, 880]
IN_TITLE = [400, 420, 560, 600]
LEFT_OUT = [20, 900, 180, 1080]


def _framing(shots):
    return {"schema": zones.SCHEMA, "canvas": [1080, 1920], "frame_window": {"x": 0, "y": 480, "w": 1080, "h": 1290},
            "shots": shots}


def _video(tmp_path, shots, render="v03"):
    folder = tmp_path / "lbf-short-09"
    (folder / "renders" / render).mkdir(parents=True)
    (folder / "renders" / render / "framing.json").write_text(json.dumps(_framing(shots)), encoding="utf-8")
    return folder


def test_faces_in_the_title_box_or_out_of_the_keep_in_fail_by_shot_and_frame():
    framing = _framing({
        "s01": {"start": 0, "frames": 3, "camera": "wide", "heads": {"mom": [OK, OK, None]}},
        "s02": {"start": 3, "frames": 4, "camera": "medium",
                "heads": {"mom": [OK, IN_TITLE, IN_TITLE, OK], "dad": [LEFT_OUT, OK, OK, OK]}},
    })
    failures = zones.check(framing, json.loads(STYLE.read_text(encoding="utf-8")))
    assert [(f["shot"], f["frame"], f["handle"], f["reason"]) for f in failures] == [
        ("s02", 3, "dad", "leaves the face keep-in"),
        ("s02", 4, "mom", "enters the title box"),
        ("s02", 5, "mom", "enters the title box"),
    ]


def test_a_box_touching_the_title_box_edge_does_not_enter_it():
    framing = _framing({"s01": {"start": 0, "frames": 1, "camera": "wide", "heads": {"mom": [[300, 476, 460, 640]]}}})
    assert zones.check(framing, json.loads(STYLE.read_text(encoding="utf-8"))) == []


def _mp4(path, frames):
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-f", "lavfi", "-i",
                    f"color=c=gray:s=1080x1920:r=30:d={frames / 30}", "-pix_fmt", "yuv420p", str(path)],
                   check=True, timeout=60)
    return path


def test_cli_prints_failures_and_draws_one_tile_per_shot(tmp_path, capsys):
    video = _video(tmp_path, {
        "s01": {"start": 0, "frames": 3, "camera": "wide", "heads": {"mom": [OK, OK, OK]}},
        "s02": {"start": 3, "frames": 3, "camera": "medium", "heads": {"mom": [IN_TITLE, IN_TITLE, OK]}},
    })
    mp4 = _mp4(video / "lbf-short-09-v03.mp4", 6)
    sheet = tmp_path / "sheet.png"
    code = cli.main(["zones", str(video), "--render", "v03", "--mp4", str(mp4), "--sheet", str(sheet),
                     "--style", str(STYLE)])
    out = capsys.readouterr().out
    assert code == 1
    assert "s02 frames 3-4: mom enters the title box" in out
    assert not any(line.startswith("s01 frames") for line in out.splitlines())
    with Image.open(sheet) as image:
        assert image.width == 2 * zones.TILE_W and image.height == round(zones.TILE_W * 1920 / 1080)


def test_cli_passes_a_clean_render(tmp_path, capsys):
    video = _video(tmp_path, {"s01": {"start": 0, "frames": 2, "camera": "wide", "heads": {"mom": [OK, None]}}})
    assert cli.main(["zones", str(video), "--render", "v03", "--style", str(STYLE)]) == 0
    assert "0 problems" in capsys.readouterr().out


def test_cli_without_framing_says_how_to_get_it(tmp_path, capsys):
    (tmp_path / "v").mkdir()
    assert cli.main(["zones", str(tmp_path / "v"), "--render", "v01", "--style", str(STYLE)]) == 2
    assert "framing.json" in capsys.readouterr().out


def test_the_format_style_names_the_window_and_zones_the_engine_reads():
    from cf.rbx.blender import look

    assert look.frame_window("vertical_full") == (0, 480, 1080, 1290)
    found = zones.zones(zones.load_style())
    assert found["title"] == (162, 300, 918, 476)
    assert found["keep_in"] == (60, 220, 940, 1490)
    assert (850, 1150, 1080, 1920) in found["keep_out"] and (0, 1248, 1080, 1920) in found["keep_out"]


def test_a_sheet_from_still_frames_takes_each_shot_s_nearest_still_and_names_the_shots_without_one(tmp_path, capsys):
    video = _video(tmp_path, {
        "s01": {"start": 0, "frames": 5, "camera": "wide", "heads": {"mom": [None, [300, 700, 460, 880], None, None,
                                                                             None]}},
        "s02": {"start": 5, "frames": 4, "camera": "medium", "heads": {"mom": [OK, OK, OK, OK]}},
    })
    frames = video / "renders" / "v03" / "frames"
    frames.mkdir()
    Image.new("RGB", (1080, 1920), (200, 20, 20)).save(frames / "0001.png")
    Image.new("RGB", (1080, 1920), (20, 20, 200)).save(frames / "0009.png")
    sheet = tmp_path / "sheet.png"
    assert cli.main(["zones", str(video), "--render", "v03", "--sheet", str(sheet), "--style", str(STYLE)]) == 0
    out = capsys.readouterr().out
    assert "s01 tile: frame 1 (nearest still to mid-frame 2)" in out
    assert "s02 tile: no still in frames 5-8; render --frames 7 for it" in out
    with Image.open(sheet) as image:
        scale = zones.TILE_W / 1080
        assert image.getpixel((int(540 * scale), int(1000 * scale))) == (200, 20, 20)
        assert image.getpixel((zones.TILE_W + int(540 * scale), int(1000 * scale))) == (60, 60, 60)
        edge = image.getpixel((int(380 * scale), int(702 * scale)))
        assert edge[1] > 150 and edge[0] < 120
