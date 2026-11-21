import math

import pytest

from cf.rbx import motion


def test_vehicle_hits_timed_corners_faces_the_tangent_and_rolls_without_slipping():
    track = motion.vehicle_track([(0, 0), (0, 2), (3, 2)], [6, 36, 66], 30, 0.25,
                                 tow_offset=(0, -0.5, 0.1))
    assert [key.frame for key in track] == list(range(6, 67))
    assert track[30].location == pytest.approx((0, 2, 0))
    assert track[0].yaw == pytest.approx(0)
    assert track[30].yaw == pytest.approx(-math.pi / 2)
    assert track[-1].location == pytest.approx((3, 2, 0))
    assert track[-1].tow_location == pytest.approx((2.5, 2, 0.1))
    for a, b in zip(track, track[1:]):
        distance = math.dist(a.location, b.location)
        assert (b.wheel_angle - a.wheel_angle) * 0.25 == pytest.approx(distance, rel=0.02)
    assert 0 < track[1].location[1] < track[15].location[1] - track[14].location[1]
    assert 0 < 3 - track[-2].location[0] < track[-15].location[0] - track[-16].location[0]


def test_spin_is_unwrapped_and_measured_in_revolutions_per_second():
    angles = motion.spin(-1.5, 17, 77, 30)
    assert len(angles) == 61
    assert angles[0] == 0
    assert angles[30] == pytest.approx(-3 * math.pi)
    assert angles[-1] == pytest.approx(-6 * math.pi)


def test_ball_passes_over_the_higher_endpoint_and_lands_on_the_rim():
    arc = motion.ball_arc((0, 0, 1), (3, 0, 4), 1, 31)
    assert len(arc) == 31
    assert arc[0] == (0, 0, 1)
    assert arc[-1] == pytest.approx((3, 0, 4))
    # Rise 4 m and fall 1 m under constant gravity: the apex is 2/3 of the way there.
    assert arc[20] == pytest.approx((2, 0, 5))


def test_ball_bounces_once_on_the_destination_level_before_settling():
    arc = motion.ball_arc((0, 0, 1), (3, 1, 0), 0.6, 46, bounce=True)
    assert len(arc) == 46
    heights = [p[2] for p in arc]
    impact, = (i for i in range(1, 45) if heights[i] == pytest.approx(0))
    assert 0 < max(heights[impact + 1:]) < max(heights[:impact])
    assert arc[-1] == pytest.approx((3, 1, 0))
