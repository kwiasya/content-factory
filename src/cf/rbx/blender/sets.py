"""Room packages installed alongside the Roblox Family series assets."""

import json

from cf.rbx import series_root
from cf.rbx.timing import SET_MANIFESTS


def load_set(set_id: str) -> dict:
    return json.loads((series_root() / SET_MANIFESTS[set_id]).read_text(encoding="utf-8"))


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
