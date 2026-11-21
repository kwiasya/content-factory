"""Run this same file inside factory-startup Blender for each shot probe."""

import math
import os
import subprocess
import sys
from pathlib import Path


def _material(name, color):
    import bpy

    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get("Principled BSDF")
    shader.inputs['Base Color'].default_value = (*color, 1)
    return mat


def _cube(name, position, scale, color, parent=None):
    import bpy

    bpy.ops.mesh.primitive_cube_add(size=2)
    obj = bpy.context.object
    obj.name, obj.parent, obj.location, obj.scale = name, parent, position, scale
    obj.data.materials.append(_material(name, color))
    return obj


def _truck_shot(directory):
    """Render X-axle wheels and independently keyed monitors sharing a UV mesh."""
    import bpy
    from mathutils import Matrix, Vector
    from cf.rbx import motion
    from cf.rbx.blender import screens, vehicles
    from cf.rbx.blender.clock import bf

    scene = bpy.context.scene
    bpy.data.objects.remove(bpy.data.objects["Cube"], do_unlink=True)
    root = bpy.data.objects.new("truck", None)
    scene.collection.objects.link(root)
    _cube("chassis", (0, 0, 0.24), (0.29, 0.48, 0.13), (0.15, 0.66, 0.03), root)
    _cube("cab", (0, 0.07, 0.43), (0.24, 0.22, 0.12), (0.04, 0.16, 0.21), root)
    wheels = []
    for x in (-0.30, 0.30):
        for y in (-0.31, 0.31):
            bpy.ops.mesh.primitive_cylinder_add(vertices=20, radius=0.15, depth=0.09)
            wheel = bpy.context.object
            wheel.data.transform(Matrix.Rotation(math.pi / 2, 4, 'Y'))
            wheel.parent, wheel.location = root, (x, y, 0.15)
            wheel.data.materials.append(_material("tire", (0.018, 0.022, 0.025)))
            _cube("spoke", (math.copysign(0.048, x), 0, 0), (0.009, 0.018, 0.11),
                  (0.65, 0.7, 0.72), wheel)
            wheels.append(wheel)
    track = motion.vehicle_track([(-1.1, -0.35, 0), (0, -0.35, 0), (1.1, -0.1, 0)],
                                 [0, 12, 24], 30, 0.15)
    vehicles.animate(root, track, [w.name for w in wheels])
    _cube("floor", (0, 0, -0.08), (5, 5, 0.08), (0.16, 0.21, 0.25))
    _cube("monitor", (0, 1.45, 1.15), (1.18, 0.055, 0.61), (0.02, 0.03, 0.045))
    bpy.ops.mesh.primitive_plane_add(size=2, location=(0, 1.38, 1.15),
                                     rotation=(math.pi / 2, 0, 0))
    surface = bpy.context.object
    surface.scale = (1.12, 0.55, 1)
    for f, image in ((0, "ready"), (12, "go"), (24, "ready")):
        screens.set_image(surface, (0, 0, 1, 1), directory / (image + ".png"), f)

    spare = surface.copy()
    scene.collection.objects.link(spare)
    spare.location.x += 10
    screens.set_image(spare, (0, 0, 1, 1), directory / "go.png", 24)

    camera = scene.camera
    camera.location = (1.25, -6, 2.15)
    camera.rotation_euler = (Vector((0, 0.40, 0.92)) - camera.location).to_track_quat('-Z', 'Y').to_euler()
    camera.data.type, camera.data.ortho_scale = 'ORTHO', 4.5
    light = bpy.data.objects["Light"]
    light.location, light.data.energy, light.data.shadow_soft_size = (-2, -3, 5), 1100, 2
    scene.world.color = (0.32, 0.32, 0.32)
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 6
    scene.render.resolution_x, scene.render.resolution_y = 320, 180
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = 'Standard'
    for frame in (0, 11, 12, 24):
        scene.frame_set(bf(frame))
        sample = track[frame]
        assert (root.location - Vector(sample.location)).length < 1e-5
        assert abs(root.rotation_euler.z - sample.yaw) < 1e-5
        assert abs(wheels[0].rotation_euler.x * 0.15 + sample.wheel_angle * 0.15) < 1e-5
        if frame != 11:
            scene.render.filepath = str(directory / f"truck-{frame:02}.png")
            bpy.ops.render.render(write_still=True)


