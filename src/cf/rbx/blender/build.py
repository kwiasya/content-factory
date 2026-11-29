"""Build and render the shots of a cf-rbx-episode/1 episode in Blender 5.3.

From the repository root, with the series assets built::

    PYTHONPATH=src blender -b --factory-startup --python-use-system-env --python-exit-code 1 \\
        --python src/cf/rbx/blender/build.py -- EPISODE --out DIR \\
        [--shots s01,s02] [--frames 0-59] [--audio mix.wav] [--blend] [--size final|preview] [--resume]

Each shot is built in a fresh file: its room from its set (``cf.rbx.blender.sets``:
``house``, ``family_home`` or ``town``), its cast from ``cast/cast.blend``, their clips from
``actions/actions.blend`` and ``library.json``, faces from ``faces/manifest.json``,
props from ``props/manifest.json``. The episode must validate. Its Format's ``style.json`` gives the frame window,
face aim and title box (``zones.episode_style``: an untitled Format has no title box to keep heads out of).
Roots follow ``mark``/``pos`` and ``path``; clips play in NLA strips with animated
time (``from``, ``speed``, loop wrap or hold; a locomotion clip without ``speed`` matches
its path, ``cf.rbx.timing``) and cross-fade on a switch, a one-shot settling into its idle;
an idle layer (breathing, glances, weight shift, a take pop on a strong face) combines over
the clips; ``look_at`` turns the head; face decals switch on their frames, calm ones blinking; furniture tweens through ``set_state`` and a spinning
object turns every frame (``plan.spin_keys``); a vehicle prop drives its path nose first
(``drive_vehicle``); ``cables`` bake once per shot (``key_cables``); props are
staged with ``props.stage_prop`` at their library grip (held props scale with the
holder; a prop worn on the ``eyes`` rides the Head bone: a cast accessory model as modelled, ``accessory_object``,
else at eye level, ``eye_spot``); the camera is the room's manifest camera unless the shot names a subject, a
door or a ``camera_override`` (``window_out`` is always the manifest camera); a manifest camera hides the objects its
entry lists under ``hide`` (``hide_for_camera``: the window pane window_out looks in through); a ``wide`` with a cast moves in to frame it
(``shots.frame_wide``), and a subject camera sees past the room's walls and
furniture (``shots.clear_sightline``). A shot with no cast still renders its room,
so the numbering has no gaps. Frames render with the episode's look preset (``look.picture_key``: vertical_full for
a full-screen Short, else its aspect) to ``DIR/frames/NNNN.png`` (``.webp`` in landscape), numbered by
zero-based episode frame, at the look's render size (``--size``, ``look.render_scales``: ``final``, the default,
writes twice the canvas pixels, 2160x3840 for a full Short; ``preview`` writes them 1:1 for tests); framing, aim and
zones stay in canvas pixels at both. ``--resume`` keeps every still already whole at that size and recorded with its
shot's fingerprint (``render.shot_todo``; ``DIR/frames/.fingerprints.json``) and skips building a shot with nothing
left to render unless a full Short's framing lacks it. ``--part I/N`` marks one process of a split render
(``python -m cf.rbx render --jobs N``): it builds only the shots its frames touch and leaves ``rbxshort.json`` and
the contact sheet to the launcher; it refuses ``--blend``. A full-screen Short also writes ``DIR/framing.json`` (``cf.rbx.zones``): each cast
member's head box in canvas pixels on every frame of the built shots, merged into an earlier one, and prints a
``WARN zones`` line for each run of frames a built shot fails the zones check on (``zones.shot_lines``). Once the
directory holds every frame of the episode,
``DIR/rbxshort.json`` gets the props for ``overlays/rbxshort.mjs``
(``cf.rbx.assemble``); a partial render skips it.

Cast members are tracked by handle, never by collection name: a second copy of a role
gets a ``.001`` suffix. A prop id missing from the library renders as a placeholder box.
Not built yet: guest roles (the cast lane builds family roles only) and sound hints.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import math
import sys
import warnings
import zlib
from pathlib import Path

import bpy
from mathutils import Euler, Matrix, Vector

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from cf.rbx import motion, plan, series_root
from cf.rbx.assemble import write_props
from cf.rbx.actions import ActionLibrary, load_library
from cf.rbx.blender.actions import bind_action, side_matched
from cf.rbx.blender import cable, vehicles
from cf.rbx.blender.cast import Character, append_character, head_parts, look_at, set_face, set_outfit
from cf.rbx.blender.clock import Clock, bf, frame_list, mf
from cf.rbx.blender.gestures import POCKET
from cf.rbx.blender.look import (FINAL, apply_look, cast_only_fill, face_fill, face_fill_props, face_fill_share,
                                 frame_window, picture_key, preset, render_scale, render_size, use_style)
from cf.rbx.blender.props import (HAND_BONES, HIPS_BONE, hide_unlisted, hold_keys, prop_anchor, prop_states,
                                  room_anchors, spot_offset, stage_prop)
from cf.rbx.blender.render import check_render_space, frame_path, render_frames, shot_todo
from cf.rbx.blender.screens import set_image
from cf.rbx.blender.sets import append_room, practical_objects
from cf.rbx.blender.shots import (HALF_SENSOR_MM, HEAD_SAMPLE_STEP, MIN_LENS_MM, POV_BACK_MAX_M,
                                  POV_BACK_STEP_M, POV_MARGIN, POV_NEAR_M, aim_shot, body_meshes, cast_points,
                                  contact_sheet, exit_points, frame_wide, framed_cast, head_boxes_cut, jolt_frames,
                                  lens_floor, make_camera, plan_camera, pov_framing, pov_props, rig_heads,
                                  title_only_heads, unchecked_heads, window_aspect)
from cf.rbx.episode import (ROLE_SCALE, episode_path as episode_file, full_short, is_long, load, screen_image,
                            validate)
from cf.rbx import zones
from cf.rbx.zones import write_framing
from cf.rbx.cast import FACE_CENTER_Z, FACE_SPAN, HEAD_BONE, default_cast_root
from cf.rbx.props import NOSE_HEADING, PropSpec, Vehicle, load_props
from cf.rbx.timing import SET_MANIFESTS, derive_speeds

SERIES = series_root()
FACES_MANIFEST = SERIES / "faces" / "manifest.json"
PLACEHOLDER_SIZE_M = 0.3
PLACEHOLDER_COLOR = (0.95, 0.55, 0.12, 1.0)
SET_PROP_COPIES = {
    "family_home.living.DualSense": "dualsense",
    "family_home.living.PS5": "ps5",
    "family_home.lil.Lime RC truck": "rc_truck",
}
BODY_SPOTS = {"back_pocket": POCKET, "front_pocket": (POCKET[0], 0.16, POCKET[2]), "belt": (0.0, 0.18, 0.9)}
EYES_V = 0.595


def load_faces(path: Path = FACES_MANIFEST) -> dict[str, Path]:
    doc = json.loads(path.read_text(encoding="utf-8"))
    return {face["key"]: path.parent / face["file"] for face in doc["faces"]}


def _unwrapped(facings):
    out, previous = [], None
    for facing in facings:
        if previous is not None:
            facing = previous + (facing - previous + 180.0) % 360.0 - 180.0
        out.append(facing)
        previous = facing
    return out


def key_root(character: Character, track, start: int, lift=None) -> None:
    root = bpy.data.objects[character.root]
    lift = lift or [0.0] * len(track)
    for f, ((x, y, _), facing, z) in enumerate(zip(track, _unwrapped(t[2] for t in track), lift)):
        root.location = (x, y, z)
        root.rotation_euler = (0.0, 0.0, math.radians(facing))
        root.keyframe_insert("location", frame=bf(start + f))
        root.keyframe_insert("rotation_euler", frame=bf(start + f))


def play_clips(character: Character, entry: dict, library: ActionLibrary, start: int, frames: int,
               fps: int) -> None:
    """Lay the entry's clips, each one-shot settling into its idle (``plan.settled_segments``), on NLA tracks
    and key each strip's time and influence per frame. Each clip's bone quaternions are matched in sign to the
    clip before it at the handover (``side_matched``), so a crossfade never turns a bone the long way round."""
    rig = bpy.data.objects[character.armature]
    segments = plan.settled_segments(entry, library, fps, frames)
    strips = []
    for i, segment in enumerate(segments):
        spec = library.resolve(clip=segment.get("clip"), pose=segment.get("pose"))
        action = bind_action(rig, library, spec)
        if strips and segment["at"] < frames:
            before, before_spec, before_segment = strips[-1]
            action = side_matched(action, before.action,
                                  before_spec.frame_at(plan.clip_elapsed(before_segment, segment["at"]), fps=fps),
                                  spec.frame_at(0, fps=fps))
        rig.animation_data.action = None
        track = rig.animation_data.nla_tracks.new()
        track.name = f"{i:02d} {spec.id}"
        strip = track.strips.new(spec.id, bf(start), action)
        strip.action_slot = action.slots[0]
        strip.blend_type = "REPLACE"
        strip.extrapolation = "HOLD"
        strip.repeat = max(1.0, (frames + 1) / max(1.0, strip.action_frame_end - strip.action_frame_start))
        strip.use_animated_time = strip.use_animated_influence = True
        strips.append((strip, spec, segment))
    for f in range(frames):
        for i, (strip, spec, segment) in enumerate(strips):
            strip.strip_time = spec.frame_at(plan.clip_elapsed(segment, f), fps=fps)
            strip.influence = plan.clip_influence(segments, i, f)
            strip.keyframe_insert("strip_time", frame=bf(start + f))
            strip.keyframe_insert("influence", frame=bf(start + f))


def cast_seed(shot: dict, handle: str) -> int:
    return zlib.crc32(f"{shot['id']}:{handle}".encode())


def key_idle_layer(character: Character, layer: dict, start: int) -> None:
    """Key ``plan.idle_layer`` turns in an action on an NLA track that combines over the clips."""
    rig = bpy.data.objects[character.armature]
    action = bpy.data.actions.new(f"{character.root} idle layer")
    rig.animation_data.action = action
    for name, track in layer.items():
        bone = rig.pose.bones["mixamorig:" + name]
        bone.rotation_mode = "QUATERNION"
        for f, degrees in enumerate(track):
            bone.rotation_quaternion = Euler([math.radians(v) for v in degrees], "XYZ").to_quaternion()
            bone.keyframe_insert("rotation_quaternion", frame=bf(start + f), group=bone.name)
    rig.animation_data.action = None
    nla = rig.animation_data.nla_tracks.new()
    nla.name = "idle layer"
    strip = nla.strips.new(action.name, bf(start), action)
    strip.action_slot = action.slots[0]
    strip.blend_type = "COMBINE"
    strip.extrapolation = "HOLD"


def key_look_at(scene, shot: dict, characters: dict, start: int) -> None:
    """Turn each look_at member's head toward the named member's head on every frame.

    The turns are read with the clips alone, then keyed on the Head bone in an action
    of their own, which plays over the NLA clips.
    """
    lookers = [(entry.get("id", entry["role"]), entry["look_at"]) for entry in shot["cast"] if "look_at" in entry]
    if not lookers:
        return
    turns = {handle: [] for handle, _ in lookers}
    for f in range(shot["frames"]):
        scene.frame_set(bf(start + f))
        for handle, target in lookers:
            look_at(characters[handle], characters[target])
            bone = bpy.data.objects[characters[handle].armature].pose.bones[HEAD_BONE]
            turns[handle].append(bone.rotation_quaternion.copy())
    for handle, keys in turns.items():
        rig = bpy.data.objects[characters[handle].armature]
        rig.animation_data.action = bpy.data.actions.new(f"{handle} look_at")
        bone = rig.pose.bones[HEAD_BONE]
        bone.rotation_mode = "QUATERNION"
        for f, turn in enumerate(keys):
            bone.rotation_quaternion = turn
            bone.keyframe_insert("rotation_quaternion", frame=bf(start + f), group=HEAD_BONE)


def key_set_state(shot: dict, room: dict, start: int, fps: int) -> None:
    """Tween furniture through its set_state; a spinning object (plan.spin_keys) turns about Z
    from its rest rotation on every frame instead."""
    spins = plan.spin_keys(shot, fps)
    for name, keys in spins.items():
        for part in room["objects"][name]["parts"]:
            obj = bpy.data.objects[part["object"]]
            rest = part["transforms"][room["objects"][name]["states"][0]]
            x, y, z = (math.radians(a) for a in rest["rotation_deg"])
            obj.location = rest["location"]
            for f, angle in keys:
                obj.rotation_euler = (x, y, z + angle)
                obj.keyframe_insert("rotation_euler", frame=bf(start + f))
    for name, keys in plan.set_state_keys(shot, room["objects"], fps).items():
        if name in spins:
            continue
        for part in room["objects"][name]["parts"]:
            obj = bpy.data.objects[part["object"]]
            for f, state in keys:
                transform = part["transforms"][state]
                obj.location = transform["location"]
                obj.rotation_euler = tuple(math.radians(a) for a in transform["rotation_deg"])
                obj.keyframe_insert("location", frame=bf(start + f))
                obj.keyframe_insert("rotation_euler", frame=bf(start + f))


def hide_set_copies(shot: dict) -> None:
    """Hide, for the whole shot, each set furnishing (SET_PROP_COPIES) whose library prop the shot lists,
    so the prop is not shown twice; a shot that does not list it keeps the set's copy. A copy missing
    from the set prints a WARN set_copy line."""
    listed = {prop["id"] for prop in shot.get("props", ())}
    for name, prop_id in SET_PROP_COPIES.items():
        if prop_id not in listed:
            continue
        obj = bpy.data.objects.get(name)
        if obj is None:
            print(f"WARN set_copy {shot.get('id', '?')}: {name} is not in the set, so nothing hides for {prop_id}")
            continue
        for part in (obj, *obj.children_recursive):
            part.hide_render = part.hide_viewport = True


def prop_object(scene, prop_id: str, spec: PropSpec | None):
    """An empty named after the prop with its model's bottom centre on it, size_m across."""
    root = bpy.data.objects.new(f"prop.{prop_id}", None)
    scene.collection.objects.link(root)
    if spec is None:
        mesh = bpy.data.meshes.new(f"prop.{prop_id}.placeholder")
        h = 0.5
        mesh.from_pydata([(x, y, z) for x in (-h, h) for y in (-h, h) for z in (-h, h)], [],
                         [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)])
        material = bpy.data.materials.new(f"prop.{prop_id}.placeholder")
        next(n for n in material.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs[
            "Base Color"].default_value = PLACEHOLDER_COLOR
        mesh.materials.append(material)
        meshes = [bpy.data.objects.new(mesh.name, mesh)]
        scene.collection.objects.link(meshes[0])
    else:
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=str(spec.file))
        meshes = [obj for obj in set(bpy.data.objects) - before if obj.type == "MESH"]
    bpy.context.view_layer.update()
    corners = [obj.matrix_world @ Vector(c) for obj in meshes for c in obj.bound_box]
    lo = Vector(tuple(min(c[i] for c in corners) for i in range(3)))
    hi = Vector(tuple(max(c[i] for c in corners) for i in range(3)))
    scale = (spec.size_m if spec else PLACEHOLDER_SIZE_M) / max(hi - lo)
    to_root = Matrix.Scale(scale, 4) @ Matrix.Translation(-Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z)))
    for obj in meshes:
        world = to_root @ obj.matrix_world
        obj.parent = root
        obj.matrix_parent_inverse = Matrix.Identity(4)
        obj.matrix_basis = world
    root["cf_height_m"] = (hi.z - lo.z) * scale
    return root


