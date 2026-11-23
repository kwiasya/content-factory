import json
import os
import subprocess
from pathlib import Path

import pytest

from cf.rbx.actions import ACTION_FPS, SCHEMA, library_dir, load_library
from cf.rbx.episode import SKELETON


def _entry(action_id, kind="clip", **changes):
    return {
        "id": action_id,
        "kind": kind,
        "action": f"rbx.{action_id}",
        "source_file": "source.glb",
        "source_action": "Idle",
        "licence": "CC0",
        "frame_range": [0, 20] if kind == "clip" else [0, 0],
        "loop": kind == "clip",
        "markers": [],
        "tags": ["acting"],
        "preview": f"previews/{action_id}.png",
        **changes,
    }


def _write(path, *entries):
    path.write_text(json.dumps({
        "schema": SCHEMA, "fps": ACTION_FPS, "skeleton": SKELETON, "entries": entries,
    }))
    return path


def test_resolve_episode_entries(tmp_path, monkeypatch):
    monkeypatch.setenv("CF_LOCAL_ROOT", str(tmp_path))
    path = library_dir()
    path.mkdir(parents=True)
    _write(path / "library.json", _entry("walk"), _entry("stand", "pose"))
    library = load_library()
    assert library.blend_path == path / "actions.blend"
    assert library.resolve(clip="walk").action == "rbx.walk"
    assert library.resolve(pose="stand").frame_at(80) == 0
    with pytest.raises(ValueError, match="expected a clip"):
        library.resolve(clip="stand")
    with pytest.raises(ValueError, match="exactly one"):
        library.resolve(clip="walk", pose="stand")
    with pytest.raises(ValueError, match="exactly one"):
        library.resolve()
    with pytest.raises(KeyError):
        library.resolve(clip="missing")


def test_shot_time_wraps_or_holds_and_resamples_at_60_fps(tmp_path):
    path = _write(tmp_path / "library.json", _entry("walk"), _entry("point", loop=False))
    library = load_library(path)
    walk = library.resolve(clip="walk")
    point = library.resolve(clip="point")
    assert [walk.frame_at(frame) for frame in (0, 19, 20, 45)] == [0, 19, 0, 5]
    assert walk.frame_at(39, fps=60) == 19.5
    assert walk.frame_at(40, fps=60) == 0
    assert point.frame_at(20) == point.frame_at(500) == 20
    assert walk.frame_at(10.5) == 10.5
    with pytest.raises(ValueError):
        point.frame_at(-1)


def test_markers_preserve_joint_hand_and_local_frame(tmp_path):
    marker = {"name": "grab_f", "frame": 8, "bone": "mixamorig:RightHand", "hand": "right"}
    path = _write(tmp_path / "library.json", _entry("take_item", markers=[marker]))
    grab, = load_library(path).resolve(clip="take_item").markers
    assert (grab.name, grab.frame, grab.bone, grab.hand) == ("grab_f", 8, "mixamorig:RightHand", "right")


def test_both_hands_may_grab_on_one_clip(tmp_path):
    markers = [{"name": "grab_f", "frame": 12, "bone": "mixamorig:RightHand", "hand": "right"},
               {"name": "grab_f", "frame": 12, "bone": "mixamorig:LeftHand", "hand": "left"}]
    path = _write(tmp_path / "library.json", _entry("flip_cushion", markers=markers))
    assert {m.hand for m in load_library(path).resolve(clip="flip_cushion").markers} == {"right", "left"}


def test_locomotion_records_travel_speed(tmp_path):
    path = _write(tmp_path / "library.json", _entry("walk_in", travel_mps=1.2), _entry("idle"))
    library = load_library(path)
    assert library.resolve(clip="walk_in").travel_mps == 1.2
    assert library.resolve(clip="idle").travel_mps is None


def test_one_shots_record_where_the_body_ends_off_the_root(tmp_path):
    path = _write(tmp_path / "library.json", _entry("knockback", loop=False, root_offset=[0.0, -0.62]))
    assert load_library(path).resolve(clip="knockback").root_offset == (0.0, -0.62)
    with pytest.raises(ValueError, match="root_offset"):
        load_library(_write(tmp_path / "bad.json", _entry("knockback", loop=False, root_offset=[1])))


def test_a_one_shot_may_hold_its_end_pose_instead_of_settling(tmp_path):
    path = _write(tmp_path / "library.json", _entry("flex", loop=False, settle=False), _entry("point", loop=False))
    library = load_library(path)
    assert library.resolve(clip="flex").settle is False
    assert library.resolve(clip="point").settle is True


