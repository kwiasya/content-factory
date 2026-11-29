"""Bake and bind action assets for the shared Bacon Hair armature.

Build in a fresh Blender process:
    Blender -b --factory-startup --python-exit-code 1 --python src/cf/rbx/blender/actions.py -- [--only id,id] [--no-previews]

The target rig is the L1 cast rig in channels/roblox-family/cast/cast.blend: plain Mixamo
joint names, normalized to a 1.8 m body standing on its root and facing +Y. Use
bind_action() on such a rig. It binds the action at its native frame numbers; the caller
owns the shot clock and the root transform.
"""

from __future__ import annotations

import argparse
import datetime
import json
import math
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, replace
from pathlib import Path

import bpy
from mathutils import Euler, Matrix, Quaternion, Vector

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from cf.rbx.actions import (ACTION_FPS, GRAB, RELEASE, SCHEMA, ActionLibrary, ActionSpec, Marker, library_dir,
                            quaternion_flips)
from cf.rbx import series_root
from cf.rbx.cast import BODY_HEIGHT_M
from cf.research.store import local_root
from cf.rbx.episode import BONES, SKELETON

PREFIX = "mixamorig:"
HIPS = PREFIX + "Hips"
ORIGINAL = "src/cf/rbx/blender/actions.py"
BODY_HEIGHT = BODY_HEIGHT_M
ROOT_OFFSET_MIN_M = 0.05
UAL_BONES = dict(zip(
    ("Hips", "Spine", "Spine1", "Spine2", "Neck", "Head",
     "LeftShoulder", "LeftArm", "LeftForeArm", "LeftHand",
     "RightShoulder", "RightArm", "RightForeArm", "RightHand",
     "LeftUpLeg", "LeftLeg", "LeftFoot", "LeftToeBase",
     "RightUpLeg", "RightLeg", "RightFoot", "RightToeBase"),
    ("pelvis", "spine_01", "spine_02", "spine_03", "neck_01", "Head",
     "clavicle_l", "upperarm_l", "lowerarm_l", "hand_l",
     "clavicle_r", "upperarm_r", "lowerarm_r", "hand_r",
     "thigh_l", "calf_l", "foot_l", "ball_l",
     "thigh_r", "calf_r", "foot_r", "ball_r"),
))
DRIVEN_BONES = tuple(PREFIX + bone for bone in UAL_BONES)
LOCKED_BONES = (PREFIX + "LeftShoulder", PREFIX + "RightShoulder")
SEGMENT_END = {
    "Hips": "Spine", "Spine": "Spine1", "Spine1": "Spine2", "Spine2": "Neck", "Neck": "Head",
    "LeftShoulder": "LeftArm", "LeftArm": "LeftForeArm", "LeftForeArm": "LeftHand",
    "RightShoulder": "RightArm", "RightArm": "RightForeArm", "RightForeArm": "RightHand",
    "LeftUpLeg": "LeftLeg", "LeftLeg": "LeftFoot", "LeftFoot": "LeftToeBase",
    "RightUpLeg": "RightLeg", "RightLeg": "RightFoot", "RightFoot": "RightToeBase",
}
DOWNLOADS = local_root() / "asset-library" / "downloads"
CAST_BLEND = series_root() / "cast" / "cast.blend"
SOURCES = {
    "ual1": (DOWNLOADS / "quaternius-ual1/extracted/Universal Animation Library[Standard]/Unreal-Godot/UAL1_Standard.glb",
             "CC0-1.0 (Quaternius Universal Animation Library)"),
    "ual2": (DOWNLOADS / "quaternius-ual2/extracted/Universal Animation Library 2[Standard]/Unreal-Godot/UAL2_Standard.glb",
             "CC0-1.0 (Quaternius Universal Animation Library 2)"),
    "mixamo": (DOWNLOADS / "mixamo",
               "Mixamo terms (Adobe): use in own videos; never redistribute the raw files"),
}
ORIGINAL_LICENCE = "original (Content Factory), authored in " + ORIGINAL


def rename_mixamo_joints(armature: bpy.types.Object) -> None:
    """Normalize the Sketchfab joint names used by the shared cast rig."""
    for canonical, glb in BONES.items():
        if canonical not in armature.data.bones and glb in armature.data.bones:
            armature.data.bones[glb].name = canonical


def _set_action(armature, action):
    animation = armature.animation_data_create()
    animation.action = action
    animation.action_slot = action.slots[0]


def _quaternion_tracks(action) -> dict:
    tracks = {}
    for curve in (c for layer in action.layers for strip in layer.strips for bag in strip.channelbags
                  for c in bag.fcurves):
        if curve.data_path.endswith("rotation_quaternion"):
            tracks.setdefault(curve.data_path, {})[curve.array_index] = curve
    return {path: [curves[i] for i in range(4)] for path, curves in tracks.items() if len(curves) == 4}


def _negate(curves, keys=None) -> None:
    for curve in curves:
        for k, point in enumerate(curve.keyframe_points):
            if keys is None or k in keys:
                point.co[1], point.handle_left[1], point.handle_right[1] = (
                    -point.co[1], -point.handle_left[1], -point.handle_right[1])
        curve.update()


def _one_side_quaternions(action) -> None:
    """Negate quaternion keys so each bone's track stays on one side (``quaternion_flips``)."""
    for curves in _quaternion_tracks(action).values():
        if len({len(c.keyframe_points) for c in curves}) != 1:
            continue
        keys = [tuple(c.keyframe_points[k].co[1] for c in curves) for k in range(len(curves[0].keyframe_points))]
        _negate(curves, {k for k, flip in enumerate(quaternion_flips(keys)) if flip})


def side_matched(action, before, before_time: float, time: float):
    """``action``, or a copy of it with whole bone tracks negated, so that at ``time`` every bone's quaternion
    is on the same side as in ``before`` at ``before_time``: the crossfade between them then turns each bone
    the short way round."""
    previous = _quaternion_tracks(before)
    opposed = [path for path, curves in _quaternion_tracks(action).items() if path in previous
               and sum(a.evaluate(time) * b.evaluate(before_time) for a, b in zip(curves, previous[path])) < 0]
    if not opposed:
        return action
    copy = action.copy()
    tracks = _quaternion_tracks(copy)
    for path in opposed:
        _negate(tracks[path])
    return copy


def bind_action(armature: bpy.types.Object, library: ActionLibrary,
                entry: ActionSpec) -> bpy.types.Action:
    """Append a library action on first use and bind its object slot to this rig."""
    rename_mixamo_joints(armature)
    missing = set(BONES).difference(armature.pose.bones.keys())
    if missing:
        raise ValueError(f"{armature.name}: missing Bacon Hair joints {sorted(missing)}")
    path = str(library.blend_path.resolve())
    action = next((ac for ac in bpy.data.actions if ac.get("cf_action_library") == path
                   and ac.get("cf_action_source", ac.name) == entry.action), None)
    if action is None:
        with bpy.data.libraries.load(path, link=False) as (source, destination):
            if entry.action not in source.actions:
                raise KeyError(f"{path}: missing Blender action {entry.action!r}")
            destination.actions = [entry.action]
        action, = destination.actions
        action["cf_action_library"] = path
        action["cf_action_source"] = entry.action
        _one_side_quaternions(action)
    for name in DRIVEN_BONES:
        armature.pose.bones[name].rotation_mode = "QUATERNION"
    _set_action(armature, action)
    return action


