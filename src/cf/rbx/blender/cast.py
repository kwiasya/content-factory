"""Build Blender characters with editable Mixamo rigs and per-character face nodes.

``build_character(role)`` adds a collection named after the role to the current scene and
returns its collection, placement root, armature, head and mesh names. Move and turn the
root for blocking: the rest pose faces +Y, so the episode's ``facing`` in degrees is the
root's Z rotation (counter-clockwise from above, 0 = +Y); Z=0 is the floor. The role's
``ROLE_SCALE`` sits on the root. ``outfit`` picks a costume from the manifest's
``skin.outfits`` (``default`` when omitted); ``set_outfit`` swaps it on a built or
appended character. ``look_at`` turns the Head bone toward another character. Actions bind to the plain ``mixamorig:*`` names from ``episode.BONES``;
the imported bone orientations are kept. The torso follows the spine chain only, so it
stays a rigid Roblox block when the arms or the head move.

``set_face(character, png_path)`` puts a 512×512 PNG on the head material's ``FaceDecal``
image node; None restores the blank face. A manifest's ``face_set.under`` (Dad's groom) sits between the skin
and that node, so every face decal draws over it. ``cast.blend`` holds one collection per role:
append it (not link) when a shot changes faces or poses.

Face rect: ``FaceDecalUV`` maps the 512×512 PNG onto an upright square in front of the
head. In the root's space at scale 1 (a scaled role multiplies by its scale), U=0 is at
x=+0.198 (the viewer's left), U=1 at x=-0.194, V=0 at z=1.260 and V=1 at z=1.652; the
head front itself fills PNG pixels x 10–502, y 0–479 (y down), so keep face art inside
that box with a transparent border. Only head polygons whose rest normal points forward
(+Y > .35) show the decal; the rest of the head is plain skin.
"""
from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import bpy
from mathutils import Euler, Matrix, Quaternion, Vector

from cf.rbx.cast import (
    BODY_HEIGHT_M,
    CLOTHING_SIZE,
    CLOTHING_UV,
    FACE_CENTER_Z,
    FACE_SIZE,
    FACE_SPAN,
    FACE_UV,
    HEAD_BONE,
    LEFT,
    RIGHT,
    TORSO,
    CastError,
    _face_frame,
    asset_path,
    clip_groom,
    default_cast_root,
    lift_fringe,
    load_character,
    outfit_textures,
    worn,
)
from cf.rbx.episode import BODY_ROLES, BONES, GLB_ROOT_JOINTS, ROLE_SCALE

FACE_NODE = "FaceDecal"
UNDER_NODE = "Groom"
GROOM_SOURCE = "groom_source"
BLANK_NODE = "BlankFace"
OUTFITS_PROP = "cf_outfits"
PARTS = {
    "Object_46": "hair", "Object_49": "torso", "Object_52": "right_leg",
    "Object_55": "right_arm", "Object_58": "left_leg", "Object_61": "left_arm",
    "Object_64": "head",
}

STRIPS = {
    "torso": ((.023625, .116995), (("R", 0, 1), ("F", 1, 3), ("L", 3, 4), ("B", 4, 6)), 484),
    "right_arm": ((.170175, .263620), (("L", 0, 1), ("B", 1, 2), ("R", 2, 3), ("F", 3, 4)), 142),
    "left_arm": ((.316420, .409800), (("F", 1, 2), ("L", 2, 3), ("B", 3, 4), ("R", 4, 5)), 142),
    "right_leg": ((.463150, .557196), (("B", 1, 2), ("R", 2, 3), ("F", 3, 4), ("L", 4, 5)), 200),
    "left_leg": ((.609500, .703541), (("R", 0, 1), ("F", 1, 2), ("L", 2, 3), ("B", 3, 4)), 200),
}
CAPS = {
    "torso": {"U": (.146, .241, .640, .766), "D": (.245, .340, .640, .766)},
    "right_arm": {"U": (.661, .710, .640, .766), "D": (.556, .604, .640, .766)},
    "left_arm": {"U": (.146, .194, .784, .910), "D": (.608, .657, .640, .766)},
    "right_leg": {"U": (.345, .393, .640, .766), "D": (.451, .499, .640, .766)},
    "left_leg": {"U": (.397, .446, .640, .766), "D": (.503, .551, .640, .766)},
}
TORSO_BONES = ("mixamorig:Hips", "mixamorig:Spine", "mixamorig:Spine1", "mixamorig:Spine2")
SPINE_TOP = "mixamorig:Spine2"
CAP_COUNTS = {"torso": (20, 22), "arm": (34, 12), "leg": (82, 52)}


@dataclass(frozen=True)
class Character:
    role: str
    collection: str
    root: str
    armature: str
    head: str
    meshes: tuple[str, ...]


def _clamp(value):
    return min(1.0, max(0.0, value))


def _in_box(uv, box):
    u, v = uv
    left, right, bottom, top = box
    return left <= u <= right and bottom <= v <= top


def _panel_uv(box, across, down):
    x, y, width, height = box
    atlas_width, atlas_height = CLOTHING_SIZE
    return (
        (x + .5 + (width - 1) * _clamp(across)) / atlas_width,
        1 - (y + .5 + (height - 1) * _clamp(down)) / atlas_height,
    )


def _bounds(coords):
    return tuple(Vector([fn(v[axis] for v in coords) for axis in range(3)]) for fn in (min, max))


def _remap_clothing(obj, part, skin_slot):
    mesh = obj.data
    category = part.rsplit("_", 1)[-1]
    panels = TORSO if part == "torso" else RIGHT if part.startswith("right") else LEFT
    native = mesh.uv_layers["UVMap"].data
    corners = [[native[i].uv.copy() for i in poly.loop_indices] for poly in mesh.polygons]
    centers = [sum(uvs, Vector((0, 0))) / len(uvs) for uvs in corners]
    clothing = mesh.uv_layers.new(name=CLOTHING_UV, do_init=False)
    cap_bounds = {
        face: _bounds([mesh.vertices[i].co for poly, uv in zip(mesh.polygons, centers)
                       if _in_box(uv, box) for i in poly.vertices])
        for face, box in CAPS[part].items()
    }

    counts = Counter()
    (u_min, u_max), sides, expected = STRIPS[part]
    strip_box = (u_min - .001, u_max + .001, (sides[0][1] - .008) / 8, (sides[-1][2] + .008) / 8)
    for poly, uvs, mid in zip(mesh.polygons, corners, centers):
        if _in_box(mid, strip_box):
            face, first, last = next((s for s in sides if 8 * mid.y < s[2]), sides[-1])
            for loop, (u, v) in zip(poly.loop_indices, uvs):
                clothing.data[loop].uv = _panel_uv(panels[face], (8 * v - first) / (last - first),
                                                  (u_max - u) / (u_max - u_min))
        else:
            face = next((face for face, box in CAPS[part].items() if _in_box(mid, box)), None)
            if face is None:
                poly.material_index = skin_slot
                continue
            lo, hi = cap_bounds[face]
            for loop, index in zip(poly.loop_indices, poly.vertices):
                x, y, _ = mesh.vertices[index].co
                depth = (y - lo.y) / (hi.y - lo.y)
                clothing.data[loop].uv = _panel_uv(panels[face], (hi.x - x) / (hi.x - lo.x),
                                                  depth if face == "U" else 1 - depth)
        counts[face] += 1

    if sum(counts[side] for side in "FRBL") != expected or (counts["U"], counts["D"]) != CAP_COUNTS[category]:
        raise CastError(f"{part}: unexpected Bacon clothing islands {dict(counts)}")


