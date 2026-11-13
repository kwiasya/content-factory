# Toon cards

The print layer's cards, drawn as SVG over the shot. `index.ts` maps each `Card.kind` to its component; every component gets `CardProps` (the card, its frame, aspect, reference size, camera, location and the face boxes over its span).

- Layout is pure: `../cardLayout.ts` `layoutCard` fits text and places the card from the `deadprint.mg.card.<preset>` tokens, and throws with the card id when a header, body or slam word does not fit, or when every allowed position covers a face. `CardFrame.tsx` loads the faces, measures with the canvas and applies stamp-in, peel-out and tilt.
- `title`: slam words in `type.slam` (ink stroke and hard shadow, Paper face), tilted `type.slam.tilt_deg`, an optional sub-line and mono chip. No Paper box. 9:16 centred in `layout.portrait.card_band`; 16:9 at the top-left of the safe zone. In 9:16 a title owns y 288 to `focus_y − focus_tol` (680), above the face: the slam shrinks from `slam.size.portrait` in 2 px steps until its tilted box, shadow and sub-line included, fits that region, and below `portrait_min` the render fails with the card id.
- `rule`: Paper card, header strip in the card's ink, optional alert icon and mono chip in the strip, body lines, optional mono foot in `ink_soft`.
- `count`: the rule card with a JetBrains Mono number ticking up every `timing_f.counter_tick` frames (`countAt`), done by half the card's span.
- `label`: the header strip alone as a pill; world cards centre on their anchor point.

Screen cards sit at the top of `layout.<preset>.card_band` and try `mg.card.<preset>.x` in order (16:9: left at `chip_x`, right at `x_right`, centre). Anything new a card reads must already be in the cards hash slice (`../renderJobs.ts`).