@pytest.mark.parametrize(("entry", "error"), [
    (_entry("Uppercase"), "invalid action id"),
    (_entry("stand", "pose", loop=True), "invalid frame range"),
    (_entry("walk", frame_range=[0, 0]), "invalid frame range"),
    (_entry("run", markers=[{"name": "land", "frame": 21}]), "invalid marker"),
    (_entry("run", markers=[{"name": "land", "frame": 20, "bone": "shoe"}]), "invalid marker"),
    (_entry("run", markers=[{"name": "land", "frame": 2}, {"name": "land", "frame": 8}]),
     "duplicate marker"),
    (_entry("eat", markers=[{"name": "grab_f", "frame": 2, "bone": "mixamorig:RightHand"}]),
     "invalid marker"),
    (_entry("eat", markers=[{"name": "grab_f", "frame": 2, "hand": "middle"}]), "invalid marker"),
    (_entry("walk", travel_mps=0), "travel_mps"),
    (_entry("point", loop=False, travel_mps=1.0), "travel_mps"),
    (_entry("flex", loop=False, settle="no"), "settle"),
    (_entry("idle", settle=False), "settle"),
])
def test_rejects_bad_entries(tmp_path, entry, error):
    with pytest.raises(ValueError, match=error):
        load_library(_write(tmp_path / "library.json", entry))


def test_rejects_duplicate_action_ids(tmp_path):
    with pytest.raises(ValueError, match="duplicate action id"):
        load_library(_write(tmp_path / "library.json", _entry("walk"), _entry("walk")))


def test_build_long_episode_ual_clips(tmp_path):
    from cf.research.store import local_root

    blender = Path(os.environ.get("CF_BLENDER", "/Applications/Blender.app/Contents/MacOS/Blender"))
    if not blender.is_file() or not (library_dir().parent / "cast" / "cast.blend").is_file():
        pytest.skip("requires Blender and the Bacon Hair cast")
    downloads = local_root() / "asset-library" / "downloads"
    if not all(any((downloads / f"quaternius-ual{i}").rglob(f"UAL{i}_Standard.glb")) for i in (1, 2)):
        pytest.skip("requires the two Quaternius Universal Animation Libraries")
    loops = {"jump_loop", "push_loop", "walk_carry", "dance_loop", "fold_arms", "drive_seated",
             "phone_talk", "sit_chair_idle"}
    one_shots = {"jump", "jump_start", "jump_land", "hit_knockback", "hit_head", "hit_chest",
                 "overhand_throw", "pickup_table", "interact", "fix_kneel", "nod_yes", "sit_enter"}
    loops |= {"arms_crossed", "sit_idle"}
    ids = loops | one_shots
    script = Path(__file__).resolve().parents[2] / "src/cf/rbx/blender/actions.py"
    run = subprocess.run([str(blender), "-b", "--factory-startup", "--python-exit-code", "1",
                          "--python", str(script), "--", "--only", ",".join(sorted(ids)),
                          "--out", str(tmp_path), "--no-previews"], capture_output=True, text=True, timeout=180)
    assert run.returncode == 0, (run.stdout + run.stderr)[-3000:]
    library = load_library(tmp_path)
    assert library.blend_path.is_file()
    assert set(library.entries) == ids
    for clip in ids:
        entry = library.resolve(clip=clip)
        assert entry.loop == (clip in loops)
        assert entry.licence.startswith("CC0")
    for clip in ("walk_carry", "push_loop"):
        assert library.resolve(clip=clip).travel_mps > 0
    for clip, name, hand in (("pickup_table", "grab_f", "left"), ("overhand_throw", "release_f", "right")):
        entry = library.resolve(clip=clip)
        marker, = entry.markers
        assert (marker.name, marker.hand) == (name, hand)
        assert 0 < marker.frame < entry.frame_range[1]

    probe = tmp_path / "check_playback.py"
    probe.write_text("""
from pathlib import Path
import bpy
from cf.rbx.actions import load_library
from cf.rbx.blender.actions import CAST_BLEND, DRIVEN_BONES, bind_action

library = load_library(Path(__file__).parent)
with bpy.data.libraries.load(str(CAST_BLEND)) as (_, target):
    target.collections = ["big_bro"]
cast, = target.collections
bpy.context.scene.collection.children.link(cast)
rig, = [obj for obj in cast.objects if obj.type == "ARMATURE"]
for alias, canonical in (("fold_arms", "arms_crossed"), ("sit_chair_idle", "sit_idle"), ("sit_enter", "sit_sofa")):
    entry = library.resolve(clip=alias)
    assert entry.action == f"rbx.{canonical}"
    action = bind_action(rig, library, entry)
    assert bind_action(rig, library, entry) == action
    if canonical in library.entries:
        assert bind_action(rig, library, library.resolve(clip=canonical)) == action
with bpy.data.libraries.load(str(library.blend_path)) as (stored, _):
    assert set(stored.actions) == {entry.action for entry in library.entries.values()}
legs = [obj for obj in cast.objects if obj.name.endswith("_leg")]
assert len(legs) == 2
for clip in ("jump", "jump_loop", "jump_land"):
    entry = library.resolve(clip=clip)
    bind_action(rig, library, entry)
    heights = []
    for frame in range(entry.frame_range[1] + 1):
        bpy.context.scene.frame_set(frame)
        deps = bpy.context.evaluated_depsgraph_get()
        posed = [leg.evaluated_get(deps) for leg in legs]
        heights.append(min((leg.matrix_world @ v.co).z for leg in posed for v in leg.data.vertices))
    if clip == "jump_loop":
        assert min(heights) > 0.15, (clip, min(heights))
    else:
        assert abs(heights[-1]) < 0.02, (clip, heights[-1])
        assert max(heights) > 0.15, (clip, max(heights))

with bpy.data.libraries.load(str(CAST_BLEND)) as (_, target):
    target.collections = ["lil_bro"]
lil, = target.collections
bpy.context.scene.collection.children.link(lil)
rig, = [obj for obj in lil.objects if obj.type == "ARMATURE"]
rig.parent.scale = (0.72,) * 3
fall = library.resolve(clip="hit_knockback")
bind_action(rig, library, fall)
for tick in range(fall.frame_range[1] * 32 + 1):
    bpy.context.scene.frame_set(tick // 32, subframe=(tick % 32) / 32)
    deps = bpy.context.evaluated_depsgraph_get()
    body = rig.evaluated_get(deps)
    joints = [(body.matrix_world @ body.pose.bones[n].head).z for n in DRIVEN_BONES]
    meshes = [obj.evaluated_get(deps) for obj in lil.objects if obj.type == "MESH"]
    surface = min((mesh.matrix_world @ v.co).z for mesh in meshes for v in mesh.data.vertices)
    assert min(surface, *joints) >= -1e-5, (tick / 32, surface, min(joints))
""")
    run = subprocess.run([str(blender), "-b", "--factory-startup", "--python-use-system-env",
                          "--python-exit-code", "1", "--python", str(probe)],
                         env={**os.environ, "PYTHONPATH": str(script.parents[3])},
                         capture_output=True, text=True, timeout=60)
    assert run.returncode == 0, (run.stdout + run.stderr)[-3000:]


