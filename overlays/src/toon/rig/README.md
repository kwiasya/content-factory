# Toon rig drawing (Deadprint)

How `layers/Actor.tsx` draws a `cf-rig/1` rig, and what each set looks like. Look at any rig with the `ToonRigSheet` composition (`{timeline, rigId}`): every view at rest, the eye, brow, gaze, mouth and hand sets, every pose and every cycle frame.

## Modules
- `faceParts.ts`: eyes, brows and the 15 mouths as drawing primitives in u, ported from the A1 page. Paths use absolute `M L Q C Z` only, so `primBox` bounds them by their control points.
- `hands.ts`: 5 hand sets in a `round` (civilian mitten) and a `block` (hero gauntlet) style.
- `shading.ts`: the light vector, the shadow shift, the key tint and the Splash parameters.
- `idle.ts`: seeded blinks and breath.

## Drawing order per actor
1. Contact shadow: `rig.contact` `[rx, ry]` (default `character.shadow.contact_u`), ink at `character.shadow.contact_mult`, multiply.
2. Splash only: the rim, the silhouette in `env.rim` shifted toward the light by `splash.rim_u + line_u.outer`.
3. The silhouette: every `outer` part (and the hands on an `outer` part) in ink, stroked at `2 × line_u.outer`. This is the 4 u contour.
4. Parts by `z` (ties keep file order). Each part: its fill mixed toward the key tint, its hard shadow, its edge (`outer` and `inner` 2 u, `prop` 3 u, `none` no edge). The hands of a slot follow right after the slot's part, so they take its z: "hands at their slots" means where hands are placed, not that they draw on top of everything (a far hand behind the body stays behind it).
5. The face, right after the last part of the head's subtree (so hair and hats sit under the brows, and an arm in front of the head still covers the face): eyes, mouth, then brows.

An actor in `env.silhouette` (plane `fg` in a Flat Shot) is only the union of its parts and hands in that colour.

## Light and shadow
- `key_deg` is a compass bearing the light comes from: 0 from the top, 90 from the right, 315 from the upper left. `L = (sin θ, −cos θ)`.
- A part's shadow is the part minus itself shifted by `L × character.shadow.offset_u × shade`, so it falls on the side away from the light. The shift is turned into the part's own frame, so rotated limbs keep the world direction, and it is mirrored under `flip`.
- `shade` 0 gives no shadow. Narrow parts (limbs under 16 u) are nearly all shadow at `shade` 1: author them at 0.4–0.8, as A1 does (arms 0.7, hands and noses 0.45). Hands use `character.shadow.hand_shade`.
- Flat: ink at `character.shadow.part_mult`, multiply. Splash: ink at `splash.halftone_opacity` plus a halftone of `splash.halftone_dot` px cells (dots `splash.halftone_dot_ratio` of the cell) at `splash.halftone_angle`, in `mix(env.splashInk, ink, splash.halftone_ink_mix)` (`world.ts` `splashInk`: the key's `tint_ink`, else `ink_soft`); the fill and shadow are offset by `splash.misregister_px` right and `splash.misregister_y` of that down (fixed in the world), the edge is not.

## Tint
Part fills, hand fills and the eyelid skin mix toward `key.tint` by its alpha. The eye white, pupils, brows, mouth interior, teeth, tongue, ink lines and shadows never do. Splash characters take no tint.

## Faces (`view.face`, head-part frame)
- `eyes`: two centres (one may be `null` in profile), `eye_wh` the pill size, `pupil_r`.
- Eye states: `open` (lid at 22 %), `half` (lid at 50 %, the deadpan), `closed` (all lid, a lid line at 62 %), `wide` (no lid, 7 u taller, pupil 0.75 × `pupil_r`), `happy-squint` (lid at 46 % and a lower lid at 30 %), `pinpoint` (no lid, 4 u taller, 2.4 u pupil).
- Gaze `center | left | right | up | down` moves the pupil 70 % of the free width sideways or 45 % of the free height up or down.
- Brows sit at `brow_y`, 2 u outward of each eye, `brow_wh` big. `neutral`, `up` (raised 9 u, tilted out), `angry` (down 5 u, 18° toward the nose), `sad` (inner ends up 16°), `one-up` (the second brow raised 9 u). They are drawn last and may float past the head's outline.
- Mouths at `mouth`, scaled by `mouth_scale`; every mouth is at most `mouth_max_w_u` (46 u) wide at scale 1. Lip sync (Rhubarb shapes): `X` rest, `A` closed (M B P), `B` teeth, `C` open, `D` wide open, `E` rounded, `F` pucker (W, OO), `G` teeth on lip (F, V), `H` tongue (L). Acting: `grin`, `frown`, `grit`, `smirk`, `shock-o`, `flat`.

## Hands (`view.slots`)
`{part, at, set: "hands", style, size_u, fill}`; `at` is in the part's frame and +y points down the arm toward the fingertips. Every drawing stays within `size_u × 2` of the slot. Hands are mirrored so thumbs face the body: the mirror is decided once per slot and view, from where the slot sits at rest (left of the root pivot is mirrored), never per frame, so a hand that swings across the centre line in a pose or cycle keeps its thumb on the same side. The set comes from `face.hands` (actor or key).
- `round`: `open` (palm and thumb), `fist`, `point` (finger down the arm), `grip` (closed around a dark gap), `thumb` (thumb out to the side).
- `block`: the same five as rounded blocks.

## Idle
- Blink: the eyes are `closed` for `timing_f.blink` frames. The first blink starts between `blink_gap[0] / 4` and `blink_gap[0]` frames into the Shot, the next ones `blink_gap` apart, all on the character step, seeded by `env.seed` (`<shot>|<cast>|<index>`). Head-handle frames hold frame 0.
- Breath: the `torso` part's own drawing scales in y by up to `breath_pct / 2` % over `timing_f.breath_period`, on the character step, with a seeded phase; off during a cycle and from `deadpanFrom` on.

## Authoring a rig
1. Lay out the front view in u with H = 100 u: the head part (`role: "head"`) about 100 u tall, its top `height_H × 100` u above the root pivot, the feet at y 0.
2. Give each part a `dir`, a `z` and a `line`: `outer` for what makes the silhouette (body, limbs, head, hat), `inner` for details inside it (collar, emblem, patch), `prop` for held objects.
3. Set `shade` on narrow parts (see above) and on parts that should read flat (0).
4. Place the face in the head's frame and the hand slots at the ends of the arms.
5. Validate with `python -m cf.toon validate`, then open `ToonRigSheet` in Studio and compare it with A1's cast sheet.
