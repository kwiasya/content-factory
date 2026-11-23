"""Stage episode props on floor marks, furniture slots, floor positions, along a path, in one or two Roblox
hands, on another prop's carry point or on a body spot."""

from __future__ import annotations

import math

from cf.rbx.episode import BONES, HANDS, PROP_PLACES_V2

from .clock import bf

HAND_BONES = {hand: next(name for name in BONES if name.endswith(f":{hand.title()}Hand")) for hand in HANDS}
RIGHT_HAND = HAND_BONES["right"]
HIPS_BONE = next(name for name in BONES if name.endswith(":Hips"))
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
        place = next(key for key in PROP_PLACES_V2 if key in entry)
        state = {"at": entry["at"], place: entry[place], "visible": entry.get("visible", True)}
        if place == "held_by":
            state["hand"] = entry.get("hand", "right")
            if "with" in entry:
                state["with"] = dict(entry["with"])
        for key in ("spot", "rotation_deg"):
            if key in entry:
                state[key] = entry[key]
        states.append(state)
    return states


def held_props(shot: dict) -> set[str]:
    """Ids of the shot's props a cast member holds (held_by) at any frame."""
    return {prop["id"] for prop in shot.get("props", ())
            if any("held_by" in state for state in prop.get("states", [prop]))}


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


def _child_of(obj, name: str, target, subtarget: str = ""):
    from mathutils import Matrix

    constraint = obj.constraints.get(name)
    if constraint is None:
        constraint = obj.constraints.new("CHILD_OF")
        constraint.name = name
        constraint.target = target
        constraint.subtarget = subtarget
        constraint.inverse_matrix = Matrix.Identity(4)
    return constraint


def _bone(rig, bone: str, what: str):
    if rig.type != "ARMATURE" or bone not in rig.pose.bones:
        raise ValueError(f"{rig.name}: {what} requires a {bone} bone")
    return bone


def _grip(obj, rig, hand: str):
    return _child_of(obj, f"{_GRIP} {rig.name} {hand}", rig, _bone(rig, HAND_BONES[hand], "a held prop"))


def spot_offset(root, rig, point):
    """A body spot, given as (right, forward, up) metres in the cast root's space at role scale 1.0 on the
    rest pose, as an offset in the Hips bone's space, for a prop worn there."""
    import bpy
    from mathutils import Vector

    _bone(rig, HIPS_BONE, "a worn prop")
    position = rig.data.pose_position
    rig.data.pose_position = "REST"
    bpy.context.view_layer.update()
    hips = rig.matrix_world @ rig.pose.bones[HIPS_BONE].matrix
    offset = hips.inverted() @ (root.matrix_world @ Vector(point))
    rig.data.pose_position = position
    bpy.context.view_layer.update()
    return tuple(offset)


def _hands(state: dict) -> list[tuple[str, str]]:
    if state["hand"] == "both":
        return [(state["held_by"], "right"), (state["held_by"], "left")]
    hands = [(state["held_by"], state["hand"])]
    if "with" in state:
        hands.append((state["with"]["held_by"], state["with"]["hand"]))
    return hands


def _grip_point(obj, rig, hand: str, grip):
    """An empty on the hand at its grip, which a two-hand hold copies."""
    import bpy

    name = f"{obj.name} {_GRIP} {rig.name} {hand}"
    point = bpy.data.objects.get(name)
    if point is None:
        point = bpy.data.objects.new(name, None)
        for collection in obj.users_collection:
            collection.objects.link(point)
        _child_of(point, _GRIP, rig, _bone(rig, HAND_BONES[hand], "a held prop")).influence = 1.0
        point.location, point.rotation_euler = grip
    return point


def _two_hands(obj, rigs, hands, hand_grips):
    """Copy the first hand's grip, then move halfway to the second's, so the prop sits between the hands."""
    rest = ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0))
    first, second = (_grip_point(obj, rigs[handle], hand, (hand_grips or {}).get(hand, rest)) for handle, hand in hands)
    name = f"{_GRIP} two {first.name} {second.name}"
    pair = [obj.constraints.get(f"{name} a"), obj.constraints.get(f"{name} b")]
    if pair[0] is None:
        pair[0] = obj.constraints.new("COPY_TRANSFORMS")
        pair[0].name, pair[0].target = f"{name} a", first
        pair[1] = obj.constraints.new("COPY_LOCATION")
        pair[1].name, pair[1].target = f"{name} b", second
    return pair


def _turned_rest(obj, carry, turn):
    """Where a carried prop's root goes so that, turned by turn (XYZ radians), the model turns
    about its bounding-box centre and its new bottom centre rests on carry; carry itself for a
    root without meshes."""
    from mathutils import Euler, Vector

    corners = []
    for part in obj.children_recursive:
        if part.type != "MESH":
            continue
        local, up = part.matrix_parent_inverse @ part.matrix_basis, part.parent
        while up is not obj:
            local, up = up.matrix_parent_inverse @ up.matrix_basis @ local, up.parent
        corners += [local @ Vector(c) for c in part.bound_box]
    if not corners:
        return tuple(carry)
    turned = [Euler(turn, "XYZ").to_matrix() @ c for c in corners]
    middle = [(min(c[i] for c in turned) + max(c[i] for c in turned)) / 2 for i in range(2)]
    return (carry[0] - middle[0], carry[1] - middle[1], carry[2] - min(c.z for c in turned))


def _rotation(degrees) -> tuple[float, float, float]:
    return tuple(math.radians(a) for a in degrees)


