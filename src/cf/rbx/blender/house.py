"""Build the Roblox family house with Blender 5.3.

From the repository root, with Blender on PATH::

    PYTHONPATH=src blender -b --factory-startup --python-use-system-env --python-exit-code 1 \
        --python src/cf/rbx/blender/house.py

The manifest and each room scene use the episode's room axes: metres, origin
at the centre of the room floor, +Y toward the back wall seen from the wide
camera, Z up, facing counter-clockwise from +Y. Append the scene for its
preview rig, or append the room collection to use separate lighting. Floor
marks are where characters stand; slots are where props sit. Each object
drives one or more parts; a part's origin is its pivot, it rests in the
object's first state, and each state gives the part's full location and
rotation.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from cf.rbx import series_root
from cf.rbx.cast import BODY_HEIGHT_M
from cf.research.store import local_root
from cf.rbx.episode import CAMERAS, DOORS, ROOM_MARKS, ROOM_OBJECTS, ROOM_SLOTS, SETS

ROOT = local_root()
DOWNLOADS = ROOT / "asset-library/downloads"
FURNITURE = DOWNLOADS / "kenney-furniture-kit/extracted/Models/GLTF format"
HDRI = DOWNLOADS / "polyhaven-hdri-bloem_field_sunrise/bloem_field_sunrise_2k.exr"
CHARACTER = Path.home() / "Downloads/roblox-bacon-hair.glb"
OUTPUT = series_root() / "sets"
GLB_HEIGHT = 2.0
CHARACTER_STUDS = 5.2
PICTURE_SIZE = (1080, 1290)
SENSOR_WIDTH_MM = 36.0
PREVIEWS = ("wide", "doorway")
PIVOT_TOLERANCE_M = 0.002
DOOR_OPENING = (1.35, 2.42)

SHELLS = {
    "kitchen": {"width": 6.50, "rear": 2.60, "front": -3.27, "window": (-0.92, 1.03, 1.52, 2.73),
                "door_x": -1.62, "door": "kitchen_door", "striped": False},
    "living_room": {"width": 7.20, "rear": 3.0, "front": -3.44, "window": (-2.77, -0.20, 1.34, 2.78),
                    "door_x": 0.70, "door": "living_door", "striped": True},
}
FLOOR_MARKS = {
    "kitchen": {
        "kitchen_door": ((-1.62, -3.27, 0), 0),
        "fridge_front": ((-2.35, 1.10, 0), 0),
        "counter": ((-0.40, 0.89, 0), 0),
        "table": ((0.63, -0.48, 0), 270),
        "center": ((-0.45, -0.58, 0), 180),
    },
    "living_room": {
        "living_door": ((0.70, -3.44, 0), 0),
        "sofa_front": ((-1.70, 0.66, 0), 90),
        "sofa_side": ((-2.15, -0.98, 0), 45),
        "tv_cabinet": ((1.06, 1.51, 0), 0),
        "center": ((0.18, -0.60, 0), 180),
    },
}
SLOTS = {
    "kitchen": {
        "fridge_shelf": ((-2.38, 2.24, 0.714), "fridge_door"),
        "table_top": ((1.55, -0.50, 0.774), None),
        "counter_top": ((-0.43, 1.85, 0.952), None),
    },
    "living_room": {
        "sofa_cushion": ((-2.65, 0.66, 0.609), "sofa_cushion"),
        "tv_cabinet_inside": ((1.02, 2.54, 0.257), "tv_cabinet_doors"),
        "coffee_table_top": ((-0.70, 0.66, 0.528), None),
    },
}
CAMERA_PLACEMENTS = {
    "kitchen": {
        "wide": ((-0.45, -3.02, 2.62), (0.10, 1.40, 0.10), 26),
        "floor": ((-0.63, -0.44, 0.16), (-1.93, 1.47, 0.95), 27),
        "face_xcu": ((-2.35, 0.42, 1.25), (-2.35, 1.10, 1.25), 57),
        "ots": ((-1.99, -2.91, 1.72), (-2.34, 1.20, 1.09), 44),
        "pov_hands": ((-2.35, 1.15, 1.29), (-2.38, 2.17, 0.74), 31),
        "doorway": ((-0.60, 0.60, 2.25), (-1.62, -3.05, 0.95), 30),
    },
    "living_room": {
        "wide": ((2.30, -3.15, 2.62), (-0.45, 1.55, -0.30), 25),
        "floor": ((0.73, -1.25, 0.14), (-1.96, 0.74, 0.74), 30),
        "face_xcu": ((-2.34, 0.66, 1.76), (-1.70, 0.66, 1.76), 57),
        "ots": ((0.30, -2.87, 1.73), (1.10, 1.51, 1.12), 41),
        "pov_hands": ((1.06, 1.55, 1.03), (1.02, 2.45, 0.33), 32),
        "doorway": ((-0.95, 0.45, 2.25), (0.70, -3.27, 0.95), 30),
    },
}
EXTRA_OBJECT_STATES = {"freezer_door": ("closed", "open")}
OBJECTS = {
    "kitchen": {
        "fridge_door": (("fridge_door", (-2.836, 1.94, 0.208), (0, 0, -108)),),
        "kitchen_door": (("kitchen_door", (-2.30, -3.385, 0), (0, 0, -95)),),
        "freezer_door": (("freezer_door", (-2.836, 1.94, 1.681), (0, 0, -108)),),
    },
    "living_room": {
        "sofa_cushion": (("sofa_cushion", (-2.65, 0.66, 0.608), (0, 0, 0), (0, 0, 0.40)),),
        "tv_cabinet_doors": (
            ("tv_cabinet_door_left", (0.535, 2.192, 0.272), (0, 0, -102)),
            ("tv_cabinet_door_right", (2.781, 2.192, 0.272), (0, 0, 102)),
        ),
        "living_door": (("living_door", (0.02, -3.555, 0), (0, 0, -95)),),
    },
}


def room_origin(room):
    """The authoring point that becomes the room origin: the centre of the room floor."""
    shell = SHELLS[room]
    return (0.0, (shell["front"] + shell["rear"]) / 2, 0.0)


def to_room(room, point):
    return [round(p - o, 6) for p, o in zip(point, room_origin(room))]


def object_states(room, name):
    return ROOM_OBJECTS[room].get(name) or EXTRA_OBJECT_STATES[name]


def part_transforms(pivot, names, rotation, lift=(0, 0, 0)):
    """Full transforms of a part in each named state; the first state is the rest pose."""
    raised = [round(p + d, 6) for p, d in zip(pivot, lift)]
    return {
        names[0]: {"location": list(pivot), "rotation_deg": [0, 0, 0]},
        names[1]: {"location": raised, "rotation_deg": list(rotation)},
    }


def _room_name(room: str) -> str:
    return f"house.{room}"


def _object_name(room: str, group: str, name: str) -> str:
    return f"{_room_name(room)}.{group}.{name}"


def _camera(room, preset, placement):
    location, target, lens = placement
    return {
        "object": _object_name(room, "camera", preset),
        "location": to_room(room, location),
        "target": to_room(room, target),
        "lens_mm": lens,
        "sensor_width_mm": SENSOR_WIDTH_MM,
        "sensor_fit": "HORIZONTAL",
    }


def _built_room(room):
    name = _room_name(room)
    door = SHELLS[room]["door"]
    cameras = {camera: _camera(room, camera, CAMERA_PLACEMENTS[room][camera]) for camera in CAMERAS}
    cameras["doorway"]["door"] = door
    objects = {}
    for obj, parts in OBJECTS[room].items():
        names = object_states(room, obj)
        objects[obj] = {
            "states": list(names),
            "door": obj in DOORS,
            "parts": [
                {
                    "object": _object_name(room, "movable", part),
                    "pivot": to_room(room, pivot),
                    "transforms": part_transforms(to_room(room, pivot), names, rotation, *lift),
                }
                for part, pivot, rotation, *lift in parts
            ],
        }
    return {
        "status": "built",
        "scene": name,
        "collection": name,
        "preview_lighting": f"{name}.preview_lights",
        "floor_marks": {
            mark: {
                "object": _object_name(room, "mark", mark),
                "location": to_room(room, FLOOR_MARKS[room][mark][0]),
                "facing_deg": FLOOR_MARKS[room][mark][1],
            }
            for mark in ROOM_MARKS[room]
        },
        "slots": {
            slot: {
                "object": _object_name(room, "slot", slot),
                "location": to_room(room, SLOTS[room][slot][0]),
                **({"behind": SLOTS[room][slot][1]} if SLOTS[room][slot][1] else {}),
            }
            for slot in ROOM_SLOTS[room]
        },
        "cameras": cameras,
        "doorways": {door: "doorway"},
        "objects": objects,
        "previews": {camera: f"{room}_{camera}.png" for camera in PREVIEWS},
    }


def make_manifest(glb_height_m: float, *, uses_hdri: bool = True) -> dict:
    """Describe the packaged scenes and named objects without importing Blender.

    The source glb measures GLB_HEIGHT; the cast lane normalises the body to
    BODY_HEIGHT_M, and the manifest's scale states that cast height.
    """
    if not math.isclose(glb_height_m, GLB_HEIGHT, abs_tol=0.01):
        raise ValueError(f"Expected the Bacon Hair glb at {GLB_HEIGHT:g} m, measured {glb_height_m:g} m.")
    character_height_m = BODY_HEIGHT_M
    sources = {
        "furniture": {
            "name": "Kenney Furniture Kit",
            "license": "CC0-1.0",
            "url": "https://kenney.nl/assets/furniture-kit",
        },
        "window_exteriors": {
            "name": "Bloem Field Sunrise",
            "license": "CC0-1.0",
            "url": "https://polyhaven.com/a/bloem_field_sunrise",
        } if uses_hdri else {"name": "Procedural daylight sky"},
    }
    rooms = {
        room: _built_room(room) if room in SHELLS else {
            "status": "stub", "floor_marks": {}, "slots": {}, "cameras": {}, "doorways": {}, "objects": {},
        }
        for room in SETS["house"]
    }
    return {
        "schema": "cf-rbx-house/1",
        "set": "house",
        "blend": "house.blend",
        "coordinates": {
            "unit": "metres",
            "origin": "centre of the room floor",
            "axes": "seen from the wide camera, +X right, +Y toward the back wall, +Z up",
            "floor_z": 0,
            "facing": "degrees counter-clockwise seen from above; 0 faces +Y, 180 faces the wide camera",
            "rotation": "XYZ euler degrees, room axes",
            "slot_location": "surface point under the prop's bottom centre",
        },
        "scale": {
            "reference": "roblox-bacon-hair.glb, normalised by the cast lane",
            "character_height_m": character_height_m,
            "character_height_studs": CHARACTER_STUDS,
            "metres_per_stud": character_height_m / CHARACTER_STUDS,
        },
        "picture_size": list(PICTURE_SIZE),
        "sources": sources,
        "rooms": rooms,
    }


def _linear_rgb(hex_colour):
    channels = [int(hex_colour[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(
        value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4
        for value in channels
    ) + (1.0,)


def measure_character(path: Path) -> float:
    """Read the rest-pose mesh height in a scratch scene. The set starts fresh after this."""
    import bpy

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(path))
    for obj in bpy.context.scene.objects:
        if obj.type == "ARMATURE":
            obj.data.pose_position = "REST"
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    heights = []
    for obj in bpy.context.scene.objects:
        if obj.type == "MESH":
            mesh = obj.evaluated_get(depsgraph)
            heights.extend((mesh.matrix_world @ vertex.co).z for vertex in mesh.data.vertices)
    if not heights:
        raise ValueError(f"No mesh geometry found in {path}")
    return round(max(heights) - min(heights), 6)


class HouseBuilder:
    """Blender scene construction. Geometry lives in room-local coordinates."""

    def __init__(self, furniture: Path, hdri: Path):
        import bpy
        from mathutils import Matrix, Vector

        self.bpy = bpy
        self.Matrix = Matrix
        self.Vector = Vector
        self.furniture = furniture
        self.hdri = hdri
        self.materials = {}
        self.scenes = {}
        self.bpy.ops.wm.read_factory_settings(use_empty=True)
        self.empty_scene = self.bpy.context.scene

    def material(self, name, colour, roughness=0.53, metallic=0.0):
        if name not in self.materials:
            mat = self.bpy.data.materials.new(f"house.{name}")
            mat.diffuse_color = _linear_rgb(colour)
            shader = mat.node_tree.nodes.get("Principled BSDF")
            shader.inputs["Base Color"].default_value = mat.diffuse_color
            shader.inputs["Roughness"].default_value = roughness
            shader.inputs["Metallic"].default_value = metallic
            self.materials[name] = mat
        return self.materials[name]

    def collection(self, name, parent):
        collection = self.bpy.data.collections.new(name)
        parent.children.link(collection)
        return collection

    def start_room(self, room_id, spec):
        self.room_id = room_id
        scene = self.bpy.data.scenes.new(spec["scene"])
        self.bpy.context.window.scene = scene
        self.scenes[room_id] = scene
        scene.unit_settings.system = "METRIC"
        scene.render.engine = "BLENDER_EEVEE"
        scene.eevee.taa_render_samples = 32
        scene.render.resolution_x, scene.render.resolution_y = PICTURE_SIZE
        scene.render.resolution_percentage = 100
        scene.render.fps = 30
        scene.render.image_settings.file_format = "PNG"
        scene.render.image_settings.color_mode = "RGB"
        scene.render.use_file_extension = True
        scene.render.use_motion_blur = False
        scene.view_settings.view_transform = "Standard"
        scene.view_settings.look = "None"
        scene.world = self.bpy.data.worlds.new(f"{scene.name}.world")
        background = scene.world.node_tree.nodes.get("Background")
        background.inputs["Color"].default_value = (0.55, 0.72, 0.95, 1)
        background.inputs["Strength"].default_value = 0.42
        root = self.collection(spec["collection"], scene.collection)
        self.architecture = self.collection(f"{root.name}.architecture", root)
        self.furnishings = self.collection(f"{root.name}.furnishings", root)
        self.marks = self.collection(f"{root.name}.marks", root)
        self.slots = self.collection(f"{root.name}.slots", root)
        self.cameras = self.collection(f"{root.name}.cameras", root)
        self.lights = self.collection(spec["preview_lighting"], scene.collection)
        return scene

    def mesh(self, name, vertices, faces, material, collection):
        mesh = self.bpy.data.meshes.new(name)
        mesh.from_pydata(vertices, [], faces)
        mesh.update()
        if material is not None:
            mesh.materials.append(material)
        obj = self.bpy.data.objects.new(name, mesh)
        collection.objects.link(obj)
        return obj

    def bevel(self, obj, width):
        bevel = obj.modifiers.new("Soft moulded edges", "BEVEL")
        bevel.width = width
        bevel.segments = 2
        bevel.harden_normals = True

    def box(self, label, location, size, material, *, edge=0, collection=None, name=None):
        x, y, z = (dimension / 2 for dimension in size)
        vertices = [
            (-x, -y, -z), (x, -y, -z), (x, y, -z), (-x, y, -z),
            (-x, -y, z), (x, -y, z), (x, y, z), (-x, y, z),
        ]
        faces = [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4),
                 (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
        collection = self.architecture if collection is None else collection
        name = name or _object_name(self.room_id, "mesh", label)
        obj = self.mesh(name, vertices, faces, material, collection)
        obj.location = location
        if edge:
            self.bevel(obj, edge)
        return obj

    def furniture_model(self, model, name, location, scale, palette, *, degrees=0, movers=None):
        """Bake Kenney geometry to metres while retaining each door's native hinge."""
        path = self.furniture / f"{model}.glb"
        before = set(self.bpy.data.objects)
        self.bpy.ops.import_scene.gltf(filepath=str(path))
        imported = set(self.bpy.data.objects) - before
        placement = (
            self.Matrix.Translation(location)
            @ self.Matrix.Rotation(math.radians(degrees), 4, "Z")
            @ self.Matrix.Scale(scale, 4)
        )
        meshes = [obj for obj in imported if obj.type == "MESH"]
        if not meshes:
            raise ValueError(f"No furniture mesh in {path}")
        for obj in sorted(meshes, key=lambda item: item.name):
            source_name = obj.name
            transform = placement @ obj.matrix_world
            origin = transform.translation.copy()
            transform.translation = (0, 0, 0)
            mesh = obj.data.copy()
            mesh.transform(transform)
            for i, material in enumerate(mesh.materials):
                if material is not None:
                    base_name = material.name.split(".")[0]
                    if base_name in palette:
                        mesh.materials[i] = palette[base_name]
            if movers and source_name in movers:
                object_name = _object_name(self.room_id, "movable", movers[source_name])
            else:
                part = source_name.removesuffix("(Clone)")
                label = name if part == model else f"{name}.{part}"
                object_name = _object_name(self.room_id, "furniture", label)
            mesh.name = object_name
            piece = self.bpy.data.objects.new(object_name, mesh)
            self.furnishings.objects.link(piece)
            piece.location = origin
            piece["kenney_model"] = model
        for obj in imported:
            self.bpy.data.objects.remove(obj, do_unlink=True)

    def striped_wall(self, axis):
        mat = self.material(f"orange_wallpaper_{axis}", "DD5C25", 0.72)
        nodes, links = mat.node_tree.nodes, mat.node_tree.links
        world = nodes.new("ShaderNodeNewGeometry")
        channel = nodes.new("ShaderNodeSeparateXYZ")
        frequency = nodes.new("ShaderNodeMath")
        frequency.operation = "PINGPONG"
        frequency.inputs[1].default_value = 0.48
        remap = nodes.new("ShaderNodeMath")
        remap.operation = "MULTIPLY"
        remap.inputs[1].default_value = 1 / 0.48
        stripe = nodes.new("ShaderNodeValToRGB")
        stripe.color_ramp.interpolation = "CONSTANT"
        elements = stripe.color_ramp.elements
        elements[0].color = _linear_rgb("FBD6A6")
        elements[1].position = 0.965
        elements[1].color = _linear_rgb("FBD6A6")
        elements.new(0.038).color = _linear_rgb("D65320")
        elements.new(0.49).color = _linear_rgb("E96328")
        links.new(world.outputs["Position"], channel.inputs["Vector"])
        links.new(channel.outputs[axis], frequency.inputs[0])
        links.new(frequency.outputs[0], remap.inputs[0])
        links.new(remap.outputs[0], stripe.inputs["Fac"])
        links.new(stripe.outputs["Color"], nodes.get("Principled BSDF").inputs["Base Color"])
        return mat

    def wood_floor(self):
        mat = self.material("honey_oak_planks", "A96131", 0.55)
        nodes, links = mat.node_tree.nodes, mat.node_tree.links
        geometry = nodes.new("ShaderNodeNewGeometry")
        planks = nodes.new("ShaderNodeTexBrick")
        planks.offset = 0.5
        for name, value in {
            "Color1": _linear_rgb("B97542"),
            "Color2": _linear_rgb("995627"),
            "Mortar": _linear_rgb("844A29"),
            "Scale": 1,
            "Mortar Size": 0.0025,
            "Mortar Smooth": 0.003,
            "Brick Width": 1.70,
            "Row Height": 0.24,
        }.items():
            planks.inputs[name].default_value = value
        stretch = nodes.new("ShaderNodeVectorMath")
        stretch.operation = "MULTIPLY"
        stretch.inputs[1].default_value = (0.72, 52, 1)
        grain = nodes.new("ShaderNodeTexNoise")
        grain.inputs["Scale"].default_value = 4.0
        grain.inputs["Detail"].default_value = 1.5
        blend = nodes.new("ShaderNodeMixRGB")
        blend.blend_type = "MULTIPLY"
        blend.inputs[0].default_value = 0.18
        links.new(geometry.outputs["Position"], planks.inputs["Vector"])
        links.new(geometry.outputs["Position"], stretch.inputs[0])
        links.new(stretch.outputs["Vector"], grain.inputs["Vector"])
        links.new(planks.outputs["Color"], blend.inputs[1])
        links.new(grain.outputs["Fac"], blend.inputs[2])
        links.new(blend.outputs[0], nodes.get("Principled BSDF").inputs["Base Color"])
        return mat

    def carpet(self):
        mat = self.material("pool_blue_carpet", "138DC6", 0.83)
        nodes, links = mat.node_tree.nodes, mat.node_tree.links
        noise = nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 95
        noise.inputs["Detail"].default_value = 2
        tex = nodes.new("ShaderNodeNewGeometry")
        ramp = nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].color = _linear_rgb("0C82BD")
        ramp.color_ramp.elements[1].color = _linear_rgb("1B99CD")
        links.new(tex.outputs["Position"], noise.inputs["Vector"])
        links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
        links.new(ramp.outputs["Color"], nodes.get("Principled BSDF").inputs["Base Color"])
        return mat

    def horizontal_wall(self, label, y, span, material, *, z=(0, 3.18)):
        x0, x1 = span
        z0, z1 = z
        self.box(label, ((x0 + x1) / 2, y, (z0 + z1) / 2), (x1 - x0, 0.16, z1 - z0), material)

    def trim(self, label, a, b, material, size=0.105, depth=0.039):
        x0, y0, z = a
        x1, y1, _ = b
        length = math.hypot(x1 - x0, y1 - y0)
        trim = self.box(label, ((x0 + x1) / 2, (y0 + y1) / 2, z),
                        (length, depth, size), material, edge=0.008)
        trim.rotation_euler.z = math.atan2(y1 - y0, x1 - x0)

    def window(self, x0, x1, y, z0, z1):
        trim = self.material("ivory_trim", "FFF0D9", 0.48)
        mid_x, mid_z = (x0 + x1) / 2, (z0 + z1) / 2
        width, height = x1 - x0, z1 - z0
        self.box("window_head", (mid_x, y, z1), (width + 0.17, 0.28, 0.10), trim, edge=0.012)
        self.box("window_sill", (mid_x, y - 0.045, z0), (width + 0.25, 0.37, 0.115), trim, edge=0.015)
        for label, x in (("left", x0), ("center", mid_x), ("right", x1)):
            self.box(f"window_{label}", (x, y, mid_z), (0.071, 0.26, height), trim, edge=0.009)
        self.box("window_crossbar", (mid_x, y, mid_z), (width, 0.25, 0.060), trim, edge=0.008)
        mat = self.window_view()
        self.box("window_exterior", (mid_x, y + 0.19, mid_z),
                 (width + 0.08, 0.018, height + 0.08), mat)

    def window_view(self):
        if "window_exterior" in self.materials:
            return self.materials["window_exterior"]
        mat = self.material("window_exterior", "80D4FB")
        nodes, links = mat.node_tree.nodes, mat.node_tree.links
        emission = nodes.new("ShaderNodeEmission")
        links.new(emission.outputs[0], nodes.get("Material Output").inputs["Surface"])
        if self.hdri.is_file():
            window_image = self.bpy.data.images.load(str(self.hdri), check_existing=True)
            window_image.pack()
            coordinates = nodes.new("ShaderNodeTexCoord")
            mapping = nodes.new("ShaderNodeVectorMath")
            mapping.operation = "MULTIPLY_ADD"
            mapping.inputs[1].default_value = (1.10, 0, 0.45)
            mapping.inputs[2].default_value = (-0.70, 1, -0.075)
            pano = nodes.new("ShaderNodeTexEnvironment")
            pano.image = window_image
            denominator = nodes.new("ShaderNodeVectorMath")
            denominator.operation = "ADD"
            denominator.inputs[1].default_value = (0.85, 0.73, 0.60)
            tone = nodes.new("ShaderNodeVectorMath")
            tone.operation = "DIVIDE"
            links.new(coordinates.outputs["Generated"], mapping.inputs[0])
            links.new(mapping.outputs[0], pano.inputs["Vector"])
            links.new(pano.outputs["Color"], denominator.inputs[0])
            links.new(pano.outputs["Color"], tone.inputs[0])
            links.new(denominator.outputs["Vector"], tone.inputs[1])
            links.new(tone.outputs["Vector"], emission.inputs["Color"])
        else:
            emission.inputs["Color"].default_value = _linear_rgb("80D4FB")
        return mat

    def room_shell(self, *, width, rear, front, window, door_x, door, striped):
        hx = width / 2
        x0, x1, z0, z1 = window
        sand = self.material("warm_biscuit_paint", "EBCFA2", 0.72)
        trim = self.material("ivory_trim", "FFF0D9", 0.48)
        stripe_x = self.striped_wall("X") if striped else sand
        stripe_y = self.striped_wall("Y") if striped else sand
        ceiling = self.material("vanilla_ceiling", "FFF6E8", 0.75)
        ceiling_shader = ceiling.node_tree.nodes.get("Principled BSDF")
        ceiling_shader.inputs["Emission Color"].default_value = _linear_rgb("E4DEC9")
        ceiling_shader.inputs["Emission Strength"].default_value = 0.74
        depth = rear - front
        mid_y = (front + rear) / 2
        self.box("floor", (0, mid_y, -0.10), (width + 0.17, depth + 0.16, 0.20), self.wood_floor())
        self.box("ceiling", (0, mid_y, 3.24), (width + 0.17, depth + 0.16, 0.12), ceiling)
        for side, x in (("left", -hx), ("right", hx)):
            self.box(f"{side}_wall", (x, mid_y, 1.59), (0.16, depth, 3.18), stripe_y)
            inset_x = x - math.copysign(0.084, x)
            self.trim(f"{side}_baseboard", (inset_x, front, 0.065),
                      (inset_x, rear, 0.065), trim)
            self.trim(f"{side}_crown", (inset_x, front, 3.105),
                      (inset_x, rear, 3.105), trim)
        self.horizontal_wall("rear_wall_left", rear, (-hx, x0), stripe_x)
        self.horizontal_wall("rear_wall_right", rear, (x1, hx), stripe_x)
        self.horizontal_wall("rear_wall_sill", rear, (x0, x1), stripe_x, z=(0, z0))
        self.horizontal_wall("rear_wall_header", rear, (x0, x1), stripe_x, z=(z1, 3.18))
        self.window(x0, x1, rear, z0, z1)
        self.trim("rear_baseboard", (-hx, rear - 0.088, 0.065), (hx, rear - 0.088, 0.065), trim)
        self.trim("rear_crown", (-hx, rear - 0.088, 3.105), (hx, rear - 0.088, 3.105), trim)

        door_left, door_right, door_height = door_x - 0.75, door_x + 0.75, 2.50
        front_pieces = ((-hx, door_left), (door_right, hx))
        for side, (left, right) in zip(("left", "right"), front_pieces):
            self.horizontal_wall(f"front_wall_{side}", front, (left, right), stripe_x)
            self.trim(f"front_baseboard_{side}", (left, front + 0.088, 0.065),
                      (right, front + 0.088, 0.065), trim)
        self.horizontal_wall("front_wall_header", front, (door_left, door_right), stripe_x,
                             z=(door_height, 3.18))
        self.trim("front_crown", (-hx, front + 0.088, 3.105), (hx, front + 0.088, 3.105), trim)
        for side, x in (("left", door_left), ("right", door_right)):
            self.box(f"door_jamb_{side}", (x, front, door_height / 2),
                     (0.135, 0.28, door_height), trim, edge=0.012)
        self.box("door_lintel", (door_x, front, door_height), (1.64, 0.28, 0.135), trim, edge=0.013)
        self.box("switch_plate", (door_right + 0.24, front + 0.093, 1.29),
                 (0.105, 0.025, 0.159), trim, edge=0.009)
        self.box("light_switch", (door_right + 0.24, front + 0.111, 1.29),
                 (0.034, 0.020, 0.059), ceiling, edge=0.005)
        self.hall_recess(door_x, front, trim, sand)
        self.door_leaf(door, OBJECTS[self.room_id][door][0][1])

    def door_leaf(self, door, hinge):
        """A hinged leaf in the doorway; it rests closed and swings out into the hall."""
        width, height = DOOR_OPENING
        parts = (
            ((width / 2, 0, 0.01 + height / 2), (width, 0.045, height)),
            ((width - 0.12, 0.045, 1.05), (0.075, 0.045, 0.075)),
            ((width - 0.12, -0.045, 1.05), (0.075, 0.045, 0.075)),
        )
        vertices, faces = [], []
        for (cx, cy, cz), size in parts:
            x, y, z = (dimension / 2 for dimension in size)
            base = len(vertices)
            vertices.extend((cx + sx * x, cy + sy * y, cz + sz * z) for sz in (-1, 1)
                            for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)))
            faces.extend(tuple(base + i for i in face) for face in (
                (3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)))
        leaf = self.mesh(_object_name(self.room_id, "movable", door), vertices, faces,
                         self.material("door_paint", "F4EEE4", 0.45), self.furnishings)
        leaf.data.materials.append(self.material("tv_brass_pulls", "E2B66D", 0.35, 0.22))
        for polygon in leaf.data.polygons[6:]:
            polygon.material_index = 1
        leaf.location = hinge
        self.bevel(leaf, 0.008)

    def hall_recess(self, x, y, trim, sand):
        """Dress the space through the entrance for a reverse-angle reveal."""
        hall = self.material("entry_paint", "B9C5AD", 0.68)
        self.box("entry_floor", (x, y - 0.95, -0.10), (3.16, 2.01, 0.20), self.wood_floor())
        self.box("entry_ceiling", (x, y - 0.97, 3.24), (3.10, 2.04, 0.12),
                 self.material("vanilla_ceiling", "FFF6E8", 0.75))
        self.horizontal_wall("entry_back", y - 1.93, (x - 1.54, x + 1.54), hall)
        self.trim("entry_baseboard", (x - 1.54, y - 1.84, 0.065),
                  (x + 1.54, y - 1.84, 0.065), trim)
        for side, side_x in (("left", x - 1.53), ("right", x + 1.53)):
            self.box(f"entry_wall_{side}", (side_x, y - 0.94, 1.59), (0.16, 1.96, 3.18), sand)
        frame = self.material("frame_mid_walnut", "6B4234", 0.52)
        self.box("entry_picture_frame", (x, y - 1.833, 1.92), (0.51, 0.055, 0.43), frame, edge=0.012)
        self.box("entry_picture_paper", (x, y - 1.802, 1.92), (0.43, 0.012, 0.35), trim)
        print_blue = self.material("entry_print_blue", "5595C0", 0.7)
        print_green = self.material("entry_print_sage", "829A56", 0.7)
        self.box("entry_picture_sky", (x, y - 1.795, 1.95), (0.31, 0.006, 0.14), print_blue)
        self.box("entry_picture_field", (x, y - 1.794, 1.842), (0.31, 0.006, 0.072), print_green)

    def tile_backsplash(self):
        mat = self.material("sage_glazed_tile", "A3C4BA", 0.37)
        nodes, links = mat.node_tree.nodes, mat.node_tree.links
        coord = nodes.new("ShaderNodeTexCoord")
        channel = nodes.new("ShaderNodeSeparateXYZ")
        axes = nodes.new("ShaderNodeCombineXYZ")
        tiles = nodes.new("ShaderNodeTexBrick")
        tiles.offset = 0.5
        for name, value in {
            "Color1": _linear_rgb("98BEB0"),
            "Color2": _linear_rgb("BDD5C6"),
            "Mortar": _linear_rgb("E8E1CB"),
            "Scale": 8,
            "Mortar Size": 0.013,
            "Mortar Smooth": 0.009,
            "Brick Width": 0.57,
            "Row Height": 0.20,
        }.items():
            tiles.inputs[name].default_value = value
        links.new(coord.outputs["Generated"], channel.inputs[0])
        links.new(channel.outputs["X"], axes.inputs["X"])
        links.new(channel.outputs["Z"], axes.inputs["Y"])
        links.new(axes.outputs[0], tiles.inputs["Vector"])
        links.new(tiles.outputs["Color"], nodes.get("Principled BSDF").inputs["Base Color"])
        return mat

    def kitchen(self):
        self.room_shell(**SHELLS["kitchen"])
        cream = self.material("countertop_cream", "F0E3CF", 0.39)
        maple = self.material("maple_cabinet", "AE6639", 0.53)
        inset = self.material("maple_inset", "9A5531", 0.58)
        alloy = self.material("brushed_alloy", "92A3A9", 0.38, 0.24)
        charcoal = self.material("appliance_charcoal", "313C42", 0.42)
        porcelain = self.material("fridge_porcelain", "D6EBEA", 0.39)
        interior = self.material("fridge_liner", "A8CFCD", 0.52)
        freezer_bin = self.material("fridge_glass_shelf", "9CD1DA", 0.29)
        wood = {"wood": maple, "woodDark": inset, "metal": cream}
        self.box("backsplash", (0.49, 2.502, 1.232), (4.52, 0.026, 0.56), self.tile_backsplash())
        self.furniture_model(
            "kitchenFridge", "fridge", (-2.90, 1.88, 0), 2.39,
            {"metalLight": porcelain, "metalDark": interior, "metal": alloy, "glass": freezer_bin},
            movers={"doorFridge": "fridge_door", "doorFreezer": "freezer_door"},
        )
        for i, z in enumerate((0.47, 0.69, 1.15, 1.48), 1):
            self.box(f"fridge_shelf_{i}", (-2.38, 2.27, z),
                     (0.865, 0.465, 0.048), freezer_bin, edge=0.012, collection=self.furnishings)
        start, run_scale = -1.79, 2.115
        run_items = (
            ("kitchenCabinetDrawer", "drawers", wood),
            ("kitchenCabinet", "counter", wood),
            ("kitchenSink", "sink", wood | {"metalDark": interior, "metalLight": alloy}),
            ("kitchenStove", "stove", wood | {"metal": alloy, "metalDark": charcoal, "glass": charcoal}),
            ("kitchenCabinet", "end_counter", wood),
        )
        for i, (model, name, palette) in enumerate(run_items):
            self.furniture_model(model, name, (start + i * 0.43 * run_scale, 1.56, 0), run_scale, palette)
        self.furniture_model("kitchenCabinetUpperDouble", "upper_left", (-1.79, 2.06, 1.94), 2.03, wood)
        self.furniture_model("kitchenCabinetUpperDouble", "upper_right", (1.87, 2.06, 1.94), 2.03, wood)
        self.furniture_model("hoodLarge", "range_hood", (0.94, 1.92, 1.87), 2.115, {"metalDark": charcoal})
        accent = self.material("kitchen_teal", "318F88", 0.47)
        self.furniture_model("toaster", "toaster", (-1.35, 2.13, 0.95), 1.95,
                             {"metalMedium": accent, "metal": cream})
        self.furniture_model("kitchenCoffeeMachine", "coffee", (2.03, 1.98, 0.95), 1.55,
                             {"metalMedium": charcoal, "metal": alloy, "carpetWhite": cream})
        dining_wood = self.material("dining_honey_wood", "A46B46", 0.47)
        self.furniture_model("table", "dining_table", (1.08, -1.03, 0), 2.37, {"wood": dining_wood})
        for name, location, rotation in (
            ("front_chair", (1.54, -1.54, 0), 0),
            ("back_chair", (2.10, 0.49, 0), 180),
        ):
            self.furniture_model("chairCushion", name, location, 2.18,
                                 {"wood": dining_wood, "carpet": accent}, degrees=rotation)
        self.furniture_model(
            "plantSmall1", "table_plant", (2.06, -0.48, 0.774), 1.6,
            {"wood": cream, "woodDark": cream, "plant": self.material("leaf_green", "507242", 0.70)},
        )

    def lifting_cushion(self, location, size, material):
        """Model an open underside so the burger fits while the cushion is closed."""
        width, depth, height = size
        outer_x, outer_y = width / 2, depth / 2
        inner_x, inner_y = outer_x - 0.056, outer_y - 0.056
        corners = ((-1, -1), (1, -1), (1, 1), (-1, 1))
        vertices = []
        for x, y, z in (
            (outer_x, outer_y, 0),
            (outer_x, outer_y, height),
            (inner_x, inner_y, 0),
            (inner_x, inner_y, height - 0.066),
        ):
            vertices.extend((cx * x, cy * y, z) for cx, cy in corners)
        faces = [(4, 5, 6, 7), (15, 14, 13, 12)]
        for i in range(4):
            j = (i + 1) % 4
            faces.extend(((i, j, j + 4, i + 4), (j, i, i + 8, j + 8),
                          (j + 8, i + 8, i + 12, j + 12)))
        name = _object_name(self.room_id, "movable", "sofa_cushion")
        cushion = self.mesh(name, vertices, faces, material, self.furnishings)
        cushion.location = location
        self.bevel(cushion, 0.023)

    def living_room(self):
        self.room_shell(**SHELLS["living_room"])
        self.box("carpet", (0, -0.21, 0.008),
                 (6.83, 5.72, 0.029), self.carpet(), edge=0.010)
        navy = self.material("sofa_ink_blue", "164F8D", 0.61)
        seat = self.material("sofa_cobalt_seat", "1C62A8", 0.62)
        dark_metal = self.material("sofa_feet", "28394B", 0.48)
        self.furniture_model("loungeDesignSofa", "sofa", (-2.22, -0.77, 0.0225), 2.58,
                             {"carpetBlue": navy, "metal": dark_metal}, degrees=90)
        for tag, y in (("front", -0.13), ("back", 1.45)):
            self.box(f"sofa_{tag}_cushion", (-2.65, y, 0.718), (0.64, 0.75, 0.22), seat,
                     edge=0.024, collection=self.furnishings)
        self.lifting_cushion(OBJECTS["living_room"]["sofa_cushion"][0][1], (0.64, 0.77, 0.22), seat)

        walnut = self.material("tv_walnut", "7B4B34", 0.46)
        pull = self.material("tv_brass_pulls", "E2B66D", 0.35, 0.22)
        self.furniture_model(
            "cabinetTelevisionDoors", "tv_cabinet", (0.41, 2.13, 0.0225), 3.12,
            {"wood": walnut, "metal": pull},
            movers={"doorLeft": "tv_cabinet_door_left", "doorRight": "tv_cabinet_door_right"},
        )
        self.furniture_model("tableCoffee", "coffee_table", (-0.48, 0.95, 0.0225), 2.2,
                             {"wood": walnut, "woodDark": walnut}, degrees=90)
        bezel = self.material("television_bezel", "202B37", 0.40)
        screen = self.material("television_screen", "202E46", 0.25)
        self.furniture_model("televisionModern", "television", (1.66, 2.58, 0.990), 2.84,
                             {"metalDark": bezel, "metal": screen})

        shade = self.material("warm_cream_shade", "FFE8B1", 0.69)
        self.furniture_model("lampSquareFloor", "floor_lamp", (-3.10, 2.55, 0.023), 2.56,
                             {"lamp": shade, "metal": pull})
        sage = self.material("leaf_green", "507242", 0.70)
        terracotta = self.material("terracotta_pot", "A65339", 0.64)
        self.furniture_model("pottedPlant", "window_plant", (-0.22, 2.47, 0.023), 1.77,
                             {"wood": terracotta, "woodDark": walnut, "plant": sage})
        self.furniture_model("books", "tv_books", (2.52, 2.55, 0.99), 1.35, {})
        self.living_wall_art()

    def living_wall_art(self):
        """Block-colour print over the sofa leaves an uncluttered reaction backdrop."""
        frame = self.material("frame_mid_walnut", "6B4234", 0.52)
        paper = self.material("art_paper", "F6EACE", 0.67)
        blue = self.material("entry_print_blue", "5595C0", 0.7)
        green = self.material("entry_print_sage", "829A56", 0.7)
        self.box("sofa_art_frame", (-3.505, 0.63, 2.13), (0.062, 1.02, 0.77), frame, edge=0.012)
        self.box("sofa_art_mat", (-3.47, 0.63, 2.13), (0.016, 0.92, 0.67), paper)
        self.box("sofa_art_sky", (-3.458, 0.63, 2.22), (0.010, 0.65, 0.30), blue)
        self.box("sofa_art_ground", (-3.458, 0.63, 1.982), (0.010, 0.65, 0.175), green)

    def orient(self, obj, target):
        direction = self.Vector(target) - obj.location
        obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()

    def placements(self, scene, spec):
        for mark, value in spec["floor_marks"].items():
            obj = self.bpy.data.objects.new(value["object"], None)
            self.marks.objects.link(obj)
            obj.location = value["location"]
            obj.empty_display_type = "ARROWS"
            obj.empty_display_size = 0.20
            obj.rotation_euler.z = math.radians(value["facing_deg"])
            obj["mark"] = mark
            obj["facing_deg"] = value["facing_deg"]
        for slot, value in spec["slots"].items():
            obj = self.bpy.data.objects.new(value["object"], None)
            self.slots.objects.link(obj)
            obj.location = value["location"]
            obj.empty_display_type = "SPHERE"
            obj.empty_display_size = 0.095
            obj["slot"] = slot
            if "behind" in value:
                obj["behind"] = value["behind"]
        for camera, value in spec["cameras"].items():
            data = self.bpy.data.cameras.new(value["object"])
            data.lens = value["lens_mm"]
            data.sensor_width = value["sensor_width_mm"]
            data.sensor_fit = value["sensor_fit"]
            data.clip_start = 0.035
            data.dof.use_dof = False
            obj = self.bpy.data.objects.new(value["object"], data)
            self.cameras.objects.link(obj)
            obj.location = value["location"]
            self.orient(obj, value["target"])
            obj["target"] = value["target"]
            if "door" in value:
                obj["door"] = value["door"]
            if camera == "wide":
                scene.camera = obj
        for name, value in spec["objects"].items():
            for part in value["parts"]:
                obj = self.bpy.data.objects[part["object"]]
                offset = (obj.location - self.Vector(part["pivot"])).length
                if offset > PIVOT_TOLERANCE_M:
                    raise ValueError(f"{obj.name} origin {tuple(obj.location)} is {offset:.4f} m off its pivot")
                obj.location = part["pivot"]
                obj["house_object"] = name
                obj["default"] = value["states"][0]
                obj["states"] = part["transforms"]

    def area(self, label, location, target, power, size, colour, *, shadows=False):
        name = _object_name(self.room_id, "light", label)
        data = self.bpy.data.lights.new(name, "AREA")
        data.energy = power
        data.shape = "DISK"
        data.size = size
        data.color = colour
        data.use_shadow = shadows
        data.specular_factor = 0.15
        obj = self.bpy.data.objects.new(name, data)
        self.lights.objects.link(obj)
        obj.location = location
        self.orient(obj, target)

    def preview_lights(self, door_x, front):
        self.area("key", (-1.55, -3.87, 3.87), (0.25, 1.32, 0.25),
                  330, 4.3, (1.0, 0.97, 0.91))
        self.area("fill", (2.38, 3.76, 3.99), (-1.20, -1.92, 0.58),
                  240, 4.1, (0.91, 0.96, 1.0))
        self.area("overhead", (-0.28, 0.29, 2.96), (-0.28, 0.29, 0),
                  130, 3.55, (1.0, 0.97, 0.92), shadows=True)
        self.area("hall", (door_x, front - 0.71, 3.54), (door_x, front - 1.93, 0.79),
                  68, 2.1, (1.0, 0.93, 0.80))

    def build(self, manifest):
        for room, model in (("kitchen", self.kitchen), ("living_room", self.living_room)):
            spec = manifest["rooms"][room]
            scene = self.start_room(room, spec)
            model()
            self.preview_lights(SHELLS[room]["door_x"], SHELLS[room]["front"])
            origin = self.Vector(room_origin(room))
            for obj in scene.objects:
                obj.location -= origin
            self.placements(scene, spec)
        self.bpy.context.window.scene = self.scenes["kitchen"]
        self.bpy.data.scenes.remove(self.empty_scene)
        self.bpy.data.orphans_purge(do_recursive=True)

    def save(self, manifest, output):
        self.bpy.ops.wm.save_as_mainfile(filepath=str(output / manifest["blend"]), copy=True)
        for room, scene in self.scenes.items():
            spec = manifest["rooms"][room]
            self.bpy.context.window.scene = scene
            for camera, filename in spec["previews"].items():
                scene.camera = self.bpy.data.objects[spec["cameras"][camera]["object"]]
                scene.render.filepath = str(output / filename)
                self.bpy.ops.render.render(write_still=True)


def build_house(output: Path, furniture: Path, character: Path, hdri: Path) -> dict:
    """Build the standalone blend and four PNGs before publishing them together."""
    height = measure_character(character)
    manifest = make_manifest(height, uses_hdri=hdri.is_file())
    builder = HouseBuilder(furniture, hdri)
    builder.build(manifest)
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".house-", dir=output) as directory:
        staging = Path(directory)
        builder.save(manifest, staging)
        (staging / "manifest.json").write_text(
            json.dumps(manifest, indent=2, allow_nan=False) + "\n", encoding="utf-8",
        )
        for file in sorted(staging.iterdir()):
            file.replace(output / file.name)
    return manifest


def main(argv=None):
    if argv is None:
        argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--furniture", type=Path, default=FURNITURE)
    parser.add_argument("--character", type=Path, default=CHARACTER)
    parser.add_argument("--hdri", type=Path, default=HDRI)
    args = parser.parse_args(argv)
    manifest = build_house(args.output, args.furniture, args.character, args.hdri)
    scale = manifest["scale"]
    print(f"Built {args.output} at {scale['metres_per_stud']:.6f} m/stud "
          f"({scale['character_height_m']:g} m cast height).")


if __name__ == "__main__":
    main()
