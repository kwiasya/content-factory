---
name: resolve-smoke
description: Run the Resolve API smoke tests S1–S16 against the open Resolve and record what the API actually does. Use after installing or updating Resolve, when a build-reel or Cartoon assembly step fails in a way the rules do not predict, or before Cartoon assembly code depends on a Resolve behaviour.
---

# Resolve smoke tests

Rules and connection details: `docs/resolve-rules.md`. Test list and the claim each one checks: `docs/research/SYNTHESIS.md` §3.

## Steps

1. Confirm Resolve is running (`pgrep -x Resolve`; launch with `open -a "DaVinci Resolve"` and wait ~5 s if not). S1–S11 create and use the project `smoke-<date>`; S12–S16 each recreate their own `smoke-<date>-s1x[-setup]` project (an earlier one of that name is deleted first). No test touches any other project.
2. Run every test script in `tests/smoke/` in order (`S01_*.py` … `S16_*.py`; S13–S16 read S12's JSON, so run S12 first) with `.venv/bin/python` and `PYTHONUTF8=1` (a non-ASCII payload otherwise breaks the printed log); when the default clips are not on this Mac, point `CF_SMOKE_HLG_CLIP` and `CF_SMOKE_SDR_CLIP` at an iPhone HLG and an SDR clip. Each prints `PASS`, `FAIL` or `SKIP` plus the raw values it read back. S11 (Library Asset cues) makes its own media with ffmpeg into `tests/smoke/out/S11/` and records the Tilt sign (`tilt_up_positive`), whether scaleToFit upscales a small item, a still's default length, an mp3's clip FPS, the AudioVolume range, whether a VP9 webm keeps its alpha, the px one Pan and one Tilt unit move per canvas and source shape (`units_portrait`, `units_landscape`), the png trim (`png_offsets`, `png_trim_render`) and `7_transform_lands` (pictures placed with `cf.assets.transform` land on their pos box centres on 2160×3840 and 3840×2160); when it says a cue assumption is wrong, change `cf.assets.TILT_SIGN`, `cf.assets.offset_units`, `ResolveDriver.trim_item_end_verified`, `style.json` `assets.still_max_s` or `cf.assets.placement` and record it in `docs/resolve-rules.md`.
   The Cartoon tests (`tests/smoke/_toon_media.py` makes their media from `formats/cartoon/style.json` into `tests/smoke/out/S12/` … `S16/`; its `__main__` is an offline self-check) each record a decision state that `cf.toon` code copies:
   - S12 colour and alpha: three colour setups (`yrgb`, `rcm709`, `rcmdwg`), the Deadprint palette on PNG and H.264 frames, a straight-alpha composite check over an opaque ProRes 4444 chart (the PNG overlay on every channel, the ProRes 4444 alpha overlay on luma only, its chroma error recorded as `known_limits`), and `isolate` (the overlays over an exact PNG background). `chosen.project_settings` feeds `cf.toon.plan.PROJECT_COLOR`, `chosen.clip_input_color_space` the per-clip input colour, `caption_fallback` (`"none"` / `"prores"`) the caption clip format.
   - S13 timelines: raw `CreateEmptyTimeline` versions in a bin (b001 unchanged after b002), 9:16 and a custom 16:9 timeline in one project, track names and locks, one render per timeline. `layout` (`"one-project"` / `"project-per-aspect"`) decides how the Cartoon build lays out projects.
   - S14 subtitles: srt import and first append, cue placement and text (a line break reads U+2028), renders with `ExportSubtitle` on, off and the track disabled, `SeparateFile` output. `subtitles` (`"track"` / `"sidecar"`) decides whether the build lays a subtitle track.
   - S15 `Timeline.ExportFrame`: 20 barcode frames from the Edit and the Deliver page, against a render and `ExportCurrentFrameAsStill`, the options, `TimelineItem.ExportFrame`, `ExportThumbnails`. `frame_export` (`"export_frame"` / `"playhead"`) decides how the Cartoon check reads frames.
   - S16 OGraf and Lottie (record only): import, placement, the `OGrafLoader` comp and a text change; `result_per_kind` is one of `editable`, `placeable`, `importable`, `not-importable`. Nothing reads it yet.
3. For every FAIL, grep the stub for the method and try the documented signature once more; record both attempts.
4. Write `docs/research/smoke-results.md`: a table of test, result, exact strings discovered (color space names, transition type names, where a Fusion title landed), Resolve version, date.
5. Update `docs/resolve-rules.md` where a result contradicts a rule or trap listed there.

Done when every test has a recorded result, the rules file agrees with them, and `docs/resolve-rules.md` "Cartoon assembly" names the state each of S12–S15 decided.
