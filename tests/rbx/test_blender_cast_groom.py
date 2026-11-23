"""Run this same file inside factory-startup Blender to read each role's head material chain."""

import json
import os
import subprocess
import sys
from pathlib import Path


def _chains(out):
    import bpy
    from cf.rbx.blender.cast import FACE_NODE, build_character

    chains = {}
    for role in ("dad", "big_bro"):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        character = build_character(role)
        tree = bpy.data.objects[character.head].data.materials[0].node_tree
        face = tree.nodes[FACE_NODE]
        mix = next(link.to_node for link in face.outputs["Color"].links)
        under = [link.from_node for link in mix.inputs[1].links]
        chain = {"under": None}
        if under:
            groom = next(link.from_node for link in under[0].inputs[2].links)
            chain = {"under": Path(groom.image.filepath).name, "label": groom.label,
                     "skin": list(under[0].inputs[1].default_value)}
        chains[role] = chain
    Path(out).write_text(json.dumps(chains))


def test_dad_s_face_decals_draw_over_his_groom_and_the_brothers_have_none(tmp_path):
    import pytest

    blender = Path(os.environ.get("CF_BLENDER", "/Applications/Blender.app/Contents/MacOS/Blender"))
    if not blender.is_file():
        pytest.skip("Blender is not installed")
    out = tmp_path / "chains.json"
    run = subprocess.run(
        [str(blender), "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code", "1",
         "--python", __file__, "--", str(out)],
        capture_output=True, text=True, timeout=600,
    )
    assert run.returncode == 0, run.stderr[-2000:]
    chains = json.loads(out.read_text())
    assert chains["dad"]["under"] == "groom.png" and chains["dad"]["label"] == "Groom"
    assert chains["big_bro"] == {"under": None}


if __name__ == "__main__":
    _chains(sys.argv[-1])
