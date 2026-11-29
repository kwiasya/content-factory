"""Check the seam of a looping action: no pose jump and no speed change where the last frame meets the first.

A looping clip of the action library repeats its first pose on its last frame (``cf.rbx.actions``), so the
evaluated pose at ``f1`` must equal the one at ``f0`` (a *pop* otherwise), and the motion across the seam must
keep its speed (a *hitch* otherwise: a *kink*, the seam frame accelerating unlike its neighbours, or a *dip*, an
ease-out into the seam and an ease-in out of it without the motion turning back).

Poses are per-bone ``(quaternion (w, x, y, z), location (x, y, z))`` in armature space. Pure math, no Blender;
``cf/rbx/blender/loop_check.py`` samples the poses from the real library. ``root`` names a bone whose travel over
the ground (x, y) is ignored, with the bones it carries.

Ported from ``skills/blender-animation/scripts/loop_check.py`` of EL4CTEO/blender-skills:

    MIT License, Copyright (c) 2026 EL4CTEO

    Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated
    documentation files (the "Software"), to deal in the Software without restriction, including without limitation
    the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and
    to permit persons to whom the Software is furnished to do so, subject to the following conditions:

    The above copyright notice and this permission notice shall be included in all copies or substantial portions
    of the Software.

    THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO
    THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
    AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF
    CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS
    IN THE SOFTWARE.
"""

from __future__ import annotations

import math
from typing import Mapping

TOL_DEG = 0.5
TOL_M = 0.001

Quat = tuple[float, float, float, float]
Vec = tuple[float, float, float]
Pose = tuple[Quat, Vec]


def seam_frames(f0: int, f1: int) -> tuple[int, ...]:
    """The frames check_seam reads: each end and the two frames inside it."""
    if f1 - f0 < 4:
        raise ValueError(f"a loop of {f1 - f0} frames is too short to check its seam (needs 4)")
    return f0, f0 + 1, f0 + 2, f1 - 2, f1 - 1, f1


def _unit(q) -> Quat:
    n = math.sqrt(sum(c * c for c in q))
    return tuple(c / n for c in q)


def _conj(q) -> Quat:
    return q[0], -q[1], -q[2], -q[3]


def _mul(a, b) -> Quat:
    aw, ax, ay, az = a
    bw, bx, by, bz = b
    return (aw * bw - ax * bx - ay * by - az * bz,
            aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw)


def _sub(a, b) -> Vec:
    return tuple(x - y for x, y in zip(a, b))


def _len(v) -> float:
    return math.sqrt(sum(c * c for c in v))


def _dot(a, b) -> float:
    return sum(x * y for x, y in zip(a, b))


def pose_jump(a: Pose, b: Pose) -> tuple[float, float]:
    """The turn in degrees (the short way round) and the distance in metres between two poses of a bone."""
    d = min(1.0, abs(_dot(_unit(a[0]), _unit(b[0]))))
    return math.degrees(2 * math.acos(d)), _len(_sub(a[1], b[1]))


def angular_velocity(a: Quat, b: Quat) -> Vec:
    """The signed turn from a to b as a rotation vector in degrees, in a's frame, so a reversal shows."""
    q = _mul(_conj(_unit(a)), _unit(b))
    if q[0] < 0:
        q = tuple(-c for c in q)
    s = _len(q[1:])
    if s < 1e-12:
        return 0.0, 0.0, 0.0
    angle = 2 * math.atan2(s, q[0])
    return tuple(math.degrees(angle) * c / s for c in q[1:])


def _grounded(pose: Mapping[str, Pose], root: str | None, carried: Mapping[str, set] | None) -> dict:
    """The pose with the root's travel over the ground taken off it and the bones it carries."""
    if root is None or root not in pose:
        return dict(pose)
    tx, ty, _ = pose[root][1]
    moved = {root, *((carried or {}).get(root, ()))}
    return {k: (q, (t[0] - tx, t[1] - ty, t[2]) if k in moved else t) for k, (q, t) in pose.items()}


def check_seam(samples: Mapping[int, Mapping[str, Pose]], f0: int, f1: int, *, tol_deg: float = TOL_DEG,
               tol_m: float = TOL_M, root: str | None = None, carried: Mapping[str, set] | None = None) -> dict:
    """Pops and hitches of a loop from f0 to f1 (inclusive, f1 repeating f0).

    ``samples`` maps each of seam_frames(f0, f1) to its pose. A pop is a bone whose pose at f1 is more than
    tol_deg or tol_m off f0. A hitch is a bone whose turn speed changes across the seam: the four frame steps
    f1-2 … f1 = f0 … f0+2 give its velocities; a kink is a seam acceleration unlike its neighbours' by more
    than tol_deg per frame squared, a dip a seam speed under half the speed around it without turning back.
    Pops sort by size, hitches by the change of speed.
    """
    seam_frames(f0, f1)
    p0, n0, m0, m1, n1, p1 = (_grounded(samples[f], root, carried) for f in (f0, f0 + 1, f0 + 2, f1 - 2, f1 - 1, f1))
    pops, hitches = [], []
    for k in p0:
        r, t = pose_jump(p0[k], p1[k])
        if r > tol_deg or t > tol_m:
            pops.append({"bone": k, "rot_deg": round(r, 3), "loc_m": round(t, 5)})
        v1, v2 = angular_velocity(m1[k][0], n1[k][0]), angular_velocity(n1[k][0], p1[k][0])
        v3, v4 = angular_velocity(p0[k][0], n0[k][0]), angular_velocity(n0[k][0], m0[k][0])
        a_before, a_seam, a_after = _sub(v2, v1), _sub(v3, v2), _sub(v4, v3)
        jerk = _len(_sub(a_seam, tuple((x + y) / 2 for x, y in zip(a_before, a_after))))
        kink = jerk > tol_deg and jerk > max(_len(a_before), _len(a_after))
        same_dir = _dot(v1, v2) > 0 and _dot(v2, v3) > 0 and _dot(v3, v4) > 0
        lo, hi = min(_len(v2), _len(v3)), min(_len(v1), _len(v4))
        dip = same_dir and hi - lo > tol_deg and lo < 0.5 * hi
        if kink or dip:
            hitches.append({"bone": k, "deg_per_frame_in": round(_len(v2), 3),
                            "deg_per_frame_out": round(_len(v3), 3), "kind": "kink" if kink else "dip"})
    pops.sort(key=lambda x: -x["rot_deg"] - 100 * x["loc_m"])
    hitches.sort(key=lambda x: -abs(x["deg_per_frame_in"] - x["deg_per_frame_out"]))
    return {"loops": not pops, "pops": pops, "hitches": hitches}
