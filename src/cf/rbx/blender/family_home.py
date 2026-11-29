"""Build the seven room packages from the read-only Family Home furniture library.

    PYTHONPATH=src blender -b --factory-startup --python-use-system-env --python-exit-code 1 \\
        --python src/cf/rbx/blender/family_home.py

The authoring plan uses house coordinates. Every published room and camera uses
metres relative to that room's floor centre. Neighbouring interiors appear
through the real apertures, including the leafless living room / bedroom opening.
"""

from __future__ import annotations

import json
import math

from cf.rbx import series_root
from cf.rbx.blender import house, look
from cf.rbx.blender.shots import contact_sheet
from cf.rbx.episode import (
    FAMILY_HOME_DOORS,
    FAMILY_HOME_MARKS,
    FAMILY_HOME_OBJECTS,
    SETS,
)
from cf.rbx.plan import SENSOR_MM

ROOMS = SETS["family_home"]
SIZE = (1920, 1080)
WALL_TOLERANCE = 0.001
DOOR_HEIGHT = 2.48
DOOR_IDS = {
    "Lounge passage": "lounge_passage",
    "Lil door": "lil_door",
    "Kitchen door": "kitchen_door",
    "Mom": "mom_door",
    "Big": "big_door",
    "Dad": "dad_door",
    "TV room opening": "tv_room_opening",
    "Front door": "front_door",
    "Bath": "bath_door",
}
BACKDROPS = ("bath",)
WINDOW_OUT = {"kitchen": ((-0.6, 10.9, 2.15), (0.36, 5.58, 0.85), 28)}
FACADE = ("F1BC76", "FFF0D9", "B5532F")

MARKS = {
    "living": {
        "keepaway": (0.59, -0.57, 225),
        "sofa_arm": (-2.48, -2.94, 45),
        "sofa": (-2.72, -2.04, 270),
        "rug": (-0.63, -1.76, 315),
        "living_switch": (3.50, -1.70, 270),
    },
    "lil": {"desk": (1.19, 2.12, 0), "arrives": (1.48, 1.34, 180), "lil_switch": (3.50, 2.05, 270)},
    "hall": {},
    "kitchen": {
        "sink": (-1.24, 7.06, 0),
        "seat_big": (-0.22, 4.78, 0),
        "seat_lil": (0.92, 4.78, 0),
        "seat_mom": (-0.22, 6.38, 180),
        "seat_dad": (0.92, 6.38, 180),
    },
    "mom": {"easel": (7.22, -1.19, 320), "window": (9.55, -1.12, 270), "center": (8.3, -2.42, 180)},
    "big": {"desk_chair": (7.88, 2.67, 0), "hoop": (9.19, 3.14, 340), "center": (8.63, 1.92, 180)},
    "dad": {"turntable": (8.39, 7.29, 0), "deck_side": (7.87, 7.32, 320), "center": (8.42, 6.22, 180)},
}
SLOTS = {
    "living": {"tv_cabinet_top": (-1.46, -0.37, 0.514)},
    "lil": {"desk_top": (1.47, 2.76, 0.80)},
    "hall": {"shoe_bench_top": (4.48, -0.47, 0.664)},
    "kitchen": {
        "place_big": (-0.22, 5.27, 0.77),
        "place_lil": (0.92, 5.27, 0.77),
        "place_mom": (-0.22, 5.89, 0.77),
        "place_dad": (0.92, 5.89, 0.77),
        "table_center": (0.36, 5.58, 0.77),
        "sink_counter": (-1.98, 7.82, 0.933333),
        "counter_top": (-0.45, 7.83, 0.933333),
    },
    "mom": {"drawing_table_top": (7.49, -0.69, 0.76)},
    "big": {"desk_top": (8.42, 3.79, 0.79), "hoop_rim": (9.52, 4.10, 1.70)},
    "dad": {"listening_desk_top": (7.52, 7.80, 0.78), "lp": (8.402, 7.92, 0.856)},
}
PAINT = {
    "living": ("DC602A", "E7C597"),
    "lil": ("197F98", "EDCC91"),
    "kitchen": ("F1BC76", "DFB786"),
    "hall": ("DF9B5A", "F88C49"),
    "mom": ("D66548", "EDBA91"),
    "big": ("2E6B9F", "B0C5C9"),
    "dad": ("367E71", "CAB88F"),
    "bath": ("8FC3C9", "E4EEEE"),
}
SWITCHES = {"lil": {"lil_switch": (3.924, 2.05, 0.82)}, "living": {"living_switch": (3.924, -1.70, 0.82)}}
FOOTPRINTS = {
    "living": ("Lounge sofa", "Corner plant", "Media cabinet"),
    "lil": ("Bed", "Bookcase", "Desk top", "Desk chair", "Lil wardrobe"),
    "kitchen": (
        "Fridge",
        "kitchenCabinetDrawer",
        "kitchenCabinetDrawer.001",
        "kitchenSink",
        "kitchenStoveElectric",
        "Dining table",
        "Dining chair",
        "Dining chair.001",
        "Dining chair.002",
        "Dining chair.003",
    ),
    "hall": ("Shoe bench", "Coat hooks"),
    "mom": ("Mom bed", "Nightstand", "Drawing table", "Reading chair", "Mom wardrobe"),
    "big": ("Big bed", "Desk", "Desk chair.001", "Big wardrobe"),
    "dad": ("Dad bed", "Listening desk", "Armchair", "Dad wardrobe"),
}

