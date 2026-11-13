# cf.toon: Cartoon episode schema, compiler and placement plan

`cf.toon` turns a Cartoon Script (`episode.json`, `cf-episode/1`) and its Rigs (`*.rig.json`, `cf-rig/1`) into the one file the Toon engine renders (`timeline.json`, `cf-toon-timeline/1`), and turns the engine's render index (`render-index.json`, `cf-toon-render-index/1`) into a Resolve placement plan per aspect (`plan-<aspect>.json`, `cf-toon-plan/1`) plus a `.srt`. Rules live in `formats/cartoon/STYLE.md`, values in `formats/cartoon/style.json` (`deadprint`, `canvases`, `pacing`, `render`); the code holds no colour and no absolute look value outside `style.json`: no px or u size or line weight, no opacity, mix, tint or shade strength, no type metric or text-box padding, no frame count. Shape stays in the drawing code and is described in the READMEs beside it: the hand and face glyphs with their own proportions and stroke weights, the alert icon, the burst's star, sparkle places and wedge angles, the peel, the rig shape kinds, ratios of a token, and the fit, seeding and easing constants. ADR 0016 has the architecture. `cf.toon.resolve_build` builds the plans in Resolve as versioned timelines and `cf.toon.verify` checks the render. Voice-over (`python -m cf.toon.vo`): `docs/toon-vo.md`.

## Conventions

