import json
import math
import os
import subprocess
from pathlib import Path

import pytest

from cf.rbx.actions import GRAB, RELEASE, load_library

BLENDER = Path(os.environ.get("CF_BLENDER", "/Applications/Blender.app/Contents/MacOS/Blender"))
SRC = Path(__file__).resolve().parents[2] / "src"
IDS = {"palm_stop", "traffic_cop", "hand_it_over", "pocket_in", "pocket_out", "periscope", "flex",
       "lunge", "paint_strokes", "dj_scratch", "scrub_dish", "dry_stack", "floor_sit", "sit_lean_left",
       "sit_lean_right", "shrug", "waiter_bow", "walk_backward", "freeze_run", "head_tick",
       "faceplant", "pocket_out_seated", "idle_fidget", "impatient_tap", "excited_bounce", "sit_fidget",
       "floor_fidget", "turn_around", "cry_seated", "type_seated"}
LIVELY = {"idle_fidget", "impatient_tap", "excited_bounce", "sit_fidget", "floor_fidget"}

ON_SIT_IDLE = {"pocket_out_seated", "sit_fidget", "floor_fidget", "cry_seated", "type_seated"}
POCKETING = {"pocket_in", "pocket_out", "pocket_out_seated"}

PROBE = """
import json, sys
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from cf.rbx.blender import gestures
from cf.rbx.blender.actions import PREFIX, _set_action

out = sys.argv[sys.argv.index("--") + 1]
path = gestures.build(out, previews=False)
library = json.loads(open(path).read())
rig = bpy.data.objects["big_bro.rig"]
parts = {o.name.split(".")[1]: o for o in rig.children if o.type == "MESH"}
NAMES = ("left_arm", "right_arm", "left_leg", "right_leg", "head", "torso", "hair")
PAIRS = [(a, b) for i, a in enumerate(NAMES) for b in NAMES[i + 1:] if {a, b} != {"head", "hair"}]
ANCHORS = {"left_arm": "LeftArm", "right_arm": "RightArm", "left_leg": "LeftUpLeg", "right_leg": "RightUpLeg",
           "head": "Neck"}
JOINT_ZONE = 0.25
VIEWS = {"front": Vector((0, 4.5, 1.45)), "three_quarter": Vector((2.9, 4.6, 1.35)),
         "preview": Vector((1.7, 5.0, 1.35)), "left": Vector((-2.9, 4.6, 1.35))}
FACE = [Vector((x, 0.0, z)) for x in (-0.1, 0, 0.1) for z in (-0.1, -0.04, 0.03)]


def meshes():
    dg = bpy.context.evaluated_depsgraph_get()
    out = {}
    for name, obj in parts.items():
        ev = obj.evaluated_get(dg)
        mesh = ev.to_mesh()
        verts = [obj.matrix_world @ v.co for v in mesh.vertices]
        polys = [tuple(p.vertices) for p in mesh.polygons]
        centres = [sum((verts[i] for i in poly), Vector()) / len(poly) for poly in polys]
        out[name] = (verts, BVHTree.FromPolygons(verts, polys), centres)
        ev.to_mesh_clear()
    return out


def away(geo, name, index):
    if name not in ANCHORS:
        return True
    return (geo[name][2][index] - Vector(joint(ANCHORS[name]))).length > JOINT_ZONE


def touching(geo, a, b):
    return len({i for i, j in geo[a][1].overlap(geo[b][1]) if away(geo, a, i) and away(geo, b, j)})


def head_frame():
    ev = rig.evaluated_get(bpy.context.evaluated_depsgraph_get())
    bone = ev.pose.bones[PREFIX + "Head"]
    rest = rig.data.bones[PREFIX + "Head"].matrix_local.to_3x3()
    rot = bone.matrix.to_3x3() @ rest.inverted()
    centre = bone.head + rot @ Vector((0, 0.19, 0.21))
    return rot, centre


def joint(name):
    ev = rig.evaluated_get(bpy.context.evaluated_depsgraph_get())
    return list(ev.pose.bones[PREFIX + name].head)


def occluded(geo, rot, centre, eye):
    hits = 0
    for offset in FACE:
        point = centre + rot @ offset
        direction = (eye - point).normalized()
        for name in ("left_arm", "right_arm", "left_leg", "right_leg", "torso"):
            if geo[name][1].ray_cast(point + direction * 0.01, direction) [0] is not None:
                hits += 1
                break
    return hits


def sample():
    geo = meshes()
    rot, centre = head_frame()
    forward = rot @ Vector((0, 1, 0))
    return {
        "overlap": {f"{a}|{b}": touching(geo, a, b) for a, b in PAIRS},
        "min_z": {name: min(v.z for v in verts) for name, (verts, _, _) in geo.items()},
        "face_forward": list(forward), "face": list(centre),
        "occluded": {view: occluded(geo, rot, centre, eye) for view, eye in VIEWS.items()},
        "joints": {n: joint(n) for n in ("Hips", "Head", "Spine2", "RightHand", "LeftHand", "RightForeArm",
                                          "LeftForeArm", "RightArm", "LeftArm", "RightFoot", "LeftFoot",
                                          "RightLeg", "LeftLeg", "RightUpLeg", "LeftUpLeg")},
    }


rig.animation_data.action = None
for bone in rig.pose.bones:
    bone.matrix_basis.identity()
bpy.context.view_layer.update()
result = {"rest": sample(), "entries": {}}
for entry in library["entries"]:
    action = bpy.data.actions[entry["action"]]
    _set_action(rig, action)
    start, end = entry["frame_range"]
    frames = {}
    for frame in range(start, end + 1):
        bpy.context.scene.frame_set(frame)
        frames[frame] = sample()
    result["entries"][entry["id"]] = frames
print("RESULT" + json.dumps(result))
"""


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    if not BLENDER.is_file():
        pytest.skip("Blender is not installed")
    tmp = tmp_path_factory.mktemp("gestures")
    script = tmp / "probe.py"
    script.write_text(PROBE, encoding="utf-8")
    run = subprocess.run([str(BLENDER), "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code",
                          "1", "--python", str(script), "--", str(tmp / "lib")], capture_output=True, text=True,
                         timeout=900, env={**os.environ, "PYTHONPATH": str(SRC)})
    assert run.returncode == 0, run.stderr[-3000:] + run.stdout[-3000:]
    result = json.loads(next(line for line in run.stdout.splitlines() if line.startswith("RESULT"))[6:])
    return load_library(tmp / "lib"), result


