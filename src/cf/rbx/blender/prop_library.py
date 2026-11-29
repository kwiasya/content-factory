"""Build and extend the Roblox family prop manifest from downloaded and original GLBs.

Run in headless Blender with --python-use-system-env. Repeat --downloads to search
multiple source directories; the cast accessories folder is always searched too. Existing manifest rows and
their files are preserved.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import math
import os
import shutil
import struct
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path
from types import SimpleNamespace

import bpy
from mathutils import Matrix, Vector

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from cf.rbx.actions import load_library
from cf.rbx.blender.actions import bind_action
from cf.rbx.blender.build import prop_object
from cf.rbx.blender.cast import append_character
from cf.rbx.blender.props import HAND_BONES
from cf.rbx.props import CATALOGUE, EXTRAS_SCHEMA, SCHEMA, glb_credit, load_props, props_path

GRIP_ROLE = "big_bro"
GRIP_CLIP = "idle"
GRIP_BELOW_M = 0.16
GRIP_FORWARD_M = 0.05
GRIP_OUT_M = 0.03


HAND_CONTACT = {
    "ps5": (.09, .15, .46),
    "dualsense": (.090, .160, .066),
    "iphone": (.040, .130, .11),
    "rc_truck": (.16, .18, .29),
    "game_case": (.065, .125, .15),
    "transmitter": (.056, .143, .052),
    "paintbrush": (.00, .160, .08),
    "paint_tray": (.145, .176, .022),
    "plate": (.17, .176, .020),
    "cloche": (.00, .133, .218),
    "sponge": (.045, .146, .022),
    "basketball": (.09, .184, .122),
    "dishes": (.12, .177, .065),
    "tea_towel": (.075, .158, .018),
    "short_cable": (.209, .144, .012),
    "cable_plug": (.032, .153, .013),
    "tv_remote": (.035, .110, .024),
    "tv_remote_2": (.035, .110, .024),
    "router": (.10, .160, .030),
    "hot_sauce": (.000, .120, .120),
    "letter": (.000, .110, .004),
    "tray": (.170, .176, .022),
    "chalk": (.000, .040, .008),
}


def grips(height: float, prop_id: str = "") -> dict:
    """Express idle contact in bone space, mirroring the outside distance per hand.

    HAND_CONTACT measures how far the model origin is outside and ahead of the joint,
    and how far up the model the fist meets the handle or rim.
    """
    bpy.ops.wm.read_factory_settings(use_empty=True)
    rig = bpy.data.objects[append_character(GRIP_ROLE).armature]
    library = load_library()
    bind_action(rig, library, library.resolve(clip=GRIP_CLIP))
    bpy.context.scene.frame_set(0)
    outside, ahead, above = HAND_CONTACT.get(prop_id, (GRIP_OUT_M, GRIP_FORWARD_M, GRIP_BELOW_M + height / 2))
    out = {}
    for hand, bone in HAND_BONES.items():
        turn = (rig.matrix_world @ rig.pose.bones[bone].matrix).to_3x3().normalized().inverted()
        side = outside if hand == "right" else -outside
        offset = turn @ Vector((side, ahead, -above))
        out[hand] = {"offset": [round(v, 3) for v in offset],
                     "rotation_deg": [round(math.degrees(a), 1) for a in turn.to_euler("XYZ")]}
    return out


def model_height(file: Path, size_m: float) -> float:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    root = prop_object(bpy.context.scene, "measure", SimpleNamespace(file=file, size_m=size_m))
    bpy.context.view_layer.update()
    tops = [(obj.matrix_world @ Vector(corner)).z for obj in root.children for corner in obj.bound_box]
    return max(tops) - root.matrix_world.translation.z


CARRY = {
    "rc_truck": (-.2326, 0, .2468),
    "paint_tray": (0, -.018, .020),
    "plate": (0, 0, .016),
    "cloche": (0, 0, .226),
}
TRUCK_WHEEL_PARTS = ("Chevrons", "Sidewall", "Beadlock ring", "Hex hub", "Wheel rim")
VEHICLES = {
    "rc_truck": {"nose": "+X", "axle": "Y", "wheel_radius_m": .098, "wheels": [
        [part + (f".{i:03d}" if i else "") for part in TRUCK_WHEEL_PARTS]
        + [f"Rim bolt.{b:03d}" if b else "Rim bolt" for b in range(6 * i, 6 * i + 6)] for i in range(4)]},
}
COPIES = {"plate_2": "plate", "plate_3": "plate", "plate_4": "plate", "iphone_2": "iphone"}
CAR_SEAT = (-.45, -.2)
CAR_HALF = (1.1, 2.5)
VEHICLES.update({car: {"nose": "+Y", "axle": "X", "wheel_radius_m": .38,
                       "wheels": [[f"{car} {part} {i}" for part in ("tyre", "hub", "spoke")] for i in range(4)]}
                 for car in ("driver_car", "police_car")})
CAST_ORIGINALS = {"teacher_glasses", "teacher_glasses_cracked"}
KENNEY = {
    "laptop": ("Laptop", "Furniture Kit", "kenney-furniture-kit/extracted/Models/GLTF format"),
    "coffee_cup": ("Coffee cup", "Food Kit", "kenney-food-kit/extracted/Models/GLB format"),
}
SCREENS = {"laptop": {"object": "Laptop screen", "uv_bounds": [0, 0, 1, 1]}}
SCREEN_ASPECT = 0.9 / 0.52
SCREEN_LIFT_M = 0.004
TRUCK_HASH = "77f52eb22f53cd943ec5aab4c533413f600ee201e450e4a92a4530ac98969e09"


def _material(name, rgb, *, metal=0., roughness=.48, glow=None):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*rgb, 1.)
    shader = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    shader.inputs["Base Color"].default_value = mat.diffuse_color
    shader.inputs["Metallic"].default_value = metal
    shader.inputs["Roughness"].default_value = roughness
    if glow:
        shader.inputs["Emission Color"].default_value = (*glow, 1.)
        shader.inputs["Emission Strength"].default_value = 1.
    return mat


def _box(name, dimensions, centre, mat, bevel=.004):
    bpy.ops.mesh.primitive_cube_add(size=1, location=centre)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = dimensions
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(mat)
    edge = obj.modifiers.new("Rounded edges", "BEVEL")
    edge.width, edge.segments = bevel, 3
    obj.modifiers.new("Face normals", "WEIGHTED_NORMAL")
    return obj


def _turned(name, profile, mat, centre=(0, 0, 0), sides=40):
    """Revolve a closed cross-section (radius, z) around the vertical axis."""
    verts = [(r * math.cos(i * math.tau / sides), r * math.sin(i * math.tau / sides), z)
             for r, z in profile for i in range(sides)]
    faces = []
    for row in range(len(profile)):
        lower = row * sides
        upper = (row + 1) % len(profile) * sides
        for i in range(sides):
            j = (i + 1) % sides
            faces.append((lower + i, lower + j, upper + j, upper + i))
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = centre
    obj.data.materials.append(mat)
    return obj


def _tube(name, points, radius, mat, *, closed=False):
    curve = bpy.data.curves.new(name, "CURVE")
    curve.dimensions = "3D"
    curve.resolution_u = 1
    curve.bevel_depth, curve.bevel_resolution = radius, 2
    path = curve.splines.new("POLY")
    path.points.add(len(points) - 1)
    for point, xyz in zip(path.points, points):
        point.co = (*xyz, 1)
    path.use_cyclic_u = closed
    obj = bpy.data.objects.new(name, curve)
    bpy.context.scene.collection.objects.link(obj)
    obj.data.materials.append(mat)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.ops.object.convert(target="MESH")


def _plate(scale, z, ceramic, rim):
    profile = [(0, 0), (.144, 0), (.17, .004), (.236, .022),
               (.24, .028), (.233, .032), (.195, .016), (0, .016)]
    _turned("Glazed stoneware", [(r * scale, h * scale) for r, h in profile], ceramic, (0, 0, z))
    _turned("Painted rim", [(.229 * scale, .0314 * scale), (.234 * scale, .0324 * scale),
                            (.232 * scale, .033 * scale)], rim, (0, 0, z))


def _plug(x, direction, housing, metal, core, *, usb_a=False):
    w, h = (.024, .010) if usb_a else (.018, .007)
    _box("Strain relief", (.018, .016, .014), (x, 0, .012), housing, .003)
    _box("Grip", (.033, w + .009, .023), (x + direction * .02, 0, .012), housing)
    _box("Connector shell", (.017, w, h), (x + direction * .045, 0, .012), metal, .002)
    _box("Contact insert", (.002, w * .76, h * .48), (x + direction * .053, 0, .012), core, .0005)


def _remote(second, graphite, white, red, teal):
    """A TV remote lying flat, IR window towards +Y; the second has a light body and teal keys."""
    body = _material("Remote casing", (.80, .82, .84) if second else (.035, .038, .045), roughness=.4)
    keys = teal if second else white
    _box("Remote casing", (.052, .18, .022), (0, 0, .011), body, .008)
    _box("IR window", (.034, .006, .010), (0, .091, .013), graphite, .002)
    _box("Power button", (.012, .012, .006), (.014, .07, .024), red, .002)
    for dx, dy, w, h in ((0, .035, .026, .009), (0, .035, .009, .026)):
        _box("Direction pad", (w, h, .005), (dx, dy, .024), keys, .002)
    _box("OK button", (.008, .008, .007), (0, .035, .025), graphite if second else red, .002)
    for row in range(4):
        for col in range(3):
            _box("Number key", (.010, .008, .005), ((col - 1) * .015, -.008 - row * .014, .024), keys, .0015)
    _box("Channel rocker", (.010, .026, .006), (.016, -.068, .024), keys, .002)
    _box("Volume rocker", (.010, .026, .006), (-.016, -.068, .024), keys, .002)


def _router(graphite, white):
    """A WiFi router: flat case, three antennae up at the back, status LEDs and a power port."""
    case = _material("Router case", (.06, .065, .075), roughness=.35)
    led = _material("Status LED", (.10, .95, .35), glow=(.10, .95, .35))
    _box("Router case", (.24, .16, .04), (0, 0, .02), case, .008)
    _box("Router top panel", (.22, .14, .004), (0, 0, .041), graphite, .002)
    for i, x in enumerate((-.08, 0, .08)):
        antenna = _box("Antenna", (.014, .010, .16), (x, .072, .118), case, .004)
        antenna.name = "Antenna" + (f".{i:03d}" if i else "")
        _box("Hinge", (.022, .016, .018), (x, .072, .045), graphite, .003)
    for i in range(4):
        _box("Status LED", (.012, .004, .006), (-.06 + i * .03, -.081, .028), led, .001)
    _box("Power port", (.016, .004, .012), (.095, .081, .018), white, .001)


def _hot_sauce(white):
    """A blocky red hot-sauce bottle with a cream label and a chili on its front."""
    sauce = _material("Hot sauce", (.78, .04, .03), roughness=.25)
    cap = _material("Bottle cap", (.08, .30, .10))
    chili = _material("Chili red", (.92, .10, .03))
    stem = _material("Chili stem", (.20, .62, .12))
    _box("Hot sauce bottle", (.055, .055, .12), (0, 0, .06), sauce, .010)
    _box("Bottle shoulder", (.040, .040, .02), (0, 0, .13), sauce, .008)
    _box("Bottle neck", (.022, .022, .035), (0, 0, .157), sauce, .004)
    _box("Bottle cap", (.028, .028, .022), (0, 0, .185), cap, .005)
    _box("Label", (.058, .058, .060), (0, 0, .065), white, .006)
    for i, (x, z) in enumerate(((-.012, .076), (-.004, .068), (.005, .062), (.013, .058))):
        piece = _box("Chili", (.010, .004, .011 - i * .0015), (x, -.0305, z), chili, .002)
        piece.name = "Chili" + (f".{i:03d}" if i else "")
    _box("Chili stem", (.006, .004, .008), (-.017, -.0305, .083), stem, .001)


def _car(car):
    """A blocky Roblox car, nose +Y, built round the driver's seat: the seat top (.42 m) stands over the origin.

    The wheel parts carry the prop id, so two cars can share a shot. Two specks at opposite corners centre the bounds on the seat, since the library puts a model's bottom
    centre at its origin. The cabin has no glass, so the driver shows through the open windows."""
    police = car == "police_car"
    sx, sy = CAR_SEAT
    paint = _material("Car paint", (.95, .95, .95) if police else (.95, .42, .05), roughness=.35)
    trim = _material("Car trim", (.02, .05, .25) if police else (.08, .08, .09), roughness=.4)
    seat = _material("Seat cloth", (.12, .12, .14), roughness=.8)
    tyre = _material("Tyre rubber", (.03, .03, .035), roughness=.9)
    hub = _material("Hub silver", (.75, .78, .8), metal=.6, roughness=.3)
    lamp = _material("Headlamp", (1., .95, .7), glow=(1., .95, .7))
    tail = _material("Tail lamp", (.9, .05, .03), glow=(.9, .05, .03))

    def box(name, a, b, mat, bevel=.03):
        centre = [(p + q) / 2 - o for p, q, o in zip(a, b, (sx, sy, 0))]
        return _box(name, [abs(q - p) for p, q in zip(a, b)], centre, mat, bevel)

    box("Chassis", (-1.0, -2.3, .25), (1.0, 2.3, .45), trim)
    box("Hood", (-1.0, .9, .45), (1.0, 2.3, 1.0), paint, .06)
    box("Trunk", (-1.0, -2.3, .45), (1.0, -1.45, 1.0), paint, .06)
    for x in (-1.0, .9):
        box("Door panel", (x, -1.45, .45), (x + .1, .9, .98), paint, .03)
    box("Cabin floor", (-.9, -1.45, .25), (.9, .9, .3), seat)
    box("Dashboard", (-.9, .65, .62), (.9, .9, 1.02), trim)
    box("Roof", (-1.0, -1.45, 1.72), (1.0, .75, 1.84), paint, .05)
    for x in (-1.0, .9):
        for y0, y1 in ((.7, .85), (-1.45, -1.3)):
            box("Pillar", (x, y0, .98), (x + .1, y1, 1.72), paint, .02)
    box("Windscreen frame", (-1.0, .75, .98), (1.0, .85, 1.04), paint, .02)
    for x in (sx, -sx):
        box("Seat cushion", (x - .27, sy - .25, .3), (x + .27, sy + .25, .42), seat, .04)
        box("Seat back", (x - .27, sy - .38, .42), (x + .27, sy - .25, 1.15), seat, .04)
    box("Rear bench", (-.85, -1.4, .3), (.85, -.85, .42), seat, .04)
    box("Steering column", (sx - .04, .45, .78), (sx + .04, .7, .86), trim, .01)
    wheel = _turned("Steering wheel", [(.2, -.02), (.2, .02), (.16, .02), (.16, -.02)], trim,
                    (0, .45 - sy, .95), 24)
    wheel.rotation_euler.x = math.radians(65)
    for x in (-.75, .55):
        box("Headlamp", (x, 2.28, .7), (x + .2, 2.32, .85), lamp, .01)
        box("Tail lamp", (x, -2.32, .7), (x + .2, -2.28, .85), tail, .01)
    box("Bumper", (-1.05, 2.25, .3), (1.05, 2.4, .5), trim, .03)
    box("Bumper", (-1.05, -2.4, .3), (1.05, -2.25, .5), trim, .03)
    if police:
        box("Livery", (-1.02, -1.45, .55), (1.02, .9, .72), trim, .01)
        box("Light bar base", (-.6, -.5, 1.84), (.6, -.25, 1.9), trim, .01)
        red = _material("Light bar red", (1., .04, .04), glow=(1., .04, .04))
        blue = _material("Light bar blue", (.05, .25, 1.), glow=(.05, .25, 1.))
        box("Light bar red", (-.55, -.48, 1.9), (-.02, -.27, 2.02), red, .015)
        box("Light bar blue", (.02, -.48, 1.9), (.55, -.27, 2.02), blue, .015)
        box("Push bar", (-.6, 2.4, .35), (.6, 2.5, .8), trim, .02)
    for i, (x, y) in enumerate(((-.95, 1.45), (.95, 1.45), (-.95, -1.45), (.95, -1.45))):
        centre = (x - sx, y - sy, .38)
        rubber = _turned(f"{car} tyre {i}", [(.38, -.15), (.38, .15), (.24, .15), (.24, -.15)], tyre, centre, 32)
        cap = _turned(f"{car} hub {i}", [(.24, -.13), (.24, .155), (0, .155), (0, -.13)], hub, centre, 24)
        for obj in (rubber, cap):
            obj.rotation_euler.y = math.radians(90)
        spoke = _box(f"{car} spoke {i}", (.32, .06, .4), (centre[0] + math.copysign(.02, x), centre[1], centre[2]),
                     trim, .01)
        spoke.name = f"{car} spoke {i}"
    hx, hy = CAR_HALF
    e = 1e-4
    mesh = bpy.data.meshes.new("Seat balance")
    low = (-hx - abs(sx), -hy - abs(sy))
    mesh.from_pydata([(low[0], low[1], 0), (low[0] + e, low[1], 0), (low[0], low[1] + e, 0),
                      (-low[0], -low[1], 0), (-low[0] - e, -low[1], 0), (-low[0], -low[1] - e, 0)], [],
                     [(0, 1, 2), (3, 4, 5)])
    mesh.materials.append(trim)
    speck = bpy.data.objects.new("Seat balance", mesh)
    bpy.context.scene.collection.objects.link(speck)


def _tray(white):
    """A waiter's tray with a burger, fries and a soda."""
    tray = _material("Tray", (.55, .3, .12), roughness=.4)
    _box("Tray", (.46, .32, .018), (0, 0, .009), tray, .006)
    for y in (-.155, .155):
        _box("Tray rim", (.46, .012, .03), (0, y, .02), tray, .004)
    for x in (-.225, .225):
        _box("Tray rim", (.012, .32, .03), (x, 0, .02), tray, .004)
    _plate(.45, .018, white, _material("Plate rim", (.03, .4, .43)))
    bun = _material("Bun", (.85, .45, .12))
    _turned("Bun base", [(.055, 0), (.055, .02), (0, .02)], bun, (-.07, 0, .03), 20)
    _turned("Patty", [(.06, 0), (.06, .018), (0, .018)], _material("Patty", (.25, .1, .04)), (-.07, 0, .05), 20)
    _turned("Cheese", [(.062, 0), (.062, .005), (0, .005)], _material("Cheese", (1., .75, .1)), (-.07, 0, .068), 20)
    _turned("Bun top", [(.058, 0), (.05, .03), (.02, .042), (0, .044)], bun, (-.07, 0, .073), 20)
    box = _material("Fries box", (.85, .08, .06))
    _box("Fries box", (.06, .04, .07), (.07, -.06, .053), box, .004)
    fry = _material("Fries", (1., .8, .2))
    for i in range(5):
        _box("Fry", (.008, .008, .06), (.05 + i * .01, -.06, .1 + (i % 2) * .01), fry, .001)
    _turned("Soda cup", [(.035, 0), (.045, .12), (0, .12)], white, (.1, .07, .018), 20)
    _turned("Soda lid", [(.047, 0), (.047, .01), (0, .012)], _material("Soda lid", (.1, .45, .9)), (.1, .07, .138), 20)
    _box("Straw", (.008, .008, .08), (.11, .07, .18), _material("Straw", (.95, .2, .3)), .002)