def marker_world_position(armature: bpy.types.Object, marker: Marker) -> Vector:
    """Read the evaluated joint head after setting the scene to the marker frame."""
    if marker.bone is None:
        raise ValueError(f"marker {marker.name!r} has no joint")
    evaluated = armature.evaluated_get(bpy.context.evaluated_depsgraph_get())
    return evaluated.matrix_world @ evaluated.pose.bones[marker.bone].head


def _marker(name, frame, bone=None):
    hand = {"RightHand": "right", "LeftHand": "left"}.get(bone)
    return Marker(name, frame, PREFIX + bone if bone else None, hand)


@dataclass(frozen=True)
class Take:
    """A source clip retimed to ``frames`` (30 fps) over the ``trim`` source range.

    ``event`` is (marker name, joint, measure): the marker lands on the frame where the
    joint reaches furthest in front of the chest (reach), the head turns furthest from the hips
    (turn), or on the last frame (end). The root's start offset is removed unless
    ``keep_root``, so takes that chain (sit_sofa into sit_idle) share one root.
    Each continuation names a whole action from the same pack and its duration in
    output frames. Each alias names a catalogue ID and its tags for the same baked action.
    """

    pack: str
    source: str
    tags: tuple[str, ...]
    loop: bool = False
    trim: tuple[int, int] | None = None
    frames: int | None = None
    event: tuple[str, str, str] | None = None
    keep_root: bool = False
    notes: str = ""
    markers: tuple[Marker, ...] = ()
    continuation: tuple[tuple[str, int], ...] = ()
    aliases: tuple[tuple[str, tuple[str, ...]], ...] = ()
    floor_contact: bool = False
    settle: bool = True


IN_PLACE = "In-place cycle. Move the cast root at travel_mps times the role scale."
SEAT_NOTE = ("Seated hips end 0.19 m behind the root and 0.42 m above the floor (1.8 m body); "
             "put the root in front of the seat so the seat marker lands on the cushion.")
TAKES = {
    "idle": Take("ual1", "Idle_Loop", ("standing",), True, frames=44),
    "walk_in": Take("ual1", "Walk_Loop", ("locomotion", "walk"), True, frames=32, notes=IN_PLACE),
    "run": Take("mixamo", "01-run-inplace.fbx", ("locomotion", "run"), True, notes=IN_PLACE),
    "sneak": Take("ual1", "Crouch_Fwd_Loop", ("locomotion", "sneak", "crouch"), True, frames=44, notes=IN_PLACE),
    "sneak_peek": Take("mixamo", "06-look-over-shoulder.fbx", ("search", "reaction"),
                       trim=(10, 54), frames=28, event=("look_back", "Head", "turn")),
    "look_around": Take("mixamo", "06-look-behind.fbx", ("search",), frames=48,
                        event=("look_back", "Head", "turn")),
    "crouch_hide": Take("ual1", "Crouch_Idle_Loop", ("crouch", "hide"), True, frames=38),
    "point": Take("mixamo", "07-point-forward.fbx", ("accuse", "point"),
                  trim=(18, 69), frames=25, event=("hand_at", "RightHand", "reach")),
    "sit_sofa": Take("ual1", "Sitting_Enter", ("sit", "sofa"), frames=24, event=("seat", "Hips", "end"),
                     keep_root=True, notes=SEAT_NOTE, aliases=(("sit_enter", ("sit", "chair")),)),
    "sit_idle": Take("ual1", "Sitting_Idle_Loop", ("sit", "sofa"), True, frames=40,
                     event=("seat", "Hips", "end"), keep_root=True, notes=SEAT_NOTE,
                     aliases=(("sit_chair_idle", ("sit", "chair")),)),
    "arms_crossed": Take("ual2", "Idle_FoldArms_Loop", ("authority", "mom"), True, frames=36,
                         aliases=(("fold_arms", ("authority", "mom")),),
                         notes="The hands overlap the opposite forearms as part of the fold. Check close framing for sleeve intersections."),
    "kneel_down": Take("mixamo", "03-kneel-down.fbx", ("kneel", "beg"), frames=30,
                       notes="Ends on one knee. Base pose of beg_kneel."),
    "shake_no": Take("ual2", "Idle_No_Loop", ("authority", "mom", "no"), frames=40),
    "knockback": Take("ual2", "Hit_Knockback", ("karma", "hit", "reaction"), frames=18,
                      notes="Falls flat on the back; the head ends about 0.6 m behind the root."),
}

TAKES.update({
    "jump_start": Take("ual1", "Jump_Start", ("jump", "takeoff"), keep_root=True),
    "jump_loop": Take("ual1", "Jump_Loop", ("jump", "airborne"), True, keep_root=True),
    "jump_land": Take("ual1", "Jump_Land", ("jump", "land"), keep_root=True),
    "jump": Take("ual1", "Jump_Start", ("jump",), frames=12, keep_root=True,
                 continuation=(("Jump_Loop", 6), ("Jump_Land", 12)),
                 notes="One jump from crouch through the airborne cycle to a standing landing."),
    "hit_knockback": replace(TAKES["knockback"], floor_contact=True),
    "hit_head": Take("ual1", "Hit_Head", ("hit", "reaction")),
    "hit_chest": Take("ual1", "Hit_Chest", ("hit", "reaction")),
    "overhand_throw": Take("ual2", "OverhandThrow", ("throw",), frames=40,
                           markers=(_marker(RELEASE, 11, "RightHand"),)),
    "pickup_table": Take("ual1", "PickUp_Table", ("grab", "table"),
                         event=(GRAB, "LeftHand", "reach")),
    "push_loop": Take("ual1", "Push_Loop", ("locomotion", "push"), True, notes=IN_PLACE),
    "walk_carry": Take("ual2", "Walk_Carry_Loop", ("locomotion", "walk", "carry"), True, notes=IN_PLACE),
    "interact": Take("ual1", "Interact", ("reach", "press"), event=("hand_at", "LeftHand", "reach")),
    "fix_kneel": Take("ual1", "Fixing_Kneeling", ("kneel", "repair")),
    "nod_yes": Take("ual2", "Yes", ("yes", "reaction")),
    "dance_loop": Take("ual1", "Dance_Loop", ("dance",), True),
    "drive_seated": Take("ual1", "Driving_Loop", ("sit", "drive"), True,
                         event=("seat", "Hips", "end"), keep_root=True),
    "phone_talk": Take("ual2", "Idle_TalkingPhone_Loop", ("phone",), True,
                       notes="Hold the phone at the right ear throughout the cycle."),
})


@dataclass(frozen=True)
class Beat:
    """One keyed pose of a Gesture, on top of the idle stance.

    Authoring frame: x to the character's left, y to its back, z up (the raw glb import,
    facing -Y); the builder turns it to the cast's +Y facing. ``turns`` are world-axis
    Euler degrees (pitch, roll, yaw) per joint, positive pitch bends forward. ``right`` and
    ``left`` are wrist targets from the root, ``hips`` is (back, up), both in body heights.
    """

    frame: int
    turns: dict[str, tuple[float, float, float]]
    right: tuple[float, float, float] | None = None
    left: tuple[float, float, float] | None = None
    hips: tuple[float, float] = (0, 0)


def _beat(frame, *, right=None, left=None, hips=(0, 0), **turns):
    return Beat(frame, turns, right, left, hips)


