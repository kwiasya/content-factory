import importlib.util
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("render_scan", ROOT / "tools" / "render_scan.py")
scan = importlib.util.module_from_spec(spec)
sys.modules["render_scan"] = scan
spec.loader.exec_module(scan)

FPS = 30.0


def frames(n: int, change_at: dict[int, float]) -> list[np.ndarray]:
    """n grey frames; at frame k the share change_at[k] of the picture turns white (and stays)."""
    out, cur = [], np.zeros((10, 100), np.int16)
    for f in range(n):
        if f in change_at:
            cur = cur.copy()
            k = int(round(change_at[f] * cur.size))
            flat = cur.reshape(-1)
            flat[:k] = 255 - flat[:k]
        out.append(cur)
    return out


def test_gates_tell_a_small_change_from_plate_motion():
    # a 0.1 % change (a label writing) at 2 s, a 5 % change (motion) at 6 s, nothing after for 5 s
    fr = frames(330, {60: 0.001, 180: 0.05})
    (g1, g2), _ = scan.changed_flags(fr, 12, [0.0003, 0.01])
    assert g1[60] == 1 and g1[180] == 1
    assert g2[60] == 0 and g2[180] == 1
    ex = np.zeros(len(fr), np.uint8)
    s1 = scan.stats(g1, ex, FPS, 3.5)
    s2 = scan.stats(g2, ex, FPS, 4.0)
    assert not s1["pass"] and s1["longest_s"] == 5.0  # 180 -> 330
    assert not s2["pass"] and s2["over"][0]["f0"] == 0 and s2["over"][0]["f1"] == 180  # the label is not motion


def test_a_slow_drift_adds_up_against_the_stretch_opening_frame():
    fr, cur = [], np.zeros((10, 100), np.int16)
    for f in range(90):
        cur = cur + 1  # 1 level a frame: never 12 against the previous frame
        fr.append(cur.copy())
    (g1,), share = scan.changed_flags(fr, 12, [0.0003])
    assert share.max() == 0.0
    assert g1[1:].sum() >= 6


def test_quotes_the_end_screen_and_the_tail_are_exempt_and_onsets_are_checked():
    props = {"quotes": [{"from": 1.0, "to": 6.0}], "shots": [{"from_f": 0, "to_f": 300}, {"from_f": 300, "to_f": 420}],
             "blackFrom_f": 420, "durationInFrames": 450,
             "diagrams": [{"id": "d", "from": 8.0}], "cues": [{"id": "c", "at": 2.0}], "cards": [], "tags": [{"id": "g", "from": 13.0}]}
    n = 450
    ex = scan.exempt_mask(props, n, 0, FPS)
    assert ex[30:180].all() and ex[300:450].all() and not ex[200:290].any()
    changed = np.zeros(n, np.uint8)
    changed[[0, 240]] = 1
    assert scan.gaps(changed, ex, FPS, 3.5) == []
    total, miss = scan.onsets(props, changed, 0, FPS)
    assert total == 3 and miss == ["c", "g"]
    # a section starting at frame 200 of the props clock sees only the diagram and the tag
    total, miss = scan.onsets(props, changed[200:], 200, FPS)
    assert total == 2 and miss == ["g"]


def _scene(seed: int) -> np.ndarray:
    """A smooth 270x480 picture (blurred noise), like a game frame at this scale."""
    rng = np.random.default_rng(seed)
    base = rng.integers(0, 255, (5, 9)).astype(np.float32)
    big = np.kron(base, np.ones((60, 60), np.float32))[:270, :480]
    k = np.ones(31, np.float32) / 31
    for ax in (0, 1):
        big = np.apply_along_axis(lambda v: np.convolve(v, k, mode="same"), ax, big)
    return big.astype(np.int16)


def _zoom(a: np.ndarray, z: float) -> np.ndarray:
    """The same picture scaled by z about the centre (nearest)."""
    h, w = a.shape
    ys = np.clip(((np.arange(h) - h / 2) / z + h / 2).astype(int), 0, h - 1)
    xs = np.clip(((np.arange(w) - w / 2) / z + w / 2).astype(int), 0, w - 1)
    return a[ys][:, xs]


def test_jump_cuts_tell_a_lag_from_a_cut_and_a_continuation():
    a = _scene(1)
    a0, a1 = np.roll(a, -3, axis=1), a  # a slow pan
    b0, b1 = np.roll(a, 3, axis=1), np.roll(a, 6, axis=1)  # the pan goes on: seamless
    assert not scan.judge_cut(a1, b0, a_prev=a0, b_next=b1)["jump"]
    z0, z1 = _zoom(a, 0.9), _zoom(np.roll(a, 3, axis=1), 0.9)  # the same picture zoomed out: reads as a lag
    r = scan.judge_cut(a1, z0, a_prev=a0, b_next=z1)
    assert r["jump"], r
    o0 = _scene(2)  # a different picture: a real cut
    assert not scan.judge_cut(a1, o0, a_prev=a0, b_next=np.roll(o0, 3, axis=1))["jump"]
    assert scan.judge_cut(a, a)["identical"] and not scan.judge_cut(a, a)["jump"]
    dark = np.zeros_like(a)
    assert not scan.judge_cut(dark, dark + 2)["jump"]  # a dip to black is not a jump


def test_cut_pairs_from_props_with_owners():
    props = {"shots": [
        {"id": "a", "from_f": 0, "to_f": 30, "plate": {"src": "gl-media/plates/shots/a.mp4"}},
        {"id": "b", "from_f": 30, "to_f": 60, "plate": {"src": "gl-media/plates/real/b.mp4"}},
        {"id": "c", "from_f": 60, "to_f": 90, "plate": {"src": "gl-media/plates/diagrams/c.png"}},
    ]}
    cuts = scan.cut_pairs(props, offset_f=20, n=60)
    assert [(c["f"], c["a"], c["b"], c["owner"]) for c in cuts] == [(10, "a", "b", "MR→REAL"), (40, "b", "c", "REAL→MG")]