def frames(built, action_id):
    return {int(k): v for k, v in built[1]["entries"][action_id].items()}


def at(built, action_id, frame, name):
    return frames(built, action_id)[frame]["joints"][name]


def marker(spec, name, hand=None):
    return next(m for m in spec.markers if m.name == name and (hand is None or m.hand == hand))


def test_every_gesture_loads_as_a_library_entry(built):
    library, _ = built
    assert set(library.entries) == IDS
    kinds = {i: e.kind for i, e in library.entries.items()}
    assert {i for i, k in kinds.items() if k == "pose"} == {"freeze_run"}
    loops = {i for i, e in library.entries.items() if e.loop}
    assert loops == {"traffic_cop", "paint_strokes", "dj_scratch", "scrub_dish", "dry_stack", "walk_backward",
                     "head_tick", "cry_seated", "type_seated"} | LIVELY
    assert all(e.licence.startswith("original") for e in library.entries.values())


def test_loops_close_on_their_first_pose(built):
    library, _ = built
    for action_id, entry in library.entries.items():
        if entry.loop:
            keyed = frames(built, action_id)
            first, last = keyed[entry.frame_range[0]], keyed[entry.frame_range[1]]
            for name, position in first["joints"].items():
                assert last["joints"][name] == pytest.approx(position, abs=1e-3), (action_id, name)


