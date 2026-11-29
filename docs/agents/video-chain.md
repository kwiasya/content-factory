# Video production chain

Handoff contract for multi-agent Video work in this repo. The main session is the **producer**: it talks to the author, launches `.claude/agents/video-*`, and does not gather context, plan, edit or review itself. Workers invoke existing skills; agents are roles. Router skill: `/produce`. Vocabulary: `GLOSSARY.md`. Dry-run routing examples: `docs/agents/video-chain-smoke.md`.

## Unit of work

One **Video** (`videos/<slug>/` or a Walk Reel under Footage until migrated — ADR 0006). Lifecycle lives in `video.json` (or the Reel folder). Not a GitHub issue per shot.

## Agents

| Agent | Edits | Role |
|---|---|---|
| `video-context` | no | Read-only lookups |
| `video-planner` | no | Format, chain, plan, author questions |
| `video-writer` | yes | Script / voice-over / caption text |
| `video-footage` | yes | Ingest, shotlog, clip cards |
| `video-picture` | yes | Cuts, Resolve, meme-cut |
| `video-motion` | yes | Remotion / HyperFrames / overlays kit |
| `video-sound` | yes | Track, VO, beds, caption timing |
| `video-finish` | yes | Render, verify, stage publish |
| `video-checker` | no | Schema, continuity, render-check; veto |

`video-planner` may launch only `video-context`. Other makers launch no agents. Research contour (`/research-map`) is named by the planner when needed; there is no always-on researcher.

## Chains

### Walk Reel / Meme cut (material-first)

`video-planner` → `video-footage` → `video-writer` → `video-sound` (if a Track or VO is in scope) → `video-picture` → `video-finish` → `video-checker`

| Hop from | Artifact in | Artifact out | Skill |
|---|---|---|---|
| footage | raw folder | `clip_manifest.json`, proxies | `/ingest-footage` |
| footage | proxies | `shotlog/*.json` | `/analyze-clips` |
| writer | shotlogs | `script.json` | `/write-script` |
| sound | script + Track | `cuts.json` (beat grid) | `/beat-grid` |
| picture | script (+ cuts) | Resolve timeline / meme MP4 | `/build-reel`, `/meme-cut` |
| finish | timeline | `out/*.mp4` + checks | `/render-reel` |

Walk Reel text overlays stay on `/build-reel` + `overlays/Overlay.tsx`, not freeform motion.

### Tech explainer / freeform motion (script-first)

`video-planner` → `video-writer` → `video-sound` (**VO first**; timing drives picture) → `video-motion` → `video-finish` → `video-checker`

| Hop from | Artifact in | Artifact out | Skill / kit |
|---|---|---|---|
| writer | `brief.md` | `script.*`, `voiceover.md` | `/write-script` or Format rules |
| sound | voiceover text | audio + word times | Chatterbox (`.venv-chatterbox`) or author VO; stable-ts |
| motion | timed VO + brief | Remotion / HyperFrames under Video or `overlays/` | `overlays/CLAUDE.md`, Remotion / HyperFrames skills |
| finish | composition | `renders/` + checks | Remotion/HyperFrames render; stage via `cf.publish` only on author ask |

### Rig episode (picture-first)

Format `roblox-family`, series and channel Lil Bro Files (@lilbrofiles). Wordless: no narrator, no VO, no dubs.

`video-planner` → `video-writer` → `video-motion` (locks the cut list) → `video-sound` → `video-finish` → `video-checker`

| Hop from | Artifact in | Artifact out | Tool |
|---|---|---|---|
| writer | `brief.md` | `episode.json` | `python -m cf.rbx validate`, `docs/rbx-episode.md` |
| motion | `episode.json` | `renders/vNN/`, locked cut list | `src/cf/rbx/blender/build.py` (Blender) |
| sound | cut list | cue sheet `sound.json`, mix at −14 LUFS | `python -m cf.rbx cues`, `python -m cf.rbx mix`; sounds from the Library Pack `myinstants-memes` |
| finish | renders + mix | final MP4 + checks | `python -m cf.rbx props`, `node overlays/rbxshort.mjs render` (a long: `python -m cf.rbx props --kind long`, `node overlays/rbxlong.mjs render`), `python -m cf.render_check --format roblox-family` (a long: `--format roblox-family-long`), which expects the Format's final, 2160×3840 or 3840×2160 (`style.json` `canvas` × `canvases.final.scale`); `--canvas preview` checks a 1080 test render |

