# Toon layers: plate motion (Deadprint)

How `Plate.tsx` draws a Shot's `motion` (`docs/toon.md`, plan section 3) with the pure functions in `../motion.ts` and the thin `Ambient.tsx`. Every amount (degrees, sizes, opacities, speeds, periods, frames) comes from the motion entry or from `style.json` `deadprint` (`steps.bg_idle`, `ambient.drift`, `ambient.flock`). The ratios below are shape: proportions of an entry's own size, never absolute look values.

## Time
- `fm = motionFrame(f, dur_f, deadpan_from_f)`: the Shot frame clamped to `[0, min(dur_f, deadpan_from_f ?? dur_f)]`. The punchline tail and the handles freeze every entry where it stands.
- Loops (`sway`, `smoke`, `drift`, a `key` with `loop_f`, the flock's flap) sample `stepFrame(fm, steps.bg_idle)`. Travel (`flock` flight and bob, `flow`) and a timed `key` (no `loop_f`) sample `fm` on 1s, like the camera.
- Seeds are `<shot id>|m<entry index>|<n>` (`n` the tagged item's place in `items`, or the emitted node). No clock, no `Math.random`.

## Drawing order per plane
Items (each with the transforms and paint of every entry that tags it, in entry order), then the plane's emitted shapes (`smoke`, `flock`, `drift`, `flow`, in entry order), then the plane's actors. Every fill goes through `worldColor` for its plane, like the items.

## Kinds
- `sway`: `rotate(deg × sin(2π (t / period_f + phase)))` about the item's pivot, with a seeded phase for each item.
- `key`: the authored item (no transform, its own fill and opacity) holds until the first key. From a key on, each field takes the key's value or carries the one before. A segment eases by the `ease` of the key it arrives at. The nth tagged item runs `n × stagger_f` frames late. With `loop_f`, time wraps every `loop_f`. The transform is `translate(pivot + d) rotate(rot) scale(sx sy) translate(−pivot)`. `opacity` multiplies the item's own opacity. `fill` mixes from the previous fill to the key's (both through `worldColor`).
- `smoke`: `n` puffs spaced evenly over `period_f`. Over its life `t` (0 to 1) each puff rises by `rise × t` and bends `drift × t²` to the side. It grows from `r[0]` to `r[1]`, with opacity `opacity × 4t(1 − t)`.
- `drift`: `n` motes at seeded places in `box`, wrapping at its edges. Each moves at `vel` times a seeded speed and wobbles by `wobble` over a seeded period inside `ambient.drift.wobble_period_f`. With `twinkle`, opacity swings between 0 and `opacity` over `ambient.drift.twinkle_period_f`.
- `flow`: `n` dots of radius `r`, evenly spaced along the polyline from a seeded offset. They move `speed` px a frame and wrap at the end.
- `flock`: `n` birds perched at `from`, spread `spread` wide, the nth leaving `n × ambient.flock.stagger_f` frames after `at_f`. Each flies to `to` over `dur_f` with progress `t (1 + t) / 2`, so it starts at half speed and accelerates. It bobs over `ambient.flock.bob_period_f`, flaps over `flap_f` on the stepped frame, and is gone from the frame its flight ends (`t ≥ 1`). `at_f` may be negative, so a flock can already be in flight at the cut.

## Shape ratios (`motion.ts`)
- Smoke: side sway `0.5 × r[0]`; a puff is `0.85` as tall as it is wide.
- Flock: vertical spread `0.5 × spread`; bird size `size × (0.75 … 1.25)`; bob `0.2 × size`; a perched bird is an ellipse `0.35 × 0.3` of its size. The gull: wings lift `0.55 × size × flap`, the inner wing control at `0.45 × size`, wing arch `0.2` of the lift, dip `0.12 × size`, trailing edge `0.08 × size`, belly `0.3 × size`.
- Drift: speed factor `0.5 … 1.5` of `vel`.