def _face_projection(mesh, skin_slot):
    uv = mesh.uv_layers.new(name=FACE_UV, do_init=False)
    lo, hi = _bounds([v.co for v in mesh.vertices])
    center_x = (lo.x + hi.x) / 2
    center_z = lo.z + FACE_CENTER_Z * (hi.z - lo.z)
    span = FACE_SPAN * (hi.x - lo.x)
    for poly in mesh.polygons:
        if poly.normal.y <= .35:
            poly.material_index = skin_slot
            continue
        for loop, index in zip(poly.loop_indices, poly.vertices):
            vertex = mesh.vertices[index].co
            uv.data[loop].uv = (_clamp(.5 - (vertex.x - center_x) / span),
                                _clamp(.5 + (vertex.z - center_z) / span))


def _rgba(color):
    srgb = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return tuple(v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in srgb) + (1,)


def _material(name, color, roughness=.82):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    shader = material.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = _rgba(color)
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Specular IOR Level"].default_value = .2
    return material, shader


def _load_image(path, size):
    image = bpy.data.images.load(str(Path(path).expanduser().resolve()), check_existing=True)
    if tuple(image.size) != size:
        raise CastError(f"{path}: expected image dimensions {size}, got {tuple(image.size)}")
    if not image.packed_file:
        image.pack()
    return image


def _image_texture(tree, image, uv_map, name):
    uv = tree.nodes.new("ShaderNodeUVMap")
    uv.uv_map = uv_map
    texture = tree.nodes.new("ShaderNodeTexImage")
    texture.name = texture.label = name
    texture.image = image
    texture.extension = "EXTEND"
    tree.links.new(uv.outputs["UV"], texture.inputs["Vector"])
    return texture


def _over(tree, texture, under):
    mix = tree.nodes.new("ShaderNodeMixRGB")
    tree.links.new(texture.outputs["Alpha"], mix.inputs[0])
    if isinstance(under, bpy.types.NodeSocket):
        tree.links.new(under, mix.inputs[1])
    else:
        mix.inputs[1].default_value = under
    tree.links.new(texture.outputs["Color"], mix.inputs[2])
    return mix.outputs[0]


def _garment(role, part, skin, images):
    material, shader = _material(f"{role}.{part}", skin)
    tree = material.node_tree
    base = _rgba(skin)
    for kind in {"torso": ("pants", "shirt"), "arm": ("shirt",), "leg": ("pants",)}[part]:
        texture = _image_texture(tree, images[kind], CLOTHING_UV, kind.title())
        base = _over(tree, texture, base)
    tree.links.new(base, shader.inputs["Base Color"])
    return material


def _head(role, skin, blank, under=None):
    material, shader = _material(f"{role}.face", skin)
    tree = material.node_tree
    texture = _image_texture(tree, blank, FACE_UV, FACE_NODE)
    fallback = tree.nodes.new("ShaderNodeTexImage")
    fallback.name = fallback.label = BLANK_NODE
    fallback.image = blank
    base = _rgba(skin)
    if under is not None:
        base = _over(tree, _image_texture(tree, under, FACE_UV, UNDER_NODE), base)
    tree.links.new(_over(tree, texture, base), shader.inputs["Base Color"])
    return material


def _bacon_hair(role, obj, palette):
    source_image = next(node.image for node in obj.data.materials[0].node_tree.nodes
                        if node.type == "TEX_IMAGE")
    material, shader = _material(f"{role}.hair", palette[1], .66)
    tree = material.node_tree
    source = _image_texture(tree, source_image, "UVMap", "Bacon atlas")
    luminance = tree.nodes.new("ShaderNodeRGBToBW")
    ramp = tree.nodes.new("ShaderNodeValToRGB")
    stops = ramp.color_ramp.elements
    stops[0].position, stops[0].color = .008, _rgba(palette[0])
    stops[1].position, stops[1].color = .49, _rgba(palette[2])
    stops.new(.13).color = _rgba(palette[1])
    tree.links.new(source.outputs["Color"], luminance.inputs["Color"])
    tree.links.new(luminance.outputs[0], ramp.inputs[0])
    tree.links.new(ramp.outputs[0], shader.inputs["Base Color"])
    return material


def _import_glb(path):
    existing = set(bpy.data.objects)
    try:
        result = bpy.ops.import_scene.gltf(filepath=str(path))
        if "FINISHED" not in result:
            raise CastError(f"could not import {path}")
    except Exception:
        _remove_objects(set(bpy.data.objects) - existing)
        raise
    return set(bpy.data.objects) - existing


def _remove_objects(objects):
    for obj in objects:
        bpy.data.objects.remove(obj, do_unlink=True)


def _move_to_collection(obj, collection):
    collection.objects.link(obj)
    for old in tuple(obj.users_collection):
        if old != collection:
            old.objects.unlink(obj)


def _bone_attachment(spec, directory, armature, collection):
    imported = _import_glb(asset_path(directory, spec["mesh_path"]))
    meshes = [obj for obj in imported if obj.type == "MESH"]
    if not meshes:
        _remove_objects(imported)
        raise CastError(f"{spec['id']}: GLB has no mesh")
    bpy.context.view_layer.update()
    bone = armature.data.bones[spec["bone"]]
    offset = Matrix.Translation(spec["translation"])
    rotation = Euler(tuple(math.radians(x) for x in spec["rotation_degrees_xyz"]), "XYZ").to_matrix().to_4x4()
    adjustment = offset @ rotation @ Matrix.Scale(spec["scale"], 4)
    for obj in meshes:
        local = obj.matrix_world.copy()
        obj.name = f"{collection.name}.{spec['id']}"
        obj.parent = armature
        obj.parent_type = "BONE"
        obj.parent_bone = bone.name
        obj.matrix_parent_inverse = Matrix.Translation((0, -bone.length, 0))
        obj.matrix_basis = adjustment @ local
        _move_to_collection(obj, collection)
    _remove_objects(imported - set(meshes))
    return meshes


