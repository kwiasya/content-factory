# Format: Roblox family long

- id: `roblox-family-long`; series Lil Bro Files (@lilbrofiles), the long-form sibling of `roblox-family`
- Platform: YouTube long video (landscape), with YouTube chapters and an end screen
- Length: 3:50–4:40 (230–280 s), 30 fps; the final is 3840×2160 (Blender frames at `look.json` `render_scales.final`, `overlays/rbxlong.mjs --canvas final`, the default), laid out in 1920×1080 canvas pixels (`style.json` `canvas`, `canvases`, `pacing`); 1920×1080 (`--size preview`, `--canvas preview`) is for tests only; no padding: a gag is as long as its beats
- Source: picture first, as in `roblox-family`: wordless family sitcom gags acted by Roblox models in the Family Home set, rendered in Blender from rig code; no footage, no AI video
- Script: `episode.json` in the Video folder, `cf-rbx-episode/2` with `"format": "roblox-family-long"`, `"aspect": "landscape"`, `"layout": "full"` and `chapters` (`docs/rbx-episode.md`), checked by `python -m cf.rbx validate`
- Face and voice: no Author face or voice, no narrator, no dialogue; characters react in interjections from a fixed palette each
- Rules: `STYLE.md`; tokens in `style.json` (canvas, pacing, chapter card, POV card, sound). Cast, faces, look and the house rules are those of `formats/roblox-family/STYLE.md` unless `STYLE.md` here says otherwise
- Pipeline: `/produce`, Rig episode (picture-first) chain, as `roblox-family` (`docs/agents/video-chain.md`)
- First Video: `lbf-long-01` ("POV: GTA 6 drops and the house has one controller 💀" in the upload only)

## Structure

One premise played as a chain of chapters. An object (the controller in `lbf-long-01`) passes from room to room and from hand to hand, and each chapter's exit hook is the next chapter's first shot, with no cut in time.

1. **Cold open**: frame 0 is a `face_xcu` already in motion.
2. **Chapters**: seven in `lbf-long-01`, 30–50 s each, each with a want, an escalation, a payoff and an exit hook. A parent decides the turn in most of them.
3. **Plant and payoff**: a gag planted in an early chapter pays off the last one, so the win reads with the sound off.
4. **Closing**: one hold of 5–20 s, marked with `hold`, that leaves a calm part of the frame empty for the YouTube end screen, kept alive by small action beats.

There is no loop tail: a long video does not replay.

## Compilation

The second structure (`"structure": "compilation"`, `docs/rbx-episode.md` Compilation), first used by `lbf-long-02` ("10 Things Every Little Brother Does 💀" in the upload only): about ten separate gags of 20–28 s each, each one a chapter.

1. **POV card**: each gag opens on its POV card (`pov_card`, 36–45 frames, `style.json` `pacing` `pov_card_frames`), a black bar with the `pov` across the top of the moving picture: the gag's action starts under it, and the picture moves within 6 frames of the card's end (`card_motion_f`). The first card sits on frame 0.
2. **Gag**: an establishing shot of 30–45 frames, already moving, that shows who and where with the cast entering on action by frame 6; then the set-up, an escalation (one or two extra beats from the source are allowed) and the payoff. Cut at most 8 frames after the last key pose. Reaction close-ups run 12–24 frames, each punchline with a `punch_in`; the gag ends on a face held 24–36 frames (`end_face_f`) with an impulse.
3. **Closing**: after the last gag, one shot of about 7 s, marked with `hold`, for the end screen: it keeps moving (the family goes to bed, the doors close) and leaves the right two-thirds of the frame empty.

Each YouTube chapter is named by its gag's `pov` line and starts on its card.

## On screen

The picture fills the whole frame (`full` layout). There is no burned title: the title lives in the upload. On screen go only:

- the chapter cards, one per chapter, 4 words or fewer plus 💀 or 😭, drawn for 36 frames over the running picture; in a compilation, the POV cards instead, one per gag, a black bar at the top over the running picture for the card's frames only;
- time cards ("5 minutes later"), about 1 s;
- in-world screens (TV, easel canvas) set by `screens`;
- phone screens.

There is no title card, no captions, no stickers and no end card; the YouTube end screen sits over the closing hold.

## Deviations from author-wide rules

- **No dubs, no subtitle file.** As in `roblox-family`: a wordless Video has nothing to dub or caption.
- **Chapter cards.** The author-wide rule keeps on-screen words minimal for dubs. Each chapter card is at most 4 words, and the cards are the only words besides in-world screens.
- **Meme sounds.** Licences are not checked; each sound's source is recorded in the Asset manifest. Models carry a CC-BY credit line each.

## Files per Video

As in `roblox-family`: `brief.md`, `beats.md`, `episode.json`, `video.json`, the Asset manifest and `renders/` in `~/Movies/content-factory/videos/<slug>/`, plus `chapters.ffmeta` for YouTube chapters. Series assets live once in `~/Movies/content-factory/channels/roblox-family/` (the Family Home set the builder renders in `sets/family_home/`, built from the read-only source in `sets/family-home/`).
