# Deadprint — house style of the Cartoon Format

Values live in the Format's style tokens: the `deadprint` section of `formats/cartoon/style.json`, plus its `canvas`, `canvases`, `safe_zone`, `pacing` and `transitions`. This file gives the rules; a number quoted here names the token it comes from. If a rule and a token disagree, stop and report.

## Principles
1. Characters are lined; the world is lineless. Only characters and the props they touch carry an ink line.
2. Saturation belongs to characters and the print layer. World colours (every plane fill after haze and tint) stay at or under `color.world_chroma_max`; the sky plane may reach `color.sky_chroma_max`.
3. One text source on screen at a time: a caption or a card, never both. A name chip is neither and may sit with either.
4. Deadpan is the default face: half-lid eyes, flat mouth. Emotion is a departure and returns to it.
5. Two registers. Flat is the default. Splash is for power moments, mock-epic setups and title cards, and ends on a cut back to Flat: the Shot after a Splash scene enters on a hard cut into a Flat scene, and an episode never ends in Splash.

## Characters
Unit: head height H = 100 u. All sizes are in u (`character`) so line weight scales with the character.
- Civilian: 2.6 H tall. Rounded-bean head 100×92 u, pill torso, short legs, limbs 14 u capsules. All corners rounded.
- Hero: 3.4 H tall. Head 100×84 u with a jaw wedge, chest wedge (shoulders 150 u, waist 70 u), limbs 18 u ending in gauntlet and boot blocks 30 u wide. Two or three straight edges per shape, one curve. One geometric emblem. Costume in the hero's own cast ink plus Paper and Ink.
- Threat (villain, monster, zombie): at least `heights_H.threat_min`, triangles, asymmetry. Eyes take a spot colour, never Paper.
- Animals are characters of any height with a head of H = 100 u; props are lined objects a character touches, with no face and only the 3 u prop line.
- Views: front, 3/4, profile; mirror for the other side. Hero back view only when a shot needs it.
- Eyes: vertical pills in eye white (`character_palette.eye_white`) with an ink line and an ink pupil dot. Scene lighting never tints the eyes.
- Brows: ink bars that may float above the head or hat outline.
- Mouth: lip-sync shapes A–H and X, up to `mouth_max_w_u` wide. The inside is Ink, the tongue `character_palette.tongue`, the teeth one Paper block. Acting mouths: grin, frown, grit, smirk, shock-o, flat.
- Sets: brows 5, eyes 6, hands 5 (names in `character.sets`).
- A speaking head is at least `speaking_head_min` of frame height (20% in 9:16, 28% in 16:9). If it is smaller, reframe.

## Line, fill, shading
- Outer contour 4 u, inner lines 2 u, touched props 3 u (`line_u`). Line colour is Ink, never #000.
- The silhouette: the outer parts together are stroked in Ink at twice the outer width behind the fills, and each part then draws its own 2 u edge, so the contour reads 4 u and the joints inside stay thin.
- The key light comes from the scene's `key_deg`, a compass bearing (0 = from the top, clockwise); each part's hard shadow lies on the side away from it, shifted `shadow.offset_u` × the part's shade, and a flipped character keeps the world's light.
- Fills are flat. Characters carry no gradients.
- Flat register: one hard shadow shape per part (Ink, multiply `shadow.part_mult`) and an elliptical contact shadow (`shadow.contact_mult`).
- Splash register adds a halftone fill clipped to the shadow shapes, a rim line in the scene's spot ink on the key side, a halftone burst or speed lines in place of the plate, and misregistration (`splash`).
- The scene tint mixes into part fills, hands and eyelids, never into the eye whites, pupils, brows, mouth, lines or shadows; in Splash characters take no tint at all.
- A character on the foreground plane is one lineless silhouette in that plane's world colour, so it may blur with the plane.

