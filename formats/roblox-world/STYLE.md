# Roblox world: series bible

Rules of the narrated spin-off. Values live in `style.json`; a number quoted here names its token. Names the episode file uses are frozen in `src/cf/rbx/episode.py` and listed in `docs/rbx-episode.md`. Everything not said here follows `formats/roblox-family/STYLE.md`. If a rule and a token disagree, stop and report.

## Principles

1. Voice first. The narration sets the clock: the takes are never fitted to shot lengths, and the picture retimes to them (`python -m cf.rbx clock`).
2. The sound wins. A meme sound always plays in the clear and the narration sits in the gaps; a line may run over the tail of a long sound, never over its head.
3. Readable with the sound off. Emoji bubbles translate each meme sound, and the picture carries the rest.
4. Dub-ready. No wordplay that breaks in translation; signs use digits, emoji or «IT».
5. Fast and alive, as in `roblox-family`: a cut about every second, nothing freezes.

## Cast

The Lil Bro family keeps its roles. The town roles (`mailman`, `granny`, `seller`, `customer`, `cop`, `driver`, `teacher`, `kid`, `neighbour`, `narrator`) wear new costumes, hats and glasses included, on the same Bacon Hair body and the shared face decals; their scales are `ROLE_SCALE` (`kid` 0.72, `granny` 0.95, the others 1.0). `kid`, `neighbour` and `customer` may appear several times in a shot, each with its own `id` and `outfit`: the classmates are kids, the waiter and the residents neighbours. The narrator is never seen except his arms in a `pov_hands` shot.

## Sets

The `town` set, a room per spot (`town_street`, `kiosk`, `road`, `classroom`, `it_room`, `cafe`, and `lil_bro_house`, the family house from outside), and, for the family segment, the `family_home` kitchen, also seen from outside through its window (`window_out`). Names: `docs/rbx-episode.md`, Set `town`.

## Layout

The full layout of `roblox-family` (`layout_full`, `safe_zone`, equal tokens): faces inside the face keep-in, nothing in the UI keep-outs. No title is burned, so the title box is free. Pixel tokens are at 1080×1920; the 2160×3840 final scales them by `canvases.final.scale` (2).

## Shot grammar

As in `roblox-family`, with these changes:

- Frame 0 has no required camera (`pacing.opening_camera` null), but it is already in motion.
- A shot that starts on a narration word or a meme slot carries a `cut` anchor and is flexible: the clock sets its length. A shot is at least `pacing.min_shot_f` (8) frames; a hold over `pacing.max_hold_s` (2.5 s) needs its reason.

## Narration

- Line windows: each line plays from `narration.pre_roll_f` (2) frames before its first word to `narration.post_roll_f` (4) after its last; items are `narration.gap_f` (4) frames apart unless an item sets its own gap.
- A meme slot holds its sound in the clear for its `dur_f`; no meme sound may start within `narration.word_guard_f` (2) frames of a spoken word, except a bed and a sound marked as under the voice.
- The take level is `sound.voice_lufs` (−16 LUFS); the bed ducks `sound.narration_duck_db` (9 dB) under each line window, padded by `sound.narration_duck_pad_s`.

## Bubbles

An emoji-only speech bubble over a speaker's head (`bubble` tokens): white, a 6 px black outline and a soft shadow, emoji at 96 px, popping in over `pop_f` (3) frames and out over `out_f` (2). It follows the head inside `bubble.box`, never covers a face, holds at least `min_dur_f` (12) frames, holds 1–3 emoji (`max_emoji`), and at most two show at once (`max_on_screen`). Never a letter or a digit.

## Sound

- Loudness −14 LUFS ±1, true peak ≤ −1 dBTP.
- A hit at least every `sound.max_hit_gap_s` (3 s), a bed change at least every `sound.bed_change_max_s` (6 s); the bed ducks `bed_duck_db` (4 dB) under each hit.
- No loop (`sound.allow_loop` false).

## Acceptance

- `python -m cf.rbx validate` reports no problems; the shots' frames equal the narration clock.
- Length 50–55 s; median shot 0.9–1.2 s.
- No burned text except bubbles and in-world signs; faces inside the safe zone.
- Every meme sound plays in the clear; loudness and peak as above.
- An EN SRT ships with the upload.
