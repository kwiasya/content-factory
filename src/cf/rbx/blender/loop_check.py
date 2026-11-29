"""Report the seam of every looping clip in the Bacon Hair action library (``cf.rbx.loop_seam``).

Run in a fresh Blender process from the repository root:

    PYTHONPATH=src blender -b --factory-startup --python-use-system-env --python-exit-code 1 \\
        --python src/cf/rbx/blender/loop_check.py -- [--library DIR] [--only id,id] [--role big_bro]
        [--tol-deg 0.5] [--tol-m 0.001] [--root-motion BONE] [--out report.json]

Each loop clip is bound to the role's rig at its native frames (``actions.bind_action``) and its evaluated pose
bones are read in armature space at both ends of the seam. Aliases of one baked action are checked once. A line
per clip goes to stdout (``SEAM ok``, ``SEAM pop`` or ``SEAM hitch``); ``--out`` writes the whole report. Nothing in
the clips changes. Clips never move the root (``cf.rbx.actions``), so hips travel at the seam is a pop unless
``--root-motion`` names the bone.

The seam logic is ported from EL4CTEO/blender-skills ``skills/blender-animation/scripts/loop_check.py``
(MIT License, Copyright (c) 2026 EL4CTEO; the full notice is in ``cf/rbx/loop_seam.py``).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import bpy

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from cf.rbx.actions import load_library
from cf.rbx.loop_seam import TOL_DEG, TOL_M, check_seam, seam_frames

SHOWN = 5


def seam_report(rig, clip_id: str, frame_range, *, tol_deg: float = TOL_DEG, tol_m: float = TOL_M,
                root: str | None = None) -> dict:
    """The seam of one loop clip already bound to rig: check_seam over its evaluated armature-space pose."""
    f0, f1 = frame_range
    scene = bpy.context.scene
    samples = {}
    for f in seam_frames(f0, f1):
        scene.frame_set(f)
        evaluated = rig.evaluated_get(bpy.context.evaluated_depsgraph_get())
        samples[f] = {bone.name: (tuple(bone.matrix.to_quaternion()), tuple(bone.matrix.translation))
                      for bone in evaluated.pose.bones}
    carried = None
    if root is not None:
        carried = {root: {child.name for child in rig.pose.bones[root].children_recursive}}
    report = check_seam(samples, f0, f1, tol_deg=tol_deg, tol_m=tol_m, root=root, carried=carried)
    return {"id": clip_id, "action": rig.animation_data.action.name, "frames": [f0, f1], **report}


def summary_line(entry: dict) -> str:
    """One stdout line for a clip's seam."""
    kind = "pop" if entry["pops"] else "hitch" if entry["hitches"] else "ok"
    line = f"SEAM {kind} {entry['id']} {entry['frames'][0]}-{entry['frames'][1]}"
    if entry["pops"]:
        worst = entry["pops"][0]
        line += (f": {len(entry['pops'])} bones jump, worst {worst['bone']} "
                 f"{worst['rot_deg']} deg {worst['loc_m']} m")
    if entry["hitches"]:
        worst = entry["hitches"][0]
        kinds = sorted({h["kind"] for h in entry["hitches"]})
        line += (f"{';' if entry['pops'] else ':'} {len(entry['hitches'])} bones change speed ({'/'.join(kinds)}), "
                 f"worst {worst['bone']} {worst['deg_per_frame_in']} -> {worst['deg_per_frame_out']} deg/frame")
    return line


def check_library(library_dir: Path | None = None, *, only=None, role: str = "big_bro", tol_deg: float = TOL_DEG,
                  tol_m: float = TOL_M, root: str | None = None) -> list[dict]:
    from cf.rbx.blender.actions import bind_action
    from cf.rbx.blender.cast import append_character

    library = load_library(library_dir)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    rig = bpy.data.objects[append_character(role).armature]
    seen, entries = set(), []
    for spec in library.entries.values():
        if not spec.loop or (only and spec.id not in only) or spec.action in seen:
            continue
        seen.add(spec.action)
        bind_action(rig, library, spec)
        entries.append(seam_report(rig, spec.id, spec.frame_range, tol_deg=tol_deg, tol_m=tol_m, root=root))
    rig.animation_data.action = None
    return entries


def main(argv):
    parser = argparse.ArgumentParser(description="Report the loop seams of the action library.")
    parser.add_argument("--library", type=Path, help="library folder (default: the series actions folder)")
    parser.add_argument("--only", default="", help="comma-separated clip ids")
    parser.add_argument("--role", default="big_bro")
    parser.add_argument("--tol-deg", type=float, default=TOL_DEG)
    parser.add_argument("--tol-m", type=float, default=TOL_M)
    parser.add_argument("--root-motion", default=None, help="bone whose travel over the ground is ignored")
    parser.add_argument("--out", type=Path, help="write the whole report as JSON")
    args = parser.parse_args(argv)
    entries = check_library(args.library and args.library.expanduser(), only={i for i in args.only.split(",") if i},
                            role=args.role, tol_deg=args.tol_deg, tol_m=args.tol_m, root=args.root_motion)
    for entry in entries:
        print(summary_line(entry))
    bad = [e for e in entries if e["pops"] or e["hitches"]]
    print(f"seams: {len(entries)} loop clips, {len(entries) - len(bad)} clean, {len(bad)} with a pop or a hitch")
    if args.out:
        out = args.out.expanduser()
        out.parent.mkdir(parents=True, exist_ok=True)
        shown = [{**e, "pops": e["pops"][:SHOWN], "hitches": e["hitches"][:SHOWN],
                  "bones_popping": len(e["pops"]), "bones_hitching": len(e["hitches"])} for e in entries]
        out.write_text(json.dumps({"tol_deg": args.tol_deg, "tol_m": args.tol_m, "root_motion": args.root_motion,
                                   "clips": shown}, indent=2) + "\n", encoding="utf-8")
        print(f"report: {out}")


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
