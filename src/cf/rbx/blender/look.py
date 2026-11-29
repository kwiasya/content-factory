"""Set up the Roblox family picture window, lights and Blender 5.3 scene effect."""

from __future__ import annotations

import json
from math import radians
from pathlib import Path

from cf.rbx.episode import FPS, LIGHTS, full_short

LOOK_PATH = Path(__file__).resolve().parents[4] / "formats" / "roblox-family" / "look.json"
STYLE_PATH = LOOK_PATH.with_name("style.json")
WINDOW_PROP = "cf_frame_window"
_EFFECT = "Roblox Family Look"
_LIGHT_TAG = "cf_rbx_look_light"


WINDOW_MATERIAL = "window_exterior"
WINDOW_TINT = "cf_window_tint"
_EMISSION_TAG = "cf_rbx_emission"


def load_preset(path: Path | str = LOOK_PATH) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


_style: dict | None = None


def use_style(style: dict | None) -> None:
    """Read the frame window, face aim and title box from style (an episode's Format style,
    zones.episode_style) from now on; None goes back to STYLE_PATH."""
    global _style
    _style = style


def load_style() -> dict:
    """The style tokens in use: the one use_style set, else STYLE_PATH."""
    return _style if _style is not None else json.loads(Path(STYLE_PATH).read_text(encoding="utf-8"))


PICTURE_SIZE = {aspect: tuple(spec["resolution"]) for aspect, spec in load_preset()["presets"].items()}


def preset(aspect: str) -> dict:
    """Picture, camera sensor and still format for an episode aspect."""
    return load_preset()["presets"][aspect]


FINAL = "final"


def render_scale(name: str = FINAL) -> int:
    """How many times the canvas-pixel picture of a preset a render writes: look.json render_scales, final (2,
    the 4K deliverable) by default, preview 1 for tests."""
    scales = load_preset()["render_scales"]
    if name not in scales or name.startswith("$"):
        raise ValueError(f"unknown render size {name!r}: expected "
                         f"{', '.join(k for k in scales if not k.startswith('$'))}")
    return scales[name]


def render_size(key: str, name: str = FINAL) -> tuple[int, int]:
    """The pixel size of a preset's stills at a render size."""
    width, height = preset(key)["resolution"]
    scale = render_scale(name)
    return width * scale, height * scale


def picture_key(episode: dict) -> str:
    """The look preset of an episode: vertical_full for a full-screen Short, else its aspect."""
    return "vertical_full" if full_short(episode) else episode.get("aspect", "vertical")


def frame_window(key: str, picture: dict | None = None) -> tuple[int, int, int, int]:
    """The frame window of a preset in render pixels as (x, y, w, h), y down from the top: the view every camera
    frames. A preset without frame_window frames its whole picture; one with it reads that layout's
    frame_window from style.json (STYLE_PATH)."""
    picture = preset(key) if picture is None else picture
    if "frame_window" not in picture:
        return (0, 0, *picture["resolution"])
    style = load_style()
    try:
        box = style[picture["frame_window"]]["frame_window"]
    except KeyError:
        raise ValueError(f"{STYLE_PATH}: no {picture['frame_window']}.frame_window for look preset {key!r}") from None
    window = (box["x"], box["y"], box["w"], box["h"])
    width, height = picture["resolution"]
    if box["x"] < 0 or box["y"] < 0 or box["x"] + box["w"] > width or box["y"] + box["h"] > height:
        raise ValueError(f"{STYLE_PATH}: frame window {window} leaves the {width}x{height} picture")
    return window


def face_aim_y(key: str, picture: dict | None = None) -> float | None:
    """The canvas y (down from the top) a shot's head span is centred on in a preset that frames a window: its
    layout's face_aim_y in style.json (STYLE_PATH), moved inside face_zone when the span needs it. None for a
    preset without frame_window, whose shots keep the framing presets' aim."""
    picture = preset(key) if picture is None else picture
    if "frame_window" not in picture:
        return None
    style = load_style()
    aim = style.get(picture["frame_window"], {}).get("face_aim_y")
    if aim is None:
        raise ValueError(f"{STYLE_PATH}: no {picture['frame_window']}.face_aim_y for look preset {key!r}")
    return aim