def accessory_file(prop: dict) -> Path | None:
    """The cast accessory model of a prop worn on the eyes: ``cast/accessories/<id>.glb``, modelled in Head-bone
    space, or None when there is none."""
    if not any(state.get("spot") == "eyes" for state in prop.get("states", [prop])):
        return None
    path = default_cast_root() / "accessories" / f"{prop['id']}.glb"
    return path if path.is_file() else None


def accessory_object(scene, prop_id: str, path: Path):
    """An empty named after the prop holding a cast accessory model as modelled, in Head-bone space: worn on the
    eyes with no offset or turn it sits where the cast build would put it (cast._bone_attachment)."""
    root = bpy.data.objects.new(f"prop.{prop_id}", None)
    scene.collection.objects.link(root)
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(path))
    meshes = [obj for obj in set(bpy.data.objects) - before if obj.type == "MESH"]
    bpy.context.view_layer.update()
    for obj in meshes:
        world = obj.matrix_world.copy()
        obj.parent = root
        obj.matrix_parent_inverse = Matrix.Identity(4)
        obj.matrix_basis = world
    corners = [obj.matrix_world @ Vector(c) for obj in meshes for c in obj.bound_box]
    root["cf_height_m"] = max(c.z for c in corners) - min(c.z for c in corners)
    return root


