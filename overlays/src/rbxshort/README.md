# Roblox family assembler

Install the pinned overlay dependencies with `npm ci` in `overlays/`. The CLI uses Python 3 for the frozen insert tags in `cf.rbx.episode`, the `overlays/bounded.mjs` time-limit wrapper, and FFmpeg for the WAV mux. `CF_PYTHON` can point to the project venv.

Run these commands from the repository root.

```sh
node overlays/rbxshort.mjs render --props /path/to/props.json --out /path/to/renders --name pilot --master
node overlays/rbxshort.mjs stills --props /path/to/props.json --out /path/to/renders --frames title=0,phone=28
node overlays/rbxshort.mjs studio --props /path/to/props.json
```

`render` writes H.264/AAC MP4 in Rec.709. `--master` also writes a ProRes 422 HQ MOV with PCM audio. `--frames 0-89` limits the render to that inclusive range and muxes the corresponding WAV samples. Audio begins at episode frame 0. The assembler trims or pads it to picture length without changing mix gain. Pass `null` for a silent picture export.

`--canvas final|preview` (render and stills) reads `canvases.<canvas>.scale` from `formats/<format>/style.json` and passes it as Remotion `--scale`: every Roblox Format renders 2160×3840 on `final`, the default, and 1080×1920 on `preview` (`roblox-world` also keeps `test`) from the same 1080-unit layout. Remotion draws the page at that device scale, so the title, cards and bubbles are re-rasterised sharp, and frames Blender rendered at the final size (`python -m cf.rbx render --size final`) fill the picture pixel for pixel; 1080 frames under a final canvas are upscaled by the browser. `overlays/rbxlong.mjs` takes the same `--canvas` (3840×2160 final, 1920×1080 preview).

`stills` writes named lossless PNGs at episode frame offsets. All output commands refuse existing files. `studio` stages the same props and plays the WAV during playback.

## Props

```json
{
  "title": "POV: lil bro hides the last burger from big bro 💀",
  "layout": "full",
  "frames": "frames",
  "fps": 30,
  "inserts": [
    { "type": "phone_screen", "at": 18, "frames": 24, "text": "Last burger spotted", "image": "phone/burger.png" },
    { "type": "shatter_card", "at": 55, "frames": 18 },
    { "type": "day_night", "at": 90, "frames": 24 },
    { "type": "time_card", "at": 125, "frames": 30, "text": "5 minutes later" }
  ],
  "audio": "mix.wav"
}
```

- `layout` is `full` (the Format default) or `letterbox`; props without it render as `letterbox`, so older props re-render unchanged. `full` fills the 1080×1920 canvas with the PNGs (`style.json` `layout_full`) and draws the title over the picture in `layout_full.title_box` (`title_full`). `letterbox` draws the PNGs in the 1080×1290 window between black bands with the title on the top band (`layout`, `title`).
- `format` is `roblox-family` (the default) or `roblox-world`. `roblox-world` props carry `"title": null` (nothing is burned) and `bubbles`: `[{at, frames, shot, role, emoji, head}]`, `at` the episode frame, `frames` how long it shows (`episode.shown_frames`), `shot` its shot id, `role` the cast handle, `emoji` 1–3 emoji, `head` one head box `[x0, y0, x1, y1]` (1080×1920 units) or null per bubble frame, at least one box. `python -m cf.rbx props` writes them from `episode.json` bubbles, the narration clock and the render's `framing.json`. A bubble pops in over `bubble.pop_f` frames and out over the last `bubble.out_f`; it takes the side of the head (right, unless the right lacks room and the left has more) on its first head frame and keeps it, follows the mean of the head's last `bubble.smooth_f` positions, holds the last box while the head is off screen, stays inside `bubble.box` and points its tail at the top of the head (`layout.ts` `bubblePlace`). Bubbles are placed in pop order and never overlap by `bubble.gap_px`: a later bubble keeps its side unless the other side clashes with an earlier bubble on fewer frames, then moves vertically away from the earlier one inside `bubble.box`, which never moves. A bubble starting on the frame the previous bubble on its role in the same shot ends replaces it in place (never across a cut, so smoothing starts afresh in each shot): no pop-out, a quick swap pop from 0.85 over `bubble.out_f`, the same side and smoothing carried on, the side flipping only when it would hit another role's bubble on more frames than the other side (`bubblesPlace`; tokens from `formats/roblox-world/style.json` `bubble`). Props without `format` render as before.
- Paths resolve relative to the JSON file. The sequence is one directory of numbered PNGs with a shared prefix and consecutive numbers. The first file in numeric order is episode frame 0. Input sizes other than the layout's picture scale to fill it, preserving aspect.
- Use 30 or 60 fps: pass the episode's own fps, which wins over `style.json` `canvas.fps` (that value is only the Studio default). For an insert from `episode.json`, add the lengths of all preceding shots to its shot-local `at`. An insert covers `[at, at + frames)`. Later entries paint over earlier ones when spans overlap.
- Inserts cover the picture (the window in letterbox, the whole canvas in full). In full, the phone and the time card centre on `layout_full.frame_window`, the phone shrinks to `insert_full.phone_shrink` when its top would come within `insert_full.title_gap_px` of the title box, and the clouds span the full height.
- The phone accepts optional text and an optional local image. Shatter freezes the plate at `at` and breaks that image into shards. For the cloud wipe, cut the PNG sequence to the new time of day at `at + floor(frames / 2)`. Clouds cover the window on that frame.
- The title wraps to at most two rows and shrinks to fit the title box width (`title_full`) or, in letterbox, the band width (`title`). The font cache lives at `${CF_LOCAL_ROOT:-~/Movies/content-factory}/channels/roblox-family/assembler/fonts`. On the first run the CLI fetches the pinned OFL fonts listed in `font-sources.json` (variable Noto Sans from google/fonts, full Noto Color Emoji v2.047) and checks each against its sha256; a cached file that does not match stops the run. [Noto Sans](https://github.com/notofonts/latin-greek-cyrillic) · [Noto Color Emoji](https://github.com/googlefonts/noto-emoji)
- Colours, sizes and font files come from `formats/roblox-family/style.json`; no hex literal in this folder (`tokens.test.ts`).
- Each command bundles once into its temporary work folder, which is removed when it ends.

Run the lane's tests with `node --test overlays/src/rbxshort/*.test.*`.
