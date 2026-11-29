# Format: Game-mechanics short

- id: `game-mechanics-short`
- Platform: vertical Shorts (YouTube Shorts first)
- Length: about 90–100 s, 2160×3840 at 30 fps (the 1080×1920 layout rendered at `--scale 2`); the picture loops (below)
- Source: script first. A game scene rendered from the game's own assets and rules as a clean plate (no text layer), with per-frame anchors for the things the narration names; the voice-over drives all timing
- Look: Marker style, `STYLE.md` and `style.json` (the only source of sizes, colours and the seam numbers); renderer: the Remotion composition `GameShort` (`overlays/src/gameshort/`)
- Face and voice: no face, no mascot, no channel name or logo in the picture; one narrator, plus a quoted person's line in its own voice when the story quotes them
- Pipeline: `/produce`, script-first chain (`docs/agents/video-chain.md`)
- First Video: `~/Movies/content-factory/videos/minecraft-wheat/`

## Structure

Hook → era → puzzle → mechanism → test → quote → callback. The quote may sit early as the setup (minecraft-wheat quotes the creator right after the era line); the callback returns to the hook's claim with the count that proves it, and the thesis line ends the Video.

1. **Hook**: the paradox as a statement in the first sentence, spoken right after the opening explosion (first word at about 0.6 s, the scene under the explosion's tail).
2. **Era**: when and how the mechanic entered the game.
3. **Puzzle**: a visible experiment whose result needs explaining.
4. **Mechanism**: how the code decides, step by step, on one object.
5. **Test**: the mechanism shown on a controlled setup, one change at a time.
6. **Quote**: the designer's own words as a card.
7. **Callback**: the hook's claim, now counted; the end explosion starts right after its last word.

## On screen

Per beat: the word-by-word caption, plus the **infographics** the mechanic needs, drawn in marker over the scene: outlines of fields and cells, the section box, marks on every affected object, roll strips, hand-drawn bar counters. Each one shows something the voice says at that moment (a number, an object the game does not draw, a state change) and leaves when the voice moves on. Infographics stay pictures: every label on screen is ≤ 3 words and handwritten (field names, "1 in 3", "≈ 68 s"); a label may follow the game's real state ("1 in 3" → "1 in 6" → "1 in 3").

- Colour: two marker colours, the accent for what the voice points at now and white for the structure around it (`STYLE.md`, Colour).
- Quote card: the quoted line built word by word plus the name in handwriting; no panel. A photo of the quoted person is allowed on the quote card; when no trustworthy photo exists, the card shows a live waveform of the quote's own voice instead (`photo: null, waveform: true`). A Video may have several quote cards (GameShort `quotes`).
- The picture holds only scene, infographics, short labels, the quote card and captions: no hook title, closing question, end card, code cards, text plaques or chips.
- Per Video, `scheme-spec-<version>.json` maps each infographic to the scene code that draws it, its colour and its word anchors (for the motion stage).

## Camera

One continuous move between the scene's own cuts (dips to black at a replant, a rewind or a new set). A cutaway is rare and motivated by a scene event the move cannot show (minecraft-wheat: a low flyover over the beds while the replanted crop starts to grow); it cuts out on that event and returns to the exact camera pose it left, so the continuous move resumes unbroken. Each cutaway's cut out and cut back are anchored to words and listed in the Video's `cuts`.

## Loop

Every Video loops through an explosion seam: the explosion's tail opens the Video under the first spoken line, its attack starts right after the last word and ends the Video, and the last frame flows into the first. Seam frames and clearances: `STYLE.md`, Loop seam.

## Files per Video

In `videos/<slug>/`: `brief.md`, `beats.md` (one row per beat: time, VO line id, scene and camera, the infographics with their colours, labels, why), `cues-<lang>.json` (the GameShort `quote` or `quotes` and `cues` fragment: the quote cards with an optional photo or waveform, and the handwritten labels), `scheme-spec.json` (the infographics, for the motion stage), `sfx-keep.json` (scene sound cues kept or muted against what is drawn), `video.json`; a later version adds `-v<n>` to these names and keeps the earlier files, and the plates (`plates/scene-<lang>.mp4`, `anchors-<lang>.jsonl`, `vo-<lang>.json`).

## Languages

English is the master. Russian and German are adaptations with the same line ids, beats, anchors and note times; only the words, the labels and the quote name change, and caption timing comes from each language's own voice-over.

Voices: RU and DE voice-overs use a narrator voice of our own; the voice of a quoted real person is never imitated, and their line is voiced by the narrator or a neutral second voice (to revisit with the author).
