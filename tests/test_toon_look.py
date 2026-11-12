import json

import numpy as np
import pytest
from PIL import Image

from cf.toon import look, tokens

PAPER = "#F4ECDD"


def rgb(hex_):
    return [int(hex_[i:i + 2], 16) for i in (1, 3, 5)]


def png(path, pixels):
    Image.fromarray(np.asarray(pixels, dtype=np.uint8), "RGB").save(path)
    return str(path)


def flat(path, hex_=PAPER, size=(100, 100)):
    return png(path, np.full((size[1], size[0], 3), rgb(hex_), dtype=np.uint8))


def run(capsys, *argv):
    code = look.main([*argv, "--json"])
    return code, json.loads(capsys.readouterr().out)


def test_one_pure_white_pixel_fails(tmp_path, capsys):
    clean = flat(tmp_path / "clean.png")
    px = np.full((100, 100, 3), rgb(PAPER), dtype=np.uint8)
    px[40, 60] = [255, 255, 255]
    dirty = png(tmp_path / "dirty.png", px)
    code, out = run(capsys, "rules", clean, dirty)
    assert code == 1
    by_file = {r["file"]: r for r in out["frames"]}
    assert by_file[clean]["ok"] is True
    assert by_file[dirty]["ok"] is False
    assert by_file[dirty]["pure"] == {"#000000": 0, "#FFFFFF": 1}


def patches(path, inks, small=()):
    px = np.full((100, 100, 3), rgb(PAPER), dtype=np.uint8)
    for i, hex_ in enumerate(inks):
        px[i * 10:i * 10 + 4, 0:5] = rgb(hex_)
    for i, hex_ in enumerate(small):
        px[90, i * 20:i * 20 + 10] = rgb(hex_)
    return png(path, px)


def test_four_spot_inks_over_threshold_fail_and_three_pass(tmp_path, capsys):
    three = patches(tmp_path / "three.png", ["#FFD60A", "#FF4B33", "#2F5BFF"], small=["#19C9A3", "#FF4FA3"])
    four = patches(tmp_path / "four.png", ["#FFD60A", "#FF4B33", "#2F5BFF", "#19C9A3"])
    code, out = run(capsys, "rules", three)
    assert code == 0
    assert out["frames"][0]["spot_inks"] == ["cobalt", "danger", "key"]
    code, out = run(capsys, "rules", four)
    assert code == 1
    assert out["frames"][0]["spot_inks"] == ["cobalt", "danger", "gain", "key"]
    assert out["frames"][0]["problems"] == ["4 spot inks over 0.15% of the frame (max 3): cobalt, danger, gain, key"]


def test_saturated_world_fails_plate_only_chroma(tmp_path, capsys):
    px = np.full((100, 100, 3), rgb(PAPER), dtype=np.uint8)
    px[:, :50] = rgb("#8E9C6C")
    muted = png(tmp_path / "muted.png", px)
    px[:, :50] = rgb("#3CB371")
    loud = png(tmp_path / "loud.png", px)
    code, out = run(capsys, "rules", "--plate-only", muted)
    assert code == 0
    assert out["frames"][0]["chroma"]["p95"] == pytest.approx(0.0691, abs=0.0005)
    code, out = run(capsys, "rules", loud)
    assert code == 0
    assert "chroma" not in out["frames"][0]
    code, out = run(capsys, "rules", "--plate-only", loud)
    assert code == 1
    assert out["frames"][0]["chroma"]["p95"] == pytest.approx(0.1440, abs=0.0005)
    assert out["frames"][0]["problems"][0].startswith("plate chroma p95 0.144 over 0.085")
    assert out["frames"][0]["problems"][1].startswith("plate chroma p99.5 0.144 over 0.105")


def test_tinted_cast_ink_is_counted_under_its_key(tmp_path, capsys):
    golden_cobalt = patches(tmp_path / "golden.png", ["#4861E8"])
    code, out = run(capsys, "rules", golden_cobalt)
    assert out["frames"][0]["spot_inks"] == []
    code, out = run(capsys, "rules", "--key", "golden", golden_cobalt)
    assert code == 0
    assert out["frames"][0]["spot_inks"] == ["cobalt"]
    assert out["frames"][0]["key"] == "golden"


def test_probe_reports_the_pixel_and_tolerance(tmp_path, capsys):
    px = np.full((100, 100, 3), rgb(PAPER), dtype=np.uint8)
    px[20, 30] = [0xFA, 0xF4, 0xEA]
    still = png(tmp_path / "eye.png", px)
    code, out = run(capsys, "probe", still, "--at", "30,20", "--expect", "eye_white")
    assert code == 0
    assert out == {"file": still, "at": [30, 20], "pixel": "#FAF4EA", "expect": "#FAF5EA", "diff": 1, "tol": 2,
                   "ok": True}
    code, out = run(capsys, "probe", still, "--at", "31,20", "--expect", "#FAF5EA", "--tol", "2")
    assert code == 1
    assert (out["pixel"], out["diff"], out["ok"]) == (PAPER, 13, False)


