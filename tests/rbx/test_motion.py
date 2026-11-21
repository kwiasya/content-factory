import math

import pytest

from cf.rbx import motion


def test_vehicle_hits_timed_corners_and_rolls_without_slipping():
    track = motion.vehicle_track([(0, 0), (0, 2), (3, 2)], [6, 36, 66], 30, 0.25,
                                 tow_offset=(0, -0.5, 0.1))
    assert [key.frame for key in track] == list(range(6, 67))
    assert track[30].location == pytest.approx((0, 2, 0))
    assert track[0].yaw == pytest.approx(0)
    assert track[-1].yaw == pytest.approx(-math.pi / 2)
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
    """A 4 m rise and 1 m fall put the apex two thirds of the way to the rim."""
    arc = motion.ball_arc((0, 0, 1), (3, 0, 4), 1, 31)
    assert len(arc) == 31
    assert arc[0] == (0, 0, 1)
    assert arc[-1] == pytest.approx((3, 0, 4))
    assert arc[20] == pytest.approx((2, 0, 5))


def test_ball_bounces_once_on_the_destination_level_before_settling():
    arc = motion.ball_arc((0, 0, 1), (3, 1, 0), 0.6, 46, bounce=True)
    assert len(arc) == 46
    heights = [p[2] for p in arc]
    impact, = (i for i in range(1, 45) if heights[i] == pytest.approx(0))
    assert 0 < max(heights[impact + 1:]) < max(heights[:impact])
    assert arc[-1] == pytest.approx((3, 1, 0))


def test_retracing_a_leg_keeps_the_nose_forward_and_rolls_the_wheels_back():
    track = motion.vehicle_track([(0, 0), (0, 2), (0, 1), (0, 3)], [4, 24, 34, 54], 30, 0.25,
                                 tow_offset=(0, -0.5), reverse=[False, True, False])
    assert all(key.yaw == pytest.approx(0) for key in track)
    for a, b in zip(track, track[1:]):
        assert (b.wheel_angle - a.wheel_angle) * 0.25 == pytest.approx(b.location[1] - a.location[1])
    assert track[30].wheel_angle == pytest.approx(4)
    assert track[30].tow_location == pytest.approx((0, 0.5, 0))


def test_shot_can_start_in_reverse_after_a_hold():
    track = motion.vehicle_track([(0, 1), (0, 1), (0, 0)], [0, 5, 15], 30, 0.25, reverse=[False, True])
    assert all(math.cos(key.yaw) == pytest.approx(1) for key in track)
    assert all(key.wheel_angle == 0 for key in track[:6])
    assert track[-1].wheel_angle == pytest.approx(-4)


@pytest.mark.parametrize("reverse", [[True], [False, True, False], [False, 1]])
def test_flags_must_supply_one_boolean_per_destination(reverse):
    with pytest.raises(ValueError, match="reverse"):
        motion.vehicle_track([(0, 0), (0, 1), (0, 2)], [0, 5, 10], 30, 1, reverse=reverse)


def test_vehicle_brakes_into_a_hold_and_accelerates_out():
    track = motion.vehicle_track([(0, 0), (0, 3), (0, 3), (0, 6)], [0, 30, 42, 72], 30, 0.25)
    step = [math.dist(a.location, b.location) for a, b in zip(track, track[1:])]
    assert 0 < step[29] < step[28] < step[27] < step[15]
    assert all(d == 0 for d in step[30:42])
    assert 0 < step[42] < step[43] < step[44] < step[57]
    assert max(step[29], step[42]) < 0.02
    assert all(key.wheel_angle == pytest.approx(12) for key in track[30:43])


def test_corner_blends_yaw_across_six_frames_and_tows_around_the_exact_waypoint():
    track = motion.vehicle_track([(0, 0), (0, 2), (2, 2)], [0, 12, 24], 30, 0.25, (0, -1))
    turns = [b.yaw - a.yaw for a, b in zip(track, track[1:])]
    assert all(t == 0 for t in turns[:9] + turns[15:])
    assert all(-math.pi / 6 < t < 0 for t in turns[9:15])
    assert track[12].yaw == pytest.approx(-math.pi / 4)
    assert track[12].location == (0, 2, 0)
    assert track[12].tow_location == pytest.approx((-math.sqrt(0.5), 2 - math.sqrt(0.5), 0))
    assert all(p.location[0] == 0 for p in track[:12])
    assert all(p.location[1] == 2 for p in track[12:])


