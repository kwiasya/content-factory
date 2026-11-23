# Motion kit (overlays)

Rules for the **`video-motion`** agent (and anyone it delegates to) when building code-driven video in this folder. Entered via `/produce` on motion / Tech explainer chains. Walk Reel text overlays still go through `Overlay.tsx` + `render.mjs` and `/build-reel` (`video-picture`); this file is for richer Remotion (or HyperFrames) motion work.

## Engine

1. **Remotion** is the default. Load `/remotion-best-practices` (and the branch skill it points at) before writing composition code. Drive every animation from `useCurrentFrame()` / `interpolate` — never wall-clock timers, `requestAnimationFrame`, or unsynced springs that ignore the frame.
2. **HyperFrames** only when the author asks for HyperFrames, HTML/GSAP, or a Remotion→HyperFrames port. Then read `/hyperframes` first (CLI: `/hyperframes-cli`, registry: `/hyperframes-registry`, port: `/remotion-to-hyperframes`). CLI is `npx hyperframes` from this folder.

Do not invent a third renderer. Do not drop to Resolve Fusion for motion that belongs in this kit.

## Pick from the installed kit

Before hand-rolling CSS keyframes, canvas loops, or a new npm dependency, choose the library already in `package.json` that matches the job. One library per job is enough; stack only when the brief needs two roles (e.g. Three scene + Tone bed).

| Job | Use |
|---|---|
| Scene transitions / wipes between sequences | `@remotion/transitions` and, for GLSL shader transitions, `gl-transitions` + `@gl-transitions/remotion` |
| 3D scenes, models, lights, camera | `@remotion/three` + `three` (see Remotion markup `3d`) |
| Motion design / timeline tweens beyond basic interpolate | `animejs` (seek from the current frame; no autoplay timeline) |
| Spring feel (mass, tension) under Remotion time | `@react-spring/web` only if values are derived from frame; else prefer Remotion `spring` |
| Dense 2D WebGL (sprites, filters, particle-ish 2D) | `pixi.js` |
| Generative patterns, looping backgrounds | `p5` (seed randomness; draw from frame, not `draw()` wall clock) |
| Vector paths, outlines, figure morphs | `paper` |
| Confetti / particle overlays from config | `@tsparticles/engine` + `@tsparticles/slim` |
| 2D rigid-body look | `matter-js` — step the engine from frame with a fixed seed; no live realtime loop |
| 3D physics | `@dimforge/rapier3d-compat` — same: frame-stepped, seeded |
| Music / synth / sequenced audio in the composition | `tone` (Transport and players locked to Remotion audio / frame) |
| Screen demos of products or sites | **OBS Studio** on this Mac (`/Applications/OBS.app`); capture files, then edit — do not fake a screen record in code |
| Voice-over generation | `.venv-chatterbox` + Chatterbox (`resemble-ai`); never install Chatterbox into `.venv` (it pins an older torch and breaks stable-ts) |
| Speech → captions / word timestamps | Project `.venv` + **stable-ts** (`cf.research.stablets` / `cf.metrics.speech`). Not faster-whisper. Remotion caption skills may use `@remotion/whisper-webgpu` only inside a Remotion-captions flow |

Fonts for `Overlay` and the Toon engine stay on `@remotion/google-fonts` / `src/fonts.ts`. GameShort is the one exception: it loads its own OFL files from `public/fonts/` (see GameShort below).

## Skills map

| When | Load |
|---|---|
| Any Remotion composition work | `/remotion-best-practices` → branch skill |
| Captions from audio | `/remotion-captions` |
| HyperFrames brief or port | `/hyperframes` (and siblings above) |
| Walk Reel assembly in Resolve | `/reel` / `/build-reel` — not this kit’s freeform path |

## HyperFrames

**Version.** CLI `hyperframes` 0.9.86, exact pin. The 7 HyperFrames skills are vendored from upstream tag `v0.9.86` into `.agents/skills/` (one copy; `.claude/skills/` symlinks to it). To update, do all three: bump the package, `rsync -a --delete` the 7 skill folders from the same tag's `skills/`, and recompute their v1 `computedHash` in `skills-lock.json`. `npx skills update` rewrites the remotion entries too and `npx hyperframes skills` installs globally, so the refresh stays manual.

