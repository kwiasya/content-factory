# Style: Marker (game-mechanics short)

The look of every Video in the "how games really work" short series. Tokens: `style.json` (the only place the marker colour `#FF5A36` is defined). Renderer: the Remotion composition `GameShort` in `overlays/src/gameshort/` (helper `overlays/gameshort.mjs`). Stills and the motion test: `style-frames/`.

## Rules

- Minimal. Per beat: one caption plus at most ONE marker note. The hook title appears only on the hook. No panels, code cards, chips, corner marks, logos, mascot, end card or channel name in the picture.
- One accent: the marker colour, for notes, the quote's name and the closing question. Everything else is white ink with a black outline (`caption.shadow`) or the scene itself.
- Caption: PT Sans Bold, white, black outline, centred on y 1268, at most 2 lines of 696 px (58 px, down to 52 to keep a page, 44 only for one long word). Words build as they are spoken: the whole page is reserved, upcoming words at 50 %, each word ramps to white over 0.1 s. A page ends at a sentence end, else at the strongest punctuation, else splits evenly.
- Note (`cues`): a hand-drawn loop, arrow, wavy underline or a handwritten figure ("1/3", "÷2", "chance ×½") in Caveat Bold, tilted −6°. A loop draws on over 0.55 s like a pen, then the arrow (0.15 s), then the label writes in left to right (0.35 s). Notes point at named scene `anchors` (static points now; keyed per frame later).
- Hook title: PT Sans Bold 96 px (72 min, 3 lines), centred on y 690, words rise in 0.1 s apart; fully in by 1.2 s.
- Quote card: the quote's own voice-over words in white (built like a caption, in language-specific quote marks) and the name below in marker. No photo, no panel.
- Closing question: written in marker (Caveat Bold 92 px), line by line left to right, gone before the end explosion starts.
- Readable content stays in x 120–888, y 288–1248; captions are the only text below 1248 and nothing goes below 1340.
- Languages: `lang` is `en` (first), `ru` or `de`; one composition, only `lang` changes. Both fonts cover Latin, ÄÖÜß, Cyrillic, ×½÷—„“«».

## Loop seam

The Video loops through a Minecraft creeper explosion (Asset `@footage/maynkraft-vzryv-na-zelyonom-fone-1080-x-1920`, Pack `davinci-templates`; the file is 1920×1080, scaled ×1.78 to cover the frame, centred).

- Layers, bottom to top: plate → text → keyed explosion → flat smoke plate (`color.smoke`).
- Source frame 26 is both frame 0 and the last frame. Start: source 26–103 from frame 0 (78 frames). End: source 0–26 over the last 27 frames.
- Smoke plate: 100 % on frame 26 on both sides; rises 0→100 % over source 23–26 at the end, falls 100→0 % over 26–30 at the start (frame 26 alone leaves ~2.6 % of the frame open).
- Boom: the clip's own audio at −20 dB, split at source frame 26: the tail starts the mix, the attack ends it. Remotion delays audio by whole milliseconds, so the attack starts on a frame that is a multiple of 3 and the audio file carries 2 silent frames in front (`explosion-boom-pad2.wav`, `audioPadFrames: 2`); the halves meet sample-exactly. Music bed at −34 dB, ducked 10 dB under the attack.
- No voice from 0.3 s before the seam to 0.5 s after; the last spoken word ends ≥ 1.2 s before the end; captions, notes, quote and question are gone before the end explosion starts. The composition throws when a timeline breaks these rules.

## Delivery

`node gameshort.mjs master` renders a lossless master (PNG + PCM, keep it in the Video's `renders/`, not in the repo), then the H.264/AAC MP4 and, with `--x2`, the same played twice and encoded once, so the join sits inside one AAC stream.