def drive_vehicle(obj, prop: dict, vehicle: Vehicle, marks, at, fps: int, floor_z: float = 0.0) -> None:
    """Drive a vehicle prop along its path nose first (motion.vehicle_track, vehicles.animate).

    at maps a shot frame to its episode frame (Clock.at). The vehicle's wheels roll on
    pivots at their centres; a path point with reverse backs into it. Frames after the
    last point keep stage_prop's keys, which turn the vehicle to its facing.
    """
    nose = math.radians(NOSE_HEADING[vehicle.nose])
    points = [prop_anchor(place, marks, floor_z=floor_z) for place in (prop, *prop["path"])]
    frames = [at(0), *(at(point["at"]) for point in prop["path"])]
    track = motion.vehicle_track(points, frames, fps, vehicle.wheel_radius_m,
                                 reverse=[point.get("reverse", False) for point in prop["path"]])
    vehicles.animate(obj, [dataclasses.replace(key, yaw=key.yaw - nose) for key in track],
                     vehicles.wheel_pivots(obj, vehicle.wheels, nose))


def key_cables(scene, shot: dict, objects: dict, start: int) -> list[str]:
    """Bake each of the shot's cables over the scene's frame range (cable.make) from its prop's
    origin to its port_prop's, popping out on pop_frame; return and print a WARN line for each
    cable stretched past its length, with the episode frames."""
    lines = []
    for entry in shot.get("cables", ()):
        pop = start + entry["pop_frame"] if "pop_frame" in entry else None
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always", cable.CableOverextensionWarning)
            cable.make(scene, objects[entry["prop"]], objects[entry["port_prop"]], entry["length_m"], pop)
        lines += [f"WARN cable {shot['id']}: {w.message}" for w in caught
                  if issubclass(w.category, cable.CableOverextensionWarning)]
    for line in lines:
        print(line)
    return lines