def _normalized_rig(imported, doc, root, collection):
    rig, = (obj for obj in imported if obj.type == "ARMATURE")
    parts = {PARTS[obj.name.split(".")[0]]: obj for obj in imported
             if obj.type == "MESH" and obj.name.split(".")[0] in PARTS}
    if set(parts) != set(PARTS.values()) or set(rig.data.bones.keys()) != set(BONES.values()) | set(GLB_ROOT_JOINTS):
        raise CastError("expected the calibrated seven-part, 35-joint Bacon rig")
    rig.animation_data_clear()
    for bone in rig.pose.bones:
        bone.matrix_basis = Matrix.Identity(4)
    rig.data.pose_position = "POSE"
    bpy.context.view_layer.update()

    lo, hi = _bounds([obj.matrix_world @ v.co for obj in parts.values() for v in obj.data.vertices])
    hips = rig.matrix_world @ rig.data.bones[BONES["mixamorig:Hips"]].head_local
    floor_origin = Vector((hips.x, hips.y, lo.z))
    scale = doc["base_body"]["normal_height"] / (hi.z - lo.z)
    normalize = Matrix.Scale(scale, 4) @ Matrix.Translation(-floor_origin)

    transforms = {obj: normalize @ obj.matrix_world for obj in parts.values()}
    rig.data.transform(normalize @ rig.matrix_world)
    rig.parent = root
    rig.matrix_parent_inverse = Matrix.Identity(4)
    rig.matrix_basis = Matrix.Identity(4)
    rig.name = f"{collection.name}.rig"
    rig.data.name = rig.name
    rig.show_in_front = True
    _move_to_collection(rig, collection)
    for target, source in BONES.items():
        rig.data.bones[source].name = target

    for part, obj in parts.items():
        obj.data.transform(transforms[obj])
        obj.parent = rig
        obj.matrix_parent_inverse = Matrix.Identity(4)
        obj.matrix_basis = Matrix.Identity(4)
        obj.name = f"{collection.name}.{part}"
        obj.data.name = obj.name
        _move_to_collection(obj, collection)
        if any(group.name not in rig.data.bones for group in obj.vertex_groups):
            raise CastError(f"{obj.name}: unresolved deform bone")
    _rigid_torso(parts["torso"])
    rig.data.update_tag()
    return rig, parts


def _rigid_torso(obj):
    spine = {group.index for group in obj.vertex_groups if group.name in TORSO_BONES}
    fallback = obj.vertex_groups[SPINE_TOP].index
    for vertex in obj.data.vertices:
        kept = [(g.group, g.weight) for g in vertex.groups if g.group in spine and g.weight > 0]
        total = sum(weight for _, weight in kept)
        for group in [g.group for g in vertex.groups]:
            obj.vertex_groups[group].remove([vertex.index])
        for group, weight in kept or [(fallback, 1.)]:
            obj.vertex_groups[group].add([vertex.index], weight / total if kept else 1., "REPLACE")


def build_character(role: str, *, outfit: str | None = None, cast_root: Path | str | None = None) -> Character:
    """Build one role in the active scene, in ``outfit`` (None: the default). Each call creates a fresh character."""
    directory = Path(cast_root).expanduser() if cast_root is not None else default_cast_root()
    doc = load_character(role, cast_root=directory)
    scene = bpy.context.scene
    collection = bpy.data.collections.new(role)
    scene.collection.children.link(collection)
    root = bpy.data.objects.new(f"{collection.name}.root", None)
    root.empty_display_type = "PLAIN_AXES"
    root.empty_display_size = .2
    collection.objects.link(root)

    imported = set()
    try:
        imported = _import_glb(asset_path(directory, doc["base_body"]["path"]))
        rig, parts = _normalized_rig(imported, doc, root, collection)
        skin = doc["colors"]["skin"]
        exposed, _ = _material(f"{collection.name}.skin", skin)
        images = {kind: _load_image(asset_path(directory, path), CLOTHING_SIZE)
                  for kind, path in outfit_textures(doc, outfit).items()}
        garments = {part: _garment(collection.name, part, skin, images) for part in ("torso", "arm", "leg")}

        head = parts["head"]
        blank = _load_image(asset_path(directory, doc["face_set"]["fallback"]), FACE_SIZE)
        under = doc["face_set"].get("under")
        under = _load_image(asset_path(directory, under), FACE_SIZE) if under else None
        head.data.materials[0] = _head(collection.name, skin, blank, under)
        head.data.materials.append(exposed)
        _face_projection(head.data, skin_slot=1)
        for part, obj in parts.items():
            if part in ("head", "hair"):
                continue
            obj.data.materials[0] = garments[part.rsplit("_", 1)[-1]]
            obj.data.materials.append(exposed)
            _remap_clothing(obj, part, skin_slot=1)

        hair = doc["hair"]
        attachments = list(doc["accessories"])
        if hair and hair["mount"] == "skinned_base":
            obj = parts["hair"]
            obj.data.materials[0] = _bacon_hair(collection.name, obj, doc["colors"]["hair_ramp"])
            lo, hi = _bounds([v.co for v in head.data.vertices])
            lifted = lift_fringe([tuple(v.co) for v in obj.data.vertices], tuple(lo), tuple(hi))
            for vertex, co in zip(obj.data.vertices, lifted):
                vertex.co = co
        else:
            parts.pop("hair")
            if hair:
                attachments.append(hair)
        discarded = imported - {rig, *parts.values()}
        _remove_objects(discarded)
        imported -= discarded

        meshes = list(parts.values())
        for spec in attachments:
            attached = _bone_attachment(spec, directory, rig, collection)
            for obj in attached:
                if "outfits" in spec:
                    obj[OUTFITS_PROP] = list(spec["outfits"])
                obj.hide_render = obj.hide_viewport = not worn(spec, outfit)
            meshes.extend(attached)
        root.scale = (ROLE_SCALE[role],) * 3
        bpy.context.view_layer.update()
    except Exception:
        _remove_objects(imported | set(collection.objects))
        bpy.data.collections.remove(collection)
        raise
    return Character(role, collection.name, root.name, rig.name, head.name, tuple(obj.name for obj in meshes))