def _key_path(obj, prop: dict, marks, frames: int, start: int, floor_z: float, nose_deg: float = 0.0) -> None:
    """Key the root on every frame of a floor prop's path; a vehicle faces its leg, then turns to facing,
    its nose nose_deg from the model's +Y."""
    from cf.rbx.plan import root_track

    track = root_track({k: prop[k] for k in ("mark", "pos", "path", "facing") if k in prop},
                       {name: {"location": point, "facing_deg": prop.get("facing", 0.0)}
                        for name, point in marks.items()}, frames)
    z = prop_anchor(prop, marks, floor_z=floor_z)[2]
    for f, (x, y, facing) in enumerate(track):
        obj.location = (x, y, z)
        obj.keyframe_insert(data_path="location", frame=bf(start + f))
        if prop.get("vehicle"):
            obj.rotation_euler = (0.0, 0.0, math.radians(facing - nose_deg))
            obj.keyframe_insert(data_path="rotation_euler", frame=bf(start + f))


def stage_prop(obj, prop: dict, marks, slots, rigs, *, start: int = 0, floor_z: float = 0.0,
               grip_offset=(0.0, 0.0, 0.0), rotation=None, hand_grips=None, carriers=None, spots=None,
               frames: int | None = None, nose_deg: float = 0.0):
    """Key a prop root through a shot's states, starting at episode frame start.

    Marks and slots map names to world XYZ (XY marks sit on floor_z); convert
    room coordinates first. Rigs map cast handles to armatures. A held prop
    follows the holder's hand bone at grip_offset, in bone space. Optional XYZ
    Euler rotation in radians is in bone space when held and world space
    otherwise. Hand grips, when given, map each hand to (offset, XYZ radians) in bone
    space and replace grip_offset and rotation: rotation is then keyed per state,
    zero when the prop is not held. Two hands (hand both, or with) copy the first
    hand's grip and sit halfway to the second's. Carriers map prop ids to (root,
    carry point in the root's space): an on state rides there, turned by its
    rotation_deg about the model's bounding-box centre with its new bottom on the carry point. Spots map (handle, spot) to an offset in the wearer's Hips bone
    space (spot_offset). A floor prop with facing turns to it, its nose nose_deg (a heading,
    as facing) from the model's +Y; with a path, the root
    is keyed on each of the shot's frames, and a vehicle faces the leg it drives
    (plan.root_track). The prop root is its bottom centre. Every key, Child Of
    influence included, is made CONSTANT, so each state switches on its frame.
    """
    states = prop_states(prop)
    carriers, spots = carriers or {}, spots or {}
    if rotation is not None:
        obj.rotation_mode = "XYZ"
        obj.rotation_euler = rotation
    obj.parent = None
    links = {}
    for state in states:
        if "held_by" in state:
            hands = _hands(state)
            if len(hands) == 1:
                links.setdefault(("hand", *hands[0]), [_grip(obj, rigs[hands[0][0]], hands[0][1])])
            else:
                links.setdefault(("two", *hands), _two_hands(obj, rigs, hands, hand_grips))
        elif "on" in state:
            links.setdefault(("on", state["on"]), [_child_of(obj, f"{_GRIP} on {state['on']}",
                                                             carriers[state["on"]][0])])
        elif "worn_by" in state:
            rig = rigs[state["worn_by"]]
            links.setdefault(("worn", state["worn_by"]), [_child_of(obj, f"{_GRIP} {rig.name} worn", rig,
                                                                    _bone(rig, HIPS_BONE, "a worn prop"))])
    pathed = "path" in prop and frames is not None
    for state in states:
        frame = bf(start + state["at"])
        if "held_by" in state:
            hands = _hands(state)
            link = ("hand", *hands[0]) if len(hands) == 1 else ("two", *hands)
        elif "on" in state:
            link = ("on", state["on"])
        elif "worn_by" in state:
            link = ("worn", state["worn_by"])
        else:
            link = None
        for key, constraints in links.items():
            for k, constraint in enumerate(constraints):
                constraint.influence = (0.5 if k else 1.0) if key == link else 0.0
                constraint.keyframe_insert(data_path="influence", frame=frame)
        turn = (0.0, 0.0, 0.0)
        if link and link[0] == "hand":
            offset, turn = hand_grips[link[2]] if hand_grips is not None else (grip_offset, rotation)
        elif link and link[0] == "on":
            offset = carriers[state["on"]][1] or (0.0, 0.0, 0.0)
            turn = _rotation(state.get("rotation_deg", (0, 0, 0)))
            if "rotation_deg" in state:
                offset = _turned_rest(obj, offset, turn)
        elif link and link[0] == "worn":
            offset = spots[(state["worn_by"], state["spot"])]
        elif link:
            offset = (0.0, 0.0, 0.0)
        else:
            offset = prop_anchor(state, marks, slots, floor_z=floor_z)
            turn = (0.0, 0.0, math.radians(prop["facing"] - nose_deg)) if "facing" in prop else turn
        if hand_grips is not None or link is None or link[0] != "hand":
            if turn is not None and not (pathed and link is None and prop.get("vehicle")):
                obj.rotation_mode = "XYZ"
                obj.rotation_euler = turn
                obj.keyframe_insert(data_path="rotation_euler", frame=frame)
        if not (pathed and link is None):
            obj.location = offset
            obj.keyframe_insert(data_path="location", frame=frame)
        key_hidden(obj, not state["visible"], frame)
    if pathed:
        _key_path(obj, prop, marks, frames, start, floor_z, nose_deg)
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
