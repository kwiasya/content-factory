"""Build the roblox-world town: seven Roblox-style rooms in the flat look of family_home.

    PYTHONPATH=src blender -b --factory-startup --python-use-system-env --python-exit-code 1 \\
        --python src/cf/rbx/blender/town.py

Each room is its own scene and collection, in metres relative to the room's floor centre, +Y away from the
wide camera, facing counter-clockwise from +Y. The exterior rooms take the Poly Haven sky as their world. The
street, the roads, the trees and the cars in the background come from the Kenney city and car kits (CC0); the
houses with people in their doors and windows, the kiosk, the classroom, the IT room and the café are built
here from blocks. Every door is built open; the town has no objects. The manifest lists every downloaded asset
it places under ``credits``.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from cf.rbx import series_root
from cf.rbx.blender import house, look
from cf.rbx.blender.shots import contact_sheet
from cf.rbx.episode import CAMERAS, SETS, TOWN_MARKS, TOWN_SCREENS, TOWN_SLOTS

ROOMS = SETS["town"]
PRESETS = tuple(c for c in CAMERAS if c != "doorway")
EXTERIORS = ("town_street", "kiosk", "road", "cafe", "lil_bro_house")
PICTURE = "vertical_full"
DOWNLOADS = house.DOWNLOADS
SKY = DOWNLOADS / "polyhaven-hdri-kloofendal_48d_partly_cloudy_puresky/kloofendal_48d_partly_cloudy_puresky_2k.exr"
BURGER_SVG = DOWNLOADS / "twemoji-1f354/1f354.svg"
CHALK_FONT = Path("/System/Library/Fonts/Supplemental/Chalkduster.ttf")
KITS = {
    "suburban": ("kenney-city-kit-suburban", "City Kit Suburban", "https://kenney.nl/assets/city-kit-suburban"),
    "roads": ("kenney-city-kit-roads", "City Kit Roads", "https://kenney.nl/assets/city-kit-roads"),
    "cars": ("kenney-car-kit", "Car Kit", "https://kenney.nl/assets/car-kit"),
}
KITCHEN_PAINT = ("F1BC76", "DFB786")
HALL_PAINT = ("DF9B5A", "F88C49")
FACADE = "F1BC76"
TRIM = "FFF0D9"
ROOF = "B5532F"

MARKS = {
    "town_street": {
        "porch": (0.0, 0.25, 180),
        "mailbox": (1.25, -4.35, 180),
        "sidewalk_a": (-1.2, -5.0, 180),
        "sidewalk_b": (1.2, -5.0, 180),
        "window_1": (4.0, 1.05, 180),
        "door_1": (5.8, 0.55, 180),
        "window_2": (7.5, 1.05, 180),
        "door_2": (10.0, 0.55, 180),
    },
    "kiosk": {"counter": (0.0, 0.15, 0), "seller": (0.0, 1.75, 180)},
    "road": {"stop": (1.3, 1.0, 0), "police_car": (1.3, -6.5, 0), "car_window": (0.15, 1.1, 270)},
    "classroom": {"board": (0.4, 3.0, 0), "desk_teacher": (-2.9, 3.05, 180), "desk_a": (-1.3, -0.9, 0),
                  "desk_b": (1.3, -0.9, 0)},
    "it_room": {"desk": (0.0, 0.35, 0), "boss_seat": (-0.95, 0.45, 210)},
    "cafe": {"table": (0.0, 0.2, 180), "seat_a": (-1.55, 0.5, 270), "seat_b": (-0.25, 0.5, 90)},
    "lil_bro_house": {
        "front_door_1": (0.75, 1.15, 180),
        "front_door_2": (1.65, 1.15, 180),
        "window_a": (-2.95, 1.6, 180),
        "window_b": (-1.85, 1.6, 180),
        "crowd_1": (-2.6, -3.2, 0),
        "crowd_2": (-0.9, -3.0, 0),
        "crowd_3": (0.8, -3.2, 0),
        "crowd_4": (2.5, -3.0, 0),
        "crowd_5": (-1.8, -4.7, 0),
        "crowd_6": (-0.1, -4.6, 0),
        "crowd_7": (1.6, -4.7, 0),
        "crowd_8": (3.3, -4.6, 0),
        "narrator": (-8.5, -8.5, 299),
    },
}
SLOTS = {"kiosk": {"counter_top": (0.55, 0.9, 1.05)},
         "classroom": {"desk_a_top": (-1.3, -0.3, 0.622), "desk_b_top": (1.3, -0.3, 0.622)},
         "it_room": {"desk_front": (-0.55, 0.93, 0.762), "desk_left": (-0.62, 1.2, 0.762),
                     "desk_right": (0.7, 1.0, 0.762)}}
FOCUS = {"town_street": "porch", "kiosk": "seller", "road": "car_window", "classroom": "desk_teacher",
         "it_room": "desk", "cafe": "table", "lil_bro_house": "front_door_1"}
WIDES = {
    "town_street": ((3.4, -9.5, 3.2), (3.6, 0.8, 1.5), 24),
    "kiosk": ((3.0, -5.6, 2.2), (0.0, 1.5, 1.35), 26),
    "road": ((-3.2, -15.0, 3.0), (1.3, -1.5, 0.9), 28),
    "classroom": ((3.9, -3.85, 2.4), (-0.6, 2.6, 1.0), 21),
    "it_room": ((-2.4, -2.3, 1.6), (0.5, 1.4, 1.1), 20),
    "cafe": ((2.6, -5.2, 2.0), (-0.3, 1.4, 1.0), 26),
    "lil_bro_house": ((-10.3, -9.6, 2.2), (0.0, 0.5, 1.6), 24),
}
SUBJECT_CAMERAS = {
    "floor": ((-0.24, -1.05, 0.15), (0, 0, 0.60), 32),
    "face_xcu": ((0, -0.72, 1.48), (0, 0, 1.48), 55),
    "ots": ((0.24, -1.13, 1.60), (0, 0.32, 1.22), 42),
    "pov_hands": ((0, -0.36, 1.46), (0, 0.31, 0.88), 34),
}


def rounded(point):
    return [round(float(v), 6) for v in point]


def turned(offset, facing_deg):
    """An offset written for a subject facing 180 (toward -Y), turned to a subject facing facing_deg."""
    a = math.radians(facing_deg - 180)
    x, y, z = offset
    return (x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a), z)


def kenney_file(kit, model):
    return DOWNLOADS / KITS[kit][0] / "extracted/Models/GLB format" / f"{model}.glb"


class TownBuilder(house.HouseBuilder):
    def __init__(self, output):
        super().__init__(house.FURNITURE, house.HDRI)
        self.output = output
        self.picture = look.preset(PICTURE)
        self.specs = {}
        self.credits = []
        self.kenney_meshes = {}
        (output / "screens").mkdir(parents=True, exist_ok=True)

    def paint(self, name, colour, roughness=0.6, glow=0.0):
        mat = self.material(name, colour, roughness)
        if glow:
            shader = mat.node_tree.nodes["Principled BSDF"]
            shader.inputs["Emission Color"].default_value = mat.diffuse_color
            shader.inputs["Emission Strength"].default_value = glow
        return mat

    def block(self, label, centre, size, mat, *, edge=0.0, collection=None):
        self.count = getattr(self, "count", 0) + 1
        return self.box(label, centre, size, mat, edge=edge, collection=collection or self.architecture,
                        name=f"{self.name}.{label}.{self.count:03d}")

    def span(self, label, a, b, mat, *, edge=0.0, collection=None):
        """A box between two corners."""
        centre = [(p + q) / 2 for p, q in zip(a, b)]
        size = [abs(q - p) for p, q in zip(a, b)]
        return self.block(label, centre, size, mat, edge=edge, collection=collection)

    def cylinder(self, label, centre, radius, height, mat, *, sides=20, axis="Z", collection=None):
        ring = [(radius * math.cos(i * math.tau / sides), radius * math.sin(i * math.tau / sides))
                for i in range(sides)]
        h = height / 2
        verts = [(u, v, -h) for u, v in ring] + [(u, v, h) for u, v in ring]
        faces = [tuple(range(sides - 1, -1, -1)), tuple(range(sides, 2 * sides))]
        faces += [(i, (i + 1) % sides, sides + (i + 1) % sides, sides + i) for i in range(sides)]
        if axis == "X":
            verts = [(z, u, v) for u, v, z in verts]
        elif axis == "Y":
            verts = [(u, z, v) for u, v, z in verts]
        self.count = getattr(self, "count", 0) + 1
        obj = self.mesh(f"{self.name}.{label}.{self.count:03d}", verts, faces, mat,
                        collection or self.furnishings)
        obj.location = centre
        for polygon in obj.data.polygons:
            polygon.use_smooth = len(polygon.vertices) == 4
        return obj

    def gable(self, label, x0, x1, y0, y1, z, rise, mat, overhang=0.35):
        """A roof ridge along X over the box x0..x1, y0..y1, with its eaves at height z."""
        x0, x1, y0, y1 = x0 - overhang, x1 + overhang, y0 - overhang, y1 + overhang
        mid = (y0 + y1) / 2
        t = 0.18
        verts = [(x0, y0, z), (x0, mid, z + rise), (x0, y1, z), (x0, y1, z + t), (x0, mid, z + rise + t),
                 (x0, y0, z + t)]
        verts += [(x1, y, h) for _, y, h in verts]
        faces = [(0, 1, 2, 3, 4, 5), (11, 10, 9, 8, 7, 6)]
        faces += [(i, i + 6, (i + 1) % 6 + 6, (i + 1) % 6) for i in range(6)]
        self.count = getattr(self, "count", 0) + 1
        self.mesh(f"{self.name}.{label}.{self.count:03d}", verts, faces, mat, self.architecture)
        for x in (x0 + overhang, x1 - overhang):
            self.count += 1
            self.mesh(f"{self.name}.{label}_end.{self.count:03d}",
                      [(x, y0 + overhang, z), (x, mid, z + rise - 0.05), (x, y1 - overhang, z)],
                      [(0, 1, 2)], self.current_wall, self.architecture)

    def wall_x(self, label, y, x0, x1, top, holes, mat, *, depth=0.2, z0=0.0):
        """A wall along X from its outer face y back to y + depth, with (a, b, bottom, top) apertures."""
        cursor = x0
        for a, b, bottom, high in sorted(holes):
            self.span(label, (cursor, y, z0), (a, y + depth, top), mat)
            if bottom > z0:
                self.span(label, (a, y, z0), (b, y + depth, bottom), mat)
            self.span(label, (a, y, high), (b, y + depth, top), mat)
            cursor = b
        self.span(label, (cursor, y, z0), (x1, y + depth, top), mat)

    def frame(self, a, b, y, bottom, top, trim, *, door=False, mullion=False, sill=True):
        """Ivory casing round an aperture in a wall along X whose outer face is y."""
        w = 0.1
        for x in (a, b):
            self.span("casing", (x - w / 2, y - 0.06, bottom), (x + w / 2, y + 0.26, top), trim)
        self.span("casing", (a - w / 2, y - 0.06, top - w / 2), (b + w / 2, y + 0.26, top + w / 2), trim)
        if not door:
            if sill:
                self.span("sill", (a - 0.14, y - 0.16, bottom - 0.07), (b + 0.14, y + 0.26, bottom + 0.01), trim)
            else:
                self.span("casing", (a, y - 0.06, bottom - w / 2), (b, y + 0.26, bottom + w / 2), trim)
            if mullion:
                mid = (a + b) / 2
                self.span("sash", (mid - 0.035, y + 0.06, bottom), (mid + 0.035, y + 0.14, top), trim)

    def pane(self, a, b, y, bottom, top, *, clear=False):
        mat = self.glass_clear if clear else self.glass
        return self.span("glass", (a, y + 0.09, bottom), (b, y + 0.11, top), mat)

    def open_door(self, hinge_x, y, width, height, mat, *, swing=1, angle=100):
        """A leaf hinged at hinge_x on the wall face y, swung angle degrees into the house (+Y)."""
        self.count = getattr(self, "count", 0) + 1
        leaf = self.box("door", (swing * width / 2, 0, height / 2), (width, 0.06, height), mat,
                        collection=self.furnishings, name=f"{self.name}.door_leaf.{self.count:03d}")
        knob = self.box("knob", (swing * (width - 0.12), -0.06, 1.0), (0.07, 0.07, 0.07), self.brass,
                        collection=self.furnishings, name=f"{self.name}.door_knob.{self.count:03d}")
        pivot = self.bpy.data.objects.new(f"{self.name}.door_hinge.{self.count:03d}", None)
        self.furnishings.objects.link(pivot)
        pivot.location = (hinge_x, y + 0.1, 0)
        leaf.parent = knob.parent = pivot
        pivot.rotation_euler.z = math.radians(swing * angle)

    def interior_box(self, x0, x1, y0, y1, height, wall, floor, *, ceiling=True, sides=None):
        """Walls behind a facade, seen through its open doors and windows; sides paints the left and right walls."""
        self.span("interior_floor", (x0, y0, -0.1), (x1, y1, 0.015), floor)
        self.span("interior_back", (x0, y1, 0), (x1, y1 + 0.1, height), wall)
        for x, paint in zip((x0, x1), sides or (wall, wall)):
            self.span("interior_side", (x - 0.05, y0, 0), (x + 0.05, y1, height), paint)
        if ceiling:
            self.span("interior_ceiling", (x0, y0, height), (x1, y1 + 0.1, height + 0.1), self.ceiling)

    def kenney(self, kit, model, location, scale, degrees=0.0, *, collection=None):
        """Place a Kenney model; meshes and their colour map texture are shared by every copy."""
        key = (kit, model)
        if key not in self.kenney_meshes:
            before = set(self.bpy.data.objects)
            self.bpy.ops.import_scene.gltf(filepath=str(kenney_file(kit, model)))
            imported = set(self.bpy.data.objects) - before
            self.bpy.context.view_layer.update()
            parts = sorted(((obj.data, obj.matrix_world.copy(), obj.name) for obj in imported if obj.type == "MESH"),
                           key=lambda part: part[2])
            for obj in imported:
                self.bpy.data.objects.remove(obj, do_unlink=True)
            self.kenney_meshes[key] = parts
        place = (self.Matrix.Translation(location) @ self.Matrix.Rotation(math.radians(degrees), 4, "Z")
                 @ self.Matrix.Scale(scale, 4))
        self.count = getattr(self, "count", 0) + 1
        objects = []
        for data, matrix, part in self.kenney_meshes[key]:
            obj = self.bpy.data.objects.new(f"{self.name}.{model}.{self.count:03d}.{part}", data)
            (collection or self.furnishings).objects.link(obj)
            obj.matrix_world = place @ matrix
            objects.append(obj)
        folder, title, url = KITS[kit]
        self.credits.append({
            "object": objects[0].name,
            "title": f"{model} ({title})",
            "author": "Kenney",
            "licence": "CC0-1.0",
            "source": url,
            "file": f"asset-library/downloads/{folder}/extracted/Models/GLB format/{model}.glb",
        })
        return objects

    def start(self, room):
        self.room_id = room
        self.name = f"town.{room}"
        scene = self.bpy.data.scenes.new(self.name)
        self.bpy.context.window.scene = scene
        scene.unit_settings.system = "METRIC"
        self.scenes[room] = scene
        root = self.root = self.collection(self.name, scene.collection)
        self.architecture = self.collection(self.name + ".architecture", root)
        self.furnishings = self.collection(self.name + ".furnishings", root)
        self.cameras = self.collection(self.name + ".cameras", root)
        self.marks = self.collection(self.name + ".marks", root)
        self.slots = self.collection(self.name + ".slots", root)
        self.spec = self.specs[room] = {
            "status": "built",
            "scene": scene.name,
            "collection": root.name,
            "preview_lighting": self.name + ".preview_lights",
            "floor_marks": {},
            "slots": {},
            "screens": {},
            "doors": {},
            "doorways": {},
            "objects": {},
            "cameras": {},
            "practicals": [],
            "previews": {preset: f"previews/{room}_{preset}.png" for preset in PRESETS},
        }
        return scene

    def common_materials(self):
        self.grass = self.paint("lawn", "63B548", 0.85)
        self.sidewalk = self.paint("sidewalk", "B3ADA4", 0.85)
        self.curb = self.paint("curb", "D6D1C9", 0.75)
        self.asphalt = self.paint("asphalt", "4B505B", 0.9)
        self.line_white = self.paint("road_line_white", "F6F6F2", 0.6)
        self.line_yellow = self.paint("road_line_yellow", "F4C531", 0.6)
        self.trim = self.paint("ivory_trim", TRIM, 0.48)
        self.brass = self.paint("brass", "E2B66D", 0.35)
        self.ceiling = self.paint("daylight_white_ceiling", "FFF9F2", 0.75, 0.81)
        self.glass = self.paint("window_glass", "8FD0F2", 0.15, 0.35)
        self.glass_clear = self.material("clear_glass", "B9E6FF", 0.05)
        shader = self.glass_clear.node_tree.nodes["Principled BSDF"]
        shader.inputs["Alpha"].default_value = 0.16
        self.glass_clear.surface_render_method = "BLENDED"
        self.wood = self.wood_floor()
        self.dark = self.paint("charcoal", "2A2F38", 0.5)
        self.white = self.paint("white_plastic", "F4F4F0", 0.45)

    def ground(self, road=None, size=140, top=-0.02):
        """Lawn to the horizon just below the paving, cut along X for a sunken road band (y0, y1) under its curbs."""
        h = size / 2
        bands = [(-h, h)] if road is None else [(-h, road[0] - 0.1), (road[1] + 0.1, h)]
        for y0, y1 in bands:
            self.span("ground", (-h, y0, top - 0.3), (h, y1, top), self.grass)

    def road_x(self, y0, y1, x0=-60, x1=60, z=-0.12):
        """A road along X between curbs, its asphalt at z."""
        self.span("asphalt", (x0, y0, z - 0.2), (x1, y1, z), self.asphalt)
        mid = (y0 + y1) / 2
        x = x0
        while x < x1:
            self.span("lane_dash", (x, mid - 0.08, z), (x + 1.8, mid + 0.08, z + 0.006), self.line_yellow)
            x += 3.6
        for y in (y0, y1):
            self.span("curb", (x0 - 0.5, y - 0.15, z), (x1 + 0.5, y + 0.15, 0.02), self.curb)

    def sidewalk_x(self, y0, y1, x0=-60, x1=60):
        self.span("sidewalk", (x0, y0, -0.06), (x1, y1, 0.0), self.sidewalk)
        x = x0
        while x < x1:
            self.span("sidewalk_joint", (x, y0, 0.0), (x + 0.04, y1, 0.006), self.curb)
            x += 1.5

    def tree(self, x, y, scale=7.0, small=False):
        return self.kenney("suburban", "tree-small" if small else "tree-large", (x, y, 0), scale,
                           (x * 37 + y * 11) % 360)

    def street_light(self, x, y, degrees):
        return self.kenney("roads", "light-square", (x, y, 0), 7.5, degrees)

    def background_house(self, model, x, y, degrees, scale=8.5, z=0.0):
        return self.kenney("suburban", model, (x, y, z), scale, degrees)

    def facade_house(self, x0, x1, y, *, storeys, wall, roof, doors=(), windows=(), glass=(), depth=6.0,
                     interior=("F5E6C8", "E9D3AE"), overhang=0.35):
        """A house front on y facing -Y, with open doors (centre, width), mark windows without glass and
        glazed windows (centre, width, storey). Behind every opening stands a shallow room."""
        storey = 3.2
        top = storeys * storey
        self.current_wall = wall
        holes = []
        for centre, width in doors:
            holes.append((centre - width / 2, centre + width / 2, 0, 2.45))
        for centre, width in windows:
            holes.append((centre - width / 2, centre + width / 2, 0.95, 2.35))
        upper = []
        for centre, width, level in glass:
            bottom = level * storey + 0.95
            upper.append((centre - width / 2, centre + width / 2, bottom, bottom + 1.35))
        ground_holes = holes + [h for h in upper if h[2] < storey]
        self.wall_x("facade", y, x0, x1, storey, ground_holes, wall)
        for level in range(1, storeys):
            band = [h for h in upper if level * storey <= h[2] < (level + 1) * storey]
            self.wall_x("facade", y, x0, x1, (level + 1) * storey, band, wall, z0=level * storey)
            self.span("storey_band", (x0 - 0.05, y - 0.08, level * storey - 0.06),
                      (x1 + 0.05, y + 0.05, level * storey + 0.08), self.trim)
        for x in (x0, x1):
            self.span("facade_side", (x - 0.1, y, 0), (x + 0.1, y + depth, top), wall)
        self.span("facade_back", (x0, y + depth, 0), (x1, y + depth + 0.2, top), wall)
        self.span("foundation", (x0 - 0.06, y - 0.05, 0), (x1 + 0.06, y + 0.06, 0.35),
                  self.paint("foundation_stone", "A79C8F", 0.85))
        self.gable("roof", x0, x1, y, y + depth, top, 2.0, roof, overhang)
        back, side = (self.paint("room_" + h, h, 0.7) for h in interior)
        self.interior_box(x0 + 0.2, x1 - 0.2, y + 0.2, y + 3.4, storey - 0.1, back, self.wood, sides=(side, side))
        door_paint = roof
        self.dress_interior(x0, x1, y, doors, windows)
        for centre, width in doors:
            a, b = centre - width / 2, centre + width / 2
            self.frame(a, b, y, 0, 2.45, self.trim, door=True)
            self.open_door(b, y, width - 0.04, 2.4, door_paint, swing=-1)
            self.span("doorstep", (a - 0.2, y - 0.5, 0), (b + 0.2, y + 0.05, 0.02), self.paint("step", "BDB3A6", 0.8))
        for centre, width in windows:
            self.frame(centre - width / 2, centre + width / 2, y, 0.95, 2.35, self.trim)
        for a, b, bottom, high in upper:
            self.frame(a, b, y, bottom, high, self.trim, mullion=True)
            self.pane(a, b, y, bottom, high)
            if bottom < storey:
                self.span("window_behind", (a, y + 0.3, bottom), (b, y + 0.32, high), back)
        for level in range(1, storeys):
            self.span("upper_floor", (x0 + 0.2, y + 0.2, level * storey - 0.1),
                      (x1 - 0.2, y + depth, level * storey), self.ceiling)

    def dress_interior(self, x0, x1, y, doors, windows):
        """A framed print, a sideboard with a lamp and a rug behind each door; curtains in each open window."""
        back = y + 3.4
        frame = self.paint("frame_walnut", "6B4234", 0.52)
        art = (self.paint("print_sky", "49889B", 0.6), self.paint("print_sun", "FFBF58", 0.6),
               self.paint("print_hills", "32695A", 0.6))
        for i, (centre, _) in enumerate(doors):
            self.span("print_frame", (centre - 0.55, back - 0.05, 1.45), (centre + 0.55, back, 2.25), frame)
            self.span("print", (centre - 0.45, back - 0.07, 1.55), (centre + 0.45, back - 0.05, 2.15), art[0])
            self.span("print", (centre - 0.45, back - 0.08, 1.55), (centre + 0.45, back - 0.07, 1.75), art[2])
            self.span("print", (centre + 0.1, back - 0.08, 1.85), (centre + 0.3, back - 0.07, 2.05), art[1])
            side = centre + (1.1 if centre + 1.6 < x1 else -1.1)
            self.span("sideboard", (side - 0.45, back - 0.45, 0), (side + 0.45, back - 0.05, 0.8),
                      self.paint("sideboard", "C98A4B", 0.55))
            self.cylinder("lamp_base", (side, back - 0.25, 0.95), 0.06, 0.3, self.brass)
            self.cylinder("lamp_shade", (side, back - 0.25, 1.2), 0.18, 0.22, self.paint("lamp_shade", "FFF4D6",
                                                                                            0.6, 0.6))
            self.span("rug", (centre - 0.8, y + 0.6, 0), (centre + 0.8, y + 2.4, 0.03),
                      self.paint("rug_" + str(i), ("C8443A", "3F7FC4")[i % 2], 0.9))
        curtain = self.paint("curtain", "F2E2A8", 0.8)
        for centre, width in windows:
            for edge in (centre - width / 2, centre + width / 2 - 0.28):
                self.span("curtain", (edge, y + 0.25, 0.9), (edge + 0.28, y + 0.35, 2.6), curtain)
            self.cylinder("plant_pot", (centre + width / 2 + 0.34, y + 0.6, 0.2), 0.16, 0.4,
                          self.paint("pot_orange", "E57B3A"))
            self.block("plant", (centre + width / 2 + 0.34, y + 0.6, 0.6), (0.4, 0.4, 0.4),
                       self.paint("leaf", "2F8F3A", 0.7), edge=0.05)

    def flower_bed(self, x0, x1, y0, y1):
        self.span("bed_soil", (x0, y0, 0), (x1, y1, 0.12), self.paint("soil", "6E4A33", 0.9))
        colours = ("F05A7E", "FFD23F", "FFFFFF", "B46BF0")
        x, i = x0 + 0.2, 0
        while x < x1 - 0.1:
            mat = self.paint("flower_" + colours[i % 4], colours[i % 4], 0.6)
            self.block("flower", (x, (y0 + y1) / 2 + 0.12 * ((i % 3) - 1), 0.24), (0.16, 0.16, 0.16), mat)
            self.block("leaf", (x + 0.12, (y0 + y1) / 2, 0.17), (0.14, 0.14, 0.12),
                       self.paint("leaf", "2F8F3A", 0.7))
            x += 0.34
            i += 1

    def bush(self, x, y, size=0.9):
        green = self.paint("bush", "3E9E3A", 0.8)
        light = self.paint("bush_light", "5BBF4A", 0.8)
        self.block("bush", (x, y, size / 2), (size, size, size), green, edge=0.08)
        self.block("bush", (x + size * 0.25, y - size * 0.22, size * 0.78), (size * 0.6, size * 0.6, size * 0.5),
                   light, edge=0.06)

    def fence_x(self, x0, x1, y, degrees=0.0, scale=4.0):
        step = 0.476 * scale
        x = x0 + step / 2
        while x <= x1:
            self.kenney("suburban", "fence", (x, y, 0), scale, degrees)
            x += step

    def fence_y(self, y0, y1, x, scale=4.0):
        step = 0.476 * scale
        y = y0 + step / 2
        while y <= y1:
            self.kenney("suburban", "fence", (x, y, 0), scale, 90)
            y += step

    def town_street(self):
        """Granny's pink bungalow between two-storey neighbours across the road from the wide camera.

        The bungalow's open front door holds `porch`; the right neighbours' ground-floor windows and doors
        hold window_1, door_1, window_2 and door_2 for the clang shot."""
        self.ground((-13.0, -6.0))
        self.sidewalk_x(-6.0, -3.9)
        self.road_x(-13.0, -6.0)
        self.sidewalk_x(-15.2, -13.0)
        granny_wall = self.paint("granny_lilac", "E6A4C8", 0.62, 0.12)
        self.facade_house(-2.6, 2.6, 0.35, storeys=1, wall=granny_wall, roof=self.paint("roof_plum", "7B4FA3"),
                          doors=[(0.0, 1.3)], glass=[(-1.6, 1.3, 0), (1.6, 1.3, 0)],
                          interior=("FCE3C4", "F2C6A0"))
        canopy = self.paint("porch_canopy", "FFFFFF", 0.5)
        self.span("porch_deck", (-1.5, -1.3, 0), (1.5, 0.35, 0.03), self.wood)
        self.span("porch_roof", (-1.6, -1.45, 2.75), (1.6, 0.35, 2.9), self.paint("roof_plum", "7B4FA3"))
        self.span("porch_soffit", (-1.55, -1.4, 2.7), (1.55, 0.33, 2.75), self.paint("porch_soffit", "FFF0D9", 0.5, 0.6))
        for x in (-1.4, 1.4):
            self.span("porch_post", (x - 0.08, -1.3, 0), (x + 0.08, -1.14, 2.7), canopy)
        self.span("granny_path", (-0.6, -3.9, 0), (0.6, -1.3, 0.02), self.sidewalk)
        self.span("mailbox_post", (1.2, -3.75, 0), (1.3, -3.65, 1.0), self.paint("post_wood", "8A5A35"))
        self.span("mailbox", (1.08, -3.95, 1.0), (1.42, -3.45, 1.32), self.paint("mailbox_blue", "2F6FD6", 0.4))
        self.span("mailbox_flag", (1.43, -3.62, 1.12), (1.46, -3.5, 1.45), self.paint("flag_red", "E23B2E"))
        self.flower_bed(-2.5, -0.8, -1.0, -0.5)
        self.flower_bed(0.8, 2.5, -1.0, -0.5)
        self.facade_house(2.9, 8.5, 0.35, storeys=2, wall=self.paint("neighbour_sky", "6FB7E8", 0.6, 0.1),
                          roof=self.paint("roof_navy", "2F4F86"), doors=[(5.8, 1.2)],
                          windows=[(4.0, 1.2), (7.5, 1.2)], glass=[(4.0, 1.2, 1), (5.8, 1.2, 1), (7.5, 1.2, 1)],
                          interior=("FFF1D6", "CFE6F5"))
        self.facade_house(8.8, 14.0, 0.35, storeys=2, wall=self.paint("neighbour_mint", "8FD6A2", 0.6, 0.1),
                          roof=self.paint("roof_brick", "B8442F"), doors=[(10.0, 1.2)],
                          glass=[(12.3, 1.6, 0), (10.0, 1.2, 1), (12.3, 1.6, 1)], interior=("FDEBD0", "F4D9B5"),
                          overhang=0.3)
        self.facade_house(-8.4, -2.9, 0.35, storeys=2, wall=self.paint("neighbour_butter", "F5D66E", 0.6, 0.1),
                          roof=self.paint("roof_teal", "2D8C8C"), doors=[(-7.2, 1.2)],
                          glass=[(-4.6, 1.6, 0), (-7.2, 1.2, 1), (-4.6, 1.6, 1)])
        for x in (-2.75, 2.75, 8.65):
            self.fence_y(-3.8, 0.2, x)
        for x, y in ((-6.2, -2.6), (11.6, -2.4), (-11.5, -1.5), (17.0, -1.0)):
            self.tree(x, y)
        self.bush(3.6, -0.6)
        self.bush(13.3, -0.6, 0.8)
        for x in (-9.0, 9.0):
            self.street_light(x, -5.6, 0)
        for model, x, y, z in (("building-type-c", -15.0, 4.5, 0.0), ("building-type-f", 20.1, 4.5, 0.0),
                               ("building-type-b", -6.0, -21.0, 0.0), ("building-type-h", 4.0, -21.3, 0.02),
                               ("building-type-e", 14.0, -21.0, 0.0), ("building-type-a", -16.0, -21.3, 0.02)):
            self.background_house(model, x, y, 180 if y < 0 else 0, z=z)
        for x in (-10.0, 0.0, 10.0):
            self.tree(x, -17.0, 6.0, small=True)
        self.kenney("cars", "sedan", (-6.0, -11.2, -0.12), 1.6, 90)

    def kiosk(self):
        """A street-food booth: serving window over the counter, striped awning, the 🍔 sign on the roof."""
        self.ground((-14, -8))
        self.sidewalk_x(-8, 6)
        self.road_x(-14, -8)
        booth = self.paint("kiosk_red", "E8433A", 0.55, 0.12)
        cream = self.paint("kiosk_cream", "FFF2D6", 0.6)
        self.current_wall = booth
        self.wall_x("kiosk_front", 0.95, -1.8, 1.8, 2.7, [(-1.35, 1.35, 1.02, 2.3)], booth)
        self.span("kiosk_side", (-1.8, 1.15, 0), (-1.6, 3.4, 2.7), booth)
        self.span("kiosk_side", (1.6, 1.15, 0), (1.8, 3.4, 2.7), booth)
        self.span("kiosk_back", (-1.8, 3.4, 0), (1.8, 3.6, 2.7), booth)
        self.span("kiosk_floor", (-1.6, 1.15, 0), (1.6, 3.4, 0.02), self.paint("kiosk_tiles", "D9D2C3", 0.6))
        self.span("kiosk_roof", (-2.0, 0.7, 2.7), (2.0, 3.8, 2.9), cream)
        self.span("kiosk_counter", (-1.5, 0.6, 0.98), (1.5, 1.25, 1.05), self.paint("counter_steel", "C9D1D8"))
        self.span("kiosk_inner_ceiling", (-1.6, 1.15, 2.6), (1.6, 3.4, 2.7), self.ceiling)
        for i in range(8):
            mat = booth if i % 2 else cream
            x = -1.9 + i * 0.475
            awning = self.span("awning", (x, 0.2, 2.42), (x + 0.475, 0.98, 2.47), mat)
            awning.rotation_euler.x = math.radians(-18)
            awning.location.z += 0.12
        grill = self.paint("grill_black", "2B2B2E", 0.4)
        self.span("grill", (-1.5, 2.8, 0), (-0.2, 3.35, 0.95), self.paint("steel", "B8C2CC", 0.35))
        self.span("grill_top", (-1.45, 2.85, 0.95), (-0.25, 3.3, 0.98), grill)
        for i, colour in enumerate(("7A4A2A", "F2C14E", "E04A3A", "7A4A2A")):
            self.cylinder("patty", (-1.2 + i * 0.27, 3.05, 1.0), 0.1, 0.04, self.paint("food_" + colour, colour))
        self.span("cooler", (0.4, 2.8, 0), (1.5, 3.35, 1.9), self.white)
        self.span("cooler_glass", (0.45, 2.78, 0.2), (1.45, 2.8, 1.8), self.glass)
        for row, z in enumerate((0.45, 0.95, 1.45)):
            for i in range(5):
                colour = ("E23B2E", "2F6FD6", "F4C531", "3FB25A", "F07A2A")[(i + row) % 5]
                self.cylinder("can", (0.6 + i * 0.2, 2.95, z), 0.06, 0.24, self.paint("can_" + colour, colour, 0.4))
        for z in (1.5, 2.0):
            self.span("shelf", (-1.55, 3.15, z), (0.3, 3.38, z + 0.04), self.paint("shelf_wood", "C68B4E"))
            for i in range(6):
                colour = ("F4C531", "E8433A", "6FB7E8", "F07A2A", "8FD6A2", "FFFFFF")[i]
                self.block("snack", (-1.35 + i * 0.28, 3.26, z + 0.16), (0.2, 0.12, 0.28),
                           self.paint("snack_" + colour, colour, 0.5))
        self.span("sign_post", (-0.08, 2.0, 2.9), (0.08, 2.16, 3.4), self.dark)
        self.span("sign_board", (-0.95, 2.0, 3.35), (0.95, 2.18, 5.15), cream, edge=0.04)
        self.span("sign_rim", (-1.02, 2.12, 3.28), (1.02, 2.2, 5.22), booth)
        self.burger_sign((0.0, 1.98, 4.25), 1.6)
        self.street_light(-3.5, -1.0, 90)
        for x, y in ((-6.0, 3.5), (5.0, 4.0), (-11.0, 6.0)):
            self.tree(x, y)
        self.span("bench_seat", (2.8, 0.6, 0.42), (4.4, 1.1, 0.5), self.paint("bench_green", "3C8D5A"))
        self.span("bench_back", (2.8, 1.05, 0.5), (4.4, 1.12, 0.95), self.paint("bench_green", "3C8D5A"))
        for x in (2.9, 4.2):
            self.span("bench_leg", (x, 0.65, 0), (x + 0.1, 1.05, 0.42), self.dark)
        self.cylinder("bin", (-2.6, 0.9, 0.45), 0.3, 0.9, self.paint("bin_green", "2E7D4F", 0.5))
        for model, x, y, a in (("building-type-g", -11.0, 14.0, 0), ("building-type-d", 10.0, 14.0, 0),
                               ("building-type-k", -1.0, 17.0, 0), ("building-type-m", 2.0, -21.0, 180)):
            self.background_house(model, x, y, a)

    def burger_sign(self, centre, size):
        """The Twemoji 🍔 (CC-BY 4.0) as flat coloured shapes, facing -Y."""
        before = set(self.bpy.data.objects)
        self.bpy.ops.import_curve.svg(filepath=str(BURGER_SVG))
        curves = sorted((o for o in set(self.bpy.data.objects) - before if o.type == "CURVE"), key=lambda o: o.name)
        self.bpy.context.view_layer.update()
        corners = [o.matrix_world @ self.Vector(c) for o in curves for c in o.bound_box]
        lo = self.Vector([min(c[i] for c in corners) for i in range(3)])
        hi = self.Vector([max(c[i] for c in corners) for i in range(3)])
        scale = size / max(hi.x - lo.x, hi.y - lo.y)
        mid = (lo + hi) / 2
        name = None
        for i, obj in enumerate(curves):
            colour = obj.active_material.diffuse_color[:3]
            hexcode = "".join(f"{round(255 * (c ** (1 / 2.2))):02X}" for c in colour)
            mat = self.paint("burger_" + hexcode, hexcode, 0.6, 0.35)
            for collection in obj.users_collection:
                collection.objects.unlink(obj)
            self.furnishings.objects.link(obj)
            local = obj.matrix_world.copy()
            obj.matrix_world = (self.Matrix.Translation((centre[0], centre[1] - 0.004 * i, centre[2]))
                                @ self.Matrix.Rotation(math.radians(90), 4, "X") @ self.Matrix.Scale(scale, 4)
                                @ self.Matrix.Translation(-mid) @ local)
            obj.data.materials.clear()
            obj.data.materials.append(mat)
            obj.name = f"{self.name}.burger_sign.{i:02d}"
            name = name or obj.name
        self.credits.append({
            "object": name,
            "title": "Hamburger emoji U+1F354 (Twemoji)",
            "author": "Twitter, Inc and other contributors",
            "licence": "CC-BY-4.0",
            "source": "https://github.com/jdecked/twemoji/blob/main/assets/svg/1f354.svg",
            "file": "asset-library/downloads/twemoji-1f354/1f354.svg",
        })

    def road(self):
        """A straight two-lane road along Y; the cars are props parked on stop and police_car."""
        self.ground(top=-0.02)
        self.span("asphalt", (-3.6, -60, -0.2), (3.6, 60, 0.0), self.asphalt)
        y = -60.0
        while y < 60:
            self.span("lane_dash", (-0.08, y, 0.0), (0.08, y + 2.0, 0.006), self.line_white)
            y += 4.0
        for x in (-3.3, 3.3):
            self.span("edge_line", (x - 0.06, -60, 0.0), (x + 0.06, 60, 0.006), self.line_white)
            side = 1 if x > 0 else -1
            self.span("curb", (side * 3.6 - 0.15, -60, 0), (side * 3.6 + 0.15, 60, 0.15), self.curb)
            self.span("sidewalk", (side * 3.75, -60, 0), (side * 6.2, 60, 0.15), self.sidewalk)
        for y in (-18.0, -4.0, 10.0, 24.0):
            self.street_light(-4.4, y, 270)
            self.street_light(4.4, y + 7, 90)
        for y in (-26, -12, 3, 17, 31):
            self.tree(-8.0, y)
            self.tree(8.5, y + 6, small=True)
        for model, x, y, a in (("building-type-a", -15, -16, 270), ("building-type-c", -15, 0, 270),
                               ("building-type-j", -15, 16, 270), ("building-type-e", 15, -10, 90),
                               ("building-type-l", 15, 6, 90), ("building-type-o", 15, 22, 90)):
            self.background_house(model, x, y, a)
        self.kenney("roads", "road-sign-stop", (4.6, 9.0, 0.15), 6.0, 180)
        self.kenney("cars", "suv", (-1.75, 24.0, 0.0), 1.6, 180)

    def classroom(self):
        """Desks for two pupils facing the chalkboard `board` screen, the teacher's desk beside it."""
        x0, x1, y0, y1, h = -4.5, 4.5, -4.0, 4.0, 3.4
        front = self.paint("school_cream", "F6E3B4", 0.7)
        side = self.paint("school_blue", "A6D3EC", 0.7)
        self.span("floor", (x0, y0, -0.1), (x1, y1, 0), self.wood)
        self.span("ceiling", (x0, y0, h), (x1, y1, h + 0.12), self.ceiling)
        self.span("front_wall", (x0, y1, 0), (x1, y1 + 0.15, h), front)
        self.span("back_wall", (x0, y0 - 0.15, 0), (x1, y0, h), side)
        self.span("right_wall", (x1, y0, 0), (x1 + 0.15, y1, h), side)
        windows = [(-2.6, -0.6), (0.6, 2.6)]
        cursor = y0
        for a, b in windows:
            self.span("left_wall", (x0 - 0.15, cursor, 0), (x0, a, h), side)
            self.span("left_wall", (x0 - 0.15, a, 0), (x0, b, 0.9), side)
            self.span("left_wall", (x0 - 0.15, a, 2.5), (x0, b, h), side)
            self.span("window_frame", (x0 - 0.02, a, 0.85), (x0 + 0.1, b, 0.95), self.trim)
            self.span("window_frame", (x0 - 0.02, a, 2.45), (x0 + 0.1, b, 2.55), self.trim)
            for y in (a, (a + b) / 2, b):
                self.span("window_frame", (x0 - 0.02, y - 0.05, 0.9), (x0 + 0.1, y + 0.05, 2.5), self.trim)
            view = self.span("window_exterior", (x0 - 0.3, a, 0.9), (x0 - 0.28, b, 2.5), self.window_view())
            view.name = f"{self.name}.window_exterior.{self.count:03d}"
            cursor = b
        self.span("left_wall", (x0 - 0.15, cursor, 0), (x0, y1, h), side)
        for wall in ((x0, y0, x1, y0 + 0.08), (x0, y1 - 0.08, x1, y1), (x1 - 0.08, y0, x1, y1)):
            self.span("skirting", (wall[0], wall[1], 0), (wall[2], wall[3], 0.12), self.trim)
        frame = self.paint("board_frame", "8B5A2B", 0.6)
        self.span("board_frame", (-2.0, y1 - 0.06, 0.75), (2.0, y1, 2.45), frame)
        self.span("chalk_tray", (-1.9, y1 - 0.16, 0.74), (1.9, y1 - 0.04, 0.78), frame)
        for i, colour in enumerate(("FFFFFF", "F4C531", "F28AB2")):
            self.span("chalk_stub", (-1.4 + i * 0.18, y1 - 0.12, 0.78), (-1.3 + i * 0.18, y1 - 0.09, 0.8),
                      self.paint("chalk_" + colour, colour, 0.9))
        self.screen("board", (-1.9, y1 - 0.065, 0.85), 3.8, 1.5, "board_default.png")
        wood = self.paint("desk_wood", "D09A5B", 0.55)
        metal = self.paint("desk_metal", "3F6FB5", 0.45)
        self.span("teacher_desk_top", (-3.6, 1.95, 0.72), (-2.2, 2.65, 0.78), wood)
        self.span("teacher_desk_front", (-3.55, 1.97, 0.1), (-2.25, 2.02, 0.72), wood)
        for x in (-3.55, -2.3):
            self.span("teacher_desk_side", (x, 2.0, 0), (x + 0.05, 2.6, 0.72), wood)
        self.cylinder("apple", (-2.55, 2.25, 0.85), 0.07, 0.13, self.paint("apple_red", "D7263D", 0.4))
        for i, colour in enumerate(("2F6FD6", "E8433A", "3FB25A")):
            self.span("book", (-3.4, 2.2 + i * 0.0, 0.78 + i * 0.05), (-3.0, 2.5, 0.82 + i * 0.05),
                      self.paint("book_" + colour, colour, 0.6))
        self.cylinder("globe_stand", (-3.15, 2.35, 0.95), 0.03, 0.3, self.dark)
        bpy = self.bpy
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.16, location=(-3.15, 2.35, 1.2), segments=20, ring_count=12)
        globe = bpy.context.object
        globe.name = f"{self.name}.globe"
        for collection in globe.users_collection:
            collection.objects.unlink(globe)
        self.furnishings.objects.link(globe)
        globe.data.materials.append(self.paint("globe_sea", "3A8FD8", 0.4))
        chair = self.paint("pupil_chair", "F07A2A", 0.5)
        for x, y in ((-1.3, -0.9), (1.3, -0.9), (-3.0, -0.9), (3.0, -0.9), (-1.3, -2.8), (1.3, -2.8), (-3.0, -2.8)):
            self.pupil_desk(x, y, wood, metal, chair)
        self.span("teacher_chair_seat", (-3.2, 3.2, 0.45), (-2.6, 3.7, 0.5), metal)
        self.span("teacher_chair_back", (-3.2, 3.65, 0.5), (-2.6, 3.72, 1.0), metal)
        self.span("bookcase", (2.8, y0 + 0.05, 0), (4.4, y0 + 0.45, 1.8), wood)
        for z in (0.4, 0.85, 1.3):
            for i in range(6):
                colour = ("E8433A", "2F6FD6", "F4C531", "3FB25A", "B46BF0", "F07A2A")[(i + int(z * 10)) % 6]
                self.span("shelf_book", (2.9 + i * 0.24, y0 + 0.2, z), (3.08 + i * 0.24, y0 + 0.42, z + 0.34),
                          self.paint("book_" + colour, colour, 0.6))
        for i, (colour, shape) in enumerate((("F4C531", "sun"), ("3FB25A", "tree"), ("E8433A", "house"))):
            x = 3.3 - i * 1.1
            self.span("poster", (x1 - 0.1, x - 0.4, 1.4), (x1 - 0.08, x + 0.4, 2.3), self.white)
            self.span("poster_art", (x1 - 0.12, x - 0.25, 1.6), (x1 - 0.1, x + 0.25, 2.1),
                      self.paint("poster_" + colour, colour, 0.6))
        self.cylinder("clock", (2.6, y1 - 0.03, 2.85), 0.25, 0.05, self.white, axis="Y")
        self.cylinder("clock_rim", (2.6, y1 - 0.01, 2.85), 0.28, 0.03, self.dark, axis="Y")
        self.span("clock_hand", (2.585, y1 - 0.065, 2.85), (2.615, y1 - 0.06, 3.03), self.dark)
        self.span("clock_hand", (2.6, y1 - 0.07, 2.835), (2.74, y1 - 0.065, 2.865), self.dark)
        for x in (-2.5, 0.0, 2.5):
            self.span("ceiling_lamp", (x - 0.8, -0.5, h - 0.06), (x + 0.8, 0.5, h), self.paint(
                "lamp_panel", "FFFFFF", 0.5, 2.0))

    def pupil_desk(self, x, y, wood, metal, chair):
        """A pupil's chair with its seat top at 0.34 m centred on (x, y), its desk ahead toward +Y."""
        self.span("pupil_seat", (x - 0.22, y - 0.2, 0.3), (x + 0.22, y + 0.2, 0.34), chair)
        self.span("pupil_back", (x - 0.22, y - 0.26, 0.34), (x + 0.22, y - 0.2, 0.72), chair)
        for dx in (-0.19, 0.17):
            for dy in (-0.23, 0.17):
                self.span("pupil_leg", (x + dx, y + dy, 0), (x + dx + 0.03, y + dy + 0.03, 0.3), metal)
        self.span("pupil_desk_top", (x - 0.45, y + 0.35, 0.58), (x + 0.45, y + 0.85, 0.62), wood)
        for dx in (-0.42, 0.39):
            self.span("pupil_desk_leg", (x + dx, y + 0.38, 0), (x + dx + 0.04, y + 0.82, 0.58), metal)

    def office_chair(self, x, y, facing):
        """A black swivel chair turned to facing, its seat top at 0.459 m over (x, y), as the gaming chair's."""
        leather = self.paint("office_chair", "23252B", 0.45)
        turn = math.radians(facing)
        parts = (("office_chair_seat", (-0.27, -0.23, 0.40), (0.27, 0.25, 0.459), leather),
                 ("office_chair_back", (-0.27, -0.30, 0.459), (0.27, -0.22, 1.2), leather),
                 ("office_chair_arm", (-0.31, -0.2, 0.459), (-0.27, 0.18, 0.62), self.dark),
                 ("office_chair_arm", (0.27, -0.2, 0.459), (0.31, 0.18, 0.62), self.dark),
                 ("office_chair_base", (-0.3, -0.03, 0.02), (0.3, 0.03, 0.06), self.dark),
                 ("office_chair_base", (-0.03, -0.3, 0.025), (0.03, 0.3, 0.055), self.dark))
        for label, a, b, mat in parts:
            obj = self.span(label, a, b, mat)
            cx, cy, cz = obj.location
            obj.location = (x + cx * math.cos(turn) - cy * math.sin(turn), y + cx * math.sin(turn) + cy * math.cos(turn),
                            cz)
            obj.rotation_euler.z = turn
        self.cylinder("office_chair_post", (x, y, 0.23), 0.04, 0.34, self.dark)

    def it_room(self):
        """A blue server-room office: the computer desk with the `monitor` screen, keyboard and a rack."""
        x0, x1, y0, y1, h = -2.8, 2.8, -2.5, 2.5, 3.0
        wall = self.paint("it_wall", "4F78C4", 0.7, 0.2)
        accent = self.paint("it_accent", "2F4F94", 0.7, 0.15)
        self.span("floor", (x0, y0, -0.1), (x1, y1, 0), self.paint("it_carpet", "5D6676", 0.9))
        self.span("ceiling", (x0, y0, h), (x1, y1, h + 0.1), self.ceiling)
        self.span("front_wall", (x0, y1, 0), (x1, y1 + 0.15, h), accent)
        self.span("back_wall", (x0, y0 - 0.15, 0), (x1, y0, h), wall)
        self.span("left_wall", (x0 - 0.15, y0, 0), (x0, y1, h), wall)
        self.span("right_wall", (x1, y0, 0), (x1 + 0.15, y1, h), wall)
        self.span("led_strip", (x0, y1 - 0.02, 2.6), (x1, y1, 2.64), self.paint("led_cyan", "38E0FF", 0.3, 3.0))
        desk = self.paint("desk_white", "EDEDED", 0.45)
        self.span("desk_top", (-0.9, 0.85, 0.72), (0.9, 1.65, 0.76), desk)
        for x in (-0.88, 0.82):
            self.span("desk_leg", (x, 0.9, 0), (x + 0.06, 1.6, 0.72), self.dark)
        self.span("monitor_stand", (-0.04, 1.4, 0.76), (0.04, 1.46, 0.92), self.dark)
        self.span("monitor_foot", (-0.18, 1.3, 0.76), (0.18, 1.5, 0.78), self.dark)
        self.span("monitor_bezel", (-0.48, 1.38, 0.9), (0.48, 1.42, 1.46), self.dark)
        self.screen("monitor", (-0.45, 1.375, 0.92), 0.9, 0.52, "monitor_default.png")
        self.span("keyboard", (-0.3, 0.95, 0.76), (0.3, 1.15, 0.785), self.dark)
        for row in range(4):
            for i in range(12):
                self.span("key", (-0.28 + i * 0.047, 0.96 + row * 0.047, 0.785),
                          (-0.245 + i * 0.047, 0.995 + row * 0.047, 0.795), self.white)
        self.span("mouse", (0.42, 1.0, 0.76), (0.48, 1.1, 0.79), self.dark)
        self.span("side_monitor", (0.55, 1.45, 0.9), (0.86, 1.5, 1.3), self.dark)
        self.span("side_monitor_glow", (0.57, 1.44, 0.92), (0.84, 1.45, 1.28), self.paint(
            "side_screen", "1A3C2A", 0.4, 1.5))
        chair = self.paint("gaming_chair", "D9322E", 0.5)
        self.span("chair_seat", (-0.27, 0.12, 0.40), (0.27, 0.6, 0.459), chair)
        self.span("chair_back", (-0.27, 0.05, 0.459), (0.27, 0.13, 1.25), chair)
        self.cylinder("chair_post", (0.0, 0.35, 0.2), 0.04, 0.4, self.dark)
        self.span("chair_base", (-0.3, 0.32, 0.02), (0.3, 0.38, 0.06), self.dark)
        self.office_chair(*MARKS["it_room"]["boss_seat"])
        rack = self.paint("rack_black", "1C1F26", 0.4)
        self.span("server_rack", (1.6, 1.4, 0), (2.5, 2.3, 2.0), rack)
        colours = ("3BFF6A", "35C8FF", "FFB238")
        for unit in range(8):
            z = 0.2 + unit * 0.22
            self.span("server_unit", (1.62, 1.36, z), (2.48, 1.4, z + 0.18), self.paint("server_face", "3A404C"))
            for i in range(4):
                self.span("server_led", (1.7 + i * 0.07, 1.34, z + 0.07), (1.74 + i * 0.07, 1.36, z + 0.11),
                          self.blinker(colours[(unit + i) % 3], (unit * 3 + i * 5) % 11))
        self.span("cable_tray", (1.8, 1.4, 2.0), (2.3, 2.3, 2.95), self.dark)
        self.cylinder("plant_pot", (-2.3, 2.1, 0.25), 0.2, 0.5, self.paint("pot_orange", "E57B3A"))
        self.block("plant", (-2.3, 2.1, 0.75), (0.5, 0.5, 0.5), self.paint("leaf", "2F8F3A", 0.7), edge=0.06)
        self.span("shelf", (-2.75, -1.0, 1.4), (-2.45, 1.0, 1.44), desk)
        for i in range(5):
            self.block("box", (-2.6, -0.8 + i * 0.4, 1.58), (0.22, 0.3, 0.26),
                       self.paint("box_" + colours[i % 3], colours[i % 3], 0.5))
        self.span("ceiling_lamp", (-0.8, -0.4, h - 0.05), (0.8, 0.4, h), self.paint("lamp_panel", "FFFFFF", 0.5, 2.0))

    def blinker(self, colour, phase):
        """An LED material whose glow switches on and off in a cycle, offset by phase frames."""
        mat = self.bpy.data.materials.new(f"{self.name}.led_{colour}_{phase}")
        mat.diffuse_color = house._linear_rgb(colour)
        shader = mat.node_tree.nodes["Principled BSDF"]
        shader.inputs["Base Color"].default_value = mat.diffuse_color
        shader.inputs["Emission Color"].default_value = mat.diffuse_color
        strength = shader.inputs["Emission Strength"]
        for frame, value in ((phase, 6.0), (phase + 6, 0.4), (phase + 12, 6.0)):
            strength.default_value = value
            strength.keyframe_insert("default_value", frame=frame)
        action = mat.node_tree.animation_data.action
        for layer in action.layers:
            for strip in layer.strips:
                for bag in strip.channelbags:
                    for curve in bag.fcurves:
                        for point in curve.keyframe_points:
                            point.interpolation = "CONSTANT"
                        curve.modifiers.new("CYCLES")
        return mat

    def cafe(self):
        """A café front with a striped awning and three terrace tables; the waiter stands at `table`."""
        self.ground((-14, -8))
        self.sidewalk_x(-8, 5.5)
        self.road_x(-14, -8)
        brick = self.paint("cafe_brick", "B8553A", 0.75, 0.1)
        self.facade_house(-5.0, 5.0, 4.2, storeys=2, wall=brick, roof=self.paint("roof_slate", "3D4654"),
                          doors=[(2.6, 1.3)], glass=[(-2.6, 3.2, 0), (0.2, 1.6, 0), (-3.0, 1.4, 1), (0.0, 1.4, 1),
                                                     (3.0, 1.4, 1)], interior=("F7E3C3", "E7C79B"))
        green = self.paint("awning_green", "2E9B5F", 0.55)
        cream = self.paint("awning_cream", "FFF2D6", 0.6)
        for i in range(16):
            x = -4.8 + i * 0.6
            awning = self.span("awning", (x, 3.0, 2.95), (x + 0.6, 4.2, 3.0), green if i % 2 else cream)
            awning.rotation_euler.x = math.radians(-14)
        top = self.paint("table_white", "F7F7F2", 0.4)
        chair = self.paint("cafe_chair", "2E6FB0", 0.5)
        for x, y in ((-0.9, 0.5), (-3.4, 1.8), (2.0, 2.0)):
            self.cylinder("table_top", (x, y, 0.74), 0.45, 0.04, top, sides=24)
            self.cylinder("table_leg", (x, y, 0.37), 0.04, 0.72, self.dark)
            self.cylinder("table_foot", (x, y, 0.02), 0.25, 0.04, self.dark)
            self.cylinder("umbrella_pole", (x, y, 1.4), 0.025, 2.0, self.white)
            self.cylinder("umbrella", (x, y, 2.35), 1.0, 0.1, self.paint("umbrella_red", "E8433A"), sides=12)
            for dx in (-0.65, 0.65):
                self.span("chair_seat", (x + dx - 0.2, y - 0.2, 0.42), (x + dx + 0.2, y + 0.2, 0.46), chair)
                back = x + dx + (0.2 if dx > 0 else -0.2)
                self.span("chair_back", (back - 0.03, y - 0.2, 0.46), (back + 0.03, y + 0.2, 0.9), chair)
                for ex in (-0.17, 0.15):
                    for ey in (-0.17, 0.15):
                        self.span("chair_leg", (x + dx + ex, y + ey, 0), (x + dx + ex + 0.03, y + ey + 0.03, 0.42),
                                  self.dark)
        self.cylinder("cup", (-1.05, 0.4, 0.8), 0.05, 0.09, self.white)
        self.cylinder("cup", (-0.7, 0.62, 0.8), 0.05, 0.09, self.white)
        self.span("menu_board", (3.6, 1.3, 0), (4.4, 1.5, 1.2), self.paint("menu_board", "2F3B33", 0.8))
        for x, y in ((-7.0, 2.5), (7.0, 3.0)):
            self.tree(x, y, 6.5)
        for x in (-5.4, 5.4):
            self.cylinder("planter", (x, 3.6, 0.29), 0.35, 0.58, self.paint("pot_orange", "E57B3A"))
            self.bush(x, 3.6, 0.6)
        self.street_light(-6.0, -1.0, 90)
        for model, x, y, a in (("building-type-n", -13.1, 7, 0), ("building-type-p", 12, 7, 0),
                               ("building-type-q", 0, -22, 180)):
            self.background_house(model, x, y, a)

    def lil_bro_house(self):
        """The family house from the street: kitchen colours, the kitchen window with the kitchen behind
        the glass, the open front door into the hall. Crowd marks stand on the lawn; the narrator stands in
        the yard next door, behind a low fence, and the wide camera stands behind him."""
        self.ground((-18.0, -11.5))
        wall = self.paint("family_facade", FACADE, 0.6, 0.18)
        roof = self.paint("family_roof", ROOF, 0.6)
        x0, x1, y = -5.5, 6.5, 1.0
        self.current_wall = wall
        sill, top = 0.85, 2.37
        door = (0.3, 2.1)
        window = (-4.0, -0.8)
        side_windows = ((2.2, 3.6), (4.4, 5.8))
        holes = [(*door, 0, 2.45), (*window, sill, top)] + [(a, b, 0.95, 2.35) for a, b in side_windows]
        self.wall_x("facade", y, x0, x1, 3.6, holes, wall)
        for x in (x0, x1):
            self.span("facade_side", (x - 0.1, y, 0), (x + 0.1, y + 8.0, 3.6), wall)
        self.span("facade_back", (x0, y + 8.0, 0), (x1, y + 8.2, 3.6), wall)
        self.span("foundation", (x0 - 0.06, y - 0.05, 0), (x1 + 0.06, y + 0.06, 0.3),
                  self.paint("foundation_stone", "A79C8F", 0.85))
        self.gable("roof", x0, x1, y, y + 8.0, 3.6, 2.2, roof)
        self.frame(*door, y, 0, 2.45, self.trim, door=True)
        self.frame(*window, y, sill, top, self.trim, mullion=True)
        self.pane(*window, y, sill, top, clear=True)
        door_paint = self.paint("front_door_teal", "2D7F86", 0.5)
        self.open_door(door[0] + 0.02, y, 0.88, 2.4, door_paint, swing=1, angle=95)
        self.open_door(door[1] - 0.02, y, 0.88, 2.4, door_paint, swing=-1, angle=95)
        kitchen_back, kitchen_side = (self.paint("kitchen_" + h, h, 0.72) for h in KITCHEN_PAINT)
        hall_back, hall_side = (self.paint("hall_" + h, h, 0.72) for h in HALL_PAINT)
        self.interior_box(-5.3, -0.35, y + 0.2, y + 2.6, 3.4, kitchen_back, self.wood,
                          sides=(kitchen_back, kitchen_side))
        self.span("hood", (-3.2, y + 2.15, 1.95), (-1.6, y + 2.6, 2.1), self.white)
        self.span("hood_flue", (-2.65, y + 2.35, 2.1), (-2.15, y + 2.6, 3.0), self.white)
        self.span("upper_cabinet", (-5.0, y + 2.25, 1.6), (-3.6, y + 2.6, 2.5),
                  self.paint("maple_cabinet", "AE6639", 0.53))
        self.span("fridge", (-0.95, y + 1.8, 0), (-0.36, y + 2.55, 2.0), self.paint("fridge", "D6EBEA", 0.4))
        self.interior_box(-0.24, 3.0, y + 0.2, y + 3.4, 3.4, hall_back, self.wood, sides=(hall_back, hall_side))
        self.span("coat_rack", (1.6, y + 3.3, 1.6), (2.6, y + 3.38, 1.7), self.paint("post_wood", "8A5A35"))
        self.span("rug", (0.4, y + 0.6, 0.0), (2.0, y + 2.6, 0.03), self.paint("rug_red", "C8443A", 0.9))
        for a, b in side_windows:
            self.frame(a, b, y, 0.95, 2.35, self.trim, mullion=True)
            self.pane(a, b, y, 0.95, 2.35)
        self.span("path", (door[0], -9.0, 0), (door[1], y, 0.02), self.sidewalk)
        self.span("doorstep", (door[0] - 0.2, y - 0.6, 0), (door[1] + 0.2, y + 0.05, 0.03),
                  self.paint("step", "BDB3A6", 0.8))
        self.flower_bed(-5.3, -4.3, y - 0.8, y - 0.2)
        self.flower_bed(2.4, 6.2, y - 0.8, y - 0.2)
        self.bush(-0.2, y - 0.6, 0.7)
        self.sidewalk_x(-11.5, -9.0)
        self.road_x(-18.0, -11.5)
        self.fence_y(-9.0, 1.0, -6.4)
        self.fence_x(-15.0, -6.4, 1.6)
        self.facade_house(-16.0, -9.0, 3.0, storeys=1, wall=self.paint("neighbour_sky", "6FB7E8", 0.6, 0.1),
                          roof=self.paint("roof_navy", "2F4F86"), doors=[(-11.0, 1.2)],
                          glass=[(-14.0, 1.6, 0)])
        for x, y_ in ((-8.0, 0.0), (8.5, -1.5), (-13.0, -6.0), (11.0, 4.0)):
            self.tree(x, y_)
        self.bush(7.4, -0.3)
        self.kenney("suburban", "planter", (-10.5, -7.0, 0), 4.0, 0)
        self.street_light(9.0, -10.5, 0)
        for model, x, y_, a in (("building-type-i", 16.0, 4.0, 0), ("building-type-r", -6.0, -25.0, 180),
                                ("building-type-s", 6.0, -25.0, 180), ("building-type-t", 18.0, -25.0, 180)):
            self.background_house(model, x, y_, a)

    def screen(self, name, bottom_left, width, height, default):
        """A UV-mapped quad facing -Y that the episode's screens field drives; default is its idle picture."""
        x, y, z = bottom_left
        mat = self.bpy.data.materials.new(f"{self.name}.{name}_screen")
        nodes, links = mat.node_tree.nodes, mat.node_tree.links
        tex = nodes.new("ShaderNodeTexImage")
        tex.image = self.bpy.data.images.load(str(self.output / "screens" / default), check_existing=True)
        tex.image.pack()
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
            "default": f"screens/{default}",
            "centre": rounded((x + width / 2, y, z + height / 2)),
            "size": [width, height],
            "normal": rounded(obj.data.polygons[0].normal),
        }

    def anchors(self, room):
        for mark in TOWN_MARKS[room]:
            x, y, facing = MARKS[room][mark]
            obj = self.bpy.data.objects.new(f"{self.name}.mark.{mark}", None)
            obj.empty_display_size = 0.1
            self.marks.objects.link(obj)
            obj.location = (x, y, 0)
            obj.rotation_euler.z = math.radians(facing)
            self.spec["floor_marks"][mark] = {"object": obj.name, "location": rounded((x, y, 0)),
                                              "facing_deg": facing}
        for slot in TOWN_SLOTS.get(room, ()):
            point = SLOTS[room][slot]
            obj = self.bpy.data.objects.new(f"{self.name}.slot.{slot}", None)
            obj.empty_display_size = 0.1
            self.slots.objects.link(obj)
            obj.location = point
            self.spec["slots"][slot] = {"object": obj.name, "location": rounded(point)}

    def cameras_for(self, room, scene):
        """The room wide, and the subject presets framed on the room's focus mark as family_home frames them."""
        placements = {"wide": WIDES[room]}
        fx, fy, facing = MARKS[room][FOCUS[room]]
        for preset, (offset, aim, lens) in SUBJECT_CAMERAS.items():
            ox, oy, oz = turned(offset, facing)
            ax, ay, az = turned(aim, facing)
            placements[preset] = ((fx + ox, fy + oy, oz), (fx + ax, fy + ay, az), lens)
        for preset, (pos, target, lens) in placements.items():
            data = self.bpy.data.cameras.new(f"{self.name}.{preset}")
            data.sensor_fit = "VERTICAL"
            data.sensor_width = data.sensor_height = 36.0
            data.lens = lens
            data.clip_start = 0.035
            data.clip_end = 300
            obj = self.bpy.data.objects.new(f"{self.name}.camera.{preset}", data)
            self.cameras.objects.link(obj)
            obj.location = pos
            obj.rotation_euler = (self.Vector(target) - self.Vector(pos)).to_track_quat("-Z", "Y").to_euler()
            self.spec["cameras"][preset] = {
                "object": obj.name,
                "location": rounded(pos),
                "target": rounded(target),
                "lens_mm": lens,
                "sensor_width_mm": 36.0,
                "sensor_fit": "VERTICAL",
            }
            if preset == "wide":
                scene.camera = obj

    def world(self, room, scene):
        """The Poly Haven sky for an exterior room, a soft grey-blue backdrop indoors."""
        world = scene.world = self.bpy.data.worlds.new(self.name + ".world")
        self.spec["world"] = world.name
        tree = world.node_tree
        background = tree.nodes["Background"]
        if room not in EXTERIORS:
            background.inputs["Color"].default_value = (0.26, 0.31, 0.38, 1)
            return
        sky = tree.nodes.new("ShaderNodeTexEnvironment")
        sky.image = self.bpy.data.images.load(str(SKY), check_existing=True)
        sky.image.pack()
        mapping = tree.nodes.new("ShaderNodeMapping")
        mapping.inputs["Rotation"].default_value = (0, 0, math.radians(200))
        coords = tree.nodes.new("ShaderNodeTexCoord")
        tree.links.new(coords.outputs["Generated"], mapping.inputs["Vector"])
        tree.links.new(mapping.outputs["Vector"], sky.inputs["Vector"])
        tree.links.new(sky.outputs["Color"], background.inputs["Color"])
        self.credits.append({
            "object": world.name,
            "title": "Kloofendal 48d Partly Cloudy (Pure Sky)",
            "author": "Greg Zaal, sky edits Jarod Guest (Poly Haven)",
            "licence": "CC0-1.0",
            "source": "https://polyhaven.com/a/kloofendal_48d_partly_cloudy_puresky",
            "file": "asset-library/downloads/polyhaven-hdri-kloofendal_48d_partly_cloudy_puresky/"
                    "kloofendal_48d_partly_cloudy_puresky_2k.exr",
        })

    def build_room(self, room):
        scene = self.start(room)
        getattr(self, room)()
        self.anchors(room)
        self.cameras_for(room, scene)
        self.world(room, scene)
        look.apply_look(scene, "day", None, aspect=PICTURE)
        lights = self.collection(self.spec["preview_lighting"], scene.collection)
        for obj in list(scene.collection.objects):
            if obj.type == "LIGHT":
                lights.objects.link(obj)
                scene.collection.objects.unlink(obj)
        missing = set(TOWN_SCREENS.get(room, ())) ^ set(self.spec["screens"])
        if missing:
            raise ValueError(f"{room}: screens {sorted(missing)} do not match TOWN_SCREENS")

    def package(self):
        draw_defaults(self.bpy, self.output / "screens")
        self.common_materials()
        for room in ROOMS:
            self.build_room(room)
        self.bpy.context.window.scene = self.scenes[ROOMS[0]]
        self.bpy.data.scenes.remove(self.empty_scene)
        for image in self.bpy.data.images:
            if image.source == "FILE" and not image.packed_file:
                image.pack()
        self.bpy.data.orphans_purge(do_recursive=True)
        self.bpy.context.preferences.filepaths.save_version = 0
        self.bpy.ops.wm.save_as_mainfile(filepath=str(self.output / "town.blend"))
        template = house.make_manifest(house.GLB_HEIGHT)
        manifest = {
            "schema": template["schema"],
            "set": "town",
            "blend": "town.blend",
            "coordinates": template["coordinates"],
            "scale": template["scale"],
            "picture_size": list(self.picture["resolution"]),
            "sources": {kit: {"name": f"Kenney {title}", "license": "CC0-1.0", "url": url}
                        for kit, (_, title, url) in KITS.items()},
            "rooms": self.specs,
            "credits": self.credits,
        }
        (self.output / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
                                                   encoding="utf-8")
        return manifest

    def render_previews(self, rooms=ROOMS):
        """Render every camera of each room at the vertical_full picture, the wide with stand-ins on the marks."""
        paths = []
        for room in rooms:
            scene = self.scenes[room]
            self.bpy.context.window.scene = scene
            figures = stand_ins(self.bpy, scene, self.specs[room])
            fit, sensor, shift_x, shift_y = look.camera_sensor_shift(PICTURE)
            scene.render.image_settings.file_format = "PNG"
            for preset, relative in self.specs[room]["previews"].items():
                camera = scene.camera = self.bpy.data.objects[self.specs[room]["cameras"][preset]["object"]]
                camera.data.sensor_fit, camera.data.sensor_height = fit, sensor
                camera.data.shift_x, camera.data.shift_y = shift_x, shift_y
                figures.hide_render = preset != "wide"
                path = self.output / relative
                path.parent.mkdir(exist_ok=True)
                scene.render.filepath = str(path)
                self.bpy.ops.render.render(write_still=True, scene=scene.name)
                paths.append(path)
        contact_sheet(paths, self.output / "previews/sheet.png", columns=len(PRESETS), tile_width=360)
        return paths