@dataclass(frozen=True)
class Gesture:
    beats: tuple[Beat, ...]
    tags: tuple[str, ...]
    markers: tuple[Marker, ...] = ()
    loop: bool = False
    notes: str = ""
    base: str = "idle"
    settle: bool = True


REACH_NOTE = ("Switch the prop into the hand on grab_f and out of it on release_f; "
              "use a grip offset for the wrist.")
GESTURES = {
    "open_fridge": Gesture((
        _beat(0), _beat(4, Spine2=(-5, 0, 7), Head=(8, 0, -6)),
        _beat(10, right=(-.13, -.26, .66), Spine2=(-9, 0, 12)),
        _beat(15, right=(-.30, -.18, .66), Spine2=(4, 0, -14)),
        _beat(22, right=(-.34, -.12, .62), Spine2=(2, 0, -18)),
    ), ("reach", "fridge", "door"), (_marker(GRAB, 10, "RightHand"),
                                     _marker(RELEASE, 22, "RightHand")), notes=REACH_NOTE),
    "grab_from_fridge": Gesture((
        _beat(0), _beat(6, right=(-.14, -.27, .60), Spine2=(-13, 0, 8)),
        _beat(10, right=(-.12, -.31, .57), Spine2=(-16, 0, 10)),
        _beat(15, right=(-.15, -.15, .59), left=(.10, -.17, .57), Head=(11, 0, 0)),
        _beat(20, right=(-.10, -.18, .56), left=(.10, -.18, .56), Head=(8, 0, 0)),
    ), ("grab", "fridge", "burger"), (_marker(GRAB, 10, "RightHand"),), notes=REACH_NOTE, settle=False),
    "open_cabinet": Gesture((
        _beat(0), _beat(6, Spine=(16, 0, 4), Head=(19, 0, 0)),
        _beat(12, right=(-.17, -.28, .46), hips=(0, -.04), Spine=(19, 0, 8)),
        _beat(18, right=(-.34, -.14, .46), hips=(.03, -.03), Spine2=(6, 0, -16)),
        _beat(25, right=(-.36, -.10, .46), Spine2=(0, 0, -22)),
    ), ("reach", "cabinet", "door"), (_marker(GRAB, 12, "RightHand"),
                                       _marker(RELEASE, 25, "RightHand")), notes=REACH_NOTE),
    "flip_cushion": Gesture((
        _beat(0), _beat(6, hips=(.025, -.055), Spine=(24, 0, 0), LeftLeg=(-18, 0, 0), RightLeg=(-18, 0, 0)),
        _beat(12, hips=(.02, -.065), Spine=(32, 0, 0), right=(-.16, -.22, .31), left=(.18, -.23, .33)),
        _beat(16, right=(-.15, -.30, .63), left=(.19, -.25, .61), Spine=(-5, 0, 0)),
        _beat(22, right=(-.20, -.23, .58), left=(.28, -.11, .55), Head=(9, 0, -8)),
    ), ("bend", "reach", "lift", "sofa"), (_marker(GRAB, 12, "RightHand"),
                                            _marker(GRAB, 12, "LeftHand"),
                                            _marker("cushion_up", 16)), notes=REACH_NOTE),
    "stuff_under_cushion": Gesture((
        _beat(0, right=(-.12, -.17, .57)),
        _beat(7, hips=(.025, -.05), Spine=(25, 0, 0), right=(-.15, -.25, .39), left=(.17, -.25, .48)),
        _beat(12, hips=(.03, -.065), Spine=(34, 0, 0), right=(-.11, -.27, .30), left=(.15, -.28, .42)),
        _beat(18, hips=(.02, -.04), Spine=(22, 0, 0), right=(-.20, -.18, .39), left=(.17, -.23, .37)),
        _beat(24),
    ), ("bend", "hide", "sofa", "burger"), (_marker(GRAB, 7, "LeftHand"),
                                            _marker(RELEASE, 12, "RightHand")), notes=REACH_NOTE),
    "hide_behind_back": Gesture((
        _beat(0, right=(-.12, -.19, .54)), _beat(5, right=(-.31, -.11, .49), Head=(5, 0, 12)),
        _beat(9, right=(-.34, .11, .52), Spine2=(0, 0, -10)),
        _beat(14, right=(-.21, .18, .50), Head=(0, 0, 15)),
        _beat(20, right=(-.21, .18, .50), Head=(0, 0, 15)),
    ), ("hide", "burger"), (_marker("hand_at", 14, "RightHand"),),
       notes="Use a front-facing camera to conceal the hand behind the body.", settle=False),
    "hide_in_cabinet": Gesture((
        _beat(0, right=(-.14, -.18, .53)),
        _beat(6, hips=(.03, -.05), Spine=(25, 0, 5), LeftUpLeg=(-22, 0, 0), RightUpLeg=(-22, 0, 0),
              LeftLeg=(34, 0, 0), RightLeg=(34, 0, 0)),
        _beat(12, hips=(.025, -.07), Spine=(34, 0, 5), right=(-.12, -.31, .30), left=(.20, -.24, .39),
              LeftUpLeg=(-28, 0, 0), RightUpLeg=(-28, 0, 0), LeftLeg=(45, 0, 0), RightLeg=(45, 0, 0)),
        _beat(18, hips=(.03, -.04), Spine=(17, 0, -8), right=(-.23, -.14, .42)),
        _beat(24),
    ), ("crouch", "hide", "cabinet", "burger"), (_marker(RELEASE, 12, "RightHand"),), notes=REACH_NOTE),
    "snatch_back": Gesture((
        _beat(0, Spine2=(0, 0, -12)), _beat(4, right=(-.17, -.33, .65), Spine2=(14, 0, 19)),
        _beat(8, right=(-.11, -.15, .59), left=(.10, -.17, .53), Spine2=(-8, 0, -10)),
        _beat(16, right=(-.13, -.17, .55), left=(.13, -.17, .55)),
    ), ("snatch", "grab", "burger"), (_marker(GRAB, 4, "RightHand"),), notes=REACH_NOTE, settle=False),
    "take_item": Gesture((
        _beat(0), _beat(6, right=(-.16, -.21, .60), Head=(8, 0, 0)),
        _beat(10, right=(-.19, -.30, .59), Spine2=(10, 0, 6)),
        _beat(15, right=(-.16, -.17, .54), Head=(12, 0, 0)),
        _beat(24, right=(-.13, -.17, .59), Head=(10, 0, 0)),
    ), ("grab", "authority", "burger"), (_marker(GRAB, 10, "RightHand"),), notes=REACH_NOTE, settle=False),
    "raise_trophy": Gesture((
        _beat(0, right=(-.12, -.16, .55)), _beat(4, right=(-.16, -.18, .54), Head=(10, 0, 0)),
        _beat(9, right=(-.25, -.15, .88), Spine2=(-6, 0, -7), Head=(-15, 0, -11)),
        _beat(14, right=(-.29, -.11, .91), Head=(-17, 0, -17)),
        _beat(22, right=(-.29, -.11, .91), Head=(-17, 0, -17)),
    ), ("victory", "burger"), (_marker("hand_at", 14, "RightHand"),), settle=False),
    "tiptoe": Gesture((
        _beat(0, Spine=(13, 0, 0), LeftUpLeg=(-20, 0, 0), RightUpLeg=(16, 0, 0),
              LeftLeg=(16, 0, 0), RightLeg=(19, 0, 0), RightFoot=(19, 0, 0)),
        _beat(6, Spine=(16, 0, -4), LeftUpLeg=(-4, 0, 0), RightUpLeg=(-22, 0, 0),
              LeftLeg=(9, 0, 0), RightLeg=(65, 0, 0), RightFoot=(15, 0, 0)),
        _beat(12, Spine=(13, 0, 0), RightUpLeg=(-20, 0, 0), LeftUpLeg=(16, 0, 0),
              RightLeg=(16, 0, 0), LeftLeg=(19, 0, 0), LeftFoot=(19, 0, 0)),
        _beat(18, Spine=(16, 0, 4), RightUpLeg=(-4, 0, 0), LeftUpLeg=(-22, 0, 0),
              RightLeg=(9, 0, 0), LeftLeg=(65, 0, 0), LeftFoot=(15, 0, 0)),
    ), ("locomotion", "sneak"), (_marker("left_contact", 0, "LeftFoot"),
                                 _marker("right_contact", 12, "RightFoot")), True,
       IN_PLACE),
    "cry": Gesture((
        _beat(0, right=(-.20, -.19, .64), left=(.20, -.19, .63), Head=(5, 0, 3), Spine2=(4, 0, 0)),
        _beat(5, right=(-.19, -.20, .66), left=(.19, -.20, .65), Head=(10, 0, -4), Spine2=(8, 0, 0)),
        _beat(10, right=(-.20, -.19, .64), left=(.20, -.19, .63), Head=(4, 0, 4), Spine2=(4, 0, 0)),
        _beat(15, right=(-.19, -.20, .66), left=(.19, -.20, .65), Head=(11, 0, -3), Spine2=(8, 0, 0)),
    ), ("cry", "reaction"), (_marker("sob", 5),), True,
       "Pair with the cry or sob decal. The fists sit beside the face, below the eye line."),
    "angry_stomp": Gesture((
        _beat(0), _beat(5, Spine2=(13, 0, -12), RightUpLeg=(-51, 5, 0), RightLeg=(57, 0, 0),
                       right=(-.23, -.20, .52), left=(.22, -.19, .49)),
        _beat(9, Spine2=(18, 0, 0), RightUpLeg=(-8, 0, 0), RightLeg=(3, 0, 0),
              right=(-.23, -.19, .59), left=(.23, -.18, .59)),
        _beat(14, Spine2=(5, 0, 0), RightArm=(13, 13, 0), LeftArm=(13, -13, 0)),
        _beat(18),
    ), ("angry", "stomp", "reaction"), (_marker("right_contact", 9, "RightFoot"),)),
    "shock_jump_back": Gesture((
        _beat(0), _beat(4, Spine2=(10, 0, 0), LeftUpLeg=(-11, 0, 0), RightUpLeg=(-11, 0, 0),
                       LeftLeg=(20, 0, 0), RightLeg=(20, 0, 0)),
        _beat(8, hips=(.13, .085), Spine=(-15, 0, 0), Head=(-18, 0, 0),
              right=(-.29, -.11, .78), left=(.30, -.10, .78),
              LeftUpLeg=(-27, 0, 0), RightUpLeg=(-14, 0, 0), RightLeg=(31, 0, 0), LeftLeg=(20, 0, 0)),
        _beat(12, hips=(.22, 0), Spine2=(-7, 0, 0), right=(-.31, .01, .71), left=(.30, .01, .72),
              LeftUpLeg=(-17, 0, 0), RightUpLeg=(-15, 0, 0), LeftLeg=(24, 0, 0), RightLeg=(22, 0, 0)),
        _beat(18, hips=(.22, 0), Spine2=(3, 0, 0), right=(-.25, .06, .61), left=(.26, .06, .61)),
    ), ("shock", "jump", "reaction"), (_marker("takeoff", 4), _marker("land", 12, "LeftFoot")),
       notes="The body ends a short step behind the cast root."),
    "beg_kneel": Gesture((
        _beat(0, right=(-.03, -.17, .41), left=(.03, -.17, .41), Head=(-12, 0, 0), Spine2=(-4, 0, 0)),
        _beat(2, right=(-.03, -.17, .41), left=(.03, -.17, .41), Head=(-12, 0, 0), Spine2=(-4, 0, 0)),
        _beat(6, right=(-.03, -.18, .45), left=(.03, -.18, .45), Head=(-20, 0, 0), Spine2=(-8, 0, 0)),
        _beat(8, right=(-.03, -.18, .45), left=(.03, -.18, .45), Head=(-20, 0, 0), Spine2=(-8, 0, 0)),
    ), ("beg", "kneel", "reaction"), (_marker("plead", 6, "RightHand"),), True,
       "Plays from the last frame of kneel_down; chain kneel_down then beg_kneel. Pair with the begging decal. "
       "A 10-frame plead that rests 2 frames at each end, so each turn eases instead of bouncing off one frame.",
       base="kneel_down"),
    "stand": Gesture((_beat(0),), ("standing", "neutral")),
    "freeze": Gesture((_beat(0, right=(-.23, -.13, .66), left=(.22, -.16, .59),
                             Spine2=(-4, 0, -9), Head=(-7, 0, 9)),), ("guilty", "reaction")),
    "sniff": Gesture((_beat(0, Spine=(13, 0, 0), Spine2=(10, 0, 12), Head=(-14, 0, -18),
                            RightArm=(15, 10, 0), LeftArm=(15, -10, 0)),), ("search", "hold")),
    "peek": Gesture((_beat(0, Spine2=(4, 12, 15), Head=(5, 3, -23),
                            left=(.17, -.26, .64), hips=(.02, 0)),), ("peek", "hide")),
    "lie_floor": Gesture((_beat(0, hips=(.16, -.38), Hips=(-83, 0, 0), Head=(-5, 0, -13),
                                 LeftArm=(20, -30, 0), RightArm=(24, 34, 0),
                                 LeftUpLeg=(7, 0, 0), RightUpLeg=(12, 0, 0)),), ("floor", "reaction")),
    "eat": Gesture((
        _beat(0, right=(-.12, -.17, .57)),
        _beat(5, right=(-.06, -.19, .70), Head=(4, 0, 0)),
        _beat(8, right=(-.045, -.165, .72), Head=(10, 0, 0), Spine2=(4, 0, 0)),
        _beat(12, right=(-.11, -.20, .62), Head=(-3, 0, 0)),
        _beat(16, right=(-.12, -.18, .58)),
    ), ("eat", "burger"), (_marker("hand_at", 8, "RightHand"),),
       notes="Attach food at the right wrist with a grip offset. Switch to the chewing face at hand_at (the bite)."),
    "chew": Gesture((
        _beat(0, right=(-.11, -.21, .68), Head=(5, 0, 8)),
        _beat(4, right=(-.16, -.18, .57), Head=(-4, 0, 4)),
        _beat(8, right=(-.16, -.18, .57), Head=(7, 0, 3)),
        _beat(12, right=(-.16, -.18, .57), Head=(-4, 0, 4)),
    ), ("eat", "chew"), (_marker("hand_at", 0, "RightHand"),), True,
       "The chewing decal supplies the mouth movement."),
}


