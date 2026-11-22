import json
import os
import struct
import subprocess
from pathlib import Path

import pytest

from cf.rbx import series_root
from cf.rbx.episode import (
    CAMERAS,
    FAMILY_HOME_DOORS,
    FAMILY_HOME_MARKS,
    FAMILY_HOME_OBJECTS,
    FAMILY_HOME_OPENINGS,
    FAMILY_HOME_SCREENS,
    FAMILY_HOME_SLOTS,
    SETS,
)
from cf.rbx.timing import SET_MANIFESTS

SRC = Path(__file__).resolve().parents[2] / "src"
BLENDER = Path(os.environ.get("CF_BLENDER", "/Applications/Blender.app/Contents/MacOS/Blender"))


def test_set_loading_and_timing_use_the_same_series_paths(tmp_path, monkeypatch):
    from cf.rbx.blender.sets import load_set

    monkeypatch.setenv("CF_LOCAL_ROOT", str(tmp_path))
    for set_id, relative in (("house", "sets/manifest.json"), ("family_home", "sets/family_home/manifest.json")):
        path = series_root() / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"set": set_id}))
        assert SET_MANIFESTS[set_id] == Path(relative)
        assert load_set(set_id) == {"set": set_id}
    with pytest.raises(KeyError):
        load_set("missing")


def test_landscape_camera_tokens(monkeypatch):
    from cf.rbx.blender import family_home, look

    picture = {"resolution": [1920, 1080], "sensor_fit": "VERTICAL", "sensor_mm": 36.0}
    monkeypatch.setattr(look, "preset", {"landscape": picture}.__getitem__, raising=False)
    assert family_home.landscape_picture() == picture
    monkeypatch.delattr(look, "preset")
    assert family_home.landscape_picture() == picture


@pytest.fixture(scope="module")
def manifest():
    from cf.rbx.blender.sets import load_set

    if not (series_root() / SET_MANIFESTS["family_home"]).is_file():
        pytest.skip("Family Home set is not installed")
    return load_set("family_home")


def test_installed_set_covers_the_episode_contract(manifest):
    assert manifest["schema"] == "cf-rbx-house/1"
    assert manifest["picture_size"] == [1920, 1080]
    assert set(manifest["rooms"]) == set(SETS["family_home"])
    for room, entry in manifest["rooms"].items():
        assert set(entry["floor_marks"]) == set(FAMILY_HOME_MARKS[room])
        assert set(entry["slots"]) == set(FAMILY_HOME_SLOTS.get(room, ()))
        assert set(entry["screens"]) == set(FAMILY_HOME_SCREENS.get(room, ()))
        assert set(entry["cameras"]) >= set(CAMERAS)
        assert entry["cameras"]["wide"]["sensor_fit"] == "VERTICAL"
        path = (series_root() / SET_MANIFESTS["family_home"]).parent / entry["previews"]["wide"]
        with path.open("rb") as f:
            header = f.read(24)
        assert header.startswith(b"\x89PNG\r\n\x1a\n") and struct.unpack(">II", header[16:24]) == (1920, 1080)
        assert entry["footprints"]
        for polygon in entry["footprints"].values():
            assert len(polygon) >= 3
            assert all(len(point) == 2 for point in polygon)
        xmin, ymin, xmax, ymax = entry["bounds"]
        assert xmin == -xmax and ymin == -ymax
        for mark in entry["floor_marks"].values():
            x, y, z = mark["location"]
            assert xmin <= x <= xmax and ymin <= y <= ymax and z == 0
        for name, states in FAMILY_HOME_OBJECTS[room].items():
            obj = entry["objects"][name]
            assert set(obj["states"]) == set(states)
            for part in obj["parts"]:
                a, b = (part["transforms"][state] for state in states)
                assert a != b
                assert part["pivot"] == a["location"]
        for name, pair in FAMILY_HOME_DOORS.items():
            if room in pair:
                door = entry["doors"][name]
                assert door["marks"] == {other: name for other in pair}
                assert name in entry["doorways"]
                assert (name in entry["objects"]) == (name not in FAMILY_HOME_OPENINGS)


def test_floor_marks_clear_furniture(manifest):
    """A convex footprint contains a point when it lies on the same side of every edge."""
    for room, entry in manifest["rooms"].items():
        for mark, spec in entry["floor_marks"].items():
            if mark == "sofa" or mark.startswith("seat_"):
                continue
            x, y, _ = spec["location"]
            for furniture, polygon in entry["footprints"].items():
                sides = [
                    (bx - ax) * (y - ay) - (by - ay) * (x - ax)
                    for (ax, ay), (bx, by) in zip(polygon, polygon[1:] + polygon[:1])
                ]
                assert min(sides) < -1e-8 and max(sides) > 1e-8, (room, mark, furniture)


