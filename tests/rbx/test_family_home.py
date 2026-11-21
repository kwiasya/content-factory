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
            # Check the full wide frustum, including the perimeter: rays through a
            # doorway or window must reach visible scenery rather than empty world.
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
                    continue  # The rim anchors the centre of the hoop's aperture.
                p = Vector(descriptor['location'])
                hit = scene.ray_cast(depsgraph, p + Vector((0,0,.025)), Vector((0,0,-1)))
                assert hit[0] and abs(hit[1].z-p.z) < .002, (room, slot, hit[1], p)
        for table in ['floor_marks', 'slots']:
            for spec in entry[table].values():
                obj = scene.objects[spec['object']]
                assert obj.type == 'EMPTY' and (obj.matrix_world.translation - Vector(spec['location'])).length < 1e-4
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
            uvs = {tuple(p.uv) for p in obj.data.uv_layers.active.data}
            assert uvs == {(0,0),(1,0),(0,1),(1,1)}
            assert spec['uv_bounds'] == [0,0,1,1]
            assert (series_root()/'sets'/'family_home'/spec['default']).is_file()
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
