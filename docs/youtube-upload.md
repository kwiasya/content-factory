# YouTube upload through Studio

How the Editor uploads a staged **Upload set** (`GLOSSARY.md`) to YouTube Studio with Playwright: Private first, in three phases. Decision: ADR 0019. The skill that runs it: `/upload-youtube`. The staged set and `publish.json`: `docs/youtube.md`.

One field registry (`cf.youtube.upload.FIELDS`) is the source for the staged checklist (`— как загрузить.txt`) and for the skill. `python -m cf.youtube fields <video> [--json]` prints every field that applies to the Video with its value and source, and exits 1 naming each unresolved field, a missing channel defaults file and any tag problem. `cf.youtube check` reports the same problems, so a set that stages resolves.

## Procedure

1. Preconditions: the author's go, quoted; `cf.youtube check` prints `ok`; the staged folder was staged from the current `publish.json`; `cf.youtube fields` exits 0.
2. Studio on the channel whose display name is the channel defaults' `channel_name`; a login, 2FA or captcha is the author's.
3. Dedupe against the upload log and Studio Content before the first file goes up. A resume never repeats A0 (the file upload) and does not set again a field the log has as `set` or `verified`; it reads those back and reports any drift.
4. Phase A in table order, then phase B. Phase C only on its own command.
5. Every value comes from the staged folder and the `fields` output; nothing is typed from memory.

## Stop rules

Stop, screenshot and report, leaving the video Private, when:

- the active Studio channel's name is not `channel_name`;
- a login, 2FA or captcha appears (`NEEDS_INPUT`; credentials are typed only by the author);
- the upload log has no `video_id` and Studio Content holds a video with the exact title (ask the author: resume it or upload anew);
- the checks find a copyright claim;
- a dialog, page or field is not in the tables below;
- a field this run set reads back unsaved and one more try does not save it.

A read-back difference on a field this run did not set (changed in Studio between sessions, by the author or by YouTube) is reported to the author and left as Studio holds it: she may have changed it on purpose.

Phases A and B end on Private. Public, Schedule, Unlisted and deleting a video belong to the author's command alone (phase C for Public or Schedule).

## Sources

- `P`: `publish.json` (texts, files, the `upload` block) and `video.json`.
- `C`: the channel defaults file.
- `R`: a fixed rule.
- `A`: the author, at the time.

## Phase A: the upload wizard

| Key | Page | Field | Source | Value |
|---|---|---|---|---|
| A0 | Upload | Select files | P | the staged mp4 (`video`) |
| A1 | Details | Title | P | `languages.<master>.title` |
| A2 | Details | Title A/B test | R | skip: not offered on Private |
| A3 | Details | Description | P+C | `«Описание»` of the master text file: description with chapters, `links_block`, hashtags |
| A4 | Details | Thumbnail | P | cover a; a Short: cover a when Studio offers it, else skip |
| A5 | Details | Playlists | C+P | channel `playlists` (the series playlist), plus `upload.playlists`; Shorts too |
| A6 | Details | Audience: made for kids | R | No, it's not made for kids |
| A7 | Details | Age restriction | C | `age_restriction` |
| A8 | Show more | Paid promotion | C | `paid_promotion` |
| A9 | Show more | Brand partnerships | R | untouched |
| A10 | Show more | Altered or synthetic content | R | No |
| A11 | Show more | Collaborators | C | `collaborators` |
| A12 | Show more | Allow automatic chapters | C | `auto_chapters`; long only |
| A13 | Show more | Allow automatic places | C | `auto_places` |
| A14 | Show more | Allow automatic concepts | C | `auto_concepts` |
| A15 | Show more | Tags | C+P | `default_tags` then `upload.tags`, without `#`, at most 500 characters as Studio counts them |
| A16 | Show more | Video language | P | `master` |
| A17 | Show more | Title and description language | P | `master` |
| A18 | Show more | Caption certification | C | `caption_certification` |
| A19 | Show more | Recording date and location | P | `upload.recording_date`, `upload.location`, else none |
| A20 | Show more | License | C | `license` |
| A21 | Show more | Allow embedding | C | `embedding` |
| A22 | Show more | Publish to subscriptions feed and notify subscribers | C | `notify_subscribers` |
| A23 | Show more | Remixing | C | `remixing` |
| A24 | Show more | Category | C | `category` |
| A25 | Show more | Game title | P | `upload.game`, else `video.json game.title` |
| A26 | Show more | Comments | C | `comments` |
| A27 | Show more | Show how many viewers like this video | C | `show_likes` |
| A28 | Show more | Related video | P | `upload.related_video`, else none; Shorts only |
| A29 | Video elements | Add subtitles: upload file, with timing | P | the EN SRT (`srt.en`); skip when `srt` is false |
| A30 | Video elements | Add an end screen | P+C | from `upload.end_screen.start_s` (5–20 s before the end): `upload.end_screen.elements`, else channel `end_screen_elements`; long only |
| A31 | Video elements | Add cards | P | none: the author's rule is no cards; long only |
| A32 | Checks | Copyright and ad suitability | R | wait, screenshot, record the copyright and ad results; stop on a claim |
| A33 | Visibility | Save or publish | R | Private → Save |

