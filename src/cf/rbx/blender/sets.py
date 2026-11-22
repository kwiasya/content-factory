"""Room packages installed alongside the Roblox Family series assets."""

import json

from cf.rbx import series_root
from cf.rbx.timing import SET_MANIFESTS


def load_set(set_id: str) -> dict:
    return json.loads((series_root() / SET_MANIFESTS[set_id]).read_text(encoding="utf-8"))


def practical_objects(spec: dict) -> list:
    """The room's practicals as objects. The manifest names them; an appended object renamed on a
    clash is found by its library name. Entries that are already objects pass through."""
    import bpy

    appended = {obj.library_weak_reference.id_name[2:]: obj for obj in bpy.data.objects
                if obj.library_weak_reference is not None}
    out = []
    for entry in spec.get("practicals", ()):
        if not isinstance(entry, str):
            out.append(entry)
            continue
        obj = appended.get(entry) or bpy.data.objects.get(entry)
        if obj is None:
            raise ValueError(f"practical {entry!r} is not in the appended room")
        out.append(obj)
    return out


def append_room(scene, set_id: str, room: str) -> dict:
    """Append the room's collection to a shot scene and return its manifest entry."""
    import bpy

    manifest = load_set(set_id)
    spec = manifest["rooms"][room]
    path = (series_root() / SET_MANIFESTS[set_id]).parent / manifest["blend"]
    with bpy.data.libraries.load(str(path), link=False) as (_, data):
        data.collections = [spec["collection"]]
        if "world" in spec:
            data.worlds = [spec["world"]]
    if "world" in spec:
        (scene.world,) = data.worlds
    (collection,) = data.collections
    scene.collection.children.link(collection)
    for layer in scene.view_layers:
        for child in layer.layer_collection.children[collection.name].children:
            if child.collection.name == spec["preview_lighting"]:
                child.exclude = True
    return spec