AUTHOR_TO_CAST = Matrix.Rotation(math.pi, 4, "Z")


@dataclass
class Pose:
    rotations: dict[str, Quaternion]
    hips: Vector

    def copy(self) -> Pose:
        return Pose({name: q.copy() for name, q in self.rotations.items()}, self.hips.copy())


def _quat(matrix):
    return matrix.to_3x3().normalized().to_quaternion()


def _rest(rig, name):
    return _quat(rig.data.bones[name].matrix_local)


def _parent_rest(rig, name):
    parent = rig.data.bones[name].parent
    return _quat(parent.matrix_local) if parent else Quaternion()


def _basis(rig, name, pose_rot, parent_pose_rot):
    local_rest = _parent_rest(rig, name).inverted() @ _rest(rig, name)
    return local_rest.inverted() @ parent_pose_rot.inverted() @ pose_rot


def _pose_rotations(rig, pose):
    """Armature-space rotation of every driven joint for a pose of basis rotations."""
    out = {}
    for name in DRIVEN_BONES:
        parent = rig.data.bones[name].parent
        parent_rot = out.get(parent.name) if parent else None
        if parent_rot is None:
            parent_rot = _parent_rest(rig, name)
        local_rest = _parent_rest(rig, name).inverted() @ _rest(rig, name)
        out[name] = parent_rot @ local_rest @ pose.rotations[name]
    return out


