# Deadprint — house style of the Cartoon Format

Values live in the Format's style tokens: the `deadprint` section of `formats/cartoon/style.json`, plus its `canvas`, `canvases`, `safe_zone`, `pacing` and `transitions`. This file gives the rules; a number quoted here names the token it comes from. If a rule and a token disagree, stop and report.

## Principles
1. Characters are lined; the world is lineless. Only characters and the props they touch carry an ink line.
2. Saturation belongs to characters and the print layer. World colours stay under `color.world_chroma_max`.
3. One text source on screen at a time: a caption or a card, never both. A name chip is neither and may sit with either.
4. Deadpan is the default face: half-lid eyes, flat mouth. Emotion is a departure and returns to it.
5. Two registers. Flat is the default. Splash is for power moments, mock-epic setups and title cards, and ends on a cut back to Flat.

## Characters
Unit: head height H = 100 u. All sizes are in u (`character`) so line weight scales with the character.
- Civilian: 2.6 H tall. Rounded-bean head 100×92 u, pill torso, short legs, limbs 14 u capsules. All corners rounded.
- Hero: 3.4 H tall. Head 100×84 u with a jaw wedge, chest wedge (shoulders 150 u, waist 70 u), limbs 18 u ending in gauntlet and boot blocks 30 u wide. Two or three straight edges per shape, one curve. One geometric emblem. Costume in the hero's own cast ink plus Paper and Ink.
- Threat (villain, monster, zombie): at least `heights_H.threat_min`, triangles, asymmetry. Eyes take a spot colour, never Paper.
- Views: front, 3/4, profile; mirror for the other side. Hero back view only when a shot needs it.
- Eyes: Paper-white vertical pills with an ink line and an ink pupil dot. Scene lighting never tints the eyes.
- Brows: ink bars that may float above the head or hat outline.
- Mouth: lip-sync shapes A–H and X, up to `mouth_max_w_u` wide, teeth as one Paper block. Acting mouths: grin, frown, grit, smirk, shock-o, flat.
- Sets: brows 5, eyes 6, hands 5 (names in `character.sets`).
- A speaking head is at least `speaking_head_min` of frame height (20% in 9:16, 28% in 16:9). If it is smaller, reframe.

## Line, fill, shading
- Outer contour 4 u, inner lines 2 u, touched props 3 u (`line_u`). Line colour is Ink, never #000.
- Fills are flat. Characters carry no gradients.
- Flat register: one hard shadow shape per part (Ink, multiply `shadow.part_mult`) and an elliptical contact shadow (`shadow.contact_mult`).
- Splash register adds a halftone fill clipped to the shadow shapes, a rim line in the scene's spot ink on the key side, a halftone burst or speed lines in place of the plate, and misregistration (`splash`).

## Palette
- Neutrals: Paper, Paper shade, Ink, Ink soft. Pure white and pure black never appear.
- Semantic inks, print layer only: key (yellow) for the one word that matters, danger (red), gain (teal) for resources and counts going up, joke (pink) for the punch word.
- Cast inks: one reserved hue per main character, at least `cast_hue_gap_deg` apart and more than `semantic_hue_guard_deg` from every semantic ink. Cobalt and violet (`color.fill_only`) are fills only, never a text slab.
- A shot holds at most `max_spot_inks_per_shot` spot inks plus neutrals and the muted world.
- Colour script: each scene names one preset from `scene_keys` (sky pair, haze, ambient tint, key angle). Calm is warm daylight; threat is cold and desaturated with red only in the print layer; power floods the frame with the hero's ink at 30–60% (`scene_keys.power.tint_range`); the punchline returns to the calm preset.
- Value pad: a soft Paper-or-haze disc sits behind the stage plane so a face differs from what is behind it by at least `face_bg_min_dL` OKLCH L.

## Lighting
One key direction per scene. Light shafts, glow and tint only when a window, a lamp or a power motivates them. Night tint never exceeds the night preset's tint (`scene_keys.night.tint`, 45%). Silhouettes only as a named beat.

## Backgrounds
Hand-built SVG from a location kit. Five planes: sky, far, mid, stage, foreground (`planes`). Each plane mixes toward the haze colour and blurs by its token, and moves by its parallax factor. Backgrounds carry no lines and no texture except paper grain. Build each location `planes.overscan` wider and taller than both cameras need.
A generated plate is always processed before use: quantized to the scene palette, flattened, vectorized and split into the same five planes.

