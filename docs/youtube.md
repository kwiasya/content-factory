# YouTube upload set

How a Video becomes an **Upload set** (`GLOSSARY.md`): the folder that goes up to YouTube. Decision and trade-offs: ADR 0018. Nothing here talks to YouTube; the upload itself, through Studio, Private first, is `docs/youtube-upload.md` (ADR 0019, `/upload-youtube`).

Order for a YouTube Video, after a verified render:

1. `python -m cf.youtube srt <video>`: the EN SRT from the final clock; then `--lang <l>` for each Dub language with a display clock.
2. `python -m cf.youtube cover <video>`: the Covers from `cover/cover.json`.
3. `python -m cf.youtube chapters <video>`: the chapter lines of every language, to read over.
4. `python -m cf.youtube check <video>`: `ok`, or one problem a line and exit 1; `WARN` lines (packaging advice, below) come before `ok` and never stop it.
5. `python -m cf.youtube fields <video> [--json]`: every Studio field with its value and source, then the title preview (below); exit 1 naming each field still to fill in (`docs/youtube-upload.md`); the upload waits for exit 0.
6. Only when the author asks: `python -m cf.publish <video> --platform youtube [--copy]`.
7. Only on the author's go: `/upload-youtube`.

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
 "upload": {"tags": ["duke nukem 3d"], "end_screen": {"start_s": 907}},
 "notes": ["Check the end screen video"]}
```

- `name`: the name in Готовые ролики; defaults to the master language's title. `/` becomes `-`, `:` becomes ` -`.
- Required keys: `schema`, `video`, `master`, `srt`, `dubs`, `covers`, `chapters`, `languages`. A missing key is a problem.
- `srt`: `{"en": PATH, "<lang>": PATH, …, "names": {speaker-key: NAME}}`, or `false` for a wordless Video. `en` is required; any other language is optional and must have texts in `languages`; a language without one gets no SRT. `names` maps quote speakers to their on-screen names, one Latin spelling shared by every language.
- `dubs`: language → full-mix Dub track, `{}` for none. The `languages` keys must equal the master plus the dub languages plus `auto_dub`.
- `auto_dub`: optional list of languages whose audio is YouTube's auto-dub. Such a language has texts and optionally covers and an SRT but no dub of ours; it is not the master and not in `dubs`. Studio keeps its auto-dub (B4).
- `covers`: one list for every language, or language → list (`{"en": […], "de": […]}`) for per-language Covers. At most 3 per language.
- `chapters`: `{"props": PATH, "first": KEY}` from GameLong props, `{"list": [{"at_s": 0, "key": "intro"}, …]}` for other Formats, or `false` for a Short.
- `languages.<lang>`: `title`, `description` with a single `{chapters}` line (none for a Short), `hashtags`, and `chapters`: a title for every chapter key.
- `upload`: optional Studio values that are not texts or files (tags, playlists, game, end screen, cards, pinned comment); contract in `docs/youtube-upload.md`.
- `notes`: lines copied to the end of the checklist, under `Заметки`.

## SRT

`cf.youtube srt <video> [--lang en] [--clock REL] [--spec] [--out PATH] [--force]`. Clock: `--clock`, else `video.json paths.vo_display.<lang>`, else (EN only) `paths.vo.en`; output: `<video>/subtitles/<slug>-<lang>.srt`. Any language other than EN takes a display clock (below); a dub clock such as `dub/<lang>/vo-<lang>-on-en.json` holds the spoken words and is refused. It refuses to overwrite an existing file without `--force`; regenerate over a file the author has seen only with her go.

- Text is the clock's display words `words[].w`, never `say`.
- Each cue holds at most 2 lines of the language's width; cues break only between words (tokens), at sentence ends, then clause punctuation; about 7 s at most; no tiny cues.
- Every cue of a quote line starts with the speaker's name: `names[speaker]`, else the key upper-cased with hyphens as spaces, then `:`.
- A cue starts on its first word and ends 0.35 s after its last word, at least 0.05 s before the next cue.
- `HH:MM:SS,mmm` rounded half up, LF, UTF-8 without BOM, trailing newline.
- A clock line without words, a word wider than a line or a line that cannot be laid out is one error line and exit 1.

Layout profile per language (`srt.profile`):

| Language | Tokens join with | Line width | Sentence ends | Clause marks (comma) | Tiny cue below |
|---|---|---|---|---|---|
| en | space | 42 characters | `.?!` | `,:;` (`,`) | 32 |
| ru, uk, de, es, pt, fr, it, tr, pl, any other | space | 42 characters | `.?!…`, also before closing `»"”’“‘)` (de closes with `“ ‘`) | `,:;—–`, also before a closing mark (`,`) | 32 |
| ja | nothing | 32 cells, a full-width character is 2 | `。！？!?…`, also before `」』）)` | `、，,：:；;` (`、，,`) | 24 cells |
| ko | space | 32 cells, a full-width character is 2 | `.?!…`, also before `"”)` | `,:;` (`,`) | 24 cells |
| ar | space | 42 characters | `.!?؟…` | `،؛,:` (`،,`) | 32 |
| hi | space | 42 characters | `।॥.?!` | `,;:` (`,`) | 32 |

