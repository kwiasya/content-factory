# YouTube upload set

How a Video becomes an **Upload set** (`GLOSSARY.md`): the folder the author uploads to YouTube by hand. Decision and trade-offs: ADR 0018. Nothing here talks to YouTube.

Order for a YouTube Video, after a verified render:

1. `python -m cf.youtube srt <video>`: the EN SRT from the final clock.
2. `python -m cf.youtube cover <video>`: the Covers from `cover/cover.json`.
3. `python -m cf.youtube chapters <video>`: the chapter lines of every language, to read over.
4. `python -m cf.youtube check <video>`: `ok`, or one problem a line and exit 1.
5. Only when the author asks: `python -m cf.publish <video> --platform youtube [--copy]`.

Each command takes `--spec PATH` for a spec outside its default place. Paths inside a spec are relative to the Video folder or absolute.

## `publish.json` (`cf-youtube/1`)

One per Video, at `<video>/publish.json`. The writer writes `languages` (and the cover hook words); finish fills in the file paths.

```json
{"schema": "cf-youtube/1",
 "name": "Duke Nukem 3D lies to you six times",
 "video": "renders/duke-build-long-en-v1-4k-upload.mp4",
 "master": "en",
 "srt": {"en": "subtitles/duke-build-long-en.srt", "names": {"richard-gray": "RICHARD \"LEVELORD\" GRAY"}},
 "dubs": {"ru": "dub/ru/duke-build-long-dub-ru.wav", "uk": "dub/uk/duke-build-long-dub-uk.wav", "de": "dub/de/duke-build-long-dub-de.wav"},
 "covers": ["cover/duke-build-long-cover-v1-a.jpg", "cover/duke-build-long-cover-v1-b.jpg", "cover/duke-build-long-cover-v1-c.jpg"],
 "chapters": {"props": "build/gamelong/props-final-4k.json", "first": "intro"},
 "languages": {"en": {"title": "Duke Nukem 3D lies to you six times",
                      "description": "Duke Nukem 3D's mirror isn't a mirror…\n\nChapters\n{chapters}\n\nSources…",
                      "hashtags": ["#DukeNukem3D", "#BuildEngine"],
                      "chapters": {"intro": "The mirror is a hole", "rule": "The rule", "lie1": "Lie 1/6: Walls that move"}},
               "ru": {"title": "…", "description": "…\n\nГлавы\n{chapters}\n\n…", "hashtags": ["…"], "chapters": {"intro": "…"}}},
 "notes": ["End screen from 15:07 to the end", "Altered content: Yes"]}
```

- `name`: the name in Готовые ролики; defaults to the master language's title. `/` becomes `-`, `:` becomes ` -`.
- Required keys: `schema`, `video`, `master`, `srt`, `dubs`, `covers`, `chapters`, `languages`. A missing key is a problem.
- `srt`: `{"en": PATH, "names": {speaker-key: NAME}}`, or `false` for a wordless Video. `names` maps quote speakers to their on-screen names.
- `dubs`: language → full-mix Dub track, `{}` for none. The `languages` keys must equal the master plus the dub languages.
- `covers`: one list for every language, or language → list (`{"en": […], "de": […]}`) for per-language Covers. At most 3 per language.
- `chapters`: `{"props": PATH, "first": KEY}` from GameLong props, `{"list": [{"at_s": 0, "key": "intro"}, …]}` for other Formats, or `false` for a Short.
- `languages.<lang>`: `title`, `description` with a single `{chapters}` line (none for a Short), `hashtags`, and `chapters`: a title for every chapter key.
- `notes`: lines copied into the checklist (end screen, altered content, pinned comment).

## SRT

`cf.youtube srt <video> [--lang en] [--clock REL] [--spec] [--out PATH] [--force]`. Clock: `video.json paths.vo.<lang>`; output: `<video>/subtitles/<slug>-<lang>.srt`. It refuses to overwrite an existing file without `--force`; regenerate over a file the author has seen only with her go.

- Text is the clock's display words `words[].w`, never `say`.
- Each cue at most 2 lines of 42 characters; cues break at sentence ends, then clause punctuation; about 7 s at most; no tiny cues.
- Every cue of a quote line starts with the speaker's name: `names[speaker]`, else the key upper-cased with hyphens as spaces, then `:`.
- A cue starts on its first word and ends 0.35 s after its last word, at least 0.05 s before the next cue.
- `HH:MM:SS,mmm` rounded half up, LF, UTF-8 without BOM, trailing newline.
- A clock line without words, a word over 42 characters or a line that cannot be laid out is one error line and exit 1.

## Chapters