## Phase B: after processing

| Key | Page | Field | Source | Value |
|---|---|---|---|---|
| B1 | Video details | Read back every A field | R | each A value as Studio shows it: a field this run set and Studio did not save gets one more try; any other difference is reported and left alone |
| B2 | Languages | Title & description | P+C | per language: title and `«Описание»` of its text file (with `links_block`) |
| B3 | Languages | Subtitles | P | per language: its SRT (`srt.<lang>`), upload file with timing |
| B4 | Languages | Audio (dub) | P | per language: its dub track (`dubs.<lang>`); remove YouTube's auto-dub of that language first |
| B5 | Languages | Localized thumbnail | P | `covers.<lang>`; long only |
| B6 | Languages | Languages table screenshot | R | one screenshot of the whole table |
| B7 | Upload log | video_id | R | `upload/youtube.json` and `video.json youtube.video_id` |

## Phase C: going public, on a separate command

| Key | Page | Field | Source | Value |
|---|---|---|---|---|
| C1 | Visibility | Public or Schedule | A | as the author says |
| C2 | Details | Thumbnail Test & compare | P | covers a, b, c; long only |
| C3 | Comments | Pinned comment | P | `upload.pinned_comment`, else none |
| C4 | Upload log | published_url | R | record it; link the Video from the previous video in the series |

## Channel defaults (`cf-youtube-channel/1`)

One per Channel, at `<CF_LOCAL_ROOT>/channels/<channel>/youtube.json`, on this Mac. A JSON object; every key below is required with the type shown (strings non-empty, lists of strings, `true`/`false` flags); a missing file, a missing key or a wrong type is a problem in `check` and `fields`.

```json
{"schema": "cf-youtube-channel/1",
 "channel_name": "MADVIL",
 "links_block": "The author's links, appended to every language's description",
 "default_tags": ["mad", "madvil2", "madvil"],
 "playlists": ["How Games Really Work"],
 "age_restriction": false, "paid_promotion": false, "collaborators": [],
 "auto_chapters": false, "auto_places": false, "auto_concepts": true,
 "caption_certification": "This content has never aired on television in the U.S.",
 "license": "Standard YouTube License", "embedding": true, "notify_subscribers": true,
 "remixing": "Allow video and audio remixing", "category": "Gaming",
 "comments": "On; moderation Basic; who Anyone; sort Top", "show_likes": true,
 "end_screen_elements": ["Video: previous in the series", "Video: Best for viewer", "Subscribe"]}
```

- `channel_name`: the channel's display name in Studio; the skill checks the active channel against it.
- `links_block`: text without `<` or `>`, appended after the description in the staged text of every language and counted toward the 5000-character description limit.
- `default_tags` are always kept; `publish.json upload.tags` are appended after them, duplicates (ignoring case) dropped.
- `playlists`: the channel's series playlist; every Video of the channel, long or Short, goes in it; `upload.playlists` adds more.

## The `upload` block of `publish.json`

Optional; every key optional. Unknown keys are a problem.

```json
"upload": {"tags": ["duke nukem 3d", "build engine"], "playlists": ["Build engine"], "game": "Duke Nukem 3D",
           "recording_date": "2026-11-20", "location": "Berlin", "related_video": "Duke Nukem 3D lies to you six times",
           "end_screen": {"start_s": 907, "elements": ["Video: previous in the series", "Subscribe"]},
           "cards": [], "pinned_comment": "Which lie got you?"}
```

- A long needs `end_screen.start_s`, 5–20 s before the video's end; `elements` default to the channel's `end_screen_elements`.
- A Short with `end_screen` is a problem. Non-empty `cards` are a problem on any Video (the author's rule: no cards).

## Upload log (`cf-youtube-upload/1`)

`<video>/upload/youtube.json`, written by the skill as it goes; screenshots in `<video>/upload/shots/NN-<page>.png`.

```json
{"schema": "cf-youtube-upload/1", "video_id": "abc123XYZ", "url": "https://studio.youtube.com/video/abc123XYZ/edit",
 "published_url": null, "phase": "B", "staged": "YouTube/how-games-really-work/Duke Nukem 3D lies to you six times",
 "fields": {"A1": {"status": "verified", "value": "Duke Nukem 3D lies to you six times", "shot": "upload/shots/03-details.png"},
            "A4": {"status": "skipped", "reason": "Short: no thumbnail picker", "shot": "upload/shots/04-details.png"}},
 "languages": {"ru": {"texts": "verified", "srt": "verified", "dub": "verified", "shot": "upload/shots/21-languages.png"}},
 "checks": {"copyright": "No issues found", "ads": "Pending"}}
```

- `video_id` is written as soon as Studio shows the video link, so a broken run resumes on the same video.
- `phase`: the last phase finished (`A`, `B`, `C`).
- Field `status`: `set`, `verified`, `skipped` (with `reason`) or `blocked` (with `reason`).
