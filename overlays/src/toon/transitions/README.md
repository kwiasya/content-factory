# Toon transitions

Each kind draws one frame `i` of a `cf-toon-timeline/1` transition (`ToonTransition`, or the episode preview). All of them split the frames as `transitionSpan` in `transitionsMath.ts` does: frames before `cut_f` belong to the from-shot, frames from `cut_f` on to the to-shot. Shot frames before 0 or past `dur_f` are the shots' handles.

| Kind | Draws | Tokens |
|---|---|---|
| `ink_wipe` | The span's picture under an ink sheet with a sine edge of `wipe.waves` waves and `wipe.amp_w × width` amplitude. The ink covers the frame at the cut. | `wipe`, `timing_f.ink_wipe` |
| `panel_slide` | Both pictures as panels side by side, `layout.landscape.panel_gutter` apart (both aspects), sliding left with the `panel.ease` (in-out) curve: the from-panel from 0 to −(W + gutter), the to-panel from W + gutter to 0. The progress of frame `i` is `(i + 1) / (dur_f + 1)` (`blendSpan`). A transition `chip` is a time chip on the to-panel at `layout.<preset>.chip_x` / `chip_bottom_y` (the safe zone where the preset has none), in `type.number`. | `panel`, `mg.card.<preset>.chip_size`, `mg.radius.chip` |
| `halftone_dither` | The from-picture, with the to-picture showing through a dot screen at `splash.halftone_angle`; the cell is `splash.halftone_dot` px and the dot radius grows from 0 to the cell's half-diagonal with the `blendSpan` progress (`ditherRadius`). | `splash.halftone_dot`, `splash.halftone_angle` |
| `spot_flash` | Before the cut, the transition's `ink` solid; from the cut on, the to-picture under that ink at `flash.multiply` opacity, multiply blend. A null ink throws `transition <id>: spot_flash needs an ink` (`flashInk`). | `timing_f.flash`, `flash.multiply` |

The pure parts (offsets, radii, alpha, the ink pick, the burst and whip-streak geometry) live in `fxMath.ts` and are tested in `fxMath.test.ts`; the frame split in `transitionsMath.test.ts`.

Shot pictures (`ShotPicture` in `ToonShot.tsx`) add two more fx layers:
- **Splash burst** (`layers/SplashBurst.tsx`) in place of the plate in a Splash Shot: base `mix(paper, tint[0], tint[1])`; `burst.rays` rays and a core in lighter mixes of the same tint; three halftone rings (`burst.rings`, dot cell `burst.ring_cell`, radii as fractions of the canvas short side, 1080 in both reference canvases, so 9:16 and 16:9 frame them as A1 did at 1920×1080) in `splashInk`, unless the key's `halftone` is false; `burst.speed_lines` ink speed lines at `burst.speed_opacity`; `burst.sparkles` sparkles in the key's `rim` with a `burst.sparkle_stroke` px ink stroke. The rays, core and rings sit `splash.misregister_px` right and `splash.misregister_y` of that down, off register. The centre is the first actor's face box (its head) through the stage plane, else the camera centre (`burstCenter`).
- **Whip streaks** (`layers/WhipStreaks.tsx`) on frames where a whip camera moved since the previous frame: `whip.streaks` horizontal lines in `whip.streak_ink` at `whip.streak_opacity`, as long as that frame's screen travel, seeded by shot and frame. The whip itself travels `whip.travel_w × reference width / zoom` (`camera.ts`).