def _bases(rig, pose_rots):
    out = {}
    for name in DRIVEN_BONES:
        parent = rig.data.bones[name].parent
        parent_rot = pose_rots.get(parent.name) if parent else None
        out[name] = _basis(rig, name, pose_rots[name], parent_rot or _parent_rest(rig, name))
    return out


def _forward(head_of):
    left = head_of("LeftArm") - head_of("RightArm")
    left.z = 0
    forward = left.cross(Vector((0, 0, 1)))
    return math.atan2(forward.y, forward.x)


def _import(path):
    before = set(bpy.data.objects)
    if path.suffix == ".fbx":
        bpy.ops.import_scene.fbx(filepath=str(path))
    else:
        bpy.ops.import_scene.gltf(filepath=str(path))
    new = set(bpy.data.objects) - before
    armature, = (obj for obj in new if obj.type == "ARMATURE")
    return armature, new


class Source:
    """A source armature sampled in world space through a canonical-name map."""

    def __init__(self, pack):
        self.pack = pack
        path, self.licence = SOURCES[pack]
        self.names = ({PREFIX + k: v for k, v in UAL_BONES.items()} if pack != "mixamo"
                      else {name: name for name in DRIVEN_BONES})
        self.path = path
        self.objects = set()
        self.armature = None
        if pack != "mixamo":
            self.armature, self.objects = _import(path)
            self.armature.animation_data_create()
            for track in tuple(self.armature.animation_data.nla_tracks):
                self.armature.animation_data.nla_tracks.remove(track)

    def load(self, source):
        if self.pack == "mixamo":
            self.close()
            self.armature, self.objects = _import(self.path / source)
            action = self.armature.animation_data.action
        else:
            action = bpy.data.actions[source]
            _set_action(self.armature, action)
        return action

    def close(self):
        for obj in self.objects:
            bpy.data.objects.remove(obj, do_unlink=True)
        self.objects = set()

    def rest(self, name):
        bone = self.armature.data.bones[self.names[name]]
        world = self.armature.matrix_world @ bone.matrix_local
        return _quat(world), world.translation.copy()

    def sample(self, name):
        evaluated = self.armature.evaluated_get(bpy.context.evaluated_depsgraph_get())
        world = evaluated.matrix_world @ evaluated.pose.bones[self.names[name]].matrix
        return _quat(world), world.translation.copy()


def _set_frame(frame):
    whole = math.floor(frame)
    bpy.context.scene.frame_set(whole, subframe=frame - whole)


def retarget(source, rig, samples, keep_root=False):
    """Copy world-space joint rotations from a source clip onto the cast rig."""
    _set_frame(samples[0])
    yaw = Quaternion((0, 0, 1), _forward(lambda n: rig.data.bones[PREFIX + n].head_local)
                     - _forward(lambda n: source.rest(PREFIX + n)[1]))
    rig_world = _quat(rig.matrix_world)
    offsets = {}
    for name in DRIVEN_BONES:
        source_rest = yaw @ source.rest(name)[0]
        target_rest = rig_world @ _rest(rig, name)
        end = SEGMENT_END.get(name.removeprefix(PREFIX))
        align = Quaternion()
        if end:
            source_dir = yaw @ (source.rest(PREFIX + end)[1] - source.rest(name)[1])
            target_dir = rig.matrix_world.to_3x3() @ (rig.data.bones[PREFIX + end].head_local
                                                      - rig.data.bones[name].head_local)
            align = target_dir.rotation_difference(source_dir)
        offsets[name] = source_rest.inverted() @ align @ target_rest
    hips_rest = source.rest(HIPS)[1]
    scale = rig.data.bones[HIPS].head_local.z / hips_rest.z
    poses, start_xy = [], None
    for frame in samples:
        _set_frame(frame)
        world = {name: yaw @ source.sample(name)[0] @ offsets[name] for name in DRIVEN_BONES}
        pose_rots = {name: rig_world.inverted() @ rot for name, rot in world.items()}
        for name in LOCKED_BONES:
            parent = rig.data.bones[name].parent
            pose_rots[name] = pose_rots[parent.name] @ parent.matrix_local.to_quaternion().inverted() @ _rest(rig, name)
        shift = rig_world.inverted() @ (yaw @ ((source.sample(HIPS)[1] - hips_rest) * scale))
        if start_xy is None:
            start_xy = Vector((0, 0, 0)) if keep_root else Vector((shift.x, shift.y, 0))
        shift -= start_xy
        poses.append(Pose(_bases(rig, pose_rots), _rest(rig, HIPS).inverted() @ shift))
    return poses


def _apply(rig, pose):
    for name, rotation in pose.rotations.items():
        bone = rig.pose.bones[name]
        bone.rotation_mode = "QUATERNION"
        bone.rotation_quaternion = rotation
        bone.location = (0, 0, 0)
    rig.pose.bones[HIPS].location = pose.hips


def _key(rig, action, poses, interpolation):
    bpy.context.preferences.edit.keyframe_new_interpolation_type = interpolation
    _set_action(rig, action)
    previous = {}
    for frame, pose in poses:
        for name, rotation in pose.rotations.items():
            if name in previous and previous[name].dot(rotation) < 0:
                rotation.negate()
            previous[name] = rotation
        _apply(rig, pose)
        for name in DRIVEN_BONES:
            rig.pose.bones[name].keyframe_insert("rotation_quaternion", frame=frame, group=name)
        rig.pose.bones[HIPS].keyframe_insert("location", frame=frame, group=HIPS)


def _new_action(action_id):
    name = f"rbx.{action_id}"
    if name in bpy.data.actions:
        bpy.data.actions.remove(bpy.data.actions[name])
    action = bpy.data.actions.new(name)
    action.slots.new("OBJECT", "rig")
    action["cf_action_id"] = action_id
    action.use_fake_user = True
    return action


def _head(rig, name):
    evaluated = rig.evaluated_get(bpy.context.evaluated_depsgraph_get())
    return evaluated.matrix_world @ evaluated.pose.bones[name].head