def set_outfit(character: Character, outfit: str | None = None, *, cast_root: Path | str | None = None) -> None:
    """Swap the shirt and pants images of a built or appended character to the manifest's ``outfit``, and show
    only the accessories worn in it."""
    directory = Path(cast_root) if cast_root is not None else default_cast_root()
    textures = outfit_textures(load_character(character.role, cast_root=directory), outfit)
    images = {kind.title(): _load_image(asset_path(directory, path), CLOTHING_SIZE) for kind, path in textures.items()}
    for name in character.meshes:
        for material in bpy.data.objects[name].data.materials:
            for node in material.node_tree.nodes if material and material.node_tree else ():
                if node.type == "TEX_IMAGE" and node.name in images:
                    node.image = images[node.name]
        obj = bpy.data.objects[name]
        if OUTFITS_PROP in obj:
            obj.hide_render = obj.hide_viewport = not worn({"outfits": list(obj[OUTFITS_PROP])}, outfit)


HEAD_TURN_LIMIT = math.radians(70)


def _on_head_bone(obj) -> bool:
    if obj.parent_type == "BONE" and obj.parent_bone == HEAD_BONE:
        return True
    names = {group.index: group.name for group in obj.vertex_groups}
    weighted = [max(v.groups, key=lambda g: g.weight) for v in obj.data.vertices if v.groups]
    return bool(weighted) and len(weighted) == len(obj.data.vertices) and all(
        names.get(g.group) == HEAD_BONE for g in weighted)


def head_parts(character: Character) -> tuple[str, ...]:
    """The character's head mesh and every mesh that moves with the head: parented to the Head bone (hair,
    hats, buns, glasses) or skinned with each vertex mostly on it (the base hair), in mesh order, leaving out
    accessories its outfit does not wear. The head box covers them all."""
    return tuple(name for name in character.meshes
                 if name == character.head or (not bpy.data.objects[name].hide_render
                                               and _on_head_bone(bpy.data.objects[name])))


def head_center(character: Character) -> Vector:
    """World position of the middle of the character's head in its current pose."""
    rig = bpy.data.objects[character.armature]
    bone = rig.pose.bones[HEAD_BONE]
    lo, hi = _bounds([v.co for v in bpy.data.objects[character.head].data.vertices])
    return rig.matrix_world @ bone.matrix @ bone.bone.matrix_local.inverted() @ ((lo + hi) / 2)


def look_at(character: Character, target: Character | Vector) -> None:
    """Turn the Head bone from the current pose so the face points at ``target``.

    ``target`` is another character (its head) or a world point. The turn is at most
    ``HEAD_TURN_LIMIT`` from where the face pointed. Call it after the frame's clip is
    evaluated, and keyframe the Head bone yourself to keep the turn.
    """
    point = head_center(target) if isinstance(target, Character) else Vector(target)
    bpy.context.view_layer.update()
    rig = bpy.data.objects[character.armature]
    bone = rig.pose.bones[HEAD_BONE]
    to_armature = rig.matrix_world.inverted()
    forward = (bone.matrix.to_3x3() @ bone.bone.matrix_local.to_3x3().inverted() @ Vector((0, 1, 0))).normalized()
    wanted = to_armature @ point - to_armature @ head_center(character)
    turn = forward.rotation_difference(wanted)
    if turn.angle > HEAD_TURN_LIMIT:
        turn = Quaternion().slerp(turn, HEAD_TURN_LIMIT / turn.angle)
    pivot = Matrix.Translation(bone.head)
    bone.matrix = pivot @ turn.to_matrix().to_4x4() @ pivot.inverted() @ bone.matrix
    bpy.context.view_layer.update()


def set_face(character: Character, png_path: Path | str | None, pair: Path | str | None = None) -> None:
    """Assign a 512×512 face image, and on a head with a groom layer, that groom cleared around the ink of the
    face and of its blink ``pair`` (``clip_groom``, one cached copy per groom and faces), so a blink leaves the
    groom as it was. Call on the desired frame before rendering."""
    symbols = bpy.data.objects[character.head].data.materials[0].node_tree.nodes
    face = _load_image(png_path, FACE_SIZE) if png_path is not None else symbols[BLANK_NODE].image
    symbols[FACE_NODE].image = face
    if UNDER_NODE in symbols:
        faces = sorted([face] + ([_load_image(pair, FACE_SIZE)] if pair is not None else []), key=lambda i: i.name)
        symbols[UNDER_NODE].image = _groom_around(symbols[UNDER_NODE].image, faces)


def _pixels(image):
    import numpy as np

    pixels = np.empty(len(image.pixels), dtype=np.float32)
    image.pixels.foreach_get(pixels)
    return pixels.reshape(image.size[1], image.size[0], 4)


def _groom_around(groom, faces):
    source = bpy.data.images[groom[GROOM_SOURCE]] if GROOM_SOURCE in groom else groom
    name = "|".join([source.name] + [face.name for face in faces])
    clipped = bpy.data.images.get(name)
    if clipped is None:
        pixels = clip_groom(_pixels(source), *[_pixels(face) for face in faces])
        clipped = bpy.data.images.new(name, source.size[0], source.size[1], alpha=True)
        clipped.colorspace_settings.name = source.colorspace_settings.name
        clipped.alpha_mode = source.alpha_mode
        clipped.pixels.foreach_set(pixels.ravel())
        clipped.pack()
        clipped[GROOM_SOURCE] = source.name
    return clipped


HAIRSTYLES = {
    "mom_red_bun": {
        "hem": (-.60, .50), "radius": (.49, .55, .55, .49, .32, .08), "top": (.085, .13, .14),
        "streaks": (1, 0, 0, 0, 1, 2, 1, 0), "bun": True,
        "colors": ("#9c3424", "#a83b29", "#b6482e", "#58253c"),
    },
    "dad_short_crop": {
        "hem": (-.40, .30), "radius": (.52, .545, .54, .47, .30, .06), "top": (.06, .09, .10),
        "streaks": (0, 1, 0, 2, 0, 1), "bun": False,
        "colors": ("#3a2a1f", "#4a3627", "#2a1e16", "#2a1e16"),
    },
}
RECOLOURS = {
    "granny_grey_bun": ("mom_red_bun", ("#a9a9ad", "#bfbfc3", "#d2d2d6", "#7b5f96")),
    "brown_bun": ("mom_red_bun", ("#4a2f1f", "#5a3a27", "#3e271a", "#c23b3b")),
    "crop_black": ("dad_short_crop", ("#1e1c1b", "#2c2927", "#151413", "#151413")),
    "crop_blond": ("dad_short_crop", ("#c79c45", "#d8b25a", "#ae8636", "#ae8636")),
    "crop_ginger": ("dad_short_crop", ("#a5532b", "#b8653a", "#8a4422", "#8a4422")),
    "crop_chestnut": ("dad_short_crop", ("#6e4a2e", "#7d5636", "#5b3c24", "#5b3c24")),
    "crop_grey": ("dad_short_crop", ("#8e8e92", "#a2a2a6", "#78787c", "#78787c")),
    "blond_bun": ("mom_red_bun", ("#c99a42", "#dcb258", "#b2843a", "#d8466e")),
}
HAIRSTYLES.update({name: dict(HAIRSTYLES[shape], colors=colors) for name, (shape, colors) in RECOLOURS.items()})