def test_the_library_builder_takes_the_self_made_gestures_with_their_travel(tmp_path):
    blender = Path(os.environ.get("CF_BLENDER", "/Applications/Blender.app/Contents/MacOS/Blender"))
    if not blender.is_file() or not (library_dir().parent / "cast" / "cast.blend").is_file():
        pytest.skip("requires Blender and the Bacon Hair cast")
    script = Path(__file__).resolve().parents[2] / "src/cf/rbx/blender/actions.py"
    run = subprocess.run([str(blender), "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code",
                          "1", "--python", str(script), "--", "--only", "walk_backward,faceplant",
                          "--out", str(tmp_path), "--no-previews"], capture_output=True, text=True, timeout=300,
                         env={**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[2] / "src")})
    assert run.returncode == 0, (run.stdout + run.stderr)[-3000:]
    library = load_library(tmp_path)
    assert set(library.entries) == {"walk_backward", "faceplant"}
    assert library.resolve(clip="walk_backward").travel_mps == pytest.approx(0.471, abs=0.002)


def test_quaternion_keys_are_flipped_onto_one_continuous_side_with_w_mostly_positive():
    from cf.rbx.actions import quaternion_flips

    track = [(-0.9, 0.1, 0.0, 0.0), (0.88, -0.2, 0.0, 0.0), (-0.85, 0.3, 0.0, 0.0), (-0.8, 0.4, 0.1, 0.0)]
    assert quaternion_flips(track) == [True, False, True, True]
    assert quaternion_flips([(0.7, 0.7, 0.0, 0.0), (0.0, 1.0, 0.0, 0.0), (-0.7, 0.7, 0.0, 0.0)]) == [
        False, False, False]
    assert quaternion_flips([]) == []
