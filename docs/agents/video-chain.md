# Video chain

How `/produce` runs a Video with the four `video-*` agents in `.claude/agents/`: `video-planner` plans, `video-maker` does one stage, `video-checker` checks, `video-context` looks things up. Rules for every stage: `docs/agents/rules.md`. Terms: `GLOSSARY.md`.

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
| `roblox-family`, `roblox-family-long` | write (`beats.md`) → motion (Blender) → sound (meme music bed, dense SFX) → finish; wordless, no dubs |
| `travel-long` | the planner names the phase scope |

Not in the table, or two Formats fit: stop and ask the author.

## Loop

1. `video-planner` → its questions go to the author before any video-maker.
2. One `video-maker` per stage, in chain order. `BLOCKED` / `NEEDS_INPUT` → stop and report.
3. `video-checker` after the last stage (or where the plan says). Blocking findings → a video-maker fixes, `video-checker` again; at most 2 rounds, then report to the author.
4. Without the author's go for the whole chain, at most 3 stages run unattended; then report.
5. Outward actions (publish, upload, push, spend, delete) are never a stage on their own: only on the author's go, quoted in the maker's prompt.