def _letter(white):
    """A sealed envelope lying flat with a red stamp."""
    paper = _material("Envelope", (.97, .93, .82), roughness=.8)
    _box("Envelope", (.24, .15, .006), (0, 0, .003), paper, .002)
    flap = _material("Envelope flap", (.9, .85, .72), roughness=.8)
    for side in (-1, 1):
        stripe = _box("Flap fold", (.135, .006, .002), (side * .055, .035, .0065), flap, .0005)
        stripe.rotation_euler.z = math.radians(side * -28)
    _box("Stamp", (.035, .04, .002), (.085, .045, .0065), _material("Stamp", (.85, .12, .1)), .0005)


def _nameplate(red):
    """A black desk plaque on a walnut foot, a gold crown with gems on both faces, no text."""
    walnut = _material("Walnut foot", (.30, .14, .05), roughness=.55)
    plaque = _material("Plaque black", (.03, .03, .035), roughness=.35)
    gold = _material("Crown gold", (1., .72, .06), metal=.3, roughness=.35)
    blue = _material("Crown sapphire", (.05, .35, .95))
    _box("Walnut foot", (.32, .08, .022), (0, 0, .011), walnut, .004)
    _box("Plaque", (.30, .026, .11), (0, 0, .077), plaque, .004)
    for side in (-1, 1):
        y = side * .0145
        _box("Crown band", (.13, .004, .03), (0, y, .052), gold, .001)
        for x, edge, lean in ((-.05, .036, 12), (0, .046, 0), (.05, .036, -12)):
            spike = _box("Crown point", (edge, .004, edge), (x, y, .067), gold, .001)
            spike.rotation_euler = (0, math.radians(45 + lean), 0)
            tip = math.hypot(edge, edge) / 2
            _box("Crown pearl", (.013, .005, .013),
                 (x - math.sin(math.radians(lean)) * tip, y, .067 + math.cos(math.radians(lean)) * tip), gold, .003)
        for x, gem in ((-.038, blue), (0, red), (.038, blue)):
            _box("Crown gem", (.016, .006, .014), (x, y + side * .001, .052), gem, .002)


