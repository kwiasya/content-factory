"""Self-made gestures for lbf-long-01, keyed in code on the Bacon Hair rig.

Each entry is an actions.Gesture: Beats of joint turns and wrist targets over the idle stance,
in the Beat authoring frame. The helpers below take metres in the cast frame instead (x to the
character's right, y forward, z up) and convert.

Build a partial library with 3-frame previews in a fresh Blender process:
    Blender -b --factory-startup --python-exit-code 1 --python src/cf/rbx/blender/gestures.py -- --out DIR
"""

from __future__ import annotations

import argparse
import json
import math
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import bpy
from mathutils import Vector

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from cf.rbx.actions import ACTION_FPS, GRAB, RELEASE
from cf.rbx.blender import actions
from cf.rbx.blender.actions import BODY_HEIGHT, Beat, Gesture, _marker


def _at(right, forward, up):
    return (-right / BODY_HEIGHT, -forward / BODY_HEIGHT, up / BODY_HEIGHT)


def _hips(forward=0.0, up=0.0):
    return (-forward / BODY_HEIGHT, up / BODY_HEIGHT)


def _beat(frame, *, right=None, left=None, hips=(0.0, 0.0), **turns):
    return Beat(frame, turns, right and _at(*right), left and _at(*left), _hips(*hips))


LEG_M = 0.485
IDLE_TILT = {"Right": 13.4, "Left": -13.6}
IDLE_KNEE = 7.6
STRIDE_DEG = 15
WALK_FRAMES = 32
WALK_KEYS = 8
WALK_LIFT = 0.014


def _leg(side, thigh, knee=IDLE_KNEE, foot=0.0):
    """Turns that put a leg at an absolute thigh pitch and knee bend, from the idle stance."""
    up, bend = thigh - IDLE_TILT[side], knee - IDLE_KNEE
    return {side + "UpLeg": (up, 0, 0), side + "Leg": (bend, 0, 0), side + "Foot": (foot - up - bend, 0, 0)}