def test_sheet_pairs_two_images_side_by_side(tmp_path, capsys):
    ours = flat(tmp_path / "sf1.png", "#FFD60A", size=(100, 50))
    ref = flat(tmp_path / "a1-sf1.png", "#19C9A3", size=(200, 100))
    out_png = tmp_path / "sheet.png"
    code, out = run(capsys, "sheet", "--pair", f"{ours}={ref}", "--out", str(out_png))
    assert code == 0
    [pair] = out["pairs"]
    assert pair["ours_box"][2:] == [100, 50]
    assert pair["ref_box"][2:] == [100, 50]
    assert pair["ours_box"][1] == pair["ref_box"][1]
    assert pair["ref_box"][0] >= pair["ours_box"][0] + 100
    sheet = np.asarray(Image.open(out_png).convert("RGB"))
    ox, oy = pair["ours_box"][0] + 50, pair["ours_box"][1] + 25
    rx, ry = pair["ref_box"][0] + 50, pair["ref_box"][1] + 25
    assert sheet[oy, ox].tolist() == rgb("#FFD60A")
    assert sheet[ry, rx].tolist() == rgb("#19C9A3")
    assert pair["labels"] == ["sf1", "a1-sf1"]


def test_luma_is_the_mean_oklab_lightness_of_the_frame_or_a_box(tmp_path, capsys):
    px = np.full((100, 100, 3), rgb(PAPER), dtype=np.uint8)
    px[:, 50:] = rgb("#1B1730")
    still = png(tmp_path / "half.png", px)
    code, out = run(capsys, "luma", still, "--box", "50,0,50,100")
    assert code == 0
    assert out["box"] == [50, 0, 50, 100]
    assert out["L"] == pytest.approx(0.2234, abs=0.0005)
    code, out = run(capsys, "luma", still)
    assert out["box"] == [0, 0, 100, 100]
    assert out["L"] == pytest.approx((0.2234 + 0.9453) / 2, abs=0.0005)


def test_faces_draws_the_engine_boxes_scaled_to_the_still(tmp_path, capsys):
    still = flat(tmp_path / "still.png", size=(100, 200))
    boxes = tmp_path / "boxes.json"
    boxes.write_text(json.dumps({"aspect": "9x16", "size": [200, 400], "record_f": 10, "dur_f": 1,
                                 "boxes": [{"shot": "s01", "cast": "farmer", "box": [20, 40, 60, 80]}]}))
    out_png = tmp_path / "faces.png"
    code, out = run(capsys, "faces", str(boxes), still, "--out", str(out_png))
    assert code == 0
    assert out["boxes"] == [{"shot": "s01", "cast": "farmer", "box": [10, 20, 30, 40]}]
    drawn = np.asarray(Image.open(out_png).convert("RGB"))
    assert drawn[40, 10].tolist() == rgb("#FF4B33")
    assert drawn[40, 25].tolist() == rgb(PAPER)


def test_cf_toon_look_runs_the_checker(tmp_path, capsys):
    from cf.toon.__main__ import main as toon_main

    px = np.full((100, 100, 3), rgb(PAPER), dtype=np.uint8)
    px[5, 5] = [0, 0, 0]
    still = png(tmp_path / "black.png", px)
    assert toon_main(["look", "rules", still, "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["frames"][0]["pure"]["#000000"] == 1
    assert toon_main(["look", "luma", still, "--box", "50,50,10,10"]) == 0
    assert "L 0.945" in capsys.readouterr().out


def golden_plate(path, item=None):
    px = np.full((100, 100, 3), rgb("#8E9C6C"), dtype=np.uint8)
    top, bottom = np.array(rgb("#F4B278")), np.array(rgb("#F7D8AF"))
    for y in range(60):
        px[y, :] = np.round(top + (bottom - top) * (0.15 + 0.85 * y / 59))
    if item:
        px[70:80, :] = rgb(item)
    return png(path, px)


def test_golden_sky_is_measured_against_the_sky_limit_and_the_rest_against_the_world_limit(tmp_path, capsys):
    plate = golden_plate(tmp_path / "golden.png")
    code, out = run(capsys, "rules", "--plate-only", plate)
    assert code == 1
    code, out = run(capsys, "rules", "--plate-only", "--key", "golden", plate)
    assert code == 0
    frame = out["frames"][0]
    assert frame["chroma"]["p95"] == pytest.approx(0.0691, abs=0.0005)
    assert frame["chroma"]["sky_share"] == pytest.approx(0.6, abs=0.005)
    assert 0.09 < frame["chroma"]["sky_p95"] <= 0.105
    loud = golden_plate(tmp_path / "loud.png", item="#3CB371")
    code, out = run(capsys, "rules", "--plate-only", "--key", "golden", loud)
    assert code == 1
    assert out["frames"][0]["chroma"]["p95"] == pytest.approx(0.1440, abs=0.0005)
    assert out["frames"][0]["problems"][0].startswith("plate chroma p95 0.144 over 0.085")
