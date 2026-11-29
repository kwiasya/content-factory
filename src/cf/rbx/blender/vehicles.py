"""Bake motion planner samples onto a +Y-forward vehicle and its wheel pivots."""

from .clock import bf
from .props import fcurves


def wheel_pivots(obj, wheels, nose_rad):
    """Hang each wheel's parts on a new empty at the wheel's centre and return the empties' names.

    Wheels list the model object names under obj that roll together. Each empty sits
    at the centre of its parts' bounds in obj's space, turned nose_rad about Z, so its
    X is the axle that animate rolls about when the nose heads nose_rad from +Y.
    """
    import bpy
    from mathutils import Matrix, Vector

    bpy.context.view_layer.update()
    parts = {part.name: part for part in obj.children_recursive}
    to_obj = obj.matrix_world.inverted()
    names = []
    for i, group in enumerate(wheels):
        members = [parts[name] for name in group]
        corners = [to_obj @ part.matrix_world @ Vector(c) for part in members for c in part.bound_box]
        centre = [(min(c[k] for c in corners) + max(c[k] for c in corners)) / 2 for k in range(3)]
        pivot = bpy.data.objects.new(f"{obj.name}.wheel.{i}", None)
        for collection in obj.users_collection:
            collection.objects.link(pivot)
        pivot.parent = obj
        pivot.matrix_parent_inverse = Matrix.Identity(4)
        pivot.location, pivot.rotation_euler = centre, (0.0, 0.0, nose_rad)
        bpy.context.view_layer.update()
        for part in members:
            world = part.matrix_world.copy()
            part.parent = pivot
            part.matrix_parent_inverse = Matrix.Identity(4)
            part.matrix_world = world
        names.append(pivot.name)
    return names


def animate(obj, track, wheel_names):
    """Apply zero-based VehicleFrames to a root and named descendant wheel pivots.

    Each wheel rolls about its own X axle. Its imported rest rotation is kept.
    The unparented root's origin and local axes are in room/world coordinates.
    Linear interpolation applies only to transform keys for this track.
    """
    parts = {part.name: part for part in obj.children_recursive}
    wheels = [parts[name] for name in wheel_names]
    for part in (obj, *wheels):
        part.rotation_mode = 'XYZ'
    for wheel in wheels:
        if "cf_axle_rest_x" not in wheel:
            wheel["cf_axle_rest_x"] = wheel.rotation_euler.x
    frames = set()
    for key in track:
        frame = bf(key.frame)
        frames.add(frame)
        obj.location = key.location
        obj.rotation_euler.z = key.yaw
        obj.keyframe_insert("location", frame=frame)
        obj.keyframe_insert("rotation_euler", index=2, frame=frame)
        for wheel in wheels:
            wheel.rotation_euler.x = wheel["cf_axle_rest_x"] - key.wheel_angle
            wheel.keyframe_insert("rotation_euler", index=0, frame=frame)

    for part in (obj, *wheels):
        for curve in fcurves(part):
            axle = 2 if part == obj else 0
            if ((curve.data_path == "rotation_euler" and curve.array_index == axle)
                    or (part == obj and curve.data_path == "location")):
                for key in curve.keyframe_points:
                    if key.co.x in frames:
                        key.interpolation = 'LINEAR'