**Telemetry is off**: `HYPERFRAMES_NO_TELEMETRY=1` in `.claude/settings.json`, plus `telemetry disable` once per Mac (`docs/shared-setup.md` N3a). Skip the skills' usage note and `npx hyperframes feedback`.

**Projects** live in `overlays/hyperframes/<project>/` without a `package.json`, so run the CLI from `overlays/` and `npx` resolves `overlays/node_modules/.bin`.
- `init` writes CLAUDE.md, AGENTS.md and package.json: run it in scratch (`--non-interactive --skip-skills`) and copy only `index.html`, `hyperframes.json`, `meta.json`.
- Pin `hyperframes.json#registry` to `https://raw.githubusercontent.com/heygen-com/hyperframes/v0.9.86/registry`; unpinned, `add` pulls from `main`.
- Media stays out of the repo: always pass `-o`, to the Video's `renders/` or to `overlays/out/` for tests.
- GSAP loads from a CDN at render time, so a render needs the network.
- `.js`/`.mjs` referenced from outside the project are left out unless `--include-outside-files`.

**Alpha overlays for Remotion.**
- `--format mov` is ProRes 4444, encoded from `yuva444p10le` (ffprobe reads it back as `yuva444p12le`); 4444 is the default `--prores-profile`, and `hq`, `422`, `lt`, `proxy` drop alpha.
- `--format webm` is VP9 alpha: ffprobe shows `yuv420p`, so check the `alpha_mode=1` tag and decode with `-c:v libvpx-vp9`.
- `html`, `body` and the root element stay unpainted.
- Place the file with `<OffthreadVideo transparent>`.
- For a GameLong 4K master, author at 1920x1080 and render `--resolution landscape-4k`.

**Long renders.**
- `HF_SEGMENTED_CAPTURE=true` captures in segments (MP4/MOV only; `HF_SEGMENT_FRAMES`, default 3000); `--resume` and `--keep-segments` need it and the same project path and settings.
- `--start`/`--end` take seconds: MP4 only, 24/25/30/60 fps, SDR.
- `--resolution landscape-1440p | landscape-4k` upscales by an integer factor only (1080 → 1440p is refused).
- `--gpu` encodes with VideoToolbox H.264/HEVC, never with `--chroma-subsampling 444`.
- A heavy render takes a `heavy-N` slot in `<video>/build/locks/` like `gamelong.mjs`: `mkdir` it, wait while both are held, remove it when the render ends, failed or not.

**Mix reference.** `media-use` `carve.mjs` at its default strength 0.8 ducks up to 19.2 dB, sets the bed 15.6 dB under the voice, attack 0.05 s, release 2.4 s: a reference point for our music-under-VO mixes, not a rule.

**Ours, not HyperFrames.** SRT comes from the script text plus ElevenLabs alignment, not `hyperframes transcribe`. HyperFrames writes one audio track; dubs are muxed with ffmpeg.

## Done when

- The composition preview runs in Remotion Studio (`npm run dev`) or the HyperFrames preview the skill names.
- Every moving value is a function of frame (or HyperFrames seek time).
- New visual behaviour came from the table above, or you recorded in the reply why nothing there fits before adding a package.

## Toon engine

The Cartoon Format's renderer (ADR 0016, Deadprint style) lives in `src/toon/` and is registered from `Root.tsx` next to `Overlay`, which it does not touch.

