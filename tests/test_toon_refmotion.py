import json
import subprocess
from pathlib import Path

import cv2
import numpy as np
import pytest

from cf.toon import refmotion

W, H, FPS, N = 360, 640, 30, 30


def texture(seed: int = 1) -> np.ndarray:
    rng = np.random.default_rng(seed)
    big = rng.integers(0, 255, (H * 2, W * 2), dtype=np.uint8)
    big = cv2.GaussianBlur(big, (0, 0), 2.0)
    return cv2.normalize(big, None, 0, 255, cv2.NORM_MINMAX)


def view(tex: np.ndarray, zoom: float = 1.0, dx: float = 0.0, dy: float = 0.0) -> np.ndarray:
    th, tw = tex.shape
    m = np.array([[zoom, 0, W / 2 - zoom * tw / 2 + dx], [0, zoom, H / 2 - zoom * th / 2 + dy]], dtype=np.float64)
    return cv2.warpAffine(tex, m, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


def push(tex):
    return [view(tex, 1.08 ** (k / (N - 1))) for k in range(N)]


def pan(tex):
    return [view(tex, 1.0, 20.0 * k / (N - 1)) for k in range(N)]


def hold(tex):
    return [view(tex) for _ in range(N)]


def dots(tex):
    base = view(tex)
    rng = np.random.default_rng(3)
    pts = rng.uniform([20, 20], [W - 20, H - 20], (24, 2))
    out = []
    for k in range(N):
        im = base.copy()
        for x, y in pts:
            cv2.circle(im, (int(x + 3 * k) % W, int(y)), 4, 255, -1)
        out.append(im)
    return out


def write_mp4(frames: list[np.ndarray], path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{W}x{H}",
                          "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "8", "-pix_fmt", "yuv420p", str(path)],
                         stdin=subprocess.PIPE)
    p.communicate(b"".join(f.tobytes() for f in frames))
    assert p.returncode == 0
    return path


@pytest.fixture(scope="module")
def analysed(tmp_path_factory):
    video = tmp_path_factory.mktemp("ref")
    tex = texture()
    clips = [push(tex), pan(tex), hold(tex), dots(tex)]
    write_mp4([f for c in clips for f in c], video / "reference" / "src" / "clip.mp4")
    ref = {"schema": "cf-bench-reference/1", "file": "src/clip.mp4", "fps": FPS, "end_f": 4 * N,
           "cuts_f": [N, 2 * N, 3 * N], "soft_cuts_f": [], "vo": [], "captions": []}
    (video / "reference" / "reference.json").write_text(json.dumps(ref))
    assert refmotion.main(["analyse", str(video)]) == 0
    return video, json.loads((video / "reference" / "motion.json").read_text())


def test_analyse_measures_a_push_a_pan_and_classes_a_hold(analysed):
    video, doc = analysed
    assert doc["schema"] == "cf-bench-motion/1"
    p, q, h, d = doc["shots"]
    assert abs(p["zoom_end"] - 1.08) < 0.01
    assert {s["kind"] for s in p["segments"]} == {"push"}
    assert abs(q["pan_px"][0] - 60) < 4 and abs(q["pan_px"][1]) < 4
    assert abs(q["zoom_end"] - 1.0) < 0.01
    assert {s["kind"] for s in q["segments"]} == {"pan"}
    assert [s["kind"] for s in h["segments"]] == ["hold"]
    assert h["still_frames"] == N - 1
    assert (video / "reference" / "motion" / "1.jpg").is_file()


def test_moving_dots_raise_activity_and_not_zoom(analysed):
    _, doc = analysed
    h, d = doc["shots"][2], doc["shots"][3]
    assert abs(d["zoom_end"] - 1.0) < 0.005
    assert np.mean(d["activity"]) > 10 * max(np.mean(h["activity"]), 1e-4)
    assert d["still_frames"] < 3
    assert [s["kind"] for s in d["segments"]] == ["hold"]


def test_frames_near_a_cut_are_low_confidence(analysed):
    _, doc = analysed
    rows = doc["shots"][1]["frames"]
    assert all(r["low"] for r in rows if r["f"] <= refmotion.CUT_GUARD_F)
    assert not any(r["low"] for r in rows if refmotion.CUT_GUARD_F < r["f"] < N - refmotion.CUT_GUARD_F)


def timeline(shots: list[tuple[str, int, int | None]]) -> dict:
    out, f = [], 0
    for sid, dur, dp in shots:
        out.append({"id": sid, "record_f": f, "dur_f": dur, "deadpan_from_f": dp})
        f += dur
    return {"episode": "ep", "fps": FPS, "duration_f": f, "shots": out}


def test_static_fails_a_held_shot_and_passes_a_moving_one(tmp_path):
    tex = texture()
    mp4 = write_mp4(push(tex) + hold(tex), tmp_path / "ours.mp4")
    rows = refmotion.static(mp4, timeline([("s01", N, None), ("s02", N, None)]))
    by = {r["shot"]: r for r in rows}
    assert by["s01"]["status"] == "pass" and by["s01"]["static"] <= 2
    assert by["s02"]["status"] == "fail" and by["s02"]["static"] == N - 1
    assert by["s02"]["allowed"] == 2


def test_static_leaves_out_the_deadpan_tail_and_allowed_shots(tmp_path):
    tex = texture()
    mp4 = write_mp4(push(tex)[:20] + [push(tex)[19]] * 10 + hold(tex), tmp_path / "ours.mp4")
    rows = refmotion.static(mp4, timeline([("s01", N, 20), ("s02", N, None)]), allow=["s02"])
    by = {r["shot"]: r for r in rows}
    assert by["s01"]["status"] == "pass" and by["s01"]["frames"] == 19
    assert by["s02"]["status"] == "allowed"


def test_static_allows_ten_percent_of_frames(tmp_path):
    tex = texture()
    long = [view(tex, 1.0, 0.0, 30.0 * k / 59) for k in range(60)]
    held = long[:54] + [long[53]] * 6
    mp4 = write_mp4(held, tmp_path / "ours.mp4")
    row = refmotion.static(mp4, timeline([("s01", 60, None)]))[0]
    assert row["allowed"] == 5
    assert row["static"] == 6 and row["status"] == "fail"


def shot(n, a, b, zoom, pan, segments, conf="high"):
    return {"n": n, "id": n, "from_f": a, "to_f": b, "dur_f": b - a, "zoom_end": zoom, "pan_px": pan,
            "confidence": conf, "segments": segments, "still_frames": 0}


def seg(a, b, kind, conf="high"):
    return {"from_f": a, "to_f": b, "kind": kind, "confidence": conf}


def test_compare_rows_check_direction_and_fast_starts_and_report_amplitude_as_info():
    ref = {"fps": 30, "shifts": [{"at_f": 60, "by_f": 10, "note": "longer"}],
           "shots": [shot(1, 0, 30, 1.05, [0, 0], [seg(0, 30, "push")]),
                     shot(2, 30, 60, 1.00, [-50, 0], [seg(0, 20, "pan"), seg(20, 30, "fast")]),
                     shot(3, 60, 90, 0.95, [0, 0], [seg(0, 30, "pull")], conf="low")]}
    ours = {"shots": [shot("s01", 0, 30, 1.30, [0, 0], [seg(0, 30, "push")]),
                      shot("s02", 30, 60, 1.00, [40, 0], [seg(0, 22, "pan"), seg(22, 30, "fast")]),
                      shot("s03", 70, 100, 1.10, [0, 0], [seg(0, 30, "push")])]}
    rows = refmotion.compare_rows(ref, ours, deviations={("s02", "pan"): "camera follows Eli instead"})
    got = {(r["shot"], r["kind"]): r["status"] for r in rows}
    assert got[("s01", "zoom")] == "pass"
    assert got[("s01", "amplitude")] == "info"
    assert got[("s02", "pan")] == "deviation"
    assert got[("s02", "fast")] == "pass"
    assert got[("s03", "zoom")] == "info"
    pan_row = next(r for r in rows if (r["shot"], r["kind"]) == ("s02", "pan"))
    assert "camera follows Eli" in pan_row["note"]


def test_compare_fails_a_wrong_direction_and_a_missing_fast_move():
    ref = {"fps": 30, "shifts": [],
           "shots": [shot(1, 0, 30, 1.05, [0, 0], [seg(0, 10, "hold"), seg(10, 30, "fast")])]}
    ours = {"shots": [shot("s01", 0, 30, 0.97, [0, 0], [seg(0, 30, "pull")])]}
    got = {(r["shot"], r["kind"]): r["status"] for r in refmotion.compare_rows(ref, ours)}
    assert got[("s01", "zoom")] == "fail"
    assert got[("s01", "fast")] == "fail"


def test_deviations_are_read_from_tagged_lines(tmp_path):
    md = tmp_path / "deviations.md"
    md.write_text("# b009\n- [motion s05 pan] the dog runs behind Eli\n- no dissolves\n")
    assert refmotion.read_deviations(md) == {("s05", "pan"): "the dog runs behind Eli"}
