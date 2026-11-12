import json
import shutil
import subprocess
from pathlib import Path

import pytest

from cf.toon import verify

REPO = Path(__file__).resolve().parents[1]
DEMO = REPO / "formats" / "cartoon" / "demo"
FIX = REPO / "tests" / "fixtures" / "toon"


def timeline() -> dict:
    return json.loads((DEMO / "timeline.json").read_text())


def golden(aspect: str) -> dict:
    return json.loads((FIX / f"demo-plan-{aspect}.json").read_text())


def test_inside_shot_frames_skip_transitions_and_cut_neighbours():
    frames = verify.inside_shot_frames(timeline(), "9x16")
    assert len(frames) == 243 - 6 - 6
    assert {0, 43, 46, 119, 126, 157, 160, 181, 184, 242} <= set(frames)
    assert not {44, 45, 120, 121, 122, 123, 124, 125, 158, 159, 182, 183} & set(frames)
    assert frames == sorted(frames)


def test_inside_shot_frames_leave_out_shots_outside_the_slice():
    tl = timeline()
    tl["shots"][4]["in_slice"] = False
    assert max(verify.inside_shot_frames(tl, "16x9")) == 182


def test_v1_only_frames_picks_the_bare_frame_nearest_the_middle():
    frames, covered = verify.v1_only_frames(golden("9x16"))
    assert frames == [(40, "s01", 55), (130, "s03", 22), (171, "s04", 27), (219, "s05", 51)]
    assert covered == ["s02"]
    frames, covered = verify.v1_only_frames(golden("16x9"))
    assert frames == [(22, "s01", 37), (130, "s03", 22), (171, "s04", 27), (219, "s05", 51)]
    assert covered == ["s02"]


def test_v1_only_frames_tie_takes_the_earlier_frame():
    doc = {"placements": [
        {"id": "a.picture", "kind": "picture", "track_type": "video", "track_index": 1, "record_offset": 0,
         "duration": 10, "src_start": 15},
        {"id": "a.c1", "kind": "caption", "track_type": "video", "track_index": 4, "record_offset": 5,
         "duration": 1, "src_start": 0}]}
    assert verify.v1_only_frames(doc) == ([(4, "a", 19)], [])


def test_shot_fully_covered_falls_back_to_item_export():
    samples = verify.palette_samples(golden("9x16"))
    assert [(s["shot"], s["mode"], s["offset"], s["src_frame"]) for s in samples] == [
        ("s01", "composite", 40, 55), ("s02", "item", 84, 54), ("s03", "composite", 130, 22),
        ("s04", "composite", 171, 27), ("s05", "composite", 219, 51)]
    s02 = samples[1]
    assert (s02["item_offset"], s02["track_index"], s02["record_offset"]) == (39, 1, 45)
    assert s02["file"].endswith(".mov") and "s02-picture" in s02["file"]


def test_fidelity_thresholds():
    ssim = [1.0] * 100
    assert verify.fidelity(ssim, range(100)) == {"n": 100, "mean": 1.0, "p05": 1.0, "ok": True}
    low_mean = [0.965] * 100
    assert verify.fidelity(low_mean, range(100))["ok"] is False
    dips = [0.99] * 90 + [0.90] * 10
    got = verify.fidelity(dips, range(100))
    assert got["mean"] >= 0.97 and got["p05"] < 0.93 and got["ok"] is False
    assert verify.fidelity([0.5, 1.0, 1.0], [1, 2])["mean"] == 1.0
    assert verify.fidelity([1.0], [])["ok"] is False


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="no ffmpeg")
def test_ssim_identical_clips_is_one(tmp_path):
    clips = []
    for name in ("a.mkv", "b.mkv"):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-nostdin", "-f", "lavfi", "-i",
                        "testsrc=size=64x64:rate=30:duration=0.3", "-c:v", "ffv1", str(tmp_path / name)], check=True)
        clips.append(tmp_path / name)
    got = verify.ssim_frames(*clips)
    assert len(got) == 9 and all(v == 1.0 for v in got)


def test_palette_passes_with_skipped_shots_and_fails_with_no_samples():
    comp = {"mode": "composite", "max": 1, "mean": 0.05, "ok": True}
    item = {"mode": "item", "max": 2, "mean": 0.1, "ok": True}
    assert verify.palette_verdict([comp, item], ["s02"]) == {"status": "ok", "max": 2, "ok": True,
                                                             "skipped": ["s02"]}
    assert verify.palette_verdict([item], [])["ok"] is False
    assert verify.palette_verdict([item], [])["status"] == "no composite sample"
    assert verify.palette_verdict([], ["s01", "s02"]) == {"status": "no composite sample", "max": None, "ok": False,
                                                          "skipped": ["s01", "s02"]}
    bad = dict(comp, max=3, ok=False)
    assert verify.palette_verdict([comp, bad], [])["status"] == "fail"