- **Seam.** The engine reads only a `cf-toon-timeline/1` document (`python -m cf.toon compile`, `docs/toon.md`): rigs and locations are inlined, colours of the world and the rigs are hex already, `fill: "sky"` / `"haze"` paint from the shot's scene key, and each caption's key word is the code-point slice `key_span` of its `text` (the engine never searches for it and throws with the caption id when the span is missing, empty, out of range or across a line break). `assertTimeline` / `assertRenderIndex` in `src/toon/timeline.ts` are the guards. The default props use the compiled demo, `formats/cartoon/demo/timeline.json`; the tests use the contract fixture `src/toon/fixtures/contract.ts` (small, with worked geometry for the face-box, pose and hash-mutation tests) and also check the compiled demo and `tests/fixtures/toon/full/timeline.json` (every optional field) against the guard and the hash classification.
- **Tokens.** Typography, layout, timing, planes, fx and neutral or semantic ink names come from `formats/cartoon/style.json` `deadprint` through `src/toon/theme.ts` (`tokens.color(name)`). No hex literal in `src/toon` outside fixtures and tests (a test scans for it). Fonts only through `src/fonts.ts` `loadFace`.
- **Compositions.** `ToonShot` (`{timeline, shotId, aspect, pass: picture|cards}`, `dur_f + 2 * handles_f` frames, shot frame = frame − `handles_f`), `ToonTransition` (`{timeline, transitionId, aspect}`), `ToonCaption` (`{timeline, captionId, aspect}`, one frame), `Toon-9x16` and `Toon-16x9` (`{timeline, layers?}`, the whole episode flat: the Studio preview and the loop's preview; `layers` is `all` (default), `picture` (no cards or captions) or `plate` (plates only, no actors, transitions, cards, captions or fx), `src/toon/episodeLayers.ts`).
- **Frame rules.** Everything is a function of the frame: characters step on `steps.character`, camera and print layer on 1s; handles hold the first and last pose and clamp the camera move. The camera is one eased path per aspect (`camera.ts` `cameraPath`: the base is the state at frame 0, each key the state at its `at_f`, its `ease` (`linear | in | out | inOut`, `ease.ts` `easeBy`) shaping the segment arriving at it), with at most one impulse (`whip`, `snap_zoom`, `shake`) or the single `push`/`pan` on top; no roll. Rig parts: 1 u = 1 reference px × actor `scale`; each part's `dir` (`up`, `down`, `center`) says where its box sits from the pivot (`path` and `poly` use their own points), and its rest `rot` adds to the pose's (`src/toon/rig.ts` `partBox`, `worldMatrices`). `steps.ts` `actorAt` samples an actor on the stepped frame: a pose key blends from the pose before it (dip by `timing_f.anticipation_amt` over `anticipation` frames, move over the key's `move_f` or `pose_move`, overshoot by `overshoot_amt` over `overshoot` frames, settle; `snap` switches on the frame), a cycle steps linearly through its poses and overrides only the parts they name, and `flip` mirrors the actor about its x. A key's `ease` shapes its x/y travel (default linear); a key's `add` (`{part: {rot, dx, dy, scale}}`) is the whole additive overlay from then on (rot, dx, dy add, scale multiplies, `{}` clears it), blended in with the pose timing on top of poses and cycles. With `env = {seed, deadpanFrom}`, `actorAt` also runs the actor's Rig idle: a sine per part with the part's authored `phase` plus one seeded phase per actor, `root` moving the actor by dx/dy u × scale, held from `deadpan_from_f`. `steps.ts` `shotActorAt(shot, index, rig, f, dp)` is the one call for drawn actors (ToonShot, `faceBoxes`, `fxMath` `burstCenter`; seed `<shot>|<cast>|<index>`); `RigSheet` calls `actorAt` without `env`, so no idle.
- **Faces.** `faceBoxes(t, aspect, record_f, dur_f, dp)` (`src/toon/faceBoxes.ts`) gives, per Shot and actor on screen in that record span, the union of its `face_box` (head-part frame, inflated by `character.face_margin_u`) in reference px. Cards get it over their span as `CardProps.faces`; captions and cards must not cover it, and their job hashes include it.
- **Plate motion.** `Shot.motion` (compiled: tags resolved to `items: [{plane, i, pivot}]`, fills in hex, frames) is evaluated by `motion.ts` (`itemTransform`, `itemPaint`, `ambientPrims`, `motionFrame`, `checkMotion`) as pure functions of the entry, the clamped motion frame and the seed `<shot id>|m<entry>|<n>`; `layers/Plate.tsx` takes `f`, `durF`, `motion`, `seed` and `deadpanFrom` from `ShotPicture` (`layers/README.md` lists the kinds and their shape ratios).
- **Frame state.** `frameState.ts` `frameState(timeline, shot, aspect, f, dp)` returns everything a picture frame is drawn from (camera, plane transforms, actor states with breath and blink, item transforms and paint, emitter prims, whip streaks, burst centre) through the functions the layers call; `frameState.test.ts` checks it byte-identical in order, shuffled and in a second process with clocks and `Math.random` stubbed to throw, and a scan bans `Math.random(`, `Date.now(`, `new Date(`, `performance.now(` and `random(null` in engine sources.
- **Fit.** `episodeFit.ts` `fitEpisode` and `node fit-toon.mjs --timeline <timeline.json> [--aspect]` lay out every card and caption against the face boxes along each Shot's camera path with estimated glyph widths and name each failing id (exit 1) before anything renders; world anchors come from `cardLayout.ts` `worldAnchor`.
- **Splash.** A Splash Shot has `location: null` and a key with `rim` and no `sky`/`haze`; all its actors stand on the stage plane. Its ink is `world.ts` `splashInk(key, dp)`: the key's `tint_ink`, else `ink_soft`. With a key that is not `power` the burst base is still `mix(paper, key.tint[0], key.tint[1])`, and a missing `halftone` means true in Splash.
- **Actor env.** `ToonShot` passes each `<Actor>` `world.ts` `actorEnv(shot, actor, index, f, dp)`: `f`, the shot frame `ShotPicture` draws (never `useCurrentFrame()`, which means something else in ToonShot, the episode and the transitions), `seed` `<shot>|<cast>|<index>` for blinks and other per-actor noise, `tint`, `keyDeg`, `register`, `rim`, `silhouette` and `deadpanFrom`. `isSilhouette(actor, shot)` (plane `fg` in a Flat Shot) marks an actor drawn as one lineless shape in `worldColor(ink_soft, fg)`; a silhouette has no face box. Anything new threaded into an Actor, a card or a Caption must already be in that pass's hash slice. World colours come from `worldColor`.
- **Hash fields.** `src/toon/hash-fields.json` classifies every key of `Shot`, `Actor`, `Card`, `Caption` and `Transition` as the slices it reaches (`picture`, `cards`, `caption`, `transition`, `faces`) or `unhashed:<reason>`. `tsc` fails on an unclassified type field, and a test mutates each key and checks that jobs of each listed slice change and no others do (the preview may); a new compiled field gets a classification and a mutation in `renderJobs.test.ts`.
- **Pure modules** (`camera` (`shotCameraAt` is the one camera context for pictures, cards and face boxes), `steps`, `ease`, `captionFit`, `cardLayout`, `transitionsMath`, `renderJobs`, `hash`, `rig`, `timeline`, `tokens`, `faceBoxes`, `world`, `motion`, `frameState`, `episodeFit`, `episodeLayers`) import each other with `.ts` extensions, use only erasable TypeScript and take JSON as arguments, so `npm test` (`node --test`) runs them without a build.
- **Rendering.** `node render-toon.mjs --timeline <video>/toon/timeline.json --out <video>/toon/clips [--aspect 9x16|16x9|both] [--only s01,s03] [--preview] [--concurrency N] [--force]` (concurrency 8 by default) exits 2 when `timeline.style.sha256` differs from `formats/cartoon/style.json` (recompile the timeline), bundles once (rspack), renders every job whose hashed file is missing (each pass hashes only what it draws: a picture its shot's camera for that aspect, actors, rigs, location and key, not record frames, notes or the other aspect; the engine hash covers `src/toon/**`, `src/fonts.ts`, `package-lock.json` and the style file), writes pictures and transitions as ProRes 4444 without alpha (Resolve decodes 422 HQ with half-width chroma, smoke S12), cards as ProRes 4444 with alpha, captions as PNG, previews as H.264, checks each file with ffprobe and merges `render-index.json` (`cf-toon-render-index/1`) next to the `--out` folder: entries of this run replace those with the same id, other entries stay while their id and hash still match the timeline and their file exists, so `--only` or one `--aspect` keeps the rest. It shares `render.mjs`'s lock file and deletes its own bundle folder when it ends. The loop (`python -m cf.toon preview`, `docs/toon-loop.md`) calls one aspect with `--preview-only`: the episode composition as H.264 into `--out`, never in the render index, with `--frames A:B` (record frames, B exclusive), `--picture-only` or `--plate-only`, and `--stills F1,F2` (lossless PNGs); the last stdout line is `{preview, frames, stills, seconds, render_s}` (`render_s`: time inside the render calls, without bundling and browser start). Check-only, never in the loop: `--gl <backend>` (Chromium's `gl`, `swangle` for exact pixels) and `--preview-codec png` (a PNG frame dump through `renderFrames`, the lossless form for exact and tolerance comparisons; the H.264 file is a lossy review copy whose encoder output depends on the concurrency). Relative `--timeline`/`--out` resolve against the caller's folder; the script then runs from `overlays/`, so Remotion's Chrome download stays in the ignored `overlays/node_modules/.remotion/` whatever folder it is started from.
- **Stubs for later stages.** `layers/SvgLayer.tsx` is a placeholder (draws nothing).

## GameShort (game-mechanics short, Marker style)

- `src/gameshort/` holds the `GameShort` composition (1080×1920, 30 fps); rules and the loop seam: `formats/game-mechanics-short/STYLE.md`; tokens only from `formats/game-mechanics-short/style.json` (no hex literal in the folder, a test scans for it). Props: `src/gameshort/types.ts`; samples in `formats/game-mechanics-short/samples/`.
- Fonts are the OFL files in `public/fonts/` (PT Sans Bold, Caveat Bold, licences beside them), loaded by `src/gameshort/fonts.ts`, not through `src/fonts.ts`: text is measured with the exact files whose glyph coverage was checked.
- Pure modules (`captionFit`, `marker`, `seam`, `anchors`, `cues`, `props`, `quote`, `render`) run under `npm test`. The composition throws when a timeline breaks the loop rules (`seam.ts` `checkLoop`, including the hook-title area against the explosion's coverage map) or the label rules (`cues.ts` `checkCues`: none across a `cuts` entry, steps inside the label's life; `checkLabelBoxes`: label boxes never overlap each other or a `keepOut` box on any frame). A quote card shows a photo or, with `waveform: true` in the cue fragment, a live waveform of its own voice line (`gameshort.mjs props` writes the per-frame loudness from `paths.vo_track`; `quote.ts` `frameEnvelope`, `waveLine`). Captions render above the explosion; `checkLoop` keeps the first page off the seam frames and the last page's hold is cut at the end explosion's start (`clipPagesAt`).
- Props are merged by Remotion over the Studio defaults (the motion-test sample), so real props write every optional field, `null` when absent (`types.ts` `OPTIONAL_PROPS`); a missing `title` would otherwise come back from the sample.
- Props for a real Video come from `node gameshort.mjs props --slug <slug> --out <props.json> [--audio <public path>] [--boom] [--cuts …]`: the writer's `cues-<lang>.json`, the vo, and each note's anchor keyed per frame from `anchors-<lang>.jsonl` (`props.ts` `buildProps`, `anchors.ts` `keyAnchors`; touching cues on one anchor merge into one label with `steps`, `mergeSwaps`; the anchors' `boxes` become `keepOut`). The plate and the audio must sit in `assets/` as hard links, found by inode (any name). With a final mix that already carries the boom, pass it as `--audio` and leave out `--boom`. Cuts default to `video.json` `cuts.<lang>`; caption-only word times (realigned to the voice, same lines and words as the vo) come from `--captions` or `video.json` `paths.captions.<lang>` and replace only the words' s/e (`props.ts` `withCaptionTimes`). `master` refuses to overwrite an existing render (new version, new `--name`) and with `--upload [crf]` also writes `<name>-upload.mp4` (CRF 18 by default, same edge fade). A 4K (2160×3840) master renders the same layout with `--scale 2` from props built with a 4K `--plate`, `--chunk N` so only N PNG frames sit on disk at a time, and `--upload-bitrate 40` for the upload file (`render.ts`).
- Media never enters the repo. `node gameshort.mjs props|public|coverage|studio|stills|master --slug <slug>` builds a public dir in the Video folder (`videos/<slug>/build/public`: these fonts plus hard links to `videos/<slug>/assets` under `gs-media/<slug>/`) and renders with it and `remotion.gameshort.config.ts` (no ProRes defaults). Masters and MP4s go to the Video's `renders/`.
