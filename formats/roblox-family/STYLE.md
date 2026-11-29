# Roblox family: series bible

Series: Lil Bro Files (@lilbrofiles).

Rules of the Format. Values live in `style.json` (layout, title, fonts, colours) and `look.json` (render and look); a number quoted here names its token. Names the episode file uses (roles, rooms, cameras, face keys, inserts) are frozen in `src/cf/rbx/episode.py` and listed in `docs/rbx-episode.md`. If a rule and a token disagree, stop and report.

## Principles

1. Picture first. The gag reads with the sound off: the title states the premise, faces and actions carry the rest.
2. Wordless. Nobody speaks a line; characters react with interjections. No captions.
3. Faces are the punchline. Every reaction is a face key change, cut on.
4. Everything is Roblox. Only Roblox models act; the house looks like a Roblox build.
5. Fast and alive. A shot is short and nothing in it stands still: every cast member moves (the idle layer breathes, looks round and blinks), and the camera may punch in, whip or push on a beat. Energy comes from cuts, faces, motion and sound.

## Cast

Family roles share one body, the Bacon Hair model (skeleton `bacon_hair`, Mixamo bone names), and differ by costume texture, hair and scale only (scale: `ROLE_SCALE` in `src/cf/rbx/episode.py`; lil bro is 0.72). A cast entry may name another `outfit` (pyjamas, Halloween) from the cast lane.

| Role | Look |
|---|---|
| `big_bro` | black shirt, grey pants, brown hair |
| `lil_bro` | yellow outfit, ginger hair |
| `mom` | green striped shirt, red bun |
| `dad` | camo shirt, short hair |
| `grandma` | later episodes |

Guests keep their own models and faces: `noob` (noob_-_roblox, six parts bound to bones), `c00lkid` (c00lkid_forsaken, R6 rig), `roblox_guest` (roblox_-_roblox). Props from the same sources: `cheezburger_roblox` (food), `roblox_bone_armour_with_skull` (Halloween). Not used: Spider-Man, Deadpool, the Halo suit, Noob Experiment. Every model gets a CC-BY credit line in the Video's Asset manifest.

Episode 1 needs `big_bro`, `lil_bro` and `mom`; the others come when an episode needs them.

## House

One set, `house`, with rooms `living_room`, `kitchen`, `bedroom`, `bathroom`, `hallway`, `yard`; episode 1 needs the kitchen and the living room. Furniture from the Kenney Furniture Kit (CC0) on procedural Roblox-style walls and floors: flat colour, faint stud or plank texture, bright painted walls (striped wallpaper, warm beige, orange), wood or carpet floors. Windows show a Poly Haven HDRI. The yard may use Toon Farm greenery. Seasonal decor comes as swappable collections (Halloween, winter). Each room has frozen names (`docs/rbx-episode.md`, Sets and rooms): floor marks where characters stand, slots on or in furniture where props sit, and objects (fridge door, sofa cushion, cabinet doors, room doors) that move between named states. The house lane builds each object as a separate named part with a pivot and lists its transform per state in the room manifest; the episode builder tweens between states where `set_state` says.

## Look

Roblox's own renderer, made a little punchier: saturated colour, a flat key and a soft fill with no deep shadows, bloom on highlights (compositor Glare), no depth of field, no motion blur. Each shot is lit `day` (default) or `night`. Values: `look.json`. Blender renders the whole 1080×1920 frame (`style.json` `layout_full.picture`): the old 1080×1290 view is the frame window inside it (`layout_full.frame_window`, x 0, y 480), and the room above and below it is more wall, ceiling and floor.

## Faces

Faces are decals from our own meme-style library: 512×512 transparent PNG, one file per key, in `~/Movies/content-factory/channels/roblox-family/faces/` with a manifest (key, tags, source). A face switches on a frame and never blends. Exaggerated meme expressions drawn by us; no real trollface or photo meme by default. 30 keys, 16 of them for episode 1 (`docs/rbx-episode.md`). Guests keep their model's face.

## Title and layout

Full layout (`style.json` `layout_full`), the default: the picture fills the 1080×1920 frame, the title sits over it, and no band is drawn. Props carry `"layout": "full"`.

- Title: one line of copy that opens with "POV: " or "When " and ends with 💀 or 😭, e.g. "POV: lil bro hides the last burger from big bro 💀". Mashles27 style: bold sans, white with a 6 px black outline and a soft shadow, top-centred in the title box just under the Shorts top bar (`layout_full.title_box`, x 162–918, y 300–476), wrapped to at most two rows at 72 px, shrunk to no less than 56 px (`style.json` `title_full`). Emoji from Noto Color Emoji. It is on screen from frame 0 to the last frame, over the picture and the inserts, and never moves.
- Safe zone (`style.json` `safe_zone`): text stays inside x 162–918, y 288–1248; faces inside x 60–940, y 220–1490; keep clear of the top 288 px, the bottom 672 px, 130 px at each side and the right rail (230 px wide from y 1150).
- Frame window: 1080×1290 at y 480 (`layout_full.frame_window`). Framing keeps the action in it; inserts centre their content on it.
- Head aim: every shot centres its heads (hair and hats included) on y 960 (`layout_full.face_aim_y`) inside the face keep-in below the title box and slides them inside x 60–940, so no face sits under the title or the bottom UI. The picture slides, the view does not change; heads that do not fit widen the lens, an authored camera by at most ×0.80. A head walking out past the edge is an exit, not a problem.
- Watermark slot: inside the text-safe box (`style.json` `watermark.full_center`), empty until the author asks for a watermark.

