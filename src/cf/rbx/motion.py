"""Frame-sampled world motion. Distances are metres, angles radians, +Y forward."""

from dataclasses import dataclass
from math import atan2, ceil, cos, dist, floor, isfinite, remainder, sin, sqrt, tau


LP_RPS = (100 / 3) / 60
DESK_CHAIR_RPS = 0.5


@dataclass(frozen=True)
class VehicleFrame:
    frame: int
    location: tuple[float, float, float]
    yaw: float
    wheel_angle: float
    tow_location: tuple[float, float, float] | None


def _xyz(point):
    coords = tuple(point)
    if len(coords) == 2:
        coords += (0.0,)
    if len(coords) != 3 or not all(map(isfinite, coords)):
        raise ValueError("expected a finite XY or XYZ point")
    return coords


def _timed_points(points, at, fps):
    points = [_xyz(p) for p in points]
    at = list(at)
    if len(at) != len(points) or len(at) < 2:
        raise ValueError("expected one frame per waypoint, with at least two waypoints")
    if not all(type(f) is int and f >= 0 for f in at) or any(b <= a for a, b in zip(at, at[1:])):
        raise ValueError("waypoint frames must be strictly increasing non-negative integers")
    if not isfinite(fps) or fps <= 0:
        raise ValueError("fps must be positive and finite")
    return points, at


def vehicle_speed_warnings(points, at, fps, max_mps) -> list[str]:
    """Report legs whose average speed between authored waypoints exceeds max_mps."""
    points, at = _timed_points(points, at, fps)
    if not isfinite(max_mps) or max_mps < 0:
        raise ValueError("max_mps must be non-negative and finite")
    warnings = []
    for a, b, start, end in zip(points, points[1:], at, at[1:]):
        speed = dist(a, b) * fps / (end - start)
        if speed > max_mps:
            warnings.append(f"vehicle leg on frames {start}-{end} averages {speed:.2f} m/s (limit {max_mps:.2f} m/s)")
    return warnings


def _leg_headings(legs, reverse):
    """Hold the nose through stops and reverse legs. Unwrap forward turns."""
    headings = []
    yaw = None
    for (a, b), backing in zip(legs, reverse):
        dx, dy = b[0] - a[0], b[1] - a[1]
        if (dx or dy) and (yaw is None or not backing):
            tangent = atan2(dx, -dy) if backing else atan2(-dx, dy)
            yaw = tangent if yaw is None else yaw + remainder(tangent - yaw, tau)
        headings.append(yaw)
    initial = next((h for h in headings if h is not None), 0.0)
    return [initial if h is None else h for h in headings]


def _steering(legs, at, reverse):
    """Blend adjacent tangents, leaving holds and reverse legs at their fixed yaw."""
    headings = _leg_headings(legs, reverse)
    samples = []
    for yaw, start, end in zip(headings, at, at[1:]):
        samples.extend([yaw] * (end - start))
    samples.append(headings[-1])
    for i in range(1, len(legs)):
        delta = headings[i] - headings[i - 1]
        if delta == 0:
            continue
        a, b = legs[i - 1]
        can_steer_before = a != b and not reverse[i - 1]
        before = min(3, (at[i] - at[i - 1]) / 2) if can_steer_before else 0
        after = min(6 - before, (at[i + 1] - at[i]) / 2)
        start, end = at[i] - before, at[i] + after
        for frame in range(ceil(start), floor(end) + 1):
            t = (frame - start) / (end - start)
            samples[frame - at[0]] = headings[i - 1] + delta * t**2 * (3 - 2 * t)
    return samples


def _stop_waypoints(points, reverse):
    """Treat holds, gear changes and turns sharper than a right angle as stops."""
    stops = [True]
    for i, (a, b, c) in enumerate(zip(points, points[1:], points[2:])):
        dot = sum((y - x) * (z - y) for x, y, z in zip(a, b, c))
        stops.append(a == b or b == c or reverse[i] != reverse[i + 1] or dot < 0)
    return stops + [True]