def eye_spot(character: Character, rig, height_m: float):
    """Where a prop height_m tall worn on the eyes sits, as (offset, XYZ rotation in radians) in the Head bone's
    space on the rest pose: its bottom centre height_m / 2 below the eye line of the face decal (EYES_V up it) on
    the front of the head, its axes those of the wearer's root, so a model facing +Y looks where the face does."""
    lo, hi = (Vector(tuple(f(v.co[i] for v in bpy.data.objects[character.head].data.vertices) for i in range(3)))
              for f in (min, max))
    eyes = lo.z + FACE_CENTER_Z * (hi.z - lo.z) + (EYES_V - 0.5) * FACE_SPAN * (hi.x - lo.x)
    rest = rig.data.bones[HEAD_BONE].matrix_local
    offset = rest.inverted() @ Vector(((lo.x + hi.x) / 2, hi.y, eyes - height_m / 2))
    return tuple(offset), tuple(rest.to_3x3().normalized().inverted().to_euler("XYZ"))


def mount_on_eyes(obj, prop: dict, rigs: dict, turns: dict, start: int) -> None:
    """Move a staged prop's worn states on the eyes from the Hips bone to the Head bone, turned by turns[handle]
    (eye_spot). A prop worn on the eyes and elsewhere on the body by the same cast member cannot be built."""
    states = prop_states(prop)
    eyes = [state for state in states if state.get("spot") == "eyes"]
    for handle in {state["worn_by"] for state in eyes}:
        if any(state.get("worn_by") == handle and state["spot"] != "eyes" for state in states):
            raise ValueError(f"{prop['id']}: worn by {handle} on the eyes and on another body spot")
        rig = rigs[handle]
        next(c for c in obj.constraints if c.type == "CHILD_OF" and c.target == rig
             and c.subtarget == HIPS_BONE).subtarget = HEAD_BONE
    for state in eyes:
        obj.rotation_mode = "XYZ"
        obj.rotation_euler = turns[state["worn_by"]]
        obj.keyframe_insert("rotation_euler", frame=bf(start + state["at"]))
    if eyes:
        hold_keys(obj)


