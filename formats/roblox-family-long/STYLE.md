# Roblox family long: series bible

Rules of the long Format. Values live in `style.json`; a number quoted here names its token. Cast, faces, look, house conventions and the shot grammar are those of `formats/roblox-family/STYLE.md`, with the changes below. Frozen names (sets, rooms, marks, doors, objects, screens, inserts) are in `src/cf/rbx/episode.py` and listed in `docs/rbx-episode.md`. If a rule and a token disagree, stop and report.

## Layout

`full` layout (`style.json` `layout`): the 1920×1080 picture fills the frame, with no bands, no title and no watermark slot. Camera presets frame for 16:9.

## Set

The Family Home set, `family_home`, with rooms `living`, `lil`, `kitchen`, `hall`, `mom`, `big` and `dad` (the bath is no room: only its door, `bath_door`, at the end of the hall, with the bath seen through it). Its marks, doors, objects and screens are frozen in `docs/rbx-episode.md` (Set `family_home`).

## Chapters

- Every shot belongs to a chapter (`chapters`, shot `chapter`), and the chapters run in order.
- Each chapter shows its card once, as a `chapter_card` insert: at most 4 words plus 💀 or 😭, for 36 frames (`style.json` `chapter_card`) while the picture keeps running. Frame 0 stays clean, so the first chapter's card goes on a later shot.
- The chapter `title` is the YouTube chapter name and may be longer than the card.

## Compilation

A compilation (`"structure": "compilation"`) is a run of separate gags, one chapter each, with no chapter cards:

- Each chapter is `{id, pov}`. The `pov` is one line of at most 8 words after an optional `POV:`, then 💀 or 😭 (`style.json` `pov_card` `max_words`, `emoji`). It is also the YouTube chapter name.
- Each gag opens on one `pov_card` insert at frame 0 of its first shot, 54–75 frames long (`pov_card` `frames`). The first card is frame 0 of the Video.
- The card fills the frame: the `pov` in at most 2 rows (`max_rows`), white with a dark outline (`fill`, `outline`, `outline_px`), the emoji in colour, over a still of the shot's first frame after the card, dimmed (`still_dim`) and blurred (`still_blur_px`). The shot's action starts at the card's end: under the card the cast holds an idle clip or a pose with its frame-0 faces, and `validate` warns about anything that starts earlier.
- The first shot after the card establishes who and where; frame 0 is the card, not a `face_xcu`.

## Length and pacing

`style.json` `pacing`: length 290–310 s (4:50–5:10), median shot 1.4–2.6 s. No shot holds longer than 6 s (`max_hold_s`) unless its `hold` field gives the reason, as the closing hold does. `python -m cf.rbx validate` warns outside these.

## Sound recipe

The long Format keeps the Short's density (author decision): about 50 hits a minute, as `beats.md` places them. Its tokens are in `style.json` `sound`:

- Hits: 35–65 per minute in any rolling 60 s (`hits_per_min`), at most 4 in any 1 s (`max_hits_per_s`). Both only warn.
- A generic hit (whoosh, pop, click) may repeat after 3 s (`generic_repeat_s`). A meme or stinger never repeats within 20 s (`no_repeat_s`); a role's own palette sound may repeat after 8 s (`palette_repeat_s`).
- The mix never loops (`allow_loop` false): the bed runs once through the 5 minutes. A measured true-peak overshoot is trimmed (`trim_peak_overshoot`).
- The bed changes on beat turns. A silence in the bed longer than 0.25 s (`bed_silence_max_s`) is allowed only when it is marked as meant (`bed_silence_marked_only`), e.g. a dead stop 10–12 frames before a punchline.
- Each character keeps a fixed reaction palette for the whole Video (listed in the Video's `brief.md`).
- Loudness −14 LUFS ±1, true peak ≤ −1 dBTP.

## Acceptance

- `python -m cf.rbx validate` reports no problems and no warnings.
- Length 4:50–5:10 at 1920×1080; median shot 1.4–2.6 s; no unmarked hold over 6 s; frame 0 a `face_xcu` in motion (a compilation opens on its first POV card).
- No burned title. Each chapter's card shows once, for 36 frames, with at most 4 words plus 💀 or 😭; in a compilation, each gag's POV card shows once, at its start.
- The sound density rules above hold.
- The closing hold leaves the end screen space empty.
- The Asset manifest credits every model (CC-BY) and records the source of every sound.