CREDITS = {
    "ps5": ("ps5.glb", "PS5", "rtql8d", "ps5-d788de3735964151a3e24fd59c0f1956"),
    "dualsense": (
        "dualsense-controller.glb",
        "PS5 CONTROLLER",
        "Tetra",
        "ps5-controller-fe65419ef48140fb838a099cf42f886d",
    ),
    "handheld": (
        "steam-deck.glb",
        "Steam Deck console",
        "wallmasterr",
        "steam-deck-console-46e0c05675a7442dbe73f261436e6819",
    ),
}


def door_normal(bounds, centre):
    """Return the unit normal from the aperture plane into this room."""
    x, y = centre
    x0, y0, x1, y1 = bounds
    for distance, normal in (
        (x - x0, [1, 0, 0]),
        (x - x1, [-1, 0, 0]),
        (y - y0, [0, 1, 0]),
        (y - y1, [0, -1, 0]),
    ):
        if abs(distance) < WALL_TOLERANCE:
            return normal
    raise ValueError(f"Door centre {centre} is off the walls of room {bounds}")


def landscape_picture():
    if hasattr(look, "preset"):
        return look.preset("landscape")
    return {"resolution": list(SIZE), "sensor_fit": "VERTICAL", "sensor_mm": SENSOR_MM}


def rounded(point):
    return [round(float(v), 6) for v in point]


def new_empty(collection, name, location):
    import bpy

    obj = bpy.data.objects.new(name, None)
    obj.location = location
    obj.empty_display_size = 0.10
    collection.objects.link(obj)
    return obj


def mesh_bounds(root):
    from mathutils import Vector

    corners = [
        obj.matrix_world @ Vector(p)
        for obj in [root, *root.children_recursive]
        if obj.type == "MESH"
        for p in obj.bound_box
    ]
    return [rounded(f(p[i] for p in corners) for i in range(3)) for f in (min, max)]


def furniture_outline(root):
    """Conservative room-floor polygon including the model's rotated overhangs."""
    from mathutils.geometry import convex_hull_2d

    points = [
        (obj.matrix_world @ vertex.co).xy
        for obj in [root, *root.children_recursive]
        if obj.type == "MESH"
        for vertex in obj.data.vertices
    ]
    return [rounded(points[i]) for i in convex_hull_2d(points)]