def test_no_body_part_passes_through_another(built):
    rest, idle = built[1]["rest"]["overlap"], frames(built, "palm_stop")[0]["overlap"]
    for action_id in IDS:
        base = frames(built, action_id)[0]["overlap"] if action_id in ON_SIT_IDLE else idle
        for frame, data in frames(built, action_id).items():
            in_pocket = action_id in POCKETING and data["joints"]["RightHand"][1] < data["joints"]["Hips"][1] - 0.08
            for pair, count in data["overlap"].items():
                if in_pocket and pair == "right_arm|torso":
                    continue
                assert count <= max(rest[pair], base[pair]) + 12, (action_id, frame, pair, count)


def test_the_body_stays_on_or_above_the_floor(built):
    for action_id in IDS:
        for frame, data in frames(built, action_id).items():
            assert min(data["min_z"].values()) > -0.03, (action_id, frame, data["min_z"])


def test_the_face_stays_visible_and_unblocked(built):
    takeoff = marker(built[0].entries["faceplant"], "takeoff").frame
    for action_id in IDS:
        for frame, data in frames(built, action_id).items():
            if action_id == "faceplant" and frame > takeoff or action_id == "turn_around" and frame > 0:
                continue
            forward = data["face_forward"]
            assert forward[1] > math.cos(math.radians(60)), (action_id, frame, forward)
            assert data["occluded"]["front"] == 0, (action_id, frame)
            assert max(data["occluded"].values()) <= 1, (action_id, frame, data["occluded"])


def test_palm_stop_raises_one_palm_out_in_front(built):
    end = built[0].entries["palm_stop"].frame_range[1]
    hand, shoulder = at(built, "palm_stop", end, "RightHand"), at(built, "palm_stop", end, "RightArm")
    assert hand[1] - shoulder[1] > 0.35 and hand[2] > shoulder[2] - 0.1


def test_traffic_cop_holds_a_stop_palm_while_the_other_hand_waves_through(built):
    keyed = frames(built, "traffic_cop")
    stop = [d["joints"]["LeftHand"] for d in keyed.values()]
    wave = [d["joints"]["RightHand"] for d in keyed.values()]
    assert max(p[1] for p in stop) - min(p[1] for p in stop) < 0.06
    assert min(p[1] for p in stop) > 0.3 and min(p[2] for p in stop) > 1.0
    assert max(p[0] for p in wave) - min(p[0] for p in wave) > 0.3


def test_hand_it_over_opens_a_still_palm_by_its_grab_frame(built):
    spec = built[0].entries["hand_it_over"]
    grab = marker(spec, GRAB, "right")
    hand = at(built, "hand_it_over", grab.frame, "RightHand")
    end = at(built, "hand_it_over", spec.frame_range[1], "RightHand")
    assert hand[1] > 0.4 and 0.85 < hand[2] < 1.25
    assert math.dist(hand, end) < 0.03


def test_pocket_markers_put_the_right_hand_at_the_back_pocket(built):
    for action_id, name in (("pocket_in", RELEASE), ("pocket_out", GRAB)):
        frame = marker(built[0].entries[action_id], name, "right").frame
        hand, hips = at(built, action_id, frame, "RightHand"), at(built, action_id, frame, "Hips")
        assert hand[1] < hips[1] - 0.12, (action_id, hand, hips)
        assert abs(hand[2] - hips[2]) < 0.2 and 0.05 < hand[0] < 0.35, (action_id, hand, hips)


def test_pocket_in_starts_and_pocket_out_ends_with_the_hand_in_front(built):
    start = at(built, "pocket_in", 0, "RightHand")
    end = at(built, "pocket_out", built[0].entries["pocket_out"].frame_range[1], "RightHand")
    for hand in (start, end):
        assert hand[1] > 0.2 and hand[2] > 0.85