Superseded: the letterbox layout (`style.json` `layout` and `title`): a black band on top held the title, the 1080×1290 picture window sat below it and a black band under the window held the watermark slot. On a phone the Shorts UI covered that title. Props without `layout` still render as letterbox, so older Videos re-render unchanged; the long reads `layout` too.

## Shot grammar

- One camera per shot from a preset: `wide`, `medium`, `two_shot`, `floor`, `face_xcu`, `ots`, `pov_hands`, `doorway`. It may move with the shot (`camera_move`: a slight `drift`, the default on a wide, or a `push`) and take up to 3 impulses at least 8 frames apart (`impulses`): `punch_in`, `whip`, `push`, a shake or a snap-zoom.
- Enter on action, cut on the last key pose: a one-shot settles back to its idle, never freezes, and a shot of 45 frames or more carries two actions, a path or an impulse.
- Frame 0 of the Video is a `face_xcu` already in motion.
- Cut on action or on reaction. A face change lands on the cut or on the hit inside the shot.
- 2D inserts cover the whole picture under the title and centre their content on the frame window: `phone_screen` (a phone UI; its top stays at least 16 px below the title box, else it shrinks to 0.9, `style.json` `insert_full`), `shatter_card` (the frame freezes and shatters), `day_night` (clouds wipe to the other time of day across the full height), `time_card` ("5 minutes later").

## Sound recipe

- A continuous meme-music bed that changes every 2–4 s, on a cut.
- A hit every 1–1.5 s, on cuts and actions.
- Interjections from the myinstants-memes Pack and one ElevenLabs interjection set per character, generated once in one batch.
- Karma stingers on reveals and the end.
- Loudness −14 LUFS ±1, true peak ≤ −1 dBTP.

## Loop

Every episode ends on a loop tail: its last frame hands back to frame 0, so the platform's replay reads as one continuous moment. Reference: episode 1 v06 (`rbx-ep01-last-burger`, shots s30, s31, s01).

- **Bridge**: a story beat motivates the restart. Ep 1: s29 is the karma beat, s30 is Mom's closing face and ends on `day_night` clouds, and s31 is the next morning, lil bro at it again.
- **Picture**: the last shot repeats frame 0's shot. It uses the same set, room, mark and pose as s01, ends on frame 0's face, and has a `camera_override` equal to s01's resolved camera, read from the camera in the built `s01.blend` (ep 1: s31, 36 frames, `sneak_peek` slowed to a hold). The seam passes when SSIM(last frame, frame 0) is at least the 10th percentile of consecutive-frame SSIM inside those two shots. No face switches in the last 12 frames.
- **Sound**: `sound.json` has `"loop": true`, which puts `python -m cf.rbx mix` in loop mode. The last bed wraps across the seam as one cue with no fade there, frame 0 carries no hit, and `python -m cf.rbx mix` prints the seam report.
- **Length**: the tail counts toward the 38–45 s.
- **Check**: the finish stage builds `seam-test.mp4` (the last 2 s and then the first 2 s) and `loop3.mp4` (three plays end to end). Neither has a command yet: build both by hand from the rendered frames and the WAV, never by joining MP4s; video-checker measures the seam on the WAV and on the decoded MP4.

## Templates

Each episode plays one template; the title names it.

- **Hide and find**: one side hides something, the other finds it each time, bigger each time; an authority ends it.
- **Rule break**: a parent's rule, the kids break it in rising ways; the parent catches the last one.
- **Swap**: the kids trade places or roles; it backfires on both.

## Length and pacing

38–45 s; median shot 1.2–1.8 s, which gives about 26–32 shots. `python -m cf.rbx validate` warns outside these.

## Acceptance

A finished Video passes all of these:

- `python -m cf.rbx validate` reports no problems and no warnings.
- Length 38–45 s, laid out at 1080×1920 and delivered at 2160×3840; median shot 1.2–1.8 s; frame 0 a `face_xcu` in motion.
- Title on every frame, at most two rows, inside the title box; no other text except time cards and phone screens.
- Faces and action inside the safe zone; the watermark slot is empty.
- Every shot has at most 3 camera impulses, at least 8 frames apart.
- Loudness −14 LUFS ±1, true peak ≤ −1 dBTP; a hit at least every 1.5 s and a bed change at least every 4 s.
- The loop seam passes (Loop): SSIM at the seam, no face switch in the last 12 frames, `"loop": true` with the bed wrapping and no hit on frame 0; `seam-test.mp4` and `loop3.mp4` exist.
- The Asset manifest credits every model (CC-BY) and records the source of every sound.