def hide_for_camera(camera: dict, shot_id: str) -> None:
    """Hide from the render every object a room camera entry lists under ``hide`` (the window_out camera's window
    pane, the backdrop it would otherwise look through); print a WARN hide line for a name the room lacks."""
    for name in camera.get("hide", ()):
        obj = bpy.data.objects.get(name)
        if obj is None:
            print(f"WARN hide {shot_id}: {name} is not in the room")
            continue
        obj.hide_render = True


def level_pov(scene, plan: dict, rig, props, start: int, frames: int, name: str = "") -> dict:
    """Frame a ``pov_level`` pov_hands shot: ``{location, rotation, lens}`` with the look level along the planned
    eye's heading at its height. The camera steps back from the eye by POV_BACK_STEP_M, up to POV_BACK_MAX_M, to
    the first place where both hands and the visible props (their bounding-box centres), sampled over the shot,
    fit inside POV_MARGIN of the frame at a lens no wider than MIN_LENS_MM, so the hands sit low in the frame with
    the room in front of them; when none does, it keeps the last place at MIN_LENS_MM and prints a WARN pov_level
    line. The lens is never longer than the plan's."""
    eye, target = Vector(plan["location"]), Vector(plan["target"])
    ahead = Vector((target.x - eye.x, target.y - eye.y, 0.0)).normalized()
    turn = ahead.to_track_quat("-Z", "Y")
    back = turn.inverted()
    points = []
    for f in sorted({*range(0, frames, HEAD_SAMPLE_STEP), frames - 1}):
        scene.frame_set(bf(start + f))
        points += [rig.matrix_world @ rig.pose.bones[bone].head for bone in HAND_BONES.values()]
        for obj in props:
            if obj.hide_render:
                continue
            corners = [part.matrix_world @ Vector(c) for part in obj.children_recursive if part.type == "MESH"
                       for c in part.bound_box]
            if corners:
                points.append(sum(corners, Vector()) / len(corners))
    half_h = HALF_SENSOR_MM
    half_w = half_h * window_aspect(scene)

    def fit(location):
        spread_x = spread_y = 1e-6
        for point in points:
            seen = back @ (point - location)
            if seen.z > -POV_NEAR_M:
                return None
            spread_x, spread_y = max(spread_x, abs(seen.x / seen.z)), max(spread_y, abs(seen.y / seen.z))
        return min(POV_MARGIN * half_w / spread_x, POV_MARGIN * half_h / spread_y)

    steps = round(POV_BACK_MAX_M / POV_BACK_STEP_M)
    for step in range(steps + 1):
        location = eye - ahead * (step * POV_BACK_STEP_M)
        lens = fit(location)
        if lens is not None and lens >= MIN_LENS_MM:
            break
    else:
        lens = MIN_LENS_MM
        print(f"WARN pov_level {name}: the hands and props do not fit a level look {POV_BACK_MAX_M:g} m back "
              f"at {MIN_LENS_MM:g} mm", flush=True)
    return {"location": tuple(location), "rotation": tuple(turn.to_euler()), "lens": min(plan["lens"], lens)}


