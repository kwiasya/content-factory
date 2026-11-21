"""Switch the picture on a UV-mapped screen mesh at episode frames."""

from math import isfinite

from .clock import bf
from .props import fcurves


def _screen_material(obj):
    """Bind cues to the object so multiple screens can share a mesh."""
    import bpy

    old = obj.active_material
    if old and old.get("cf_screen") and old.users == 1:
        return old
    mat = old.copy() if old else bpy.data.materials.new(obj.name + " screen")
    mat["cf_screen"] = True
    mat.use_nodes = True
    animation = mat.node_tree.animation_data
    if animation and animation.action and animation.action.users > 1:
        animation.action = animation.action.copy()
    if not obj.material_slots:
        if obj.data.users > 1:
            obj.data = obj.data.copy()
        obj.data.materials.append(None)
    slot = obj.material_slots[obj.active_material_index]
    slot.link, slot.material = 'OBJECT', mat
    return mat


def set_image(obj, uv_bounds, image_path, frame):
    """Show a still from zero-based frame onward in (u_min, v_min, u_max, v_max).

    The dedicated mesh's active material supplies the default until the first
    cue and remains visible outside the screen rectangle. Cues may revisit an
    image. The scene and the material's other users keep their own pictures.
    """
    import bpy

    u0, v0, u1, v1 = uv_bounds
    if not all(map(isfinite, uv_bounds)) or u1 <= u0 or v1 <= v0:
        raise ValueError("expected non-empty screen UV bounds")
    if obj.type != 'MESH' or not obj.data.uv_layers:
        raise ValueError(f"{obj.name}: screen requires a UV-mapped mesh")
    image = bpy.data.images.load(str(image_path), check_existing=True)
    mat = _screen_material(obj)

    tree = mat.node_tree
    nodes, link = tree.nodes, tree.links.new
    selector = nodes.get("CF Screen Cue")
    if selector is None:
        selector = nodes.new("ShaderNodeValue")
        selector.name = "CF Screen Cue"
        value = selector.outputs[0]
        value.default_value = 0
        value.keyframe_insert("default_value", frame=bf(-1))
    value = selector.outputs[0]
    cue = next((n["cf_cue"] for n in nodes if n.get("cf_cue") and n.image == image
                and tuple(n["cf_uv_bounds"]) == tuple(uv_bounds)), None)
    if cue is None:
        cue = 1 + max((n.get("cf_cue", 0) for n in nodes), default=0)
        uv = nodes.new("ShaderNodeTexCoord")
        mapping = nodes.new("ShaderNodeVectorMath")
        mapping.operation = 'MULTIPLY_ADD'
        mapping.inputs[1].default_value = (1 / (u1 - u0), 1 / (v1 - v0), 1)
        mapping.inputs[2].default_value = (-u0 / (u1 - u0), -v0 / (v1 - v0), 0)
        link(uv.outputs['UV'], mapping.inputs[0])
        tex = nodes.new("ShaderNodeTexImage")
        tex.image, tex.extension = image, 'CLIP'
        tex["cf_cue"], tex["cf_uv_bounds"] = cue, tuple(uv_bounds)
        link(mapping.outputs[0], tex.inputs['Vector'])

        equals = nodes.new("ShaderNodeMath")
        equals.operation = 'COMPARE'
        link(value, equals.inputs[0])
        equals.inputs[1].default_value = cue
        mask = nodes.new("ShaderNodeMath")
        mask.operation = 'MULTIPLY'
        link(equals.outputs[0], mask.inputs[0])
        link(tex.outputs['Alpha'], mask.inputs[1])
        emission = nodes.new("ShaderNodeEmission")
        link(tex.outputs['Color'], emission.inputs['Color'])
        mix = nodes.new("ShaderNodeMixShader")
        surface = tree.get_output_node('ALL').inputs['Surface']
        if surface.is_linked:
            link(surface.links[0].from_socket, mix.inputs[1])
        link(mask.outputs[0], mix.inputs[0])
        link(emission.outputs[0], mix.inputs[2])
        link(mix.outputs[0], surface)

    value.default_value = cue
    value.keyframe_insert("default_value", frame=bf(frame))
    for curve in fcurves(tree):
        if curve.data_path == value.path_from_id("default_value"):
            for point in curve.keyframe_points:
                point.interpolation = 'CONSTANT'
    return mat