def _measure(rig, bone, measure):
    if measure == "reach":
        forward = rig.matrix_world.to_3x3() @ Vector((0, 1, 0))
        return (_head(rig, bone) - _head(rig, PREFIX + "Spine2")).dot(forward)
    evaluated = rig.evaluated_get(bpy.context.evaluated_depsgraph_get())
    head = evaluated.pose.bones[bone].matrix.to_3x3() @ Vector((0, 0, 1))
    hips = evaluated.pose.bones[HIPS].matrix.to_3x3() @ Vector((0, 0, 1))
    head.z = hips.z = 0
    return head.angle(hips, 0)


def _events(rig, end, take):
    markers = list(take.markers)
    if take.event and take.event[2] == "end":
        markers.append(_marker(take.event[0], end, take.event[1]))
    elif take.event:
        name, bone, measure = take.event
        scores = []
        for frame in range(end + 1):
            bpy.context.scene.frame_set(frame)
            scores.append(_measure(rig, PREFIX + bone, measure))
        markers.append(_marker(name, max(range(end + 1), key=scores.__getitem__), bone))
    if "locomotion" in take.tags:
        for side in ("Left", "Right"):
            heights = []
            for frame in range(end):
                bpy.context.scene.frame_set(frame)
                heights.append(_head(rig, f"{PREFIX}{side}Foot").z)
            markers.append(_marker(f"{side.lower()}_contact", min(range(end), key=heights.__getitem__),
                                   f"{side}Foot"))
    return tuple(markers)


JUMP_CLEARANCE_M = 0.32
JUMP_LIFT = {
    "Jump_Start": (0.075, 0.45, 0.0, JUMP_CLEARANCE_M),
    "Jump_Loop": (0.0, 1.0, JUMP_CLEARANCE_M, JUMP_CLEARANCE_M),
    "Jump_Land": (0.0, 0.16, JUMP_CLEARANCE_M, 0.0),
}


def _lift_jump(rig, poses, profile):
    """Supply the game controller's vertical motion at the hips of a stationary cast root.

    The profile gives start and end fractions and the clearance at each end.
    Measure the rendered boot soles because the target body has different proportions.
    """
    legs = [obj for obj in rig.children if obj.name.endswith("_leg")]
    if len(legs) != 2:
        raise ValueError(f"{rig.name}: jump retarget needs both cast leg meshes")
    if rig.animation_data:
        rig.animation_data.action = None
    deps = bpy.context.evaluated_depsgraph_get()
    vertical = _rest(rig, HIPS).inverted() @ (rig.matrix_world.to_3x3().inverted() @ Vector((0, 0, 1)))
    start, end, initial, final = profile
    for frame, pose in enumerate(poses):
        phase = frame / (len(poses) - 1)
        t = min(1.0, max(0.0, (phase - start) / (end - start)))
        target = initial + (final - initial) * t * t * (3 - 2 * t)
        _apply(rig, pose)
        bpy.context.view_layer.update()
        posed = [leg.evaluated_get(deps) for leg in legs]
        sole = min((leg.matrix_world @ v.co).z for leg in posed for v in leg.data.vertices)
        pose.hips += vertical * max(0.0, target - sole)


def _sample_take(source, rig, name, trim, frames, keep_root):
    action = source.load(name)
    first, last = trim or (round(action.frame_range[0]), round(action.frame_range[1]))
    frames = frames or last - first
    samples = [first + (last - first) * i / frames for i in range(frames + 1)]
    poses = retarget(source, rig, samples, keep_root)
    if source.pack == "ual1" and name in JUMP_LIFT:
        _lift_jump(rig, poses, JUMP_LIFT[name])
    return poses


