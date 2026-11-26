# Format: Roblox world

- id: `roblox-world`; a spin-off of `roblox-family` (Lil Bro Files): narrated "In this world…" Roblox Shorts
- Platform: vertical Shorts (YouTube Shorts first)
- Length: 50–55 s, median shot 0.9–1.2 s (`style.json` `pacing`); test renders 1080×1920, finals 2160×3840 (`canvases`), 30 fps
- Source: picture after voice. A first-person narrator states one absurd rule of a made-up Roblox town, and Roblox models act it out in the town and in the Family Home, rendered in Blender from rig code; no footage, no AI video
- Script: `episode.json` in the Video folder, `cf-rbx-episode/3` with `"format": "roblox-world"`, `"aspect": "vertical"`, `"layout": "full"` and a `narration` (`docs/rbx-episode.md`, Version 3), checked by `python -m cf.rbx validate`; the narration lines live in `vo-lines-en.json`
- Voice: one narrator, never on screen (at most his hands in a `pov_hands` shot). Test takes from local Fish S2 Pro cloned from `voices/narrator-en-duke/`; the final takes from the author's ElevenLabs EN narrator, all lines in one batch, one take per line, used as is
- Rules: `STYLE.md`; tokens in `style.json` (canvas and canvases, the shared full layout, safe zone, fonts and colours of `roblox-family`, pacing, narration, bubble, sound). Cast, faces, look and house rules are those of `formats/roblox-family/STYLE.md` unless `STYLE.md` here says otherwise
- Pipeline: `/produce`, Narrated rig episode chain: video-planner → video-writer → video-sound (VO takes, word times, `python -m cf.rbx clock`, cues, mix) → video-motion → video-finish (with the EN SRT) → video-checker (`docs/agents/video-chain.md`)
- First Video: `rbx-meme-town` ("In this world, everyone speaks in meme sounds 💀" in the upload only)

## Structure

The "In this world" anthology: one rule, stated in the first 3 s, played across town.

1. **Rule**: the narrator states the rule over the opening shots ("In this world, nobody talks.").
2. **Vignettes**: three or four town scenes of 3–6 s, a new place each, where the rule plays out; each joke is a meme sound plus a plain gloss, a number or the picture.
3. **Family**: one segment with the Lil Bro family, at home.
4. **Escalation**: one town-wide event.
5. **Twist**: the rule turns on the narrator.
6. **CTA**: a comment call tied to the rule.

There is no loop tail (`sound.allow_loop` false): the anthology ends on its CTA.

## On screen

Full screen, 1080×1920 at test and 2160×3840 in the final. On screen go only:

- emoji bubbles over the speakers' heads (emoji only, never words: `STYLE.md`, Bubbles);
- in-world signs that read the same in every language (digits, emoji, «IT»).

There is no burned title, no captions and no subtitles on the picture. The title lives in the upload.

## Deviations from author-wide rules

- **Narration.** Unlike `roblox-family`, this Format has words: a narrator reads the lines, so every upload ships an EN SRT (closed captions) made from `vo-lines-en.json` `text` once the final takes are aligned.
- **Dubs.** Dub tracks are a later, optional step after the EN lock, audio tracks only; each keeps the meme sounds untouched.
- **No burned text** except the bubbles and in-world signs.
- **Meme sounds.** Licences are not checked; each sound's source is recorded in the Asset manifest. Models carry a CC-BY credit line each.

## Files per Video

In `~/Movies/content-factory/videos/<slug>/`: `brief.md`, `storyboard.md`, `vo-lines-en.json`, `episode.json`, `sound.json`, the take folders under `audio/` with their `words.json`, `video.json`, the Asset manifest and `renders/`. Series assets live once in `~/Movies/content-factory/channels/roblox-family/` (the town set in `sets/town/`).
