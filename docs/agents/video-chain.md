# Video chain

How `/produce` runs a Video with the four `video-*` agents in `.claude/agents/`: `video-planner` plans, `video-maker` does one stage, `video-checker` checks, `video-context` looks things up. Rules for every stage: `docs/agents/rules.md`. Optional techniques for write, picture, motion and sound: `docs/agents/techniques.md`. Terms: `GLOSSARY.md`.

## Stages

A maker gets one stage (or a named run of them) per launch.

| Stage | Writes | Skills and rules |
|---|---|---|
| footage | `clip_manifest.json`, proxies, `shotlog/*.json` | `/ingest-footage`, `/analyze-clips` |
| capture | real-client game footage (game Formats) | the Format's capture rules |
| write | `script.json` / `vo-lines-<lang>.json` / `toon/episode.json` / `beats.md`; `publish.json` texts, `upload.tags`, `upload.game`, `upload.pinned_comment`, `upload.ab_titles`, cover words | `/write-script` or the Format's rules, `author/` files, `docs/script-schema.md`, `docs/youtube.md`, `docs/youtube-upload.md` |
| sound | `cuts.json`; VO, dubs, stems, `dub/<lang>/vo-<lang>-display.json` (+ `video.json paths.vo_display`); new ElevenLabs SFX/music into the Library (`tools/collect_eleven_audio.py`, then `cf.library index elevenlabs`) | `/beat-grid`, Voice in `rules.md`, `docs/toon-vo.md` for Cartoon |
| picture | Resolve timeline, or the Meme cut mp4 | `/build-reel`, `/meme-cut`, `docs/resolve-rules.md` |
| motion | Remotion / HyperFrames / Toon / Blender compositions and plates; `upload.end_screen.start_s` when it places the end card | `overlays/CLAUDE.md`, `/remotion-best-practices`, `/hyperframes`, `docs/toon.md`, `docs/blender-rules.md` |
| finish | versioned renders and their checks; for YouTube the SRTs (`cf.youtube srt`), covers (`cf.youtube cover`), `upload.end_screen.start_s`, `cf.youtube check` until `ok` | `/render-reel` or the engine's render, `docs/youtube.md`; staging and `/upload-youtube` only on the author's quoted go |

## Chains by Format

| Format | Chain |
|---|---|
| `walk-reel` | footage → write → sound (with a Track) → picture → finish |
| `meme-cut` | `/meme-cut` end to end in one maker |
| `text-list` | write → picture (overlay over the take by hand) → finish |
| `tech-explainer` | write → sound (VO first) → motion → finish |
| `game-mechanics-short`, `game-mechanics-long` | capture → write → capture → sound (EN VO, then dubs after the EN lock) → motion → finish |
| `cartoon` | write (`episode.json`) → sound (character voices) → motion (`cf.toon`) → finish (Resolve assembly) |
| `roblox-family`, `roblox-family-long` (series and channel Lil Bro Files, @lilbrofiles) | write (`episode.json`) → motion (Blender, locks the cut list) → sound (meme music bed, dense SFX) → finish; wordless, no dubs |
| `roblox-world` | write (`vo-lines-en.json`, `episode.json` with `narration` and `cut` anchors) → sound (VO takes, word times, clock, cues, mix) → motion (Blender) → finish (with the EN SRT); the voice sets the clock |
| `travel-long` | the planner names the phase scope |

Not in the table, or two Formats fit: stop and ask the author.

### Roblox stages

The tools per stage, `docs/rbx-episode.md` for the details:

- write: `python -m cf.rbx validate`.
- sound: wordless Formats `python -m cf.rbx cues`, `python -m cf.rbx mix` (sounds from the Library Pack `myinstants-memes`), mix at −14 LUFS; `roblox-world` first `python -m cf.rbx vo fish|words|eleven <video>` and `python -m cf.rbx clock <video> --words <words.json> --write`. A new take (the Fish test pass, then the final ElevenLabs batch) gets its own `words.json`; `clock --words <it> --write` retimes the picture and points `narration.words` at it, so the mix and the SRT use the same take.
- motion: `python -m cf.rbx render` (`src/cf/rbx/blender/build.py`); each build writes a new `renders/vNN/` and never overwrites an earlier one.
- finish: `python -m cf.rbx props` and `node overlays/rbxshort.mjs render` (a long: `python -m cf.rbx props --kind long`, `node overlays/rbxlong.mjs render`), `roblox-world` also `python -m cf.rbx srt <video>`; then `python -m cf.render_check --format <format id>`, which expects the Format's final, 2160×3840 or 3840×2160 (`style.json` `canvas` × `canvases.final.scale`); `--canvas preview` checks a 1080 test render.

Series rules, the loop seam included: `formats/roblox-family/STYLE.md`, `formats/roblox-world/STYLE.md`.

## Loop

1. `video-planner` → its questions go to the author before any video-maker.
2. One `video-maker` per stage, in chain order. `BLOCKED` / `NEEDS_INPUT` → stop and report.
3. `video-checker` after the last stage (or where the plan says). Blocking findings → a video-maker fixes, `video-checker` again; at most 2 rounds, then report to the author.
4. Without the author's go for the whole chain, at most 3 stages run unattended; then report.
5. Outward actions (publish, upload, push, spend, delete) are never a stage on their own: only on the author's go, quoted in the maker's prompt.