A line break after a sentence end or a clause mark is preferred over one after a comma. Arabic stays in logical order without direction marks; Hindi counts code points.

## Display clock (`cf-display-clock/1`)

The written subtitle words of one Dub language on the master clock, at `dub/<lang>/vo-<lang>-display.json`; `video.json paths.vo_display.<lang>` points at it. The sound stage writes it for each Dub language that gets subtitles.

```json
{"schema": "cf-display-clock/1", "language": "ru", "source_clock": "dub/ru/vo-ru-on-en.json",
 "master_clock": "plates/vo-en-v3-final.json", "words_from": "dub clock words, respellings undone by hand",
 "lines": [{"id": "c01.l01", "speaker": "narrator", "text": "Зеркало в Duke Nukem 3D — не зеркало.",
            "words": [{"w": "Зеркало", "s": 0.789, "e": 1.269}, {"w": "в", "s": 1.349, "e": 1.389}, …]}]}
```

- Lines in master-clock order, with the same ids as the dub clock. `cf.youtube srt` takes each line's `speaker` and `quote` from the EN master clock line with the same id (the clock at `master_clock`, else `video.json paths.vo.en`, relative to the Video); the display clock may carry them, but the master wins. It refuses the clock (one line, exit 1) when the master clock file is missing or lacks a line id.
- `text` is the written form: `written-<lang>.json[id]` where it exists, else the dub text with the TTS respellings undone (digits, names as written, no U+0301 stress marks, typographic quotes kept).
- `words[].w` are written tokens. Where tokens join with a space, no token holds whitespace and the tokens joined with one space equal `text` with its whitespace collapsed. In fr, a mark French typography spaces off (`?`, `!`, `:`, `;`, `»`, `«`) may be a token of its own, as the text has it (`Pourquoi ?`); a standalone `?` or `!` still ends a sentence and `:` or `;` is still a clause mark, a standalone `»` is neither. In ja, the tokens joined with nothing equal `text`; a space between Latin words sits at the end of a token; tokens are phrase-sized (a bunsetsu with its particle and punctuation), at most 8 full-width characters.
- No token is wider than a line. Punctuation sticks to the token next to it; a standalone `—` or `«…»` token is allowed and takes the time of the token before it.
- Times are seconds on the master clock as placed in the Dub mix (the timebase of `vo-<lang>-on-en.json`): `s ≤ e`, `s` never decreasing within a line, the first `s` is the line's `placed_first_word`, the last `e` its `placed_last_word_end`. A written token that stands for several spoken ones spans the first one's `s` to the last one's `e`. For ja, ko, hi and ar, align by characters, then group into tokens; `words_from` records how the words were made.
- `cf.youtube srt --lang <l>` refuses the clock (one line, exit 1) when `schema` is not `cf-display-clock/1`, `language` is not `<l>`, a word lacks `w`, `s` or `e`, a line's tokens do not join back to its `text`, or a time runs backwards.

## Chapters

From props: the first part at 0:00, then every part with a card at `floor(card_f / fps)` (fps from `video.json`); parts without a card (a recap, the outro) stay inside the chapter before them. Dubs run on the master clock, so every language shares the stamps. Stamps print as `M:SS`, from one hour `H:MM:SS`.

