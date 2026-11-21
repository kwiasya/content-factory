"""Bake a fixed-length controller lead and its detachable console plug."""

from math import isfinite

from .clock import bf
from .props import fcurves

_SEGMENTS = 16


def _shape(a, b, length):
    from mathutils import Vector

    chord = b - a
    axis = chord.normalized()
    down = Vector((0, 0, -1))
    sag = down - axis * down.dot(axis)
    if sag.length < 1e-5:
        sag = Vector((1, 0, 0))  # Vertical ports need room for a sideways loop.
    sag.normalize()
    ts = [i / _SEGMENTS for i in range(_SEGMENTS + 1)]
    base = [a + chord * t for t in ts]
    if chord.length >= length - 1e-7:
        return base
    # A quadratic bow perpendicular to the chord grows monotonically in length.
    # Match the length of the actual rendered polyline, including its short chords.
    offsets = [sag * (4 * t * (1 - t)) for t in ts]
    lo, hi = 0.0, length
    for _ in range(22):
        depth = (lo + hi) / 2
        points = [p + d * depth for p, d in zip(base, offsets)]
        if sum((p - q).length for p, q in zip(points, points[1:])) < length:
            lo = depth
        else:
            hi = depth
    return points


def _material(name, color, metallic):
    import bpy

    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (*color, 1)
    shader.inputs["Metallic"].default_value = metallic
    return mat


def _plug(scene, lead):
    import bpy

    # The origin is the exposed tip. The dark housing sits behind a metal collar.
    verts, faces = [], []
    for y, w, h in ((-0.030, 0.008, 0.005), (-0.007, 0.008, 0.005),
                    (-0.007, 0.005, 0.0025), (0, 0.005, 0.0025)):
        verts.extend([(-w, y, -h), (w, y, -h), (w, y, h), (-w, y, h)])
    faces.append((0, 1, 2, 3))
    for start in (0, 4, 8):
        for i in range(4):
            j = (i + 1) % 4
            faces.append((start+i, start+i+4, start+j+4, start+j))
    faces.append((15, 14, 13, 12))
    mesh = bpy.data.meshes.new("plug")
    mesh.from_pydata(verts, [], faces)
    mesh.materials.append(lead.data.materials[0])
    mesh.materials.append(_material("Plug metal", (0.55, 0.58, 0.63), 0.75))
    for face in list(mesh.polygons)[9:]:
        face.material_index = 1
    plug = bpy.data.objects.new("Console plug", mesh)
    scene.collection.objects.link(plug)
    plug.parent = lead
    return plug


def make(scene, a_obj, b_obj, length_m, pop_frame=None):
    """Bake over scene.frame_start..frame_end after anchor animation is staged.

    a_obj is the controller jack, b_obj the console port (world-space origins).
    Before release the console holds the tip. If the controller is staged out
    of reach, the wire stops at full extension. At the zero-based episode
    pop_frame the tip recoils from its socket and swings down with the controller.
    Returns the bevelled curve, with the visible plug as its child.
    """
    import bpy
    from mathutils import Vector

    if not isfinite(length_m) or length_m <= 0:
        raise ValueError("cable length must be positive and finite")
    data = bpy.data.curves.new("Controller lead", 'CURVE')
    data.dimensions, data.bevel_depth, data.bevel_resolution = '3D', 0.0025, 2
    data.materials.append(_material("Cable rubber", (0.025, 0.028, 0.035), 0))
    spline = data.splines.new('POLY')
    spline.points.add(_SEGMENTS)
    lead = bpy.data.objects.new("Controller lead", data)
    scene.collection.objects.link(lead)
    plug = _plug(scene, lead)

    saved = scene.frame_current, scene.frame_subframe
    release = None if pop_frame is None else bf(pop_frame)
    fps = scene.render.fps / scene.render.fps_base
    try:
        if release is not None:
            scene.frame_set(release)
            from_controller = b_obj.matrix_world.translation - a_obj.matrix_world.translation
            recoil = from_controller.normalized() * (0.80 * min(from_controller.length, length_m))
            hanging = Vector((0, 0, -0.80 * length_m))
        for f in range(scene.frame_start, scene.frame_end + 1):
            scene.frame_set(f)
            a, b = a_obj.matrix_world.translation.copy(), b_obj.matrix_world.translation.copy()
            if release is not None and f >= release:
                elapsed = (f - release) / fps
                drop = min(1, elapsed / 0.18)
                b = a + recoil.lerp(hanging, drop)
            elif (a - b).length > length_m:
                a = b + (a - b).normalized() * length_m
            points = _shape(a, b, length_m)
            for control, coord in zip(spline.points, points):
                control.co = (*coord, 1)
                control.keyframe_insert("co", frame=f)
            plug.location = points[-1]
            plug.rotation_euler = (points[-1] - points[-2]).to_track_quat('Y', 'Z').to_euler()
            plug.keyframe_insert("location", frame=f)
            plug.keyframe_insert("rotation_euler", frame=f)
        for owner in (data, plug):
            for curve in fcurves(owner):
                for key in curve.keyframe_points:
                    # Keep the tip in the port through the subframe before the pop.
                    key.interpolation = 'CONSTANT' if release == key.co.x + 1 else 'LINEAR'
    finally:
        scene.frame_set(saved[0], subframe=saved[1])
    return lead