def _ground_fall(rig, poses):
    """Raise the hips where the falling body intersects the floor, including between keys.

    Use driven joint centres and the skinned surface. The imported skeleton's
    auxiliary end bones can extend far outside the body. Sample the baked
    rotations before writing any corrections so earlier keys cannot affect later ones.
    """
    deps = bpy.context.evaluated_depsgraph_get()
    meshes = [obj for obj in rig.children_recursive if obj.type == "MESH"]
    hips = rig.pose.bones[HIPS]
    vertical = _rest(rig, HIPS).inverted() @ (rig.matrix_world.to_3x3().inverted() @ Vector((0, 0, 1)))
    keys = []
    subdivisions = 8
    interpolation_margin_m = 0.003
    for tick in range((len(poses) - 1) * subdivisions + 1):
        frame = tick / subdivisions
        _set_frame(frame)
        body = rig.evaluated_get(deps)
        joints = min((body.matrix_world @ body.pose.bones[n].head).z for n in DRIVEN_BONES)
        posed = [mesh.evaluated_get(deps) for mesh in meshes]
        surface = min((mesh.matrix_world @ v.co).z for mesh in posed for v in mesh.data.vertices)
        height = min(joints, surface)
        location = hips.location + vertical * max(0.0, interpolation_margin_m - height)
        keys.append((frame, location))
        if tick % subdivisions == 0:
            poses[tick // subdivisions].hips = location
    for frame, location in keys:
        hips.location = location
        hips.keyframe_insert("location", frame=frame, group=HIPS)


def build_take(action_id, take, source, rig):
    """Bake a retargeted clip, blending across phase boundaries over two frames."""
    poses = _sample_take(source, rig, take.source, take.trim, take.frames, take.keep_root)
    for name, duration in take.continuation:
        following = _sample_take(source, rig, name, None, duration, take.keep_root)
        before, after = poses[-1], following[0]
        poses.append(Pose({n: q.slerp(after.rotations[n], .5) for n, q in before.rotations.items()},
                          before.hips.lerp(after.hips, .5)))
        poses.extend(following)
    frames = len(poses) - 1
    if take.loop:
        poses[-1] = poses[0].copy()
    result = _new_action(action_id)
    _key(rig, result, list(enumerate(poses)), "LINEAR")
    if take.floor_contact:
        _ground_fall(rig, poses)
    return result, (0, frames), _events(rig, frames, take), poses


def _turn(degrees):
    pitch, roll, yaw = (math.radians(x) for x in degrees)
    world = AUTHOR_TO_CAST @ Euler((pitch, roll, yaw), "XYZ").to_matrix().to_4x4() @ AUTHOR_TO_CAST.inverted()
    return _quat(world)


def _target(offset):
    return AUTHOR_TO_CAST @ (Vector(offset) * BODY_HEIGHT)


class ArmSolver:
    """Two-joint IK onto a wrist target, with the pole angle calibrated per arm once."""

    def __init__(self, rig, side):
        self.rig = rig
        self.side = side
        self.arm, self.fore = f"{PREFIX}{side}Arm", f"{PREFIX}{side}ForeArm"
        self.goal = bpy.data.objects.new(f"ik.{side}.goal", None)
        self.pole = bpy.data.objects.new(f"ik.{side}.pole", None)
        for obj in (self.goal, self.pole):
            bpy.context.scene.collection.objects.link(obj)
        shoulder = rig.data.bones[self.arm].head_local
        out = -1 if side == "Left" else 1
        self.pole.location = shoulder + Vector((out * .35, -.6, -.35))
        self.constraint = rig.pose.bones[self.fore].constraints.new("IK")
        self.constraint.target = self.goal
        self.constraint.pole_target = self.pole
        self.constraint.chain_count = 2
        self.constraint.mute = True
        self.constraint.pole_angle = self._calibrate()

    def _calibrate(self):
        reach = self.rig.data.bones[self.arm].head_local + Vector((0, .22, .05))
        distances = {}
        for degrees in range(-180, 180, 15):
            self.constraint.pole_angle = math.radians(degrees)
            distances[degrees] = (self.solve(reach)[2] - self.pole.location).length
        return math.radians(min(distances, key=distances.get))

    def solve(self, target):
        self.goal.location = target
        self.constraint.mute = False
        bpy.context.view_layer.update()
        evaluated = self.rig.evaluated_get(bpy.context.evaluated_depsgraph_get())
        arm, fore = (evaluated.pose.bones[name] for name in (self.arm, self.fore))
        result = _quat(arm.matrix), _quat(fore.matrix), evaluated.matrix_world @ fore.head
        self.constraint.mute = True
        return result

    def close(self):
        self.rig.pose.bones[self.fore].constraints.remove(self.constraint)
        for obj in (self.goal, self.pole):
            bpy.data.objects.remove(obj, do_unlink=True)


def gesture_pose(rig, base, beat, solvers):
    pose = base.copy()
    for short, degrees in beat.turns.items():
        name = PREFIX + short
        rest = _rest(rig, name)
        pose.rotations[name] = rest.inverted() @ _turn(degrees) @ rest @ pose.rotations[name]
    back, up = beat.hips
    pose.hips = pose.hips + _rest(rig, HIPS).inverted() @ _target((0, back, up))
    for side, offset in (("Right", beat.right), ("Left", beat.left)):
        if offset is None:
            continue
        _apply(rig, pose)
        arm_rot, fore_rot, _ = solvers[side].solve(_target(offset))
        parent_rot = _pose_rotations(rig, pose)[f"{PREFIX}{side}Shoulder"]
        pose.rotations[f"{PREFIX}{side}Arm"] = _basis(rig, f"{PREFIX}{side}Arm", arm_rot, parent_rot)
        pose.rotations[f"{PREFIX}{side}ForeArm"] = _basis(rig, f"{PREFIX}{side}ForeArm", fore_rot, arm_rot)
    return pose


def build_gesture(action_id, gesture, rig, base, solvers):
    rig.animation_data_create().action = None
    keyed = [(beat.frame, gesture_pose(rig, base, beat, solvers)) for beat in gesture.beats]
    if gesture.loop:
        step = gesture.beats[1].frame - gesture.beats[0].frame
        keyed.append((keyed[-1][0] + step, keyed[0][1].copy()))
    action = _new_action(action_id)
    _key(rig, action, keyed, "BEZIER")
    return action, (0, keyed[-1][0])


def _append_cast(role):
    with bpy.data.libraries.load(str(CAST_BLEND), link=False) as (source, destination):
        destination.collections = [role]
    collection, = destination.collections
    bpy.context.scene.collection.children.link(collection)
    rig, = (obj for obj in collection.objects if obj.type == "ARMATURE")
    rig.animation_data_clear()
    rename_mixamo_joints(rig)
    for bone in rig.pose.bones:
        bone.matrix_basis = Matrix.Identity(4)
        bone.rotation_mode = "QUATERNION"
    return collection, rig


def _preview_face(collection):
    face = series_root() / "faces" / "neutral.png"
    if not face.is_file():
        return
    image = bpy.data.images.load(str(face), check_existing=True)
    for obj in collection.objects:
        for slot in obj.material_slots:
            for node in slot.material.node_tree.nodes if slot.material and slot.material.node_tree else ():
                if node.type == "TEX_IMAGE" and (node.name == "FaceDecal"
                                                 or node.image and "blank" in node.image.name.lower()):
                    node.image = image


def _preview_scene():
    scene = bpy.context.scene
    for engine in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
        try:
            scene.render.engine = engine
            break
        except TypeError:
            continue
    scene.eevee.taa_render_samples = 8
    scene.render.resolution_x, scene.render.resolution_y = 300, 420
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "Standard"
    world = bpy.data.worlds.new("preview")
    scene.world = world
    background = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
    background.inputs[0].default_value = (.45, .62, .85, 1)
    background.inputs[1].default_value = .9
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    sun.data.energy = 3.5
    sun.rotation_euler = (math.radians(50), 0, math.radians(150))
    scene.collection.objects.link(sun)
    mesh = bpy.data.meshes.new("floor")
    size = 3
    mesh.from_pydata([(-size, -size, 0), (size, -size, 0), (size, size, 0), (-size, size, 0)], [], [(0, 1, 2, 3)])
    material = bpy.data.materials.new("floor")
    shader = next(n for n in material.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    shader.inputs["Base Color"].default_value = (.36, .4, .34, 1)
    mesh.materials.append(material)
    floor = bpy.data.objects.new("floor", mesh)
    scene.collection.objects.link(floor)
    camera = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
    camera.data.lens = 50
    camera.data.sensor_fit = "VERTICAL"
    camera.data.sensor_height = 24
    camera.location = (2.9, 4.6, 1.35)
    direction = Vector((0, -.15, .8)) - camera.location
    camera.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(camera)
    scene.camera = camera


def _tile_frames(start, end, loop, count=6):
    if start == end:
        return [start]
    if loop:
        return [start + round((end - start) * i / count) for i in range(count)]
    return [start + round((end - start) * i / (count - 1)) for i in range(count)]


def _seat(rig, entry):
    seat = bpy.data.objects.get("seat")
    if seat is None:
        mesh = bpy.data.meshes.new("seat")
        mesh.from_pydata([(x, y, z) for x in (-.35, .35) for y in (-.25, .25) for z in (-1, 0)], [],
                         [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)])
        mesh.materials.append(bpy.data.materials["floor"])
        seat = bpy.data.objects.new("seat", mesh)
        bpy.context.scene.collection.objects.link(seat)
    marker = next((m for m in entry["markers"] if m["name"] == "seat"), None)
    seat.hide_render = marker is None
    if marker:
        bpy.context.scene.frame_set(marker["frame"])
        hips = _head(rig, HIPS)
        seat.location = (hips.x, hips.y - .08, hips.z - .12)


def render_preview(rig, action, frames, path, workdir, entry):
    _set_action(rig, action)
    _seat(rig, entry)
    scene = bpy.context.scene
    tiles = []
    for i, frame in enumerate(frames):
        scene.frame_set(frame)
        scene.render.filepath = str(workdir / f"{action.name}_{i:02d}.png")
        bpy.ops.render.render(write_still=True)
        tiles.append(scene.render.filepath)
    path.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
    pattern = str(workdir / f"{action.name}_%02d.png")
    subprocess.run([ffmpeg, "-v", "error", "-y", "-i", pattern,
                    "-vf", f"tile={len(tiles)}x1:padding=4:color=white", "-frames:v", "1", str(path)], check=True)


def _overview(paths, out):
    ffmpeg = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
    with tempfile.TemporaryDirectory() as tmp:
        for i, path in enumerate(paths):
            subprocess.run([ffmpeg, "-v", "error", "-y", "-i", str(path), "-vf",
                            "crop=300:420:'if(gt(iw,300),912,0)':0,scale=150:210", str(Path(tmp) / f"{i:03d}.png")], check=True)
        columns = 8
        rows = math.ceil(len(paths) / columns)
        subprocess.run([ffmpeg, "-v", "error", "-y", "-i", str(Path(tmp) / "%03d.png"), "-vf",
                        f"tile={columns}x{rows}:padding=2:color=white", "-frames:v", "1", str(out)], check=True)


def _entry(action_id, kind, action, source_file, source_action, licence, frame_range, loop,
           markers, tags, notes, settle=True):
    return {
        "id": action_id, "kind": kind, "action": action.name, "source_file": source_file,
        "source_action": source_action, "licence": licence, "frame_range": list(frame_range),
        "loop": loop,
        "markers": [{"name": m.name, "frame": m.frame, "bone": m.bone, "hand": m.hand} for m in markers],
        "tags": list(tags), "preview": f"previews/{action_id}.png", "notes": notes,
        **({} if settle or loop or kind == "pose" else {"settle": False}),
    }


def root_offset(rig, action, end):
    """The hips' floor position on the last frame, in the root's frame (+Y forward)."""
    _set_action(rig, action)
    bpy.context.scene.frame_set(end)
    hips = rig.matrix_world.inverted() @ _head(rig, HIPS)
    return [round(hips.x, 3), round(hips.y, 3)]


def travel_speed(rig, action, end):
    """Root speed in m/s that keeps the planted foot of an in-place cycle still.

    Each foot's stance is its longest run of backward slides around the loop; the speed
    is that run's distance over its time, averaged over the two feet.
    """
    _set_action(rig, action)
    forward = (rig.matrix_world.to_3x3() @ Vector((0, 1, 0))).normalized()
    track = {side: [] for side in ("Left", "Right")}
    for frame in range(end):
        bpy.context.scene.frame_set(frame)
        for side, positions in track.items():
            positions.append(_head(rig, f"{PREFIX}{side}Foot").dot(forward))
    speeds = []
    for positions in track.values():
        slides = [positions[i] - positions[(i + 1) % end] for i in range(end)]
        start = next(i for i in range(end) if slides[i - 1] <= 0 < slides[i])
        best, run = [], []
        for i in range(start, start + end):
            run = run + [slides[i % end]] if slides[i % end] > 0 else []
            best = run if len(run) > len(best) else best
        speeds.append(sum(best) / len(best) * ACTION_FPS)
    return round(sum(speeds) / len(speeds), 3)


def build(out_dir, only=None, previews=True):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps = ACTION_FPS
    scene.render.fps_base = 1
    _, rig = _append_cast("big_bro")
    entries, actions = [], []
    sources = {}
    bases = {}
    gestures = {i: g for i, g in GESTURES.items() if not only or i in only}
    needed = {g.base for g in gestures.values()}
    if gestures:
        needed.add("idle")
    for action_id, take in TAKES.items():
        variants = [(name, tags) for name, tags in ((action_id, take.tags), *take.aliases)
                    if not only or name in only]
        if not variants and action_id not in needed:
            continue
        source = sources.get(take.pack) or sources.setdefault(take.pack, Source(take.pack))
        action, frame_range, markers, poses = build_take(action_id, take, source, rig)
        bases[action_id] = poses[0] if take.loop else poses[-1]
        if not variants:
            bpy.data.actions.remove(action)
            continue
        source_file = (source.path / take.source if take.pack == "mixamo" else source.path)
        for name, tags in variants:
            actions.append(action)
            entries.append(_entry(name, "clip", action, str(source_file.relative_to(DOWNLOADS.parent.parent)),
                                  " + ".join([take.source, *(clip for clip, _ in take.continuation)]),
                                  source.licence, frame_range, take.loop, markers, tags, take.notes,
                                  take.settle))
    for source in sources.values():
        source.close()
    rig.animation_data.action = None
    solvers = {}
    if gestures:
        _apply(rig, bases["idle"])
        solvers = {side: ArmSolver(rig, side) for side in ("Right", "Left")}
    for action_id, gesture in gestures.items():
        action, frame_range = build_gesture(action_id, gesture, rig, bases[gesture.base], solvers)
        kind = "pose" if frame_range[1] == 0 else "clip"
        actions.append(action)
        entries.append(_entry(action_id, kind, action, ORIGINAL, None, ORIGINAL_LICENCE, frame_range,
                              gesture.loop, gesture.markers, gesture.tags, gesture.notes, gesture.settle))
    for solver in solvers.values():
        solver.close()
    from cf.rbx.blender import gestures as self_made
    from cf.rbx.blender.loop_check import seam_report, summary_line

    for entry, action in zip(entries, actions):
        if entry["loop"] and "locomotion" in entry["tags"]:
            entry["travel_mps"] = travel_speed(rig, action, entry["frame_range"][1])
        if entry["id"] in self_made.TRAVEL_MPS:
            entry["travel_mps"] = self_made.TRAVEL_MPS[entry["id"]]
        offset = root_offset(rig, action, entry["frame_range"][1])
        if math.hypot(*offset) > ROOT_OFFSET_MIN_M:
            entry["root_offset"] = offset
        if entry["loop"]:
            _set_action(rig, action)
            seam = seam_report(rig, entry["id"], entry["frame_range"])
            if seam["pops"] or seam["hitches"]:
                print("WARN " + summary_line(seam))
    rig.animation_data.action = None

    out_dir.mkdir(parents=True, exist_ok=True)
    blend = out_dir / "actions.blend"
    bpy.data.libraries.write(str(blend), set(actions), fake_user=True)
    library = out_dir / "library.json"
    library.write_text(json.dumps({
        "schema": SCHEMA, "skeleton": SKELETON, "fps": ACTION_FPS,
        "rig": "channels/roblox-family/cast/cast.blend (plain Mixamo joints, 1.8 m, facing +Y)",
        "built": datetime.date.today().isoformat(), "builder": ORIGINAL,
        "entries": entries,
    }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if previews:
        _preview_scene()
        casts = {"big_bro": (bpy.data.collections["big_bro"], rig)}
        _preview_face(casts["big_bro"][0])
        with tempfile.TemporaryDirectory() as tmp:
            for entry, action in zip(entries, actions):
                role = "mom" if "mom" in entry["tags"] else "big_bro"
                if role not in casts:
                    casts[role] = _append_cast(role)
                    _preview_face(casts[role][0])
                for name, (collection, _) in casts.items():
                    for obj in collection.objects:
                        obj.hide_render = name != role
                start, end = entry["frame_range"]
                render_preview(casts[role][1], action, _tile_frames(start, end, entry["loop"]),
                               out_dir / entry["preview"], Path(tmp), entry)
        _overview([out_dir / entry["preview"] for entry in entries], out_dir / "previews" / "_all.png")
    return library


def main(argv):
    parser = argparse.ArgumentParser(description="Build the Bacon Hair action library.")
    parser.add_argument("--out", type=Path, default=library_dir())
    parser.add_argument("--only", default="", help="comma-separated action ids; a partial library for --out")
    parser.add_argument("--no-previews", action="store_true")
    args = parser.parse_args(argv)
    only = {i for i in args.only.split(",") if i}
    from cf.rbx.blender import gestures as self_made

    GESTURES.update(self_made.GESTURES)
    aliases = {name for take in TAKES.values() for name, _ in take.aliases}
    unknown = only - set(TAKES) - aliases - set(GESTURES)
    if unknown:
        parser.error(f"unknown action ids: {sorted(unknown)}")
    print(build(args.out.expanduser(), only or None, not args.no_previews))


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