def face_zone(key: str, picture: dict | None = None) -> tuple[float, float, float, float] | None:
    """The canvas box (x0, y0, x1, y1) every head stays in for a preset that frames a window: the face keep-in
    (style.json safe_zone.face_keep_in) below the bottom of its layout's title_box, the whole keep-in for a layout
    without one. None without frame_window."""
    picture = preset(key) if picture is None else picture
    if "frame_window" not in picture:
        return None
    style = load_style()
    keep, title = style["safe_zone"]["face_keep_in"], style[picture["frame_window"]].get("title_box")
    top = keep["y0"] if title is None else max(keep["y0"], title["y"] + title["h"])
    return keep["x0"], top, keep["x1"], keep["y1"]


def camera_sensor_shift(key: str, picture: dict | None = None) -> tuple[str, float, float, float]:
    """Sensor fit, sensor size in mm and (shift_x, shift_y) of a preset's cameras: the window keeps sensor_mm
    across its fitted side, the sensor grows to the whole picture and shifts so the lens axis meets the window
    centre."""
    picture = preset(key) if picture is None else picture
    width, height = picture["resolution"]
    x, y, w, h = frame_window(key, picture)
    fit, sensor = picture["sensor_fit"], float(picture["sensor_mm"])
    full = height if fit == "VERTICAL" else width
    sensor *= full / (h if fit == "VERTICAL" else w)
    return fit, sensor, (width / 2 - x - w / 2) / full, (y + h / 2 - height / 2) / full


def resolve_fps(preset: dict, fps: int | None = None) -> int:
    """Select the default rate or an explicit episode rate."""
    output = preset["output"]
    rate = output["fps"] if fps is None else fps
    if type(rate) is not int or rate not in FPS or rate not in output["fps_presets"]:
        raise ValueError(f"unsupported Roblox family frame rate: {rate!r}")
    return rate