def vehicle_track(points, at, fps, wheel_radius, tow_offset=None, *, reverse=None):
    """Sample a timed polyline, inclusive of both end frames.

    Pass one zero-based integer frame per resolved XY/XYZ waypoint. The first
    and last legs ease at takeoff and arrival. Repeated points, gear changes
    and turns over 90 degrees have zero speed at the waypoint and ease on
    both sides. Yaw follows the tangent with up to six frames of steering
    around a corner. Short legs share the time between turns.
    reverse is one boolean per destination (points[1:]), defaulting to all False.
    A reverse leg keeps the preceding heading and subtracts distance/radius
    from wheel_angle. A shot starting in reverse faces opposite its travel.
    The optional offset is in vehicle space (+X right, +Y nose, +Z up).
    """
    points, at = _timed_points(points, at, fps)
    if not isfinite(wheel_radius) or wheel_radius <= 0:
        raise ValueError("wheel_radius must be positive and finite")
    if tow_offset is not None:
        ox, oy, oz = _xyz(tow_offset)
    legs = list(zip(points, points[1:]))
    reverse = [False] * len(legs) if reverse is None else list(reverse)
    if len(reverse) != len(legs) or not all(isinstance(flag, bool) for flag in reverse):
        raise ValueError("reverse must contain one boolean per destination waypoint")
    steering = _steering(legs, at, reverse)
    stops = _stop_waypoints(points, reverse)
    rolled_distance = 0.0
    track = []
    for i, (a, b) in enumerate(legs):
        last = i == len(legs) - 1
        ease_in, ease_out = stops[i], stops[i + 1]
        signed_length = dist(a, b) * (-1 if reverse[i] else 1)
        for frame in range(at[i], at[i + 1] + int(last)):
            t = (frame - at[i]) / (at[i + 1] - at[i])
            u = t - ease_in * t * (1 - t)**2 + ease_out * t**2 * (1 - t)
            x, y, z = (v + (w - v) * u for v, w in zip(a, b))
            yaw = steering[frame - at[0]]
            tow = None
            if tow_offset is not None:
                tow = (x + ox*cos(yaw) - oy*sin(yaw), y + ox*sin(yaw) + oy*cos(yaw), z + oz)
            wheel_angle = (rolled_distance + signed_length * u) / wheel_radius
            track.append(VehicleFrame(frame, (x, y, z), yaw, wheel_angle, tow))
        rolled_distance += signed_length
    return track


def spin(rate_rps, start, end, fps, ease_out_s=0.0):
    """Return unwrapped Z angles for an inclusive frame range, starting at zero.

    Positive ease_out_s slows the signed rate linearly to zero over the final
    seconds, capped at the shot duration. Zero keeps a constant rate.
    """
    if not isfinite(rate_rps) or not isfinite(fps) or fps <= 0:
        raise ValueError("spin requires a finite rate and positive fps")
    if not (type(start) is int and type(end) is int and 0 <= start <= end):
        raise ValueError("expected an inclusive non-negative frame range")
    if not isfinite(ease_out_s) or ease_out_s < 0:
        raise ValueError("ease_out_s must be finite and non-negative")
    duration = end - start
    braking = min(duration, ease_out_s * fps)
    angles = [tau * rate_rps * f / fps for f in range(duration + 1)]
    if braking > 0:
        onset = duration - braking
        for f in range(ceil(onset), duration + 1):
            angles[f] -= (tau * rate_rps / fps) * (f - onset)**2 / (2 * braking)
    return angles


def ball_arc(p0, p1, apex_height, frames, bounce=False):
    """Return XYZ samples including takeoff and landing, with at most one rebound.

    apex_height is clearance above the higher endpoint. A bounce contacts the
    destination Z on a whole frame and rebounds towards p1 under the same gravity,
    at about 40% of the incoming vertical speed.
    """
    a, b = _xyz(p0), _xyz(p1)
    if type(frames) is not int or frames < (5 if bounce else 2):
        raise ValueError("need two frames for a flight or five for a bounce")
    if not isfinite(apex_height) or apex_height < 0:
        raise ValueError("apex_height must be finite and non-negative")
    top = max(a[2], b[2]) + apex_height
    rise, fall = sqrt(top - a[2]), sqrt(top - b[2])
    end = frames - 1
    impact = end
    if bounce:
        if fall == 0:
            raise ValueError("a bounce needs downward speed at impact")
        flight_fraction = (rise + fall) / (rise + fall + 0.8 * fall)
        impact = min(end - 2, max(2, round(end * flight_fraction)))
    half_gravity = ((rise + fall) / impact)**2
    arc = []
    for f in range(frames):
        x, y = (v + (w - v) * f / end for v, w in zip(a[:2], b[:2]))
        if f < impact:
            z = top - (rise - (rise + fall) * f / impact)**2
        else:
            z = b[2] + half_gravity * (f - impact) * (end - f)
        arc.append((x, y, z))
    arc[0], arc[-1] = a, b
    return arc