def write_hair(style: str, path: Path | str, *, cast_root: Path | str | None = None) -> None:
    """Generate one original rigid hairstyle from ``HAIRSTYLES`` as a GLB in head-bone space.

    Use Blender in Object Mode. The recipe fits the calibrated Bacon head. The output is the
    rigid ``hair`` attachment a manifest references with ``mount: bone`` on ``mixamorig:Head``.
    """
    _author(style, path, lambda parts, rig: _hair_mesh(style, parts["head"].data,
                                                        rig.data.bones[HEAD_BONE].matrix_local.inverted()),
            cast_root=cast_root)


def write_accessory(name: str, path: Path | str, *, cast_root: Path | str | None = None) -> None:
    """Generate one original rigid accessory from ``ACCESSORIES`` (hats, glasses, the mail bag) as a GLB in the
    space of its bone, ``ACCESSORIES[name][0]``: a manifest attaches it with ``mount: bone`` on that bone and a
    zero offset. Glasses frame the shared face decals' eyes. Use Blender in Object Mode."""
    bone, build = ACCESSORIES[name]
    _author(name, path, lambda parts, rig: build(_Fit(parts)).mesh(
        name, rig.data.bones[bone].matrix_local.inverted()), cast_root=cast_root)


def _author(name, path, make, *, cast_root=None):
    from cf.rbx.cast import BASE_MESH

    directory = Path(cast_root) if cast_root is not None else default_cast_root()
    scene = bpy.context.scene
    collection = bpy.data.collections.new("Hair authoring")
    scene.collection.children.link(collection)
    root = bpy.data.objects.new("Hair gauge", None)
    collection.objects.link(root)
    imported = set()
    selection = tuple(bpy.context.selected_objects)
    active = bpy.context.view_layer.objects.active
    try:
        imported = _import_glb(asset_path(directory, BASE_MESH))
        rig, parts = _normalized_rig(imported, {"base_body": {"normal_height": BODY_HEIGHT_M}}, root, collection)
        hair = bpy.data.objects.new(name, make(parts, rig))
        collection.objects.link(hair)
        bpy.ops.object.select_all(action="DESELECT")
        hair.select_set(True)
        bpy.context.view_layer.objects.active = hair
        if "FINISHED" not in bpy.ops.export_scene.gltf(filepath=str(path), use_selection=True,
                                                       export_format="GLB", export_animations=False):
            raise CastError(f"could not write {path}")
    finally:
        _remove_objects(imported | set(collection.objects))
        bpy.data.collections.remove(collection)
        for obj in selection:
            obj.select_set(True)
        bpy.context.view_layer.objects.active = active