def hex_rgb(value: str) -> tuple[float, float, float]:
    """Convert an sRGB hex colour to linear RGB for Blender light colours."""
    value = value.lstrip("#")
    if len(value) != 6:
        raise ValueError(f"not a #RRGGBB colour: {value!r}")
    channels = (int(value[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels)


def light_rig(lighting: dict, light: str = "day") -> dict:
    """Resolve key, fill, practical and world settings for a shot's day, night or dark light."""
    if light not in LIGHTS:
        raise ValueError(f"unknown Roblox family light: {light!r}")
    fill = lighting["fill"]
    rig = {
        "key": {"energy": lighting["key"]["strength"], "color": (1.0, 1.0, 1.0)},
        "fill": {"energy": fill["power_at_full_strength_watts"] * fill["strength_ratio"], "color": (1.0, 1.0, 1.0)},
        "world_strength": lighting["world_strength"],
        "lamps_on": False,
        "window": {"strength": 1.0, "tint": (1.0, 1.0, 1.0)},
        "saturation_ratio": 1.0,
        "emission_ratio": 1.0,
    }
    if light in ("night", "dark"):
        night = lighting[light]
        rig["key"] = {"energy": rig["key"]["energy"] * night["key_strength_ratio"], "color": hex_rgb(night["key_tint"])}
        rig["fill"] = {"energy": rig["fill"]["energy"] * night["fill_strength_ratio"],
                       "color": hex_rgb(night["fill_tint"])}
        rig["world_strength"] = night["world_strength"]
        rig["lamps_on"] = night["lamps_on"]
        rig["window"] = {"strength": night["window"]["strength"], "tint": hex_rgb(night["window"]["tint"])}
        rig["saturation_ratio"] = night["saturation_ratio"]
        rig["emission_ratio"] = night.get("emission_ratio", 1.0)
    tint = lighting.get(light, {}).get("face_fill_tint")
    rig["face_fill"] = {"color": hex_rgb(tint) if tint else rig["fill"]["color"]}
    return rig


def fill_power(lighting: dict, light: str = "day", *, hands: bool = False) -> float:
    """Watts of the camera fill: the face fill, dimmed by the night fill ratio at night and set by the
    dark face fill in the dark, where a pov_hands shot takes the hands fill of that light instead."""
    if light == "dark":
        return lighting["dark"]["hands_fill_watts" if hands else "face_fill_watts"]
    if light != "night":
        return lighting["face_fill"]["power_watts"]
    if hands:
        return lighting["night"]["hands_fill_watts"]
    return lighting["face_fill"]["power_watts"] * lighting["night"]["fill_strength_ratio"]


def _window(window: dict) -> None:
    """Tint and dim the house window views (materials named ``*window_exterior*``) for the shot's light."""
    import bpy

    for material in bpy.data.materials:
        if WINDOW_MATERIAL not in material.name or material.node_tree is None:
            continue
        nodes, links = material.node_tree.nodes, material.node_tree.links
        emission = next(node for node in nodes if node.type == "EMISSION")
        tint = nodes.get(WINDOW_TINT)
        if tint is None:
            tint = nodes.new("ShaderNodeVectorMath")
            tint.name, tint.operation = WINDOW_TINT, "MULTIPLY"
            color = emission.inputs["Color"]
            if color.is_linked:
                links.new(color.links[0].from_socket, tint.inputs[0])
            else:
                tint.inputs[0].default_value = tuple(color.default_value)[:3]
            links.new(tint.outputs["Vector"], color)
        tint.inputs[1].default_value = window["tint"]
        emission.inputs["Strength"].default_value = window["strength"]


def _emission(ratio: float) -> None:
    """Scale the set's self-lit paint (a Principled BSDF's emission: ceiling panels, wall glow) by the light's
    emission ratio, from the strength it was built with; window views and screens keep their own emission."""
    import bpy

    for material in bpy.data.materials:
        if material.node_tree is None or WINDOW_MATERIAL in material.name:
            continue
        for node in material.node_tree.nodes:
            if node.type != "BSDF_PRINCIPLED":
                continue
            strength = node.inputs["Emission Strength"]
            if strength.is_linked:
                continue
            key = f"{_EMISSION_TAG}.{node.name}"
            if key not in material:
                if not strength.default_value:
                    continue
                material[key] = strength.default_value
            strength.default_value = material[key] * ratio


DARK_FILL_REF_M = 1.9


def face_fill_share(camera: str, light: str, distance: float | None = None) -> float | None:
    """The share of fill_power a shot's face fill gets: plan.face_fill_scale for the camera, or, in the dark, for a
    camera without one (a wide and the like) standing ``distance`` metres from the nearest face, (distance /
    DARK_FILL_REF_M) squared, so the face gets as much light at any distance; such a fill lights only the cast
    (face_fill receivers), so the room stays dark. None means no face fill (and no distance: no cast)."""
    from cf.rbx.plan import face_fill_scale

    share = face_fill_scale(camera)
    if share is None and light == "dark" and distance is not None:
        return (distance / DARK_FILL_REF_M) ** 2
    return share


def cast_only_fill(camera: str, light: str) -> bool:
    """Whether a shot's face fill lights only the cast and face_fill_props: a camera without a face fill of its own
    (a dark wide), and every camera in the dark, so the room stays moonlit."""
    from cf.rbx.plan import face_fill_scale

    return face_fill_scale(camera) is None or light == "dark"


def face_fill_props(shot: dict) -> set[str]:
    """Ids of the props a cast-only face fill also lights: in a pov_hands shot all of its props, else the props a
    cast member holds (held_by) or wears (worn_by) at any frame."""
    props = shot.get("props", ())
    if shot["camera"] == "pov_hands":
        return {prop["id"] for prop in props}
    return {prop["id"] for prop in props
            if any("held_by" in state or "worn_by" in state for state in prop.get("states", [prop]))}


def face_fill(scene, camera, light: str = "day", preset: dict | None = None, *, hands: bool = False,
              receivers=None):
    """Add the look's face fill: a soft area light just above the camera, aimed along it.

    Close-ups read the face even when the room key comes from behind; its power is
    fill_power (hands for a pov_hands shot). Given receivers (objects), it lights only them (light linking).
    """
    import bpy
    from mathutils import Vector

    preset = load_preset() if preset is None else preset
    lighting = preset["lighting"]
    spec = lighting["face_fill"]
    data = bpy.data.lights.new("RBX Face Fill", "AREA")
    data.size = spec["size_m"]
    data.energy = fill_power(lighting, light, hands=hands)
    data.color = light_rig(lighting, light)["face_fill"]["color"]
    data.use_shadow = False
    fill = bpy.data.objects.new("RBX Face Fill", data)
    scene.collection.objects.link(fill)
    turn = camera.rotation_euler.to_quaternion()
    fill.location = camera.location + turn @ Vector((0.0, spec["lift_m"], 0.0))
    fill.rotation_euler = turn.to_euler()
    if receivers is not None:
        lit = bpy.data.collections.new("RBX Face Fill Receivers")
        for obj in receivers:
            lit.objects.link(obj)
        fill.light_linking.receiver_collection = lit
    return fill


def apply_look(scene, light: str, fps: int | None, aspect: str = "vertical", *,
               look: dict | None = None, origin=(0, 0, 0), practicals=(), preview: bool = False):
    """Apply a look preset to a Blender scene and return it.

    Custom look documents without aspect presets use the series picture preset.
    WebP quality 100 selects Blender's lossless encoder. Preview renders use a
    quarter of each picture dimension. Origin is the active room's floor centre
    in world metres. Call again after switching rooms to move the lights,
    and before each shot with its light: day, night or dark. At night the key and fill
    dim and turn a greyish blue, the picture loses saturation by the night
    saturation_ratio, the window views darken to the night tint, and the warm
    practical lamp plus the given practicals
    (the room's own lamp lights) render; by day they are hidden. In the dark every lamp stays hidden, the key
    and fill turn a weak moonlit blue and the set's self-lit paint dims by the dark emission_ratio.
    Existing scene effects are kept in the stack. A custom world shader controls
    its own brightness unless a Background feeds the active World Output directly.
    """
    look = load_preset() if look is None else look
    picture = look["presets"][aspect] if "presets" in look else preset(aspect)
    scene[WINDOW_PROP] = list(frame_window(aspect, picture))
    rate = resolve_fps(look, fps)
    render = scene.render
    render.engine = "BLENDER_EEVEE"
    render.resolution_x, render.resolution_y = picture["resolution"]
    render.resolution_percentage = 25 if preview else 100
    render.pixel_aspect_x = render.pixel_aspect_y = 1
    render.use_border = False
    render.fps, render.fps_base = rate, 1.0
    render.use_motion_blur = look["motion_blur"]
    render.use_compositing = True
    render.use_sequencer = False
    render.film_transparent = False
    render.image_settings.file_format = picture["file_format"]
    if picture["file_format"] == "WEBP":
        render.image_settings.quality = 100
    render.image_settings.color_mode = "RGB"
    render.image_settings.color_depth = "8"
    render.image_settings.color_management = "FOLLOW_SCENE"
    scene.eevee.taa_render_samples = look["samples"]
    scene.eevee.use_shadows = True

    if scene.camera:
        fit, sensor, shift_x, shift_y = camera_sensor_shift(aspect, picture)
        scene.camera.data.sensor_fit = fit
        scene.camera.data.sensor_height = sensor
        scene.camera.data.shift_x, scene.camera.data.shift_y = shift_x, shift_y

    for setting, value in look["color_management"].items():
        setattr(scene.view_settings, setting, value)
    for obj in scene.objects:
        if obj.type == "CAMERA":
            obj.data.dof.use_dof = look["depth_of_field"]

    rig = light_rig(look["lighting"], light)
    _lighting(scene, look["lighting"], origin, rig, practicals)
    _window(rig["window"])
    _emission(rig["emission_ratio"])
    _compositor(scene, look["saturation"] * rig["saturation_ratio"], look["bloom"])
    return scene


def _lighting(scene, lighting: dict, origin, rig: dict, practicals) -> None:
    import bpy
    from mathutils import Vector

    lights = {obj.get(_LIGHT_TAG): obj for obj in scene.collection.objects if obj.type == "LIGHT"}
    kinds = {"key": lighting["key"]["kind"], "fill": lighting["fill"]["kind"], "practical": "point"}
    for role, kind in kinds.items():
        light = lights.get(role)
        if light is None:
            name = f"RBX {role.title()}"
            data = bpy.data.lights.new(name, kind.upper())
            light = bpy.data.objects.new(name, data)
            scene.collection.objects.link(light)
            light[_LIGHT_TAG] = role
        lights[role] = light

    key = lights["key"]
    key.location = origin
    key.rotation_euler = tuple(map(radians, lighting["key"]["angle_deg"]))
    key.data.energy = rig["key"]["energy"]
    key.data.color = rig["key"]["color"]
    key.data.use_shadow = False

    fill = lights["fill"]
    spec = lighting["fill"]
    fill.location = Vector(origin) + Vector(spec["position"])
    fill.rotation_euler = (0, 0, 0)
    fill.data.energy = rig["fill"]["energy"]
    fill.data.color = rig["fill"]["color"]
    fill.data.size = spec["size_m"]
    fill.data.use_shadow = True
    fill.data.use_shadow_jitter = lighting["shadows"] == "soft"

    lamp = lights["practical"]
    spec = lighting["night"]["practical"]
    lamp.location = Vector(origin) + Vector(spec["position"])
    lamp.data.energy = spec["power_watts"]
    lamp.data.color = hex_rgb(spec["color"])
    lamp.data.shadow_soft_size = spec["radius_m"]
    for obj in (lamp, *practicals):
        obj.hide_render = not rig["lamps_on"]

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
            background.inputs["Strength"].default_value = rig["world_strength"]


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
