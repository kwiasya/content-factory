"""Stage episode props on floor marks, furniture slots, floor positions or in a Roblox hand."""

from __future__ import annotations

from cf.rbx.episode import BONES, HANDS, PROP_PLACES

from .clock import bf

HAND_BONES = {hand: next(name for name in BONES if name.endswith(f":{hand.title()}Hand")) for hand in HANDS}
RIGHT_HAND = HAND_BONES["right"]
_GRIP = "cf_rbx_grip"


def room_anchors(room: dict):
    """Return the floor marks and slots of one house manifest room as name -> location."""
    marks = {name: tuple(entry["location"]) for name, entry in room.get("floor_marks", {}).items()}
    slots = {name: tuple(entry["location"]) for name, entry in room.get("slots", {}).items()}
    return marks, slots


def prop_states(prop: dict) -> list[dict]:
    """Expand a validated prop entry into frame-keyed states with every field filled in."""
    entries = prop["states"] if "states" in prop else [{"at": 0, **prop}]
    states = []
    for entry in entries:
        place = next(key for key in PROP_PLACES if key in entry)
        state = {"at": entry["at"], place: entry[place], "visible": entry.get("visible", True)}
        if place == "held_by":
            state["hand"] = entry.get("hand", "right")
        states.append(state)
    return states


def state_at(states: list[dict], local_f: int) -> dict:
    """Return the state that holds on a shot-local frame. States switch without a tween."""
    current = states[0]
    for state in states:
        if state["at"] > local_f:
            break
        current = state
    return current


def prop_anchor(placement: dict, marks, slots=None, *, floor_z: float = 0.0):
    """Resolve the world position of a mark, slot or explicit floor position."""
    if "slot" in placement:
        return tuple((slots or {})[placement["slot"]])
    if "mark" in placement:
        point = tuple(marks[placement["mark"]])
        if len(point) == 3:
            return point
    else:
        point = tuple(placement["pos"])
    x, y = point[:2]
    return x, y, floor_z


def fcurves(idb):
    """Every F-curve of an ID's active action (Blender 5 layered actions)."""
    action = idb.animation_data.action if idb.animation_data else None
    if action is None:
        return []
    return [curve for layer in action.layers for strip in layer.strips
            for bag in strip.channelbags for curve in bag.fcurves]


def hold_keys(idb) -> None:
    """Make every key of the ID's action CONSTANT, so each value switches on its frame.

    Blender 5.3's keyframe_insert ignores the new-key interpolation preference.
    """
    for curve in fcurves(idb):
        for point in curve.keyframe_points:
            point.interpolation = "CONSTANT"


def _grip(obj, rig, hand: str):
    from mathutils import Matrix

    bone = HAND_BONES[hand]
    if rig.type != "ARMATURE" or bone not in rig.pose.bones:
        raise ValueError(f"{rig.name}: a held prop requires a {bone} bone")
    name = f"{_GRIP} {rig.name} {hand}"
    constraint = obj.constraints.get(name)
    if constraint is None:
        constraint = obj.constraints.new("CHILD_OF")
        constraint.name = name
        constraint.target = rig
        constraint.subtarget = bone
        constraint.inverse_matrix = Matrix.Identity(4)
    return constraint


def stage_prop(obj, prop: dict, marks, slots, rigs, *, start: int = 0, floor_z: float = 0.0,
               grip_offset=(0.0, 0.0, 0.0), rotation=None, hand_grips=None):
    """Key a prop root through a shot's states, starting at episode frame start.

    Marks and slots map names to world XYZ (XY marks sit on floor_z); convert
    room coordinates first. Rigs map cast handles to armatures. A held prop
    follows the holder's hand bone at grip_offset, in bone space. Optional XYZ
    Euler rotation in radians is in bone space when held and world space
    otherwise. Hand grips, when given, map each hand to (offset, XYZ radians) in bone
    space and replace grip_offset and rotation: rotation is then keyed per state,
    zero when the prop is not held. The prop root is its bottom centre. Every key,
    Child Of influence included, is made CONSTANT, so each state switches on its frame.
    """
    states = prop_states(prop)
    if rotation is not None:
        obj.rotation_mode = "XYZ"
        obj.rotation_euler = rotation
    obj.parent = None
    grips = {}
    for state in states:
        if "held_by" in state:
            key = (state["held_by"], state["hand"])
            if key not in grips:
                grips[key] = _grip(obj, rigs[state["held_by"]], state["hand"])
    for state in states:
        frame = bf(start + state["at"])
        held = (state["held_by"], state["hand"]) if "held_by" in state else None
        for key, constraint in grips.items():
            constraint.influence = 1.0 if key == held else 0.0
            constraint.keyframe_insert(data_path="influence", frame=frame)
        if hand_grips is not None:
            offset, turn = hand_grips[held[1]] if held else (None, (0.0, 0.0, 0.0))
            obj.rotation_mode = "XYZ"
            obj.rotation_euler = turn
            obj.keyframe_insert(data_path="rotation_euler", frame=frame)
        else:
            offset = grip_offset
        obj.location = offset if held else prop_anchor(state, marks, slots, floor_z=floor_z)
        obj.keyframe_insert(data_path="location", frame=frame)
        key_hidden(obj, not state["visible"], frame)
    hold_keys(obj)
    return obj


def key_hidden(obj, hidden: bool, frame) -> None:
    """Key the prop root and every object under it hidden or shown from frame, CONSTANT."""
    for part in (obj, *obj.children_recursive):
        part.hide_render = part.hide_viewport = hidden
        part.keyframe_insert(data_path="hide_render", frame=frame)
        part.keyframe_insert(data_path="hide_viewport", frame=frame)
        hold_keys(part)


def hide_unlisted(objects, shot: dict, *, start: int = 0) -> None:
    """Hide, from the shot's first frame, every prop object the shot does not list.

    Objects map prop ids to their roots. Call before stage_prop for the shot,
    whose own keys then show the listed props.
    """
    listed = {prop["id"] for prop in shot.get("props", ())}
    for prop_id, obj in objects.items():
        if prop_id in listed:
            continue
        key_hidden(obj, True, bf(start))
