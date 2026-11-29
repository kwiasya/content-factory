"""Bake a fixed-length controller lead and its detachable console plug."""

import warnings
from math import isclose, isfinite

from .clock import bf, mf
from .props import fcurves, key_hidden

_SEGMENTS = 16


class CableOverextensionWarning(UserWarning):
    """The connected anchors exceeded the cable length on these episode frames."""

    def __init__(self, controller, port, length_m, frames):
        self.frames = tuple(frames)
        super().__init__(f"{controller} exceeded the {length_m:g} m cable length from {port} "
                         f"on episode frames {list(self.frames)}")


def _shape(a, b, length):
    """Match the rendered polyline length by deepening a quadratic bow.

    The bow is perpendicular to the chord so its length grows with depth.
    A vertical chord sags sideways.
    """
    from mathutils import Vector

    chord = b - a
    axis = chord.normalized()
    down = Vector((0, 0, -1))
    sag = down - axis * down.dot(axis)
    if sag.length < 1e-5:
        sag = Vector((1, 0, 0))
    sag.normalize()
    ts = [i / _SEGMENTS for i in range(_SEGMENTS + 1)]
    base = [a + chord * t for t in ts]
    if chord.length >= length - 1e-7:
        return base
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

    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (*color, 1)
    shader.inputs["Metallic"].default_value = metallic
    return mat


def _plug(scene, lead):
    """Build the dark housing and metal collar with the exposed tip at the origin."""
    import bpy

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
    The console holds the tip through the last subframe before release. When the
    controller is out of reach, the wire stops at full extension. One
    CableOverextensionWarning lists the affected zero-based episode frames in
    its frames tuple. At pop_frame the tip recoils and follows the controller.
    Returns the bevelled curve with the plug as its child. Both are visible
    in renders and the viewport only from frame_start through frame_end,
    with CONSTANT visibility keys at the shot boundaries.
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
    key_hidden(lead, True, scene.frame_start - 1)
    key_hidden(lead, False, scene.frame_start)
    key_hidden(lead, True, scene.frame_end + 1)

    saved = scene.frame_current, scene.frame_subframe
    release = None if pop_frame is None else bf(pop_frame)
    fps = scene.render.fps / scene.render.fps_base
    overextended = []
    try:
        if release is not None:
            scene.frame_set(release)
            from_controller = b_obj.matrix_world.translation - a_obj.matrix_world.translation
            recoil = from_controller.normalized() * (0.80 * min(from_controller.length, length_m))
            hanging = Vector((0, 0, -0.80 * length_m))
        for f in range(scene.frame_start, scene.frame_end + 1):
            scene.frame_set(f)
            a, b = a_obj.matrix_world.translation.copy(), b_obj.matrix_world.translation.copy()
            separation = (a - b).length
            if release is not None and f >= release:
                elapsed = (f - release) / fps
                drop = min(1, elapsed / 0.18)
                b = a + recoil.lerp(hanging, drop)
            elif separation > length_m:
                if not isclose(separation, length_m, rel_tol=1e-6):
                    overextended.append(mf(f))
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
                if curve.data_path in ("hide_render", "hide_viewport"):
                    continue
                for key in curve.keyframe_points:
                    key.interpolation = 'CONSTANT' if release == key.co.x + 1 else 'LINEAR'
    finally:
        scene.frame_set(saved[0], subframe=saved[1])
    if overextended:
        warnings.warn(CableOverextensionWarning(a_obj.name, b_obj.name, length_m, overextended), stacklevel=2)
    return lead
