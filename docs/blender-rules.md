# Working with Blender

Rules for every script that drives Blender 5.3 (the Roblox family engine `cf.rbx.blender`, other Blender plates). Each API fact below was checked in a headless Blender 5.3.0 run on 2026-11-29 unless it says otherwise. The 4.x to 5.x list comes from EL4CTEO/blender-skills (MIT): `skills/blender-core/references/api-changes-5x.md` and the Gotchas in `skills/blender-rendering/SKILL.md`.

## Running

Always a fresh background process, never the GUI Blender:

```
PYTHONPATH=src blender -b --factory-startup --python-use-system-env --python-exit-code 1 \
    --python <script.py> -- <args>
```

- `--factory-startup`: no user preferences, add-ons or startup file.
- `--python-use-system-env`: without it Blender's Python ignores `PYTHONPATH`, and `import cf` fails.
- `--python-exit-code 1`: without it, an uncaught exception still exits 0.
- Script arguments go after `--`. Scripts read them with `sys.argv[sys.argv.index("--") + 1:]`.
- The binary is `CF_BLENDER`, default `/Applications/Blender.app/Contents/MacOS/Blender`. `python -m cf.rbx render` builds this command for you.
- Each shot is built in a fresh file (`bpy.ops.wm.read_factory_settings(use_empty=True)`).
- Blender runs Python 3.13 and does not load user site-packages. Modules the repo `.venv` tests import (pure math, CLI, render helpers) import `bpy` inside functions, never at the top.

## Machine

- Count only our own background runs: up to 3 renders plus short tests (`docs/agents/rules.md`). A split render (`python -m cf.rbx render --jobs N`) takes N of them, with N at most 3.
- Never touch the GUI Blender, never wait on it, and never connect to its MCP port 9876.
- EEVEE needs a GPU even with `-b` (Metal on this Mac). On a machine without a GPU, use Cycles on the CPU or Workbench.
- In the background, the `gpu` module needs `gpu.init()` first (5.2). Without it, calls raise `SystemError`.

## Rendering

- The engine id is `BLENDER_EEVEE`. `BLENDER_EEVEE_NEXT` (4.2–4.5) raises `TypeError`, so do not add a fallback. The `engine` enum under-reports (it lists only `BLENDER_EEVEE`, but `CYCLES` and `BLENDER_WORKBENCH` work), so set other engines inside `try/except TypeError`.
- `scene.eevee.use_gtao` is gone. AO distance is `view_layer.eevee.ambient_occlusion_distance`.
- Samples: `scene.eevee.taa_render_samples`. The factory default is 64; the Roblox look uses `look.json` `samples`.
- Set `image_settings.media_type` (`IMAGE`, `MULTI_LAYER_IMAGE`, `VIDEO`) before `file_format`. `FFMPEG` with media type `IMAGE` raises `TypeError`. We render PNG or WebP stills and encode later, so a crash loses only one frame.
- WebP at quality 100 is lossless (VP8L).
- The factory view transform is AgX. The look sets `Standard` explicitly.
- `bpy.ops.render.render(write_still=True)` writes `render.filepath`. Without `write_still`, the image stays only in Render Result. `render_frames` writes each still into a temp folder and then replaces the target, so a failed frame keeps the earlier still.
- Final versus test size: look presets are in canvas pixels (1080 wide). `render_frames(scale=…)` raises `resolution_percentage` (range 1–32767) for the render only: `--size final` (the default) is ×2, so 2160×3840 for a full Short and 3840×2160 for a long, and `--size preview` is ×1. Framing, aim and zones read the scene resolution and ignore the percentage (`shots.canvas_px`), so they stay in canvas pixels at any render size. The assembler's `--canvas final` (Remotion scale 2, the default) then lays these frames 1:1 under text and cards drawn sharp at 2×.
- Resume and split: `use_placeholder` and `use_overwrite=False` only act on an animation render (`-a`). Our per-frame `write_still` stills skip finished frames in `render.todo_frames` instead. A frame counts as finished when it is whole (PNG through IEND, WebP RIFF size matching the file), at the expected size, and recorded in `frames/.fingerprints.json` with its shot's current fingerprint (`render.shot_fingerprint`: the look, the Format's picture tokens, the size, the episode and shot spec). A still with another or no record renders again, so a render made before fingerprints is redone in full on its first `--resume`.
- Do not regex the render log: its format changed in 5.0. Time and count in Python, and check the files on disk.
- Episode frames are 0-based and Blender frames are 1-based (`clock.bf`, `clock.mf`). The factory `frame_start` is 1.

## Compositor (5.0, 5.3)

- There is no `scene.node_tree` and no Composite node: the group output is the image.
- 5.3 has an effects stack: `scene.compositor_effects.new(name)` returns an effect with `node_group`, `enable_for_render` and `enable_for_preview`. Its group is a `CompositorNodeTree` with `allow_usage_in_scene_compositor_effect` set and an Image input and output socket (`look._compositor`). `scene.compositing_node_group` is the active effect's group.
- Node options are input sockets. For example, Glare has `Type`, `Quality`, `Threshold`, `Size` and `Strength`, and look.json bloom `size` and `mix` map to `Size` and `Strength`.
- File Output nodes use `directory`, `file_name` and `file_output_items`, not `base_path` or `file_slots`.

## Materials and nodes

- A new material already has a Principled BSDF and a Material Output. `use_nodes` is deprecated.
- Find nodes by type, never by name (names are localized): `next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED")`.
- Principled inputs use the 4.0 names: `Emission Color`, `Specular IOR Level`, `Subsurface Weight`. `Emission` and `Specular` are gone.
- Set transparency with `surface_render_method` (`DITHERED` / `BLENDED`) and shadows with the object's `visible_shadow`. `blend_method` still exists, but it is marked deprecated in favour of `surface_render_method`.
- Node group sockets come from `tree.interface.new_socket(name, in_out=…, socket_type=…)`.
- `mesh.use_auto_smooth` is gone (4.1). Use the Smooth by Angle modifier or `shade_smooth_by_angle`.

## Animation

- Actions are layered and slotted, and `action.fcurves` is gone. Iterate `action.layers → strips → channelbags → fcurves`, or call `bpy_extras.anim_utils.action_ensure_channelbag_for_slot`. To bind an action, set both `animation_data.action` and `animation_data.action_slot` (`actions._set_action`).
- `Bone.select` is gone. Use `pose_bone.select` or the edit bone's.
- A looping clip repeats its first pose on its last frame. `src/cf/rbx/blender/loop_check.py` reports each loop's seam: a pop (pose jump, 0.5° / 1 mm), a kink or a dip (speed change). The library build prints a `WARN SEAM` line for each bad seam.

## When unsure

Read the truth from the running version, not from memory: `T.bl_rna.properties.keys()`, `prop.enum_items`, `dir(obj)`. Probe in a throwaway `-b --factory-startup` run, never in the GUI Blender.
