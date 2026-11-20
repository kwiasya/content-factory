"""Stage episode props on room marks, at floor positions or in a Roblox hand."""

from __future__ import annotations

from cf.rbx.episode import BONES

RIGHT_HAND = next(name for name in BONES if name.endswith(":RightHand"))


def prop_anchor(placement: dict, marks, *, floor_z: float = 0.0):
    """Resolve the world position of a room mark or an explicit floor position."""
    if "mark" in placement:
        point = tuple(marks[placement["mark"]])
        if len(point) == 3:
            return point
    else:
        point = tuple(placement["pos"])
    x, y = point
    return x, y, floor_z


def place_prop(obj, placement: dict, marks, rigs, *, floor_z: float = 0.0,
               grip_offset=(0.0, 0.0, 0.0), rotation=None):
    """Place an imported prop root from a validated prop entry and return it.

    Marks use world XYZ or XY on floor_z. Convert room-local coordinates to world
    coordinates before calling. A held prop follows the role's right hand.
    Grip translation is local to the bone tail. Optional XYZ Euler rotation
    is in radians, in bone space for a held prop and world space otherwise.
    """
    from mathutils import Matrix

    role = placement.get("held_by")
    if role is None:
        point = prop_anchor(placement, marks, floor_z=floor_z)
        obj.parent = None
        obj.parent_type = "OBJECT"
        obj.parent_bone = ""
    else:
        rig = rigs[role]
        if rig.type != "ARMATURE" or RIGHT_HAND not in rig.pose.bones:
            raise ValueError(f"{role}: prop requires a {RIGHT_HAND} bone")
        obj.parent = rig
        obj.parent_type = "BONE"
        obj.parent_bone = RIGHT_HAND
        point = grip_offset
    obj.matrix_parent_inverse = Matrix.Identity(4)
    obj.location = point
    if rotation is not None:
        obj.rotation_mode = "XYZ"
        obj.rotation_euler = rotation
    return obj