def test_door_apertures_face_into_each_room(manifest):
    rooms = manifest["rooms"]
    for room, entry in rooms.items():
        expected = set(entry["doorways"])
        if room == "hall":
            expected.add("front_door")
        assert set(entry["doors"]) == expected
        for name, door in entry["doors"].items():
            aperture = door["aperture"]
            x, y, z = aperture["centre"]
            nx, ny, nz = aperture["normal"]
            assert (nx, ny, nz) in {(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0)}
            assert x * nx + y * ny < 0
            assert aperture["height"] == pytest.approx(2 * z) and aperture["width"] > 0
            if name in FAMILY_HOME_DOORS:
                mark = entry["floor_marks"][name]["location"]
                assert mark == pytest.approx([x + 0.2 * nx, y + 0.2 * ny, 0], abs=1e-6)
                other = next(r for r in door["rooms"] if r != room)
                if other not in rooms:
                    continue
                reverse = rooms[other]["doors"][name]["aperture"]
                assert reverse["normal"] == [-nx, -ny, 0]
                world = [a + b for a, b in zip(aperture["centre"], entry["plan_origin"])]
                other_world = [a + b for a, b in zip(reverse["centre"], rooms[other]["plan_origin"])]
                assert world == pytest.approx(other_world, abs=1e-6)


def test_door_wall_tolerance():
    from cf.rbx.blender.family_home import door_normal

    bounds = [-4, 0, 4, 4]
    assert door_normal(bounds, (3.9995, 2)) == [-1, 0, 0]
    assert door_normal(bounds, (2, 0.0005)) == [0, 1, 0]


PROBE = """
import math
import bpy
from pathlib import Path
from mathutils import Vector
from cf.rbx.blender.sets import append_room, load_set
from cf.rbx import series_root

for set_id, rooms in [('family_home', load_set('family_home')['rooms']), ('house', ['living_room'])]:
    for room in rooms:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        scene = bpy.context.scene
        entry = append_room(scene, set_id, room)
        assert entry == load_set(set_id)['rooms'][room]
        bpy.context.view_layer.update()
        assert not any(o.type == 'LIGHT' and not o.hide_render for o in scene.objects)
        if set_id == 'family_home':
            scene.render.resolution_x, scene.render.resolution_y = 1920, 1080
            camera = scene.objects[entry['cameras']['wide']['object']]
            corners = camera.data.view_frame(scene=scene)
            depsgraph = bpy.context.evaluated_depsgraph_get()
            for ix in range(33):
                for iy in range(19):
                    a = corners[0].lerp(corners[1], ix / 32)
                    b = corners[3].lerp(corners[2], ix / 32)
                    direction = camera.matrix_world.to_quaternion() @ a.lerp(b, iy / 18)
                    hit = scene.ray_cast(depsgraph, camera.matrix_world.translation, direction.normalized())
                    assert hit[0], (room, ix, iy)
            for slot, descriptor in entry['slots'].items():
                if slot == 'hoop_rim':
                    continue
                p = Vector(descriptor['location'])
                hit = scene.ray_cast(depsgraph, p + Vector((0,0,.025)), Vector((0,0,-1)))
                assert hit[0] and abs(hit[1].z-p.z) < .002, (room, slot, hit[1], p)
        for table in ['floor_marks', 'slots']:
            for spec in entry[table].values():
                obj = scene.objects[spec['object']]
                assert obj.type == 'EMPTY' and (obj.matrix_world.translation - Vector(spec['location'])).length < 1e-4
        for name, group in entry['objects'].items():
            if set_id != 'family_home' or not group['door']:
                continue
            (part,) = group['parts']
            pivot = scene.objects[part['object']]
            rest = part['transforms'][group['states'][0]]['rotation_deg']
            assert [round(math.degrees(a), 3) for a in pivot.rotation_euler] == [float(a) for a in rest], (room, name)
            aperture = entry['doors'][name]['aperture']
            normal, centre = Vector(aperture['normal']), Vector(aperture['centre'])
            along = Vector((-normal.y, normal.x, 0))
            meshes = [obj for obj in pivot.children_recursive if obj.type == 'MESH']
            for state in group['states']:
                pivot.rotation_euler = [math.radians(a) for a in part['transforms'][state]['rotation_deg']]
                bpy.context.view_layer.update()
                points = [obj.matrix_world @ Vector(c) for obj in meshes for c in obj.bound_box]
                depth = max(p.dot(normal) for p in points) - min(p.dot(normal) for p in points)
                middle = sum(points, Vector()) / len(points)
                if state == 'closed':
                    assert depth < .2 and abs((middle - centre).dot(along)) < aperture['width'] / 2, (room, name, state)
                else:
                    assert depth > .6, (room, name, state, depth)
            pivot.rotation_euler = [math.radians(a) for a in rest]
            bpy.context.view_layer.update()
        for group in entry['objects'].values():
            for part in group['parts']:
                pivot = scene.objects[part['object']]
                if set_id == 'family_home':
                    assert pivot.children and any(obj.type in ('MESH','CURVE') for obj in pivot.children_recursive)
                    assert (pivot.location-Vector(part['pivot'])).length < 1e-4
                    if group['door']:
                        leaf = next(obj for obj in pivot.children_recursive if obj.type == 'MESH' and 'handle' in obj.name)
                        start = leaf.matrix_world.translation.copy()
                        angles = part['transforms'][group['states'][1]]['rotation_deg']
                        pivot.rotation_euler = [math.radians(a) for a in angles]
                        bpy.context.view_layer.update()
                        assert (start-leaf.matrix_world.translation).length > .8
        for spec in entry.get('screens', {}).values():
            obj = scene.objects[spec['object']]
            assert len(obj.data.polygons) == 1 and len(obj.data.vertices) == 4
            vertices = [obj.matrix_world @ v.co for v in obj.data.vertices]
            assert (sum(vertices, Vector((0,0,0))) / 4 - Vector(spec['centre'])).length < 1e-5
            for actual, expected in zip(((vertices[1]-vertices[0]).length,(vertices[3]-vertices[0]).length), spec['size']):
                assert abs(actual-expected) < 1e-5
            normal = (vertices[1]-vertices[0]).cross(vertices[3]-vertices[0]).normalized()
            assert (normal-Vector(spec['normal'])).length < 1e-5
            uvs = {tuple(p.uv) for p in obj.data.uv_layers.active.data}
            assert uvs == {(0,0),(1,0),(0,1),(1,1)}
            assert spec['uv_bounds'] == [0,0,1,1]
            assert (series_root()/'sets'/'family_home'/spec['default']).is_file()
        if room == 'mom':
            mark = entry['floor_marks']['window']
            heading = math.radians(mark['facing_deg'])
            direction = Vector((-math.sin(heading), math.cos(heading), 0))
            eye = Vector(mark['location']) + Vector((0, 0, 1.55))
            hit = scene.ray_cast(depsgraph, eye, direction)
            assert hit[0] and 'window daylight' in hit[4].name
        if room == 'dad':
            slot = scene.objects[entry['slots']['lp']['object']]
            pivot = scene.objects[entry['objects']['lp']['parts'][0]['object']]
            assert slot.parent == pivot
            start = slot.matrix_world.translation.copy()
            pivot.rotation_euler.z += math.pi / 2
            bpy.context.view_layer.update()
            assert (start-slot.matrix_world.translation).length > .04
"""


