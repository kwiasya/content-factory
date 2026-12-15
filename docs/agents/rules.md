# Production rules

The author's standing rules for every Video. A Format's `FORMAT.md` may override one only by saying so.

## Picture

- Every final is true 4K: Shorts 2160×3840, longs 3840×2160. 1080 is for tests and previews only. Check the size before staging.
- No burned captions on any video: one YouTube upload carries several dub tracks. Labels, cards and diagrams stay.
- Few on-screen words: meaning goes into pictures, icons, arrows, numbers and moving diagrams, so dubs work. Minimal means less text, not fewer infographics.
- No static frame longer than 3–5 s. Liveliness comes first from content (camera moves, gameplay, draw-on, cuts). A slow push-in on a still is fine where the shot calls for it, not as the default on every picture.
- No debug HUD or REAL/RENDER corner icons in captures. No jump cut between two near-identical views.

## Voice

- The voice sets the timing: one natural tempo per role, the picture retimes to the voice. Never fit takes to fixed shot lengths.
- EN voice-over: ElevenLabs (key in `<shared root>/secrets.env`). Gather every changed line first, then generate once. One take per line, used as is: no candidate pools, retakes or ASR/WER checks; alignment only for timing.
- Before an ElevenLabs batch, re-check its current docs: `eleven_v4`, paragraph chunks, few varied tags, no `style`/`speed`, a pronunciation dictionary for names.
- Narrator voices on the author's channel: EN `auq43ws1oslv0tO4BDa7`, RU `LoUhJTipfY14nZ07pnKn`.
- Dubs: 13 languages besides EN (ru, uk, de, fr, es, pt, it, ja, ko, tr, pl, hi, ar) with local Fish S2 Pro, by `~/Movies/content-factory/videos/duke-bugs-long/dub/README.md`. Fit by text tiers only; never stretch or trim audio. UK goes through HolosTTS MLX (`.venv-uk-holos`, voice `narrator-uk-duke`): names in Cyrillic and `+` stress marks on risky words. Never accept a uk take detected as ru.
- Deliver an M&E stem and a voice stem.

## YouTube

- An EN SRT with every upload, from the final VO clock (written text, at most 2 lines of 42 characters).
- "Altered or synthetic content": No.
- Staging (`cf.publish`) and upload only on the author's go in this session; going public only on its own go.

## Machine

- Blender: count only our own background runs (up to 3 renders plus short tests). Never touch the GUI Blender, never wait on it.
- Resolve: launch it, make smoke projects and run probes freely; never delete the author's projects.
- Every file the author should open goes into the report as a `file://` link (spaces and Cyrillic URL-encoded).
