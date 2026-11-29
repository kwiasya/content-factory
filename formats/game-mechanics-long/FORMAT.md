# Format: Game-mechanics long

- id: `game-mechanics-long`
- Platform: YouTube long, 16:9. One upload carries the EN voice plus dub audio tracks (RU, UK, DE at least)
- Length: about 12 min or more of narration at the house tempo, about 170 spoken words a minute with the gap table below, fitted to `duke-build-long` v3's final clock. Material sets the length; there is no padding
- Canvas: `formats/game-mechanics-short/style.json#long_16x9`, a 1920×1080 layout rendered at `--scale 2` to 3840×2160, 30 fps, SDR Rec.709
- Renderer: the Remotion composition `GameLong` (`overlays/src/gamelong/`), rendered with captions off (`showCaptions: false`). Look: Marker style (`formats/game-mechanics-short/STYLE.md`), with colours, fonts and hand text from that `style.json`. Its `long_16x9` keys override the canvas, safe zone, cards, corner tag, timeline, diagram, cta and quote placement
- Source: script first. Three kinds of picture:
  1. clips recorded from the real client;
  2. renders from our own engine, drawing the game's own data or worlds exported from its real generator;
  3. DiagramView diagrams and Marker plates.
- Face and voice: no face, no mascot, no logo. One narrator: EN ElevenLabs `auq43ws1oslv0tO4BDa7`, RU `LoUhJTipfY14nZ07pnKn`. A quoted person's written words are read by a library voice the author picks, never an imitation
- Pipeline: `/produce`, script-first chain (`docs/agents/video-chain.md`). For a game with a real client, the planner names a capture run before and after the writer, so the T-tests pass before the voice is locked
- Precedent: `videos/duke-build-long/` (v3, the GameLong kit's first Video). First Video in this Format: `videos/minecraft-edge-long/`

## Structure

Hook → the rule → stop 1 … stop N → closing. Chapters equal cards.

1. **Hook.**
   - It makes a statement with numbers, with no question and no "!". The first word lands at 1 s or earlier (`first_word_s` 0.6).
   - A real-game proof shot appears within the first 60 s, ideally under the first word.
   - The hook opens loops (claims that named stops pay off later), says that one rule explains almost every number, and names the route of the stops. The REAL and RENDER icons pulse once, silently, the first time they appear; the voice does not explain them.
   - It runs about 60 s and has no card.
2. **The rule, taught once.**
   - One chapter, about 2 min, early. It is the one mechanism that every later stop is a case of.
   - It ends by naming stop 1.
   - Later stops point back to the rule in one line each ("those 12 bits again"). They never re-teach it.
3. **N stops**, usually 5–7.
   - Each stop is one claim, its proof in the real game where the game can show it, its source, and a one-line bridge to the next stop.
   - Stops escalate in distance, size or surprise. The last stop is the biggest payoff.
   - A stop that rests on a failed test is cut or merged, never kept on wording alone.
4. **Mid-video re-hook.**
   - At 40–55 % of the runtime, one line reopens a story the viewer thinks is closed ("That's where the story usually ends. It doesn't."). Then the proof follows at once.
5. **One cta diagram.**
   - One mid-roll ask, right after the re-hook pays off, as the GameLong `cta` diagram (style `long_16x9.cta`).
   - It is the only like and subscribe prompt in the picture. The line names a concrete payoff and avoids the phrase "like and subscribe".
6. **Closing.**
   - One closing line that returns to the hook's claim. There is no recap.
   - Then one call to action that names an action and its payoff, with the same question as the pinned comment.
   - The end screen follows.

A **refrain number** (one number from the hook) comes back in at least 4 chapters, said the same way each time.

## Chapters and cards

- Each part after the hook opens with a card: "N/total" small on top with a map-pin icon, and the stop's **number** as the title. "The rule" card has words only. Cards are handwritten with no panel, about 1.5 s, over the previous part's last shot slowed (`long_16x9.card`), never on black.
- The card carries a small recurring map of the stops (a ruler, a route or a level map) with this stop's pin lit. The same map is the roadmap in the hook.
- A corner tag after each card is optional (`long_16x9.corner_tag`, 4 s), with the number only.
- YouTube chapters in the description equal the cards: "N/total · <number> · <2–4 words>", one per language. The first is at 0:00, each lasts at least 10 s, and the timestamp is the card's first frame from the final clock.

## End screen

- About 12 s after the last word, with no black tail: 2 video tiles in the upper half and the subscribe element centred below, over the recurring map dimmed to about 45 %.
- The tile zones stay free of labels and motion.
- The closing line does not name the tiles, so any linked video fits.
- The publish pack gives the start time and the zones, and the author places the elements in Studio.

## Search

- The writer names in `brief.md` 3 search queries the Video should win; the title and the first two lines of the description carry their words.

## Shorts from the long

- Every long video is cut into Shorts afterwards. The writer lists 4–6 candidates in `brief.md` as line ranges: a self-contained claim plus proof plus payoff, 30–60 s of the long's own VO.
- A Short re-uses the long's VO takes, picture and honesty icons, reframed to the GameShort layout (1080×1920, rendered at `--scale 2` to 2160×3840). It gets its own first line only when the cut needs one, voiced in the same batch rules.
- A Short never carries a fact that the long video's checks did not cover.

## Dub-ready rules

- On screen: labels of 3 words or fewer, mostly numbers, units, version names and icons. Meaning is carried by diagrams, arrows, bars, rulers and icons, not by sentences.
- Game text shown verbatim (a splash, a menu, an error) is the only exception, and it is shown as game text, not as a caption.
- No burned captions in the long video or its Shorts.
- Quote cards show the speaker's name and year with a live waveform of the quote's own voice. The words are not printed on the card (they are in the SRT and in each dub's voice). A photo only when a trustworthy one exists.
- Voice: short declarative sentences that translate well. Every number has one spoken form (`say`) used everywhere, with digits in `text`. Sentences never depend on English wordplay for their point.
- Timing is voice first: one natural tempo per role, and picture retimes to the voice. Gaps leave room for longer translated lines on the same beats.
- Deliverables per Video: the EN SRT from the final VO clock (written text, not TTS respellings, at most 2 lines of 42 chars, quote cues named), an **M&E stem** (music and effects, no voice) and a **voice stem**, a mix of the Video's exact length, and a title and description per language.

## Honesty labels

- Every shot that shows the game carries a small corner icon, with no words:
  - **REAL** (a video camera with a red record dot) for a clip recorded from the real client;
  - **RENDER** (an isometric wireframe cube) for our engine.
  - Diagrams and quote cards carry none.
- Real proof plays full frame, as the shot itself, with the REAL icon on for every line it proves; a diagram may sit over it dimmed. A framed inset is only for an A/B comparison (two states side by side), never to show proof.
- **The script never talks about how the video was made.** No "we", "our", setup, tools, servers or capture method in the voice or on screen. Honesty lives in the icons and the description, which says in each language what the icons mean and how the real-game shots were made.
- Nothing rendered is called gameplay or a recording. A real clip names its version in `capture/<id>.json` (client build, server, world, coordinates, commands, method) and in `beats.md`.
- A player moved by a save edit or a teleport, or a world changed by a debug flag, is still described truthfully, as a fact about the game ("The player was placed at this spot", "Turn it on, and the wrap is skipped"), never hidden and never as "we".

## Facts

- Every spoken claim traces to the Video's `research.md` and is tagged there [V] verified, [T] needs an in-game test, or [F] folklore.
- [F] is never said as fact. A line resting on a [T] is marked `[needs T#]` in the script and carries `needs` in `vo-lines-<lang>.json`. It is locked only after that test passes, and `script-<lang>.md` gives each one a fallback.
- Where other videos got a fact wrong, the script says what the game does and what was claimed, with no channel name, title or footage.
- Quotes are verbatim from `sources/`, used sparingly (3–5 per video), each with its source in the script and the description.
- Originality: no 6-word run shared with the reference transcripts the planner pulled. The writer runs the n-gram check and reports the count.

## Gap table (seconds before a line)

- 0.25 inside a beat;
- 0.5 between beats;
- 0.6 around a quote;
- 1.0 around the re-hook, the mid-roll ask and the closing;
- 2.2 before a part with a card (card about 1.5 s plus the cut, as in Duke v3).

## Files per Video

In `videos/<slug>/`:

| File | What |
|---|---|
| `brief.md` | Promise, viewer, stops, decisions, Shorts candidates |
| `research.md`, `sources/` | The fact base |
| `measurements.md`, `capture/<id>.json` | Every capture and its method |
| `script-<lang>.md` | Hook in full, chapters and times, the [needs T#] list, claims checked, every line with shot, source and honesty |
| `voiceover-<lang>.md` | Spoken words only |
| `vo-lines-<lang>.json` | Same shape as Duke v3: id `cNN.lNN` or `cNN.qNN`, chapter, part, beat, speaker, text, `say`, tag, `gap_before_s`, `needs`, quote source; parts with `card` and the end screen |
| `vo-est-<lang>.json` | The writer's estimated clock |
| `beats.md` | Per line: shot, source (real clip id, `capture:T#`, render, diagram kind) and honesty icon |
| GameLong files, after the writer | `cues/chNN-<lang>.json`, `sound-*.json`, `publish-<lang>.md`, `subtitles/<slug>-<lang>.srt`, stems |

A later version adds `-v<n>` to these names and keeps the earlier files.

## Languages

English is the master. Dub audio tracks run over the same picture, made from the voice stem's line ids with the same beats and gaps, from ElevenLabs or locally from Fish S2 Pro. RU, UK and DE exist; duke-build-long adds es, pt, fr, it, ja, ko, tr, pl, hi and ar. Each Dub language may have its own SRT, built from its display clock (`docs/youtube.md`). Only the spoken words and the per-language title, description and chapters change; the picture does not.