@pytest.mark.skipif(not BLENDER.is_file(), reason="Blender is not installed")
def test_append_each_room_and_move_record_slot(manifest, tmp_path):
    """Trace the entire wide frame to scenery and check supported slots against furniture.

    The hoop slot sits in the open centre of the rim and needs no supporting surface.
    """
    script = tmp_path / "probe.py"
    script.write_text(PROBE)
    run = subprocess.run(
        [
            str(BLENDER),
            "-b",
            "--factory-startup",
            "--python-use-system-env",
            "--python-exit-code",
            "1",
            "--python",
            str(script),
        ],
        env={**os.environ, "PYTHONPATH": str(SRC)},
        capture_output=True,
        check=False,
        text=True,
        timeout=180,
    )
    assert run.returncode == 0, run.stdout[-3000:] + run.stderr[-3000:]


def test_the_hall_ends_on_the_bath_door(manifest):
    hall = manifest["rooms"]["hall"]
    door = hall["doors"]["bath_door"]
    assert door["rooms"] == ["bath", "hall"] and door["marks"] == {"hall": "bath_door"}
    assert door["aperture"]["normal"] == [0, -1, 0]
    bath = hall["objects"]["bath_door"]
    assert bath["states"] == ["closed", "open"]
    (part,) = bath["parts"]
    assert part["transforms"]["open"]["rotation_deg"] == [0, 0, 0]
    assert part["transforms"]["closed"]["rotation_deg"] == [0, 0, -90]
    x, y, _ = hall["floor_marks"]["bath_door"]["location"]
    assert hall["floor_marks"]["bath_door"]["facing_deg"] == 180
    assert abs(x) < 0.1 and y > 6
    assert hall["cameras"][hall["doorways"]["bath_door"]]["door"] == "bath_door"


def test_lil_can_reach_a_light_switch_by_the_lil_and_living_doors(manifest):
    for room, mark in (("lil", "lil_switch"), ("living", "living_switch")):
        entry = manifest["rooms"][room]
        x, y, _ = entry["floor_marks"][mark]["location"]
        assert entry["floor_marks"][mark]["facing_deg"] == 270
        plate = entry["switches"][mark]
        px, py, pz = plate["centre"]
        assert px > x and abs(py - y) < 0.05 and 0.4 < px - x < 0.6
        assert 0.75 <= pz <= 0.9
        assert abs(px - entry["bounds"][2]) < 0.1


def test_the_shoe_bench_slot_is_its_seat(manifest):
    slot = manifest["rooms"]["hall"]["slots"]["shoe_bench_top"]
    assert slot["location"][2] == pytest.approx(0.664, abs=0.003)