YouTube's rules, checked: first at 0:00; at least 3; strictly ascending; each at least 10 s; the last at least 10 s before the video's end; every key titled in every language.

## Texts

The description's `{chapters}` line becomes the chapter lines; the channel's `links_block` (`docs/youtube-upload.md`) follows the description in every language. Title 1–100 characters; description plus links block plus hashtags at most 5000; no `<` or `>` in either; hashtags start with `#`. A Short ends its hashtags with `#shorts` once.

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
- `font` on a variant replaces the style font for its hooks: `{"family": "Geeza Pro Bold", "file": "/System/Library/Fonts/GeezaPro.ttc", "index": 1}`. `file` is absolute or relative to the Video folder; `index` is the face in a `.ttc` (default 0); `family`, when given, must equal the face's family and style name as Pillow reads it (`" ".join(font.getname())`).
- Without `font`, a variant whose hook text the style font lacks takes the default font of the missing characters' script:

  | Script (languages) | Default font |
  |---|---|
  | Bengali (bn), Gurmukhi (pa), Hebrew (he), Malayalam (ml), Tamil (ta), Telugu (te) | `overlays/public/fonts/NotoSans{Bengali,Gurmukhi,Hebrew,Malayalam,Tamil,Telugu}-Bold.ttf` (OFL, in the repo) |
  | Arabic (ar) | `/System/Library/Fonts/GeezaPro.ttc` 1 |
  | Devanagari (hi) | `/System/Library/Fonts/Kohinoor.ttc` 3 |
  | Hangul (ko) | `/System/Library/Fonts/AppleSDGothicNeo.ttc` 6 |
  | Han, Hiragana, Katakana (ja) | `/System/Library/Fonts/ヒラギノ角ゴシック W8.ttc` 0 |

- The font, given or default, must hold every character of the variant's hooks, digits too (spaces and controls aside). Three defaults lack Latin digits and punctuation: Geeza Pro has no 0–9 and no `, ! ? : - " ' ( ) %` (an Arabic hook writes Arabic-Indic digits such as `٣`, or takes a font), Noto Sans Hebrew has no 0–9 and no `. , ! ? : " ' ( ) %`, Noto Sans Bengali has no 0–9 and no `. , : - " ' ( ) %`. A Hebrew or Bengali hook with any of them takes a macOS face that has them: Hebrew `{"file": "/System/Library/Fonts/ArialHB.ttc", "index": 1}` (Arial Hebrew Bold), Bengali `{"file": "/System/Library/Fonts/KohinoorBangla.ttc", "index": 3}` (Kohinoor Bangla Bold). A font that lacks one, missing characters from several scripts or from a script with no default font (Georgian, Thai, …: give the variant a font), a missing file, a face index the file lacks or another family stops the run before anything is written, naming the variant and the characters.
- Hook runs are listed left to right as they stand on screen, in every script; the text inside a run is in logical (typing) order. An Arabic line read "٣ غرف" (٣ first, at the right) is `[["غرف", "white"], [" ", "white"], ["٣", "accent"]]`.
- Shaping follows the hook's text, not `lang`: a hook with any character outside Latin, Cyrillic, Greek, Han, Kana, Hangul, Bopomofo and the common marks and digits is shaped with raqm (letter joining, conjuncts, matras, right-to-left order); every other hook keeps Pillow's basic layout, so Latin, Cyrillic and CJK covers stay pixel-identical. The direction is right to left when the first letter with a strong direction is Hebrew or Arabic, else left to right; `lang`, when set, goes to raqm as the language. Pillow's wheel carries raqm but loads fribidi at start-up and looks only in `/usr/local/lib`: `brew install libraqm`, then run those covers as `DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib .venv/bin/python -m cf.youtube cover …`. Without raqm a spec with such hooks exits 1 naming their variants, before anything is written.

Writes `<stem>-<id>[-<lang>]-4k.png`, `<stem>-<id>[-<lang>].jpg` (thumb size, under 2 MB), `compare.png` (each at full and quarter size, keep-out zones outlined) and `cover-report.json` (text box, `clear`, `inside`, JPEG bytes and quality). Exit 1 when a hook touches a keep-out zone or leaves keep-in; the files are still written to look at.

## Check

`cf.youtube check` reads only. Besides the spec, chapters and texts above:

