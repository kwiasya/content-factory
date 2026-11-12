# cf.toon: Cartoon episode schema, compiler and placement plan

`cf.toon` turns a Cartoon Script (`episode.json`, `cf-episode/1`) and its Rigs (`*.rig.json`, `cf-rig/1`) into the one file the Toon engine renders (`timeline.json`, `cf-toon-timeline/1`), and turns the engine's render index (`render-index.json`, `cf-toon-render-index/1`) into a Resolve placement plan per aspect (`plan-<aspect>.json`, `cf-toon-plan/1`) plus a `.srt`. Rules live in `formats/cartoon/STYLE.md`, values in `formats/cartoon/style.json` (`deadprint`, `canvases`, `pacing`, `render`); the code holds no colour, size or timing of its own. ADR 0016 has the architecture. `cf.toon.resolve_build` builds the plans in Resolve as versioned timelines and `cf.toon.verify` checks the render. Voice-over (`python -m cf.toon.vo`): `docs/toon-vo.md`.

## Conventions

- Time is integer frames at the episode `fps` (the style's `canvas.fps`, 30). No seconds anywhere, so nothing is rounded. `record_f` counts from the episode start (frame 0); `at_f` counts from the start of the owning Shot. Spans are `[start, end)`.
- Pixels are reference px of the aspect (`canvases.<preset>.reference_width`: 1080 for portrait, 1920 for landscape). Location coordinates are reference px of the stage plane at zoom 1. Rig sizes are in u (head height H = 100 u); y grows down; a Rig's root pivot is its feet contact point.
- Aspects: `9x16` (preset `portrait`) and `16x9` (preset `landscape`).
- Colours are token names in `episode.json` and Rigs. `compile` resolves them to hex in `timeline.json`, except the scene-key fills `sky` and `haze` (below).
- Ids: episode, scene and Shot ids are slugs (`[a-z0-9-]+`). Derived ids: captions `<shot>.c<n>`, cards `<shot>.k<n>`, lines `<shot>.l<n>`, SFX `<shot>.sfx<n>`, music `m<n>`, transitions `t-<to shot>` (numbered from 1 in each Shot's list).

## Video folder layout

```
<video>/toon/episode.json          Script (cf-episode/1)
<video>/toon/rigs/*.rig.json       Rigs (cf-rig/1), paths relative to episode.json
<video>/toon/timeline.json         python -m cf.toon compile
<video>/toon/clips/                render-toon.mjs output
<video>/toon/render-index.json     render-toon.mjs
<video>/toon/plan-<aspect>.json    python -m cf.toon plan
<video>/toon/<id>-<aspect>.srt     python -m cf.toon plan
<video>/toon/plan-<timeline>.json  python -m cf.toon build, one per timeline version
<video>/toon/build-<timeline>.json python -m cf.toon build: settings, placements, read-back mismatches
<video>/toon/subtitles/<timeline>.srt  the .srt imported for that version
<video>/out/<timeline>.mp4         python -m cf.toon render
<video>/out/render-<timeline>.json python -m cf.toon render: job, render_check, fidelity, palette
```

`<timeline>` is the timeline name with dashes (`demo-9x16-b002`). `build` and `render` take the Video folder and refuse one inside the repo (`ToonDirs.of`), so no clip, plan or render lands in the repo; the repo demo is built with `--episode formats/cartoon/demo/episode.json` into `~/Movies/content-factory/videos/toon-demo/`.

The repo demo, `formats/cartoon/demo/`, uses the same layout without the `toon/` level; its `timeline.json` is committed and must equal a fresh compile (`tests/test_toon_compile.py`). Any change to `style.json` changes its `source_hash`: compile it again.

## CLI

```
python -m cf.toon validate <episode.json | video dir>
python -m cf.toon compile  <episode.json | video dir> [--out timeline.json]
python -m cf.toon plan     <video dir> --aspect 9x16|16x9 --timeline-name NAME [--project NAME] [--color-json FILE]
python -m cf.toon build    <video dir> [--episode PATH] [--aspect 9x16|16x9|both]
python -m cf.toon render   <video dir> --timeline NAME [--fix-loudness]
```

- `validate` prints one problem per line and `- WARN …` warnings; exit 1 on any problem, 2 when the file cannot be read.
- `compile` validates first (exit 1 with the problems, nothing written), then writes `timeline.json` next to `episode.json` (or `--out`) and prints its `source_hash`.
- `plan` reads `timeline.json` and `render-index.json` from `<video>/toon/` (or from `<video>/` when there is no `toon/`), writes `plan-<aspect>.json` and `<id>-<aspect>.srt` there. `--project` defaults to `cf-toon-<id>`. `--color-json` is a JSON object of project colour settings; without it the plan uses `plan.PROJECT_COLOR`, the S12 choice (non-managed YRGB, Rec.709 Gamma 2.4). The plan records the source in `project_color_source`. A missing or unreadable `timeline.json`, `render-index.json` or colour file, and a `PlanError` naming the index entry or caption at fault, print one line and exit 1.

- `build` compiles the episode (default `<video>/toon/episode.json`) to `<video>/toon/timeline.json`, runs `node overlays/render-toon.mjs --timeline … --out <video>/toon/clips --aspect <a|both> --preview`, then, holding the Resolve lock (`resolve_driver.resolve_lock()`, one Resolve job at a time), plans each aspect under the next free name `<id> <aspect> b<NNN>` in project `cf-toon-<id>`, places it and reads it back. It never deletes or changes an existing timeline: a rebuild makes the next version. The order: project settings one key per call in `PROJECT_SETTINGS_ORDER`, read back (fps as a number); bins `<id> <bin>`; media into their bins; the timeline in `<id> timelines` with `timeline_settings` one key per call; tracks named; the version's own `.srt` appended first and alone; V1, V2 and V3 as one batch each; each caption still alone, trimmed to its duration; audio on A1–A3 (`mediaType 2`) with `AudioVolume` and fades read back; markers with custom data; the project saved. Before every append the current timeline must be the one being built (read back), else the build stops with one line; Resolve appends to whatever timeline the UI has current. The read-back compares item counts per track, each placement's start, end, source range (video clips) and file, track names, markers and subtitle cues with the plan; each difference names its placement. Item counts per track and marker counts of every other timeline in the project are taken before and after the build; any change is a mismatch naming that timeline. Exit 1 on a mismatch, or with one line when compile, the engine render or Resolve fails.
- `render` renders a built timeline (`ResolveDriver.render_timeline`: `cf.render.preset_settings` plus `ExportSubtitle False`, never over an existing file) to `<video>/out/<timeline>.mp4`, then runs `cf.render_check` (silent when the plan has no audio), the SSIM fidelity against the engine preview on frames inside Shots (no transition, no frame next to a cut; mean ≥ 0.97 and 5th percentile ≥ 0.93) and the palette check (`verify.palette_samples`): on the Edit page, with the timeline made current and V2–V4 and the subtitle track disabled (read back), `Timeline.ExportFrame` of each Shot's middle frame inside `record_f + 1 .. record_f + dur_f − 2` against ffmpeg's decode of its picture clip. Every sample must be max ≤ 2 (mean recorded) and there must be at least one; a Shot under 3 frames is listed as skipped and never fails on its own. Each track then gets back the enable state it had, read back. It returns Resolve to the page and current timeline it found, read back; a restore that fails is reported together with the error it followed. It also writes a thumbnail sheet of the Shot middles, `<video>/out/<timeline>-sheet.png`. Exit 1 when a check fails.

## `cf-rig/1`

```json
{
  "schema": "cf-rig/1", "id": "milo", "kind": "civilian", "height_H": 2.6,
  "palette": {"skin": "light", "hair": "brown", "costume": ["olive", "denim"], "cast_ink": null},
  "views": {"front": {
    "parts": [{"id": "body", "parent": null, "pivot": [0, -60], "z": 0,
               "shape": {"type": "capsule", "w": 110, "h": 108}, "fill": "costume.olive", "line": "outer"}],
    "slots": {"eyes": {"part": "head", "at": [0, -50], "set": "eyes"}},
    "face_box": [-50, -260, 100, 92]}},
  "poses": {"idle": {"arm_l": {"rot": 6}}},
  "defaults": {"view": "front", "pose": "idle", "eyes": "half", "brows": "neutral", "mouth": "X", "hands": "open"}
}
```

- `kind`: `civilian | hero | threat`; `height_H` equals `character.heights_H[kind]` (threat: at least `threat_min`).
- `palette`: `skin` from `character_palette.skin` names, `hair` from `character_palette.hair`, `costume` from `civilian_costume`, `cast_ink` from `color.cast_ink_names` or null. Tones marked `proposed` are warnings.
- Shapes: `capsule`, `bean`, `rect`, `ellipse` (`w`, `h`), `wedge` (`w` top, `w2` bottom, `h`), `path` (`d` in u). Shapes may carry extra keys; unknown top-level Rig keys are problems.
- `fill`: `skin`, `skin.shade`, `hair`, `costume.<name>` (listed in the palette), `cast` (needs `cast_ink`), `paper`, `paper_shade`, `ink`, `ink_soft`, `eye_white`. A lead (a Rig with `cast_ink`) wears only `cast`, `paper`, `ink`, `ink_soft`, skin, hair and `eye_white`.
- `line`: `outer | inner | prop | none` (`character.line_u`).
- Parts: unique ids per view, one root, every parent exists, no cycles. Slot sets: `eyes`, `brows`, `hands` (`character.sets`) and `mouths` (`mouths.lip_sync` + `mouths.acting`); the engine draws the set entries, the schema checks names only.
- `poses`: per part only `rot`, `scale`, `dx`, `dy`, on parts that exist. `defaults` values are in their sets.
- `face_box` `[u, v, w, h]` relative to the root pivot: text never overlaps it.

## `cf-episode/1`

Top level: `schema`, `id`, `title`, `format` (`cartoon`), `private`, `fps`, `aspects`, `cast` (`{id: {rig, name, voice}}`), `locations`, `scenes`, `music`, `record` (null or `{shot id: record_f}`), `slice` (null or a list of Shot ids). The demo `formats/cartoon/demo/episode.json` shows every field.

- Location: `size` `[w, h]`, `planes` `sky | far | mid | stage | fg`, each a list of `rect | ellipse | path` shapes. World fills: `sky`, `haze`, `paper`, `paper_shade`, `ink_soft`, `civilian.<name>`.
- Scene: `id`, `location`, `key` (a `scene_keys` name), `register` (`flat | splash`), `shots`. `key: "power"` needs `register: "splash"` and `tint_ink`, the id of a cast member with a cast ink.
- Shot: `id`, `dur_f`, `transition_in`, `camera`, `actors`, `lines`, `captions`, `cards`, `sfx`, `beat` (null or `punchline`), `notes`.
- `transition_in.kind`: `cut | ink_wipe | panel_slide | halftone_dither | spot_flash`; `dur_f` defaults to `timing_f.ink_wipe` and `timing_f.flash`, and is required for `panel_slide` and `halftone_dither`; `chip` only on `panel_slide`. The first Shot cuts in.
- `camera.<aspect>`: `x`, `y` (the stage point at the frame centre), `zoom`, `move`: null or one of `push` (`at_f`, `dur_f`, `to_zoom`; `to_zoom / zoom − 1` within `timing_f.push_pct` %), `pan` (`at_f`, `dur_f`, `to_x`, `to_y`), `whip`, `snap_zoom`, `shake` (`at_f`; length from `timing_f`). One move per Shot per aspect, inside the Shot.
- `actors[]`: `cast`, `plane` (`stage`, or `mid`/`fg`), `x`, `y` (feet), `view`, `pose`, `scale`, `face` (`eyes`, `brows`, `mouth`), `keys` (`[{at_f, pose?, x?, y?, view?, face?}]`, sorted, inside the Shot).
- `lines[]`: `cast`, `text` (verbatim into the `.srt`), `at_f`, `dur_f`, `vo` (path relative to `episode.json`, or null: a warning, nothing on A1).
- `captions[]`: one chunk each: `text` (all caps), `key` (one of its words, on a slab; a word is a run of non-space characters with the non-alphanumeric characters at both ends removed, so `TOAST.` and `«ТОСТ»` match `TOAST` and `ТОСТ`, and `TOASTER` does not match `TOAST`), `ink` (a semantic ink), `at_f`, `dur_f`, `aspects` (default: all). A caption may run past its Shot, not past the episode end.
- `cards[]`: `kind` (`title | label | count | rule`), `header`, `body` (sentence case), `number`, `ink` (semantic; cobalt and violet are `fill_only`), `at_f`, `dur_f`, `out` (`cut | peel`), `anchor` (`world | screen`), `x`, `y`. A card ends inside its Shot.
- `sfx[]`: `file`, `at_f`, `db`. `music[]`: `file`, `record_f`, `dur_f`, `db`, `fade_in_f`, `fade_out_f`.

Problems (`python -m cf.toon validate`; each has a fixture in `tests/fixtures/toon/bad/`):

1. schema, slug id, `format`, `fps` equal to the style's, known aspects;
2. unique scene and Shot ids, known scene key and register, the `power` conditions;
3. `dur_f > 0`; `record` frames never overlap the previous Shot; `slice` ids exist;
4. a camera for every aspect, at most one move, move parameters inside the timing tokens;
5. actors: known cast, view, pose and face values;
6. cast inks: distinct per cast member; per Shot at most `spot_inks.cast_max_per_shot` cast inks, `print_max_per_shot` semantic inks across captions and cards, `total_max_per_shot` in all;
7. captions: 1 to `type.caption.max_words` words, at most `max_chars_line` per line after the greedy break, at most `max_lines`; all caps; key is a word (`schema.key_span`, the same rule compile uses); semantic ink; `timing_f.caption_hold <= dur_f <= 150` (`schema.STILL_MAX_F`, the limit `plan` also enforces); no two captions overlap in one aspect;
8. cards: known kind, `out`, anchor; body not all caps; semantic, not fill-only, ink; `dur_f >= timing_f.card_hold` over header and body words; ends inside its Shot; no two cards of one Shot overlap;
9. one text source at a time: no caption overlaps a card in the same aspect;
10. no `!` in any string; hype words (`tokens.HYPE_WORDS`, empty) are warnings;
11. known transitions, first Shot cut, `spot_flash` at most once per `flash_min_gap_s`; a transition between two in-slice Shots needs them adjacent in record time (no `record` gap);
12. named `vo`, `sfx` and `music` files exist;
13. a `punchline` Shot lasts at least `timing_f.deadpan_hold_min` frames after its last line, caption or card, with no camera move in that tail.

Warnings: Shot length outside `pacing.shot_s.<preset>` (descriptive, not a rule), null `vo`, proposed palette tones. Not checked here: the card header's fit in its strip and the caption's pixel fit (the engine fits pixels and fails with the id), face boxes against text and the speaking-head size (a later style check).

## `cf-toon-timeline/1`

The only seam between Python and the engine; self-contained (Rigs and locations inlined, colours in hex), written as sorted, indented UTF-8 JSON with a trailing newline. `formats/cartoon/demo/timeline.json` is the reference.

- `episode`, `title`, `fps`, `handles_f` (15), `duration_f`.
- `style`: `version` (`deadprint.version`), `path` (repo-relative when inside the repo), `sha256` of the style file. The engine reads typography, layout and timing tokens from that file.
- `source_hash`: `sha256:` over the canonical document without `source_hash`. It covers the style through `style.sha256`.
- `aspects.<aspect>`: `width`, `height`, `reference_width`, `preset`.
- `rigs.<rig id>`: the Rig with every part `fill` in hex.
- `locations.<id>`: shapes with hex fills; `sky` and `haze` stay as those tokens because one location serves several scene keys: the engine paints them from the Shot's `key.sky` (two stops, top to bottom) and `key.haze`.
- `shots[]` in record order: `id`, `scene`, `index`, `in_slice`, `record_f`, `dur_f`, `render_f` (`[-handles_f, dur_f + handles_f]`: composition frame 0 is Shot frame `-handles_f`), `location`, `key` (the `scene_keys` entry plus `name`; `power` adds `tint_ink` in hex), `register`, `camera` (per aspect, as in the episode), `actors` (`cast`, `rig`, `plane`, `x`, `y`, `view`, `pose`, `scale`, `face` with Rig defaults filled in, `keys`, `cast_ink` hex or null), `cards` (`id`, `kind`, `header`, `body`, `number`, `ink` hex, `at_f`, `dur_f`, `out`, `anchor`, `x`, `y`, `words`), `has_cards`, `beat`, `notes`.
- `transitions[]`: `id`, `kind`, `from`, `to`, `cut_f`, `record_f = cut_f − floor(dur_f / 2)`, `dur_f`, `from_f` `[record_f, cut_f]`, `to_f` `[cut_f, record_f + dur_f]`, `chip` (panel slide only). Compile fails when `handles_f < ceil(dur_f / 2)`; Shots that are not adjacent in record time already fail validation.
- `captions[]`: `id`, `shot`, `text`, `lines`, `words`, `key`, `key_span`, `ink` hex, `record_f`, `dur_f`, `aspects`. `key_span` is `[start, end]`, code-point offsets into `text` (end exclusive) covering the key word without the punctuation around it: `text[start:end] == key`. The engine slices the slab by these offsets only.
- `lines[]`: `id`, `shot`, `cast`, `text`, `record_f`, `dur_f`, `vo` (absolute path or null). `sfx[]`: `id`, `shot`, `file`, `record_f`, `db`. `music[]`: `id`, `file`, `record_f`, `dur_f`, `db`, `fade_in_f`, `fade_out_f`. Media paths are absolute.
- `markers[]`: one per Shot: `offset_f`, `color` (`Red` for a punchline, else `Green`), `name`, `note` (the Shot's lines, else its notes), `custom` (`shot`, `scene`, `notes`).

With `slice`, every Shot stays with its record time; Shots outside it have `in_slice: false`, and their captions, lines and SFX are dropped, as is any transition that touches them.

## `cf-toon-render-index/1`

Written by `overlays/render-toon.mjs` to the parent of its `--out` folder (`<video>/toon/render-index.json`); a partial run (`--only`, one aspect) merges its entries into the index already there for the same timeline: `timeline` (absolute path), `source_hash` (the timeline's), `engine_hash`, `entries[]` sorted by id. Entry ids: `<shot>.picture.<aspect>` and `<shot>.cards.<aspect>` (`frames` = the `render_f` span), `<transition>.<aspect>` (`frames` = `dur_f`), `<caption>.<aspect>` (a PNG, `frames` 1), `preview.<aspect>`. Each has `kind`, `file`, `frames`, `width`, `height`, `codec`, `alpha`, `hash`, `status` (`rendered | cached`).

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
- `srt`: `file` (`<toon dir>/<id>-<aspect>.srt`), `cues`. `render`: `out` (`<video>/out/<timeline name with dashes>.mp4`), `preset` (`cf-toon-<w>x<h>`), `video_kbps` (`render.bitrate_mbps`).
- A `PlanError` names the cause: a render index whose `source_hash` differs from the timeline's, a missing entry, a frame count other than the span, a size other than the aspect's canvas, a caption over 150 frames.

`.srt`: one cue per line in record order, `HH:MM:SS,mmm` with the milliseconds rounded half up from `frame × 1000 / fps`, text verbatim, a blank line between cues, UTF-8, a trailing newline.