- Time is integer frames at the episode `fps` (the style's `canvas.fps`, 30). No seconds anywhere, so nothing is rounded. `record_f` counts from the episode start (frame 0); `at_f` counts from the start of the owning Shot. Spans are `[start, end)`.
- Pixels are reference px of the aspect (`canvases.<preset>.reference_width`: 1080 for portrait, 1920 for landscape). Location coordinates are reference px of the stage plane at zoom 1. Rig sizes are in u (head height H = 100 u); y grows down; the Rig frame's origin is the feet contact point.
- Aspects: `9x16` (preset `portrait`) and `16x9` (preset `landscape`).
- Colours are token names in `episode.json`, Rigs and location files. `compile` resolves them to hex in `timeline.json`, except the scene-key fills `sky` and `haze` (below).
- Ids: episode, scene and Shot ids are slugs (`[a-z0-9-]+`). Derived ids: captions `<shot>.c<n>`, cards `<shot>.k<n>`, lines `<shot>.l<n>`, SFX `<shot>.sfx<n>`, music `m<n>`, transitions `t-<to shot>` (numbered from 1 in each Shot's list).

## Video folder layout

```
<video>/toon/episode.json          Script (cf-episode/1)
<video>/toon/rigs/*.rig.json       Rigs (cf-rig/1), paths relative to episode.json
<video>/toon/locations/*.json      location files ({size, palette, planes}), paths relative to episode.json
<video>/toon/timeline.json         python -m cf.toon compile
<video>/toon/clips/                render-toon.mjs output
<video>/toon/render-index.json     render-toon.mjs
<video>/toon/plan-<aspect>.json    python -m cf.toon plan
<video>/toon/<id>-<aspect>.srt     python -m cf.toon plan
<video>/toon/plan-<timeline>.json  python -m cf.toon build, one per timeline version
<video>/toon/build-<timeline>.json python -m cf.toon build: settings, steps, placements, read-back mismatches, error
<video>/toon/subtitles/<timeline>.srt  the .srt imported for that version
<video>/out/<timeline>.mp4         python -m cf.toon render
<video>/out/render-<timeline>.json python -m cf.toon render: job, check_only, render_check, fidelity, palette
```

`<timeline>` is the timeline name with dashes (`demo-9x16-b002`). `build` and `render` take the Video folder and refuse one inside the repo (`ToonDirs.of`), so no clip, plan or render lands in the repo; the repo demo is built with `--episode formats/cartoon/demo/episode.json` into `~/Movies/content-factory/videos/toon-demo/`.

The repo demo, `formats/cartoon/demo/`, uses the same layout without the `toon/` level; its `timeline.json` is committed and must equal a fresh compile (`tests/test_toon_compile.py`). Any change to `style.json` changes its `source_hash`: compile it again.

## CLI

```
python -m cf.toon validate <episode.json | video dir>
python -m cf.toon compile  <episode.json | video dir> [--out timeline.json]
python -m cf.toon plan     <video dir> --aspect 9x16|16x9 --timeline-name NAME [--project NAME] [--color-json FILE]
python -m cf.toon build    <video dir> [--episode PATH] [--aspect 9x16|16x9|both]
python -m cf.toon render   <video dir> --timeline NAME [--fix-loudness] [--check-only] [--debug]
python -m cf.toon look     rules|probe|luma|sheet|faces …
```

- `validate` prints one problem per line and `- WARN …` warnings; exit 1 on any problem, 2 when the file cannot be read.
- `compile` validates first (exit 1 with the problems, nothing written), then writes `timeline.json` next to `episode.json` (or `--out`) and prints its `source_hash`.
- `plan` reads `timeline.json` and `render-index.json` from `<video>/toon/` (or from `<video>/` when there is no `toon/`), writes `plan-<aspect>.json` and `<id>-<aspect>.srt` there. `--project` defaults to `cf-toon-<id>`. `--color-json` is a JSON object of project colour settings; without it the plan uses `plan.PROJECT_COLOR`, the S12 choice (non-managed YRGB, Rec.709 Gamma 2.4). The plan records the source in `project_color_source`. A missing or unreadable `timeline.json`, `render-index.json` or colour file, and a `PlanError` naming the index entry or caption at fault, print one line and exit 1.

- `build` compiles the episode (default `<video>/toon/episode.json`) to `<video>/toon/timeline.json`, runs `node overlays/render-toon.mjs --timeline … --out <video>/toon/clips --aspect <a|both> --preview`, then, holding the Resolve lock (`resolve_driver.resolve_lock()`: one Resolve job at a time, a flock on `$CF_RESOLVE_LOCK` or `/tmp/cf-resolve.lock` whatever `TMPDIR` says, re-entrant within one process; only `cf.toon` takes it, not `cf.build`, `cf.render` or the smoke tests), plans each aspect under the name `<id> <aspect> b<NNN>` in project `cf-toon-<id>`, places it and reads it back. One build has one number for all its aspects (`demo 9x16 b006` and `demo 16x9 b006`): one past the highest of every aspect's timeline names, `… FAILED` ones included, and of the `build-<id>-<aspect>-b<NNN>.json` reports in `<video>/toon/`, so a number is never reused. It never deletes or changes an existing timeline: a rebuild makes the next version. The order: project settings one key per call in `PROJECT_SETTINGS_ORDER`, read back (fps as a number); bins `<id> <bin>`; media into their bins; the timeline in `<id> timelines` with `timeline_settings` one key per call; tracks named; the version's own `.srt` appended first and alone; V1, V2 and V3 as one batch each; each caption still alone, trimmed to its duration; audio on A1–A3 (`mediaType 2`) with `AudioVolume` and fades read back; markers with custom data; the project saved. Before every append the current timeline must be the one being built (read back), else the build stops with one line; Resolve appends to whatever timeline the UI has current. The read-back compares item counts per track, each placement's start, end, source range (video clips) and file, track names, the sub-type of A1–A3 (`GetTrackSubType`, must be `stereo`), markers and subtitle cues with the plan; each difference names its placement or track. Every other timeline in the project is recorded before and after the build, also when the build fails: per track each item's start and end (from the timeline start), left offset, duration and file path, and each marker's frame, name and colour; any difference is a mismatch naming that timeline and the track, item or marker (the version being built and its `FAILED` name are skipped). When anything fails after the plan is written, the build stops: a timeline it created is renamed `<name> FAILED` (`Timeline.SetName`, read back; when that fails too, the error names both and the name stays), `build-<timeline>.json` gets `ok: false`, `error` (`after <step>: <type>: <message>`), `steps` (the steps done: `project_settings`, `media`, `timeline`, `timeline_settings`, `tracks`, `subtitles`, `video`, `stills`, `audio`, `markers`, `saved`) and `failed_timeline`, and one line names the timeline, the error and the report. `CF_TOON_FAIL_AFTER=<step>` fails a build right after that step, for tests and live checks only. Exit 1 on a mismatch, or with one line when compile, the engine render or Resolve fails.
- `render` renders a built timeline (`ResolveDriver.render_timeline`: `cf.render.preset_settings` plus `ExportSubtitle False`, never over an existing file) to `<video>/out/<timeline>.mp4`, then runs `cf.render_check` (silent when the plan has no audio), the SSIM fidelity against the engine preview on frames inside Shots (no transition, no frame next to a cut; mean ≥ 0.97 and 5th percentile ≥ 0.93) and the palette check (`verify.palette_samples`): on the Edit page, with the timeline made current and V2–V4 and the subtitle track disabled (read back), `Timeline.ExportFrame` of each Shot's middle frame inside `record_f + 1 .. record_f + dur_f − 2` against ffmpeg's decode of its picture clip. Every sample must be max ≤ 2 (mean recorded) and there must be at least one; a Shot under 3 frames is listed as skipped and never fails on its own. Each track then gets back the enable state it had, read back. It returns Resolve to the page and current timeline it found, read back, on any exit, a KeyboardInterrupt included (the first error still propagates); a restore that fails is reported together with the error it followed. It also writes a thumbnail sheet of the Shot middles, `<video>/out/<timeline>-sheet.png`. Before rendering it makes the timeline current and reads the enable state of every planned track (V1–V4, A1–A3); a disabled one stops the render with one line naming the track, before anything is rendered. `--check-only` checks a render made earlier: `<video>/out/<timeline>.mp4` must exist (else one line, exit 1); it runs the same track check, palette check, sheet, `render_check` and fidelity, never calls `render_timeline`, and rewrites the one `render-<timeline>.json` with `check_only: true`, carrying `job` and `status` over from the report already there (null when there is none; a full render writes `check_only: false`). A step that fails prints one line, `render <timeline>: <step>: <ExceptionType>: <message>`, and exits 1; the steps are `render` (connect, track check, Resolve render), `palette` (frame exports and sheet), `render_check` and `fidelity`. `--debug` lets the exception and its traceback through. Exit 1 when a check fails.
- `look` checks stills against the Deadprint rules (`cf.toon.look`); every subcommand takes `--json` for the full result, and `--style` (default `formats/cartoon/style.json`) where it reads colours. `look rules <png>… [--plate-only] [--key KEY]` fails a frame with any pixel exactly `#000000` or `#FFFFFF`, or with more spot inks than `color.spot_inks.total_max_per_shot` each over 0.15 % of the frame (within ΔE 0.03 in OKLab of the ink, or of the ink tinted by `--key`; `power:<cast ink>` for a power key); `--plate-only` is for a plate without actors or print (rendered with `debug {actors: false, fx: false}`) and also checks chroma: p95 of the world, leaving out the pixels near the key's tinted sky gradient, at most `world_chroma_max`, the sky's own p95 and the whole plate's p99.5 at most `sky_chroma_max` (each + 0.005). `look probe <png> --at X,Y --expect HEX|TOKEN [--tol N]` compares one pixel with a hex colour or a colour token (largest channel difference, default 2). `look luma <png> [--box X,Y,W,H]` prints the mean OKLab lightness of the frame or a box. `look sheet --pair OURS.png=REF.png … --out OUT` puts each pair side by side on one row, both at the smaller height, labelled with the file names. `look faces <boxes.json> <png> --out OUT` draws the engine's face boxes over a still of any size; `boxes.json` is the output of `node formats/cartoon/style-frames/tools/faces.mjs <timeline> <aspect> <record_f> <dur_f>` (`faceBoxes.ts`, reference px). Exit 1 when a `rules` or `probe` check fails, 2 when a file, box, pair or token cannot be read.

## `cf-rig/1`

```json
{
  "schema": "cf-rig/1", "id": "milo", "kind": "civilian", "height_H": 2.6,
  "palette": {"skin": "light", "hair": "brown", "costume": ["olive", "denim"], "cast_ink": null},
  "views": {"front": {
    "parts": [{"id": "body", "parent": null, "pivot": [0, -60], "z": 0, "dir": "up", "role": "torso",
               "shape": {"type": "capsule", "w": 110, "h": 108}, "fill": "costume.olive", "line": "outer"}],
    "face": {"part": "head", "eyes": [[-18, -50], [18, -50]], "eye_wh": [14, 26], "pupil_r": 4,
             "brow_y": -66, "brow_wh": [26, 6], "mouth": [0, -20], "mouth_scale": 1},
    "slots": {"hand_l": {"part": "arm_l", "at": [0, 84], "set": "hands", "style": "round", "size_u": 9, "fill": "skin"}},
    "face_box": [-50, -92, 100, 92]}},
  "contact": [82.5, 13.2],
  "cycles": {"walk": {"period_f": 16, "poses": ["stride_a", "idle", "stride_b", "idle"], "stride_u": 60}},
  "poses": {"idle": {"arm_l": {"rot": 6}}},
  "defaults": {"view": "front", "pose": "idle", "eyes": "half", "brows": "neutral", "mouth": "X", "hands": "open"}
}
```

- `kind`: `civilian | hero | threat | animal | prop`. `height_H` equals `character.heights_H[kind]` (threat: at least `threat_min`; animal: any value > 0). A `prop` has no `height_H` and no `face`, and its parts' lines are `prop` or `none` only.
- `palette`: `skin` from `character_palette.skin` names, `hair` from `character_palette.hair`, `costume` from `civilian_costume`, `cast_ink` from `color.cast_ink_names` or null. Tones marked `proposed` are warnings.
- Parts: `id`, `parent`, `pivot` `[x, y]` in the parent's frame (the root's in the Rig frame), `z`, `dir`, `shape`, `fill`, `line`, and optional `rot`, `shade`, `role`. Unique ids per view, one root, every parent exists, no cycles.
  - `dir` (required): `up | down | center`. The shape box spans y `[−h, 0]`, `[0, h]` or `[−h/2, h/2]` from the pivot, centred in x. `path` and `poly` ignore it.
  - `rot`: rest rotation in degrees; a pose's `rot` adds to it.
  - `shade` (0–2, default 1): how far the part's hard shadow is shifted (`character.shadow.offset_u × shade`); 0 is no shadow.
  - `role`: `head | torso`. Every view of a Rig other than a `prop` has exactly one `head`; at most one `torso` (the breathing target).
- Shapes: `capsule`, `bean`, `ellipse` (`w`, `h`), `rect` (`w`, `h`, optional corner `r`), `wedge` (`w` top, `w2` bottom, `h`), `poly` (`pts`, at least 3 `[x, y]`, corner radius `r` ≥ 0, default 0; compile writes it), `path` (`d` in u with absolute `M L H V C Q Z` only, so its box is the hull of its points and control points). Unknown top-level Rig keys are problems.
- `fill`: `skin`, `skin.shade`, `hair`, `costume.<name>` (listed in the palette), `cast` and `cast.dark` (both need `cast_ink`; `cast.dark` is mix(cast ink, Ink, `color.cast_dark_mix`)), `paper`, `paper_shade`, `ink`, `ink_soft`, `eye_white`. A lead (a Rig with `cast_ink`) wears only `cast`, `cast.dark`, `paper`, `ink`, `ink_soft`, skin, hair and `eye_white`.
- `line`: `outer` (2 u edge, in the silhouette the engine strokes at twice `line_u.outer`), `inner` (2 u edge, not in the silhouette), `prop` (3 u, never in the silhouette), `none`.
- `face` (every view unless `prop`), in the head part's frame: `part` (the `role: head` part), `eyes` (two `[x, y]` pill centres; one may be null in the `profile` view only), `eye_wh`, `pupil_r`, `brow_y`, `brow_wh`, `mouth` `[x, y]`, `mouth_scale` (0 < `mouth_scale` ≤ 1, so the widest mouth stays within `mouth_max_w_u`). The engine draws the eyes, brows and mouths of `character.sets` and `character.mouths`.
- `slots`: hands only, `{part, at, set: "hands", style: "round" | "block" (character.hand_styles), size_u > 0, fill}` with `fill` a rig fill token.
- `face_box` `[u, v, w, h]` in the head part's frame, so it follows poses: text never overlaps it.
- `contact` `[rx, ry]` u (optional, default `character.shadow.contact_u`): the contact shadow ellipse; `null` draws none.
- `cycles` `{name: {period_f, poses, stride_u}}`: poses in the Rig's `poses`, `period_f` a multiple of `steps.character × len(poses)`, `stride_u` ≥ 0 (u travelled per period).
- `poses`: per part only `rot`, `scale`, `dx`, `dy`, on parts that exist. `defaults` values are in their sets.
- Unit mapping (`cf.toon.rigcheck`, forward kinematics in rest pose per view, Rigs other than `prop`): 1 u is 1 location px at actor `scale` 1 and H = 100 u. The head, from the head part's top to the lowest point of the head part and its children (a jaw counts, hair or a hat above does not), is 100 u ± 8%; the head part's top sits `height_H × 100` u ± 3% above y 0; the lowest point of the `outer` parts is within 6 u of y 0 (the feet); `face_box` lies inside the head part's box ± 10 u. These checks run once the rest of the Rig is clean.

## `cf-episode/1`

Top level: `schema`, `id`, `title`, `format` (`cartoon`), `private`, `fps`, `aspects`, `cast` (`{id: {rig, name, voice}}`), `locations`, `scenes`, `music`, `record` (null or `{shot id: record_f}`), `slice` (null or a list of Shot ids). The demo `formats/cartoon/demo/episode.json` shows the common fields; `tests/fixtures/toon/full/` uses every optional one; its compiled `timeline.json` is committed for the engine tests and must equal a fresh compile.

- Location: an object, or a path (relative to `episode.json`) to a JSON file holding the same object. Keys: `size` `[w, h]`, optional `palette` `{name: "#RRGGBB"}`, `planes` `sky | far | mid | stage | fg`, each a list of `rect | ellipse | path` items. Items may carry `r` (corner radius ≥ 0), `opacity` (0–1) and `blur` (px ≥ 0). World fills: `sky`, `haze`, `paper`, `paper_shade`, `ink_soft`, `civilian.<name>`, `world.<palette name>`.
- World colour check: each palette colour an item uses, mixed toward the scene key's haze by its plane's `haze` and then toward the key's tint, has OKLCH chroma ≤ `color.world_chroma_max` (sky plane: `sky_chroma_max`) under every scene key that uses the location. Each `sky` stop of a scene key that a scene with a location uses, mixed toward the key's tint, has OKLCH chroma ≤ `sky_chroma_max` too. `#000000` and `#FFFFFF` are never palette colours.
- Scene: `id`, `location`, `key` (a `scene_keys` name), `register` (`flat | splash`), `shots`.
  - A `splash` scene draws a burst instead of a plate: `location` null. Its optional `rim_ink` is a semantic ink (default `splash.rim_ink`); the rim counts as a print spot ink in every Shot of the scene.
  - `key: "power"` needs `register: "splash"` and `tint_ink`, the id of a cast member with a cast ink; optional `tint` inside `scene_keys.power.tint_range` (default `default_tint`) and `key_deg` (default `scene_keys.power.key_deg`). `tint` and `key_deg` belong to the power key only.
  - The joke rule: the first Shot after a Splash scene enters with `cut` and sits in a `flat` scene; an episode never ends in Splash.
- Shot: `id`, `dur_f`, `transition_in`, `camera`, `actors`, `lines`, `captions`, `cards`, `sfx`, `beat` (null or `punchline`), `notes`.
- `transition_in.kind`: `cut | ink_wipe | panel_slide | halftone_dither | spot_flash`; `dur_f` defaults to `timing_f.ink_wipe` and `timing_f.flash`, and is required for `panel_slide` and `halftone_dither`; `chip` only on `panel_slide`; `ink` only and always on `spot_flash`: a semantic ink or `cast:<id>` of a cast member with a cast ink, counted as a spot ink of the Shot it cuts into. The first Shot cuts in.
- `camera.<aspect>`: `x`, `y` (the stage point at the frame centre), `zoom`, `move`: null or one of `push` (`at_f`, `dur_f`, `to_zoom`; `to_zoom / zoom − 1` within `timing_f.push_pct` %), `pan` (`at_f`, `dur_f`, `to_x`, `to_y`), `whip`, `snap_zoom`, `shake` (`at_f`; length from `timing_f`). One move per Shot per aspect, inside the Shot.
- `actors[]`: `cast`, `plane` (`stage`, or `mid`/`fg`; an `fg` actor is drawn as a lineless silhouette), `x`, `y` (feet), `view`, `pose`, `scale`, `flip` (bool, default false), `face` (`eyes`, `brows`, `mouth`, `gaze` from `character.sets.gaze`, `hands` from `character.sets.hands`, one value for both hands), `keys` (`[{at_f, pose?, x?, y?, view?, face?, flip?, move_f?, snap?}]`, sorted, inside the Shot; `move_f` int ≥ 0, default `timing_f.pose_move`; `snap` switches on the frame), `cycles` (`[{name, at_f, dur_f}]`, names in the Rig's `cycles`, sorted, not overlapping, inside the Shot).
- `lines[]`: `cast`, `text` (verbatim into the `.srt`), `at_f`, `dur_f`, `vo` (path relative to `episode.json`, or null: a warning, nothing on A1).
- `captions[]`: one chunk each: `text` (all caps), `key` (one of its words, on a slab; a word is a run of non-space characters with the non-alphanumeric characters at both ends removed, so `TOAST.` and `«ТОСТ»` match `TOAST` and `ТОСТ`, and `TOASTER` does not match `TOAST`), `ink` (a semantic ink), `at_f`, `dur_f`, `aspects` (default: all). A caption may run past its Shot, not past the episode end.
- `cards[]`: `kind` (`title | label | count | rule`), `header` (all caps), `body` (sentence case), `number`, `icon` (null or a `mg.card.icons` name; rule cards only), `chip` (rule and title cards), `foot` (rule cards), `ink` (semantic; cobalt and violet are `fill_only`), `at_f`, `dur_f`, `out` (`cut | peel`), `anchor` (`world | screen`), `x`, `y`. A card ends inside its Shot. A title header has 1 to `type.slam.max_words` words, at most `type.slam.max_chars_line[preset]` characters a line after the greedy break and `type.slam.max_lines` lines in every aspect; a label header 1 to `mg.card.label_max_words` words; `chip` and `foot` at most `mg.card.chip_max_chars` characters; a count `number` is an int or a string of digits and `,` `.` `:`.
- `sfx[]`: `file`, `at_f`, `db`. `music[]`: `file`, `record_f`, `dur_f`, `db`, `fade_in_f`, `fade_out_f`.
- Text normalisation (`schema.normalize_text`, used by `validate` and `compile`): caption `text` and `key`, card `header`, `body`, `chip` and `foot`, and line `text` become Unicode NFC; every Unicode space (tab, newline, NBSP, U+2000–U+200A, U+202F, U+205F, U+3000) becomes one plain space, runs collapse and the ends are stripped; U+200B–U+200D, U+2060 and U+FEFF are removed. `validate` checks the normalised text and warns for each field it changed; any other control or format character (Cc, Cf) is a problem. `compile` writes the normalised text.

Problems (`python -m cf.toon validate`; each has a fixture in `tests/fixtures/toon/bad/`):

1. schema, slug id, `format`, `fps` equal to the style's, known aspects;
2. unique scene and Shot ids, known scene key and register, the `power` conditions (`tint_ink`, `tint` range, power-only `tint` and `key_deg`), a Splash scene's null location and semantic `rim_ink`, the joke rule;
3. `dur_f > 0`; `record` frames never overlap the previous Shot; `slice` ids exist;
4. a camera for every aspect, at most one move, move parameters inside the timing tokens;
5. actors: known cast, view, pose, face and gaze values; boolean `flip` and `snap`; `move_f` ≥ 0; cycles known, sorted, apart and inside the Shot; an actor whose cast has a line starting in the Shot (not on `fg`) has `100 × scale × zoom / reference height ≥ character.speaking_head_min[preset]` in every aspect;
6. cast inks: distinct per cast member; per Shot at most `spot_inks.cast_max_per_shot` cast inks, `print_max_per_shot` semantic inks across captions, cards, the Splash rim and a flash ink, `total_max_per_shot` in all;
7. captions: 1 to `type.caption.max_words` words, at most `max_chars_line` per line after the greedy break, at most `max_lines`; all caps; key is a word (`schema.key_span`, the same rule compile uses); semantic ink; `timing_f.caption_hold <= dur_f <= 150` (`schema.STILL_MAX_F`, the limit `plan` also enforces); no two captions overlap in one aspect;
8. cards: known kind, `out`, anchor; header all caps and the header rules above; body not all caps; `icon`, `chip`, `foot` and `number` rules; semantic, not fill-only, ink; `dur_f >= timing_f.card_hold` over header and body words; ends inside its Shot; no two cards of one Shot overlap;
9. one text source at a time: no caption overlaps a card in the same aspect;
10. no `!` in any string; hype words (`tokens.HYPE_WORDS`, empty) are warnings; control or format characters left after normalisation;
11. known transitions, first Shot cut, `spot_flash` with an ink and at most once per `flash_min_gap_s`; a transition between two in-slice Shots needs them adjacent in record time (no `record` gap);
12. named `vo`, `sfx`, `music` and location files exist;
13. a `punchline` Shot lasts at least `timing_f.deadpan_hold_min` frames after its last line, caption or card (`deadpan_from_f`), with no camera move, actor key or cycle in that tail; a pose key moves for `anticipation + move_f + overshoot` frames (0 when `snap`), an `x` or `y` key moves from the previous key with that field (the engine interpolates linearly between them; the first one jumps from the actor's base value), and a view, flip or face key changes on its frame;
14. locations: item shapes, `r`, `opacity`, `blur`, world fills, palette hex values and the world colour check.

Warnings: Shot length outside `pacing.shot_s.<preset>` (descriptive, not a rule), null `vo`, proposed palette tones, normalised text, and cycle foot slide (on any stretch of a cycle between its x keys, the actor's x speed, tracked as the engine does, differs from `stride_u × scale / period_f` per frame by more than 20%). Not checked here: the card header's fit in its strip and the caption's pixel fit (the engine fits pixels and fails with the id), and face boxes against text (the engine places text against them).

## `cf-toon-timeline/1`

The only seam between Python and the engine; self-contained (Rigs and locations inlined, colours in hex), written as sorted, indented UTF-8 JSON with a trailing newline. `formats/cartoon/demo/timeline.json` is the reference.

- `episode`, `title`, `fps`, `handles_f` (15), `duration_f`.
- `style`: `version` (`deadprint.version`), `path` (repo-relative when inside the repo), `sha256` of the style file. The engine reads typography, layout and timing tokens from that file.
- `source_hash`: `sha256:` over the canonical document without `source_hash`. It covers the style through `style.sha256`.
- `aspects.<aspect>`: `width`, `height`, `reference_width`, `preset`.
- `rigs.<rig id>`: the Rig with every part `fill` and every hand slot `fill` in hex; each `face` gains `skin` and `skin_shade` (hex, for the eyelids and the nose).
- `locations.<id>`: `size` and `planes` (location files inlined, `palette` dropped), item fills in hex (`world.<name>` resolved through the palette); `sky` and `haze` stay as those tokens because one location serves several scene keys: the engine paints them from the Shot's `key.sky` (two stops, top to bottom) and `key.haze`.
- `shots[]` in record order: `id`, `scene`, `index`, `in_slice`, `record_f`, `dur_f`, `render_f` (`[-handles_f, dur_f + handles_f]`: composition frame 0 is Shot frame `-handles_f`), `location` (null in Splash), `key`, `register`, `camera` (per aspect, as in the episode), `actors`, `cards`, `has_cards`, `beat`, `deadpan_from_f` (the frame the punchline tail starts, null when the Shot is not a punchline), `notes`.
  - `key`: the `scene_keys` entry plus `name`. Power is `{name: "power", tint_ink, tint: [tint_ink, tint], halftone, key_deg}` (hex). Every Splash Shot's key adds `rim` (hex of the scene's `rim_ink`).
  - `actors[]`: `cast`, `rig`, `plane`, `x`, `y`, `view`, `pose`, `scale`, `flip`, `face` (Rig defaults filled in, `hands` from `defaults.hands`, `gaze` defaulting to the first `character.sets.gaze`), `keys` (as in the episode), `cycles`, `cast_ink` hex or null.
  - `cards[]`: `id`, `kind`, `header`, `body`, `number`, `icon`, `chip`, `foot`, `ink` hex, `at_f`, `dur_f`, `out`, `anchor`, `x`, `y`, `words`.
- `transitions[]`: `id`, `kind`, `from`, `to`, `cut_f`, `record_f = cut_f − floor(dur_f / 2)`, `dur_f`, `from_f` `[record_f, cut_f]`, `to_f` `[cut_f, record_f + dur_f]`, `ink` (hex on `spot_flash`, else null), `chip` (panel slide only). Compile fails when `handles_f < ceil(dur_f / 2)`; Shots that are not adjacent in record time already fail validation.
- `captions[]`: `id`, `shot`, `text`, `lines`, `words`, `key`, `key_span`, `ink` hex, `record_f`, `dur_f`, `aspects`. Text is normalised. `key_span` is `[start, end]`, code-point offsets into `text` (end exclusive) covering the key word without the punctuation around it: `text[start:end] == key`. The engine slices the slab by these offsets only.
- `lines[]`: `id`, `shot`, `cast`, `text`, `record_f`, `dur_f`, `vo` (absolute path or null). `sfx[]`: `id`, `shot`, `file`, `record_f`, `db`. `music[]`: `id`, `file`, `record_f`, `dur_f`, `db`, `fade_in_f`, `fade_out_f`. Media paths are absolute.
- `markers[]`: one per Shot: `offset_f`, `color` (`Red` for a punchline, else `Green`), `name`, `note` (the Shot's lines, else its notes), `custom` (`shot`, `scene`, `notes`).
- Every key of a Shot, Actor, Card, Caption and Transition is classified for the render-job hashes in `overlays/src/toon/hash-fields.json` (`tests/test_toon_compile.py::test_every_compiled_key_is_classified_for_hashing` and its TS half).

With `slice`, every Shot stays with its record time; Shots outside it have `in_slice: false`, and their captions, lines and SFX are dropped, as is any transition that touches them.

## `cf-toon-render-index/1`

Written by `overlays/render-toon.mjs` to the parent of its `--out` folder (`<video>/toon/render-index.json` for `--out <video>/toon/clips`): `schema`, `timeline` (absolute path), `source_hash` (the timeline's), `engine_hash`, `entries[]` sorted by id. Entry ids: `<shot>.picture.<aspect>` and `<shot>.cards.<aspect>` (`frames` = the `render_f` span), `<transition>.<aspect>` (`frames` = `dur_f`), `<caption>.<aspect>` (a PNG, `frames` 1), `preview.<aspect>`. Each has `kind`, `aspect`, `shot` (picture and cards), `transition` (transition clips), `caption` (caption stills), `file`, `frames`, `width`, `height`, `codec`, `alpha`, `hash`, `status` (`rendered | cached`).

The index is written only when the whole run succeeded; a run with any failed job leaves the old index as it was. A partial run (`--only`, one aspect) merges into the index already there (`renderIndex.ts` `mergeEntries`): an old entry is kept only when the old index has this schema and the same `timeline` path, its id is still a job of the current timeline (any aspect) with the same `hash`, and its `file` exists; a kept entry gets `status: "cached"`. Entries from this run replace old ones of the same id. `source_hash` and `engine_hash` at the top are always overwritten with the current ones.

## `cf-toon-plan/1`

`plan.plan_aspect(timeline, index, aspect, *, timeline_name, project, project_color, style, color_source)` reads nothing but the channel count of each audio file; `plan.srt_text(timeline, aspect)` gives the `.srt`.

- Header: `episode`, `aspect`, `project`, `timeline`, `source_hash`, `canvas` (`width`, `height`, `fps`), `project_settings` (`project_color` plus `timelineResolutionWidth`, `timelineResolutionHeight`, `timelineFrameRate` as strings, written in `plan.PROJECT_SETTINGS_ORDER`): the project canvas is the 9x16 one whenever the timeline has it, else its only aspect, in every aspect's plan, because a 16:9 plan must not move the project size under the 9:16 timelines; `timeline_settings` (`useCustomSettings '1'` and the aspect's width, height and fps, in `plan.TIMELINE_SETTINGS_ORDER`, on every timeline, so a later change of the project canvas, e.g. a 9x16 version added to a 16x9-only episode, never resizes an older version); `project_color_source`, `tracks` (V1 PICTURE, V2 TRANSITIONS, V3 CARDS, V4 CAPTIONS; A1 VO, A2 SFX, A3 MUSIC), `bins` (`<id> picture|cards|transitions|captions|audio|subtitles|timelines`).
- `placements[]`, sorted by track type, track index and record offset: `id`, `kind` (`picture | transition | cards | caption | vo | sfx | music`), `file`, `track_type`, `track_index`, `media_type` (1 video, 2 audio), `record_offset` (frames from the timeline start), `duration`, `src_start`, `src_end`, `still`, `volume_db`, `channel_db`, `fades`.
  - Picture on V1 for every in-slice Shot, `src_start = handles_f`, `src_end = handles_f + dur_f`; the cards clip on V3 with the same range, only for Shots with cards, never faded.
  - Transition clip on V2 at its `record_f` for `dur_f`, over the hard cut.
  - Caption still on V4, `still: true`, only in its aspects; the assembler trims it to `duration`, which is at most 150 frames (a PNG lays 150 frames, `docs/resolve-rules.md`).
  - VO on A1 for its line's span; SFX on A2 at `record_f` with `duration` and `src_end` null (the whole file); music on A3 with `volume_db` and `fades` `{"FadeIn", "FadeOut"}` in frames.
  - Every audio placement carries `channel_db`; `null` on video. Resolve lays a mono file on both channels of the stereo track at full level, 3 dB over its own loudness. SFX and music: −3.01 (`plan.MONO_ON_STEREO_DB`) for a mono file (the WAV header, else ffprobe for float or extensible WAVs and other formats), else 0.0. VO: always 0.0, because `cf.toon.vo` already levels each take for the stereo bus (−14 LUFS there, −17.01 for the mono file; `docs/toon-vo.md`). `volume_db` is the placement's `db` (none for VO) plus `channel_db`, `null` when both are zero, written as `AudioVolume` and read back; a file whose channels cannot be read is a `PlanError`.
- `markers[]`: `offset_f`, `color`, `name`, `note`, `custom_data` (the timeline marker's `custom` as sorted JSON).
- `srt`: `cues` (the line count; `build` writes the `.srt` itself, `plan` next to the plan). `render`: `video_kbps` (`render.bitrate_mbps`). The output path is `render`'s: `<video>/out/<timeline>.mp4`.
- A `PlanError` names the cause: a render index whose `source_hash` differs from the timeline's, a missing entry, a frame count other than the span, a size other than the aspect's canvas, a caption over 150 frames.

`.srt`: one cue per line in record order, `HH:MM:SS,mmm` with the milliseconds rounded half up from `frame × 1000 / fps`, text verbatim, a blank line between cues, UTF-8, a trailing newline.
