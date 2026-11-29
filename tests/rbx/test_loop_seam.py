import math

import pytest

from cf.rbx.loop_seam import angular_velocity, check_seam, pose_jump, seam_frames


def _z(degrees, location=(0.0, 0.0, 0.0)):
    """A pose (quaternion w, x, y, z; location) turned about +Z by degrees."""
    half = math.radians(degrees) / 2
    return (math.cos(half), 0.0, 0.0, math.sin(half)), tuple(location)


def _clip(angle, end, location=lambda f: (0.0, 0.0, 0.0), bone="spine"):
    """Seam samples of a one-bone loop whose turn and location are functions of the frame."""
    return {f: {bone: _z(angle(f), location(f))} for f in seam_frames(0, end)}


def test_seam_frames_are_the_two_ends_and_the_two_frames_inside_each():
    assert seam_frames(0, 20) == (0, 1, 2, 18, 19, 20)
    with pytest.raises(ValueError):
        seam_frames(0, 3)


def test_pose_jump_measures_the_short_way_round_in_degrees_and_metres():
    rot, loc = pose_jump(_z(10, (0, 0, 0)), _z(355, (0.03, 0.04, 0)))
    assert rot == pytest.approx(15)
    assert loc == pytest.approx(0.05)


def test_angular_velocity_is_signed_so_a_reversal_shows():
    forward = angular_velocity(_z(0)[0], _z(3)[0])
    back = angular_velocity(_z(3)[0], _z(0)[0])
    assert forward == pytest.approx((0, 0, 3))
    assert back == pytest.approx((0, 0, -3))


def test_a_steady_turn_that_ends_where_it_starts_loops():
    report = check_seam(_clip(lambda f: 360 * f / 20, 20), 0, 20)
    assert report == {"loops": True, "pops": [], "hitches": []}


def test_a_last_frame_off_the_first_is_a_pop_in_degrees():
    report = check_seam(_clip(lambda f: 5.0 if f == 20 else 0.0, 20), 0, 20)
    assert report["loops"] is False
    assert report["pops"] == [{"bone": "spine", "rot_deg": pytest.approx(5, abs=1e-3), "loc_m": 0.0}]


def test_a_location_jump_past_a_millimetre_is_a_pop_in_metres():
    report = check_seam(_clip(lambda f: 0.0, 20, lambda f: (0, 0, 0.004 if f == 20 else 0)), 0, 20)
    assert report["pops"] == [{"bone": "spine", "rot_deg": 0.0, "loc_m": pytest.approx(0.004)}]
    assert check_seam(_clip(lambda f: 0.0, 20, lambda f: (0, 0, 0.0005 if f == 20 else 0)), 0, 20)["loops"]


def test_root_travel_over_the_ground_is_ignored_for_the_root_and_what_it_carries():
    def walk(f):
        return {"hips": _z(0, (0.05 * f, 0.02 * f, 0.9)), "leg": _z(0, (0.05 * f + 0.1, 0.02 * f, 0.5))}

    samples = {f: walk(f) for f in seam_frames(0, 20)}
    assert not check_seam(samples, 0, 20)["loops"]
    report = check_seam(samples, 0, 20, root="hips", carried={"hips": {"leg"}})
    assert report["loops"], report


def test_root_travel_keeps_a_height_jump():
    samples = {f: {"hips": _z(0, (0.05 * f, 0, 0.9 + (0.01 if f == 20 else 0)))} for f in seam_frames(0, 20)}
    assert check_seam(samples, 0, 20, root="hips")["pops"][0]["loc_m"] == pytest.approx(0.01)


def test_an_ease_out_and_in_at_the_seam_is_a_dip():
    def eased(f):
        return 360 * (f / 20 - math.sin(2 * math.pi * f / 20) / (2 * math.pi))

    report = check_seam(_clip(eased, 20), 0, 20)
    assert report["pops"] == []
    assert [h["kind"] for h in report["hitches"]] == ["dip"]
    assert report["hitches"][0]["deg_per_frame_in"] < 0.5 and report["hitches"][0]["deg_per_frame_out"] < 0.5


def test_a_swing_that_turns_back_on_the_seam_frame_is_a_kink():
    report = check_seam(_clip(lambda f: 30 * abs(f - 10) / 10, 20), 0, 20)
    assert report["loops"]
    hitch, = report["hitches"]
    assert hitch["kind"] == "kink"
    assert hitch["deg_per_frame_in"] == pytest.approx(3) and hitch["deg_per_frame_out"] == pytest.approx(3)


def test_a_swing_that_turns_back_smoothly_on_the_seam_is_no_hitch():
    report = check_seam(_clip(lambda f: 30 * math.cos(2 * math.pi * f / 20), 20), 0, 20)
    assert report == {"loops": True, "pops": [], "hitches": []}


def test_missing_seam_samples_are_an_error():
    samples = _clip(lambda f: 0.0, 20)
    del samples[19]
    with pytest.raises(KeyError):
        check_seam(samples, 0, 20)