def _probe(name, directory):
    import pytest

    blender = Path(os.environ.get("CF_BLENDER", "/Applications/Blender.app/Contents/MacOS/Blender"))
    if not blender.is_file():
        pytest.skip("Blender is not installed")
    run = subprocess.run(
        [str(blender), "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code",
         "1", "--python", __file__, "--", name, str(directory)],
        capture_output=True, text=True, timeout=180,
        env={**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[2] / "src")},
    )
    assert run.returncode == 0, (run.stdout + run.stderr)[-3000:]


def test_cube_truck_and_keyed_screen_render_three_stills(tmp_path):
    from PIL import Image, ImageDraw, ImageFont

    for name, color, label in (("ready", "#cb4717", "READY"), ("go", "#008b87", "GO")):
        artwork = Image.new("RGB", (256, 128), color)
        draw = ImageDraw.Draw(artwork)
        draw.rectangle((7, 7, 248, 120), outline="white", width=3)
        draw.text((128, 64), label, fill="white", font=ImageFont.load_default(size=49), anchor="mm")
        artwork.save(tmp_path / (name + ".png"))
    _probe("truck", tmp_path)
    for f in (0, 12, 24):
        with Image.open(tmp_path / f"truck-{f:02}.png") as image:
            assert image.size == (320, 180)
            screen = image.crop((130, 32, 200, 55)).convert("RGB")
            screen_pixels = (screen.getpixel((x, y)) for y in range(screen.height) for x in range(screen.width))
            hits = sum((g > 2 * r if f == 12 else r > 2 * g) for r, g, b in screen_pixels)
            assert hits > screen.width * screen.height / 2


def _cable_shot():
    import bpy
    from mathutils import Vector
    from cf.rbx.blender import cable
    from cf.rbx.blender.clock import bf

    scene = bpy.context.scene
    scene.frame_start, scene.frame_end = bf(0), bf(8)
    anchors = []
    for name in ("controller", "console port"):
        obj = bpy.data.objects.new(name, None)
        scene.collection.objects.link(obj)
        anchors.append(obj)
    controller, console = anchors
    for f, x in ((0, 0.30), (3, 0.50), (4, 0.50), (7, 1.00)):
        controller.location.x = x
        controller.keyframe_insert("location", frame=bf(f))
    scene.frame_set(bf(2), subframe=0.25)
    lead = cable.make(scene, controller, console, 0.5, pop_frame=4)
    assert scene.frame_current == bf(2) and scene.frame_subframe == 0.25
    plug, = lead.children
    for f in (7, 0, 4, 3):
        scene.frame_set(bf(f))
        points = [Vector(p.co[:3]) for p in lead.data.splines[0].points]
        length = sum((p - q).length for p, q in zip(points, points[1:]))
        assert abs(length - 0.5) < 0.0001, (f, length)
        assert (points[0] - controller.location).length < 1e-5
        assert (points[-1] - plug.matrix_world.translation).length < 1e-5
        if f < 4:
            assert (points[-1] - console.location).length < 1e-5
        else:
            assert (points[-1] - console.location).length > 0.03
        if f == 0:
            assert min(p.z for p in points) < -0.1
        if f == 3:
            assert all(abs(p.z) < 1e-5 for p in points)


