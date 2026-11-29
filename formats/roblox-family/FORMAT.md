# Format: Roblox family

- id: `roblox-family`; series name Lil Bro Files (@lilbrofiles)
- Platform: vertical Shorts (YouTube Shorts first)
- Length: 38–45 s at 30 fps (60 fps is a look preset flag, `look.json`). The final is 2160×3840: Blender renders its frames at twice the 1080×1920 layout (`look.json` `render_scales.final`) and `overlays/rbxshort.mjs` assembles at `canvases.final` (scale 2, the default). 1080×1920 (`--size preview`, `--canvas preview`) is for tests and previews only
- Source: picture first. Wordless family sitcom gags acted by Roblox models in a Roblox-style house, rendered in Blender 5.3 (EEVEE) from rig code; no footage, no AI video
- Script: `episode.json` in the Video folder (`cf-rbx-episode/1`, `docs/rbx-episode.md`), checked by `python -m cf.rbx validate`
- Face and voice: no Author face or voice, no narrator, no dialogue; characters speak in interjections only (meme sounds and one ElevenLabs interjection set per character), so there is nothing to caption or dub
- Look and series bible: `STYLE.md` (rules); tokens in `style.json` (full layout, frame window, title box, safe zone, watermark slot, fonts, colours; the superseded letterbox band and window) and `look.json` (render and look)
- Reference channel: @Mashles27 (YouTube Shorts); analysis sheets of ten of its Shorts were the ground for `STYLE.md`
- Pipeline: `/produce`, Rig episode (picture-first) chain: video-planner → video-writer → video-motion (locks the cut list) → video-sound → video-finish → video-checker (`docs/agents/video-chain.md`)
- First Video: episode 1, "POV: lil bro hides the last burger from big bro 💀"; before it, the pilot shot (two characters in the kitchen, face swaps, title, bed) is the integration gate

## Structure

One premise in the title, played as escalating attempts and a karma end, with no setup card and no outro.

1. **Cold open**: frame 0 is an extreme close-up of a face already moving; the premise is clear from the title and the first two shots.
2. **Escalation**: three or more attempts at the same goal, each bigger than the last, each answered by the other side (hide → find, find → steal back).
3. **Authority**: Mom or Dad walks in and changes the game.
4. **Karma**: the absurd end turns the winner into the loser in one beat; the karma shot holds on a face.
5. **Loop tail**: a story beat motivates the restart, and the last shot hands its last frame back to frame 0, so a Shorts or Reels replay reads as one continuous moment (`STYLE.md`, Loop).

Beats are new per episode; a Reference's gag order is never copied.

## On screen

Full screen, 2160×3840 in the final, laid out in 1080×1920 canvas pixels (the default, `STYLE.md` Title and layout): the house, the cast, props and the four 2D inserts (phone screen, shattering card, day→night clouds, time card) fill the frame, with the action framed in the frame window. Over the picture at the top: the one-line title for the whole Video, with no band. The watermark slot sits inside the safe zone, empty until the author asks for a watermark. Nothing else: no captions, no subtitles, no stickers, no end card. The earlier letterbox (title on a black top band, picture window, black bottom band) is superseded; old props without a layout still render that way.

## Deviations from author-wide rules

- **Burned title.** The author-wide rule keeps burned text off YouTube Videos (no burned captions, minimal on-screen words for dubs). This Format burns its one-line title over the top of the picture for the whole Video: the title is the premise, it is part of the look, and the Video reads without sound.
- **No dubs, no subtitle file.** The author-wide rule gives every YouTube Video RU/UK/DE dub tracks and an EN SRT. A wordless Video has no lines to dub or caption, so it ships with neither; the title stays English.
- **Meme sounds.** Meme sound licences are not checked; each sound's source is still recorded in the Video's Asset manifest. Models carry a CC-BY credit line each.

## Files per Video

In `~/Movies/content-factory/videos/<slug>/` (data and renders only, never code): `brief.md`, `episode.json`, `video.json`, the Asset manifest with every model's CC-BY credit and every sound's source, and `renders/`. Series assets (cast, faces, sets, actions, voices) live once in `~/Movies/content-factory/channels/roblox-family/`.
