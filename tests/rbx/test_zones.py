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


EDGE = [960, 700, 1080, 880]
INSIDE_EDGE = [880, 700, 1000, 880]


def test_a_head_cut_at_the_edge_on_at_most_half_the_shot_exits_over_its_failing_run_not_as_a_problem():
    framing = _framing({
        "s01": {"start": 0, "frames": 6, "camera": "wide",
                "heads": {"mom": [INSIDE_EDGE, OK, [860, 700, 1020, 880], [940, 700, 1080, 880], [990, 700, 1080, 880],
                                  OK]}, "cut": {"mom": [3, 4]}},
        "s02": {"start": 6, "frames": 3, "camera": "wide", "heads": {"dad": [EDGE, EDGE, OK]},
                "cut": {"dad": [0, 1]}},
        "s03": {"start": 9, "frames": 2, "camera": "wide", "heads": {"kid": [LEFT_OUT, OK]}},
    })
    style = json.loads(STYLE.read_text(encoding="utf-8"))
    failures, exits = zones.classify(framing, style)
    assert [(f["shot"], f["frame"], f["handle"]) for f in failures] == [
        ("s01", 0, "mom"), ("s02", 6, "dad"), ("s02", 7, "dad"), ("s03", 9, "kid")]
    assert [(e["shot"], e["frame"], e["handle"], e["reason"]) for e in exits] == [
        ("s01", 2, "mom", "exit"), ("s01", 3, "mom", "exit"), ("s01", 4, "mom", "exit")]
    assert zones.check(framing, style) == failures


def test_cli_lists_exits_apart_from_the_problems(tmp_path, capsys):
    video = _video(tmp_path, {"s01": {"start": 0, "frames": 4, "camera": "wide",
                                      "heads": {"mom": [OK, OK, OK, EDGE]}, "cut": {"mom": [3]}}})
    assert cli.main(["zones", str(video), "--render", "v03", "--style", str(STYLE)]) == 0
    out = capsys.readouterr().out
    assert "s01 frame 3: mom exit" in out
    assert "0 problems" in out and "1 exit frame" in out


CANVAS = (1080, 1920)


def _at(x0, x1):
    return [x0, 700, x1, 880]


def test_exit_frames_are_the_failing_frames_a_head_cut_at_the_edge_moves_toward_or_away_from_it_on():
    walking_out = [OK, _at(860, 1020), _at(940, 1080), _at(990, 1080), None, None]
    assert zones.exit_frames(walking_out, [2, 3], {1, 2, 3}, CANVAS) == {1, 2, 3}
    walking_in = [_at(0, 60), _at(0, 140), _at(30, 190), _at(70, 230), OK, OK]
    assert zones.exit_frames(walking_in, [0, 1], {0, 1, 2}, CANVAS) == {0, 1, 2}
    assert zones.exit_frames(walking_out, [], {1}, CANVAS) == set()
    cut_off = [_at(960, 1080)] * 4 + [OK, OK]
    assert zones.exit_frames(cut_off, [0, 1, 2, 3], {0, 1, 2, 3}, CANVAS) == set()


def test_a_head_parked_by_the_edge_or_cut_without_moving_is_no_exit():
    parked = [_at(0, 60), _at(0, 140), _at(20, 180), _at(20, 180), _at(20, 180), OK, OK, OK, OK, OK]
    assert zones.exit_frames(parked, [0, 1], {0, 1, 2, 3, 4}, CANVAS) == {0, 1, 2}
    sitting_cut = [OK, _at(0, 120), _at(0, 120), _at(0, 120), OK, OK, OK, OK]
    assert zones.exit_frames(sitting_cut, [1, 2, 3], {1, 2, 3}, CANVAS) == {1, 3}
    drifting_back = [OK, _at(960, 1080), _at(930, 1080), _at(900, 1000), _at(905, 1006), _at(900, 1000), OK, OK]
    assert zones.exit_frames(drifting_back, [1, 2], {1, 2, 3, 4, 5}, CANVAS) == {1, 2, 3}