def test_periscope_holds_the_phone_high_and_out(built):
    end = built[0].entries["periscope"].frame_range[1]
    hand, head = at(built, "periscope", end, "RightHand"), at(built, "periscope", end, "Head")
    assert hand[2] > head[2] + 0.15 and hand[0] > 0.35


def test_flex_raises_both_fists_with_the_elbows_out(built):
    end = built[0].entries["flex"].frame_range[1]
    for side, sign in (("Right", 1), ("Left", -1)):
        hand, elbow = at(built, "flex", end, side + "Hand"), at(built, "flex", end, side + "ForeArm")
        shoulder = at(built, "flex", end, side + "Arm")
        assert hand[2] > shoulder[2] + 0.05 and sign * elbow[0] > 0.45, (side, hand, elbow)


def test_lunge_puts_a_foot_far_forward_and_reaches(built):
    end = built[0].entries["lunge"].frame_range[1]
    feet = [at(built, "lunge", end, f)[1] for f in ("RightFoot", "LeftFoot")]
    hand = at(built, "lunge", end, "RightHand")
    assert max(feet) - min(feet) > 0.5 and hand[1] > 0.7


def test_paint_strokes_sweep_the_brush_hand_in_front(built):
    keyed = frames(built, "paint_strokes")
    hands = [d["joints"]["RightHand"] for d in keyed.values()]
    assert min(h[1] for h in hands) > 0.3
    assert max(math.dist(a, b) for a in hands for b in hands) > 0.2


def test_dj_scratch_keeps_the_hand_on_the_record_and_scratches(built):
    spec = built[0].entries["dj_scratch"]
    assert marker(spec, GRAB, "right").frame == 0
    hands = [d["joints"]["RightHand"] for d in frames(built, "dj_scratch").values()]
    assert all(0.85 < h[2] < 1.1 and h[1] > 0.3 for h in hands)
    assert max(h[1] for h in hands) - min(h[1] for h in hands) > 0.08


def test_scrub_dish_holds_the_plate_and_scrubs_it(built):
    keyed = frames(built, "scrub_dish")
    plate = [d["joints"]["LeftHand"] for d in keyed.values()]
    sponge = [d["joints"]["RightHand"] for d in keyed.values()]
    assert max(math.dist(a, b) for a in plate for b in plate) < 0.08
    assert max(math.dist(a, b) for a in sponge for b in sponge) > 0.12
    assert all(math.dist(a, b) < 0.4 for a, b in zip(plate, sponge))


def test_dry_stack_lifts_on_the_left_and_stacks_on_the_right(built):
    spec = built[0].entries["dry_stack"]
    grab, release = marker(spec, GRAB, "right"), marker(spec, RELEASE, "right")
    assert grab.frame < release.frame
    picked = at(built, "dry_stack", grab.frame, "RightHand")
    stacked = at(built, "dry_stack", release.frame, "RightHand")
    assert stacked[0] - picked[0] > 0.3


def test_floor_sit_ends_cross_legged_on_the_floor(built):
    spec = built[0].entries["floor_sit"]
    end = spec.frame_range[1]
    assert marker(spec, "seat").frame == end
    data = frames(built, "floor_sit")[end]
    assert data["joints"]["Hips"][2] < 0.35
    knees = data["joints"]["RightLeg"], data["joints"]["LeftLeg"]
    assert knees[0][0] - knees[1][0] > 0.4 and all(k[2] < 0.3 for k in knees)
    feet = data["joints"]["RightFoot"], data["joints"]["LeftFoot"]
    assert feet[0][0] < knees[0][0] - 0.1 and feet[1][0] > knees[1][0] + 0.1
    assert spec.root_offset is None or math.hypot(*spec.root_offset) < 0.2