def shot_camera(scene, shot: dict, room: dict, window_size, start: int, rigs: dict, characters: dict,
                objects: dict, light: str, aspect: str = "vertical"):
    """The shot's camera. A wide without a subject frames its cast from the room's wide
    camera, kept clear of the walls and the whole cast in frame (shots.frame_wide), or only
    the cast its ``frame`` lists (shots.framed_cast). A
    subject camera aims by
    head facing (face_xcu by the body's heading unless the face pitches hard down) and
    sees past the room; a wide whose cast walks out through a door keeps that door in
    frame (shots.exit_points); pov_hands frames the hands and props
    (shots.pov_framing) and renders only the subject's arms; face_xcu and pov_hands
    get the look's face fill from the camera, medium and two_shot a share of it (plan.face_fill_scale). In a
    preset with a frame window every camera is then shifted so the shot's heads, with their hair and
    accessories, stay in the face zone (shots.aim_shot), and aimed again when the placement fails the zones check;
    pov_hands with ``pov_level`` keeps a level look (level_pov);
    pov_hands shifts the least that takes every head out of the title box with its held props (shots.pov_props) in
    the zone, printing a ``WARN pov aim`` line with the numbers when it cannot; a camera the rig planned may widen its lens to fit down to
    ×0.60, an authored camera_override down to ×0.75 for a face shot and ×0.80 otherwise (shots.lens_floor), pov_hands
    not at all."""
    sampled = rig_heads(scene, rigs, start, shot["frames"])
    scene.frame_set(bf(start))
    doors = {name: tuple(obj["parts"][0]["pivot"]) for name, obj in room["objects"].items() if obj["door"]}
    solid = {obj.name for obj in bpy.data.collections[room["collection"]].all_objects}
    pov = shot["camera"] == "pov_hands" and "subject" in shot and "camera_override" not in shot
    min_lens = lens_floor(shot)
    doorway = "door" in shot and shot["door"] in room.get("doorways", {})
    window = shot["camera"] == "window_out"
    if "camera_override" not in shot and (window or "subject" not in shot and ("door" not in shot or doorway)):
        preset = "window_out" if window else room["doorways"][shot["door"]] if doorway else shot["camera"]
        if window and preset not in room["cameras"]:
            print(f"WARN window_out {shot['id']}: the {shot['set']} {shot['room']} room manifest has no "
                  "cameras.window_out (rebuild the set), so the shot uses its wide camera")
            preset = "wide"
        placement = plan.room_camera(room["cameras"][preset], tuple(window_size))
        hide_for_camera(room["cameras"][preset], shot["id"])
        if shot["camera"] == "wide" and rigs:
            width, height = window_size
            fitted = [obj for prop_id, obj in objects.items() if prop_id in plan.wide_props(shot)]
            framed = framed_cast(shot, rigs)
            points = cast_points(scene, framed, start, shot["frames"], props=fitted) + exit_points(shot, room)
            sights = sampled["sights"] if framed is rigs else rig_heads(scene, framed, start, shot["frames"])["sights"]
            placement = frame_wide(scene, placement, points, width / height, solid, name=shot["id"], sights=sights)
        aim = (Vector(placement["target"]) - Vector(placement["location"])).to_track_quat("-Z", "Y").to_euler()
        shot = dict(shot, camera_override={"pos": list(placement["location"]),
                                           "rot": [math.degrees(a) for a in aim], "lens": placement["lens"]})
    if pov:
        eye = plan_camera(shot, heads=sampled["heads"], facings=sampled["facings"], hands=sampled["hands"])
        if shot.get("pov_level"):
            framing = level_pov(scene, eye, rigs[shot["subject"]], list(objects.values()), start, shot["frames"],
                                name=shot["id"])
        else:
            framing = pov_framing(scene, eye, rigs[shot["subject"]], list(objects.values()), start, shot["frames"],
                                  solid, name=shot["id"])
        shot = dict(shot, camera_override={"pos": list(framing["location"]),
                                           "rot": [math.degrees(a) for a in framing["rotation"]],
                                           "lens": framing["lens"]})
        for obj in body_meshes(bpy.data.objects[name] for name in characters[shot["subject"]].meshes):
            obj.visible_camera = False
    camera = make_camera(scene, shot, start=start, heads=sampled["heads"], facings=sampled["facings"], doors=doors,
                         hands=sampled["hands"], faces=sampled["faces"], pitches=sampled["pitches"], solid=solid,
                         bodies=sampled["bodies"], aspect=aspect)
    keep = {prop_id: tuple(obj.name for obj in objects[prop_id].children_recursive if obj.type == "MESH")
            for prop_id in pov_props(shot) if prop_id in objects} if shot["camera"] == "pov_hands" else None
    aimed = aim_shot(scene, camera, shot, {handle: head_parts(character) for handle, character in characters.items()},
                     start, aspect, min_lens=min_lens, keep=keep)
    if aimed["move"] != [0.0, 0.0] or aimed["lens"] != 1.0:
        print(f"head aim {shot['id']}: moved {aimed['move'][0]:+.0f} px right, {aimed['move'][1]:+.0f} px down"
              + (f", lens x{aimed['lens']:.3f}" if aimed["lens"] != 1.0 else "")
              + (f", re-aimed holding in {aimed['held']} frames zones failed" if aimed["held"] else ""))
    if aimed.get("conflict"):
        print(f"WARN pov aim {shot['id']}: {aimed['conflict']}")
    elif aimed["clamped"]:
        print(f"WARN head aim {shot['id']}: the heads still leave the face zone at lens x{aimed['lens']:.3f}"
              f" (floor x{min_lens:g})")
    heads = list(sampled["heads"].values())
    nearest = min(math.dist(camera.location, head) for head in heads) if heads else None
    share = face_fill_share(shot["camera"], light, nearest)
    if share is not None:
        receivers = [bpy.data.objects[name] for character in characters.values()
                     for name in character.meshes] + [
            obj for prop_id in face_fill_props(shot) for obj in objects[prop_id].children_recursive
            if obj.type == "MESH"] if cast_only_fill(shot["camera"], light) else None
        face_fill(scene, camera, light, hands=shot["camera"] == "pov_hands", receivers=receivers).data.energy *= share
    scene.camera = camera
    return camera


def key_screens(shot: dict, room: dict, start: int, episode_dir: Path) -> None:
    """Show each of the room's screens from the shot's first frame and switch it on each ``screens`` entry."""
    manifest_dir = SERIES / SET_MANIFESTS[shot["set"]].parent
    for surface, screen in room.get("screens", {}).items():
        frames = sorted({0, *(e["at"] for e in shot.get("screens", ()) if e["surface"] == surface)})
        for f in frames:
            image = screen_image(shot, surface, f, room, episode_dir=episode_dir, manifest_dir=manifest_dir)
            if image is not None:
                set_image(bpy.data.objects[screen["object"]], screen["uv_bounds"], image, start + f)


def key_prop_screens(shot: dict, objects: dict, props: dict[str, PropSpec], start: int, episode_dir: Path) -> None:
    """Switch the screen mesh of each screen prop in the shot on the shot's ``screens`` entries naming its id."""
    for prop_id, root in objects.items():
        spec = props.get(prop_id)
        entries = sorted((e for e in shot.get("screens", ()) if e["surface"] == prop_id), key=lambda e: e["at"])
        if not entries or spec is None or spec.screen is None:
            continue
        name = spec.screen.object
        mesh = next(o for o in root.children_recursive if o.type == "MESH" and o.name.split(".")[0] == name)
        for entry in entries:
            set_image(mesh, spec.screen.uv_bounds, Path(episode_dir) / entry["image"], start + entry["at"])