def _hair_mesh(style, head_mesh, to_bone):
    recipe = HAIRSTYLES[style]
    lo, hi = _bounds([v.co for v in head_mesh.vertices])
    width = hi.x - lo.x
    center = (lo + hi) / 2
    vertices, polygons, material_ids = [], [], []
    segments = 48

    def add_surface(rings, point_at, material_at):
        first = len(vertices)
        for row in range(rings):
            for i in range(segments):
                angle = math.tau * i / segments
                x, y, z = point_at(row, angle)
                vertices.append(to_bone @ Vector((center.x + x * width, center.y + y * width, hi.z + z * width)))
        for row in range(rings - 1):
            start = first + row * segments
            for i in range(segments):
                a, b = start + i, start + (i + 1) % segments
                polygons.append((a, b, b + segments, a + segments))
                material_ids.append(material_at(row, i))
        polygons.append(tuple(first + i for i in range(segments - 1, -1, -1)))
        polygons.append(tuple(first + (rings - 1) * segments + i for i in range(segments)))
        material_ids.extend((material_at(0, 0), material_at(rings - 1, 0)))

    nape, rise = recipe["hem"]
    radii = recipe["radius"]
    streaks = recipe["streaks"]

    def scalp(row, angle):
        sine, cosine = math.sin(angle), math.cos(angle)
        front = max(0, cosine)
        hem = nape + rise * front ** 1.3 + .045 * math.sin(2 * angle) * front
        rib = 1 + .022 * math.cos(16 * angle + row * .26)
        exponent = .77
        x = -math.copysign(abs(sine) ** exponent, sine) * radii[row] * rib - row * .006
        y = math.copysign(abs(cosine) ** exponent, cosine) * radii[row] * rib
        z = (hem, hem + .05, .02 + .14 * (hem + .1), *recipe["top"])[row]
        return x, y, z

    add_surface(6, scalp, lambda row, i: streaks[(i + row // 2) % len(streaks)])

    if recipe["bun"]:
        def bun(row, angle):
            lat = -math.pi / 2 + .025 + (math.pi - .050) * row / 14
            radial = math.cos(lat) * (1 + .065 * math.cos(10 * angle + row * .54))
            return (.05 - .33 * radial * math.sin(angle),
                    -.30 + .32 * radial * math.cos(angle), .34 + .30 * math.sin(lat))

        add_surface(15, bun, lambda row, i: (1, 0, 0, 0, 2, 1)[(i + row // 2) % 6])

        def tie(row, angle):
            radius = (.18, .20, .20, .18)[row]
            return (.05 - radius * math.sin(angle), -.30 + radius * math.cos(angle), .11 + .025 * row)

        add_surface(4, tie, lambda row, i: 3)

    mesh = bpy.data.meshes.new(style)
    mesh.from_pydata(vertices, (), polygons)
    for index, color in enumerate(recipe["colors"]):
        mesh.materials.append(_material(f"{style} {index + 1}", color, .69)[0])
    for poly, material_index in zip(mesh.polygons, material_ids):
        poly.material_index = material_index
        poly.use_smooth = len(poly.vertices) == 4
    mesh.update()
    return mesh


class _Shapes:
    """Closed lofts collected into one mesh, built in rig space at body height ``BODY_HEIGHT_M``."""

    def __init__(self, colors):
        self.colors = colors
        self.vertices, self.polygons, self.material_ids = [], [], []

    def loft(self, rings, material, *, closed=True):
        n = len(rings[0])
        first = len(self.vertices)
        self.vertices.extend(Vector(point) for ring in rings for point in ring)
        faces = [(r * n + i, r * n + (i + 1) % n, (r + 1) * n + (i + 1) % n, (r + 1) * n + i)
                 for r in range(len(rings) - 1) for i in range(n)]
        if closed:
            faces += [tuple(range(n - 1, -1, -1)), tuple((len(rings) - 1) * n + i for i in range(n))]
        self.polygons.extend(tuple(first + i for i in face) for face in faces)
        self.material_ids.extend([material] * len(faces))

    def beam(self, start, end, width, thickness, material, side=None):
        start, end = Vector(start), Vector(end)
        axis = (end - start).normalized()
        side = Vector(side) if side is not None else axis.cross(Vector((0, 1, 0)))
        side = (side - axis * side.dot(axis)).normalized()
        normal = axis.cross(side)
        corners = [side * (width / 2 * a) + normal * (thickness / 2 * b) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        self.loft([[start + c for c in corners], [end + c for c in corners]], material)

    def mesh(self, name, to_bone):
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata([to_bone @ v for v in self.vertices], (), self.polygons)
        for index, color in enumerate(self.colors):
            mesh.materials.append(_material(f"{name} {index + 1}", color, .6)[0])
        for poly, material_index in zip(mesh.polygons, self.material_ids):
            poly.material_index = material_index
        mesh.update()
        return mesh


def _superellipse(angle, exponent):
    cosine, sine = math.cos(angle), math.sin(angle)
    return math.copysign(abs(cosine) ** exponent, cosine), math.copysign(abs(sine) ** exponent, sine)


class _Fit:
    """The calibrated Bacon head and torso in rig space, and the shared face decals' pixel grid on the head."""

    EYES = ((188, 208), (324, 208))

    def __init__(self, parts):
        self.lo, self.hi = _bounds([v.co for v in parts["head"].data.vertices])
        self.torso = _bounds([v.co for v in parts["torso"].data.vertices])
        self.shoulder_z = max(v.co.z for v in parts["torso"].data.vertices if v.co.x < self.torso[0].x + .12)
        self.w = self.hi.x - self.lo.x
        self.c = (self.lo + self.hi) / 2
        self.face_x, self.face_z, self.span = _face_frame(self.lo, self.hi)

    def pixel(self, px, py):
        return (self.face_x - (px / FACE_SIZE[0] - .5) * self.span, self.face_z + (.5 - py / FACE_SIZE[1]) * self.span)

    def px(self, n):
        return n * self.span / FACE_SIZE[0]

    def crown(self, rings, exponent=.77, y=0.):
        """Horizontal superellipse rings ``(rx, ry, z)`` around the head's axis, in head widths above its top."""
        return [[(self.c.x + x * rx * self.w, self.c.y + (y + yy * ry) * self.w, self.hi.z + z * self.w)
                 for x, yy in (_superellipse(math.tau * i / 48, exponent) for i in range(48))]
                for rx, ry, z in rings]

    def visor(self, reach, half, z0, z1, drop=0.):
        """A flat peak from the crown's front out to ``reach`` head widths in front of the axis."""
        outline = [(math.cos(a) * half, .30 + (reach - .30) * math.sin(a)) for a in
                   (math.pi * i / 24 for i in range(25))]
        return [[(self.c.x + x * self.w, self.c.y + y * self.w,
                  self.hi.z + (z - drop * max(0., y - .45) / (reach - .45)) * self.w) for x, y in outline]
                for z in (z0, z1)]


def _mail_cap(fit):
    shapes = _Shapes(("#2f62c0", "#234c96", "#f4f4f4"))
    shapes.loft(fit.crown([(.585, .585, -.07), (.585, .585, .02), (.55, .55, .10), (.45, .45, .165),
                           (.27, .27, .205), (.08, .08, .215)], y=-.01), 0)
    shapes.loft(fit.visor(.92, .46, -.075, -.05, drop=.06), 1)
    front = fit.c.y + .575 * fit.w
    shapes.beam((fit.c.x - .09 * fit.w, front, fit.hi.z + .035 * fit.w), (fit.c.x + .09 * fit.w, front,
                fit.hi.z + .035 * fit.w), .10 * fit.w, .03 * fit.w, 2, side=(0, 0, 1))
    return shapes


def _police_cap(fit):
    shapes = _Shapes(("#1f2d58", "#141519", "#0c0d10", "#e8b92e"))
    shapes.loft(fit.crown([(.585, .585, -.075), (.585, .585, .06)], y=-.01), 1)
    shapes.loft(fit.crown([(.585, .585, .06), (.66, .64, .14), (.67, .65, .185), (.60, .58, .205),
                           (.10, .10, .215)], y=-.03), 0)
    shapes.loft(fit.visor(.90, .45, -.08, -.06, drop=.10), 2)
    front = fit.c.y + .60 * fit.w
    shapes.beam((fit.c.x, front, fit.hi.z + .055 * fit.w), (fit.c.x, front, fit.hi.z + .17 * fit.w),
                .10 * fit.w, .03 * fit.w, 3, side=(1, 0, 0))
    return shapes


def _paper_hat(fit):
    shapes = _Shapes(("#f7f5ef", "#d8343a"))

    def prism(points, y0, y1):
        return [[(fit.c.x + x * fit.w, fit.c.y + y * fit.w, fit.hi.z + z * fit.w) for x, z in points]
                for y in (y0, y1)]

    shapes.loft(prism([(-.34, .06), (.34, .06), (.17, .33), (-.17, .33)], -.56, .58), 0)
    shapes.loft(prism([(-.355, .04), (.355, .04), (.335, .11), (-.335, .11)], -.575, .595), 1)
    return shapes


def _glasses(radius, exponent, frame, color, *, cracked=False):
    def build(fit):
        shapes = _Shapes((color, "#46515c"))
        front = fit.hi.y + .014
        rx, rz = (fit.px(r) for r in radius)
        t = fit.px(frame)
        centres = [fit.pixel(*eye) for eye in fit.EYES]
        for x0, z0 in centres:
            def ring(grow, y):
                return [(x0 + c * (rx + grow), y, z0 + s * (rz + grow))
                        for c, s in (_superellipse(math.tau * i / 48, exponent) for i in range(48))]
            shapes.loft([ring(0, front), ring(t, front), ring(t, front + t * .8), ring(0, front + t * .8),
                         ring(0, front)], 0, closed=False)
        (left, z_eye), (right, _) = centres
        bridge = z_eye + rz * .25
        shapes.beam((left - rx - t * .5, front + t * .4, bridge), (right + rx + t * .5, front + t * .4, bridge),
                    t * .8, t * .8, 0, side=(0, 0, 1))
        for x0, edge in ((left + rx + t * .5, fit.hi.x + t), (right - rx - t * .5, fit.lo.x - t)):
            hinge = x0 + math.copysign(t, x0 - fit.c.x)
            shapes.beam((x0, front + t * .4, z_eye), (hinge, front + t * .4, z_eye), t * .8, t * .8, 0,
                        side=(0, 0, 1))
            shapes.beam((hinge, front + t * .4, z_eye), (edge, fit.c.y - .05 * fit.w, z_eye + .02 * fit.w),
                        t * .7, t * .7, 0, side=(0, 0, 1))
        if cracked:
            x0, z0 = centres[0]
            for angle, length, kink in ((.3, 1., .25), (1.6, 1., -.3), (2.6, .95, .2), (3.9, 1., -.2),
                                        (5.2, .95, .3)):
                mid = (x0 + math.cos(angle) * rx * .5, z0 + math.sin(angle + kink) * rz * .5)
                tip = (x0 + math.cos(angle) * rx * length, z0 + math.sin(angle) * rz * length)
                for a, b in (((x0, z0), mid), (mid, tip)):
                    shapes.beam((a[0], front - .002, a[1]), (b[0], front - .002, b[1]), t * .5, t * .7, 1,
                                side=(0, 1, 0))
        return shapes
    return build


def _mail_bag(fit):
    shapes = _Shapes(("#8c5a2b", "#6b421e", "#e2b437"))
    lo, hi = fit.torso
    x, z = hi.x - .085, lo.z + .11
    face = hi.y + .045
    shapes.beam((x, face, z - .075), (x, face, z + .075), .17, .07, 0, side=(1, 0, 0))
    shapes.beam((x, face + .037, z + .005), (x, face + .037, z + .077), .176, .012, 1, side=(1, 0, 0))
    shapes.beam((x, face + .045, z + .012), (x, face + .045, z + .034), .03, .01, 2, side=(1, 0, 0))
    shoulder, top = lo.x + .09, fit.shoulder_z + .004
    path = [(x - .05, hi.y + .012, z + .07), (shoulder, hi.y + .008, top), (shoulder, lo.y - .008, top),
            (hi.x - .03, lo.y - .008, z + .07), (hi.x + .008, lo.y + .02, z + .07), (hi.x + .008, face - .02, z + .07)]
    for (a, b), side in zip(zip(path, path[1:]), (None, (1, 0, 0), None, None, (0, 0, 1))):
        shapes.beam(a, b, .04, .01, 1, side=side)
    return shapes


ACCESSORIES = {
    "mail_cap": (HEAD_BONE, _mail_cap),
    "police_cap": (HEAD_BONE, _police_cap),
    "paper_hat": (HEAD_BONE, _paper_hat),
    "round_glasses": (HEAD_BONE, _glasses((56, 56), 1., 7, "#b88a2e")),
    "teacher_glasses": (HEAD_BONE, _glasses((64, 50), .55, 10, "#3a2416")),
    "teacher_glasses_cracked": (HEAD_BONE, _glasses((64, 50), .55, 10, "#3a2416", cracked=True)),
    "kid_glasses": (HEAD_BONE, _glasses((60, 52), .5, 12, "#151515")),
    "mail_bag": ("mixamorig:Spine1", _mail_bag),
}


def _manifest_roles(directory):
    return tuple(role for role in BODY_ROLES if (directory / "characters" / role / "character.json").is_file())


def save_cast_library(*, cast_root: Path | str | None = None) -> tuple[Character, ...]:
    """Build every role that has a manifest and save them to ``cast.blend``, from an empty scene."""
    directory = Path(cast_root) if cast_root is not None else default_cast_root()
    if bpy.context.scene.objects or bpy.context.scene.collection.children:
        raise CastError("save_cast_library requires a fresh scene; use read_factory_settings(use_empty=True)")
    characters = tuple(build_character(role, cast_root=directory) for role in _manifest_roles(directory))
    for character in characters:
        bpy.data.collections[character.collection].use_fake_user = True
    bpy.context.scene.unit_settings.system = "METRIC"
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = None
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(directory / "cast.blend"), compress=True)
    return characters


def append_character(role: str, *, cast_root: Path | str | None = None) -> Character:
    """Append the role's collection from ``cast.blend`` into the current scene; each call adds a copy."""
    directory = Path(cast_root) if cast_root is not None else default_cast_root()
    with bpy.data.libraries.load(str(directory / "cast.blend"), link=False) as (source, target):
        if role not in source.collections:
            raise CastError(f"{directory / 'cast.blend'}: no collection {role!r}")
        target.collections = [role]
    collection = target.collections[0]
    collection.use_fake_user = False
    bpy.context.scene.collection.children.link(collection)
    objects = collection.objects
    root, = (obj for obj in objects if obj.type == "EMPTY" and obj.parent is None)
    rig, = (obj for obj in objects if obj.type == "ARMATURE")
    head, = (obj for obj in objects if obj.type == "MESH" and FACE_UV in obj.data.uv_layers)
    meshes = tuple(obj.name for obj in objects if obj.type == "MESH")
    return Character(role, collection.name, root.name, rig.name, head.name, meshes)


def _direction(*xyz):
    return Vector(xyz).normalized()


def _leaning(degrees):
    return _direction(0, math.sin(math.radians(degrees)), math.cos(math.radians(degrees)))


POSES = {
    "rest": {},
    "arms_up": {
        "mixamorig:LeftArm": _direction(-.3, 0, 1), "mixamorig:LeftForeArm": _direction(-.15, 0, 1),
        "mixamorig:RightArm": _direction(.3, 0, 1), "mixamorig:RightForeArm": _direction(.15, 0, 1),
    },
    "reach": {
        "mixamorig:LeftArm": _direction(-.2, 1, 0), "mixamorig:LeftForeArm": _direction(-.05, 1, .1),
        "mixamorig:RightArm": _direction(.2, 1, 0), "mixamorig:RightForeArm": _direction(.05, 1, .1),
    },
    "bow": {
        "mixamorig:Spine": _leaning(30), "mixamorig:Spine1": _leaning(55), "mixamorig:Spine2": _leaning(70),
        "mixamorig:LeftArm": _direction(-.15, .4, -1), "mixamorig:RightArm": _direction(.15, .4, -1),
    },
    "sit": {
        "mixamorig:LeftUpLeg": _direction(-.08, 1, -.05), "mixamorig:LeftLeg": _direction(0, .05, -1),
        "mixamorig:RightUpLeg": _direction(.08, 1, -.05), "mixamorig:RightLeg": _direction(0, .05, -1),
        "mixamorig:LeftArm": _direction(-.25, .6, -.8), "mixamorig:LeftForeArm": _direction(-.1, 1, -.2),
        "mixamorig:RightArm": _direction(.25, .6, -.8), "mixamorig:RightForeArm": _direction(.1, 1, -.2),
    },
}


def pose(character: Character, name: str) -> None:
    """Hold one test pose from ``POSES``: each listed bone aims along an armature-space direction."""
    rig = bpy.data.objects[character.armature]
    for bone in rig.pose.bones:
        bone.matrix_basis = Matrix.Identity(4)
    for bone_name, target in POSES[name].items():
        bpy.context.view_layer.update()
        bone = rig.pose.bones[bone_name]
        turn = (bone.tail - bone.head).rotation_difference(target).to_matrix().to_4x4()
        pivot = Matrix.Translation(bone.head)
        bone.matrix = pivot @ turn @ pivot.inverted() @ bone.matrix
    bpy.context.view_layer.update()


def _aim(obj, target):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()


def _studio(scene, width):
    profile = [(30., 0.), (-2., 0.)]
    radius = 2.6
    for step in range(1, 25):
        angle = math.pi / 2 * step / 24
        profile.append((-2. - radius * math.sin(angle), radius * (1. - math.cos(angle))))
    profile.append((-2. - radius, 10.))
    half = width / 2 + 25
    vertices = [(x, y, z - .001) for y, z in profile for x in (-half, half)]
    mesh = bpy.data.meshes.new("Preview cyclorama")
    mesh.from_pydata(vertices, [], [(i, i + 1, i + 3, i + 2) for i in range(0, len(vertices) - 2, 2)])
    for poly in mesh.polygons:
        poly.use_smooth = True
    mesh.materials.append(_material("Preview ground", "#4aa8e0", 1.)[0])
    ground = bpy.data.objects.new("Preview cyclorama", mesh)
    scene.collection.objects.link(ground)

    scene.world = bpy.data.worlds.new("Preview sky")
    background = next(node for node in scene.world.node_tree.nodes if node.type == "BACKGROUND")
    background.inputs["Color"].default_value = (.55, .72, .9, 1.)
    background.inputs["Strength"].default_value = .8
    sun = bpy.data.objects.new("Preview key", bpy.data.lights.new("Preview key", "SUN"))
    sun.data.energy, sun.data.angle = 3., math.radians(12)
    sun.rotation_euler = (math.radians(50), 0, math.radians(-30))
    fill = bpy.data.objects.new("Preview fill", bpy.data.lights.new("Preview fill", "AREA"))
    fill.data.energy, fill.data.size, fill.data.shape = 900., 6., "DISK"
    fill.location = (3., 5., 3.)
    _aim(fill, (0, 0, .9))
    for light in (sun, fill):
        scene.collection.objects.link(light)

    try:
        scene.render.engine = "BLENDER_EEVEE"
    except TypeError:
        scene.render.engine = "BLENDER_EEVEE_NEXT"
    scene.eevee.taa_render_samples = 32
    scene.render.resolution_x, scene.render.resolution_y = 1080, 1290
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.view_settings.view_transform = "Standard"
    scene.render.use_motion_blur = False
    camera = bpy.data.objects.new("Preview camera", bpy.data.cameras.new("Preview camera"))
    camera.data.type = "ORTHO"
    scene.collection.objects.link(camera)
    scene.camera = camera
    return camera


def _shoot(scene, camera, path, target, offset, ortho_scale):
    camera.data.ortho_scale = ortho_scale
    camera.location = Vector(target) + Vector(offset)
    _aim(camera, target)
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    return Path(path)


FRONT = (0, 17.7, 3.1)
THREE_QUARTER = (-12.5, 12.5, 3.1)


def render_previews(out_dir: Path | str, *, roles: tuple[str, ...] | None = None,
                    cast_root: Path | str | None = None) -> list[Path]:
    """Render the lineup, front and three-quarter views and the bend sheet at 1080×1290.

    Each image starts from an empty scene. Returns the written PNG paths.
    """
    directory = Path(cast_root) if cast_root is not None else default_cast_root()
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    roles = roles or _manifest_roles(directory)
    written = []

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    spacing = .95
    camera = _studio(scene, spacing * len(roles))
    for index, role in enumerate(roles):
        character = build_character(role, cast_root=directory)
        bpy.data.objects[character.root].location.x = spacing * (index - (len(roles) - 1) / 2)
    width = spacing * len(roles) + .3
    written.append(_shoot(scene, camera, out / "lineup.png", (0, 0, .95), FRONT,
                          max(2.3, width * 1290 / 1080)))

    for role in roles:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        scene = bpy.context.scene
        camera = _studio(scene, 1.)
        character = build_character(role, cast_root=directory)
        height = BODY_HEIGHT_M * bpy.data.objects[character.root].scale.z
        target = (0, 0, height * .52)
        written.append(_shoot(scene, camera, out / f"{role}-front.png", target, FRONT, height * 1.4))
        written.append(_shoot(scene, camera, out / f"{role}-three-quarter.png", target, THREE_QUARTER,
                              height * 1.4))

        bpy.ops.wm.read_factory_settings(use_empty=True)
        scene = bpy.context.scene
        names = tuple(name for name in POSES if name != "rest")
        camera = _studio(scene, 1.1 * len(names))
        for index, name in enumerate(names):
            posed = build_character(role, cast_root=directory)
            root = bpy.data.objects[posed.root]
            root.location.x = 1.1 * (index - (len(names) - 1) / 2)
            root.rotation_euler.z = math.radians(-35)
            pose(posed, name)
        written.append(_shoot(scene, camera, out / f"{role}-bend.png", (0, 0, height * .5), FRONT,
                              (1.1 * len(names) + .5) * 1290 / 1080))
    return written


def main(argv: list[str] | None = None) -> None:
    """Blender entry point; arguments follow ``--``.

    ``hair`` writes every ``HAIRSTYLES`` GLB to ``accessories/``, ``accessories [NAME...]`` the named (default:
    every ``RECOLOURS`` and ``ACCESSORIES``) GLBs there, ``save`` writes ``cast.blend``,
    ``previews [DIR] [ROLE...]`` renders to DIR (default ``<cast>/previews``).
    """
    import sys

    args = argv if argv is not None else sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if not args or args[0] not in ("hair", "accessories", "save", "previews"):
        raise SystemExit("usage: blender -b --python-expr '...main()' -- hair | accessories [NAME...] | save"
                         " | previews [DIR] [ROLE...]")
    directory = default_cast_root()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if args[0] == "hair":
        for style in HAIRSTYLES:
            write_hair(style, asset_path(directory, f"accessories/{style}.glb"))
    elif args[0] == "accessories":
        for name in args[1:] or [*RECOLOURS, *ACCESSORIES]:
            write = write_hair if name in HAIRSTYLES else write_accessory
            write(name, asset_path(directory, f"accessories/{name}.glb"))
    elif args[0] == "save":
        save_cast_library(cast_root=directory)
    else:
        out = Path(args[1]) if len(args) > 1 else directory / "previews"
        for path in render_previews(out, roles=tuple(args[2:]) or None, cast_root=directory):
            print(path)