## Palette
- Neutrals: Paper, Paper shade, Ink, Ink soft. Pure white and pure black never appear.
- Semantic inks, print layer only: key (yellow) for the one word that matters, danger (red), gain (teal) for resources and counts going up, joke (pink) for the punch word.
- Cast inks: one reserved hue per main character. Any two cast inks differ by at least `cast_hue_gap_deg` of OKLCH hue, checked on the base colours and again under every case in `cast_check_under` (each scene preset's tint and the Flat shadow shape). Each cast ink sits more than `semantic_hue_guard_deg` of hue from every semantic ink, except the pairs in `semantic_guard_exempt`: orange and danger stay apart by layer, since danger lives only in the print layer and orange only on its cast member. Cobalt and violet (`color.fill_only`, contrast against Ink 3.35 and 3.93) are fills only, never a text slab.
- Spot inks are counted by token: a semantic ink in the print layer, or a cast ink on its own character. Nothing else is a spot ink, whatever its chroma; skin, hair, civilian costumes and props stay below `muted_chroma_max` so they never read as one, and the tongue is a face part. Per shot: at most `spot_inks.print_max_per_shot` semantic inks, `spot_inks.cast_max_per_shot` cast inks and `spot_inks.total_max_per_shot` in all, so two leads and one key slab is a legal two-shot.
- Character palette (`color.character_palette`): skin from the `skin` tones, each with its own shade for the nose and the shadow shape; hair from `hair`; civilians dress from `civilian_costume`, muted. Entries marked `proposed` are proven at the style-frame gate before use. Civilian costume colours within `costume_slab_hue_guard_deg` of hue from danger or key are accents only in a shot with a slab of that ink (a cap, collar, scarf or trim): their summed area on one character is at most `costume_slab_accent_max_share` of that character's silhouette, measured on the front view at rest as the union of all Rig parts in u². A larger area of such a colour keeps the character out of shots with that slab. A cast gives its members different skin tones where the story allows. Leads wear their cast ink plus Paper and Ink.
- Colour script: each scene names one preset from `scene_keys` (sky pair, haze, ambient tint, key angle). Calm is warm daylight; threat is cold and desaturated with red only in the print layer; power floods the frame with the hero's ink at 30–60% (`scene_keys.power.tint_range`); the punchline returns to the calm preset.
- Value pad: a soft Paper-or-haze disc sits behind the stage plane so a face differs from what is behind it by at least `face_bg_min_dL` OKLCH L.

## Lighting
One key direction per scene. Light shafts, glow and tint only when a window, a lamp or a power motivates them. Night tint never exceeds the night preset's tint (`scene_keys.night.tint`, 45%). Silhouettes only as a named beat.

## Backgrounds
Hand-built SVG from a location kit. Five planes: sky, far, mid, stage, foreground (`planes`). Each plane mixes toward the haze colour and blurs by its token, and moves by its parallax factor. Backgrounds carry no lines and no texture except paper grain, which holds still for the length of a Shot. Build each location `planes.overscan` wider and taller than both cameras need.
A generated plate is always processed before use: quantized to the scene palette, flattened, vectorized and split into the same five planes.

## Typography
- Caption: Sofia Sans Extra Condensed 900, all caps, Paper fill, Ink stroke, hard offset shadow with zero blur. One to four words, at most 18 characters per line, two lines (`type.caption`).
- Key word: one per caption, on a slab of a semantic ink tilted −2°, text in Ink on every slab (Ink on danger is 5.2:1; Paper would be 2.84:1).
- Slam words and titles: Dela Gothic One, all caps, one or two words, one or two lines, at most `type.slam.max_chars_line` characters a line (9 in 9:16, 14 in 16:9). Auto-fit drops the size from `size` toward `size.*_min` until every line, stroke and shadow included, fits `type.slam.fit_width` (x 130–950 in 9:16, the safe width in 16:9); a line that still does not fit at the minimum is not a slam word, and goes into a caption instead.
- Card header strip: Sofia Sans Extra Condensed 900, all caps. Card body: Sofia Sans Condensed 700, sentence case. Numbers: JetBrains Mono 800.
- All caps belongs to captions, slam words and card header strips only; every other line of text, card body included, is sentence case.
- Exclamation marks and hype words are never used; titles are statements, not questions; a number is tied to a visible object (`text`, from `author/how-i-talk.md`, Never).
- Display type is condensed or slab-heavy, never rounded. Text shadows are hard, never soft.
- Text never overlaps a face box. Text moves only inside its own band; when the band has no clear place, the camera moves.
- Hold: captions `timing_f.caption_hold` frames, cards `timing_f.card_hold`.

### 9:16 placement (`layout.portrait`, `safe_zone`)
- Caption text box in the band y 980–1150, centred, max width 720. Cards in y 288–560. Focus centre y 760 ± 80.
- The caption's slab, stroke and shadow stay inside x 130–950. Any part of them at or below y 1150 stays at x ≤ 850 (the Shorts right rail). Auto-fit shrinks the caption down to `size.portrait_min` before it breaks either bound; if it still does not fit, cut words.
- Nothing readable below y 1248 or right of x 850 below y 1150.

### 16:9 placement (`layout.landscape`, `canvases.landscape.safe_zone`)
- Verbatim captions stay off the picture; subtitles ship as `.srt` closed captions.
- Keyword caption, in this order: (1) centred in the lower third (`caption_band`, bottom edge at most y 926), at least `caption_face_clear_px` from every face box; (2) if a face box is in the way, slide it sideways inside the band and the safe zone, first away from the faces it covers when centred, then the other way, then at the next smaller size (16:9 only; in 9:16 a caption on a face is a reframe error naming the face and the Shot); (3) if no position in the band clears the faces, move the camera so the faces sit higher. The caption never leaves its band.
- Name chip lower-left from x 120 (`chip_x`, bottom at `chip_bottom_y`). The chip gives way to the caption: it shows only while no caption overlaps its box, so it comes in after the caption leaves or waits for one that sits clear of it.

## Motion graphics
Every card is Paper with a 5 px Ink stroke, a hard (8, 8) Ink shadow and a header strip in one semantic ink (`mg`). Things are stamped, wiped or typed in; they leave on a cut or a 4-frame peel. The print layer never fades. Tilt at most ±2°.
- Four card kinds: a title is slam words with an optional sub-line and no Paper box; a rule card has a header strip, an optional alert icon and mono chip, a body and an optional mono foot; a label is a header pill on its own, anchored on a point in the world; a count card ticks a mono number up.
- Slam words may tilt up to `type.slam.tilt_deg` (6°); cards stay inside ±2° (`mg.card.<preset>.tilt_deg`).
- Card header text is Paper with a 7 px Ink stroke (`type.card_header`); the stroke carries the contrast on every ink, so the Ink-on-slab rule stays the caption key slab's.

## Animation
- Characters on 2s, stepped. Camera and print layer on 1s. Background idles on 3s (`steps`).
- Pose to pose: anticipation 3 frames, move, overshoot 2 frames, hold at least 6 frames.
- Fast moves use a 1–2 frame smear part with an ink streak. Characters get no motion blur.
- Idle: blink 3 frames every 75–150 frames (seeded), breathing 1.5%. A character may carry a Rig idle (a slow sway or bob within `character.idle`) for the whole shot.
- Deadpan hold: after a punchline, at least `deadpan_hold_min` frames with nothing moving but a blink; idles and plate loops freeze where they stand.
- One eased camera path per shot per aspect, no roll; outside a freeze every shot travels at least `camera.travel_min`; a push up to `timing_f.push_pct`, a path inside `camera.zoom`; plus at most one impulse (whip 4 frames, snap-zoom 2 frames to 1.35×, impact shake 6 frames). Camera arrivals land on words.
- Plate motion on 3s: things sway, smoke, drift, flow, light up or fly past only when something in the world causes them (a draught, a kettle, a lamp, a road, birds); everything else on the plate never moves. Motion colours are world colours under the world chroma limit.
- Every shot changes information. Shot length (`pacing.shot_s`) is a result, not a quota.

## Transitions
Hard cut by default. Ink wipe (`timing_f.ink_wipe`) on a scene change. Panel slide with a time chip for a time or place jump. Shape match cut. Spot-colour flash of `timing_f.flash` frames, at most once per `flash_min_gap_s`, in a named semantic or cast ink that counts as a spot ink of the Shot it cuts into. Dissolves only as a halftone dither for flashbacks.
Every transition other than the hard cut is rendered by the Toon engine as its own transition clip, built from the layers of both Shots, and the assembler lays it on a transitions track above a hard cut. Resolve's own transitions are not part of the house style.

## 9:16 and 16:9
Each aspect is framed from the same layers with its own camera, never cropped from the other.
- 9:16: one subject, vertical stack (card, face, caption), close-ups, a blurred foreground element filling the zone below y 1248.
- 16:9: two-shots, over-the-shoulder, thirds with lead room, wide establishing shots. Panel splits with 16 px Paper gutters become a vertical stack in 9:16.
- The first frame of a 9:16 cut holds a face or the key object and a caption that reads without sound.

## Forbidden
Gradients, glow or blur on characters. Pure #000 or #FFF. Soft drop shadows. More spot inks in a shot than `spot_inks` allows. Text over a face. Caption and card together. Fades in the print layer. Exclamation marks. All caps outside captions, slam words and card header strips. Any element of the bench reference's look: ball-head stick figures, a world built on olive, tan and barn red as its base (an olive costume on a civilian is fine), white shadowed captions at 64% height, cream cards with an orange tab, white icon pills.