def build_shot(scene, episode: dict, shot: dict, start: int, *, library: ActionLibrary,
               faces: dict[str, Path], props: dict[str, PropSpec], episode_dir: Path):
    """Build one shot into an empty scene, with a frame handler that switches its faces; return its cast's
    head mesh names by handle."""
    fps = episode["fps"]
    aspect = picture_key(episode)
    room = append_room(scene, shot["set"], shot["room"])
    apply_look(scene, fps=fps, light=shot.get("light", "day"), aspect=aspect, practicals=practical_objects(room))
    scene.frame_start, scene.frame_end = bf(start), bf(start + shot["frames"] - 1)
    rigs, characters, switches = {}, {}, []
    for entry in shot["cast"]:
        character = append_character(entry["role"])
        if "outfit" in entry:
            set_outfit(character, entry["outfit"])
        handle = entry.get("id", entry["role"])
        rigs[handle] = bpy.data.objects[character.armature]
        characters[handle] = character
        track = plan.root_track(entry, room["floor_marks"], shot["frames"])
        lift = plan.seat_lift(entry, shot["set"], library, shot["frames"], room, fps)
        entry = plan.steady_entry(derive_speeds(entry, room["floor_marks"], library, fps, shot["frames"]), library,
                                  shot["camera"])
        segments = plan.settled_segments(entry, library, fps, shot["frames"])
        scale = ROLE_SCALE[entry["role"]]
        carry = [(x * scale, y * scale) for x, y in plan.root_carry(segments, library, shot["frames"], track)]
        key_root(character, plan.carried_track(track, carry), start, lift)
        play_clips(character, entry, library, start, shot["frames"], fps)
        seed = cast_seed(shot, handle)
        key_idle_layer(character, plan.idle_layer(entry, segments, shot["frames"], fps, seed, shot["camera"],
                                                  library), start)
        if "faces" in entry:
            punches = [i["at"] for i in shot.get("impulses") or ([shot["impulse"]] if "impulse" in shot else [])
                       if i["kind"] == "punch_in"]
            switches.append((character, plan.blink_faces(entry["faces"], shot["frames"], fps, seed, punches)))
    key_look_at(scene, shot, characters, start)
    key_set_state(shot, room, start, fps)
    key_screens(shot, room, start, episode_dir)
    marks, slots = room_anchors(room)
    accessories = {prop["id"]: accessory_file(prop) for prop in shot.get("props", ())}
    objects = {prop["id"]: accessory_object(scene, prop["id"], accessories[prop["id"]]) if accessories[prop["id"]]
               else prop_object(scene, prop["id"], props.get(prop["id"])) for prop in shot.get("props", ())}
    hide_unlisted(objects, shot, start=start)
    key_prop_screens(shot, objects, props, start, episode_dir)
    hide_set_copies(shot)
    carriers = {}
    for prop_id, obj in objects.items():
        spec = props.get(prop_id)
        carriers[prop_id] = (obj, spec.carry if spec and spec.carry else (0.0, 0.0, obj["cf_height_m"]))
    spots = {(state["worn_by"], state["spot"]): spot_offset(bpy.data.objects[characters[state["worn_by"]].root],
                                                            rigs[state["worn_by"]], BODY_SPOTS[state["spot"]])
             for prop in shot.get("props", ()) for state in prop.get("states", [prop])
             if "worn_by" in state and state["spot"] != "eyes"}
    clock = Clock(episode)
    for prop in shot.get("props", ()):
        spec = props.get(prop["id"])
        grips = {hand: (grip.offset, tuple(math.radians(a) for a in grip.rotation_deg))
                 for hand, grip in spec.grip.items()} if spec else None
        vehicle = spec.vehicle if spec else None
        obj = objects[prop["id"]]
        eyes = {state["worn_by"]: ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0)) if accessories[prop["id"]]
                else eye_spot(characters[state["worn_by"]], rigs[state["worn_by"]], obj["cf_height_m"])
                for state in prop.get("states", [prop]) if state.get("spot") == "eyes"}
        stage_prop(obj, prop, marks, slots, rigs, start=start, hand_grips=grips, carriers=carriers,
                   spots={**spots, **{(handle, "eyes"): offset for handle, (offset, _) in eyes.items()}},
                   frames=shot["frames"], nose_deg=NOSE_HEADING[vehicle.nose] if vehicle else 0.0)
        mount_on_eyes(obj, prop, rigs, {handle: turn for handle, (_, turn) in eyes.items()}, start)
        if prop.get("vehicle") and "path" in prop:
            if vehicle is None:
                print(f"WARN vehicle {shot['id']}: {prop['id']} has no vehicle entry in extras.json, "
                      "so it slides along its path without rolling its wheels")
            else:
                drive_vehicle(objects[prop["id"]], prop, vehicle, marks,
                              lambda f: clock.at(shot["id"], f), fps)
    key_cables(scene, shot, objects, start)
    shot_camera(scene, shot, room, frame_window(aspect)[2:], start, rigs, characters, objects, shot.get("light", "day"),
                aspect)

    def apply_faces(scene, *_):
        local = mf(scene.frame_current) - start
        for character, keys in switches:
            key = plan.keyed(keys, max(0, local), "key")
            set_face(character, faces[key], faces.get(plan.blink_pair(key)))

    bpy.app.handlers.frame_change_pre.append(apply_faces)
    return {handle: head_parts(character) for handle, character in characters.items()}