class FamilyHome(house.HouseBuilder):
    def __init__(self, source, output):
        """Append the source datablocks to a temporary scene in the new file."""
        super().__init__(house.FURNITURE, house.HDRI)
        self.output = output
        self.picture = landscape_picture()
        self.layout = json.loads((source / "layout.json").read_text(encoding="utf-8"))
        with self.bpy.data.libraries.load(str(source / "Family Home.blend"), link=False) as (_, data):
            data.collections = [r.title() for r in ROOMS + BACKDROPS] + ["Doors", "Structure"]
        self.source = {c.name: c for c in data.collections}
        for c in self.source.values():
            self.empty_scene.collection.children.link(c)
        self.bpy.context.view_layer.update()
        self.centres = {}
        for room in ROOMS + BACKDROPS:
            x0, y0, x1, y1 = self.layout["rooms"][room.title()]
            self.centres[room] = self.Vector(((x0 + x1) / 2, (y0 + y1) / 2, 0))
        self.specs = {}
        self.interiors = {}
        self.roots = {}
        self.door_data = {DOOR_IDS[d["name"]]: d for d in self.layout["doors"] if d["name"] in DOOR_IDS}
        self.wood = self.wood_floor()
        self.blue_carpet = self.carpet()
        self.wallpaper = self.striped_wall("X")
        self.ivory = self.material("ivory_trim", "FFF0D9")
        self.ceiling = self.material("daylight_white_ceiling", "FFF9F2", 0.75)
        ceiling_shader = self.ceiling.node_tree.nodes["Principled BSDF"]
        ceiling_shader.inputs["Emission Color"].default_value = self.ceiling.diffuse_color
        ceiling_shader.inputs["Emission Strength"].default_value = 0.81
        self.cloth = self.material("net_cord", "FFEDD1", 0.78)
        self.black = self.placeholder()

    def local(self, point):
        return rounded(self.Vector(point) - self.centres[self.room_id])

    def placeholder(self):
        image = self.bpy.data.images.new("Family Home screen off", width=16, height=16, alpha=False)
        image.generated_color = (0, 0, 0, 1)
        image.filepath_raw = str(self.output / "black.png")
        image.file_format = "PNG"
        image.save()
        image.pack()
        return image

    def duplicate(self, source, collection, parent=None):
        """Preserve every model's local scale, material, modifier and parent inverse."""
        obj = source.copy()
        obj.name = f"{self.name}.{source.name}"
        collection.objects.link(obj)
        obj.parent = parent
        if parent is None:
            obj.matrix_world = self.Matrix.Translation(-self.centres[self.room_id]) @ source.matrix_world
        for child in source.children:
            self.duplicate(child, collection, obj)
        return obj

    def wall(self, axis, edge, sign, low, high, holes, paint, lower):
        """Build a wall from solid spans between door and window apertures."""
        room = self.room_id

        def board(label, a, b, bottom, top, depth, inset, mat):
            if b - a < 0.001 or top - bottom < 0.001:
                return
            along = (a + b) / 2
            cross = edge + sign * inset
            xy = (along, cross) if axis == 0 else (cross, along)
            dims = (b - a, depth) if axis == 0 else (depth, b - a)
            self.box(
                label,
                self.local((*xy, (bottom + top) / 2)),
                (*dims, top - bottom),
                mat,
                collection=self.architecture,
                name=f"{self.name}.wall.{label}",
            )

        def section(a, b, bottom, top):
            board("paint", a, b, bottom, top, 0.07, 0.035, paint)
            if bottom == 0:
                board("skirting", a, b, 0, 0.12, 0.035, 0.081, self.ivory)
                if room == "hall":
                    board("panelling", a, b, 0.12, min(0.95, top), 0.016, 0.079, lower)
                    board("chair_rail", a, b, 0.93, min(0.985, top), 0.032, 0.089, self.ivory)
            if top == 3.4:
                board("cornice", a, b, 3.28, 3.36, 0.034, 0.08, self.ivory)

        cursor = low
        for a, b, z0, z1, kind in sorted(holes):
            section(cursor, a, 0, 3.4)
            if z0:
                section(a, b, 0, z0)
            section(a, b, z1, 3.4)
            if kind == "door":
                for jamb in (a, b):
                    board("jamb", jamb - 0.042, jamb + 0.042, 0, z1, 0.105, 0.056, self.ivory)
                board("lintel", a - 0.084, b + 0.084, z1 - 0.035, z1 + 0.075, 0.105, 0.056, self.ivory)
            cursor = b
        section(cursor, high, 0, 3.4)

    def shell(self, room, bounds, doors):
        """Apply accent and side paint, keeping the source window panes, sashes and sills.

        The look preset finds the pane materials by their window_exterior names.
        """
        x0, y0, x1, y1 = bounds
        width, depth = x1 - x0, y1 - y0
        self.box(
            "floor",
            (0, 0, -0.05),
            (width, depth, 0.1),
            self.blue_carpet if room == "lil" else self.wood,
            collection=self.architecture,
            name=f"{self.name}.floor",
        )
        self.box(
            "ceiling",
            (0, 0, 3.46),
            (width, depth, 0.12),
            self.ceiling,
            collection=self.architecture,
            name=f"{self.name}.ceiling",
        )
        windows = []
        for obj in self.source["Structure"].objects:
            if not obj.name.startswith(room.title() + " ") or "window" not in obj.name:
                continue
            if any(s in obj.name for s in (" daylight", " sash", " sill")):
                self.duplicate(obj, self.architecture)
            if obj.name.endswith("window daylight"):
                material = obj.active_material
                if "window_exterior" not in material.name:
                    material.name = f"{self.name}.window_exterior"
                windows.append(mesh_bounds(obj))
        accent, side = (self.material("paint_" + hexcode, hexcode, 0.72) for hexcode in PAINT[room])
        if room == "hall":
            side_shader = side.node_tree.nodes["Principled BSDF"]
            side_shader.inputs["Emission Color"].default_value = side.diffuse_color
            side_shader.inputs["Emission Strength"].default_value = 0.14
        lower = self.material("hall_panelling", "327971")
        for axis, edge, sign, lo, hi in [
            (0, y0, 1, x0, x1),
            (0, y1, -1, x0, x1),
            (1, x0, 1, y0, y1),
            (1, x1, -1, y0, y1),
        ]:
            holes = []
            for d in doors.values():
                x, y = d["center"]
                if abs((x, y)[1 - axis] - edge) < WALL_TOLERANCE:
                    centre, half = (x, y)[axis], d["width"] / 2
                    holes.append((centre - half, centre + half, 0, DOOR_HEIGHT, "door"))
            for start, end in windows:
                if abs(start[1 - axis] - edge) < 0.001 and abs(end[1 - axis] - edge) < 0.001:
                    holes.append((start[axis], end[axis], start[2], end[2], "window"))
            rear = axis == 0 and sign == -1
            paint = self.wallpaper if room == "living" and rear else accent if rear else side
            self.wall(axis, edge, sign, lo, hi, holes, paint, lower)

    def house_finishes(self, room):
        """Fit the backsplash below the kitchen window and hang framed prints in the lounge and hall."""
        if room == "kitchen":
            tile = self.tile_backsplash()
            for a, b, top in [(-3.85, -2.42, 1.54), (-2.42, 0.42, 1.075), (0.42, 1.37, 1.54)]:
                self.box(
                    "backsplash",
                    self.local(((a + b) / 2, 8.512, (0.93 + top) / 2)),
                    (b - a, 0.022, top - 0.93),
                    tile,
                    collection=self.architecture,
                    name=self.name + ".backsplash",
                )
        if room not in ("living", "hall"):
            return
        centre = self.Vector(self.local((-3.90, -2.09, 1.91) if room == "living" else (5.90, 3.37, 1.91)))
        right = self.Vector((0, -1, 0))
        normal = self.Vector((1, 0, 0) if room == "living" else (-1, 0, 0))
        up = self.Vector((0, 0, 1))
        scale = 1.24 if room == "living" else 0.83

        def layer(label, outline, depth, mat):
            verts = [centre + scale * (x * right + z * up) + depth * normal for x, z in outline]
            self.mesh(self.name + ".print." + label, verts, [tuple(range(len(verts)))], mat, self.architecture)

        def rectangle(w, h):
            return [(-w, -h), (w, -h), (w, h), (-w, h)]

        layer("frame", rectangle(0.56, 0.39), 0, self.material("maple_frame", "74432F"))
        layer("mat", rectangle(0.53, 0.36), 0.004, self.ivory)
        layer("sky", rectangle(0.46, 0.29), 0.006, self.material("print_sky", "49889B"))
        layer(
            "sun",
            [
                (0.22 + 0.087 * math.cos(i * math.tau / 32), 0.13 + 0.087 * math.sin(i * math.tau / 32))
                for i in range(32)
            ],
            0.008,
            self.material("print_sun", "FFBF58"),
        )
        layer(
            "hills",
            [
                (-0.46, -0.29),
                (0.46, -0.29),
                (0.46, -0.05),
                (0.18, 0.03),
                (-0.02, -0.065),
                (-0.24, 0.10),
                (-0.46, -0.01),
            ],
            0.010,
            self.material("print_hills", "32695A"),
        )
        layer(
            "foreground",
            [(-0.46, -0.29), (0.46, -0.29), (0.46, -0.09), (0.25, -0.06), (-0.15, -0.16), (-0.46, -0.09)],
            0.012,
            self.material("print_foreground", "E3995C"),
        )

    def switches(self, room):
        """Hang a light switch plate on the wall beside the door, at Lil's reach, for each switch mark."""
        toggle = self.material("switch_toggle", "D9CFC0")
        for mark, (x, y, z) in SWITCHES.get(room, {}).items():
            centre = self.local((x, y, z))
            self.box("switch", centre, (0.012, 0.08, 0.12), self.ivory, collection=self.architecture,
                     name=f"{self.name}.switch.{mark}")
            self.box("toggle", self.local((x - 0.012, y, z)), (0.014, 0.022, 0.04), toggle,
                     collection=self.architecture, name=f"{self.name}.switch.{mark}.toggle")
            self.spec["switches"][mark] = {"object": f"{self.name}.switch.{mark}", "centre": centre}

    def screen(self, name, bottom_left, width, height):
        x, y, z = self.local(bottom_left)
        mat = self.material(self.room_id + "_" + name + "_screen", "101010")
        nodes, links = mat.node_tree.nodes, mat.node_tree.links
        tex = nodes.new("ShaderNodeTexImage")
        tex.image = self.black
        emit = nodes.new("ShaderNodeEmission")
        links.new(tex.outputs["Color"], emit.inputs["Color"])
        links.new(emit.outputs[0], nodes.get("Material Output").inputs["Surface"])
        vertices = [(x, y, z), (x + width, y, z), (x + width, y, z + height), (x, y, z + height)]
        obj = self.mesh(f"{self.name}.screen.{name}", vertices, [(0, 1, 2, 3)], mat, self.furnishings)
        uv = obj.data.uv_layers.new(name="UVMap")
        for point, coord in zip(uv.data, [(0, 0), (1, 0), (1, 1), (0, 1)]):
            point.uv = coord
        self.spec["screens"][name] = {
            "object": obj.name,
            "uv_bounds": [0, 0, 1, 1],
            "default": "black.png",
            "centre": rounded((x + width / 2, y, z + height / 2)),
            "size": [width, height],
            "normal": rounded(obj.data.polygons[0].normal),
        }

    def movable(self, name, position, states, rotations, children):
        """Parent each child, as modelled, to the pivot at angle zero, then turn the pivot to the rest state.

        The children are modelled at the pose of rotation [0, 0, 0], so a state's rotation is relative to it.
        """
        pos = self.local(position)
        pivot = new_empty(self.furnishings, f"{self.name}.movable.{name}", pos)
        self.bpy.context.view_layer.update()
        for child in children:
            world = child.matrix_world.copy()
            child.parent = pivot
            child.matrix_world = world
        pivot.rotation_euler = [math.radians(a) for a in rotations[0]]
        self.bpy.context.view_layer.update()
        transforms = {s: {"location": pos, "rotation_deg": rotation} for s, rotation in zip(states, rotations)}
        self.spec["objects"][name] = {
            "door": name in self.door_data,
            "states": list(states),
            "parts": [{"object": pivot.name, "pivot": pos, "transforms": transforms}],
        }
        return pivot

    def net(self):
        """Two crossing runs of cord taper from the hoop to its free lower edge."""
        curve = self.bpy.data.curves.new("Basket net", "CURVE")
        curve.dimensions, curve.bevel_depth, curve.bevel_resolution = "3D", 0.005, 2
        for i in range(12):
            for spin in (-1, 1):
                spline = curve.splines.new("POLY")
                spline.points.add(3)
                for j, pt in enumerate(spline.points):
                    angle = 2 * math.pi * (i + spin * j * 0.5) / 12
                    r = 0.155 - 0.016 * j
                    pt.co = (r * math.cos(angle), r * math.sin(angle), -0.079 * j, 1)
        obj = self.bpy.data.objects.new(f"{self.name}.net", curve)
        curve.materials.append(self.cloth)
        self.furnishings.objects.link(obj)
        obj.location = self.local((9.52, 4.1, 1.70))
        return obj

    def furnish(self, room):
        """Place the source furniture and clear the dining table's centre for the serving slot.

        The source living collection also holds the monitor face and HDMI lead belonging to Lil's desk.
        """
        items = {}
        sources = list(self.source[room.title()].objects)
        lil_details = {"Desk HDMI", "Bedroom picture"}
        if room == "lil":
            sources += [self.source["Living"].objects[n] for n in sorted(lil_details)]
        for src in sources:
            if src.parent or src.type == "LIGHT" or src.name.endswith(" floor") or src.name.startswith("Skirting"):
                continue
            if room == "living" and src.name in lil_details | {"Living room TV picture"}:
                continue
            if room == "lil" and src.name == "Teddy on bed":
                continue
            if room == "mom" and src.name.startswith("Landscape study"):
                continue
            items[src.name] = self.duplicate(src, self.furnishings)
        if room == "kitchen":
            items["Dining plant"].location.x += 0.71
        self.bpy.context.view_layer.update()
        for name in FOOTPRINTS[room]:
            self.spec["footprints"][name] = furniture_outline(items[name])
        if room == "living":
            self.screen("tv", (-1.546, -0.172, 0.674), 1.432, 0.810)
        if room == "mom":
            self.screen("canvas", (7.514, -0.512, 0.96), 0.532, 0.40)
        if room == "big":
            self.movable(
                "desk_chair",
                (7.88, 3.09, 0),
                FAMILY_HOME_OBJECTS[room]["desk_chair"],
                [[0, 0, 0], [0, 0, 360]],
                [items["Desk chair.001"]],
            )
            self.movable(
                "hoop_net",
                (9.52, 4.1, 1.70),
                FAMILY_HOME_OBJECTS[room]["hoop_net"],
                [[0, 0, 0], [28, 0, 0]],
                [self.net()],
            )
        if room == "dad":
            self.movable(
                "lp",
                (8.33, 7.92, 0.85),
                FAMILY_HOME_OBJECTS[room]["lp"],
                [[0, 0, 0], [0, 0, 360]],
                [items["LP"], items["Record label"]],
            )

    def anchors(self, room, doors):
        """Convert plan marks (x, y, heading) to room coordinates and face each doorway mark into its room."""
        for mark in FAMILY_HOME_MARKS[room]:
            if mark in doors:
                x, y = doors[mark]["center"]
                nx, ny, _ = self.spec["doors"][mark]["aperture"]["normal"]
                x += 0.20 * nx
                y += 0.20 * ny
                facing = int(math.degrees(math.atan2(-nx, ny))) % 360
            else:
                x, y, facing = MARKS[room][mark]
            pos = self.local((x, y, 0))
            obj = new_empty(self.marks, f"{self.name}.mark.{mark}", pos)
            obj.rotation_euler.z = math.radians(facing)
            self.spec["floor_marks"][mark] = {"object": obj.name, "location": pos, "facing_deg": facing}
        for slot, point in SLOTS.get(room, {}).items():
            pos = self.local(point)
            obj = new_empty(self.slots, f"{self.name}.slot.{slot}", pos)
            self.spec["slots"][slot] = {"object": obj.name, "location": pos}
            if room == "dad" and slot == "lp":
                part = self.spec["objects"]["lp"]["parts"][0]
                obj.parent = self.bpy.data.objects[part["object"]]
                obj.location = self.Vector(pos) - obj.parent.location

    def cameras_for(self, room, doors):
        """Frame the rug, sofa arm, cabinet and adjoining bedroom in the living wide.

        Subject-free presets use the room focus mark. Doorway cameras face each portal from inside the room.
        """
        bounds = self.spec["bounds"]
        wide, target = [self.local(point) for point in self.layout["cameras"][room.title()][0]]
        landscape_wides = {
            "hall": ((0, -5.48, 1.54), (0.03, 5.9, 1.29), 63),
            "living": ((1.90, -2.12, 1.55), (-0.78, 0.95, 0.90), 35),
            "lil": ((-2.25, -1.58, 1.55), (0.35, 0.44, 0.81), 32),
            "kitchen": ((2.55, -2.17, 1.68), (-0.48, 0.27, 0.86), 33),
        }
        placements = {"wide": landscape_wides.get(room, (wide, target, 37))}
        focus_mark = {
            "living": "keepaway",
            "lil": "desk",
            "kitchen": "sink",
            "hall": "big_door",
            "mom": "easel",
            "big": "desk_chair",
            "dad": "turntable",
        }[room]
        fx, fy, _ = self.spec["floor_marks"][focus_mark]["location"]
        fx = min(max(fx, bounds[0] + 0.5), bounds[2] - 0.5)
        fy = min(max(fy, bounds[1] + 1.2), bounds[3] - 0.5)
        placements.update(
            {
                "floor": ((fx - 0.24, fy - 1.05, 0.15), (fx, fy, 0.60), 32),
                "face_xcu": ((fx, fy - 0.72, 1.48), (fx, fy, 1.48), 55),
                "ots": ((fx + 0.24, fy - 1.13, 1.60), (fx, fy + 0.32, 1.22), 42),
                "pov_hands": ((fx, fy - 0.36, 1.46), (fx, fy + 0.31, 0.88), 34),
            }
        )
        for name in doors:
            if name not in FAMILY_HOME_DOORS:
                continue
            aperture = self.spec["doors"][name]["aperture"]
            x, y, _ = aperture["centre"]
            nx, ny, _ = aperture["normal"]
            loc = (x + nx * min(2.6, bounds[2] * 1.65), y + ny * min(2.6, bounds[3] * 1.65), 1.51)
            preset = "doorway" if "doorway" not in placements else "doorway_" + name
            placements[preset] = (loc, (x, y, 1.22), 32)
            self.spec["doorways"][name] = preset
        for name, (pos, target, lens) in placements.items():
            data = self.bpy.data.cameras.new(f"{self.name}.{name}")
            data.sensor_fit = self.picture["sensor_fit"]
            data.sensor_width = data.sensor_height = self.picture["sensor_mm"]
            data.lens = lens
            obj = self.bpy.data.objects.new(f"{self.name}.camera.{name}", data)
            self.cameras.objects.link(obj)
            obj.location = pos
            obj.rotation_euler = (self.Vector(target) - self.Vector(pos)).to_track_quat("-Z", "Y").to_euler()
            spec = {
                "object": obj.name,
                "location": rounded(pos),
                "target": rounded(target),
                "lens_mm": lens,
                "sensor_width_mm": data.sensor_width,
                "sensor_fit": data.sensor_fit,
            }
            self.spec["cameras"][name] = spec
            if name == "wide":
                self.scenes[room].camera = obj
        for name, preset in self.spec["doorways"].items():
            self.spec["cameras"][preset]["door"] = name

    def window_out(self, room):
        """Dress the outside of the room's window and place the window_out camera on the garden side.

        The exterior wall, casing, sill, eave and lawn sit in their own collection under the room, so only this
        room's scene holds them; they stand 1 cm clear of the house and cast no shadows, so every inside view
        renders as before, the window's daylight plane in front of them. The camera's entry names that plane
        under ``hide``, for the builder to hide in its shots."""
        pos, target, lens = WINDOW_OUT[room]
        daylight = next(obj for obj in self.architecture.objects if obj.name.endswith("window daylight"))
        (x0, y, z0), (x1, _, z1) = mesh_bounds(daylight)
        y += 0.01
        outside = self.collection(self.name + ".exterior", self.roots[room])
        wall, trim, roof = FACADE
        paint = self.material("exterior_facade", wall, 0.6)
        shader = paint.node_tree.nodes["Principled BSDF"]
        shader.inputs["Emission Color"].default_value = paint.diffuse_color
        shader.inputs["Emission Strength"].default_value = 0.45
        casing = self.material("exterior_trim", trim, 0.48)
        bounds = self.spec["bounds"]

        def slab(label, a, b, mat):
            obj = self.box(label, [(p + q) / 2 for p, q in zip(a, b)], [abs(q - p) for p, q in zip(a, b)], mat,
                           collection=outside, name=f"{self.name}.exterior.{label}")
            obj.visible_shadow = False

        left, right, top = bounds[0] - 0.13, bounds[2], 3.75
        slab("wall_left", (left, y, 0), (x0, y + 0.12, top), paint)
        slab("wall_right", (x1, y, 0), (right, y + 0.12, top), paint)
        slab("wall_below", (x0, y, 0), (x1, y + 0.12, z0), paint)
        slab("wall_above", (x0, y, z1), (x1, y + 0.12, top), paint)
        slab("side_wall", (left, bounds[1], 0), (left + 0.12, y + 0.12, top), paint)
        for x in (x0, x1):
            slab("casing_side", (x - 0.06, y + 0.12, z0 - 0.04), (x + 0.06, y + 0.2, z1 + 0.06), casing)
        slab("casing_head", (x0 - 0.12, y + 0.12, z1), (x1 + 0.12, y + 0.22, z1 + 0.12), casing)
        slab("sill", (x0 - 0.16, y + 0.12, z0 - 0.08), (x1 + 0.16, y + 0.34, z0), casing)
        slab("eave", (left - 0.3, y, top), (right, y + 0.7, top + 0.16), self.material("exterior_roof", roof, 0.6))
        slab("lawn", (left - 8, y + 0.12, -0.3), (right + 4, y + 9, 0.0), self.material("exterior_lawn", "63B548", 0.85))
        slab("flower_bed", (x0, y + 0.12, 0), (x1, y + 0.7, 0.14), self.material("exterior_soil", "6E4A33", 0.9))
        for i in range(8):
            colour = ("F05A7E", "FFD23F", "FFFFFF", "B46BF0")[i % 4]
            x = x0 + 0.2 + i * (x1 - x0 - 0.4) / 7
            slab(f"flower_{i}", (x - 0.09, y + 0.32, 0.14), (x + 0.09, y + 0.5, 0.32),
                 self.material("exterior_flower_" + colour, colour, 0.6))
        location, aim = self.local(pos), self.local(target)
        data = self.bpy.data.cameras.new(f"{self.name}.window_out")
        data.sensor_fit = self.picture["sensor_fit"]
        data.sensor_width = data.sensor_height = self.picture["sensor_mm"]
        data.lens = lens
        obj = self.bpy.data.objects.new(f"{self.name}.camera.window_out", data)
        self.cameras.objects.link(obj)
        obj.location = location
        obj.rotation_euler = (self.Vector(aim) - self.Vector(location)).to_track_quat("-Z", "Y").to_euler()
        self.spec["cameras"]["window_out"] = {
            "object": obj.name,
            "location": location,
            "target": aim,
            "lens_mm": lens,
            "sensor_width_mm": data.sensor_width,
            "sensor_fit": data.sensor_fit,
            "hide": [daylight.name],
        }
        self.spec["previews"]["window_out"] = f"previews/{room}_window_out.png"

    def door_leaves(self, room, room_doors):
        """Give the active room its own copy of each physical leaf visible from either side."""
        source = self.source["Doors"]
        self.furnishings = self.collection(self.name + ".leaves", self.roots[room])
        for name, door in self.door_data.items():
            if not door.get("hinge"):
                continue
            src = source.objects[door["hinge"]]
            leaf = self.duplicate(src, self.furnishings)
            if name not in room_doors:
                continue
            closed = src["closed_z_deg"]
            opened = src["open_z_deg"]
            if name == "front_door":
                states = ("closed", "open")
                angles = (0, -90)
            else:
                states = FAMILY_HOME_OBJECTS[room][name]
                angles = tuple(0 if state == "open" else closed - opened for state in states)
            self.movable(name, src.matrix_world.translation, states, [[0, 0, a] for a in angles], [leaf])

    def backdrop(self, room):
        """Build an interior that is no episode room, only seen through a door from the rooms: the bath behind
        the hall's bath_door. It has walls, floor, ceiling and the source furniture, and no marks or cameras."""
        self.room_id = room
        self.name = f"family_home.{room}"
        interior = self.interiors[room] = self.bpy.data.collections.new(self.name + ".interior")
        self.architecture = self.collection(self.name + ".architecture", interior)
        self.furnishings = self.collection(self.name + ".furnishings", interior)
        bounds = self.layout["rooms"][room.title()]
        doors = {name: d for name, d in self.door_data.items() if room.title() in d["rooms"]}
        self.shell(room, bounds, doors)
        for src in self.source[room.title()].objects:
            if src.parent or src.type == "LIGHT" or src.name.endswith(" floor"):
                continue
            self.duplicate(src, self.furnishings)

    def build_room(self, room):
        """Build a room in daylight with key, fill, saturation, exposure and bloom from the look preset."""
        self.room_id = room
        self.name = f"family_home.{room}"
        scene = self.bpy.data.scenes.new(self.name)
        self.bpy.context.window.scene = scene
        scene.unit_settings.system = "METRIC"
        self.scenes[room] = scene
        root = self.roots[room] = self.collection(self.name, scene.collection)
        interior = self.interiors[room] = self.collection(self.name + ".interior", root)
        self.architecture = self.collection(self.name + ".architecture", interior)
        self.furnishings = self.collection(self.name + ".furnishings", interior)
        self.cameras = self.collection(self.name + ".cameras", root)
        self.marks = self.collection(self.name + ".marks", root)
        self.slots = self.collection(self.name + ".slots", root)
        bounds = self.layout["rooms"][room.title()]
        width, depth = bounds[2] - bounds[0], bounds[3] - bounds[1]
        self.spec = self.specs[room] = {
            "status": "built",
            "scene": scene.name,
            "collection": root.name,
            "bounds": rounded((-width / 2, -depth / 2, width / 2, depth / 2)),
            "plan_origin": rounded(self.centres[room]),
            "preview_lighting": self.name + ".preview_lights",
            "floor_marks": {},
            "slots": {},
            "footprints": {},
            "screens": {},
            "switches": {},
            "doors": {},
            "doorways": {},
            "objects": {},
            "cameras": {},
            "practicals": [],
            "previews": {"wide": f"previews/{room}_wide.png"},
        }
        doors = {name: d for name, d in self.door_data.items() if room.title() in d["rooms"]}
        for name, door in doors.items():
            pair = [r.lower() for r in door["rooms"]]
            self.spec["doors"][name] = {
                "rooms": pair,
                "marks": {r: name for r in pair if name in FAMILY_HOME_MARKS.get(r, ())},
                "aperture": {
                    "centre": self.local((*door["center"], DOOR_HEIGHT / 2)),
                    "width": door["width"],
                    "height": DOOR_HEIGHT,
                    "normal": door_normal(bounds, door["center"]),
                },
            }
        self.shell(room, bounds, doors)
        self.house_finishes(room)
        self.switches(room)
        self.furnish(room)
        self.anchors(room, doors)
        self.door_leaves(room, doors)
        self.cameras_for(room, doors)
        if room in WINDOW_OUT:
            self.window_out(room)
        practicals = []
        for src in self.source[room.title()].objects:
            if src.type == "LIGHT" and "practical" in src.name.lower():
                obj = self.duplicate(src, root)
                practicals.append(obj)
                self.spec["practicals"].append(obj.name)
        scene.world = self.bpy.data.worlds.new(self.name + ".world")
        self.spec["world"] = scene.world.name
        scene.world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.26, 0.31, 0.38, 1)
        look.apply_look(scene, "day", None, aspect="landscape", practicals=practicals)
        scene.render.resolution_x, scene.render.resolution_y = self.picture["resolution"]
        scene.render.image_settings.file_format = "PNG"
        light_collection = self.collection(self.spec["preview_lighting"], scene.collection)
        for obj in list(scene.collection.objects):
            if obj.type == "LIGHT":
                light_collection.objects.link(obj)
                scene.collection.objects.unlink(obj)

    def package(self):
        """Instance adjoining interiors so the active room owns its marks, slots, cameras and pivots.

        Remove the temporary source scene and its unused data before saving the package.
        """
        for room in ROOMS:
            self.build_room(room)
        for room in BACKDROPS:
            self.backdrop(room)
        for room in ROOMS:
            adjacent = self.collection(f"family_home.{room}.surroundings", self.roots[room])
            for other in ROOMS + BACKDROPS:
                if other == room:
                    continue
                obj = new_empty(adjacent, f"{room}.view_into.{other}", self.centres[other] - self.centres[room])
                obj.instance_type = "COLLECTION"
                obj.instance_collection = self.interiors[other]
        self.bpy.context.window.scene = self.scenes["living"]
        self.bpy.data.scenes.remove(self.empty_scene)
        self.bpy.data.orphans_purge(do_recursive=True)
        self.bpy.context.preferences.filepaths.save_version = 0
        self.bpy.ops.wm.save_as_mainfile(filepath=str(self.output / "family_home.blend"))
        template = house.make_manifest(house.GLB_HEIGHT)
        sources = {
            "furniture": template["sources"]["furniture"],
            "window_exteriors": {
                "name": "Family Home packed street view",
                "file": "channels/roblox-family/sets/family-home/source/street.jpg",
            },
            "rc_truck": {
                "name": "Lil Bro Files RC short course truck",
                "file": "videos/rbx-gta-vi/renders/v05/rc-short-course-truck.glb",
            },
        }
        for key, (file, name, author, url) in CREDITS.items():
            sources[key] = {
                "name": name,
                "file": "asset-library/downloads/lil-bro-files-gadgets/models/" + file,
                "author": author,
                "license": "CC-BY-4.0",
                "url": "https://sketchfab.com/3d-models/" + url,
            }
        manifest = {
            "schema": template["schema"],
            "set": "family_home",
            "blend": "family_home.blend",
            "coordinates": template["coordinates"],
            "scale": template["scale"],
            "picture_size": list(SIZE),
            "sources": sources,
            "rooms": self.specs,
        }
        (self.output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        return manifest

    def render_previews(self):
        """Render each room's preview cameras; the window_out preview hides what its camera entry lists."""
        paths = []
        for room, scene in self.scenes.items():
            self.bpy.context.window.scene = scene
            wide = scene.camera
            for preset, relative in self.specs[room]["previews"].items():
                camera = self.specs[room]["cameras"][preset]
                scene.camera = self.bpy.data.objects[camera["object"]]
                hidden = [self.bpy.data.objects[name] for name in camera.get("hide", ())]
                for obj in hidden:
                    obj.hide_render = True
                path = self.output / relative
                path.parent.mkdir(exist_ok=True)
                scene.render.filepath = str(path)
                self.bpy.ops.render.render(write_still=True, scene=scene.name)
                for obj in hidden:
                    obj.hide_render = False
                if preset == "wide":
                    paths.append(path)
            scene.camera = wide
        contact_sheet(paths, self.output / "previews/sheet.png", columns=2, tile_width=640)


def build():
    folder = series_root() / "sets"
    output = folder / "family_home"
    output.mkdir(exist_ok=True)
    builder = FamilyHome(folder / "family-home", output)
    builder.package()
    builder.render_previews()


if __name__ == "__main__":
    build()