## Typography
- Caption: Sofia Sans Extra Condensed 900, all caps, Paper fill, Ink stroke, hard offset shadow with zero blur. One to four words, at most 18 characters per line, two lines (`type.caption`).
- Key word: one per caption, on a slab of a semantic ink tilted −2°, text in Ink (Paper on danger red).
- Slam words and titles: Dela Gothic One, all caps, one or two words.
- Card header strip: Sofia Sans Extra Condensed 900, all caps. Card body: Sofia Sans Condensed 700, sentence case. Numbers: JetBrains Mono 800.
- All caps belongs to captions, slam words and card header strips only; every other line of text, card body included, is sentence case.
- Exclamation marks and hype words are never used; titles are statements, not questions; a number is tied to a visible object (`text`, from `author/how-i-talk.md`, Never).
- Display type is condensed or slab-heavy, never rounded. Text shadows are hard, never soft.
- Text never overlaps a face box. Move the camera, not the text.
- Hold: captions `timing_f.caption_hold` frames, cards `timing_f.card_hold`.

### 9:16 placement (`layout.portrait`, `safe_zone`)
- Caption text box in the band y 980–1150, centred, max width 720. Cards in y 288–560. Focus centre y 760 ± 80.
- The caption's slab, stroke and shadow stay inside x 130–950. Any part of them at or below y 1150 stays at x ≤ 850 (the Shorts right rail). Auto-fit shrinks the caption down to `size.portrait_min` before it breaks either bound; if it still does not fit, cut words.
- Nothing readable below y 1248 or right of x 850 below y 1150.

### 16:9 placement (`layout.landscape`, `canvases.landscape.safe_zone`)
- Verbatim captions stay off the picture; subtitles ship as `.srt` closed captions.
- Keyword caption: in the lower third (`caption_band`, bottom edge at most y 926), centred by default, at least `caption_face_clear_px` from every face box. When a face box enters the band, slide the caption sideways within the safe zone to the side away from the faces. When no position in the band clears the faces, move the camera so the faces sit higher, never the caption.
- Name chips lower-left from x 120, never overlapping the caption.

## Motion graphics
Every card is Paper with a 5 px Ink stroke, a hard (8, 8) Ink shadow and a header strip in one semantic ink (`mg`). Things are stamped, wiped or typed in; they leave on a cut or a 4-frame peel. The print layer never fades. Tilt at most ±2°.

## Animation
- Characters on 2s, stepped. Camera and print layer on 1s. Background idles on 3s (`steps`).
- Pose to pose: anticipation 3 frames, move, overshoot 2 frames, hold at least 6 frames.
- Fast moves use a 1–2 frame smear part with an ink streak. Characters get no motion blur.
- Idle: blink 3 frames every 75–150 frames (seeded), breathing 1.5%.
- Deadpan hold: after a punchline, at least `deadpan_hold_min` frames with nothing moving but a blink.
- One camera move per shot: push 4–8%, parallax pan, whip 4 frames, snap-zoom 2 frames to 1.35×, impact shake 6 frames.
- Every shot changes information. Shot length (`pacing.shot_s`) is a result, not a quota.

## Transitions
Hard cut by default. Ink wipe (`timing_f.ink_wipe`) on a scene change. Panel slide with a time chip for a time or place jump. Shape match cut. Spot-colour flash of `timing_f.flash` frames, at most once per `flash_min_gap_s`. Dissolves only as a halftone dither for flashbacks.

## 9:16 and 16:9
Each aspect is framed from the same layers with its own camera, never cropped from the other.
- 9:16: one subject, vertical stack (card, face, caption), close-ups, a blurred foreground element filling the zone below y 1248.
- 16:9: two-shots, over-the-shoulder, thirds with lead room, wide establishing shots. Panel splits with 16 px Paper gutters become a vertical stack in 9:16.
- The first frame of a 9:16 cut holds a face or the key object and a caption that reads without sound.

## Forbidden
Gradients, glow or blur on characters. Pure #000 or #FFF. Soft drop shadows. More than two spot inks in a shot. Text over a face. Caption and card together. Fades in the print layer. Exclamation marks. All caps outside captions, slam words and card header strips. Any element of the bench reference's look: ball-head stick figures, an olive-tan-barn base palette, white shadowed captions at 64% height, cream cards with an orange tab, white icon pills.
