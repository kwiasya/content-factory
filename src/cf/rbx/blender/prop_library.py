"""Build the prop library ``props/manifest.json`` (cf-rbx-props/1) from ``cf.rbx.props.CATALOGUE``.

From the repository root, with the cast and actions built::

    PYTHONPATH=src blender -b --factory-startup --python-use-system-env --python-exit-code 1 \\
        --python src/cf/rbx/blender/prop_library.py -- [--downloads ~/Downloads] [--out DIR]

Each catalogue model is copied from the downloads folder to ``DIR/<id>/``, with its
credit from the glb. Its grips hold it upright under big_bro's fist in the idle clip:
GRIP_BELOW_M below the hand bone, GRIP_FORWARD_M ahead and GRIP_OUT_M to the outside.
"""

from __future__ import annotations

import argparse
import json
import math
import shutil
import sys
from pathlib import Path
from types import SimpleNamespace

import bpy
from mathutils import Vector

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from cf.rbx.actions import load_library
from cf.rbx.blender.actions import bind_action
from cf.rbx.blender.build import prop_object
from cf.rbx.blender.cast import append_character
from cf.rbx.blender.props import HAND_BONES
from cf.rbx.props import CATALOGUE, SCHEMA, glb_credit, load_props, props_path

GRIP_ROLE = "big_bro"
GRIP_CLIP = "idle"
GRIP_BELOW_M = 0.16
GRIP_FORWARD_M = 0.05
GRIP_OUT_M = 0.03


def grips(height: float) -> dict:
    """Per-hand grip in hand-bone space that keeps a model of this height upright below the fist."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    rig = bpy.data.objects[append_character(GRIP_ROLE).armature]
    library = load_library()
    bind_action(rig, library, library.resolve(clip=GRIP_CLIP))
    bpy.context.scene.frame_set(0)
    out = {}
    for hand, bone in HAND_BONES.items():
        turn = (rig.matrix_world @ rig.pose.bones[bone].matrix).to_3x3().normalized().inverted()
        side = GRIP_OUT_M if hand == "right" else -GRIP_OUT_M
        offset = turn @ Vector((side, GRIP_FORWARD_M, -GRIP_BELOW_M - height / 2))
        out[hand] = {"offset": [round(v, 3) for v in offset],
                     "rotation_deg": [round(math.degrees(a), 1) for a in turn.to_euler("XYZ")]}
    return out


def model_height(file: Path, size_m: float) -> float:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    root = prop_object(bpy.context.scene, "measure", SimpleNamespace(file=file, size_m=size_m))
    bpy.context.view_layer.update()
    tops = [(obj.matrix_world @ Vector(corner)).z for obj in root.children for corner in obj.bound_box]
    return max(tops) - root.matrix_world.translation.z


def build(downloads: Path, out: Path) -> Path:
    entries = []
    for prop_id, (name, size_m) in CATALOGUE.items():
        source = downloads / name
        target = out / prop_id / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        entries.append({"id": prop_id, "file": f"{prop_id}/{name}", "size_m": size_m,
                        "grip": grips(model_height(target, size_m)), **glb_credit(target)})
    manifest = out / "manifest.json"
    manifest.write_text(json.dumps({"schema": SCHEMA, "props": entries}, indent=2, ensure_ascii=False) + "\n",
                        encoding="utf-8")
    load_props(manifest)
    return manifest


def main(argv):
    parser = argparse.ArgumentParser(description="Build the Roblox family prop library.")
    parser.add_argument("--downloads", type=Path, default=Path.home() / "Downloads")
    parser.add_argument("--out", type=Path, default=props_path().parent)
    args = parser.parse_args(argv)
    print(build(args.downloads.expanduser(), args.out.expanduser()))


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
