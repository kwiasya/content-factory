"""Frame-sampled world motion. Distances are metres, angles radians, +Y forward."""

from dataclasses import dataclass
from math import atan2, cos, dist, isfinite, remainder, sin, sqrt, tau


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


def vehicle_track(points, at, fps, wheel_radius, tow_offset=None):
    """Sample a timed polyline, inclusive of both end frames.

    Pass one zero-based integer frame per resolved XY/XYZ waypoint. The first
    and last legs ease at the outside ends. Yaw changes at the corner frame.
    wheel_angle accumulates positive distance/radius. The optional offset is
    in vehicle space (+X right, +Y nose, +Z up).
    """
    points = [_xyz(p) for p in points]
    at = list(at)
    if len(at) != len(points) or len(at) < 2:
        raise ValueError("expected one frame per waypoint, with at least two waypoints")
    if not all(type(f) is int and f >= 0 for f in at) or any(b <= a for a, b in zip(at, at[1:])):
        raise ValueError("waypoint frames must be strictly increasing non-negative integers")
    if not all(isfinite(v) and v > 0 for v in (fps, wheel_radius)):
        raise ValueError("fps and wheel_radius must be positive")
    if tow_offset is not None:
        ox, oy, oz = _xyz(tow_offset)
    legs = list(zip(points, points[1:]))
    yaw = next((atan2(a[0] - b[0], b[1] - a[1]) for a, b in legs if a[:2] != b[:2]), 0.0)
    travelled = 0.0
    track = []
    for i, (a, b) in enumerate(legs):
        first, last = i == 0, i == len(legs) - 1
        if a[:2] != b[:2]:
            heading = atan2(a[0] - b[0], b[1] - a[1])
            yaw += remainder(heading - yaw, tau)
        length = dist(a, b)
        for frame in range(at[i], at[i + 1] + int(last)):
            t = (frame - at[i]) / (at[i + 1] - at[i])
            # Cubic Hermite with unit endpoint speed except at takeoff and arrival.
            u = t - first * t * (1 - t)**2 + last * t**2 * (1 - t)
            x, y, z = (v + (w - v) * u for v, w in zip(a, b))
            tow = None
            if tow_offset is not None:
                tow = (x + ox*cos(yaw) - oy*sin(yaw), y + ox*sin(yaw) + oy*cos(yaw), z + oz)
            track.append(VehicleFrame(frame, (x, y, z), yaw, (travelled + length * u) / wheel_radius, tow))
        travelled += length
    return track


def spin(rate_rps, start, end, fps):
    """Unwrapped local Z angles from start through end, with zero at start."""
    if not isfinite(rate_rps) or not isfinite(fps) or fps <= 0:
        raise ValueError("spin requires a finite rate and positive fps")
    if not (type(start) is int and type(end) is int and 0 <= start <= end):
        raise ValueError("expected an inclusive non-negative frame range")
    return [tau * rate_rps * f / fps for f in range(end - start + 1)]


def ball_arc(p0, p1, apex_height, frames, bounce=False):
    """Return XYZ samples including takeoff and landing, with at most one rebound.

    apex_height is clearance above the higher endpoint. A bounce contacts the
    destination Z on a whole frame, then continues towards p1 under the same gravity.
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
        # Rebound at about 40% of the incoming vertical speed.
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