def build(episode_path: Path, out: Path, *, shots=None, audio=None, frames=None, save_blend=False, size: str = FINAL,
          resume: bool = False, part: str | None = None) -> list[Path]:
    episode = load(episode_path)
    problems = validate(episode).problems
    if problems:
        raise ValueError("the episode does not validate:\n" + "\n".join(problems))
    clock = Clock(episode)
    style = zones.episode_style(episode)
    use_style(style)
    library = load_library()
    faces = load_faces()
    props = load_props()
    chosen = [clock.shots[shot_id] for shot_id in clock.order if not shots or shot_id in shots]
    reasons = plan.unbuildable(chosen, faces)
    if reasons:
        raise ValueError("cannot build these shots:\n" + "\n".join(reasons))
    picture = picture_key(episode)
    scale, pixels, file_format = render_scale(size), render_size(picture, size), preset(picture)["file_format"]
    canvas = preset(picture)["resolution"]
    framed = zones.framed_shots(out / "framing.json", canvas) if full_short(episode) else set()
    table = shot_todo(episode, clock, out / "frames", pixels, file_format, shots=shots, frames=frames, resume=resume)
    left = sum(len(todo) for _, todo, _ in table.values())
    check_render_space(out, left, pixels)
    rendered, framing = [], {}
    for shot_id, (wanted, todo, fingerprint) in table.items():
        shot = clock.shots[shot_id]
        start = clock.span(shot_id)[0]
        left -= len(todo)
        if part and not wanted:
            continue
        if resume and not todo and (not full_short(episode) or shot_id in framed):
            print(f"resume {shot_id}: {len(wanted)} frames already rendered")
            rendered += [frame_path(out / "frames", f, file_format) for f in wanted]
            continue
        bpy.ops.wm.read_factory_settings(use_empty=True)
        scene = bpy.context.scene
        heads = build_shot(scene, episode, shot, start, library=library, faces=faces, props=props,
                           episode_dir=episode_file(episode_path).parent)
        if full_short(episode):
            boxes, cut = head_boxes_cut(scene, scene.camera, heads, start, shot["frames"])
            framing[shot_id] = {"start": start, "frames": shot["frames"], "camera": shot["camera"], "heads": boxes,
                                "cut": cut, "shake": sorted(jolt_frames(shot, scene.render.fps))}
            for key, found in (("skip", unchecked_heads(shot, list(boxes))),
                               ("title_only", title_only_heads(shot, list(boxes)))):
                if found:
                    framing[shot_id][key] = found
            for line in zones.shot_lines(shot_id, framing[shot_id], style, canvas):
                print(f"WARN zones {line}")
            write_framing(out / "framing.json", canvas, frame_window(picture), {shot_id: framing[shot_id]})
        if save_blend:
            bpy.ops.wm.save_as_mainfile(filepath=str(out / f"{shot_id}.blend"))
        rendered += render_frames(scene, wanted, out / "frames", scale=scale, resume=resume, fingerprint=fingerprint,
                                  frames_after=left)
    if framing:
        print(f"framing: {out / 'framing.json'}")
    if part:
        print(f"part {part}: {len(rendered)} frames; the launcher writes the props and the contact sheet")
        return rendered
    if is_long(episode):
        print("long episode: write rbxlong.json with python -m cf.rbx props <episode> --kind long "
              f"--frames {out / 'frames'} [--audio mix.wav] --out <rbxlong.json>")
    else:
        try:
            write_props(episode, episode_file(episode_path).parent, out / "frames", audio, out / "rbxshort.json")
        except ValueError as e:
            print(f"rbxshort.json not written: {e}")
    if rendered:
        step = max(1, len(rendered) // 12)
        contact_sheet(rendered[::step], out / "contact-sheet.png", columns=4)
    return rendered


def main(argv):
    parser = argparse.ArgumentParser(description="Build and render cf-rbx-episode/1 shots.")
    parser.add_argument("episode", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--shots", default="", help="comma-separated shot ids (default: all)")
    parser.add_argument("--frames", type=frame_list, help="episode frames to render, e.g. 0-59 or 0,15,40-45")
    parser.add_argument("--audio", type=Path, help="WAV of the mix for rbxshort.json")
    parser.add_argument("--blend", action="store_true", help="also save each built shot as DIR/<shot>.blend")
    parser.add_argument("--size", choices=("final", "preview"), default=FINAL,
                        help="final (default): twice the canvas, 2160x3840 for a full Short; preview: 1080 for tests")
    parser.add_argument("--resume", action="store_true",
                        help="keep stills already whole at this size and recorded with the shot's fingerprint")
    parser.add_argument("--part", help="I/N: one process of a split render (python -m cf.rbx render --jobs N)")
    args = parser.parse_args(argv)
    if args.part and args.blend:
        parser.error("--blend with --part: the parts of a split render would save the same <shot>.blend")
    out = args.out.expanduser()
    out.mkdir(parents=True, exist_ok=True)
    paths = build(args.episode.expanduser(), out, shots={s for s in args.shots.split(",") if s},
                  audio=args.audio and args.audio.expanduser(), frames=args.frames, save_blend=args.blend,
                  size=args.size, resume=args.resume, part=args.part)
    print(f"{len(paths)} frames in {out / 'frames'}")


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
