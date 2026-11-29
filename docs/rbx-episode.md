# cf.rbx: Roblox family episode schema

`cf-rbx-episode/1`, `cf-rbx-episode/2` and `cf-rbx-episode/3` are the shot list of one Video of the Roblox family Formats: the vertical Short (`formats/roblox-family/`), the 5-minute landscape long video (`formats/roblox-family-long/`) and the narrated vertical Short of the spin-off `roblox-world` (`formats/roblox-world/`, version 3). For each shot it says:

- which room and which camera;
- who stands where, and which action clips or poses they play;
- which face decal each character wears from which frame;
- how props and furniture change during the shot;
- which 2D inserts and sound hints it carries.

The write stage writes it, the motion stage locks the cut list in it, and every later stage reads it. Series rules: `formats/roblox-family/STYLE.md`.

The frozen names live in one place, `src/cf/rbx/episode.py`: roles and their scale, the skeleton, face keys, sets and rooms with their marks, slots and objects, cameras, impulses, hands, lights, inserts and sound kinds. Every lane imports them from there. This page lists them for reading, and `tests/rbx/test_episode.py` fails when the two drift apart. Adding a name changes `episode.py`, this page and the lane that draws it, in one commit.

## Where it lives

`~/Movies/content-factory/videos/<slug>/episode.json`. The Video folder holds data and renders only, never code. A sample built on the episode 1 premise: `formats/roblox-family/samples/episode.sample.json`.

## CLI

```
python -m cf.rbx validate <episode.json | video folder>
python -m cf.rbx clock <episode.json | video folder> [--words <words.json>] [--write]
```

The command prints one line per problem, then the `- WARN` lines, then `N problems, M warnings`. An episode without problems is also checked against this Mac's action library and the room manifest of each shot's set (`cf.rbx.timing`); see Timing warnings below. When the library is missing, one warning says the timing was not checked. A shot whose clip, room, cast mark or set manifest is missing (or whose manifest or room has the wrong shape) is skipped, and one `timing not checked for <shots>: missing <what>` warning at the end names the skipped shots and what they lack; every other shot is still checked.

- Exit 0: no problems (warnings are allowed).
- Exit 1: one or more problems.
- Exit 2: the file cannot be read: missing, not UTF-8, not JSON, not an object, or a folder without `episode.json`.

`clock` lays a narrated episode's shots on its narration clock (Narration, below): one row per shot (id, start frame, frames, `cut` for a flexible shot or `fixed`, and `(was N)` when the frames change), then `<frames> frames, <seconds> s`. `--words` times the lines by another `cf-toon-words/1` file than `narration.words` (another take of the same text); `--write` puts the frames into `episode.json`, with `--words` also that file as `narration.words` (relative to the Video folder; a file outside it is refused), and the `shot` and `at` of each `slot` cue into `sound.json` when there is one, and changes nothing else. It exits 1, writing nothing, on any problem of the episode or the clock.

Every message starts with where it is, for example `shots[3] s04 cast[1] big_bro faces[0]: the first face key must be at frame 0, got 6`.

```
python -m cf.rbx props <episode | video> --frames <dir> [--audio mix.wav] --out <props.json> [--kind short|long]
python -m cf.rbx render <episode | video> --out <dir> [--shots s01,s02] [--frames 0-59|0,15,40-45] [--audio mix.wav] [--blend] [--size final|preview] [--resume] [--jobs 1-3]
python -m cf.rbx zones <video folder> --render vNN [--mp4 <mp4>] [--sheet <png>] [--style <style.json>]
python -m cf.rbx screens <episode | video>
python -m cf.rbx pace <video folder | mp4> [--mix <wav>] [--sound <sound.json>] [--episode <episode.json>] [--no-sound] [--chapter <id>] [--out <report.json>]
```