def test_seated_leans_start_on_the_floor_sit_and_tilt_sideways(built):
    seated = frames(built, "floor_sit")[built[0].entries["floor_sit"].frame_range[1]]["joints"]
    for action_id, sign in (("sit_lean_left", -1), ("sit_lean_right", 1)):
        spec = built[0].entries[action_id]
        start = frames(built, action_id)[0]["joints"]
        for name in ("Hips", "RightFoot", "LeftFoot", "Head", "RightHand"):
            assert start[name] == pytest.approx(seated[name], abs=0.01), (action_id, name)
        lean = frames(built, action_id)[marker(spec, "lean").frame]["joints"]
        assert sign * (lean["Head"][0] - start["Head"][0]) > 0.15
        assert lean["Hips"] == pytest.approx(start["Hips"], abs=0.03)


def test_shrug_turns_the_palms_out_and_up(built):
    spec = built[0].entries["shrug"]
    frame = marker(spec, "shrug").frame
    for side, sign in (("Right", 1), ("Left", -1)):
        hand = at(built, "shrug", frame, side + "Hand")
        assert sign * hand[0] > 0.4 and hand[2] > 0.85, (side, hand)


def test_waiter_bow_bends_forward_and_sets_the_plate_down(built):
    spec = built[0].entries["waiter_bow"]
    bow = marker(spec, "bow").frame
    head, hips = at(built, "waiter_bow", bow, "Head"), at(built, "waiter_bow", bow, "Hips")
    assert head[1] - hips[1] > 0.2
    release = marker(spec, RELEASE, "right")
    assert at(built, "waiter_bow", release.frame, "RightHand")[1] > 0.4