- video exists; with chapters it is wider than tall; a Short (`chapters: false`) is vertical and at most 180 s;
- every SRT named in `srt` exists and parses; cues ascend without overlap, at most 2 lines of its language's width (42 characters; 32 cells for ja and ko), the last ends by the video's end;
- each Dub is as long as the video within one frame;
- each Cover is a JPEG, 1280×720 or 1080×1920, under 2 MB.
- what is present of the Studio values is well formed: the channel defaults file (when it exists) is an object with keys of the right type and a plain-text links block, the tags are written without `#` or commas within 500 characters, no Video has cards, and a long's end screen starts 5–20 s before the end while a Short has none. Fields still to fill in do not stop `check` or staging: `fields` and the checklist list them (`docs/youtube-upload.md`).

Packaging warnings, printed as `WARN <where>: <what>` after the problems; they never change the exit code, staging or the upload (`cf.youtube.packaging`):

- Title against cover (R12-08, the title and the cover carry different halves of the hook): each language's title, and each `upload.ab_titles` entry after the first against the master language's covers, shares no content word with the hook text of that language's covers in `cover/cover.json`. A cover is matched to its variant by file name (`<stem>-<id>[-<lang>].jpg`); a language without its own covers takes the shared list. In Title and thumbnail mode (`upload.ab_titles` with 2 or more master-language covers, B7 in `docs/youtube-upload.md`) master title i is compared only with its paired cover i; otherwise every title meets every cover of its language. Content words: runs of letters, marks and digits, NFC-normalized, case-folded, ё read as е, minus a short stopword list for en, ru, uk, de, fr, es, pt and it (other languages compare every word; no stemming); ja, zh and th, written without spaces, are not compared. No `cover/cover.json`: nothing to compare; one that cannot be read or is not the `cf-cover/1` shape (a variant without a string id, `layers` not a list, a layer or hook not an object, a line not a list of `[text, colour]` runs), or whose stem makes none of the listed covers: one warning, and nothing is compared.
- A/B titles that reword one title (R14-12, test deliberately different variants): the game name (`upload.game`, else `video.json game.title`) is left out of every title, and with 3 titles so are the words all three share; then two `upload.ab_titles` sharing 60 % or more of their content words (shared over all, Jaccard) warn.

## Title preview

`cf.youtube fields` prints, after the field lines, one `title preview <lang> (<characters>): 40 → … | 60 → …` line per language and per A/B title after the first (`<master> ab <n>`): what survives a cut at about 40 characters (a mobile feed) and 60 (desktop search), with `…`, or the whole title when it fits. An East Asian Wide or Fullwidth character (CJK, Hangul, full-width forms) counts 2. The cut falls at the last space that fits, or between two characters of a CJK run (Japanese, Chinese; not Hangul, which breaks at spaces), so a ja title with a Latin prefix is cut inside its Japanese; with neither, at the limit. The count in brackets is characters. `--json` gives the same as `title_preview`. A preview only: R12-07 calls 50 characters a heuristic, so nothing passes or fails on length.

## Staging

`cf.publish <video> --platform youtube [--spec] [--copy] [--root]` runs the check first and stops on any problem. `channel` comes from `video.json`.

```
<root>/YouTube/<channel>/<folder>/          <folder> = <name>; a Short: <name> (shorts)
    <name>.mp4                              a Short: <name> (shorts).mp4
    <name> — субтитры EN.srt                one per language in srt (EN, then RU, …); none when srt is false
    <name> — дорожка RU.wav                 one per Dub language
    <name> — обложка a.jpg                  a, b, c; a per-language Cover adds " DE"
    <name> — текст EN.txt                   one per language: Язык, Название, Описание with chapters and links block, hashtags
    <name> — как загрузить.txt              phases A, B, C: one line per Studio field (key page → field → value [source]),
                                            then per language its text, SRT and dub, waivers, notes last
```

Files are hard-linked into `.<folder>.partial/` (copied across volumes, where linking is refused, or with `--copy`), the old `<folder>/` goes to the Trash (`CF_TRASH`, default `~/.Trash`), then the partial folder takes its name. A failure before that removes the partial folder and leaves the old one. A hard link shares the file: a re-render written in place over the same path changes the staged file too.
