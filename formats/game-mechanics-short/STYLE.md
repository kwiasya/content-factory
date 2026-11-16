# Style: Marker (game-mechanics short)

The look of every Video in the "how games really work" short series. Tokens: `style.json` (the only place the marker colours are defined). Renderer: the Remotion composition `GameShort` in `overlays/src/gameshort/` (helper `overlays/gameshort.mjs`). Stills: `style-frames/` (on disk, not in git); motion tests and masters: the Video's `renders/` (`~/Movies/content-factory/videos/minecraft-wheat/renders/`).

## Rules

- Picture: scene, marker infographics, handwritten labels (≤ 3 words), the quote card and captions. No hook title, closing question, code cards, text plaques, chips, header boxes, corner marks, logos, mascot, end card or channel name.
- Colour: two marker colours and no third. Red-orange `#FF5A36` (`color.marker`) marks what the voice points at now; white marker marks the structure around it (the other field, neighbour cells, frames, picked blocks, empty strip cells). An element turns red when the voice names it and white when the voice moves on. Both strokes carry a thin dark halo so they read on green and on sky. The white marker token is video-motion's to add to `style.json`.
- Infographics are drawn like a pen on paper: wobbly hand-drawn lines, boxes and cells (never filled flat squares), strokes that draw on over 0.3–0.55 s, digits and figures in Caveat. World-space elements (outlines, the section box, marks over plants, roll strips) ride the scene's camera; counters sit in screen space inside the readable area.
- Text is white with a dark outline (`caption.shadow`, `hand_text`), so it reads on green and busy scenes: handwriting measures 9.6–10.2:1 against its outline and 6.9:1 against the plate under it on the round-3 scene (red handwriting was 2.2:1; red with a dark halo 3.1–3.9:1). The one red figure is the penalty mark "÷2", drawn as marker strokes with the dark halo.
- Caption: PT Sans Bold, white, black outline, centred on y 1268, at most 2 lines of 696 px (58 px, down to 52 to keep a page, 44 only for one long word). Words build as they are spoken: the whole page is reserved, upcoming words at 50 %, each word ramps to white over 0.1 s. A page ends at a sentence end, else at the strongest punctuation, else splits evenly.
- Label (`cues`): a handwritten figure or name ("solid wheat", "1 in 3", "≈ 68 s") in white outlined Caveat Bold, tilted −6°, writing in left to right (0.35 s), optionally with a hand-drawn loop, arrow or wavy underline in marker (the loop draws on over 0.55 s, the arrow 0.15 s). Labels point at named scene `anchors`, keyed on every frame they are drawn from the plate's `anchors-<lang>.jsonl` (`gameshort.mjs props`), so a label rides the moving camera. Several labels may be on screen together when the voice names several things (two fields); labels never overlap each other or a counter. No label or infographic lives across a scene cut (`cuts`: the dips to black and a cutaway's cut out and cut back); a caption page that would linger just past a cut or appear just before one moves onto the cut.
- Quote card: the quote's own voice-over words in white (built like a caption, in language-specific quote marks) and the name below in white handwriting. No photo, no panel.
- Readable content stays in x 120–888, y 288–1248; captions are the only text below 1248 and nothing goes below 1340.
- Languages: `lang` is `en` (first), `ru` or `de`; one composition, only `lang` changes. Both fonts cover Latin, ÄÖÜß, Cyrillic, ×½÷—„“«».

## Loop seam

The Video loops through a Minecraft creeper explosion (Asset `@footage/maynkraft-vzryv-na-zelyonom-fone-1080-x-1920`, Pack `davinci-templates`; the file is 1920×1080, scaled ×1.78 to cover the frame, centred).

- Layers, bottom to top: plate → text → keyed explosion → flat smoke plate (`color.smoke`).
- Source frame 26 is both frame 0 and the last frame. Start: source 26–103 from frame 0 (78 frames), with the voice starting under it. End: source 0–26 over the last 27 frames, starting right after the last word.
- Smoke plate: 100 % on frame 26 on both sides; rises 0→100 % over source 23–26 at the end, falls 100→0 % over 26–30 at the start (frame 26 alone leaves ~2.6 % of the frame open).
- Boom: the clip's own audio at −20 dB, split at source frame 26: the tail starts the mix, the attack ends it. Remotion delays audio by whole milliseconds, so the attack starts on a frame that is a multiple of 3 and the audio file carries 2 silent frames in front (`explosion-boom-pad2.wav`, `audioPadFrames: 2`); the halves meet sample-exactly. Music bed at −34 dB, ducked 10 dB under the attack.
- No voice from 0.3 s before the seam to 0.5 s after; the last spoken word ends before the end explosion starts; captions (the last page's hold included), labels, infographics and the quote are gone when it starts. The composition throws when a timeline breaks these rules.

## Delivery

`node gameshort.mjs master --slug <slug>` renders a lossless master (PNG + PCM) into the Video's `renders/`, then the H.264/AAC MP4 and, with `--x2`, the same played twice and encoded once, so the join sits inside one AAC stream. A single MP4 that a player loops passes the seam through the AAC encoder delay and padding, and players and platforms differ in how they trim them; to keep that from becoming a click, the single MP4 gets a 5 ms half-sine fade at both ends of its audio (`--edge-fade-ms`, 0 = off): at worst a 10 ms dip inside the boom, never a step. The x2 file and the master have no fade.