def test_walk_backward_steps_back_at_its_travel_speed(built):
    spec = built[0].entries["walk_backward"]
    keyed = frames(built, "walk_backward")
    end = spec.frame_range[1]
    for side in ("Right", "Left"):
        contact = marker(spec, side.lower() + "_contact").frame
        stance = [(contact + i) % end for i in range(end // 2 + 1)]
        feet = [keyed[f]["joints"][side + "Foot"] for f in stance]
        assert max(f[2] for f in feet) - min(f[2] for f in feet) < 0.015, side
        speed = (feet[-1][1] - feet[0][1]) * 30 / (end // 2)
        assert speed == pytest.approx(spec.travel_mps, rel=0.15), side
        swing = [keyed[(contact + end // 2 + i) % end]["joints"][side + "Foot"][2] for i in range(end // 2)]
        assert max(swing) - feet[0][2] > 0.05, side
    assert keyed[0]["joints"]["Hips"][1] == pytest.approx(keyed[end]["joints"]["Hips"][1], abs=0.01)


def test_freeze_run_holds_one_foot_in_the_air(built):
    joints = frames(built, "freeze_run")[0]["joints"]
    feet = sorted((joints["RightFoot"][2], joints["LeftFoot"][2]))
    assert feet[1] - feet[0] > 0.2 and feet[0] < 0.2
    arms = joints["RightHand"][1], joints["LeftHand"][1]
    assert abs(arms[0] - arms[1]) > 0.3


def test_head_tick_snaps_the_head_on_each_tick(built):
    spec = built[0].entries["head_tick"]
    tick = marker(spec, "tick").frame
    keyed = frames(built, "head_tick")
    rest, ticked = keyed[0]["face_forward"], keyed[tick]["face_forward"]
    angle = math.degrees(math.acos(max(-1, min(1, sum(a * b for a, b in zip(rest, ticked))))))
    assert angle > 8


def test_faceplant_flies_and_lands_flat_face_down_in_a_still_hold(built):
    spec = built[0].entries["faceplant"]
    assert not spec.loop
    keyed = frames(built, "faceplant")
    end = spec.frame_range[1]
    takeoff, impact = marker(spec, "takeoff").frame, marker(spec, "impact").frame
    assert takeoff < impact < end
    assert any(min(keyed[f]["min_z"].values()) > 0.1 for f in range(takeoff, impact))
    hit = keyed[impact]
    assert hit["face_forward"][2] < -0.6 and hit["joints"]["Head"][2] < 0.45
    last = keyed[end]
    assert last["face_forward"][2] < -0.8
    assert last["joints"]["Hips"][2] < 0.35 and last["joints"]["Head"][2] < 0.35
    assert last["joints"]["Head"][1] - last["joints"]["Hips"][1] > 0.4
    assert last["joints"]["Hips"][1] - keyed[0]["joints"]["Hips"][1] > 0.8
    for name, position in last["joints"].items():
        assert keyed[end - 2]["joints"][name] == pytest.approx(position, abs=1e-3), name
    assert spec.root_offset is not None and spec.root_offset[1] > 0.8


def test_pocket_out_seated_stays_seated_and_brings_the_prop_to_the_front(built):
    spec = built[0].entries["pocket_out_seated"]
    keyed = frames(built, "pocket_out_seated")
    end = spec.frame_range[1]
    hips = [keyed[f]["joints"]["Hips"][2] for f in range(end + 1)]
    assert max(hips) < 0.55 and max(hips) - min(hips) < 0.06
    assert marker(spec, "seat").frame == 0
    grab = marker(spec, GRAB, "right").frame
    hand, seat = at(built, "pocket_out_seated", grab, "RightHand"), at(built, "pocket_out_seated", grab, "Hips")
    assert hand[1] < seat[1] - 0.12 and abs(hand[2] - seat[2]) < 0.2 and 0.05 < hand[0] < 0.4
    held, seat = at(built, "pocket_out_seated", end, "RightHand"), at(built, "pocket_out_seated", end, "Hips")
    assert held[1] > seat[1] + 0.3 and held[2] > seat[2] + 0.25


def _spread(built, action_id, name, axis):
    values = [f["joints"][name][axis] for f in frames(built, action_id).values()]
    return max(values) - min(values)


def _head_swing(built, action_id):
    facing = [f["face_forward"] for f in frames(built, action_id).values()]
    yaws = [math.degrees(math.atan2(-x, y)) for x, y, _ in facing]
    return max(yaws) - min(yaws)


def test_end_poses_that_carry_the_gag_hold_instead_of_settling(built):
    library, _ = built
    held = {i for i, e in library.entries.items() if not e.settle}
    assert held == {"palm_stop", "hand_it_over", "pocket_out", "periscope", "flex", "turn_around"}


def test_idle_fidget_shifts_the_weight_and_glances_around(built):
    assert _head_swing(built, "idle_fidget") > 10
    assert _spread(built, "idle_fidget", "Head", 0) > 0.03
    for frame in frames(built, "idle_fidget").values():
        assert min(frame["joints"]["RightFoot"][2], frame["joints"]["LeftFoot"][2]) < 0.15


def test_impatient_tap_taps_a_foot_with_the_hands_on_the_hips(built):
    keyed = frames(built, "impatient_tap")
    assert 0.025 < _spread(built, "impatient_tap", "RightFoot", 2) < 0.1
    assert _spread(built, "impatient_tap", "LeftFoot", 2) < 0.01
    for frame in keyed.values():
        hand, hips = frame["joints"]["RightHand"], frame["joints"]["Hips"]
        assert abs(hand[2] - hips[2]) < 0.25 and hand[0] > hips[0] + 0.2


def test_excited_bounce_bobs_the_body_with_both_fists_up(built):
    assert _spread(built, "excited_bounce", "Hips", 2) > 0.02
    for frame in frames(built, "excited_bounce").values():
        joints = frame["joints"]
        assert joints["RightHand"][2] > joints["Head"][2] - 0.3 and joints["LeftHand"][2] > joints["Head"][2] - 0.3


def test_sit_fidget_stays_seated_and_swings_the_legs_while_looking_around(built):
    spec = built[0].entries["sit_fidget"]
    assert "sit" in spec.tags and marker(spec, "seat").frame == 0
    hips = [f["joints"]["Hips"][2] for f in frames(built, "sit_fidget").values()]
    assert max(hips) < 0.55 and max(hips) - min(hips) < 0.02
    assert _spread(built, "sit_fidget", "RightFoot", 1) > 0.04
    assert _head_swing(built, "sit_fidget") > 10


def test_floor_fidget_starts_on_the_floor_sit_end_and_stays_seated_while_looking_around(built):
    spec = built[0].entries["floor_fidget"]
    assert {"sit", "floor", "fidget", "background"} <= set(spec.tags) and spec.loop
    assert 32 <= spec.frame_range[1] <= 40
    assert spec.root_offset is None or math.hypot(*spec.root_offset) < 0.2
    seated = frames(built, "floor_sit")[built[0].entries["floor_sit"].frame_range[1]]["joints"]
    start = frames(built, "floor_fidget")[0]["joints"]
    for name in ("Hips", "RightFoot", "LeftFoot", "RightLeg", "LeftLeg"):
        assert start[name] == pytest.approx(seated[name], abs=0.03), name
    hips = [f["joints"]["Hips"][2] for f in frames(built, "floor_fidget").values()]
    assert max(hips) < 0.35 and max(hips) - min(hips) < 0.03
    assert _head_swing(built, "floor_fidget") > 10
    assert _spread(built, "floor_fidget", "RightHand", 2) > 0.03


def test_turn_around_turns_the_body_half_round_in_place_and_ends_on_the_idle_stance(built):
    spec = built[0].entries["turn_around"]
    keyed = frames(built, "turn_around")
    end, turned = spec.frame_range[1], marker(spec, "turned").frame
    yaw = math.degrees(math.atan2(-keyed[end]["face_forward"][0], keyed[end]["face_forward"][1]))
    assert abs(abs(yaw) - 180) < 15
    assert keyed[turned]["face_forward"][1] < -0.9
    for frame in keyed.values():
        assert math.hypot(*frame["joints"]["Hips"][:2]) < 0.05
    rest = {n: keyed[0]["joints"][n][2] for n in ("Head", "RightHand", "LeftHand", "Hips")}
    for name, z in rest.items():
        assert keyed[end]["joints"][name][2] == pytest.approx(z, abs=0.03), name


def test_cry_seated_stays_on_the_driving_seat_with_the_fists_by_the_face_heaving(built):
    spec = built[0].entries["cry_seated"]
    assert {"sit", "drive"} <= set(spec.tags) and marker(spec, "seat").frame == 0
    keyed = frames(built, "cry_seated")
    hips = [f["joints"]["Hips"][2] for f in keyed.values()]
    assert max(hips) < 0.55 and max(hips) - min(hips) < 0.02
    for frame in keyed.values():
        joints = frame["joints"]
        assert joints["RightHand"][2] > joints["Head"][2] - 0.1 and joints["LeftHand"][2] > joints["Head"][2] - 0.1
    faces = [f["face"] for f in keyed.values()]
    assert max(math.dist(a, b) for a in faces for b in faces) > 0.03


def test_type_seated_stays_seated_with_both_hands_forward_tapping(built):
    spec = built[0].entries["type_seated"]
    assert {"sit", "chair"} <= set(spec.tags) and marker(spec, "seat").frame == 0
    keyed = frames(built, "type_seated")
    hips = [f["joints"]["Hips"][2] for f in keyed.values()]
    assert max(hips) < 0.55 and max(hips) - min(hips) < 0.02
    for frame in keyed.values():
        joints = frame["joints"]
        for hand in ("RightHand", "LeftHand"):
            assert joints[hand][1] > joints["Hips"][1] + 0.35 and joints[hand][2] > joints["Hips"][2] + 0.2
    assert _spread(built, "type_seated", "RightHand", 2) > 0.02