def _walk_backward():
    beats = []
    lift = WALK_LIFT + LEG_M * (1 - math.cos(math.radians(max(abs(t) for t in IDLE_TILT.values()))))
    for key in range(WALK_KEYS):
        phase = key / WALK_KEYS
        turns, drop = {"Spine": (-4, 0, 0)}, 0.0
        for side, shift, arm in (("Right", 0.0, "Left"), ("Left", 0.5, "Right")):
            p = (phase + shift) % 1
            if p < 0.5:
                theta, knee = STRIDE_DEG * (1 - 4 * p), IDLE_KNEE
                drop = lift - LEG_M * (1 - math.cos(math.radians(theta)))
            else:
                theta = STRIDE_DEG * (4 * (p - 0.5) - 1)
                knee = IDLE_KNEE + 50 * math.sin(math.pi * (p - 0.5) / 0.5)
            turns.update(_leg(side, theta, knee, foot=0.4 * (IDLE_KNEE - knee)))
            turns[arm + "Arm"] = (theta * 1.2, 0, 0)
        beats.append(_beat(key * WALK_FRAMES // WALK_KEYS, hips=(0.0, drop), **turns))
    return tuple(beats)


TRAVEL_MPS = {"walk_backward": round(2 * LEG_M * math.sin(math.radians(STRIDE_DEG)) * ACTION_FPS
                                     / (WALK_FRAMES / 2), 3)}

SIT = dict(hips=(-0.02, -0.38),
           RightUpLeg=(-115, -70, -38), LeftUpLeg=(-115, 70, 38),
           RightLeg=(125, 0, 0), LeftLeg=(125, 0, 0), RightFoot=(60, 0, 60), LeftFoot=(60, 0, -60))
SIT_HANDS = dict(right=(0.17, 0.36, 0.46), left=(-0.17, 0.36, 0.46))


def _seated(frame, lean=0.0):
    shift = -0.12 * lean
    right, left = SIT_HANDS["right"], SIT_HANDS["left"]
    return _beat(frame, right=(right[0] + shift, right[1], right[2]), left=(left[0] + shift, left[1], left[2]),
                 **{**SIT, "Spine": (6, 20 * lean, 0), "Spine2": (0, 8 * lean, 0), "Head": (-4, -8 * lean, 0)})


def _floor(frame, lean, look, lift):
    shift = -0.12 * lean
    right, left = SIT_HANDS["right"], SIT_HANDS["left"]
    return _beat(frame, right=(right[0] + shift, right[1], right[2] + lift),
                 left=(left[0] + shift, left[1], left[2] + lift),
                 **{**SIT, "Spine": (6, 20 * lean, 0), "Spine2": (0, 8 * lean, 0), "Head": (-4, -8 * lean, 14 * look)})


def _lean(sign):
    return Gesture((_seated(0), _seated(5, sign), _seated(18, sign), _seated(26)),
                   ("sit", "floor", "lean"), (_marker("lean", 5),),
                   notes="Plays from the last frame of floor_sit with the same root: the legs, hips and "
                         "controller grip match it, so cut or chain floor_sit then the lean. Full lean from "
                         "lean to frame 18, upright again by 26.")


HOLD_RIGHT = (0.26, 0.34, 0.95)
POCKET = (0.3, -0.33, 0.74)
REACH_BACK = dict(RightShoulder=(0, 0, -20), Spine=(6, 0, 0))
BEHIND = (0.46, -0.14, 0.8)
STOP_LEFT = dict(left=(-0.36, 0.44, 1.16))
SHRUG = dict(right=(0.54, 0.2, 0.95), left=(-0.54, 0.2, 0.95), Head=(0, 14, 0),
             RightShoulder=(0, 14, 0), LeftShoulder=(0, -14, 0))
BOW = dict(hips=(-0.05, 0), Spine=(28, 0, 0), Spine1=(16, 0, 0), Head=(-30, 0, 0))
FLEX = dict(RightArm=(0, 62, 0), LeftArm=(0, -62, 0), RightForeArm=(0, 105, 0), LeftForeArm=(0, -105, 0),
            Spine2=(-8, 0, 0), Head=(-6, 0, 0))

SUPERMAN = dict(RightArm=(-140, -35, 0), LeftArm=(-140, 35, 0))
SPLAT = dict(Hips=(90, 0, 0), Head=(-28, 0, 0), RightArm=(0, 80, 0), LeftArm=(30, -80, 30))


CLASP = dict(right=(0.17, 0.38, 0.98), left=(-0.17, 0.38, 0.98))
ON_HIPS = dict(right=(0.42, 0.04, 0.86), left=(-0.42, 0.04, 0.86))
FISTS_UP = dict(right=(0.44, 0.26, 1.4), left=(-0.44, 0.26, 1.4))
BOUNCE_DOWN = {**_leg("Right", -25, 50), **_leg("Left", -25, 50)}
BOUNCE_HALF = {**_leg("Right", (-25 + IDLE_TILT["Right"]) / 2, (50 + IDLE_KNEE) / 2),
               **_leg("Left", (-25 + IDLE_TILT["Left"]) / 2, (50 + IDLE_KNEE) / 2)}


def _fidget(frame, sway, glance):
    return _beat(frame, Spine=(1, 3 * sway, 0), Spine2=(0, 3 * sway, 0), Head=(3, -3 * sway, 14 * glance), **CLASP)


def _tap(frame, up, look):
    leg = _leg("Right", -26, 52, foot=6) if up else {}
    return _beat(frame, Head=(4, 5, 9 * look), Spine2=(0, 0, 4 * look), **ON_HIPS, **leg)


def _swing(frame, right, look, lean):
    return _beat(frame, RightLeg=(8 + 8 * right, 0, 0), LeftLeg=(8 - 8 * right, 0, 0),
                 right=(0.38, -0.05, 0.5), left=(-0.38, -0.05, 0.5), Head=(3, 0, 14 * look), Spine2=(0, 3 * lean, 0))


def _turning(frame, yaw, step=None, look=0.0):
    legs = {**_leg(step, -24, 46, foot=8)} if step else {}
    return _beat(frame, Hips=(0, 0, yaw), Head=(0, 0, look), **legs)


SOB_FISTS = dict(right=(0.3, 0.05, 0.95), left=(-0.3, 0.05, 0.935))


def _sob(frame, heave):
    return _beat(frame, **SOB_FISTS, Head=(4 + 9 * heave, 0, 3 - 7 * heave), Spine2=(3 + 7 * heave, 0, 0),
                 RightShoulder=(0, 11 * heave, 0), LeftShoulder=(0, -11 * heave, 0))


def _typing(frame, right_up, look):
    lift = 0.045
    return _beat(frame, right=(0.14, 0.32, 0.7 + lift * right_up), left=(-0.14, 0.32, 0.7 + lift * (1 - right_up)),
                 Spine=(8, 0, 0), Head=(2, 0, 6 * look),
                 RightHand=(-20 * right_up, 0, 0), LeftHand=(-20 * (1 - right_up), 0, 0))


def _plant(frame, up, knee):
    return _beat(frame, hips=(1.25, up), **SPLAT, **_leg("Right", 0, knee, foot=-40), **_leg("Left", 0, knee, foot=-40))


GESTURES = {
    "palm_stop": Gesture((
        _beat(0),
        _beat(5, right=(0.36, 0.25, 1.05)),
        _beat(9, right=(0.38, 0.44, 1.25), Spine2=(-3, 0, 6), RightHand=(-60, 0, 0)),
        _beat(14, right=(0.38, 0.43, 1.24), Spine2=(-3, 0, 6), RightHand=(-60, 0, 0)),
    ), ("stop", "authority", "dad"), (_marker("hand_at", 9, "RightHand"),),
        notes="One raised palm straight out in front, held from hand_at on.", settle=False),
    "traffic_cop": Gesture((
        _beat(0, right=(0.15, 0.42, 1.1), Head=(0, 0, 10), **STOP_LEFT),
        _beat(7, right=(0.42, 0.33, 1.15), Head=(0, 0, 4), **STOP_LEFT),
        _beat(14, right=(0.56, 0.02, 1.05), Head=(0, 0, -6), **STOP_LEFT),
        _beat(21, right=(0.4, 0.32, 1.1), Head=(0, 0, 4), **STOP_LEFT),
    ), ("stop", "wave", "authority", "dad"), (_marker("wave", 14, "RightHand"),), True,
        "The left palm holds the stop out front-left; the right hand waves past on the right, "
        "one sweep per loop (28 f)."),
    "hand_it_over": Gesture((
        _beat(0),
        _beat(6, right=(0.34, 0.28, 0.9), Head=(0, 0, 14)),
        _beat(12, right=(0.36, 0.43, 0.98), Head=(-4, 0, 24)),
        _beat(20, right=(0.36, 0.43, 0.98), Head=(-4, 0, 24)),
    ), ("handoff", "authority", "dad"), (_marker(GRAB, 12, "RightHand"),),
        notes="The open hand is out front-right and still from grab_f while the head looks away to the left; "
              "switch the prop into the hand when the giver lets go (at or after grab_f).", settle=False),
    "pocket_in": Gesture((
        _beat(0, right=HOLD_RIGHT),
        _beat(6, right=BEHIND, **REACH_BACK),
        _beat(11, right=POCKET, **REACH_BACK),
        _beat(15, right=(0.3, -0.34, 0.7), **REACH_BACK),
        _beat(19, right=BEHIND, **REACH_BACK),
        _beat(24, right=(0.42, 0.0, 0.74)),
    ), ("pocket", "hide", "dad"), (_marker(RELEASE, 11, "RightHand"), _marker("squeeze", 15, "RightHand")),
        notes="The right hand carries a prop from the front into the back pocket: switch it to worn_by with "
              "spot back_pocket (on mixamorig:Hips) on release_f; squeeze is the press."),
    "pocket_out": Gesture((
        _beat(0),
        _beat(6, right=BEHIND, **REACH_BACK),
        _beat(11, right=POCKET, **REACH_BACK),
        _beat(17, right=BEHIND, **REACH_BACK),
        _beat(24, right=HOLD_RIGHT),
    ), ("pocket", "dad"), (_marker(GRAB, 11, "RightHand"),),
        notes="The right hand takes a prop out of the back pocket (worn_by spot back_pocket) on grab_f and "
              "ends holding it in front.", settle=False),
    "pocket_out_seated": Gesture((
        _beat(0),
        _beat(3, right=(0.48, 0.08, 0.62), Spine=(0, 5, 0), Head=(2, 0, -6)),
        _beat(6, right=(0.5, -0.22, 0.56), Spine=(0, 12, 0), Head=(4, 0, -10)),
        _beat(10, right=(0.3, -0.36, 0.48), Spine=(0, 14, 0), Head=(6, 0, -16)),
        _beat(13, right=(0.48, -0.36, 0.52), Spine=(0, 12, 0), Head=(4, 0, -12)),
        _beat(16, right=(0.54, -0.12, 0.62), Spine=(0, 10, 0), Head=(2, 0, -8)),
        _beat(22, right=(0.24, 0.2, 0.82), Head=(8, 0, 0)),
        _beat(26, right=(0.24, 0.2, 0.82), Head=(8, 0, 0)),
    ), ("pocket", "sit", "sofa", "dad"), (_marker("seat", 0, "Hips"), _marker(GRAB, 10, "RightHand")),
        notes="Seated on the sit_idle base (same root as sit_sofa and sit_idle): Dad leans left, the right hand "
              "takes a prop from under the right buttock or the back pocket (worn_by spot back_pocket) on grab_f "
              "and holds it in front of the chest from 22.", base="sit_idle"),
    "periscope": Gesture((
        _beat(0, right=HOLD_RIGHT),
        _beat(7, right=(0.45, 0.2, 1.2), Spine2=(0, -4, 0)),
        _beat(13, right=(0.56, 0.12, 1.48), Spine2=(0, -8, 0), Head=(-8, -4, -10)),
        _beat(20, right=(0.56, 0.12, 1.49), Spine2=(0, -8, 0), Head=(-8, -4, -10)),
    ), ("phone", "peek", "lil"), (_marker("hand_at", 13, "RightHand"),),
        notes="Hold the phone in the right hand (held_by); it is up and out to the right from hand_at.",
        settle=False),
    "flex": Gesture((
        _beat(0),
        _beat(5, RightArm=(0, 40, 0), LeftArm=(0, -40, 0), RightForeArm=(0, 50, 0), LeftForeArm=(0, -50, 0)),
        _beat(9, **FLEX), _beat(14, **FLEX),
    ), ("flex", "pose", "big"), (_marker("pose", 9),),
        notes="Double-biceps flex, held from pose on. Freeze it by holding the clip's end.", settle=False),
    "lunge": Gesture((
        _beat(0),
        _beat(6, hips=(0.14, 0.02), Spine=(10, 0, 0), right=(0.32, 0.45, 1.0),
              **_leg("Right", -35, 30), **_leg("Left", 25, 8)),
        _beat(12, hips=(0.3, -0.16), Spine=(18, 0, 0), Head=(-26, 0, 0),
              right=(0.36, 0.82, 0.95), left=(-0.5, -0.1, 0.95),
              **_leg("Right", -65, 65), **_leg("Left", 50, 5)),
    ), ("lunge", "reach", "big"), (_marker("hand_at", 12, "RightHand"),),
        notes="A deep lunge with the right arm out; freeze it by holding the clip's end."),
    "paint_strokes": Gesture(tuple(
        _beat(frame, right=brush, left=(-0.38, 0.22, 0.92), Head=(4, 0, -10))
        for frame, brush in ((0, (0.4, 0.4, 1.16)), (7, (0.46, 0.42, 0.94)), (13, (0.52, 0.32, 0.98)),
                             (19, (0.42, 0.44, 1.1)))
    ), ("paint", "mom"), (_marker("stroke", 7, "RightHand"),), True,
        "The brush is held_by the right hand, the palette by the left; the easel stands front-right of her. "
        "One loop is two strokes (26 f)."),
    "dj_scratch": Gesture((
        _beat(0, right=(0.26, 0.44, 0.92), left=(-0.36, 0.03, 1.46), Spine=(10, 0, 0), Head=(-4, 3, 0)),
        _beat(6, right=(0.28, 0.31, 0.92), left=(-0.36, 0.03, 1.46), Spine=(10, 0, 0), Head=(-10, 3, 0)),
        _beat(12, right=(0.26, 0.44, 0.92), left=(-0.36, 0.03, 1.46), Spine=(10, 0, 0), Head=(-4, 3, 0)),
        _beat(17, right=(0.28, 0.31, 0.92), left=(-0.36, 0.03, 1.46), Spine=(10, 0, 0), Head=(-10, 3, 0)),
    ), ("dj", "scratch", "dad"), (_marker(GRAB, 0, "RightHand"),), True,
        "The right hand stays on the record from grab_f, scratching forward and back twice a loop (23 f); "
        "the left hand cups the headphones. Put the record top 0.92 m above the floor, 0.4 m in front."),
    "scrub_dish": Gesture(tuple(
        _beat(frame, left=(-0.2, 0.46, 0.8), right=sponge, Spine=(26, 0, 0), Head=(-16, 0, 0))
        for frame, sponge in ((0, (0.1, 0.47, 0.9)), (3, (0.03, 0.49, 0.83)),
                              (6, (0.1, 0.47, 0.76)), (9, (0.17, 0.45, 0.83)))
    ), ("scrub", "dishes", "kitchen"), (_marker(GRAB, 0, "LeftHand"),), True,
        "The plate is held_by the left hand, the sponge by the right, which circles over it once a loop "
        "(12 f)."),
    "dry_stack": Gesture((
        _beat(0, right=(-0.04, 0.46, 0.8), left=(-0.32, 0.3, 0.86), Spine=(18, 0, 4), Head=(-10, 0, 6)),
        _beat(4, right=(0.12, 0.46, 0.9), left=(-0.12, 0.48, 0.96), Spine=(16, 0, 0), Head=(-8, 0, 0)),
        _beat(8, right=(0.14, 0.46, 0.9), left=(-0.1, 0.48, 0.84), Spine=(16, 0, 0), Head=(-8, 0, 0)),
        _beat(12, right=(0.44, 0.32, 0.8), left=(-0.32, 0.28, 0.86), Spine=(18, 0, -6), Head=(-10, 0, -8)),
    ), ("dry", "stack", "dishes", "kitchen"), (_marker(GRAB, 0, "RightHand"), _marker(RELEASE, 12, "RightHand")),
        True, "Per loop (16 f) the right hand lifts a plate from the wet pile at front-left on grab_f, the "
              "left hand wipes it, and the right hand sets it on the stack at front-right on release_f."),
    "floor_sit": Gesture((
        _beat(0),
        _beat(4, hips=(-0.08, -0.03), Spine=(12, 0, 0), Head=(-8, 0, 0), right=(0.34, 0.3, 0.75),
              left=(-0.34, 0.3, 0.75), **_leg("Right", -35, 55), **_leg("Left", -35, 55)),
        _beat(8, hips=(-0.17, -0.23), Spine=(24, 0, 0), Head=(-18, 0, 0), right=(0.3, 0.3, 0.6),
              left=(-0.3, 0.3, 0.6), **_leg("Right", -70, 110), **_leg("Left", -70, 110)),
        _beat(12, hips=(-0.1, -0.22), Spine=(16, 0, 0), Head=(-10, 0, 0), right=(0.25, 0.4, 0.6),
              left=(-0.25, 0.4, 0.6), RightUpLeg=(-100, -35, -20), LeftUpLeg=(-100, 35, 20),
              RightLeg=(115, 0, 0), LeftLeg=(115, 0, 0), RightFoot=(30, 0, 30), LeftFoot=(30, 0, -30)),
        _seated(16), _seated(22),
    ), ("sit", "floor", "rug"), (_marker("seat", 22, "Hips"),),
        notes="Ends cross-legged on the floor, holding a controller in both hands over the lap. "
              "The hips stay over the root."),
    "sit_lean_left": _lean(1),
    "sit_lean_right": _lean(-1),
    "shrug": Gesture((
        _beat(0), _beat(6, **SHRUG), _beat(16, **SHRUG), _beat(24),
    ), ("shrug", "reaction", "dad"), (_marker("shrug", 6),)),
    "waiter_bow": Gesture((
        _beat(0, right=(0.32, 0.3, 1.0), left=(-0.06, 0.38, 0.84)),
        _beat(7, hips=(-0.03, 0), Spine=(18, 0, 0), Spine1=(10, 0, 0), Head=(-18, 0, 0),
              right=(0.32, 0.5, 0.92), left=(-0.06, 0.44, 0.8)),
        _beat(12, right=(0.32, 0.6, 0.86), left=(-0.06, 0.44, 0.74), **BOW),
        _beat(18, right=(0.36, 0.45, 0.88), left=(-0.06, 0.44, 0.74), **BOW),
        _beat(26, right=(0.38, 0.2, 0.8), left=(-0.06, 0.38, 0.84)),
    ), ("bow", "serve", "waiter", "kitchen"), (_marker("bow", 12), _marker(RELEASE, 12, "RightHand")),
        notes="Carries a plate on the right hand (held_by) into a bow and sets it down on release_f, about "
              "0.6 m in front at 0.86 m; the left hand rests on the belly like a waiter."),
    "walk_backward": Gesture(_walk_backward(), ("walk", "backward"),
                             (_marker("right_contact", 0, "RightFoot"),
                              _marker("left_contact", WALK_FRAMES // 2, "LeftFoot")), True,
                             "In-place cycle. Move the cast root backward at travel_mps times the role scale."),
    "freeze_run": Gesture((
        _beat(0, hips=(0.03, 0.0), Spine=(10, 0, 0), Head=(-12, 0, 0),
              right=(0.38, -0.26, 0.9), left=(-0.24, 0.36, 1.08),
              RightUpLeg=(-80, 0, 0), RightLeg=(100, 0, 0), RightFoot=(-10, 0, 0),
              LeftUpLeg=(12, 0, 0), LeftLeg=(8, 0, 0), LeftFoot=(-12, 0, 0)),
    ), ("freeze", "run", "reaction")),
    "faceplant": Gesture((
        _beat(0, hips=(0.05, -0.06), Spine=(22, 0, 0), RightArm=(45, 15, 0), LeftArm=(45, -15, 0),
              **_leg("Right", -30, 60), **_leg("Left", -30, 60)),
        _beat(4, hips=(0.3, 0.2), Hips=(35, 0, 0), **SUPERMAN, **_leg("Right", 15, 20), **_leg("Left", 25, 30)),
        _beat(9, hips=(0.75, 0.3), Hips=(70, 0, 0), Head=(-20, 0, 0), **SUPERMAN,
              **_leg("Right", 0, 10), **_leg("Left", 0, 10)),
        _plant(14, -0.355, 80), _plant(17, -0.365, 95), _plant(22, -0.37, 12), _plant(26, -0.37, 12),
    ), ("faceplant", "fall", "reaction", "lil"), (_marker("takeoff", 4), _marker("impact", 14, "Head")),
        notes="Launch, superman flight and a flat face-down landing; the face is hidden from takeoff on. impact "
              "is the hit (cue the bonk there), the feet kick up and drop, and frames 22-26 are a still hold "
              "that plays on past the end. The body ends about 1.25 m ahead of the root (root_offset)."),
    "head_tick": Gesture((
        _beat(0), _beat(3, Head=(10, 0, -22)), _beat(6, Head=(4, 0, -8)), _beat(9),
    ), ("count", "head", "reaction"), (_marker("tick", 3, "Head"),), True,
        "One tick a loop (12 f): the head snaps to the character's right and eases back. Offset the "
        "clip so tick lands on each pass."),
    "idle_fidget": Gesture((_fidget(0, 1, 1), _fidget(10, 0, 0), _fidget(20, -1, -1), _fidget(30, 0, 0)),
                           ("standing", "fidget", "background"), (_marker("glance", 0, "Head"),), True,
                           "A livelier stand for a background member: the weight rocks side to side, the hands "
                           "clasp in front and the head glances left and right (40 f)."),
    "impatient_tap": Gesture((_tap(0, False, 1), _tap(4, True, 1), _tap(8, False, 0), _tap(12, True, -1),
                              _tap(16, False, -1), _tap(20, True, 0), _tap(24, False, 0), _tap(28, True, 1)),
                             ("standing", "impatient", "wait"), (_marker("tap", 8, "RightFoot"),), True,
                             "Hands on the hips, the right foot taps four times a loop (32 f) while the head "
                             "looks around; tap is a foot coming down."),
    "excited_bounce": Gesture((
        _beat(0, hips=(0.0, -0.025), Head=(-6, 0, 0), **BOUNCE_DOWN, **FISTS_UP),
        _beat(2, hips=(0.0, -0.025), Head=(-6, 0, 0), **BOUNCE_DOWN, **FISTS_UP),
        _beat(5, Head=(-9, 0, 0), **BOUNCE_HALF, **FISTS_UP),
        _beat(8, Head=(-12, 0, 0), right=(0.48, 0.24, 1.5), left=(-0.48, 0.24, 1.5)),
        _beat(10, Head=(-12, 0, 0), right=(0.48, 0.24, 1.5), left=(-0.48, 0.24, 1.5)),
        _beat(13, Head=(-9, 0, 0), **BOUNCE_HALF, **FISTS_UP),
    ), ("standing", "excited", "cheer"), (_marker("bounce", 0, "Hips"),), True,
        "Both fists up, the knees bob the body down and up once a loop (15 f), resting 2 frames at the low point "
        "and at the top so each turn eases instead of bouncing off one frame; bounce is the low point."),
    "floor_fidget": Gesture((_floor(0, 0, 0, 0), _floor(9, 0.15, 1, 0.05), _floor(18, 0, 0, 0.05),
                             _floor(27, -0.15, -1, 0)),
                            ("sit", "floor", "fidget", "background"), (_marker("seat", 0, "Hips"),), True,
                            "Plays from the last frame of floor_sit with the same root (floor_sit settles into "
                            "it): cross-legged on the floor, the body rocks side to side, the head looks left "
                            "and right and the hands bob the controller over the lap (36 f)."),
    "sit_fidget": Gesture((_swing(0, 0, 1, 1), _swing(8, 1, 0, 0), _swing(16, 0, -1, -1), _swing(24, -1, 0, 0)),
                          ("sit", "sofa", "fidget"), (_marker("seat", 0, "Hips"),), True,
                          "Seated on the sit_idle base (same root): the hands rest on the seat beside the hips, "
                          "the lower legs swing in turn and the head looks left and right (32 f).", base="sit_idle"),
    "turn_around": Gesture((
        _turning(0, 0), _turning(2, 12, look=18), _turning(4, 60, "Right", 30), _turning(6, 115, "Left", 25),
        _turning(8, 165, "Right", 10), _turning(10, 186), _turning(13, 180),
    ), ("turn", "standing", "reaction"), (_marker("turned", 10, "Hips"),),
        notes="A quick 180 degree turn in place on two steps, the head leading, that settles on the idle stance "
              "facing the root's back and holds it (settle false: the root never turns, so a settle into idle "
              "would turn the body back). turned is the first frame facing back; for a longer hold, give the next "
              "shot's entry facing + 180.", settle=False),
    "cry_seated": Gesture((_sob(0, 0), _sob(5, 1), _sob(10, 0), _sob(15, 1)),
                          ("sit", "drive", "cry"), (_marker("seat", 0, "Hips"), _marker("sob", 5)), True,
                          "Seated on the drive_seated base (same root and seat): the fists come up beside the face "
                          "below the eye line and the shoulders heave twice a loop (20 f). Pair with the cry or sob "
                          "decal; cut or chain from drive_seated.", base="drive_seated"),
    "type_seated": Gesture((_typing(0, 1, 0), _typing(4, 0, 0.5), _typing(8, 1, 1), _typing(12, 0, 0.5)),
                           ("sit", "chair", "type"), (_marker("seat", 0, "Hips"), _marker("key", 4, "RightHand")),
                           True,
                           "Seated on the sit_idle base (same root as sit_enter and sit_chair_idle): leaning in, both "
                           "hands type on a keyboard 0.32 m in front at 0.7 m above the root, a hand tapping every "
                           "4 f while the head scans the screen (16 f).", base="sit_idle"),
}

PREVIEW_SIZE = (400, 560)
PREVIEW_VIEWS = ((1.7, 5.0, 1.35), (0.0, 5.4, 1.3), (-2.9, 4.6, 1.35))


def _frames(start, end, loop):
    if start == end:
        return [start] * 3
    if loop:
        return [start + round((end - start) * i / 3) for i in range(3)]
    return [start, start + round((end - start) / 2), end]


def _aim(camera, location, offset=(0.0, 0.0)):
    centre = Vector((offset[0] / 2, offset[1] / 2 - 0.15, 0.8))
    camera.location = centre + (Vector(location) - Vector((0, -0.15, 0.8))) * (1 + math.hypot(*offset) / 2)
    camera.rotation_euler = (centre - camera.location).to_track_quat("-Z", "Y").to_euler()


def _previews(library, out_dir):
    actions._preview_scene()
    scene = bpy.context.scene
    scene.render.resolution_x, scene.render.resolution_y = PREVIEW_SIZE
    rig = bpy.data.objects["big_bro.rig"]
    actions._preview_face(bpy.data.collections["big_bro"])
    ffmpeg = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
    sheets = []
    with tempfile.TemporaryDirectory() as tmp:
        for entry in library["entries"]:
            actions._set_action(rig, bpy.data.actions[entry["action"]])
            actions._seat(rig, {**entry, "markers": entry["markers"] if "sofa" in entry["tags"] else []})
            start, end = entry["frame_range"]
            for i, frame in enumerate(_frames(start, end, entry["loop"])):
                _aim(scene.camera, PREVIEW_VIEWS[i] if start == end else PREVIEW_VIEWS[0],
                     entry.get("root_offset", (0.0, 0.0)))
                scene.frame_set(frame)
                scene.render.filepath = str(Path(tmp) / f"{entry['id']}_{i:02d}.png")
                bpy.ops.render.render(write_still=True)
            sheet = out_dir / entry["preview"]
            sheet.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run([ffmpeg, "-v", "error", "-y", "-i", str(Path(tmp) / f"{entry['id']}_%02d.png"),
                            "-vf", "tile=3x1:padding=4:color=white", "-frames:v", "1", str(sheet)], check=True)
            sheets.append(sheet)
    return sheets


def build(out_dir, previews=True):
    """Build GESTURES alone into out_dir/library.json and actions.blend, with 3-frame previews."""
    out_dir = Path(out_dir)
    actions.GESTURES = GESTURES
    path = actions.build(out_dir, set(GESTURES), previews=False)
    library = json.loads(path.read_text(encoding="utf-8"))
    for entry in library["entries"]:
        if entry["id"] in TRAVEL_MPS:
            entry["travel_mps"] = TRAVEL_MPS[entry["id"]]
    path.write_text(json.dumps(library, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if previews:
        _previews(library, out_dir)
    return path


def main(argv):
    parser = argparse.ArgumentParser(description="Build the self-made lbf gestures into a partial library.")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--no-previews", action="store_true")
    args = parser.parse_args(argv)
    print(build(args.out.expanduser(), not args.no_previews))


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