- `props --kind short` (the default) writes the `overlays/rbxshort.mjs` props of a Short, letterbox or full. `--kind long` writes `rbxlong.json` for `overlays/rbxlong.mjs` (`cf.rbx.assemble_long.long_props`): the chapters (named by `title`, or by `pov` in a compilation) with their start frames, the `chapter_card`s as `cards`, the `pov_card`s as `pov_cards` with the episode frame of their `still`, and the other inserts, all on the episode clock. It refuses `--audio` that is not a WAV, or that runs more than one frame longer or shorter than the episode's frames at its `fps`.
- `render` runs the Blender builder (Episode builder, below) with `CF_BLENDER`, or `/Applications/Blender.app` when that is unset. `--frames` takes single frames, first-last ranges or a comma list of both (`0,15,40-45`), so a still sheet renders only the frames it shows. `--size final` (the builder's default) renders twice the canvas, 2160×3840 for a full Short and 3840×2160 for a long; `--size preview` renders 1080 for tests (`look.json` `render_scales`). `--resume` keeps the stills already whole at that size and made from the same picture (a cut or empty still, one of the other size, or one whose fingerprint differs renders again) and does not build a shot that has nothing left, unless a full Short's `framing.json` lacks that shot: then it is built for its framing and its stills are kept. Fingerprint: as each still is written, the builder records its shot's `render.shot_fingerprint` in `<dir>/frames/.fingerprints.json` (`cf-rbx-fingerprints/1`, frame → hash, merged under a lock): a hash of `look.json`, the `style.json` `layout_full` and `safe_zone`, the still size, the episode's fields but `shots` and the ones no still shows (`title`, `notes`, `upload`, `chapters`, `bubbles`, `sound`, `part`, `description`; `render.EPISODE_NOT_PICTURE`), the shot's fields but `sound` and `notes` (`render.SHOT_NOT_PICTURE`) and its start frame. So a changed look, size, shot or cut renders that shot again, a new sound cue or note does not, and a still with no record (rendered before fingerprints, or by an interrupted run before its record) renders again: a render made before fingerprints existed is redone in full on its first `--resume`. Rigs, rooms, faces and the action library are not in the hash: after changing those, render into a new `renders/vNN/`. `--jobs N` (at most 3, `render.MAX_JOBS`) splits the requested frames, without the kept ones under `--resume`, into N contiguous runs, one background Blender each; a whole shot missing from `framing.json` adds its first frame, so a part builds it for the framing as one builder would. Each part's output is appended to `<dir>/render-partI.log` under a `=== cf.rbx render part I/N <time> frames …` header, so an earlier run's log stays. Each part builds only the shots its frames touch and merges its framing into `framing.json` under a lock, and once every part has exited 0 the command writes `rbxshort.json` and the contact sheet. `--jobs` above 1 refuses `--blend` (two parts of one shot would save the same `<shot>.blend`; the builder refuses `--blend` with `--part`). On a 4K test (s12 of ep01, 24 frames) two processes saved 7% at 32 samples and 20% at 16: EEVEE is bound by the GPU, so N above 1 only pays on an idle machine.
- `zones` checks a full-screen Short's render (Zones, below): it reads `<video>/renders/vNN/framing.json`, prints each shot, cast member and run of episode frames whose face box enters the title box or leaves the face keep-in, and exits 1 when there is one (2 when `framing.json` is missing). It draws the zone sheet to `--sheet`, or to `renders/vNN/zones.png` when it finds the MP4 (`--mp4`, else `<video>/<name>-vNN.mp4` or `<video>/renders/<name>-vNN.mp4`); without an MP4 each tile is the render's still nearest the shot's mid-frame within the shot, and the command names each tile away from the mid-frame and each shot with no still and the frame to render for it (grey tile).
- `screens` draws the screen library (`cf.rbx.screens_cli`) into `<video>/screens/`. A shot's `screens` and a `phone_screen` `image` then name `screens/<id>.png`.
- `pace` measures a rendered long episode against its Format's acceptance numbers (Pace, below).
- `mix` prints the Shorts' largest hit and bed gap lines only for a Short. A `roblox-family-long` mix is gated by its Format's `sound` tokens instead.

## Conventions

- **Time** is whole frames at the episode `fps`. The episode's `fps` wins over the `canvas.fps` default in `style.json` and the `output.fps` default in `look.json`. Inside a shot, frames count from 0, and every `at` is an offset into that shot: `0 <= at < frames`.
- **Frame-keyed lists** (`faces`, `clip` lists, prop `states`, `path`, `set_state`) hold entries sorted by `at`, each strictly later than the one before. A keyed value holds until the next key.
- **Ids** (shot ids, clip, pose and outfit ids, cast ids, prop ids) are lowercase: `a-z`, `0-9`, `_` and `-`, starting with a letter or a digit.
- **Unknown fields are problems.** Every object rejects fields it does not know, so a typo fails loudly instead of falling back to a default.
- **Room coordinates** are metres. The origin is the centre of the room floor; seen from the room's `wide` camera, +X points right and +Y points away toward the back wall; Z is up.
- **`facing`** is degrees in `[0, 360)`, counter-clockwise seen from above (Blender's Z rotation). 0 faces +Y, toward the back wall; 180 faces the `wide` camera. The rig lane imports each model so that its rest pose faces +Y. When a cast entry leaves `facing` out:
  - on a start `mark`, the character takes that mark's `facing_deg` from the room manifest (below);
  - on a start `pos`, it faces 180, toward the `wide` camera (`POS_FACING_DEG`);
  - after a `path`, it keeps the direction of its last leg.

  A given `facing` holds at rest: from frame 0, and again after the last path point.
- **Marks, slots and objects** are three separate sets of names per room, frozen below.
  - A **mark** is a spot on the floor: characters stand on marks, and a prop may lie on one.
  - A **slot** is an anchor on or inside furniture where a prop sits.
  - An **object** is a moving part of the furniture with named states.
  - The same word may appear in two of these sets (the `kitchen_door` mark is the floor spot in the doorway; the `kitchen_door` object is the door leaf).
- **Handles.** A cast entry's handle is its `id` when it has one, else its `role`. The fields that point at a cast member (`subject`, `over`, `look_at`, `held_by`, a sound hint's `role`) take a handle from the same shot.

## Episode

| Field | Required | Value |
|---|---|---|
| `schema` | yes | `"cf-rbx-episode/1"` |
| `series` | yes | `roblox-family` |
| `title` | yes | the one-line burned title, e.g. `"POV: lil bro hides the last burger from big bro 💀"` |
| `fps` | yes | the whole number `30` or `60` (60 is the look preset flag) |
| `layout` | yes | `letterbox` only in version 1: black title band, picture window, black band with the watermark slot (`formats/roblox-family/style.json` `layout`). The full-screen layout, now the Shorts' default, needs version 2 |
| `shots` | yes | non-empty list of shots, in cut order |
| `notes` | no | free text |

`title` is a problem when it is empty or holds a line break; the title band wraps it to at most two rows. It warns when it does not open with `POV: ` or `When `, or does not end with 💀 or 😭.

### Version 2

`cf-rbx-episode/2` is frozen. A `/1` file parses and validates exactly as before, and every field and name that version 2 adds is a problem in a `/1` file. In a `/2` file, the episode's fields are:

| Field | Required | Value |
|---|---|---|
| `schema` | yes | `"cf-rbx-episode/2"` |
| `series` | yes | `roblox-family` |
| `format` | yes | `roblox-family` (the vertical Short) or `roblox-family-long` (the long video); the Format sets the layout and, from its `style.json` `pacing`, the length and median-shot ranges (Warnings) |
| `aspect` | yes | `vertical` or `landscape`, fixed by the Format (`FORMAT_ASPECT`): `roblox-family` is `vertical`, `roblox-family-long` is `landscape`; the `letterbox` layout is `vertical`, and so is a Short in the `full` layout |
| `fps` | yes | as in version 1 |
| `layout` | yes | `roblox-family`: `full` (new Shorts) or `letterbox` (old renders); `roblox-family-long`: `full`. A full Short is laid out on a 1080×1920 canvas (layout pixels; the final is 2160×3840, Aspect): Blender renders the room above and below the old 1080×1290 view, which becomes the frame window (`style.json` `layout_full.frame_window`, x 0, y 480), and the POV title sits over the picture in `layout_full.title_box`. A long's `full` gives the whole landscape frame to the picture and burns no title |
| `title` | Shorts | as in version 1: a Short burns it in either layout. On a `roblox-family-long` episode it is a problem: nothing is burned, and the upload carries the title |
| `chapters` | no, `roblox-family-long` only (`CHAPTER_FORMATS`) | non-empty list of chapters (below), in cut order |
| `structure` | no | `chain` (the default: one premise played as a chain of chapters) or `compilation` (separate gags, one chapter each; Compilation below) (`STRUCTURES`) |
| `part` | no | free text saying which part of an episode this file holds (a test cut, one chapter); a part skips the total-length warning only |
| `shots` | yes | as in version 1 |
| `notes` | no | free text |

A chapter is `{id, title, card}`:

- `id`: a unique id, which each shot names in its `chapter` field;
- `title`: the chapter's name for YouTube chapters, e.g. `Player One And A Half`;
- `card`: the words of its chapter card, at most 4 words followed by 💀 or 😭, e.g. `Player 1.5 😭`.

When an episode has `chapters`, every shot names one, the shots run through the chapters in their listed order, every chapter has at least one shot, and each chapter shows exactly one `chapter_card` insert (Insert). Without `chapters`, a shot's `chapter` and a `chapter_card` are problems, and so are `chapters` and `chapter_card` in a Format other than `roblox-family-long`. A `chapter_card` that starts on frame 0 of the episode warns: frame 0 stays clean, so the first card goes on a later frame or shot.

#### Compilation

`"structure": "compilation"` makes the long video a run of separate gags (`lbf-long-02`). It is for `roblox-family-long` only and needs `chapters`, one per gag. In a compilation:

- a chapter is `{id, pov}`; `title` and `card` are problems. `pov` is the gag's POV line, one line of at most 8 words (`POV_MAX_WORDS`) after an optional opening `POV:` (`POV_OPENER`), then 💀 or 😭, e.g. `POV: lil bro knows Mom is watching 💀`. The YouTube chapter takes the `pov` as its name;
- each chapter shows exactly one `pov_card` insert (Insert), at frame 0 of its first shot. A `pov_card` on frame 0 of the episode is fine;
- a `chapter_card` is a problem, and so is a `pov_card` outside a compilation;
- the first shot need not be a `face_xcu`: the episode opens on the first gag's card.
- the gag's action starts under its card: faces, clips, `set_state` and impulses may start before the card ends, and only another insert that starts under the card warns.

```json
{
  "schema": "cf-rbx-episode/2", "series": "roblox-family", "format": "roblox-family-long",
  "aspect": "landscape", "fps": 30, "layout": "full", "structure": "compilation",
  "chapters": [
    {"id": "g01", "pov": "POV: lil bro knows Mom is watching 💀"},
    {"id": "g02", "pov": "When the WiFi dies for 5 minutes 😭"}
  ],
  "shots": [
    {"id": "g01s01", "chapter": "g01", "set": "family_home", "room": "living", "camera": "wide", "frames": 135,
     "inserts": [{"type": "pov_card", "at": 0, "frames": 60, "text": "POV: lil bro knows Mom is watching 💀"}],
     "cast": []}
  ]
}
```

The schema has no title card, cut file or flatten step: a chapter card is an overlay on a running shot, and the cut list is the shot list.

### Version 3

`cf-rbx-episode/3` is `/2` plus the narrated Format `roblox-world` (`NARRATED_FORMATS`), its `narration`, the shot fields `cut`, `bubbles` and `pov_level`, the camera `window_out`, the body spot `eyes`, the set `town` and the town roles (Cast entry). `/1` and `/2` files parse and validate as before, and every field and name that version 3 adds is a problem in them. In a `/3` file:

| Field | Required | Value |
|---|---|---|
| `schema` | yes | `"cf-rbx-episode/3"` |
| `format` | yes | as in version 2, or `roblox-world`: `aspect` `vertical`, `layout` `full` |
| `title` | Shorts | as in version 2, except `roblox-world` (`UNTITLED_FORMATS`): there a `title` is a problem, since nothing is burned and the upload carries it |
| `narration` | `roblox-world` only, and required there | the narration (below) |

Every other field is as in version 2. `roblox-world` takes its pacing from its `style.json` `pacing`, where `opening_camera` is null, so its frame 0 needs no `face_xcu` (a Format without the token keeps `OPENING_CAMERA`).

#### Narration

The narration is the episode's clock: the voice comes first and the picture follows it (ADR 0020).

```json
"narration": {"script": "vo-lines-en.json", "words": "audio/vo-fish/words.json", "voice": "narrator-en-duke",
              "lead_in_f": 6, "tail_f": 12,
              "items": [{"line": "L01"},
                        {"slot": "m01", "ref": "@sfx/vine-boom-sound-effect-kt89xiq", "tag": "vine boom", "dur_f": 18},
                        {"line": "L02", "gap_before_f": 6}]}
```

| Field | Required | Value |
|---|---|---|
| `script` | yes | the script, a path inside the Video folder: `{lines: [{id, text, say?, …}]}`; `say` is what the take reads, `text` the written form for the SRT |
| `words` | yes | the word times of the takes, a path inside the Video folder, `cf-toon-words/1` (`docs/toon.md`): `{schema, fps, lines: {<line id>: {file, text_sha, words: [{w, at_f, end_f}]}}}`, frames from the start of each line's file at the episode `fps`; `text_sha` is `cf.toon.schema.text_sha` of the line's `say` (its `text` when it has none) |
| `voice` | yes | the narrator voice id, e.g. `narrator-en-duke` |
| `lead_in_f`, `tail_f` | yes | frames before the first item and after the last one |
| `gap_f` | no | frames between two items (default `style.json` `narration.gap_f`) |
| `items` | yes | the narration in reading order: `{line, gap_before_f?}`, a script line by its id, or `{slot, ref, tag, dur_f, kind?, gap_before_f?}`, a meme slot: a meme sound (`ref`, a Library ref; `tag`, its name, e.g. `vine boom`) that plays in the clear for `dur_f` frames, `kind` (`SLOT_KINDS`: `hit` by default, `interjection`, `stinger` or `sfx`) its cue kind. `gap_before_f` replaces `gap_f` before that item; the first item has none |

The clock (`cf.rbx.narration.resolve`, pure; `validate`, `clock`, the mix, the SRT and the cues all call it, so there is no clock file):

- A line's window runs from its first word's `at_f` − `pre_roll_f` (not below 0) to its last word's `end_f` + `post_roll_f` in its file (`style.json` `narration`); the items lie end to end from `lead_in_f`, each window or slot `dur_f` long, with the gaps between them, and the episode ends `tail_f` after the last item.
- Shot 0 and every shot with a `cut` are flexible; every other shot keeps its authored `frames`. A flexible shot starts on its anchor and runs to the next flexible shot's start (or the episode end), less the fixed shots between. Offsets inside a shot stay shot-local and unscaled, so a shortened shot flags whatever no longer fits it.
- Retiming is pointing `words` at another file (another engine's takes of the same text) and running `clock --write`.

A shot's `cut` is an anchor in the `cf.toon` form (`docs/toon.md`, Word anchors): `{line, word?, nth?, edge?, offset_f?}` (a narration line; with `word`, its `nth` occurrence, default 1, matched case-insensitively with the punctuation at its ends dropped) or `{slot, edge?, offset_f?}` (a meme slot). `edge` is `start` (the default) or `end` (`CUT_EDGES`), `offset_f` whole frames added.

`validate` checks:

- `narration`, `cut` and `bubbles` only in `roblox-world`; the first shot takes no `cut`; `nth` only with `word`; a cut names a narration line or slot;
- each script line read once, in the script's order: a line read twice, out of order or not in the script is a problem, a script line no item reads a warning;
- with the episode folder (`check_path`, the CLI): without the words file one warning, `narration not timed`; with it, a stale line (its `say` changed since the take was aligned), a line the file has no words for, an anchor word that is not in its line, a flexible shot under `pacing.min_shot_f` frames, and every shot whose `frames` differ from the clock's (run `clock --write`) are problems.

#### Bubbles

`bubbles` (`roblox-world` only) is a list of `{role, emoji, at_f, dur_f}`: from frame `at_f` of the shot, for `dur_f` frames, an emoji bubble pops over the head of `role`, a cast handle of the shot. `emoji` is a list of 1–3 emoji (`bubble.max_emoji`), each an emoji only: no letter, digit (a keycap counts) or space.

- **Replacing in place.** A bubble on a role that starts while an earlier bubble on the same role is still up replaces it on its `at_f`: the earlier one shows only up to there (`episode.shown_frames`), so a stack grows in place (`📜` at 9, `📜📜` at 19, `📜📜📜` at 29, each with its own `dur_f`). Two bubbles on one role on the same frame are a problem. The overlay lane draws each bubble for its shown frames.
- **Length.** A bubble, together with the bubbles that replace it, shows at least `bubble.min_dur_f` (12) frames, and the last of them ends inside its shot.
- **On screen.** At most `bubble.max_on_screen` (2) roles show a bubble at once in a shot.
- The overlay lane draws them from the other `style.json` `bubble` tokens.

The storyboard's first draft wrote a bubble as `{who, emoji, at, frames}`; in the file it is `role` (`who`), `at_f` (`at`) and `dur_f` (`frames`, with no default).

## Shot

| Field | Required | Value |
|---|---|---|
| `id` | yes | unique id, e.g. `s01` |
| `set` | yes | a set id (below) |
| `room` | yes | a room of that set |
| `camera` | yes | a camera preset (below); `medium` and `two_shot` are `/2` only (`SHOT_CAMERAS`) |
| `camera_move` | no | `drift`, `push` or `none` (`CAMERA_MOVES`): how the camera moves over the shot. `drift` closes to a lens of ×1.05 while it pans within that margin, so it never shows more than frame 0 does; `push` closes the lens slowly over the shot. When it is left out, a `wide` drifts and every other camera stays still |
| `partner` | `two_shot`, unless `camera_override` | handle of the second cast member a `two_shot` frames; it must differ from `subject`, and it is used only with `two_shot` |
| `frame` | no, `/2` | for `wide` (without a `subject`) and `two_shot` only, never with `camera_override`: a non-empty list of cast handles, each once, that the camera fits (Framing a part of the cast, below) |
| `subject` | `face_xcu`, `ots`, `pov_hands`, `medium`, `two_shot`, unless `camera_override` | handle of the cast member the preset frames; allowed on every preset |
| `over` | `ots`, unless `camera_override` | handle of the cast member whose shoulder is in the foreground; it must differ from `subject`, and `over` is used only with `ots` |
| `door` | `doorway`, unless `camera_override` | the door object the preset frames (`DOORS`); used only with `doorway` |
| `camera_override` | no | escape hatch that replaces the preset's placement: `{pos: [x, y, z], rot: [x, y, z], lens}`. `pos` is in room metres, `rot` is Blender XYZ Euler degrees, `lens` is the focal length in mm. `camera` still names the preset, for the look and the cut list; `subject`, `over` and `door` become optional and, when given, are still checked |
| `frames` | yes | length in frames, a whole number > 0 |
| `light` | no | `day` (default) or `night`; in `/2` also `dark`, night with every lamp off (Night, Episode builder) |
| `cast` | yes | list of cast entries; it may be empty, for an insert-only shot |
| `impulse` | no | one camera impulse: `{kind, at}`, where `kind` is one of `IMPULSES`: `shake`, `snap_zoom`, `punch_in` (the lens snaps to ×1.35 in 3 frames and holds to the cut, with no ease out), `whip` (6° out and back over 4 frames) or `push` (the lens ×1.1 from its frame to the cut) |
| `impulses` | no | in place of `impulse`, never with it: a list of 1–3 impulses (`MAX_IMPULSES`) of the same `{kind, at}`, each at least 8 frames (`IMPULSE_GAP_F`, at 30 fps) after the one before; at most one of them a `punch_in` (a second is a problem) |
| `set_state` | no | furniture changes (below) |
| `props` | no | list of props; a prop that is not listed in a shot is not rendered in it |
| `inserts` | no | list of 2D inserts |
| `sound` | no | list of sound hints for the sound stage |
| `chapter` | `/2` with `chapters` | the id of the chapter the shot belongs to |
| `screens` | no, `/2` | list of `{surface, image, at}`: from frame `at`, the room's screen `surface` (Set `family_home`, Set `town`), or a screen prop of the shot named by its id (`laptop`, `SCREEN_PROPS`), shows `image`, a path relative to the episode folder; `at` is strictly increasing for each surface. Screens below |
| `hold` | no, `/2` | the reason a shot is held longer than the Format's `max_hold_s` (Warnings), e.g. `"end screen space"` |
| `cables` | no, `/2` | list of `{prop, port_prop, length_m, pop_frame?}`: a lead `length_m` metres long (> 0) from `prop` (the controller) to `port_prop` (the console), both listed in the shot's `props` and different. With `pop_frame`, a frame of the shot, the plug pops out of the port on that frame and hangs from the controller. Cables below (Episode builder) |
| `cut` | no, `/3`, `roblox-world` | the anchor the shot starts on, which makes it flexible (Narration) |
| `pov_level` | no, `/3`, `pov_hands` only | `true` holds the `pov_hands` look level at the subject's head height, with the hands low in the frame and the room in front of them, instead of dipping down to the hands |
| `bubbles` | no, `/3`, `roblox-world` | emoji bubbles over cast heads (Bubbles) |
| `notes` | no | free text: the beat, the gag, what the cut is on |

Camera presets (the look lane owns the framing; a shot only names the preset):

| Preset | Shot |
|---|---|
| `wide` | the room with everyone in it, framed on every rendered mesh of the cast and of the visible props the cast acts with over the whole shot: props a member holds or wears in any state, props on a `path`, and props carried (`on`) by those (`plan.wide_props`). A prop that only sits on a mark or slot, such as the truck parked in the lounge passage, is set dressing and does not move the wide. The camera keeps the room's `wide` camera direction and starts where the frame spans 2.4 m across (never higher than the room camera), backing off until the cast fits, centred on it in the picture, then is kept clear of the walls. Its lens is then fitted to the cast in both directions, so it may tighten well past the 2.4 m span, between 0.8 of the room lens (or the cleared lens when that is wider) and 1.5 times it. The room camera, aimed at the cast with its lens fitted down to 12 mm, is ranked against it and the framing that keeps the cast in frame biggest wins, after ruling out a camera that a wall or furniture hides a face from at any sampled frame or that stands within 0.4 m of the cast. Points behind a camera, such as the cast walking out through a door beside the room camera, are left out of its fit, and a camera with fewer of them ranks first. A cast that still does not fit, that passes behind the camera, or that the room hides, prints a `WARN frame_wide` line that counts the points behind the camera; a shot like that needs a `camera_override` |
| `floor` | lens at floor level, looking along the floor or up |
| `face_xcu` | extreme close-up of the subject's face; frame 0 of an episode opens on it, in motion |
| `ots` | over the shoulder of `over` onto `subject` |
| `pov_hands` | first person: the subject's own hands in the lower frame |
| `window_out` | `/3`, `family_home` `kitchen` only (`CAMERA_ROOMS`): from outside the kitchen window, over the sill, onto the table; the room manifest's `cameras.window_out` placement, with the window's backdrop hidden |
| `doorway` | from inside the room onto `door`, for entrances and reveals |
| `medium` | the subject from head to waist, 2.1 m away on a 40 mm lens, aimed 0.05 m below the head bone; in a shot that zooms in (a `punch_in` or `push` impulse, or `camera_move` `push`: `shots.zooms_in`) it aims 0.2 m above the head bone, so the zoom keeps the hair in frame (`/2`) |
| `two_shot` | the subject and its `partner`, both heads inside the middle 70% of the frame, with 0.45 m over the taller head; in a shot that zooms in (`shots.zooms_in`) it leaves 0.8 m, so the zoom keeps the hair in frame (`/2`) |

Framing a part of the cast: a `wide` (without a `subject`) or `two_shot` with `frame` fits only the listed cast members, and the rest of the cast may fall out of the picture, as in a vertical Short where a wide on the whole cast would leave the faces small (`shots.framed_cast`). The `wide` then fits only the framed members' meshes, the door exits of their paths and the props they hold or wear (with the props carried on those; a prop on a `path` no longer counts), and only their faces must be seen past the room. The `two_shot` still looks across the line between `subject` and `partner`, but spans the framed heads, which may leave out the partner or add a third member. Without `frame` both fit as described above.

With a `subject`, the builder places the camera from the subject over the whole shot:

- it faces where the subject's face looks on average (the Head bone), so a clip that turns the head away from the body still gets the face; a face that mostly looks up or down (lying) takes the body's heading;
- `face_xcu` aims at the face centre from straight in front of the body, and from in front of the face only when the face pitches hard down or the head looks more than `BODY_TURN_DEG` (90°) away from the body, back over the shoulder; it only lowers the camera, when the head pitches well down, and never turns it sideways; a soft face fill from the look (`lighting.face_fill`) rides just above the camera;
- when a wall or furniture stands between the subject and the camera, or near the edge of the view, the camera moves in and widens its lens to keep the framing; when that would lose more than half the distance it swings round the subject by the smallest angle that clears, at most 90° (at most 15° for `face_xcu`, which otherwise just moves in);
- it never goes below 12 cm above the floor;
- `ots` moves out and up from the `over` shoulder until the line to the subject clears the `over` head, so a shorter subject stays in view;
- `pov_hands` starts at the subject's face and frames what the hands do: both hands and the shot's visible props over the whole shot, inside the frame. It steps back and, if it must, crouches down to 0.5 m above the lowest prop, and takes the first place that meets the strictest rule left: standing, the look dipping at most 55° below level, the arms coming in from the bottom of the frame as in first person and the room hiding at most half the prop; then the same crouched; then a dip of up to 60, 65, 70 and 75°; then the arms may come in from the side or top; last, the place that shows the most prop. Any rule it relaxes is printed as a `WARN pov_framing <shot>:` line in the build log. It takes the longest lens that keeps everything in, renders only the subject's arms and gets the face fill too.

## Sets and rooms

| Set | Rooms |
|---|---|
| `house` | `living_room`, `kitchen`, `bedroom`, `bathroom`, `hallway`, `yard` |
| `family_home` | `living`, `lil`, `kitchen`, `hall`, `mom`, `big`, `dad` (`/2` only) |
| `town` | `town_street`, `kiosk`, `road`, `classroom`, `it_room`, `cafe`, `lil_bro_house` (`/3` only) |

Each set has its own tables of marks, slots, objects, doors and screens (`SET_MARKS`, `SET_SLOTS`, `SET_OBJECTS`, `SET_DOORS`, `SET_SCREENS`), so the same room name in two sets (`kitchen`) has its own names in each. The `house` tables below are `ROOM_MARKS`, `ROOM_SLOTS`, `ROOM_OBJECTS` and `DOORS`.

Marks, slots and objects are frozen for the rooms that episode 1 uses. The other rooms get theirs when an episode needs them; until then, a `mark`, `slot`, `door` or `set_state` in those rooms is a problem (`pos` still works).

| Room | Marks | Slots | Objects: states (rest state first) |
|---|---|---|---|
| `kitchen` | `fridge_front`, `kitchen_door`, `table`, `counter`, `center` | `fridge_shelf`, `table_top`, `counter_top` | `fridge_door`: `closed`, `open`; `kitchen_door`: `closed`, `open` |
| `living_room` | `sofa_front`, `sofa_side`, `tv_cabinet`, `living_door`, `center` | `sofa_cushion`, `tv_cabinet_inside`, `coffee_table_top` | `sofa_cushion`: `down`, `up`; `tv_cabinet_doors`: `closed`, `open`; `living_door`: `closed`, `open` |

Doors (`DOORS`, the objects a `doorway` camera may frame): `kitchen_door`, `living_door`.

### Set `family_home`

The Lil Bro Files house. Its source is the read-only furniture library `channels/roblox-family/sets/family-home/` (`Family Home.blend`, `layout.json`); `src/cf/rbx/blender/family_home.py` builds from it the set the episode builder uses, `channels/roblox-family/sets/family_home/` (`family_home.blend`, `manifest.json`, previews). Change the set only through that builder, never in the source folder. Every room is frozen.

| Room | Marks | Slots | Objects: states (rest state first) | Screens |
|---|---|---|---|---|
| `living` | `keepaway`, `sofa_arm`, `sofa`, `rug`, `lounge_passage`, `tv_room_opening`, `living_switch` | `tv_cabinet_top` | `lounge_passage`: `open`, `closed` | `tv` |
| `lil` | `desk`, `arrives`, `lil_door`, `tv_room_opening`, `lil_switch` | `desk_top` | `lil_door`: `open`, `closed` | |
| `kitchen` | `kitchen_door`, `sink`, `seat_big`, `seat_lil`, `seat_mom`, `seat_dad` | `place_big`, `place_lil`, `place_mom`, `place_dad`, `table_center`, `sink_counter`, `counter_top` | `kitchen_door`: `open`, `closed` | |
| `hall` | `lounge_passage`, `lil_door`, `kitchen_door`, `mom_door`, `big_door`, `dad_door`, `bath_door` | `shoe_bench_top` | `lounge_passage`, `lil_door`, `kitchen_door`, `mom_door`, `big_door`, `dad_door`: `open`, `closed`; `bath_door`: `closed`, `open` | |
| `mom` | `mom_door`, `easel`, `window`, `center` | `drawing_table_top` | `mom_door`: `open`, `closed` | `canvas` |
| `big` | `big_door`, `desk_chair`, `hoop`, `center` | `desk_top`, `hoop_rim` | `big_door`: `open`, `closed`; `desk_chair`: `rest`, `spin`; `hoop_net`: `still`, `swish` | |
| `dad` | `dad_door`, `turntable`, `deck_side`, `center` | `listening_desk_top`, `lp` | `dad_door`: `open`, `closed`; `lp`: `stopped`, `spinning` | |

- **Marks.** A mark named like a door (`lil_door`, `tv_room_opening`) is the floor spot in that doorway, on the side of the room that lists it. `keepaway` is `layout.json`'s `Big.keepaway`, `arrives` its `Lil.arrives`, `desk` the floor in front of `Desk.ps5`, `turntable` the floor in front of `Listening.desk`, `easel` the floor in front of `Drawing.table`, `lil_switch` and `living_switch` the spots in front of the light switch plates (`lil`: on the wall beside `lil_door`; `living`: on the wall beside `lounge_passage`), facing the plate (270) at a reach for Lil's `interact`, and the four `seat_*` marks are the dining chairs. `window` in `mom` is the posing spot by the window, and `deck_side` in `dad` is the side of the listening desk.
- **Slots** (`FAMILY_HOME_SLOTS`), for the props on furniture in `lbf-long-01` and `lbf-long-02`:
  - `tv_cabinet_top`: the media cabinet, where the console and the game case sit;
  - `shoe_bench_top`: the seat of the hall's shoe bench, where the router sits;
  - `desk_top`: in `lil`, Lil's desk with the RC truck and the transmitter; in `big`, Big's desk;
  - `place_big`, `place_lil`, `place_mom`, `place_dad`: the dining table's place settings, where the plates go;
  - `table_center`: the middle of the dining table;
  - `sink_counter`: the counter by the sink, with the dish stack and the sponge;
  - `counter_top`: the counter where the dried plates are stacked;
  - `drawing_table_top`: Mom's table, with the paint tray and the brush;
  - `hoop_rim`: the mini hoop's rim;
  - `listening_desk_top`: Dad's desk beside the record;
  - `lp`: the record itself. The `lp` slot turns with the `lp` object, so a prop placed there rides the spin.

  A prop that sits on another prop, such as the cloche on a plate or the controller in the paint tray, uses `on` (Prop), not a slot.
- **Doors** (`FAMILY_HOME_DOORS`) and the two rooms each one joins: `lounge_passage` (`living`, `hall`), `lil_door` (`lil`, `hall`), `big_door` (`hall`, `big`), `mom_door` (`hall`, `mom`), `dad_door` (`hall`, `dad`), `kitchen_door` (`kitchen`, `hall`), `tv_room_opening` (`living`, `lil`) and `bath_door` (`hall` only). `bath_door` is the door at the far end of the hall, in the middle of the hall's `wide`; the bath behind it is no room of the set, only a backdrop the builder furnishes so that the open door shows it, and its mark `bath_door` is the floor spot in the doorway, facing into the hall (180; give `facing: 0` to stand knocking). Its leaf rests `closed`, unlike every other door: a shot that shows it open says so with a `set_state` entry. A character goes into the bath by a path to the mark and on with `pos` points past it. A `doorway` camera may frame any door of its room. Every door has a leaf that is an object of both rooms, with states `open` and `closed` (`DOOR_STATES`). Each leaf is built in its rest state: open for every door except `bath_door`, which is built closed. The exception is `tv_room_opening` (`FAMILY_HOME_OPENINGS`), which has no leaf and so is no object.
- **Objects.** `desk_chair` `spin` turns the desk chair about its yaw, `lp` `spinning` turns the record, and `hoop_net` `swish` plays the net's swish.
- **Screens** (`FAMILY_HOME_SCREENS`) are the surfaces that a shot's `screens` field sets: the living room `tv` and Mom's easel `canvas`.
  - **Default.** Each surface's default picture is `screens.<surface>.default` in the room's entry of the set manifest (a path relative to the manifest), which the set lane provides. A shot shows the default on a surface until its first `screens` entry for it, and all shot long when it has none.
  - **No carry-over.** Nothing carries over from one shot to the next. A state that has to persist across shots is restated at `at: 0` in every shot that shows the surface, e.g. the TV `SLEEP` screen from 1.08 until it wakes in 5.18.
  - **Lookup.** `episode.screen_image(shot, surface, frame, room, *, episode_dir, manifest_dir)` gives the picture on a frame as a path: the latest entry at or before it, under the episode folder, else the default from the manifest room, under the set manifest's folder. The builder and the screen lane use it.
  - **Checks.** The validator checks the surface names, the order of `at` and that each `image` is a path inside the episode folder. It does not check that the image or the default exists.

### Set `town`

The `roblox-world` town (`/3`): one Roblox-style build in the flat look of `family_home`, a room per spot. Its manifest is `sets/town/manifest.json` (`cf.rbx.timing.SET_MANIFESTS`), next to `town.blend`, in the room-manifest shape below; the set lane builds it. Every room is frozen. The family's dinner plays in the `family_home` kitchen; the family house seen from outside is the town room `lil_bro_house`, a facade with the same wall colours and the kitchen window, so `family_home` and its builder stay as they are.

| Room | Marks | Slots | Screens |
|---|---|---|---|
| `town_street` | `mailbox`, `porch`, `sidewalk_a`, `sidewalk_b`, `window_1`, `window_2`, `door_1`, `door_2` | | |
| `kiosk` | `counter`, `seller` | `counter_top` | |
| `road` | `stop`, `car_window`, `police_car` | | |
| `classroom` | `board`, `desk_teacher`, `desk_a`, `desk_b` | `desk_a_top`, `desk_b_top` | `board` |
| `it_room` | `desk`, `boss_seat` | `desk_front`, `desk_left`, `desk_right` | `monitor` |
| `cafe` | `table`, `seat_a`, `seat_b` | | |
| `lil_bro_house` | `front_door_1`, `front_door_2`, `window_a`, `window_b`, `crowd_1`, `crowd_2`, `crowd_3`, `crowd_4`, `crowd_5`, `crowd_6`, `crowd_7`, `crowd_8`, `narrator` | | |

- **Marks.** `porch` is the floor in Granny's open front door; `window_1`, `window_2`, `door_1`, `door_2` stand behind the ground-floor windows and in the doors of the house fronts across the street (the residents in the clang shot), all framed by the room's `wide`. `counter` is the customer's side of the kiosk counter and `seller` the spot behind it. `stop` is the driver's seat of the stopped car and `police_car` the driver's seat of the police car behind it, `car_window` the road beside the car's driver window. `board` is the floor in front of the chalkboard, `desk_teacher` beside the teacher's desk, `desk_a` and `desk_b` two pupils' chairs. `desk` in `it_room` is the chair at the computer desk, facing the monitor; `boss_seat` is a black swivel chair in front of the desk's left end, turned to the room (facing 210), so the wide and the visitor at the desk's right see the face of the one sitting there. `table` is beside the café table, and `seat_a` (facing 270) and `seat_b` (facing 90) are its two chairs, facing each other across it. In `lil_bro_house`, `front_door_1` and `front_door_2` stand in the open front door, `window_a` and `window_b` inside the kitchen window behind the glass, `crowd_1` … `crowd_8` in two loose rows in the yard facing the house, and `narrator` in the yard next door, facing the house: the `wide` camera stands behind it.
- **Seats** (`plan.SEAT_HEIGHT_M`, the seat top in metres): `stop` and `police_car` 0.42, `desk_a` and `desk_b` 0.34, `desk` and `boss_seat` 0.459, `seat_a` and `seat_b` 0.46. A seated clip on one of them rests the hips on the seat. The cars are props parked with their seat over the mark.
- **Slots.** `counter_top`, the kiosk counter, where the burger display sits. `desk_a_top` and `desk_b_top` are the middle of the pupil desks in front of `desk_a` and `desk_b`, where the `laptop` stands for the pupil sitting there. On the `it_room` desk: `desk_front`, its front left corner (the `nameplate`), `desk_left`, behind it (the `folder`), and `desk_right`, right of the mouse (the `coffee_cup`).
- **Screens** (`TOWN_SCREENS`): the `classroom` chalkboard `board` («2+2=?», «2+2=5», the tally and «47» are screen images), and the `it_room` computer's `monitor`. A screen prop in the shot adds its own surface, named by its prop id: `laptop`, whose screen is 0.9 × 0.52 in shape, as the monitor. It shows the laptop's dark screen until its first `screens` entry. The keyboard and the server rack with its blinking lights are set dressing.
- **No objects or doors** (`TOWN_OBJECTS`, `TOWN_DOORS`): every door of the town is built open, so a `set_state` or a `doorway` camera there is a problem.
- **Signs** are built into the rooms: the 🍔 icon board on the kiosk roof.

### Set state

`set_state` is a list of `{object, state, at}`, and in `/2` an optional `ease_out_s`. The object must belong to the shot's room, and `at` is strictly increasing for each object.

- Each shot starts with every object in its rest state, the first state listed above. A shot that opens with the fridge already open says so with an entry at frame 0.
- A `set_state` change at frame 0 is set at once; a later change holds the old state on its `at` and swings to the new one over `SET_STATE_TWEEN_S` (1/3 s: 10 frames at 30 fps, 20 at 60). Start it at least that many frames before the shot's last frame; `validate` warns when a swing runs past the cut.
- Spinning states (`SPIN_STATES`: `desk_chair` `spin`, `lp` `spinning`) do not tween. From `at` the object turns about its yaw on every frame, the desk chair at `DESK_CHAIR_RPS` (0.5 turns a second) and the record at `LP_RPS` (33⅓ rpm), through its next change or the shot's last frame, then stops where it is (`plan.spin_keys`, `motion.spin`). `ease_out_s` (seconds ≥ 0, spinning states only) slows it to a stop over its last seconds.
- The house lane builds every object as one or more separate named parts, each with a pivot, and lists each part's transform per state in the room manifest (below). The episode builder reads those transforms and does the tweening.

## Room manifest

The house lane publishes the rooms in `~/Movies/content-factory/channels/roblox-family/sets/manifest.json`, schema `cf-rbx-house/1`, next to `house.blend`. The `family_home` set gets its own manifest of the same shape, `sets/family_home/manifest.json`, next to `family_home.blend` (`cf.rbx.timing.SET_MANIFESTS`), both written by `src/cf/rbx/blender/family_home.py` from the read-only source in `sets/family-home/`. The episode builder reads the room's names from this file; `episode.py` freezes the names, and the manifest carries the geometry. Coordinates and angles follow the Conventions above.

Top level: `schema` (`"cf-rbx-house/1"`), `set` (`"house"`), `blend` (the .blend file, relative to the manifest), `coordinates` (a plain-words statement of the conventions), `scale` (`character_height_m` and the stud size), `picture_size` (`[1080, 1290]`), `sources` (licence and URL of every asset source), and `rooms`.

`rooms.<room>` has an entry for every room of the set, holding:

- `status`: `built` or `stub`;
- `scene`, `collection`: the Blender scene and collection names;
- `preview_lighting`: the Blender collection of the room's preview lights;
- `previews`: preview renders by camera preset;
- `floor_marks`, `slots`, `cameras`, `doorways` and `objects`, below (empty in a stub).

A `built` room carries every id that `episode.py` freezes for it. It may carry extra ids (the kitchen's `freezer_door`); an episode can use one only after it is frozen.

| Path | Fields |
|---|---|
| `floor_marks.<mark>` | `object` (the Blender empty), `location` `[x, y, z]` with z = 0, `facing_deg` (the default heading of a character starting there) |
| `slots.<slot>` | `object`, `location` (the surface point under the prop's bottom centre), optional `behind`: the object of the same room whose rest state hides the slot |
| `cameras.<preset>` | one per camera preset: `object`, `location`, `target` (both `[x, y, z]`), `lens_mm`, `sensor_width_mm`, `sensor_fit`; the `doorway` camera adds `door`; any may add `hide`, object names the builder hides from the render in shots that use it (the `window_out` camera's window pane). This is the room's default placement; a shot's `subject` or `camera_override` re-places it |
| `doorways.<door>` | the camera preset that frames this door (`"doorway"`) |
| `objects.<object>` | `states` (the frozen states, rest first, in the order of `ROOM_OBJECTS`), `door` (`true` exactly for the ids in `DOORS`), `parts`: a list of `{object, pivot, transforms}`, where `transforms.<state>` is `{location, rotation_deg}` for every state |

## Cast entry

| Field | Required | Value |
|---|---|---|
| `role` | yes | a role (below) |
| `id` | when a guest role (or, in `/3`, `kid`, `neighbour` or `customer`) repeats | the entry's handle; for those roles only (any other role appears at most once per shot); must not be a role name |
| `outfit` | no | an outfit id from the cast lane; the role's default costume when left out |
| `clip` / `pose` | exactly one | an action clip, or a held pose id, from the action library (below) |
| `from`, `speed` | no | with a single `clip` id: start this many frames into the clip, and play at this rate (> 0; 1 is normal) |
| `hold` | no | with a single `clip` id: `true` keeps the clip's end pose instead of settling (Settle and the idle layer, below) |
| `idle` | no | `false` switches the idle layer off for this member, e.g. `{"role": "lil_bro", "pose": "lie_floor", "idle": false}` |
| `faces` | family and town roles | list of face keys `{key, at}` (below); guests may leave it out and keep their model's own face |
| `mark` / `pos` | exactly one | where the character's root stands at frame 0 |
| `path` | no | list of `{mark or pos, at}` with `at > 0`: the root walks on (below) |
| `facing` | no | the root's heading at rest (Conventions) |
| `look_at` | no | handle of another cast member: the head turns toward that member's head |
| `notes` | no | free text |

**Clips and movement.** Clips are in place: the action library strips root motion, so a clip never moves the root. A few clips end with the body off the root (`sit_sofa`, `sit_idle`, `shock_jump_back`, `lie_floor`); their library entry gives `root_offset`, the hips' floor position on the last frame in the root's frame (metres at role scale 1.0, +Y the facing). A later shot that continues from one starts the character at the root plus that offset. A character starts the shot at its `mark` or `pos`. `path` moves the root. The builder moves it in a straight line, at an even speed, from the previous point (the start mark first) so that it reaches each point at that point's `at`; the walk or run clip plays on top of it. While the root is moving, the character faces the direction it is travelling; after the last point it turns to `facing` when one is given.

**Leaving the room.** A shot has one room, and the `wide` camera frames that room. A character, or a prop with a path, leaves it by a path to the door's mark that may go on with `pos` points past the doorway, still in the shot's room coordinates. A `pos` is not bounded by the room's walls, so a point past a door mark is valid. The next shot, in the other room, picks the action up from that room's mark for the same door. The exits in `lbf-long-01`:

- 1.24: the shot is in `living`. Big and Lil run to `lounge_passage` and on to a `pos` beyond it.
- 2.22: the shot is in `hall`. The truck path goes to `lounge_passage` and stops on a `pos` just past it, facing `living`. Its parked spot in later `living` shots starts at `living`'s `lounge_passage` mark.
- 3.19: the shot is in `big`. Lil, then Big, run to `big_door` and on past it.
- 4.21: the shot is in `mom`. Mom walks to `mom_door` and on past it, with the brothers behind her.
- 6.22: the shot is in `kitchen`. Both brothers shuffle to `kitchen_door` and on past it.

`clip` takes two forms:

- `"clip": "walk_in"`: one clip for the whole shot, with optional `from` and `speed` on the entry.
- `"clip": [{"clip": "flip_cushion", "at": 0}, {"clip": "stuff_under_cushion", "at": 14, "from": 0, "speed": 1.2}]`: a sequence inside the shot. The first clip starts at frame 0; each one plays until the next; `from`, `speed` and `hold` go on each item. The builder blends a few frames across each switch.

A `pose` is one held frame for the whole shot. `validate`, with the series action library, refuses a pose given as `clip` and a clip given as `pose`, naming the field to use, and any `clip` or `pose` id the library does not hold.

**Settle and the idle layer.** Nothing freezes:

- A one-shot clip settles into its posture's idle (`idle`, `sit_idle` or `sit_chair_idle`) from its last frame, crossfading over 6 frames (`SETTLE_BLEND_F`, at 30 fps); any clip that follows a one-shot crossfades in over the same 6 frames, so a pose never snaps. A standing clip that ends with the body off its root (`shock_jump_back`, `lunge`) settles too: the root follows the body over the crossfade into whatever plays next, so the body stays where the clip left it instead of gliding back, and a later `path` leg walks from there and still ends on its mark. A clip that ends on the floor (apart from the seated floor clips below), kneeling, crouched or lying keeps its end pose, and so does a library clip with `settle: false` (`grab_from_fridge`, `hide_behind_back`, `snatch_back`, `take_item`, `raise_trophy`, `palm_stop`, `hand_it_over`, `pocket_out`, `periscope`, `flex`, `turn_around`). `"hold": true` on a clip item (`{"clip": "point", "at": 10, "hold": true}`) or on a single-clip entry (`{"role": "dad", "clip": "flex", "hold": true}`) keeps the end pose too.
- A seated clip on the floor (`floor_sit`, `sit_lean_left`, `sit_lean_right`) settles into `floor_fidget` at its end: cross-legged on the same root, the body rocks, the head looks left and right and the hands bob the controller (a 36-frame loop). A writer need not follow `floor_sit` with anything; to keep `floor_sit`'s end pose still, give the item `"hold": true`. For a background member already sitting on the floor, use `{"clip": "floor_fidget"}` instead of a held `floor_sit`.
- On top of every clip and pose, every cast member breathes and nods slightly, one bob every 1.4–1.6 s with the nod a quarter beat behind the breath so one of them always moves (the idle layer); while a calm idle loop plays (`idle`, `sit_idle` or `sit_chair_idle`) the upper body also sways and the head glances to alternate sides by 10–15° every 42–68 frames; a held end pose or a pose (not a body lying on the floor, which only breathes) sways too, without the glances, from 4 frames before a one-shot's end. In a `face_xcu` the glances turn a quarter as far, and a fidget loop (`idle_fidget`, `sit_fidget`) plays as its posture's calm idle (`idle`, `sit_idle`), so the face stays near the middle of the frame. It is never authored, and `"idle": false` switches it off. A glance can spoil a beat where a member must not notice something: give that member `look_at` (the head then follows its target) or `"idle": false`. Its amplitude grows with the framing so it reads in a wide: `face_xcu` 0.6, `ots` and `pov_hands` 1.0, `medium` and `two_shot` 1.25, `floor` 1.4, `doorway` 1.6, `wide` 1.8.
- A calm face blinks every 2–4 s, the first time within 2 s of each stretch it shows (a stretch shorter than 36 frames, 1.2 s, or too short for a blink clear of the face switches has none, since there a blink reads as a face change; no blink lands within 6 frames of a `punch_in`): the builder swaps in its closed-eye decal, which keeps the mouth (`neutral` → `blink`; `smirk`, `grin_smug`, `nervous_sweat`, `side_eye`, `suspicious`, `confused`, `evil_grin` and `begging` → `<face>_blink`; manifest field `blink_of`). These are no face keys; an episode never names them. `smile`, `proud`, `chewing` and `sleeping` already have closed or arched eyes and do not blink.
- A switch to `shocked`, `scream` (and its variants), `angry` (and its variants), `furious`, `laugh` or `void_eyes` gets a take pop: the head and chest throw back over 2 frames, hold for 2 and ease home over 5 (9 frames, `plan.POP`), so no frame jumps out and straight back.
- Lively loops for background characters, in place of a plain `idle`: `idle_fidget` (40 frames, standing), `impatient_tap` (32 frames, waiting), `excited_bounce` (15 frames, cheering, resting 2 frames at the low point and the top), `sit_fidget` (32 frames, seated) and `floor_fidget` (36 frames, sitting on the floor), e.g. `{"role": "mom", "clip": "impatient_tap"}`.
- Loop seams: a looping clip repeats its first pose on its last frame. `PYTHONPATH=src blender -b --factory-startup --python-use-system-env --python-exit-code 1 --python src/cf/rbx/blender/loop_check.py -- [--only id,id] [--out report.json]` reports each loop's seam (`cf.rbx.loop_seam`, ported from EL4CTEO/blender-skills `loop_check.py`, MIT): a pop is a bone whose last frame is more than 0.5° or 1 mm off its first, a hitch a bone whose turn speed changes across the seam (a kink, or a dip: an ease-out and ease-in). The library build prints a `WARN SEAM` line for each bad seam; nothing is fixed automatically.
- `roblox-world` clips: `turn_around` (13 frames) turns the body 180° in place on two steps, the head leading, and holds the idle stance facing the root's back (`settle: false`, since the root never turns; marker `turned` at 10, the first frame facing back; for a longer hold give the next shot's entry `facing` + 180). `cry_seated` (20-frame loop, tags `sit`, `drive`, `cry`) cries on the `drive_seated` seat and root, fists beside the face and the shoulders heaving twice a loop; chain it from `drive_seated` and pair it with the cry decal. `type_seated` (16-frame loop, tags `sit`, `chair`, `type`) types on the `sit_idle` root, leaning in with both hands on a keyboard 0.32 m ahead at 0.7 m above the root.

Jumps and hits in `lbf-long-01`:

- Every jump in `beats.md` plays `jump` (35 frames: crouch, the airborne cycle, a standing landing), not a chain of `jump_start`, `jump_loop` and `jump_land`. Those three stay for a jump that must hold in the air.
- A hit that throws the body back plays `hit_knockback` (UAL2 `Hit_Knockback`, kept on the floor), not `knockback`.

Roles and their scale (`ROLE_SCALE`):

- Family roles share the Bacon Hair body and are told apart by costume texture, hair and scale: `big_bro` 1.0, `lil_bro` 0.72, `mom` 1.0, `dad` 1.12, `grandma` 1.0 (not chosen yet; grandma comes in a later episode). Dad is the tallest so he reads as the grown-up in a wide, and his head carries stubble and a moustache (`face_set.under`, drawn by `cast.paint_groom`) under every shared face decal, so he reads as one in a close-up too. On each face switch the builder clears that layer 6 px around the face's ink (`cast.clip_groom`), so no expression touches it; a face that would take half the moustache or more (`begging`, `begging_open`, `scream_open`, `void_eyes`) shows none.
- Guests use their own models: `noob` 1.0, `c00lkid` 1.0, `roblox_guest` 1.0.
- Town roles (`TOWN_ROLES`, `/3`) share the Bacon Hair body and the face decals with the family (`BODY_ROLES`), so each needs `faces` from frame 0: `mailman` 1.0, `granny` 0.95, `seller` 1.0, `customer` 1.0, `cop` 1.0, `driver` 1.0, `teacher` 1.0, `kid` 0.72, `neighbour` 1.0, `narrator` 1.0. Hats, bags and glasses are part of each role's costume. `kid`, `neighbour` and `customer` may appear several times in a shot, each with its own `id` and any `outfit`, like the guests (`REPEATABLE_ROLES`); every other town role appears at most once. The minor townsfolk are these repeatable roles with an `id` and an `outfit`: the classmates are `kid` (`classmate_a`, `classmate_b`), the waiter and the residents `neighbour` (`waiter`, `resident_1`, `resident_2`); the kid at the computer wears the `kid` outfit `it` (glasses). `narrator` is the unseen first-person narrator: only a `pov_hands` shot shows him, and only his arms.

Face keys: `faces` is a list of `{key, at}`, and the first one is at frame 0. Decals switch on the frame and never blend. The library has 30 keys; the 16 marked * are the ones episode 1 needs, and they are drawn first. Some keys also have a mouth variant (`FACE_VARIANTS`) that an episode names like any key, for example to flap the mouth during an interjection or to chew; the builder never swaps to a variant on its own. `validate` (`check_path`) checks every face key against the series faces manifest: a key with no drawn decal is a problem, and a manifest that cannot be read is one warning.

`neutral`*, `smile`*, `grin_smug`*, `side_eye`*, `suspicious`*, `shocked`*, `scream`*, `cry`*, `angry`*, `furious`*, `nervous_sweat`*, `evil_grin`*, `void_eyes`*, `drool`*, `chewing`*, `begging`*, `smirk`, `sob`, `laugh`, `wink`, `sleepy`, `sleeping`, `pain`, `disgust`, `confused`, `proud`, `love`, `sick`, `dizzy`, `blank`

Variants: `suspicious_open`, `scream_open`, `scream_closed`, `cry_closed`, `angry_open`, `nervous_sweat_open`, `drool_closed`, `chewing_open`, `begging_open`

## Skeleton

The family roles share one body, `~/Downloads/roblox-bacon-hair.glb` (Sketchfab, CC-BY-4.0), skeleton name `bacon_hair`. Bones carry the plain Mixamo names, so Mixamo action clips bind without a retarget map; the glb's own joint names add Sketchfab suffixes, and the rig lane renames them on import (`BONES` in `episode.py` maps each Mixamo name to its glb joint). The glb also carries two helper roots, `GLTF_created_0_rootJoint` and `_rootJoint_5`, above `mixamorig:Hips`, and one embedded animation, `mixamo.com`.

| Bone | glb joint |
|---|---|
| `mixamorig:Hips` | `mixamorig:Hips_01_20` |
| `mixamorig:Spine` | `mixamorig:Spine_02_21` |
| `mixamorig:Spine1` | `mixamorig:Spine1_03_22` |
| `mixamorig:Spine2` | `mixamorig:Spine2_04_23` |
| `mixamorig:Neck` | `mixamorig:Neck_05_24` |
| `mixamorig:Head` | `mixamorig:Head_06_25` |
| `mixamorig:HeadTop_End` | `mixamorig:HeadTop_End_07_26` |
| `mixamorig:LeftShoulder` | `mixamorig:LeftShoulder_08_27` |
| `mixamorig:LeftArm` | `mixamorig:LeftArm_09_28` |
| `mixamorig:LeftForeArm` | `mixamorig:LeftForeArm_010_29` |
| `mixamorig:LeftHand` | `mixamorig:LeftHand_011_30` |
| `mixamorig:LeftHandIndex1` | `mixamorig:LeftHandIndex1_012_31` |
| `mixamorig:LeftHandIndex2` | `mixamorig:LeftHandIndex2_013_32` |
| `mixamorig:LeftHandIndex3` | `mixamorig:LeftHandIndex3_014_33` |
| `mixamorig:LeftHandIndex4` | `mixamorig:LeftHandIndex4_015_34` |
| `mixamorig:RightShoulder` | `mixamorig:RightShoulder_016_35` |
| `mixamorig:RightArm` | `mixamorig:RightArm_017_36` |
| `mixamorig:RightForeArm` | `mixamorig:RightForeArm_018_37` |
| `mixamorig:RightHand` | `mixamorig:RightHand_019_38` |
| `mixamorig:RightHandIndex1` | `mixamorig:RightHandIndex1_020_39` |
| `mixamorig:RightHandIndex2` | `mixamorig:RightHandIndex2_021_40` |
| `mixamorig:RightHandIndex3` | `mixamorig:RightHandIndex3_022_41` |
| `mixamorig:RightHandIndex4` | `mixamorig:RightHandIndex4_00_42` |
| `mixamorig:LeftUpLeg` | `mixamorig:LeftUpLeg_023_43` |
| `mixamorig:LeftLeg` | `mixamorig:LeftLeg_024_44` |
| `mixamorig:LeftFoot` | `mixamorig:LeftFoot_025_45` |
| `mixamorig:LeftToeBase` | `mixamorig:LeftToeBase_026_46` |
| `mixamorig:LeftToe_End` | `mixamorig:LeftToe_End_027_47` |
| `mixamorig:RightUpLeg` | `mixamorig:RightUpLeg_028_48` |
| `mixamorig:RightLeg` | `mixamorig:RightLeg_029_49` |
| `mixamorig:RightFoot` | `mixamorig:RightFoot_030_50` |
| `mixamorig:RightToeBase` | `mixamorig:RightToeBase_031_51` |
| `mixamorig:RightToe_End` | `mixamorig:RightToe_End_032_52` |

## Prop

A prop is something a character can pick up, such as `burger`. Furniture is part of the room, not a prop. A prop is rendered only in the shots that list it.

| Field | Required | Value |
|---|---|---|
| `id` | yes | prop id from the house or cast library, unique in the shot |
| `mark` / `slot` / `pos` / `held_by` / `on` / `worn_by` | exactly one, unless `states` is given | shorthand for a placement that holds the whole shot; `on` and `worn_by` are `/2` only |
| `hand` | no | with `held_by`: `right` (default) or `left`; in `/2` also `both`, the prop between the holder's two hands (below) |
| `with` | no, `/2` | with `held_by`: `{held_by, hand}`, the second hand that holds the prop, which may be another member's (Two hands, below); `hand` is then `right` or `left` |
| `rotation_deg` | no, `/2` | with `on`: `[x, y, z]` XYZ Euler degrees in the carry point's space (below) |
| `on` | no, `/2` | the id of another prop in the same shot that carries this one (below) |
| `worn_by` | no, `/2` | handle of the cast member who wears the prop on the body, at `spot` (below) |
| `spot` | with `worn_by` | where on the body: `back_pocket`, `front_pocket` or `belt` (`BODY_SPOTS`), and in `/3` `eyes` (`BODY_SPOTS_V3`, on the head bone: glasses that change in the shot, such as the teacher's that crack) |
| `facing` | no, `/2` | the prop's heading in degrees `[0, 360)`, as a cast entry's `facing` (Conventions). It is for a prop on the floor or on furniture, not with a shorthand `held_by`, `on` or `worn_by`. A vehicle faces where it travels while its path moves it, then turns to `facing`. Left out, the prop keeps its model's rest heading |
| `visible` | no | `true` (default) or `false` for a prop that is gone: eaten, or taken out of the picture |
| `states` | instead of the shorthand | list of `{at, mark / slot / pos / held_by / on / worn_by, hand?, spot?, with?, rotation_deg?, visible?}`; the first one is at frame 0 |
| `path` | no, `/2` | as a cast entry's `path`: a list of `{mark or pos, at, reverse?}` with `at > 0` (`reverse` for a `vehicle` only, below), from the prop's single `mark` or `pos` (not with `states`); the prop moves in straight legs at an even speed |
| `vehicle` | no, `/2` | `true` marks the prop as a vehicle, such as the RC truck, that faces where it travels on its path, as a walking character does. Leave it out for any other prop; `false` is a problem |
| `notes` | no | free text |

- `held_by` attaches the prop to the holder's hand bone (`mixamorig:RightHand` or `mixamorig:LeftHand`), at the grip the prop's library entry defines for that hand. The holder must be in the shot's cast. A held prop scales with its holder's role scale.
- Slots are fixed to the room. A prop in a slot is hidden by the furniture itself (the slot's `behind` object in its rest state: a closed cabinet, a lowered cushion), never by `visible: false`, so it shows while that object is open.
- A state switches on its frame, without a tween; the action clip times the reach, so that the prop's switch from a slot into the hand lands on the grab frame. The action library (`channels/roblox-family/actions/library.json`) marks that frame `grab_f`, and the frame a hand lets go `release_f`, each with its `hand`; a prop state goes at the clip's `at` plus that marker frame.
- A handoff is two states: `{"at": 0, "held_by": "big_bro"}`, then `{"at": 14, "held_by": "lil_bro"}`.
- `worn_by` works like `held_by`, with a spot on the body for the hand. It attaches the prop to the wearer's `mixamorig:Hips` bone at the spot's offset (the cast lane places the three spots on the body), so the prop moves with the hips and scales with the wearer's role. The wearer must be in the shot's cast. The transmitter in Dad's back pocket is `{"worn_by": "dad", "spot": "back_pocket"}`. Slipping it in from the hand is two states, `{"at": 0, "held_by": "dad"}` then `{"at": 29, "worn_by": "dad", "spot": "back_pocket"}`, and pulling it out is the reverse.
- Two hands: `"hand": "both"` puts the prop between the holder's two hands. `"with": {"held_by": <handle>, "hand": "right" | "left"}` names the second hand, which may be another member's: for one controller held by two brothers, `{"held_by": "lil_bro", "hand": "right", "with": {"held_by": "big_bro", "hand": "left"}}`. The prop copies the first hand's grip and sits halfway to the second hand's grip. `with` goes only with `held_by`; with it, `hand` is `right` or `left`, and the two hands differ.
- `on` works like `held_by`, with a prop for the holder. It attaches the prop to the carrier at the carry point that the carrier's library entry defines (the truck's bed, a plate's top, the tray's paint well), or on the carrier's top centre when it defines none. The carried prop then follows the carrier wherever it goes: along its `path`, in a hand, or on yet another carrier. The carrier must be listed in the same shot. A prop is never carried by itself or, through others, in a loop. The controller dropping into the truck bed is two states: `{"at": 0, "held_by": "big_bro"}`, then `{"at": 26, "on": "rc_truck"}`. An `on` state may add `rotation_deg`, `[x, y, z]` XYZ Euler degrees in the carry point's space: the controller face-down in the tray is `{"at": 29, "on": "paint_tray", "rotation_deg": [180, 0, 0]}`. The prop turns about the centre of its model's bounding box, and its new bottom rests on the carry point, so a flipped prop lies in the tray rather than under it. `rotation_deg` goes with `on` only.
- A `path` point of a `vehicle` may add `"reverse": true`: the vehicle backs into that point, keeping the heading it had (the truck over Big's foot, 2.15). `reverse` on another prop, or on a cast path, is a problem.

## Insert

A 2D layer that the title-and-inserts lane draws over the picture window.

| Field | Required | Value |
|---|---|---|
| `type` | yes | `phone_screen`, `shatter_card`, `day_night`, `time_card`, `chapter_card` (`/2`), `pov_card` (`/2`, compilation only) |
| `at` | yes | first frame in the shot |
| `frames` | yes | length; `at + frames` stays inside the shot, except for `day_night` (below) |
| `text` | `time_card`, `chapter_card`, `pov_card` | the card's words (e.g. `5 minutes later`); also allowed on `phone_screen`, nowhere else |
| `image` | no | `phone_screen` only (`INSERT_IMAGE`): a picture on the phone, a path relative to the episode folder |
| `notes` | no | free text |

- `phone_screen`: a phone UI filling the window (chat, app, call); an optional `text` gives the one line it shows, and an optional `image` the picture. In a long episode the phone is held up to the lens and never still: it floats hand-held (about ±13 px across, ±10 px up and down and ±0.8°, its phases seeded by the shot id and `at`), pushes in to ×1.05 over the insert, and takes the shot's impulses on top (`punch_in`, `push`, shake and whip); only the shot's `camera_move` drift and push leave it alone. The whole phone stays in the 1920×1080 frame with a 12 px margin: the insert rests at one factor of at most 1 that fits its whole path (the float, the push in and the impulses, a full ×1.35 `punch_in` snap included), so an insert with a big zoom rests smaller and grows into the punch, and the float keeps moving. `props --kind long` gives each `phone_screen` item a `motion` list, one `[right px, down px, scale, clockwise degrees]` per frame of the insert on the 1920×1080 canvas (`shots.insert_motion`).
- `shatter_card`: the frame freezes and shatters into shards.
- `day_night`: clouds sweep across, and the window comes back at the other time of day. The clouds cover the window on the insert's middle frame, `at + frames // 2`, and that frame must be the cut: the insert straddles the end of its shot into the next shot, which must exist, have the other `light` and hold the rest of the insert.
- `time_card`: a "some time later" card in the cartoon time-card style.
- `chapter_card`: the chapter's card, drawn over the running picture for exactly 36 frames (`CHAPTER_CARD_FRAMES`). Its `text` is its shot's chapter `card`: at most 4 words followed by 💀 or 😭.
- `pov_card`: a compilation's gag card (Compilation), 30–75 frames (`POV_CARD_FRAMES`; `style.json` `pov_card` `frames`; the long Format aims at 36–45, `pacing` `pov_card_frames`) from frame 0 of the gag's first shot. Its `text` is its chapter's `pov`. It is a black bar across the top of the frame (`style.json` `pov_card` `bar`, 200 px of 1080) with the `pov` in it, in the Short's title band look (Noto Sans Bold, 72 px shrunk to 56 px or wrapped to at most 2 rows, white with a black outline), over the live, moving picture, which is neither dimmed nor blurred; there is no frozen still. The bar slides down from the top over the card's first 5 frames and back up over its last 5 (`POV_SLIDE_F` in `overlays/src/rbxlong/card.mjs`). The gag's action plays under the card.

The assembler (`overlays/rbxshort.mjs`) counts insert frames from episode frame 0, not from the shot: it takes `at` plus the sum of `frames` of every earlier shot. `cf.rbx.assemble` does that conversion (below).

## Sound hint

A hint for the sound stage, not a mix: the sound stage places the actual bed, hits and interjections after the cut list is locked.

| Field | Required | Value |
|---|---|---|
| `kind` | yes | `bed` (the music bed changes here), `hit` (a hit on a cut or action), `interjection` (a character's wordless sound), `stinger` (a karma or reveal sting), `sfx` (a sound of the world: a fridge door, a cabinet click) |
| `at` | yes | frame in the shot |
| `role` | interjection only | who makes the sound: a handle from the shot's cast, or with `offscreen` any role |
| `offscreen` | no | `true`: the interjection comes from a role that is not in the shot |
| `hint` | no | free text, e.g. `"vine boom"`, `"nooo"` |

## Mix

The sound stage turns the sound hints into `audio/mix.wav` with two commands (`src/cf/rbx/sound.py`). The Library is opened read-only; `--shared-root` and `--db` pick another one.

```
python -m cf.rbx cues <episode.json | video folder> [--force | --upgrade]
python -m cf.rbx mix <episode.json | video folder> [--out <wav>]
```

- **`cues`** drafts `sound.json`, the cue sheet, next to `episode.json`. It keeps an existing sheet unless `--force` is given, so hand edits survive. It prints the hints it could not place: a hint whose text has no `@<category>/<name>` ref the Library resolves (a fridge door, a sniff) goes to `unplaced`; add a cue for it by hand. `--upgrade` rewrites a `cf-rbx-sound/1` sheet as `cf-rbx-sound/2` and anchors bed ends (below), keeping everything else in it.
- **`mix`** drafts the sheet when it is missing, mixes it, prints the length, loudness, the gap report and, for a loop, the seam report, and writes the credit of every used sound to `assets.json` `sounds`; every other key of that file stays.

### Cue sheet

`cf-rbx-sound/2`: `fps`, `cues` and `unplaced`, plus any notes. Like the episode's own sound hints, every frame counts in its shot, so a retime moves every cue with its shot. A cue is:

| Field | Required | Value |
|---|---|---|
| `ref` | yes | the Library ref, e.g. `@sfx/vine-boom-sound-effect-kt89xiq` |
| `kind` | yes | `bed`, `hit`, `interjection`, `stinger` or `sfx` (`SOUND_KINDS`) |
| `shot` | yes | the shot it starts in |
| `at` | yes | its frame in that shot, `0 <= at <` the shot's `frames` |
| `src_start` | no (0) | seconds into the source where it starts |
| `dur` | no (to the source's end) | seconds it plays |
| `until` | no | a bed only, in place of `dur`: `{shot, at}`, the point it plays to, with `at` up to the shot's `frames`, or `"end"`, the episode end however the shots are retimed; `mix` works out `dur` from the current episode |
| `silence_before`, `silence_after` | no (false) | a bed only: `true` marks the silence before this bed (after the bed before it), or after this bed (before the next bed or the episode end), as meant, e.g. a bed that cuts dead before a drop |
| `gain_db` | no (0) | the gain applied to the source |
| `fade_in`, `fade_out` | no (0) | seconds |

An `unplaced` entry has `shot`, `at`, `kind` and `hint`.

A `cf-rbx-sound/1` sheet counts `at` from the episode start and records the episode's `frames` and shot starts (`cuts`). `mix` reads it as version 2, and `cues --upgrade` rewrites it, provided the episode still has that length and those shot starts. Otherwise its frames cannot be moved with their shots, and both refuse it.

How `cues` drafts it:

- **Refs.** A hint's first resolving ref becomes the cue; a `bed` hint may name several, played in order (`@sfx/a into @sfx/b`).
- **Onset.** A cue starts at its source's onset, the first moment above −40 dBFS, so a hit lands on its frame.
- **Gain.** Each cue is brought to its kind's target from the loudness of the window it plays (`src_start` for `dur`): bed −24, hit −16, stinger −15, interjection −14, sfx −18 LUFS. A window under 0.4 s (one loudness block), or a silent one, falls back to the Library's measured loudness of the file, or to a loudnorm measurement of it when the Library has none. The gain is lowered until the window's true peak stays at −1 dBTP, within −30 to +12 dB. The Pack spans about −26 to +5 LUFS, and a song's intro can sit 10 LU under the song, so this step keeps one meme from drowning the next.
- **Length.** A one-shot plays to its end, at most 1.5 s for a hit, 2.5 s for a stinger and 2 s for an interjection or an sfx, with a 0.05 s fade when it is cut.
- **Bed.** A bed hint starts a span that runs to the next bed hint or the episode end.
  - The span plays its songs in order, each as one continuous run to its end, the last one looping. A continuing song is one cue, with one gain and no fades inside it.
  - The run that reaches the span's end is anchored there with `until` (the next bed's frame in its shot, or `"end"` at the episode end). A retime inside the span then moves the bed's end with that boundary.
  - A song used again in a later span continues where it stopped, from its onset once less than 1 s of it is left.
  - When the music would run out less than 0.25 s before the span ends, it starts that much earlier in the source to cover the span, never before its onset. A source too short even for that leaves the rest of the span silent instead of restarting for a few frames.
  - Bed cues fade 0.02 s at both edges.
  - The spans come from the episode's bed hints alone. A span longer than 4 s is one run, and the gap report warns about it.

### Mix

- **Checks.** Before mixing, `mix` checks the sheet against `episode.json`, which places every cue by its shot and sets the length. Nothing is written on a refusal. It refuses:
  - a sheet at another `fps`, or a version 1 sheet it cannot upgrade;
  - a sheet with no cues;
  - each cue that no longer fits: its shot is gone, or `at` is not below the shot's `frames`. Every other cue keeps its place and its hand edits;
  - each bad cue, one line apiece (`cues[k] <ref> <shot>+<at>: …`): a required field missing, an unknown `kind`, a ref not in the Library, a missing file, `at` below 0, a field that is not a number (or is negative), `dur` not above 0, fades longer than `dur`, or a cue that plays past the end of its source;
  - each bed that ends past the next bed, or, without `until`, stops short of it in a later shot while its source has not run out: a retime has moved it off its boundary. `cues --upgrade` anchors every bed that ends, at or after the end of its own shot, on the next bed, on the episode end (as `"end"`, also replacing an older `{last shot, its frames}`), or on a cut before the next bed (a bed that cuts dead with the picture); run it before a retime;
  - each silence of more than 0.25 s (`MIN_PIECE_S`) between a bed and the next bed or the episode end, whatever its cause (a source that ran out, a retime), unless `silence_before` on the next bed or `silence_after` on the bed marks it as meant;
  - a bed whose `until` is gone or not after its start, or that needs more of its source than there is;
  - a raw mix at or below `cf.render_check.SILENCE_LUFS`, before any gain is applied, so silence never becomes amplified noise.
- **Graph.** Per cue: `atrim` from `src_start` for `dur`, 48 kHz stereo, `volume`, `afade`, `adelay` to its episode frame, then `amix normalize=0`, padded and trimmed to exactly the episode (`frames` × 48000 / `fps` samples). A cue that runs past the episode end stops there with a fade of at least 15 ms, and the last 15 ms of the mix fade out.
- **Loudness.** The raw mix gets a gain to −14 LUFS and a 4× oversampled limiter at −2.5 dBFS, then two-pass linear `loudnorm` rounds until it is within ±0.5 LU (`cf.render_check`: `TARGET_LUFS`, `TARGET_TP` − `TP_MARGIN` = −1.5 dBTP, at most `MAX_ROUNDS`). `mix` prints each round's normalization type, and a `- WARN` line when the result is not within ±0.5 LU under −1.5 dBTP. loudnorm falls back to `dynamic` when the measured loudness range is 0 (a steady sound, however long) or when the gain it needs would push the true peak over −1.5 dBTP. The WAV is 16-bit stereo 48 kHz.
- **Ducking.** With the Format's `bed_duck_db` token (`roblox-family-long`: 4 dB), the bed and the other cues are placed on two buses, the bed drops `bed_duck_db` from the start of every other cue for `bed_duck_s` (0.25 s), reached in 10 ms and left over 50 ms (`sound.duck_envelope`; overlapping ducks take the deeper one, and in a loop a duck past the end goes on at the start), and the two buses are summed before the loudness steps. A Format without the token mixes in one graph as before.
- **Warnings.** After the checks, `mix` logs a `- WARN` line, without refusing, for each rolling 60 s with a hit count outside `hits_per_min`, each 1 s with more than `max_hits_per_s`, each gap between non-bed cues over `max_hit_gap_s` that no `silence` range covers, and each bed that runs longer than `bed_change_max_s` without a change (`sound.density_warnings`). After the mix, with `audible_rise_db`, one line names every non-bed cue that lifts the written WAV less than that many dB (`sound.audibility_warnings`; the measure is Pace's). A buried cue needs more gain or a sparser bed under it: ducking alone lowers the bed after the cue and so does not lift a cue that is quieter than the bed.
- **Gap report.** The largest gap between hits (any cue but the bed) and between bed changes, from frame 0 to the end, against 1.5 s and 4 s; a longer gap prints `WARN`. A bed cue that goes on with the same song exactly where the cue before it stopped is not a change.
- **Loop.** A sheet with `"loop": true` at the top makes a seamless loop; without it, `mix` writes the same bytes as before. In a loop:
  - a bed's `until` may come before its start: the bed plays through the episode end and goes on from frame 0, as one cue with one gain. `until` at the cue's own start, or a cue longer than the loop, is refused. `cues --upgrade` keeps a wrapped `until` and hand-set `src_start` values;
  - every cue that runs past the end, bed or one-shot, is laid back onto the start of the mix, not cut, and nothing fades at the end;
  - the limiter and `loudnorm` run on the mix padded with its last second before it and its first second after it, and the padding is trimmed off, so their state is the same on both sides of the seam. A round that falls back to `dynamic` prints a `- WARN`, since its gain then rides differently on the two sides;
  - checks and gaps go around the seam: the bed after the last is the first, a loop later, so a silence at the end and one at the start count as one stretch (`silence_after` on the last bed or `silence_before` on the first marks it as meant), and a wrapped bed must stop before the first bed starts. Hit and bed-change gaps may run from late in the loop to early in it (`to` before `from`); frame 0 is no mark, and a bed that wraps over it, or goes on there with the song that ends the loop, is no change;
  - `mix` prints a `- WARN` for each fade at the seam: `fade_in` on a bed that starts at frame 0 with no bed wrapping over it, or `fade_out` on a bed that ends at the episode end. Drafted beds have 20 ms edge fades, so set those to 0 or wrap the last bed;
  - `mix` prints the seam report (`sound.seam`): the sample jump across the seam against the file's 99.9th-percentile jump between neighbouring samples, and the RMS of the last and first 20 ms against the 250 ms beside each. It is `ok` when the jump is within that percentile and each edge is within 3 dB of its neighbour, else `WARN`.
- **Credits.** `assets.json` `sounds` lists each used sound in order of first use, with these fields:
  - `title` and `page_url`, from the Pack sidecar `_meta/<file>.json` when there is one. The fields are read at the sidecar's top level or under `sidecar`, where the elevenlabs Pack keeps them;
  - `ref`, `pack` and `file`;
  - `licence`: the Library's rights when they are set (not `unknown`), else the sidecar's licence, else `unknown`;
  - `used_as`: the cue kinds.

Then `python -m cf.rbx props … --audio audio/mix.wav` puts the mix into the assembler props.

## Pace

```
python -m cf.rbx pace <video folder | mp4> [--mix <wav>] [--sound <sound.json>] [--episode <episode.json>] [--no-sound] [--chapter <id>] [--out <report.json>]
```

`pace` (`src/cf/rbx/pace.py`) measures a rendered long episode against the acceptance numbers of its Format, the `roblox-family-long` `pacing` and `sound` tokens in `style.json` (the long Format's when there is no episode). A Video folder gives its highest `*-vNN.mp4`, the `mix-vNN.wav` of the same version and its `sound.json` and `episode.json`; an MP4 gives the sheets beside it; a flag overrides each one, and a file that is missing is left out. It writes nothing beside the Video: without `--out` it prints the JSON report, with `--out` it writes it there and prints one `PASS`/`FAIL` line per criterion. Exit 0 when every criterion passes, 1 otherwise.

`--no-sound` skips the sound criteria, and so does an MP4 without an audio stream when no mix is found; the report then has an empty `sound` and says why in `sound_skipped`, and the lines end with `SKIP sound:`. `--chapter <id>` measures one gag, for a pilot: only that chapter's shots, and its frames, from an MP4 of the whole episode or of that chapter alone (anything else is refused); the sheet keeps the cues of its shots, a bed that plays to a shot outside it plays to the chapter's end, the sound (loudness and true peak too) is measured on the chapter's stretch of a whole-episode mix, or on a mix of the chapter alone, and a mix of any other length is refused, and the length is reported as `skipped`.

The report has `video`, `mix`, `sound_sheet`, `episode`, `chapter`, `picture` and `sound` (each criterion `{value, min?, max?, pass}`, some with their detail), `failed` (the names that did not pass) and `pass`.

How the picture is measured:

- **Motion.** Every frame at 30 fps is scaled to 320×180 grey; frame `i` moves when more than `motion_pixel_share` (0.2%) of its pixels differ by more than `motion_pixel_level` (12) between frames `i + 1` and `i − 1`. The two frames on each side of a cut count as moving, and the frames under a `pov_card` are not measured.
- **Still runs** are runs of at least `still_run_f` (15) frames that do not move, all measured: their rate per minute, the rate of those of 1 s or more, the longest, and their share of the measured frames.
- `motion_share` over the whole episode, `gag_motion_share` the worst chapter (`gags` has each one), `card_motion_f` the most frames any card's end waits before the picture moves (the first frame after the card is skipped, as its difference still holds the card).
- From the episode: `validate` (as `python -m cf.rbx validate`: its problems fail, its warnings are counted and listed but pass, since the motion criteria above gate the picture), `median_shot_s`, `long_shot_share` (shots over `long_shot_s`), `shots_over_max` (shots over `max_hold_s`, apart from a shot with `hold` and a card shot within its card plus `card_shot_extra_f`), `impulses_per_shot` (an `impulses` list counts each entry, a single `impulse` one), `wide_share` (shots on `wide`), `pov_card_frames` and `end_face_f` (per chapter, its last shot without `hold`, held from its last face switch).
- From the file: `length_s` (frames at 30 fps), `size` (the final, 3840×2160: the long canvas times `canvases.final.scale`; a 1920×1080 preview fails with a note) and `fps`.

How the sound is measured, on the mix (or the MP4's audio) decoded to 22.05 kHz mono:

- **Audibility.** A non-bed cue's rise is the loudest 20 ms RMS in the 250 ms from its start against the median 20 ms RMS of the 300 ms before it (`sound.rise_db`); it is audible at `audible_rise_db` (3 dB) or more. `audible_share` and `audible_per_min`; `rise_db` lists every cue's rise in time order.
- **From the sheet:** `hits_per_min` (the fewest and most non-bed cues in any rolling 60 s), `hits_per_s_max`, `max_hit_gap_s` (the longest gap between non-bed cues that no `silence` range covers; `gaps` lists those over the token), `interjections_per_min`, `interjections_per_gag` (the fewest in a chapter) and `bed_segment_median_s` (the median run between bed changes, as the gap report counts them).
- **From the signal,** against the 95th percentile of 25 ms frames of 1024 samples: `dead_air_runs`, runs of at least `dead_air_s` (0.3 s) of 100 ms blocks more than 40 dB under it that no `silence` range covers, and `dead_air_share` for reading; `bed_present`, the share of 0.5 s windows whose 10th-percentile frame is within 25 dB of it; `bed_level_db`, the median over 0.5 s windows of the 10th percentile of 20 ms RMS, against the 95th percentile of those.
- `lufs` and `true_peak_db`, from a loudnorm measurement of the mix.

On `lbf-long-02` v05 it reports a still share of 0.263, a median shot of 1.80 s, motion 0.665, a longest still run of 3.33 s, 94% of the cues audible (48 a minute), 6.6 interjections a minute and 1.4% dead air.

## Episode builder

`src/cf/rbx/blender/build.py` builds and renders the shots in Blender, one fresh file per shot, from the series assets (house, cast, action library, faces, props); `src/cf/rbx/plan.py` holds its per-frame planning without Blender. The episode must validate. Run it from the repository root:

```
PYTHONPATH=src blender -b --factory-startup --python-use-system-env --python-exit-code 1 \
    --python src/cf/rbx/blender/build.py -- <episode.json> --out <dir> [--shots s01] [--frames 0-59] [--audio mix.wav] \
    [--size final|preview] [--resume] [--part I/N]
```

- **Render output.** One directory per episode, `<dir>/frames/`, holds one still per episode frame, named by the zero-based episode frame: `0000.png`, `0001.png` … (`.webp` in landscape) A shot with an empty cast still renders its room, so the numbering has no gaps. The builder also writes a contact sheet.
- **Assembler props.** `cf.rbx.assemble` turns the episode and its frames into the props of `overlays/rbxshort.mjs`: title, `layout` (`letterbox` or `full`; rbxshort reads a full Short's frame window from `style.json` `layout_full`, never from the props), fps, the frames directory, the mix WAV, and the inserts with `at` made absolute and `image` resolved against the episode folder. It refuses a frames directory that does not hold exactly frames 0 to N − 1, where N is the sum of the shots' `frames`, and never renumbers. It refuses a `roblox-family-long` episode: rbxshort assembles Shorts, and a long goes to rbxlong. The builder writes `<dir>/rbxshort.json` once the directory is complete; after a partial render, or to change the audio, run `python -m cf.rbx props <episode.json | video folder> --frames <dir>/frames [--audio mix.wav] --out <props.json>`.
- **Aspect.** Shots render with the look preset `look.picture_key(episode)`: `vertical_full` for a full Short, else the episode's `aspect`. `vertical` gives 1080×1290 PNG; `vertical_full` 1080×1920 PNG; `landscape` 1920×1080 lossless WebP (`0000.webp` …). Those are canvas pixels: a final render (`--size final`, the default) writes each still at twice that size, raising `resolution_percentage` for the render only (`render.render_frames(scale=…)`), so the camera view and all the pixel numbers below (window, face zone, aim, `framing.json`) stay in canvas pixels (`shots.canvas_px` reads the resolution and ignores `resolution_percentage`, so a quarter-size `apply_look(preview=True)` aims the same). The assembler then renders the final canvas (`overlays/rbxshort.mjs` and `overlays/rbxlong.mjs` `--canvas final`, the default, Remotion scale 2), which lays these frames on the picture pixel for pixel and draws the title, cards and inserts sharp at 2160×3840 or 3840×2160; `--canvas preview` keeps 1080. All use a vertical 36 mm sensor across the frame window (`look.frame_window`: the whole picture, or for `vertical_full` the 1080×1290 window at y 480 from `style.json`), so a face is the same fraction of the window height. In `vertical_full` every camera grows its sensor to the full height (36 × 1920 / 1290 ≈ 53.58 mm) and shifts it (`shift_y` 165 / 1920) so the window holds exactly the letterbox view at the same lens: every preset, fit, `camera_override`, move and impulse keeps its horizontal view and framing, and the extra rows show the wall and ceiling above and the floor below. All framing math (fits, `frame`, two_shot, pov_hands, drift, room cameras) works in the window. Head aim: in `vertical_full` every camera is then shifted (`shots.aim_shot`) so the shot's heads stay in the face zone (`look.face_zone`: the face keep-in below the title box, x 60–940, y 476–1490, 8 px inside it). The aimed heads are the subject of a `face_xcu`, `medium` or `ots` shot, else the shot's `frame` list, else the whole cast, over every frame of the shot but its exits (below) and its shake frames: the frames a `shake` or `whip` impulse throws the camera sideways on (`shots.jolt_frames`). Heads are boxed whole, even past the canvas edge. Outside a face shot, a head whose own sideways span over the shot is wider than the zone (880 px) is crossing the picture and cannot be held in: it counts for the height only. A span taller or wider than the zone first widens every lens key by one factor until it fits 8 px inside the zone: down to ×0.60 for a camera the rig planned (`shots.RIG_MIN_LENS`), for an authored `camera_override`, which was framed for the old window, down to ×0.75 in a `face_xcu`, `medium` or `ots` shot (`shots.FACE_OVERRIDE_MIN_LENS`) and ×0.80 in any other (`shots.OVERRIDE_MIN_LENS`; `shots.lens_floor`), and never for `pov_hands`. The camera then shifts so the span is centred on `style.json` `layout_full.face_aim_y` (960), or moved just inside the zone when it needs the room (`shift_y`), and slides sideways by the least move that keeps it 8 px inside x 60–940 (`shift_x`); a span between the room inside that margin and the zone width centres on the zone, as does one still too big at the lens floor. The view, moves and impulses stay, so the picture only slides. The build log prints `head aim <shot>: moved …, lens x…` and a `WARN head aim` line whenever the heads still leave the zone after the aim, as at the lens floor. Shifted shots no longer match the letterbox frame. Letterbox and landscape have no aim. The room's `practicals` light at night.
- **Framing.** A full Short's render also writes `<dir>/framing.json` (`cf-rbx-framing/1`, `cf.rbx.zones`): the canvas, the frame window and, per built shot, its start frame, length, camera and each cast member's head box `[x0, y0, x1, y1]` in canvas pixels (y down) on every local frame after the camera's moves and impulses: the head mesh with the hair and accessories that move with it (`cast.head_parts`: meshes on the Head bone or skinned to it), from the vertices past the camera's clip start, clipped to the canvas; null when the head is behind the camera, hidden from it or wholly off the canvas. `cut` lists, per cast member, the local frames on which its head is cut at the canvas edge or by the camera's clip start. `shake` lists the shot's local frames inside a `shake` or `whip` impulse (`shots.jolt_frames`). A render of some shots replaces only their entries.
- **Disk.** Before the first frame, the builder needs 1.25 bytes a pixel for every still it will write (`render.BYTES_PER_PIXEL`, the most measured on real stills: PNG 1.0–1.22, a 4K full-layout frame 7.9–8.3 MiB; lossless WebP 0.6–0.8; about 9.9 MiB a 2160×3840 still) plus 10 GiB free under `--out` (`render.check_render_space`). After the first still of each shot it checks again at that still's measured size ×1.25 (`render.FRAME_MARGIN`) for the frames it has left, later shots included (`render.check_frames_left`), and stops with the numbers when they do not fit.
- **Seats.** The seated clips (tagged `sit`: `sit_sofa`, `sit_idle`, `sit_enter`, `sit_chair_idle`, `pocket_out_seated`) put the hips 0.42 m up at scale 1.0, scaled by the role's `ROLE_SCALE` (Dad 0.47 m, Lil 0.30 m). On a seat mark (`plan.SEAT_HEIGHT_M`: `family_home` `sofa` 0.469 m, kitchen `seat_*` 0.459 m), where the entry stands or its path ends, the root rises by the seat height minus those hips, never below the floor (Dad's hips sit up to 1.1 cm above a seat). The rise eases in and out with the seated clip's weight. The sofa poses fit the dining chairs. A lying clip (tagged `fall` or `floor`: `faceplant`, `lie_floor`) whose body lands on a seat mark, or inside a seat footprint (`plan.SEAT_FOOTPRINT_M`: the `Lounge sofa`) at the path's end plus the clip's `root_offset`, rests on the seat top (0.469 m), so the 1.06 faceplant lands in the cushions.
- **Screens.** A screen prop of the shot shows its `screens` entries from their frames on its `screen` mesh. Each screen of the room (`screens.<surface>` in the set manifest) shows `episode.screen_image` from the shot's first frame and switches on each of the shot's `screens` entries (`cf.rbx.blender.screens.set_image`), lit as an emissive surface.
- **Format style.** The builder reads the frame window, face aim and title box from the episode's Format `style.json` (`zones.episode_style`, `look.use_style`); the family Formats read `formats/roblox-family/style.json` as before.
- **window_out.** A `window_out` shot always takes the room manifest's `cameras.window_out` placement (a `subject` only names the face to aim) and hides what that entry lists under `hide`: the kitchen window pane, the street backdrop it would otherwise look through. Any room camera entry may carry `hide`, a list of object names the builder hides from the render for shots that use that camera (`build.hide_for_camera`); a name the room lacks prints `WARN hide <shot>:`. A room manifest without `cameras.window_out` prints `WARN window_out <shot>:` and the shot falls back to the room's `wide` camera.
- **pov_level.** A `pov_hands` shot with `pov_level` keeps the look level along the subject's heading at the planned eye height (`build.level_pov`, in place of `shots.pov_framing`): the camera steps back from the eye 0.1 m at a time, up to 1 m, to the first place where both hands and the visible props fit 84% of the frame at a lens no wider than 12 mm, so the hands sit low in the frame with the room ahead; when none does it keeps the last place at 12 mm and prints `WARN pov_level <shot>:`.
- **Eyes.** A prop worn on the `eyes` rides the wearer's Head bone, not the Hips (`build.mount_on_eyes`). When the cast has an accessory model of that id (`cast/accessories/<id>.glb`, modelled in Head-bone space, such as `teacher_glasses` and `teacher_glasses_cracked`), the builder imports it as modelled and mounts it with no offset or turn, where the cast build would put it (`build.accessory_object`); the wearer's outfit (`bare_eyes` for the teacher) leaves the cast's own copy off. Otherwise (`build.eye_spot`): its bottom centre sits half its height below the eye line of the face decal (`build.EYES_V`, 0.595 up the decal) on the front of the head, and its axes are the wearer's root axes on the rest pose, so a glasses model facing +Y looks where the face does and turns with the head. A prop worn on the eyes and on another body spot by the same cast member in one shot is refused.
- **Cameras.** `face_xcu` stands in front of the subject's body. It takes the head's look line only when the face pitches hard down or the head looks more than `BODY_TURN_DEG` (90°) away from the body, back over the shoulder, so a head turned aside still reads frontal and a look over the shoulder is not seen from behind. A `wide` whose cast walks out through a door keeps that door in frame: the door's `aperture` from the set manifest, or its mark and leaf pivot from the floor to 2.1 m (`shots.exit_points`). A `doorway` camera takes the room's camera for its door (`room["cameras"][room["doorways"][door]]`).
- **Speed.** A locomotion clip records `travel_mps`, the speed at role scale 1.0 at which the feet do not slide. A locomotion clip without its own `speed` on a moving root plays at the speed that matches its path: the path speed over `travel_mps` × the role scale (`cf.rbx.timing.derive_speeds`). A clip given a `speed` keeps it.
- **look_at.** The head turns toward the named member's head on every frame, up to the head turn limit, over whatever the clips do.
- **Props.** A prop's model sits on its bottom centre, so it rests on its slot or mark. Every prop key is constant: a state switches on its frame.
- **Set copies.** The set bakes its own copies of some library props (`build.SET_PROP_COPIES`: the living room's DualSense and PS5, Lil's lime RC truck). A shot that lists that prop hides the set's copy for the whole shot, so it is never shown twice; a shot that does not list it keeps the set's copy (the console stays under the TV).
- **Vehicles.** A prop with `vehicle: true` and a `path` whose library entry has a `vehicle` (Prop library) drives nose first along its path (`motion.vehicle_track`, `vehicles.animate`, keyed on episode frames through `Clock.at`): it eases off and in, steers round corners, backs into a `reverse` point and rolls its wheels by the distance over `wheel_radius_m`. After the last point it turns to its `facing`. The `facing` of any prop with a library `vehicle` is the heading of its nose. A vehicle without a library `vehicle` slides along its path, and the build log prints a `WARN vehicle` line.
- **Cables.** Each `cables` entry is baked once over the shot's frames (`cable.make`) from the origin (bottom centre) of `prop` to that of `port_prop`. Stretched past `length_m`, the lead stops at full length and the build log prints `WARN cable <shot>:` with the episode frames.
- **Night.** At `light: night` the key and fill dim to greyish blue tints, the picture keeps the look's night `saturation_ratio` of its saturation (so the carpet reads dark blue-grey), the window views darken to the night window tint, and a `pov_hands` shot gets the night hands fill (`hands_fill_watts`) in place of the dimmed face fill. At `light: dark` (`look.json` `lighting.dark`) every lamp is off, the room's practicals too, and the set's self-lit paint (the ceiling panels, the hall's wall glow) dims to the dark `emission_ratio`: a weaker key and fill in moonlit blue tints light the room, the window views glow the moonlit blue tint, and the picture keeps the dark `saturation_ratio`. In `dark`, faces get the face fill at `lighting.dark.face_fill_watts` (9 W; `hands_fill_watts` for `pov_hands`) in the pale moonlit `face_fill_tint`, a gentle lift about twice the old blue fill's light, so hair and clothes keep their hues (Lil's orange hair and yellow shirt do not turn brown and olive) without a spotlight look; it lights only the cast and the props the cast holds or wears (`held_by`, `worn_by` at any frame of the shot), and in `pov_hands` all of the shot's props, so the room stays moonlit blue; a wide or other camera with no face fill of its own gets one too, scaled by the square of its distance to the nearest face over 1.9 m, so faces read while the room stays dark. A dark shot without cast has no face fill.
- **Heights.** The family body is 1.8 m at role scale 1.0 (`cf.rbx.cast.BODY_HEIGHT_M`); the house manifest's `scale` states the same height.
- **Not built yet:** guest roles (the cast lane builds the family roles only). Sound hints are mixed by `cf.rbx mix` (Mix, above), not by the builder.
- **Refusals.** Before rendering anything, the builder refuses shots with a guest role or a face key whose decal is not drawn yet, and lists them. `validate` already reports such a face key as a problem (Face keys, above), or warns when it cannot read the faces manifest.

## Zones

`python -m cf.rbx zones <video> --render vNN` checks a full Short's `framing.json` against the style of the episode's Format (`zones.episode_style`: `formats/<format>/style.json`, `roblox-family` for a version 1 file; `--style` names another; a folder without `episode.json` takes `formats/roblox-family/style.json`). An untitled Format (`roblox-world`, `UNTITLED_FORMATS`) burns no title, so its layout has no title box: the builder aims, checks and draws none (`look.face_zone` is then the whole face keep-in, y 220–1490, and `pov_hands` only keeps its props in the zone). In a titled Format a face box fails a frame when it overlaps the title box (`layout_full.title_box`, x 162–918, y 300–476; touching its edge is fine) or leaves the face keep-in (`safe_zone.face_keep_in`, x 60–940, y 220–1490); a head that is off screen does not count. The check is looser than the aim on purpose: above y 476 a head fails only where it meets the title box, so a head beside it (x < 162 or > 918) passes, while the aim keeps every head below y 476 (`look.face_zone`). A failing frame inside a `shake` or `whip` impulse (`framing.json` `shake`, `shots.jolt_frames`) is printed as `shake` and not counted as a problem. A head walking in or out past the canvas edge is an exit (`zones.exit_frames`), printed as `exit` and not counted as a problem. Each run of consecutive cut frames opens a window that takes in the failing uncut frames next to it while the head's gap to the edge it is clipped at shrinks toward the run, allowing 1 px of backtrack a frame (`zones.EXIT_BACKTRACK_PX`). The clipped edge is the one the box touches within 0.5 px (`zones.CLIPPED_PX`), not the nearest one; at a corner it is the clipped edge across which the head's centre travels most. A run cut only by the camera's clip start, at no canvas edge, is judged by its centre's travel alone: its window takes in the failing frames next to it while the centre keeps travelling the run's way. The window is an exit when the centre of the head's box travels at least max(24 px, 0.15 × the head's median box height) along the axis it travels most on (`zones.EXIT_SPAN_PX`, `zones.EXIT_SPAN_HEIGHTS`); a window shorter than 6 frames also counts the frames just before and after it, so a head crossing the edge in a frame or two is an exit. Inside an exit, 6 or more frames over which the centre (from the frame before them) and the head's side away from the edge stay within 6 px are parked (`zones.PARKED_FRAMES`, `zones.PARKED_SPAN_PX`) and fail as usual; a cut box's centre moves at half the head's speed, so the side away from the edge keeps a slow walk-out from reading as parked. Inside an exit only the head's steady approach from each end of the window counts: from its first frame forward and from its last frame backward, frames count while the head's side away from the edge (in a clip-start window its centre) keeps the way of its first move of 2 px or more, allowing 1 px of backtrack a frame. A head that stops or moves back and forth at the edge fails, even right after walking in, as does one sitting cut off without moving, and nothing is an exit when the cut frames or the exit frames take more than half the shot. An exit frame excuses entering the title box only on a frame the head is cut on. The aim ignores the same exit frames (`zones.exit_frames` on its whole boxes, failing where they leave the face zone), found again after each lens change and once before the shifts, so that a shift pulling an exit frame back into the zone does not make it count, except a face shot's subject, which it holds in on every frame. The aim then checks its placement as `zones` checks the render (`zones.check` on the aimed heads' boxes cut at the canvas). When an aimed head fails it, the shot is aimed again from its planned lens and view, up to 3 times (`shots.AIM_ROUNDS`), holding in every frame that failed so far: such a frame is no exit, and a head crossing the picture wider than the zone counts sideways too, so the lens widens toward its floor. A face shot aimed again keys its shift per frame so its zoom impulses (`punch_in`, `snap_zoom`, `push`; `shots.impulse_zoom`) scale about the centre of its subject's head instead of the lens axis. A shot that passes is left as the first aim placed it; one that still fails keeps whichever of those placements fails the check on the fewest aimed-head frames, and its build line says `re-aimed holding in N frames zones failed` when it was not. A head that still fails prints `WARN head aim` when the aim is clamped at its floor, and the builder prints `WARN zones <shot> frames …` for every run of frames the written `framing.json` fails on, from the same check `zones` runs (`zones.shot_lines`). A `pov_hands` shot frames the hands, not the heads (`shots.pov_framing`, or the override), so it is not aimed at any head: it moves by the least shift that takes every visible head out of the title box while its held props, and the props carried on them (`shots.pov_props`), stay inside the face zone (`shots.pov_shift`, 8 px inside each). Only when no shift does both, it widens its lens by 0.97 a step down to its floor (`shots.POV_WIDEN`, `shots.lens_floor`); when even that fails it keeps its centred view and planned lens and prints `WARN pov aim <shot>:` with the props' span against the zone. Its heads are checked for the title box only (`framing.json` `title_only`, `shots.title_only_heads`), since a head may sit anywhere in a POV but under the title. The `over` head of an `ots` shot, the foreground shoulder that is meant to be cut, is left out of the aim and the check (`framing.json` `skip`, `shots.unchecked_heads`). The zone sheet has one tile per shot at its middle frame with the UI keep-outs shaded (`safe_zone`: top 288, bottom 672, left and right 130, and the right rail 230 wide from y 1150), the keep-in in blue, the title box in yellow and the face boxes in green, red on a failing frame.

## Prop library

`~/Movies/content-factory/channels/roblox-family/props/manifest.json`, schema `cf-rbx-props/1`, read by `cf.rbx.props`. `props` lists one entry per prop id:

| Field | Value |
|---|---|
| `id` | the prop id episodes name |
| `file` | the model (`.glb`), relative to the manifest |
| `size_m` | its largest dimension in metres at role scale 1.0 |
| `grip` | per hand (`right`, `left`): `offset` in metres and `rotation_deg` (XYZ Euler) in the hand bone's space |
| `title`, `author`, `licence`, `source` | the credit line |

A sidecar `extras.json` next to the manifest, with `"schema": "cf-rbx-prop-extras/1"`, maps prop ids to optional fields, so the manifest rows keep their fields. A sidecar without `schema` is read the same; another schema is an error:

| Field | Value |
|---|---|
| `carry` | `[x, y, z]` metres in the prop's space from its bottom centre: where a prop `on` it sits (the truck's bed, a plate's top, the tray's paint well). A carrier without `carry` carries on its top centre |
| `lod_file` | a decimated model at the same size and grip, relative to the manifest (`load_props(prefer_lod=True)`) |
| `screen` | `{object, uv_bounds}`: the model's UV-mapped mesh that a shot's `screens` entries drive when they name the prop id as `surface` (`episode.SCREEN_PROPS`), and its `[u_min, v_min, u_max, v_max]`. The laptop: `Laptop screen`, `[0, 0, 1, 1]` |
| `vehicle` | `{nose, axle, wheel_radius_m, wheels}`: the model's nose axis (`+X`, `-X`, `+Y` or `-Y`), its axle axis across the nose (`X` or `Y`), the wheel radius in metres at `size_m`, and `wheels`, one list of model object names per wheel, the parts that roll together. The RC truck: nose `+X`, axle `Y`, radius 0.098 m, four wheels of tyre, sidewall, beadlock ring, hub, rim and six bolts (`prop_library.VEHICLES`) |

A prop id an episode names that the library lacks renders as a placeholder box.

Office props (`roblox-world`), the laptop and the nameplate with their front (the screen, a crown face) toward the model's −Y, so `facing` is the heading of the one who looks at that front (the laptop's user, the visitor at a desk): `laptop`, open, 0.46 m across, Kenney's Furniture Kit laptop (CC0) with a `screen`; `nameplate`, a black desk plaque with a gold 👑 on both faces and no text; `folder`, a closed manila folder with papers; `coffee_cup`, Kenney's Food Kit coffee cup (CC0). They stand on a slot or a mark.

Rebuild the library with `PYTHONPATH=src blender -b --factory-startup --python-use-system-env --python-exit-code 1 --python src/cf/rbx/blender/prop_library.py -- [--downloads ~/Downloads]`. It copies each model of `cf.rbx.props.CATALOGUE` from the downloads folder, reads the credit from the glb's `asset.extras` (a Kenney model, `prop_library.KENNEY`, is read from its kit under `asset-library/downloads` and credited Kenney, CC0-1.0), and derives the grips that hold the model upright below big_bro's fist in the idle clip.

## Warnings

Warnings never fail. In each shot, two cast members that start on the same mark warn. Across the whole episode, measured at its `fps`:

- total length outside the Format's range, except in a `part`;
- median shot length outside the Format's range;
- in a Format with `max_hold_s`, a shot longer than that without a `hold` reason;
- a first shot whose camera is not `face_xcu`.

The ranges are the `pacing` tokens of the Format's `style.json` (`length_s`, `median_shot_s`, `max_hold_s`). A `/1` file, or a Format without those tokens, keeps `LENGTH_S` 38–45 s and `MEDIAN_SHOT_S` 1.2–1.8 s. `roblox-family-long` sets 230–280 s (3:50–4:40), a median of 1.1–1.5 s and holds of at most 3 s.

When the series action library loads (`validate(doc, library)`; `check_path` loads it), two motion warnings follow:

- a one-shot clip that freezes on its end pose for more than 12 frames (`FROZEN_MAX_F`);
- a run of more than 15 frames (`STILL_MAX_F`) in which nothing moves. Motion is a cast member on a path leg, a one-shot playing or settling, any loop outside `plan.CALM_CLIPS`, the active frames of an impulse (a `punch_in` for its 3-frame snap and 12 frames of its hold, `PUNCH_F` + `FROZEN_MAX_F`, 15 frames at 30 fps), a `camera_move` `push` (a `drift` does not count), and the 9-frame take pop of a strong-face switch. A shot with no cast but an insert, a `set_state` or an impulse does not warn.

### Timing warnings

Checked against the action library and the room manifest of the shot's set, per shot:

- a path leg whose speed differs by more than 20 % from the playing locomotion clip at its role scale and `speed`, or a root that moves while the clip has no `travel_mps`;
- a locomotion clip whose derived speed falls outside 0.5–2.5×: give the path more frames or less distance;
- a prop that switches into a hand more than 2 frames from that hand's `grab_f` in the playing clip, or out of a hand more than 2 frames from its `release_f`.