From props: the first part at 0:00, then every part with a card at `floor(card_f / fps)` (fps from `video.json`); parts without a card (a recap, the outro) stay inside the chapter before them. Dubs run on the master clock, so every language shares the stamps. Stamps print as `M:SS`, from one hour `H:MM:SS`.

YouTube's rules, checked: first at 0:00; at least 3; strictly ascending; each at least 10 s; the last at least 10 s before the video's end; every key titled in every language.

## Texts

The description's `{chapters}` line becomes the chapter lines. Title 1–100 characters; description plus hashtags at most 5000; no `<` or `>` in either; hashtags start with `#`. A Short ends its hashtags with `#shorts` once.

## Covers: `cover/cover.json` (`cf-cover/1`)

`cf.youtube cover <video> [--spec cover/cover.json] [--out DIR] [--only a,b]`.

```json
{"schema": "cf-cover/1", "canvas": [3840, 2160], "thumb": [1280, 720], "stem": "duke-build-long-cover-v1",
 "style": "formats/game-mechanics-short/style.json",
 "keep_out": [[0.80, 0.82, 1.0, 1.0]], "keep_in": [[0, 0, 1, 1]],
 "variants": [
   {"id": "a", "src": "cover/src/ch07-s03-f680.png", "crop": [0, 140, 2743, 1683],
    "layers": [{"loop": {"cx": 2690, "cy": 1090, "rx": 640, "ry": 780, "width": 30, "seed": 7}},
               {"hook": {"lines": [[["THE MIRROR", "white"]], [["IS A ", "white"], ["HOLE", "accent"]]], "centre": [1080, 1080], "size": 330}}]},
   {"id": "c", "src": {"video": "renders/x-4k.mp4", "frame": 420}, "place": {"scale": 0.8, "anchor": "bottom-right", "bg": "halo"},
    "layers": [{"hook": {"lines": [[["6", "accent"]]], "centre": [560, 820], "size": 1100}}]}]}
```

- `src`: a frame file, or `{"video", "frame"}` taken with ffmpeg `select=eq(n,N)`.
- `crop` `[x0, y0, x1, y1]` scales that box back to the canvas; `place` puts the source scaled by `scale` at `anchor` (`top-left`, `top-right`, `bottom-left`, `bottom-right`, `center`) on `bg`.
- `layers` draw in order: `loop` (marker loop: `cx`, `cy`, `rx`, `ry`, `width`, `seed`) and `hook` (`lines` of `[text, colour]` runs, `centre`, `size`, optional `line_gap`, `align`).
- Colours `white`, `accent`, `halo` are `style.json` `color.marker_white`, `color.marker`, `color.marker_halo`; the font is `fonts.caption.file` under `overlays/public/`.
- `keep_out` / `keep_in` are canvas fractions. 16:9 defaults to YouTube's duration badge; a 9:16 spec names its own zones.
- `lang` on a variant adds `-<lang>` to its file names.

Writes `<stem>-<id>[-<lang>]-4k.png`, `<stem>-<id>[-<lang>].jpg` (thumb size, under 2 MB), `compare.png` (each at full and quarter size, keep-out zones outlined) and `cover-report.json` (text box, `clear`, `inside`, JPEG bytes and quality). Exit 1 when a hook touches a keep-out zone or leaves keep-in; the files are still written to look at.

## Check

`cf.youtube check` reads only. Besides the spec, chapters and texts above:

- video exists; with chapters it is wider than tall; a Short (`chapters: false`) is vertical and at most 180 s;
- the SRT parses; cues ascend without overlap, at most 2 lines of 42 characters, the last ends by the video's end;
- each Dub is as long as the video within one frame;
- each Cover is a JPEG, 1280×720 or 1080×1920, under 2 MB.

## Staging

`cf.publish <video> --platform youtube [--spec] [--copy] [--root]` runs the check first and stops on any problem. `channel` comes from `video.json`.

```
<root>/YouTube/<channel>/<folder>/          <folder> = <name>; a Short: <name> (shorts)
    <name>.mp4                              a Short: <name> (shorts).mp4
    <name> — субтитры EN.srt                unless srt is false
    <name> — дорожка RU.wav                 one per Dub language
    <name> — обложка a.jpg                  a, b, c; a per-language Cover adds " DE"
    <name> — текст EN.txt                   one per language: Язык, Название, Описание with chapters, hashtags
    <name> — как загрузить.txt              which file goes where in Studio, notes, waivers
```

Files are hard-linked into `.<folder>.partial/` (copied across volumes, where linking is refused, or with `--copy`), the old `<folder>/` goes to the Trash (`CF_TRASH`, default `~/.Trash`), then the partial folder takes its name. A failure before that removes the partial folder and leaves the old one. A hard link shares the file: a re-render written in place over the same path changes the staged file too.
