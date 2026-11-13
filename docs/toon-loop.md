# The loop without Resolve

Edit a Shot, see and hear it in under a minute, measure its motion against the reference, and only then build in Resolve. Three commands: `python -m cf.toon words` (word times for anchors, `docs/toon-vo.md`), `python -m cf.toon preview` and `python -m cf.toon.refmotion`.

## `python -m cf.toon preview`

```
python -m cf.toon preview <video> [--episode PATH] [--aspect 9x16] [--shots ids | --frames A:B] [--picture-only]
                          [--plate-only] [--strip N] [--stills <shot>:<f>,…] [--profile]
```

1. Compile the episode (`--episode`, default `<video>/toon/episode.json`) into `<video>/toon/preview/timeline.json`. The Video's own `toon/timeline.json` and render index are not touched, and an episode inside the repo (the demo) gets no files next to it. The Video folder must be outside the repo.
2. Render the episode preview with `node overlays/render-toon.mjs --timeline … --out <video>/toon/preview --aspect A --preview-only --concurrency 8 [--frames A:B] [--picture-only] [--plate-only] [--stills f,…]` (h264, never in the render index). The renderer prints a summary JSON whose `preview` is the mp4 and `stills` the PNGs. The mp4 must have exactly `B − A` frames.
3. Mix the sound of the range: every placement of `plan.audio_placements(timeline)` (the same VO, SFX and music placements, gains and fades the Resolve plan gets) that overlaps `[A, B)`. Per placement: trim to its source range, resample to 48 kHz, a mono file on both channels at 0 dB (as Resolve lays it), `volume_db` (the plan's `db` plus `channel_db`), music fades, then the part before `A` cut and the rest delayed to its record frame; `amix` without normalising, padded and cut to the range. Nothing placed: a silent stereo stream. Mux with the video copied, AAC 192 kb/s, to `<video>/out/preview/<episode>-<aspect>[-picture|-plate][-A-B].mp4`.
4. Optional: `--strip N` writes `<stem>-strip.jpg`, one row per Shot in the range with N labelled frames (`<shot> <shot frame>`); `--stills` writes lossless PNGs `<episode>-<aspect>-<shot>-f<f>.png` next to the mp4 (shot-local frames, for `look rules`); `--profile` renders each Shot of the range alone and prints its ms/frame.

`--shots` takes the record span from the first to the last named Shot; `--frames A:B` is record frames with `B` exclusive. The last printed line is the timing JSON:

```
{"compile_s", "render_s", "render_wall_s", "ms_per_frame", "mux_s", "total_s", "lufs", "over_budget": [...]}
```

`render_s` is the renderer's own render time from its summary (no bundle or browser start), `render_wall_s` the wall clock around the call; `ms_per_frame` and the `--profile` rows use `render_s`, so a short Shot is not charged for the startup. `lufs` is the mix's integrated loudness (`null` when silent). Budgets, constants in `cf.toon.preview`: `SHOT_MS_PER_FRAME_MAX` 60 ms/frame (the range, and each Shot under `--profile`) and `FULL_PREVIEW_S_MAX` 90 s for a full preview with sound. Over a budget the run still exits 0 and names it in `over_budget`. Exit 1 when the episode does not compile or the preview cannot be made.

Tests: `tests/test_toon_preview.py` (a fake renderer writes the mp4; the mix is decoded and measured at the placed frames).

## `python -m cf.toon.refmotion`

One estimator for the reference and for our preview, 9:16 or 16:9: grey frames with a 360 px short side through an ffmpeg pipe, `goodFeaturesToTrack`, pyramidal LK and `estimateAffinePartial2D` with RANSAC, per pair of frames inside a shot. Per frame it gives the similarity (zoom, the frame centre's shift in px of a frame whose short side is 1080) and the inlier share, and the residual: the share of pixels that still change by more than 18 grey levels once the earlier frame is warped by that motion (a border of 5.5 % of the short side and the caption ROI left out). Sizes are shares of the short side and times are seconds (frame counts are `round(seconds × fps)`, the values below at 30 fps), so 16:9 and other frame rates measure alike. Constants live in `src/cf/toon/refmotion.py`.

- Static frame: `|zoom − 1| < 0.0006`, shift under 0.04 % of the short side, residual under 0.2 %.
- Frame class: `fast` above a zoom rate of 0.3 a second (log) or 33 % of the short side a second; else `push` or `pull` above 0.024 a second (0.08 % a frame at 30 fps); else `pan` above 4.2 % of the short side a second (1.5 px a frame at 1080 and 30 fps); else `hold`. Runs shorter than 0.1 s (2/30 s for `fast`) join a neighbour; the runs are the segments.
- Confidence: a frame is low within 4/30 s of a cut or soft cut and where its inlier share is under 0.75; a segment is low when most of its frames are; a shot is low when the mean inlier share of its frames away from cuts is under 0.75.

### `analyse <video>`

Reads `<video>/reference/reference.json` (`cf-bench-reference/1`): `fps`, `end_f`, `cuts_f`, `soft_cuts_f`, the optional `file` (the source, relative to `reference/`; default the `v.<video ext>` in `reference/src/dl/`) and the optional `caption_roi` `[x0, y0, x1, y1]` in fractions of the frame (left out of features and residuals; a burnt-in caption band). Writes `reference/motion.json` (`cf-bench-motion/1`): per reference shot `n`, `from_f`, `to_f`, `zoom_end`, `pan_px`, `still_frames`, `inlier_mean`, `confidence`, a 3×3 `activity` map (mean residual per cell), a `path` every 4 frames (`f`, `zoom`, `x`, `y`, cumulative), `segments` (`from_f`, `to_f`, `kind`, `zoom`, `pan_px`, `confidence`), `still_run` (`frames`, `f`: the longest static run and its first and last frame) and the per-frame rows; and a labelled strip per shot, `reference/motion/<n>.jpg`. The agent step after it writes `reference/motion-brief.md` from these, the strips and `words.json`.

### `static <video> --ours <preview> [--timeline PATH] [--allow <shot>…] [--static-run-max-s S] [--static-share S] [--static-min-allowed N]`

The no-static rule, with or without a reference. `--ours` is a full picture-only preview (`preview --picture-only`); Shot boundaries and `deadpan_from_f` come from `--timeline`, default `<video>/toon/preview/timeline.json`, else `<video>/toon/timeline.json`. Short holds after an arrival are fine while the Shot still lives (breath, steam, grass); a Shot fails only when it stands still for long. Per Shot, over its frames before `deadpan_from_f`, it reports the static frame count, the longest run of consecutive static frames and that run's shot frames, and fails the Shot when the run is longer than `run_max_s` (default 0.8 s, 24 frames at 30 fps, `round(s × fps)`). `--allow`ed Shots are `allowed`. The share rule is optional and off by default: with `share` set, a Shot also fails with more than `max(min_allowed, floor(share × frames))` static frames in all. The policy (`refmotion.StaticPolicy(run_max_s=0.8, share=None, min_allowed=2)`) can be set in `reference/reference.json` as `"static": {"run_max_s": …, "share": …, "min_allowed": …}`, and the flags override both. Exit 1 on a failed Shot. A Shot shorter than the run limit can never fail the run rule. `analyse` reports the same longest run per reference shot (`still_run`).

### `compare <video> --ours <preview> [--timeline PATH] [--allow <shot>…] [--static-run-max-s S] [--static-share S] [--static-min-allowed N] [--deviations PATH]`

Needs `motion.json` (run `analyse` first). Each reference shot is matched to our Shot whose record start is nearest its start plus the summed `shifts` before it. Rows:

- `zoom`: where the reference zoom changes 2 % or more, ours changes the same way (by more than 0.5 %);
- `pan`: on each axis where the reference moves 2.75 % of the short side or more (about 30 px at 1080), ours moves the same way (0.1 % or more);
- `fast`: each reference `fast` segment has one of ours starting within ±4/30 s (4 shot frames at 30 fps);
- `amplitude`: zoom and pan sizes side by side, always `info` (ours follows the prototype's strength);
- `static`: the `static` rows above.

A row on a low-confidence shot or segment is `info`. A failed row becomes `deviation` when the deviations file (`--deviations`, default `<video>/notes/deviations.md`) has a line tagged `[motion <our shot> <row kind>]`; the rest of the line is the reason, e.g. `- [motion s05 pan] the dog runs behind Eli`. Writes `reference/motion-gap.md` and `motion-gap.json` (`cf-bench-motion-gap/1`) and the side-by-side `side-by-side-<preview stem>.mp4` next to `--ours`: the reference left, re-timed by `shifts` (held frames for a positive `by_f`), ours right, both 960 px high, ours' length and sound. Exit 1 on a failed row, 2 when an input is missing.

Tests: `tests/test_toon_refmotion.py` makes synthetic clips (a textured frame pushed 1.00→1.08, panned 60 px, held, and held under moving dots; a 16:9 push and pan; a 60 fps pan) and checks the measures, the static rule and the compare row statuses.
