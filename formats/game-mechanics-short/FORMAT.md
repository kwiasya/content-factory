# Format: Game-mechanics short

- id: `game-mechanics-short`
- Platform: vertical Shorts (YouTube Shorts first)
- Length: about 90–100 s, 1080×1920 at 30 fps; the picture loops (below)
- Source: script first. A game scene rendered from the game's own assets and rules as a clean plate (no text layer), with per-frame anchors for the things the narration names; the voice-over drives all timing
- Look: Marker style, `STYLE.md` and `style.json` (the only source of sizes, colours and the seam numbers); renderer: the Remotion composition `GameShort` (`overlays/src/gameshort/`)
- Face and voice: no face, no mascot, no channel name or logo in the picture; one narrator, plus a quoted person's line in its own voice when the story quotes them
- Pipeline: `/produce`, script-first chain (`docs/agents/video-chain.md`)
- First Video: `~/Movies/content-factory/videos/minecraft-wheat/`

## Structure

Hook → era → puzzle → mechanism → test → quote → callback → closing question. The quote may sit early as the setup (minecraft-wheat quotes the creator right after the era line); the callback returns to the hook's claim with the count that proves it.

1. **Hook**: the paradox as a statement in the first sentence; the hook title says it on screen during the opening explosion.
2. **Era**: when and how the mechanic entered the game.
3. **Puzzle**: a visible experiment whose result needs explaining.
4. **Mechanism**: how the code decides, step by step, on one object.
5. **Test**: the mechanism shown on a controlled setup, one change at a time.
6. **Quote**: the designer's own words as a card.
7. **Callback**: the hook's claim, now counted.
8. **Closing question**: a choice the viewer makes in their own game.

## On screen

The minimum per beat: the word-by-word caption, plus at most ONE marker note (loop, arrow, underline or handwritten figure; label ≤ 3 words) pointing at a named anchor. A note earns its place only where it explains the mechanic: a number the voice says, an object the scene no longer draws, a state change. Most beats carry none. A note may come back on the same anchor to follow the game's real state (minecraft-wheat's `×½`); that is still one note.

- Hook title only on the hook; statement, ≤ 7 words, no exclamation mark.
- Quote card: the quoted line built word by word plus the name in handwriting; no photo, no panel.
- Closing question: handwritten, ≤ 7 words, balanced lines, at the end before the explosion.
- No end card, code cards, panels, chips or counters.

## Loop

Every Video loops through an explosion seam: the explosion's tail opens the Video under the hook title, its attack ends it, and the last frame flows into the first. Seam frames and clearances: `STYLE.md`, Loop seam.

## Files per Video

In `videos/<slug>/`: `brief.md`, `beats.md` (one row per beat: time, VO line id, scene, the note or none, why), `cues-<lang>.json` (the GameShort `title`, `quote`, `question`, `cues` fragment), `sfx-keep.json` (scene sound cues kept or muted against the notes), `video.json`, and the plates (`plates/scene-<lang>.mp4`, `anchors-<lang>.jsonl`, `vo-<lang>.json`).

## Languages

English is the master. Russian and German are adaptations with the same line ids, beats, anchors and note times; only the words, the labels and the title, quote and question texts change, and caption timing comes from each language's own voice-over.

Voices: RU and DE voice-overs use a narrator voice of our own; the voice of a quoted real person is never imitated, and their line is voiced by the narrator or a neutral second voice (to revisit with the author).