def test_a_head_cut_briefly_then_sitting_in_the_title_box_fails_there():
    falling_in = [[400, 0, 560, 120], [400, 0, 560, 200], [400, 0, 560, 280]] + [[400, 320, 560, 470]] * 17
    framing = _framing({"s01": {"start": 0, "frames": 40, "camera": "wide",
                                "heads": {"kid": falling_in + [OK] * 20}, "cut": {"kid": [0, 1, 2]}}})
    style = json.loads(STYLE.read_text(encoding="utf-8"))
    failures, exits = zones.classify(framing, style)
    assert [(f["frame"], f["reason"]) for f in failures] == [(f, "enters the title box") for f in range(3, 20)]
    assert [(e["frame"], e["reason"]) for e in exits] == [(0, "exit"), (1, "exit"), (2, "exit")]


def test_a_head_that_walks_in_and_parks_by_the_edge_fails_while_parked():
    walk = [_at(0, 60), _at(0, 140)] + [_at(20, 180)] * 19
    framing = _framing({"s01": {"start": 0, "frames": 60, "camera": "wide", "heads": {"kid": walk + [OK] * 39},
                                "cut": {"kid": [0, 1]}}})
    style = json.loads(STYLE.read_text(encoding="utf-8"))
    failures, exits = zones.classify(framing, style)
    assert [f["frame"] for f in failures] == list(range(3, 21))
    assert {f["reason"] for f in failures} == {"leaves the face keep-in"}
    assert [e["frame"] for e in exits] == [0, 1, 2]


def test_a_head_cut_while_in_the_title_box_exits_there():
    framing = _framing({"s01": {"start": 0, "frames": 6, "camera": "wide",
                                "heads": {"kid": [[400, 0, 560, 400], [400, 0, 560, 450], OK, OK, OK, OK]},
                                "cut": {"kid": [0, 1]}}})
    style = json.loads(STYLE.read_text(encoding="utf-8"))
    failures, exits = zones.classify(framing, style)
    assert failures == []
    assert [e["frame"] for e in exits] == [0, 1]


def test_cli_without_mp4_takes_the_render_from_the_video_renders_folder(tmp_path, capsys):
    video = _video(tmp_path, {"s01": {"start": 0, "frames": 3, "camera": "wide", "heads": {"mom": [OK, OK, OK]}}})
    _mp4(video / "renders" / "lbf-short-09-v03.mp4", 3)
    assert cli.main(["zones", str(video), "--render", "v03", "--style", str(STYLE)]) == 0
    out = capsys.readouterr().out
    assert f"sheet: {video / 'renders' / 'v03' / 'zones.png'} (from {video / 'renders' / 'lbf-short-09-v03.mp4'})" in out


def test_frames_inside_a_shake_or_whip_are_listed_as_shake_not_as_problems():
    framing = _framing({
        "s01": {"start": 10, "frames": 6, "camera": "face_xcu",
                "heads": {"kid": [OK, LEFT_OUT, LEFT_OUT, OK, LEFT_OUT, OK]}, "shake": [1, 2, 3]},
    })
    style = json.loads(STYLE.read_text(encoding="utf-8"))
    failures, listed = zones.classify(framing, style)
    assert [(f["shot"], f["frame"], f["handle"]) for f in failures] == [("s01", 14, "kid")]
    assert [(e["frame"], e["reason"]) for e in listed] == [(11, "shake"), (12, "shake")]


def test_cli_counts_shake_frames_apart_from_problems_and_exits(tmp_path, capsys):
    video = _video(tmp_path, {"s01": {"start": 0, "frames": 4, "camera": "wide",
                                      "heads": {"mom": [OK, LEFT_OUT, OK, EDGE]}, "cut": {"mom": [3]},
                                      "shake": [1]}})
    assert cli.main(["zones", str(video), "--render", "v03", "--style", str(STYLE)]) == 0
    out = capsys.readouterr().out
    assert "s01 frame 1: mom shake" in out and "s01 frame 3: mom exit" in out
    assert "0 problems" in out and "1 exit frame" in out and "1 shake frame" in out