def _folder(white):
    """A closed manila folder lying flat with a few papers sticking out of it."""
    manila = _material("Manila folder", (.93, .72, .32), roughness=.75)
    paper = _material("Paper", (.97, .97, .95), roughness=.85)
    _box("Folder back", (.34, .24, .004), (0, 0, .002), manila, .001)
    for i, (dx, dy, turn) in enumerate(((.014, .03, 4), (-.01, .022, -3), (.004, .014, 1))):
        sheet = _box("Paper", (.30, .22, .002), (dx, dy, .005 + i * .002), paper, .0005)
        sheet.rotation_euler.z = math.radians(turn)
    _box("Folder front", (.33, .235, .004), (-.004, -.004, .013), manila, .001)
    _box("Folder tab", (.09, .018, .004), (-.08, .1245, .013), manila, .001)
    _box("Label", (.07, .012, .001), (-.08, .123, .0155), white, .0003)


def _laptop_screen(size_m):
    """Rename the Kenney laptop's mesh, darken the lid panel into a bezel and lay a UV-mapped screen quad on it,
    0.9 x 0.52 in shape, facing the user at -Y, SCREEN_LIFT_M off the panel once the model is size_m across, so the
    two never flicker."""
    body = next(o for o in bpy.data.objects if o.type == "MESH")
    body.name = "Laptop body"
    bezel = body.data.materials["metal"]
    shader = next(n for n in bezel.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    shader.inputs["Base Color"].default_value = (.02, .022, .028, 1.)
    bezel.name = "Laptop bezel"
    world = body.matrix_world
    index = list(body.data.materials).index(bezel)
    panel = [p for p in body.data.polygons if p.material_index == index]
    corners = [world @ body.data.vertices[i].co for p in panel for i in p.vertices]
    extent = [world @ Vector(c) for c in body.bound_box]
    scale = size_m / max(max(c[i] for c in extent) - min(c[i] for c in extent) for i in range(3))
    normal = (world.to_3x3() @ panel[0].normal).normalized()
    low = min(corners, key=lambda v: v.z)
    high = max(corners, key=lambda v: v.z)
    x0, x1 = min(v.x for v in corners), max(v.x for v in corners)
    up = Vector((0, high.y - low.y, high.z - low.z))
    height = up.length
    width = min(x1 - x0, height * SCREEN_ASPECT)
    if width < height * SCREEN_ASPECT:
        height = width / SCREEN_ASPECT
    up.normalize()
    middle = Vector(((x0 + x1) / 2, (low.y + high.y) / 2, (low.z + high.z) / 2)) + normal * SCREEN_LIFT_M / scale
    right = Vector((1, 0, 0))
    verts = [middle + right * sx * width / 2 + up * sy * height / 2 for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    mesh = bpy.data.meshes.new("Laptop screen")
    mesh.from_pydata(verts, [], [(0, 1, 2, 3)])
    uv = mesh.uv_layers.new(name="UVMap")
    for point, coord in zip(uv.data, ((0, 0), (1, 0), (1, 1), (0, 1))):
        point.uv = coord
    mesh.materials.append(_material("Laptop screen off", (.015, .03, .07), roughness=.25))
    screen = bpy.data.objects.new("Laptop screen", mesh)
    bpy.context.scene.collection.objects.link(screen)


def _export_kenney(prop_id, source, target):
    """Re-export a Kenney CC0 model with its colours embedded and Kenney's credit; the laptop gains its screen."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(source))
    title, kit, _ = KENNEY[prop_id]
    slug = kit.lower().replace(" ", "-")
    credit = {"title": f"{title} (Kenney {kit})", "author": "Kenney", "licence": "CC0-1.0",
              "source": f"https://kenney.nl/assets/{slug} ({source.name})"}
    modification = None
    if prop_id == "laptop":
        _laptop_screen(CATALOGUE[prop_id][1])
        modification = "Dark bezel and a UV-mapped screen quad on the lid that episode screens drive."
    _export(target, credit, modification=modification)


def _original_model(prop_id):
    graphite = _material("Graphite", (.027, .036, .048))
    silver = _material("Brushed silver", (.57, .67, .75), metal=.72, roughness=.27)
    teal = _material("Turquoise glaze", (.025, .40, .43))
    white = _material("Porcelain", (.91, .90, .82))
    gold = _material("Ochre", (.90, .44, .045))
    red = _material("Vermilion", (.75, .055, .035))
    if prop_id == "transmitter":
        casing = _material("Radio casing", (.86, .16, .02), roughness=.4)
        aerial = _material("Aerial chrome", (.80, .82, .85), metal=.85, roughness=.22)
        _box("Radio casing", (.19, .1, .064), (0, 0, .05), casing, .014)
        _box("Faceplate", (.163, .083, .008), (0, 0, .084), gold)
        _box("Aerial", (.012, .012, .15), (.075, -.035, .159), aerial)
        _box("Aerial cap", (.019, .019, .014), (.075, -.035, .233), casing)
        for x in (-.043, .043):
            _turned("Thumbstick", [(.014, 0), (.012, .024), (.024, .028), (.022, .036), (0, .039)],
                    graphite, (x, 0, .087), 20)
    elif prop_id == "paintbrush":
        birch = _material("Waxed birch", (.59, .29, .095))
        _turned("Brush handle", [(.01, 0), (.016, .009), (.012, .145), (.02, .185), (0, .185)], birch, sides=12)
        _box("Ferrule", (.047, .022, .042), (0, 0, .196), silver)
        _box("Bristles", (.046, .02, .05), (0, 0, .238), gold)
        _box("Wet paint", (.047, .021, .016), (0, 0, .262), teal)
    elif prop_id == "paint_tray":
        _box("Palette well", (.44, .33, .020), (0, 0, .010), white, .009)
        for y in (-.157, .157):
            _box("Raised lip", (.44, .016, .040), (0, y, .020), teal)
        for x in (-.212, .212):
            _box("Side rail", (.016, .30, .040), (x, 0, .020), teal)
        for x, mat in zip((-.144, -.05, .05, .144), (red, gold, teal, graphite)):
            mound = _turned("Paint dab", [(.035, 0), (.028, .009), (.014, .015), (0, .017)],
                            mat, (x, .103, .020), 12)
            mound.scale.y = .7
    elif prop_id in {"plate", "dishes"}:
        for i in range(5 if prop_id == "dishes" else 1):
            _plate(1, i * .021, white, teal)
    elif prop_id == "cloche":
        arc = [(max(.001, .187 * math.cos(i * math.pi / 24)), .008 + .178 * math.sin(i * math.pi / 24))
               for i in range(13)]
        _turned("Serving dome", [(.19, 0), (.19, .008), *arc,
                                 *((r * .97, max(0, z - .005)) for r, z in reversed(arc))], silver)
        _turned("Brass knob", [(.012, 0), (.012, .017), (.024, .022), (.024, .033),
                               (.016, .040), (0, .040)], gold, (0, 0, .186), 20)
    elif prop_id == "sponge":
        _box("Cellulose", (.15, .090, .038), (0, 0, .019), gold, .012)
        _box("Scouring pad", (.150, .091, .011), (0, 0, .040), teal, .004)
    elif prop_id == "tea_towel":
        for i in range(3):
            _box("Fold", (.23 - .004 * i, .118, .011), (0, .003 * i, .006 + .01 * i), teal)
        for x in (-.082, -.07):
            _box("Woven stripe", (.005, .11, .002), (x, .006, .032), white, .001)
    elif prop_id == "basketball":
        leather = _material("Pumpkin leather", (.77, .205, .034))
        bpy.ops.mesh.primitive_uv_sphere_add(segments=40, ring_count=24, radius=.149)
        bpy.context.object.data.materials.append(leather)
        for axis in ("xy", "xz", "curved-left", "curved-right"):
            points = []
            for i in range(80):
                a = i * math.tau / 80
                c, s = math.cos(a), math.sin(a)
                if axis == "xy":
                    v = Vector((c, s, 0))
                elif axis == "xz":
                    v = Vector((c, 0, s))
                else:
                    v = Vector((.48 if axis == "curved-left" else -.48, c, s)).normalized()
                points.append(v * .149)
            _tube("Recessed seam", points, .002, graphite, closed=True)
    elif prop_id in {"short_cable", "cable_plug"}:
        long = prop_id == "short_cable"
        end = .196 if long else .025
        points = [(end * (2 * i / 40 - 1), (.014 if long else .002) * math.sin(i * math.tau / 40), .012)
                  for i in range(41)]
        _tube("Charging lead", points, .005, graphite)
        _plug(end, 1, graphite, silver, teal, usb_a=True)
        if long:
            _plug(-end, -1, graphite, silver, teal)
    elif prop_id in {"tv_remote", "tv_remote_2"}:
        _remote(prop_id == "tv_remote_2", graphite, white, red, teal)
    elif prop_id == "router":
        _router(graphite, white)
    elif prop_id == "hot_sauce":
        _hot_sauce(white)
    elif prop_id in {"driver_car", "police_car"}:
        _car(prop_id)
    elif prop_id == "tray":
        _tray(white)
    elif prop_id == "letter":
        _letter(white)
    elif prop_id == "nameplate":
        _nameplate(red)
    elif prop_id == "folder":
        _folder(white)
    elif prop_id == "chalk":
        _box("Chalk stick", (.09, .014, .014), (0, 0, .007), white, .003)
    else:
        raise ValueError(f"No original model defined for {prop_id!r}")


def _credit_file(path, credit, modification=None):
    """Set asset.extras on our output, keeping binary geometry and texture chunks intact."""
    data = path.read_bytes()
    length = struct.unpack_from("<I", data, 12)[0]
    doc = json.loads(data[20:20 + length])
    extras = doc["asset"].setdefault("extras", {})
    extras.update(title=credit["title"], author=credit["author"], license=credit["licence"], source=credit["source"])
    if modification:
        extras["modifications"] = modification
    chunk = json.dumps(doc, separators=(",", ":")).encode()
    chunk += b" " * (-len(chunk) % 4)
    tail = data[20 + length:]
    path.write_bytes(struct.pack("<4sIIII", b"glTF", 2, 20 + len(chunk) + len(tail), len(chunk), 0x4e4f534a)
                     + chunk + tail)


def _export(target, credit, *, selected=False, modification=None):
    bpy.ops.export_scene.gltf(filepath=str(target), export_format="GLB", export_apply=True,
                              use_selection=selected, export_animations=False)
    _credit_file(target, credit, modification)


def _export_case(source, target, credit, cover):
    """Stand the case upright, omit the loose disc and map the cover to the front panel."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(source))
    case = next(o for o in bpy.data.objects if o.type == "MESH" and o.name.startswith("pCube1_"))
    case.parent = None
    case.matrix_world = Matrix(((0, .01, 0, 0), (.01, 0, 0, 0), (0, 0, -.01, 0), (0, 0, 0, 1)))
    case.data.materials.clear()
    case.data.materials.append(_material("Blue case plastic", (.018, .088, .36)))
    sleeve = _material("cover_gti_vi", (.9, .9, .9))
    case.data.materials.append(sleeve)
    nodes = sleeve.node_tree.nodes
    image = nodes.new("ShaderNodeTexImage")
    if cover.is_file():
        image.image = bpy.data.images.load(str(cover))
    else:
        image.image = bpy.data.images.new("cover_gti_vi placeholder", width=8, height=8)
        image.image.generated_color = (.16, .36, .55, 1.)
        image.image.pack()
    sleeve.node_tree.links.new(image.outputs["Color"], nodes["Principled BSDF"].inputs["Base Color"])
    mesh = case.data
    front_x = max(v.co.x for v in mesh.vertices)
    front = [p for p in mesh.polygons if abs(p.center.x - front_x) < .001 and p.normal.x > .99]
    if not front:
        raise ValueError(f"{source}: no front cover")
    corners = [mesh.vertices[i].co for p in front for i in p.vertices]
    ymin, ymax = min(v.y for v in corners), max(v.y for v in corners)
    zmin, zmax = min(v.z for v in corners), max(v.z for v in corners)
    uv = mesh.uv_layers.active.data
    for p in front:
        p.material_index = 1
        for loop in p.loop_indices:
            v = mesh.vertices[mesh.loops[loop].vertex_index].co
            uv[loop].uv = ((ymax - v.y) / (ymax - ymin), (zmax - v.z) / (zmax - zmin))
    bpy.ops.object.select_all(action="DESELECT")
    case.select_set(True)
    _export(target, credit, selected=True, modification="Upright case only, blue plastic and original GTI VI cover.")


def _controller_lod(source, target, credit):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(source))
    for obj in bpy.context.scene.objects:
        if obj.type == "MESH" and len(obj.data.polygons) > 300:
            decimate = obj.modifiers.new("Wide shot LOD", "DECIMATE")
            decimate.ratio = .16
    _export(target, credit, modification="Decimated wide-shot LOD.")


def _entry(prop_id, name, size_m, folders, stage, cover):
    """Build a core row and its extras. Only the identified original truck predates embedded credits."""
    relative = Path(prop_id) / (name or f"{prop_id}.glb")
    target = stage / relative
    target.parent.mkdir()
    original = {"title": prop_id.replace("_", " ").title(), "author": "Content Factory", "licence": "original",
                "source": f"cf.rbx.blender.prop_library ({prop_id})"}
    options = {}
    if name is None:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        _original_model(prop_id)
        _export(target, original)
    elif prop_id in KENNEY:
        source = props_path().parents[3] / "asset-library/downloads" / KENNEY[prop_id][2] / name
        if not source.is_file():
            raise FileNotFoundError(f"{source}: the Kenney {KENNEY[prop_id][1]} is not downloaded")
        _export_kenney(prop_id, source, target)
    else:
        source = next((p / name for p in folders if (p / name).is_file()), None)
        if source is None:
            raise FileNotFoundError(f"{name}: missing from {folders}")
        if prop_id in CAST_ORIGINALS:
            shutil.copyfile(source, target)
            original.update(title=prop_id.replace("_", " ").capitalize(), source="cast/accessories/" + name)
            _credit_file(target, original)
        elif prop_id == "rc_truck":
            if hashlib.sha256(source.read_bytes()).hexdigest() != TRUCK_HASH:
                raise ValueError(f"{source}: unrecognised original truck")
            shutil.copyfile(source, target)
            original.update(title="RC short-course truck", source="videos/rbx-gta-vi/renders/v05/" + name)
            _credit_file(target, original)
        else:
            credit = glb_credit(source)
            if prop_id == "game_case":
                _export_case(source, target, credit, cover)
            else:
                shutil.copyfile(source, target)
            if prop_id == "dualsense":
                lod = relative.with_name("dualsense-controller-lod.glb")
                _controller_lod(source, stage / lod, credit)
                options["lod_file"] = lod.as_posix()
    if prop_id in CARRY:
        options["carry"] = list(CARRY[prop_id])
    if prop_id in VEHICLES:
        options["vehicle"] = VEHICLES[prop_id]
    if prop_id in SCREENS:
        options["screen"] = SCREENS[prop_id]
    return {"id": prop_id, "file": relative.as_posix(), "size_m": size_m,
            "grip": grips(model_height(target, size_m), prop_id), **glb_credit(target)}, options


def build(downloads: Path | Sequence[Path], out: Path, *, cover: Path | None = None) -> Path:
    """Append eight-field manifest rows, searching source directories in their supplied order.

    Stage optional fields in extras.json before publishing new rows. Readers ignore sidecar
    entries until their manifest row appears. Copies (plates, the second iPhone) reuse their base row's mesh, grip and carry point.
    """
    folders = [downloads] if isinstance(downloads, Path) else list(downloads)
    cover = cover if cover is not None else props_path().parents[1] / "screens/cover_gti_vi.png"
    out.mkdir(parents=True, exist_ok=True)
    manifest = out / "manifest.json"
    directory_fd = os.open(out, os.O_RDONLY)
    try:
        fcntl.flock(directory_fd, fcntl.LOCK_EX)
        doc = {"schema": SCHEMA, "props": []}
        if manifest.exists():
            load_props(manifest)
            doc = json.loads(manifest.read_text(encoding="utf-8"))
        sidecar = out / "extras.json"
        extras = json.loads(sidecar.read_text(encoding="utf-8")) if sidecar.exists() else {}
        extras["schema"] = EXTRAS_SCHEMA
        rows = {row["id"]: row for row in doc["props"]}
        missing = CATALOGUE.keys() - rows.keys()
        if not missing:
            return manifest
        with tempfile.TemporaryDirectory(dir=out) as temporary:
            stage = Path(temporary)
            for prop_id, (name, size) in CATALOGUE.items():
                if prop_id not in missing:
                    continue
                if prop_id in COPIES:
                    row = {**rows[COPIES[prop_id]], "id": prop_id}
                    options = extras.get(COPIES[prop_id], {})
                else:
                    row, options = _entry(prop_id, name, size, folders, stage, cover)
                if options:
                    extras[prop_id] = options
                doc["props"].append(row)
                rows[prop_id] = row
            models = list(stage.glob("*/*.glb"))
            pending_manifest = stage / manifest.name
            pending_extras = stage / sidecar.name
            for pending, contents in ((pending_manifest, doc), (pending_extras, extras)):
                pending.write_text(json.dumps(contents, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
                previous = out / pending.name
                if previous.exists():
                    pending.chmod(previous.stat().st_mode & 0o777)
            for row in doc["props"]:
                for name in (row["file"], extras.get(row["id"], {}).get("lod_file")):
                    if name and not (stage / name).exists():
                        local = stage / name
                        local.parent.mkdir(parents=True, exist_ok=True)
                        local.symlink_to((out / name).resolve())
            load_props(pending_manifest)
            for file in models:
                dest = out / file.relative_to(stage)
                if dest.exists() and dest.read_bytes() != file.read_bytes():
                    raise FileExistsError(f"Would replace existing model {dest}")
            for file in models:
                dest = out / file.relative_to(stage)
                dest.parent.mkdir(exist_ok=True)
                if not dest.exists():
                    os.link(file, dest)
            if extras:
                pending_extras.replace(sidecar)
            pending_manifest.replace(manifest)
    finally:
        os.close(directory_fd)
    return manifest


def main(argv):
    parser = argparse.ArgumentParser(description="Build the Roblox family prop library.")
    parser.add_argument("--downloads", type=Path, action="append", help="Source directory (repeatable)")
    parser.add_argument("--cover", type=Path, help="GTI VI game case cover image")
    parser.add_argument("--out", type=Path, default=props_path().parent)
    args = parser.parse_args(argv)
    local = props_path().parents[3]
    folders = args.downloads or [local / "asset-library/downloads/lil-bro-files-gadgets/models", Path.home() / "Downloads",
                                 local / "videos/rbx-gta-vi/renders/v05"]
    folders = [*folders, props_path().parents[1] / "cast/accessories"]
    print(build([p.expanduser() for p in folders], args.out.expanduser(),
                cover=args.cover.expanduser() if args.cover else None))


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