Renders are versioned: each build writes a new `renders/vNN/` and never overwrites an earlier one. Series rules, the loop seam included: `formats/roblox-family/STYLE.md`.

### Narrated rig episode (voice-first)

Format `roblox-world`, the narrated spin-off of Lil Bro Files. A narrator reads the lines; the voice sets the clock, and the picture retimes to it.

`video-planner` → `video-writer` → `video-sound` (VO takes, word times, clock, cues, mix) → `video-motion` → `video-finish` (with the SRT) → `video-checker`

| Hop from | Artifact in | Artifact out | Tool |
|---|---|---|---|
| writer | `brief.md` | `vo-lines-en.json`, `episode.json` with `narration` and `cut` anchors | `python -m cf.rbx validate`, `docs/rbx-episode.md` (Version 3) |
| sound | lines | takes under `audio/`, their `words.json` (`cf-toon-words/1`), shot frames from the clock, `sound.json`, mix at −14 LUFS | `python -m cf.rbx vo fish\|words\|eleven <video>`, `python -m cf.rbx clock <video> --words <words.json> --write`, `python -m cf.rbx cues`, `python -m cf.rbx mix` |
| motion | clocked `episode.json` | `renders/vNN/` | `src/cf/rbx/blender/build.py` (Blender) |
| finish | renders + mix + words | final MP4, EN SRT + checks | `python -m cf.rbx props`, `node overlays/rbxshort.mjs render`, `python -m cf.rbx srt <video>`, `python -m cf.render_check --format roblox-world` (expects the 2160×3840 final) |

A new take (Fish test pass, then the final ElevenLabs batch) gets its own `words.json`; `clock --words <it> --write` retimes the picture and points `narration.words` at it, so the mix and the SRT use the same take. Series rules: `formats/roblox-world/STYLE.md`.

### Travel long (hybrid)

Same agents. Planner names a phase scope (footage chapters + scripts + Remotion map beats). Author-gated phase scope overrides the default hop budget below.

## Handoff budget

Default: **3 automatic handoffs** after the originating agent in one unattended chain. Count only automatic edges. Operator-gated steps (publish, spend, delete) and skills invoked as a subroutine of another agent are not hops.

An author go that names the phases it covers (for example "footage through render for this Walk Reel") sets the budget to that chain's length for that run; the handoff record quotes it. Visited set and stop conditions still apply.

## Visited set

Carry the set of agents already run in this chain. **Never run the same agent twice** in one chain. On a loop, name the skipped agent and ask the author; missing inputs from the first pass are not new evidence for a silent rerun.

## Stop conditions (outrank the budget)

Halt and hand back to the producer when any fires:

| Condition | Why |
|---|---|
| Missing authority | Next step needs a permission this request never granted |
| Material fork | An assumption would change truth, cost or reversibility |
| External side effect | Publish, spend, delete, or any outward action |
| Ambiguous route | Two Formats or successors are similarly plausible |
| Inputs absent | Successor's required artifacts do not exist yet |
| Schema / continuity fail | `video-checker` veto — blocking findings |

Ambiguity is a stop, not a coin-flip. Present both routes.

## Stopping report

A mid-pipeline stop is normal. The returning agent reports:

- **status** — `DONE` · `DONE_WITH_CONCERNS` · `BLOCKED` · `NEEDS_INPUT`
- **recommended_next_agent** — successor by name (even when budget alone stops an otherwise-ready hop)
- **open_loops** — what remains, visited chain, stop reason
- **evidence** — each finding labelled **Measured · User-provided · Calculated · Estimated · Proxy · Unknown**

## Checker and loops

`video-checker` does not fix. It ends with:

`Verdict: <clean|findings|inconclusive>; artifact: <path-or-sha>; blocking: n; non-blocking: m`

plus a non-empty `Verified:` list of checks it ran. Clean requires no blocking findings and no required check left in `Not run:`.

Producer loops: maker ↔ checker at most **2** rounds; then stop and report to the author. After every fix, checker runs again before the producer reports clean.

## Progress

Each maker and checker keeps `progress.md` in the scratch folder named in its prompt: done, next, open problems, last artifact path. A successor of the same role continues from that file; the producer stops listed background tasks first.