def test_close_corners_take_the_short_turn_across_the_angle_wrap():
    track = motion.vehicle_track([(-0.1, 1), (0, 0), (-0.1, -1), (0, -2)], [7, 9, 10, 12], 30, 0.25)
    initial, final = track[0].yaw, track[-1].yaw
    assert final == pytest.approx(initial)
    assert any(abs(s.yaw - initial) > 0.04 for s in track[1:-1])
    assert all(abs(s.yaw - initial) < 0.21 for s in track)


def test_lp_at_33_and_a_third_rpm_turns_five_times_in_nine_seconds():
    angles = motion.spin(motion.LP_RPS, 0, 270, 30)
    assert angles[-1] == pytest.approx(5 * math.tau)


def test_desk_chair_turns_once_in_two_seconds():
    angles = motion.spin(motion.DESK_CHAIR_RPS, 0, 60, 30)
    assert angles[-1] == pytest.approx(math.tau)


def test_steering_for_a_new_forward_leg_waits_until_backing_finishes():
    track = motion.vehicle_track([(0, 0), (0, 2), (0, 1), (2, 1)], [0, 12, 24, 36], 30, 0.25,
                                 reverse=[False, True, False])
    assert all(key.yaw == pytest.approx(0) for key in track[12:25])
    assert -math.pi / 2 < track[25].yaw < 0
    assert track[30].yaw == pytest.approx(-math.pi / 2)


def _departure_speed(track, waypoint, stride, fps):
    """Recover the one-sided endpoint speed from four samples of a cubic leg."""
    origin = track[waypoint].location
    d1, d2, d3 = (math.dist(origin, track[waypoint + i * stride].location) for i in (1, 2, 3))
    return fps * (18 * d1 - 9 * d2 + 2 * d3) / 6


@pytest.mark.parametrize("points", [
    [(0, 0), (0, 3), (0, 1), (0, 2)],
    [(0, 0), (0, 3), (2, 3), (2, 4)],
])
def test_forward_reverse_forward_reaches_zero_speed_on_both_sides_of_each_shift(points):
    track = motion.vehicle_track(points, [0, 30, 48, 73], 30, 0.25, reverse=[False, True, False])
    for waypoint, location in zip((30, 48), points[1:3]):
        assert track[waypoint].location[:2] == pytest.approx(location)
        for stride in (-1, 1):
            assert _departure_speed(track, waypoint, stride, 30) == pytest.approx(0, abs=1e-10)
        before, shift, after = (key.wheel_angle for key in track[waypoint-1:waypoint+2])
        assert (shift - before) * (after - shift) < 0


@pytest.mark.parametrize(("destination", "expected_speed"), [
    ((0, 0), 0),
    ((0.8, 0.4), 0),
    ((2, 2), 2),
])
def test_forward_turn_only_stops_when_the_angle_exceeds_ninety_degrees(destination, expected_speed):
    track = motion.vehicle_track([(0, 0), (0, 2), destination], [0, 30, 60], 30, 0.25)
    for stride in (-1, 1):
        assert _departure_speed(track, 30, stride, 30) == pytest.approx(expected_speed, abs=1e-10)
    assert track[30].location == (0, 2, 0)
    assert track[29].wheel_angle < track[30].wheel_angle < track[31].wheel_angle


def test_speed_warnings_identify_only_legs_above_the_authored_speed_limit():
    points = [(0, 0), (3, 4), (3, 4), (3, 4, 3), (2, 4, 3)]
    assert motion.vehicle_speed_warnings(points, [10, 40, 42, 57, 72], 30, 5) == [
        "vehicle leg on frames 42-57 averages 6.00 m/s (limit 5.00 m/s)"
    ]


@pytest.mark.parametrize("rate", [0.5, -0.5])
def test_spin_coasts_then_slows_to_rest_during_the_final_second(rate):
    track = motion.spin(rate, 20, 80, 30, ease_out_s=1)
    assert track[:31] == pytest.approx(motion.spin(rate, 20, 50, 30))
    steps = [abs(b - a) for a, b in zip(track[30:], track[31:])]
    assert all(a > b > 0 for a, b in zip(steps, steps[1:]))
    assert steps[-1] < steps[0] / 30
    assert track[-1] == pytest.approx(1.5 * rate * math.tau)


def test_spin_ease_can_cover_the_whole_shot_including_a_single_frame():
    assert motion.spin(1, 14, 44, 30, ease_out_s=4)[-1] == pytest.approx(math.pi)
    assert motion.spin(1, 14, 14, 30, ease_out_s=4) == [0]
    with pytest.raises(ValueError, match="ease_out_s"):
        motion.spin(1, 14, 44, 30, ease_out_s=-1)
