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
- Each gag opens on one `pov_card` insert at frame 0 of its first shot, 36–45 frames long (`pacing` `pov_card_frames`; `validate` accepts `pov_card` `frames`, 30–75). The first card is frame 0 of the Video.
- The card is a black bar across the top of the frame (`bar`, 200 px high) with the `pov` in it, the look of the Short's burned title band (`formats/roblox-family/style.json` `title`): Noto Sans Bold 72 px, shrunk to 56 px or wrapped to at most 2 rows (`size`, `size_min`, `max_rows`, `max_w`), white with a black outline (`fill`, `outline`, `outline_px`), the emoji in colour. Unlike the Short's title it shows only while the card does: it slides down from the top over the card's first 5 frames and back up over its last 5. The picture is not dimmed; the bar simply covers its top while on screen. The gag's action starts under the card, and the picture moves within 6 frames of its end (`card_motion_f`).
- The first shot after the card establishes who and where; frame 0 is the card, not a `face_xcu`.

## Length and pacing

`style.json` `pacing`: length 230–280 s (3:50–4:40), median shot 1.1–1.5 s. No shot runs longer than 3 s (`max_hold_s`), apart from a gag's card shot (its card plus at most 45 frames, `card_shot_extra_f`) and the closing, whose `hold` gives the reason. `python -m cf.rbx validate` warns outside these.

## Pacing

Nothing holds still. These targets are measured on the rendered MP4 by `python -m cf.rbx pace` (`docs/rbx-episode.md`, Pace), with their tokens in `style.json` `pacing`:

- Shots: median 1.1–1.5 s; at most 15% over 2 s (`long_shot_s`, `long_shot_share_max`); wides at most 45% of the shots (`wide_share_max`); at least 0.5 camera impulses a shot (`impulses_per_shot_min`).
- Motion: at least 75% of the frames move (`motion_share_min`), and at least 65% in every gag (`gag_motion_share_min`). A frame moves when more than 0.2% of its pixels (`motion_pixel_share`, at 320×180 grey) change by more than 12 levels (`motion_pixel_level`) against two frames back.
- Still runs (15 frames or more without motion, `still_run_f`): at most 5 a minute of 0.5 s or more and 0.5 a minute of 1 s or more, none over 1.4 s, at most 6% of the time (`still_runs_05_per_min_max`, `still_runs_1_per_min_max`, `still_max_s`, `still_share_max`).
- Cards: each POV card 36–45 frames (`pov_card_frames`), and the picture after it moves within 6 frames (`card_motion_f`).
- Gags end on a face held 24–36 frames (`end_face_f`).
- Writing: the cast enters on action by frame 6 and the cut comes at most 8 frames after the last key pose; a shot of 45 frames or more carries two actions, a path or an impulse; background characters play lively loops, never a bare idle; one-shots play at 1.2–1.5× speed; a walk takes at most 30 frames unless it is the gag; establishing shots run 30–45 frames, already moving; reaction close-ups run 12–24 frames, with a `punch_in` on every punchline; time cards last about 1 s.

## Sound recipe

Dense and always on (author decision for v06). Tokens in `style.json` `sound`:

- Hits: 60–80 non-bed cues in any rolling 60 s (`hits_per_min`), at most 4 in any 1 s (`max_hits_per_s`), and no gap over 1.5 s between them outside a marked `silence` (`max_hit_gap_s`). Place a hit on every cut, clip start, face switch and impulse where the gap would pass 1.2 s.
- Interjections: at least 15 a minute and 6 a gag (`interjections_per_min_min`, `interjections_per_gag_min`). Each character keeps a fixed reaction palette for the whole Video (listed in the Video's `brief.md`).
- Audibility: every cue must lift the mix at least 3 dB over the 300 ms before it (`audible_rise_db`), for at least 90% of the cues and 55 a minute (`audible_share_min`, `audible_per_min_min`); `mix` names the buried ones.
- The bed is continuous: present in at least 95% of the time (`bed_present_min`), its median level at least −15.5 dB under the loudest moments (`bed_level_db_min`), and it changes at least every 5 s (`bed_change_max_s`; at least 4 bed segments a gag). It ducks 4 dB for 0.25 s under every other cue (`bed_duck_db`, `bed_duck_s`), in the mixer.
- No dead air outside a marked silence (`dead_air_db`, `dead_air_s`). A silence in the bed longer than 0.25 s (`bed_silence_max_s`) is allowed only when it is marked as meant (`bed_silence_marked_only`), e.g. a dead stop 10–12 frames before a punchline.
- A generic hit (whoosh, pop, click) may repeat after 3 s (`generic_repeat_s`). A meme or stinger never repeats within 20 s (`no_repeat_s`); a role's own palette sound may repeat after 8 s (`palette_repeat_s`).
- The mix never loops (`allow_loop` false). A measured true-peak overshoot is trimmed (`trim_peak_overshoot`).
- Loudness −14 LUFS ±1, true peak ≤ −1 dBTP (`lufs`, `max_tp_db`).

## Acceptance

- `python -m cf.rbx validate` reports no problems; every remaining warning is listed with a reason in the brief.
- `python -m cf.rbx pace <video>` passes every criterion (Pacing and Sound recipe above): length 230–280 s at 30 fps (delivered at 3840×2160), the shot, motion, still-run, card and end-face targets, the sound density, audibility, bed and loudness targets.
- No burned title. Each chapter's card shows once, for 36 frames, with at most 4 words plus 💀 or 😭; in a compilation, each gag's POV card shows once, at its start; no other text except time cards and in-world screens.
- Chapters start at 0:00 and each runs at least 10 s.
- A blind viewer, sound off and with no brief, reads every premise and at least 9 of 10 punchlines.
- The closing hold keeps moving and leaves the end screen space empty.
- The Asset manifest credits every model (CC-BY) and records the source of every sound.
