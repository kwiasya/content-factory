"""Set up the Roblox family picture window, lights and Blender 5.3 scene effect."""

from __future__ import annotations

import json
from math import radians
from pathlib import Path

from cf.rbx.episode import FPS

LOOK_PATH = Path(__file__).resolve().parents[4] / "formats" / "roblox-family" / "look.json"
_EFFECT = "Roblox Family Look"
_LIGHT_TAG = "cf_rbx_look_light"


def load_preset(path: Path | str = LOOK_PATH) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def resolve_fps(preset: dict, fps: int | None = None) -> int:
    """Select the default rate or an explicit episode rate."""
    output = preset["output"]
    rate = output["fps"] if fps is None else fps
    if type(rate) is not int or rate not in FPS or rate not in output["fps_presets"]:
        raise ValueError(f"unsupported Roblox family frame rate: {rate!r}")
    return rate


def apply_look(scene, preset: dict | None = None, *, fps: int | None = None, origin=(0, 0, 0)):
    """Apply a look preset to a Blender scene and return it.

    Pass fps=60 for a 60 fps episode. Origin is the floor centre of the active
    room, in world metres. Call again after switching rooms to move the lights.
    Existing scene effects are kept in the stack. A custom world shader controls
    its own brightness unless a Background feeds the active World Output directly.
    """
    preset = load_preset() if preset is None else preset
    rate = resolve_fps(preset, fps)
    render = scene.render
    render.engine = "BLENDER_EEVEE"
    render.resolution_x, render.resolution_y = preset["output"]["resolution"]
    render.resolution_percentage = 100
    render.pixel_aspect_x = render.pixel_aspect_y = 1
    render.use_border = False
    render.fps, render.fps_base = rate, 1.0
    render.use_motion_blur = preset["motion_blur"]
    render.use_compositing = True
    render.use_sequencer = False
    render.film_transparent = False
    render.image_settings.file_format = "PNG"
    render.image_settings.color_mode = "RGB"
    render.image_settings.color_depth = "8"
    render.image_settings.color_management = "FOLLOW_SCENE"
    scene.eevee.taa_render_samples = preset["samples"]
    scene.eevee.use_shadows = True

    for setting, value in preset["color_management"].items():
        setattr(scene.view_settings, setting, value)
    for obj in scene.objects:
        if obj.type == "CAMERA":
            obj.data.dof.use_dof = preset["depth_of_field"]

    _lighting(scene, preset["lighting"], origin)
    _compositor(scene, preset["saturation"], preset["bloom"])
    return scene


def _lighting(scene, lighting: dict, origin) -> None:
    import bpy
    from mathutils import Vector

    lights = {obj.get(_LIGHT_TAG): obj for obj in scene.collection.objects if obj.type == "LIGHT"}
    for role in ("key", "fill"):
        light = lights.get(role)
        if light is None:
            name = f"RBX {role.title()}"
            data = bpy.data.lights.new(name, lighting[role]["kind"].upper())
            light = bpy.data.objects.new(name, data)
            scene.collection.objects.link(light)
            light[_LIGHT_TAG] = role
        lights[role] = light

    key = lights["key"]
    key.location = origin
    key.rotation_euler = tuple(map(radians, lighting["key"]["angle_deg"]))
    key.data.energy = lighting["key"]["strength"]
    # The key reaches interior sets through walls. The large fill casts soft contact shadows.
    key.data.use_shadow = False

    fill = lights["fill"]
    spec = lighting["fill"]
    fill.location = Vector(origin) + Vector(spec["position"])
    fill.rotation_euler = (0, 0, 0)
    fill.data.energy = spec["power_at_full_strength_watts"] * spec["strength_ratio"]
    fill.data.size = spec["size_m"]
    fill.data.use_shadow = True
    fill.data.use_shadow_jitter = lighting["shadows"] == "soft"

    world = scene.world
    if world is None:
        scene.world = world = bpy.data.worlds.new("RBX World")
    elif world.users > 1:
        scene.world = world = world.copy()
    world.use_nodes = True
    tree = world.node_tree
    output = next((n for n in tree.nodes if n.type == "OUTPUT_WORLD" and n.is_active_output), None)
    if output and output.inputs["Surface"].is_linked:
        background = output.inputs["Surface"].links[0].from_node
        if background.type == "BACKGROUND" and not background.inputs["Strength"].is_linked:
            background.inputs["Strength"].default_value = lighting["world_strength"]


def _compositor(scene, saturation: float, bloom: dict) -> None:
    import bpy

    effect = scene.compositor_effects.get(_EFFECT)
    if effect is None:
        effect = scene.compositor_effects.new(_EFFECT)
    tree = effect.node_group
    if tree is None or tree.users > 1:
        tree = bpy.data.node_groups.new(_EFFECT, "CompositorNodeTree")
        tree.allow_usage_in_scene_compositor_effect = True
        tree.interface.new_socket(name="Image", in_out="INPUT", socket_type="NodeSocketColor")
        tree.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        effect.node_group = tree
    tree.nodes.clear()
    source = tree.nodes.new("NodeGroupInput")
    color = tree.nodes.new("CompositorNodeHueSat")
    color.inputs["Saturation"].default_value = saturation
    glare = tree.nodes.new("CompositorNodeGlare")
    glare.inputs["Type"].default_value = bloom["type"].title()
    glare.inputs["Quality"].default_value = "High"
    glare.inputs["Threshold"].default_value = bloom["threshold"]
    glare.inputs["Size"].default_value = bloom["size"]
    glare.inputs["Strength"].default_value = bloom["mix"]
    output = tree.nodes.new("NodeGroupOutput")

    for i, node in enumerate((source, color, glare, output)):
        node.location = (i * 220, 0)
    tree.links.new(source.outputs["Image"], color.inputs["Image"])
    tree.links.new(color.outputs["Image"], glare.inputs["Image"])
    tree.links.new(glare.outputs["Image"], output.inputs["Image"])
    effect.enable_for_render = True
    effect.enable_for_preview = True