def _slack_pop():
    import bpy
    from cf.rbx.blender import cable
    from cf.rbx.blender.clock import bf

    scene = bpy.context.scene
    scene.frame_start, scene.frame_end = bf(0), bf(3)
    controller = bpy.data.objects["Cube"]
    console = bpy.data.objects["Light"]
    console.location = (0.4, 0, 0)
    lead = cable.make(scene, controller, console, 0.5, pop_frame=2)
    plug, = lead.children
    scene.frame_set(bf(1), subframe=0.9)
    assert (plug.location - console.location).length < 1e-5
    scene.frame_set(bf(2))
    assert (plug.location - console.location).length > 0.03


def _cable_visibility():
    import bpy
    from cf.rbx.blender import cable
    from cf.rbx.blender.clock import bf
    from cf.rbx.blender.props import fcurves

    scene = bpy.context.scene
    controller, console = bpy.data.objects["Cube"], bpy.data.objects["Light"]
    console.location = (0.45, 0, 0)
    shots = [(bf(3), bf(6)), (bf(7), bf(11))]
    leads = []
    for start, end in shots:
        scene.frame_start, scene.frame_end = start, end
        leads.append(cable.make(scene, controller, console, 0.5))
    scene.frame_start, scene.frame_end = bf(0), bf(13)
    for frame in range(scene.frame_end, scene.frame_start - 1, -1):
        scene.frame_set(frame)
        for lead, (start, end) in zip(leads, shots):
            hidden = not start <= frame <= end
            for part in (lead, *lead.children):
                assert part.hide_render == hidden and part.hide_viewport == hidden, (part.name, frame)
    for lead in leads:
        plug, = lead.children
        assert lead.data.materials[0] == bpy.data.materials["Cable rubber"]
        assert plug.data.materials[0] == bpy.data.materials["Cable rubber"]
        assert plug.data.materials[1] == bpy.data.materials["Plug metal"]
        for part in (lead, *lead.children):
            curves = {c.data_path: c for c in fcurves(part)}
            for path in ("hide_render", "hide_viewport"):
                assert all(k.interpolation == "CONSTANT" for k in curves[path].keyframe_points)


def _cable_overextension():
    import warnings
    import bpy
    from cf.rbx.blender import cable
    from cf.rbx.blender.clock import bf

    scene = bpy.context.scene
    scene.frame_start, scene.frame_end = bf(20), bf(26)
    controller, console = bpy.data.objects["Cube"], bpy.data.objects["Light"]
    console.location = (0, 0, 0)
    for frame, x in enumerate((0.5, 0.58, 0.5, 0.62, 0.75, 0.85, 0.91), 20):
        controller.location.x = x
        controller.keyframe_insert("location", frame=bf(frame))
    for pop, expected in ((24, (21, 23)), (None, (21, 23, 24, 25, 26)), (21, ())):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            lead = cable.make(scene, controller, console, 0.5, pop_frame=pop)
        notices = [w.message for w in caught if isinstance(w.message, cable.CableOverextensionWarning)]
        assert [notice.frames for notice in notices] == ([expected] if expected else [])
        if notices:
            assert controller.name in str(notices[0]) and console.name in str(notices[0])
            assert str(list(expected)) in str(notices[0])
        assert lead.type == "CURVE"


def test_cable_reports_overextension_on_connected_episode_frames(tmp_path):
    _probe("overextension", tmp_path)


def test_cables_and_plugs_are_visible_only_in_their_shots(tmp_path):
    _probe("visibility", tmp_path)


def test_slack_plug_retracts_from_its_actual_socket_position(tmp_path):
    _probe("slack", tmp_path)


def test_short_cable_sags_goes_taut_and_pops_on_the_cue(tmp_path):
    _probe("cable", tmp_path)


if __name__ == "__main__":
    if sys.argv[-2] == "truck":
        _truck_shot(Path(sys.argv[-1]))
    elif sys.argv[-2] == "overextension":
        _cable_overextension()
    elif sys.argv[-2] == "visibility":
        _cable_visibility()
    elif sys.argv[-2] == "slack":
        _slack_pop()
    else:
        _cable_shot()
