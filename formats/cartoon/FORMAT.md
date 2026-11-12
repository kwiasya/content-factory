# Format: Cartoon

- id: `cartoon`
- Platform: YouTube long 16:9 for the episodes, YouTube Shorts 9:16 cut from the same Scenes; each Short is bait into its long Episode
- Length: Shorts up to 60 s; Episode length set by the story, not padded
- Canvas: 1920×1080 16:9 and 1080×1920 9:16 at 30 fps, both framed from the same Scene layers by their own cameras, never cropped from each other (`style.json` `canvases`)
- Source: code-drawn: Rigs, Plates and Cards built from JSON and SVG, rendered by our own engine; no footage and no AI video; stills from local ComfyUI only as Plate input, processed into the house style (ADR 0016)
- Script: `toon/episode.json` in the Video folder (`cf-episode/1`: Scenes, Shots, lines, camera per aspect, Cards); a Short has its own `episode.json` with aspect 9x16, which may reference an Episode's Scenes; schema `cf-episode/1` in `docs/toon.md`, checked by `python -m cf.toon validate`
- Face and voice: Chatterbox stock voices, one per character; lip-sync later (mouth shapes A–H and X are in the Rig from the start); no Author face or voice
- Structure: a Short opens on a face or the key object with a caption that reads without sound, plays one setup and one punchline with a deadpan hold, and points to its Episode; an Episode runs Scenes that each name one colour preset, alternating the Flat register with rare Splash power moments that cut back to Flat
- Pacing: every Shot changes information; shot length is a result, not a quota (`style.json` `pacing.shot_s`); the deadpan hold after a punchline is binding
- House style: Deadprint, rules in `formats/cartoon/STYLE.md`, values in `formats/cartoon/style.json` `deadprint` (ADR 0009, ADR 0016)
- Style profile: `formats/cartoon/style.json` (full `cf-style/1` profile)
- Pipeline: `cf.toon` compiles `episode.json` into per-Shot render specs; the overlays Toon engine (planned, Remotion) renders each Shot with its camera and animation baked in; house transitions (ink wipe, panel slide, spot flash, halftone dither) are transition clips the Toon engine renders from both Shots' layers; final assembly in DaVinci Resolve as an editable, versioned timeline: hard cuts, the transition clips on a transitions track above them, voice, SFX, music, markers and subtitles placed natively (Resolve's own transitions are not used); all art, voices, SFX and music are our own or licence-checked, each listed in the Video's Asset manifest (ADR 0016)
- Hook library: none yet
- Research rules that apply: 07 (retention), 08 (first 30 s), 09 (structure), 10 (emotion and attention), 11 (short-form: reading speed about 4 words a second, hence captions of at most 4 words in the vertical cut; text on footage within limits), 12 (packaging)
- Safe zone: the vertical one from `docs/research/SYNTHESIS.md` (Оверлеи) with the Shorts top bar, in `style.json` `safe_zone`
- Open research question: the creator-playbooks rule that animation does not transfer to a solo creator (`docs/research/13-creator-playbooks/rules.md`) predates the engine; this Format tests it
- Reference Watchlist: none yet
- First Video: private Bench `videos/bench-last-farm/`: the script and timing of a third-party Short rebuilt in Deadprint to measure the engine; never published