def stand_ins(bpy, scene, spec):
    """Blocky 1.8 m figures on the marks (seated on the seat marks) so a preview shows the scale."""
    from cf.rbx.plan import SEAT_HEIGHT_M

    collection = bpy.data.collections.new(spec["collection"] + ".stand_ins")
    scene.collection.children.link(collection)
    skin = bpy.data.materials.new("stand_in_skin")
    skin.diffuse_color = (0.95, 0.78, 0.2, 1)
    next(n for n in skin.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs["Base Color"].default_value = \
        skin.diffuse_color
    shirt = bpy.data.materials.new("stand_in_shirt")
    shirt.diffuse_color = (0.1, 0.35, 0.9, 1)
    next(n for n in shirt.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs["Base Color"].default_value = \
        shirt.diffuse_color
    for name, mark in spec["floor_marks"].items():
        x, y, _ = mark["location"]
        seat = SEAT_HEIGHT_M["town"].get(name)
        base = 0.0 if seat is None else seat - 0.42
        parts = [((0, 0, 0.375), (0.6, 0.3, 0.75), shirt) if seat is None else
                 ((0, 0.3, seat - 0.1), (0.6, 0.75, 0.2), shirt),
                 ((0, 0, base + 1.05), (0.6, 0.3, 0.6), shirt),
                 ((0, 0, base + 1.575), (0.42, 0.42, 0.45), skin)]
        for i, (centre, size, mat) in enumerate(parts):
            mesh = bpy.data.meshes.new(f"stand_in.{name}.{i}")
            hx, hy, hz = (s / 2 for s in size)
            mesh.from_pydata([(sx * hx, sy * hy, sz * hz) for sz in (-1, 1) for sx, sy in
                              ((-1, -1), (1, -1), (1, 1), (-1, 1))], [],
                             [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)])
            mesh.materials.append(mat)
            obj = bpy.data.objects.new(mesh.name, mesh)
            collection.objects.link(obj)
            turn = math.radians(mark["facing_deg"])
            cx, cy, cz = centre
            obj.location = (x + cx * math.cos(turn) - cy * math.sin(turn),
                            y + cx * math.sin(turn) + cy * math.cos(turn), cz)
            obj.rotation_euler.z = turn
    return collection


def chalkboard(bpy, path, *, lines=(), tallies=0, total=None, size=(2048, 810)):
    """Render a chalkboard picture: chalk lines of text at the left, tally groups and a big count at the right.

    A single line with no tallies is written larger and centred, so it reads in a wide shot."""
    big = len(lines) == 1 and not tallies
    _render_card(bpy, path, size, (0.035, 0.11, 0.07), [
        *((text, CHALK_FONT, (0.2, 0.3) if big else (0.05, 0.58 - 0.36 * i), 1.1 if big else 0.8, (1, 1, 1))
          for i, text in enumerate(lines)),
        *((str(total), CHALK_FONT, (0.62, 0.1), 0.9, (1.0, 0.85, 0.3)) for _ in ([total] if total else ())),
    ], strokes=_tally_strokes(tallies))


def _tally_strokes(count):
    strokes = []
    for i in range(count):
        group, n = divmod(i, 5)
        col, row = group % 5, group // 5
        x = 0.56 + col * 0.088
        y = 0.86 - row * 0.115
        if n < 4:
            strokes.append(((x + n * 0.016, y - 0.08), (x + n * 0.016 + 0.004, y)))
        else:
            strokes.append(((x - 0.01, y - 0.02), (x + 0.065, y - 0.06)))
    return strokes


def monitor_code(bpy, path, size=(1600, 924)):
    """Green code on a black terminal: indented rows of short and long tokens."""
    blocks = []
    widths = (0.12, 0.2, 0.07, 0.15, 0.1, 0.24, 0.05)
    for row in range(16):
        indent = (0, 1, 2, 2, 1, 2, 3, 3, 2, 1, 0, 1, 2, 1, 0, 1)[row] * 0.05
        x = 0.05 + indent
        for k in range(1 + (row * 7) % 4):
            w = widths[(row + k * 3) % len(widths)]
            colour = ((0.1, 1.0, 0.35), (0.05, 0.7, 0.25), (0.7, 1.0, 0.3))[(row + k) % 3]
            blocks.append(((x, 0.92 - row * 0.056), (x + w, 0.92 - row * 0.056 + 0.026), colour))
            x += w + 0.03
    blocks.append(((0.05, 0.92 - 16 * 0.056), (0.075, 0.92 - 16 * 0.056 + 0.034), (0.1, 1.0, 0.35)))
    _render_card(bpy, path, size, (0.0, 0.02, 0.01), [], blocks=blocks)


def _render_card(bpy, path, size, background, texts, *, strokes=(), blocks=()):
    """An orthographic render of a flat card 1 unit wide: texts (string, font, (x, y), height, rgb) and boxes
    in card units from the bottom-left, onto a PNG of size pixels."""
    width, height = size
    aspect = height / width
    scene = bpy.data.scenes.new("card")
    previous = bpy.context.window.scene
    bpy.context.window.scene = scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x, scene.render.resolution_y = width, height
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = "Standard"
    scene.world = bpy.data.worlds.new("card")
    scene.world.node_tree.nodes["Background"].inputs["Color"].default_value = (*background, 1)

    def emissive(rgb):
        mat = bpy.data.materials.new("card_ink")
        nodes = mat.node_tree.nodes
        emit = nodes.new("ShaderNodeEmission")
        emit.inputs["Color"].default_value = (*rgb, 1)
        mat.node_tree.links.new(emit.outputs[0], nodes["Material Output"].inputs["Surface"])
        return mat

    def quad(a, b, mat, z=0.0):
        (x0, y0), (x1, y1) = a, b
        mesh = bpy.data.meshes.new("card_quad")
        mesh.from_pydata([(x0, y0 * aspect, z), (x1, y0 * aspect, z), (x1, y1 * aspect, z), (x0, y1 * aspect, z)],
                         [], [(0, 1, 2, 3)])
        mesh.materials.append(mat)
        obj = bpy.data.objects.new("card_quad", mesh)
        scene.collection.objects.link(obj)
        return obj

    for (x0, y0), (x1, y1), rgb in blocks:
        quad((x0, y0), (x1, y1), emissive(rgb), 0.01)
    chalk = emissive((0.95, 0.95, 0.92))
    for (x0, y0), (x1, y1) in strokes:
        dx, dy = x1 - x0, (y1 - y0) * aspect
        length = math.hypot(dx, dy)
        obj = quad((0, -0.004 / aspect), (length, 0.004 / aspect), chalk, 0.01)
        obj.location = (x0, y0 * aspect, 0)
        obj.rotation_euler.z = math.atan2(dy, dx)
    for text, font, (x, y), size_, rgb in texts:
        curve = bpy.data.curves.new("card_text", "FONT")
        curve.body = text
        curve.font = bpy.data.fonts.load(str(font), check_existing=True)
        curve.size = size_ * aspect
        obj = bpy.data.objects.new("card_text", curve)
        obj.location = (x, y * aspect, 0.02)
        curve.materials.append(emissive(rgb))
        scene.collection.objects.link(obj)
    camera = bpy.data.objects.new("card_camera", bpy.data.cameras.new("card_camera"))
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = 1.0
    camera.location = (0.5, aspect / 2, 5)
    scene.collection.objects.link(camera)
    scene.camera = camera
    scene.render.filepath = str(path)
    scene.render.image_settings.file_format = "PNG"
    bpy.ops.render.render(write_still=True, scene=scene.name)
    bpy.context.window.scene = previous
    bpy.data.scenes.remove(scene)


def draw_defaults(bpy, folder):
    chalkboard(bpy, folder / "board_default.png", lines=["2+2=?"])
    monitor_code(bpy, folder / "monitor_default.png")


def build():
    output = series_root() / "sets" / "town"
    output.mkdir(parents=True, exist_ok=True)
    builder = TownBuilder(output)
    builder.package()
    builder.render_previews()


if __name__ == "__main__":
    build()
