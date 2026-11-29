## Agent skills

### Issue tracker

Issues live in this repo's GitHub Issues, managed via the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

The five default triage labels are used as-is (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: one `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.

### Notes

Before working on a skill or an entity, check its open Notes (`python -m cf.research notes list --kind K --key PATH|ID`; the skill hook prints the skill's own); resolve each one after acting on it (`notes resolve <id>`). See `docs/desk.md`.

## Project

Content Factory: an Editor agent that assembles the user's own Instagram Reels (vertical, 45–60 s, travel walks) in DaVinci Resolve Studio 21.2 on a MacBook Pro M5 Max, 36 GB. Terms: `GLOSSARY.md`. Plan and decisions: `docs/research/SYNTHESIS.md`, `docs/adr/`. Pipeline skills in order: `/reel` (Walk Reel; other Formats are described in `formats/<id>/FORMAT.md`); research contour (Watchlist → Reference → Hook library → Idea): skills map `/research-map`, CLI `python -m cf.research`, Platforms YouTube, Instagram and Pornhub (Pornhub: API data and preview frames only, never a video download, ADR 0015), store `/Users/Shared/content-factory/factory.db`; editing material (Library of Packs, Asset refs `@<category>/<name>`): skill `/index-pack`, CLI `python -m cf.library`, cache `/Users/Shared/content-factory/library/`, Packs under its `packs/` (ADR 0007, 0014). Resolve API rules: `docs/resolve-rules.md`. Script format: `docs/script-schema.md`. Python runs from `.venv` (3.12); Footage and working files live in `~/Movies/content-factory/<footage-id>/`, and each Video in `~/Movies/content-factory/videos/<slug>/` (ADR 0006), never in the repo; roots: `CF_LOCAL_ROOT` (Footage, videos, channels; default `~/Movies/content-factory`) and `CF_SHARED_ROOT` (factory.db, references, library, packs, secrets.env, backups; default `/Users/Shared/content-factory`), set in the personal `.env` (ADR 0013, 0014). Two people share the store, References and Library over SMB (ADR 0014); each has their own Footage and Videos; API keys live in `<shared root>/secrets.env`; setup, backups and recovery: `docs/shared-setup.md`. Never create, move or migrate `factory.db` by hand; only `python -m cf.research db …` does. The author only looks at `~/Movies/Готовые ролики/` (filled by `cf.publish`: `Instagram/Очередь/` no music + caption, she moves posted ones to `Instagram/Выложено/`; `YouTube Shorts/<playlist>/` with music; `YouTube/<channel>/<name>/` the YouTube upload set (mp4, SRTs (EN required), dub tracks, covers, texts per language; a Short as `<name> (shorts)/`); loose files in `Разное/`): refer to finished videos by their names there, not by internal paths. The author views and edits everything in Desk (`python -m cf.desk`, `docs/desk.md`).

## Video production

Two workflows, by what the task changes:

- **A Video** (making or continuing a Video, Reel, explainer or motion piece, in its Video folder): run `/produce`. The main session is the producer: it talks to the author and launches `video-planner`, `video-maker`, `video-checker`, `video-context`. No devkit chain.
- **Engine code** (`src/cf/`, `overlays/src/`, `overlays/*.mjs`, `tools/`, `tests/`): the devkit workflow in `.claude/rules/devkit-workflow.md` with the `opus-*` agents and its skills (`tdd`, `diagnosing-bugs`, `code-review`, …). A Video that needs an engine feature hands it over as `Engine work:` from `video-planner` or `BLOCKED` from `video-maker`.

Video chains and stages: `docs/agents/video-chain.md`. The author's standing rules (4K, captions, voice, dubs, YouTube): `docs/agents/rules.md`.

HyperFrames telemetry is off project-wide (`HYPERFRAMES_NO_TELEMETRY=1`, `.claude/settings.json`): skip the HyperFrames skills' usage note. Don't ask about it, and don't run `npx hyperframes events` or `npx hyperframes feedback`.

## Author

Before writing any text the author will post (hook, overlay, caption) or acting on their behalf, read `author/who-i-am.md`, `author/how-i-talk.md`, `author/how-you-work.md`. Rules in `how-you-work.md` hold in every session. `author/` is gitignored and personal to this Mac; if it is missing or a heading is empty, `/author-setup` has not run yet; run it when a task needs that answer.

## Git

Commits carry no Co-Authored-By or other AI attribution lines. Author is the configured git identity; never set or override it.

@AGENTS.md
