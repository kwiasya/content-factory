# YouTube upload through Studio

How the Editor uploads a staged **Upload set** (`GLOSSARY.md`) to YouTube Studio with Playwright: Private first, in three phases. The Test & compare is set up in phase B, on the Private video: Studio saves it as Ineligible (not public) and starts it when the video goes Public. Decision: ADR 0019. The skill that runs it: `/upload-youtube`. The staged set and `publish.json`: `docs/youtube.md`.

One field registry (`cf.youtube.upload.FIELDS`) is the source for the staged checklist (`— как загрузить.txt`) and for the skill. `python -m cf.youtube fields <video> [--json]` prints every field that applies to the Video with its value and source, and exits 1 naming each field still to fill in (a gap: an unresolved field, a missing channel defaults file or a missing required key in it) and each problem. `cf.youtube check` and staging stop only on problems, what is wrong in what is present (a channel defaults key of the wrong type, a links block YouTube refuses, a bad tag, cards, an end screen outside its window); the staged checklist lists the gaps under «Нужно заполнить до загрузки», so a Video can be staged before every field is known, and uploaded only once `fields` exits 0.

## Who fills what

- The write stage writes `upload.tags`, `upload.game`, `upload.pinned_comment` and `upload.ab_titles` with the YouTube texts.
- The finish stage (or motion, when it places the end card) writes `upload.end_screen.start_s` from the end card's timing.
- The channel defaults are written once per Channel, from the channel's settings in Studio.

## Procedure

1. Preconditions: the author's go, quoted; `cf.youtube check` prints `ok`; the staged folder was staged from the current `publish.json`; `cf.youtube fields` exits 0.
2. Studio on the channel whose display name is the channel defaults' `channel_name`; a login, 2FA or captcha is the author's.
3. Dedupe against the upload log and Studio Content (the exact title, and the mp4 file name, which Studio shows as the title of a draft) before the first file goes up. A resume never repeats A0 (the file upload) and does not set again a field the log has as `set` or `verified`; it reads those back and reports any drift.
4. Phase A in table order, then phase B. Phase C only on its own command.
5. Every value comes from the staged folder and the `fields` output; nothing is typed from memory.

## Stop rules

Stop, screenshot and report, leaving the video Private, when:

- the active Studio channel's name is not `channel_name`;
- a login, 2FA or captcha appears (`NEEDS_INPUT`; credentials are typed only by the author);
- the upload log has no `video_id` and Studio Content holds a video with the exact title or the mp4 file name (ask the author: resume it or upload anew);
- A6 has source `A` (no `made_for_kids` in the channel defaults): ask the author before setting it;
- the checks find a copyright claim;
- a dialog, page or field is not in the tables below;
- a field this run set reads back unsaved and one more try does not save it.

Never press A/B Testing on a video whose Test & compare is saved: Studio answers «Start a new experiment? This deletes your current experiment.», and confirming it deletes the test. A saved test is checked only through the titles it lists and its stored test thumbnails; on that dialog, cancel it, stop and report.

A read-back difference on a field this run did not set (changed in Studio between sessions, by the author or by YouTube) is reported to the author and left as Studio holds it: she may have changed it on purpose.

Phases A and B end on Private. Public, Schedule, Unlisted and deleting a video belong to the author's command alone (phase C for Public or Schedule).

## Sources

- `P`: `publish.json` (texts, files, the `upload` block) and `video.json`.
- `C`: the channel defaults file.
- `R`: a fixed rule.
- `A`: the author, at the time.

## Phase A: the upload wizard

| Key | Page | Field | Applies | Source | Value |
|---|---|---|---|---|---|
| A0 | Upload | Select files | all | P | the staged mp4 (`video`) |
| A1 | Details | Title | all | P | `languages.<master>.title` |
| A2 | Details | Test & compare | all | R | skip: set up after processing as B7 (Test & compare); a Short: skip, no Test & compare |
| A3 | Details | Description | all | P+C | `«Описание»` of the master text file: description with chapters, `links_block`, hashtags |
| A4 | Details | Thumbnail | all | P | cover a; a Short: cover a when Studio offers it, else skip |
| A5 | Details | Playlists | all | C+P | channel `playlists` (the series playlist), plus `upload.playlists`; Shorts too |
| A6 | Details | Audience: made for kids | all | C | `made_for_kids`; without it, ask the author (source `A`) |
| A7 | Details | Age restriction | all | C | `age_restriction` |
| A8 | Show more | Paid promotion | all | C | `paid_promotion` |
| A9 | Show more | Brand partnerships | all | R | untouched |
| A10 | Show more | Altered or synthetic content | all | R | No |
| A11 | Show more | Collaborators | all | C | `collaborators` |
| A12 | Show more | Allow automatic chapters | long | C | `auto_chapters` |
| A13 | Show more | Allow automatic places | all | C | `auto_places` |
| A14 | Show more | Allow automatic concepts | all | C | `auto_concepts` |
| A15 | Show more | Tags | all | C+P | `default_tags` then `upload.tags`, without `#` or commas, at most 500 characters as Studio counts them |
| A16 | Show more | Video language | all | P | `master` |
| A17 | Show more | Title and description language | all | P | `master` |
| A18 | Show more | Caption certification | all | C | `caption_certification` |
| A19 | Show more | Recording date and location | all | P | `upload.recording_date`, `upload.location`, else none |
| A20 | Show more | License | all | C | `license` |
| A21 | Show more | Allow embedding | all | C | `embedding` |
| A22 | Show more | Publish to subscriptions feed and notify subscribers | all | C | `notify_subscribers` |
| A23 | Show more | Remixing | all | C | `remixing` |
| A24 | Show more | Category | all | C | `category` |
| A25 | Show more | Game title | all | P | `upload.game`, else `video.json game.title`; only when the category is Gaming |
| A26 | Show more | Comments | all | C | `comments` |
| A27 | Show more | Show how many viewers like this video | all | C | `show_likes` |
| A28 | Show more | Related video | short | P | `upload.related_video`, else none |
| A29 | Video elements | Add subtitles: upload file, with timing | all | P | the EN SRT (`srt.en`); skip when `srt` is false |
| A30 | Video elements | Add an end screen | long | P+C | from `upload.end_screen.start_s` (5–20 s before the end): Import from video → the channel's latest video before this one; check it against the end card, change only the start time |
| A31 | Video elements | Add cards | long | P | none: the author's rule is no cards |
| A32 | Checks | Copyright and ad suitability | all | R | wait, screenshot, record the copyright and ad results; stop on a claim |
| A33 | Visibility | Save or publish | all | R | Private → Save |

A30: in Studio's end-screen editor, Import from video and pick the channel's latest video before this one, set the start time to `upload.end_screen.start_s`, then check the imported elements against the end card; when they clash, change only the start time, if Studio allows it. The elements themselves are never rebuilt by hand. An end screen the author edited in Studio afterwards is her edit, not drift: B1 and a resume read back only that an end screen exists, and leave it as it is.

## Phase B: after processing

| Key | Page | Field | Applies | Source | Value |
|---|---|---|---|---|---|
| B1 | Video details | Read back every A field | all | R | each A value as Studio shows it: a field this run set and Studio did not save gets one more try; any other difference is reported and left alone |
| B2 | Languages | Title & description | all | P+C | per language: title and `«Описание»` of its text file (with `links_block`) |
| B3 | Languages | Subtitles | all | P | per language: its SRT (`srt.<lang>`), upload file with timing |
| B4 | Languages | Audio (dub) | all | P | per language: its dub track (`dubs.<lang>`); remove YouTube's auto-dub of that language first; a language in `auto_dub` keeps YouTube's auto-dub: upload nothing, remove nothing, read back that the Languages table lists it; when the table does not list it (YouTube did not auto-dub it, or auto-dub is off), log `blocked`, report it to the author and upload nothing |
| B5 | Languages | Localized thumbnail | long | P | `covers.<lang>` |
| B6 | Languages | Languages table screenshot | all | R | one screenshot of the whole table |
| B7 | Details | Test & compare: set up the test | long | P | one test, mode by what is present: `upload.ab_titles` with 2 or more master-language covers → Title and thumbnail (pairs: title 1 + cover a, 2 + b, 3 + c); `upload.ab_titles` with fewer than 2 covers (none or one) → Title only; no `upload.ab_titles` and 2–3 covers → Thumbnail only; skip when neither has 2. Read back: the listed titles, the stored test thumbnails and the status Ineligible (not public) while Private |
| B8 | Upload log | video_id | all | R | `upload/youtube.json` and `video.json youtube.video_id` |

## Phase C: going public, on a separate command

Public or Schedule, the test's status, the pinned comment and the link from the previous video.

| Key | Page | Field | Applies | Source | Value |
|---|---|---|---|---|---|
| C1 | Visibility | Public or Schedule | all | A | as the author says |
| C2 | Details | Test & compare: status | long | R | confirm the status changes from Ineligible to running, from the test's listed titles and thumbnails, never by pressing A/B Testing; skip when B7 was skipped |
| C3 | Comments | Pinned comment | all | P | `upload.pinned_comment`, else none |
| C4 | Upload log | published_url | all | R | record it; link the Video from the previous video in the series |

## Channel defaults (`cf-youtube-channel/1`)

One per Channel, at `<CF_LOCAL_ROOT>/channels/<channel>/youtube.json`, on this Mac. A JSON object; every key below is required except `made_for_kids`, with the type shown (strings non-empty, lists of strings, `playlists` non-empty, `true`/`false` flags). A missing file or key is a gap (`fields`, the checklist); a file that is not a JSON object, a wrong schema or a key of the wrong type is a problem (`check`, staging).

```json
{"schema": "cf-youtube-channel/1",
 "channel_name": "MADVIL",
 "links_block": "The author's links, appended to every language's description",
 "default_tags": ["mad", "madvil2", "madvil"],
 "playlists": ["How Games Really Work"],
 "made_for_kids": false, "age_restriction": false, "paid_promotion": false, "collaborators": [],
 "auto_chapters": false, "auto_places": false, "auto_concepts": true,
 "caption_certification": "This content has never aired on television in the U.S.",
 "license": "Standard YouTube License", "embedding": true, "notify_subscribers": true,
 "remixing": "Allow video and audio remixing", "category": "Gaming",
 "comments": "On; moderation Basic; who Anyone; sort Top", "show_likes": true}
```

- `channel_name`: the channel's display name in Studio; the skill checks the active channel against it.
- `made_for_kids`: optional; without it the skill asks the author before A6.
- `links_block`: plain text as Studio shows it (`1. My TG channel: https://t.me/…`), without `<`, `>` or Markdown links (`[…](…)`), appended after the description in the staged text of every language and counted toward the 5000-character description limit.
- `default_tags` are always kept; `publish.json upload.tags` are appended after them, duplicates (ignoring case) dropped.
- `end_screen_elements` is no longer read (the end screen is imported, A30); an old file that has it still passes.
- `playlists`: the channel's series playlist; every Video of the channel, long or Short, goes in it; `upload.playlists` adds more.

## The `upload` block of `publish.json`

Optional; every key optional. Unknown keys are a problem.

```json
"upload": {"tags": ["duke nukem 3d", "build engine"], "playlists": ["Build engine"], "game": "Duke Nukem 3D",
           "recording_date": "2026-11-20", "location": "Berlin",
           "end_screen": {"start_s": 907},
           "cards": [], "pinned_comment": "Which lie got you?",
           "ab_titles": ["Duke Nukem 3D lies to you six times", "Six lies Duke Nukem 3D tells you"]}
```

- `ab_titles`: 2–3 distinct titles (ignoring case and outer spaces) for Test & compare (B7), each 1–100 characters without `<` or `>`; the first is the master language's title. Studio pairs title i with cover i, so with 2 or more master-language covers their count equals the titles' count; with fewer than 2 covers (none or one) the test covers titles only. A Short with `ab_titles` is a problem. Without it the test covers thumbnails only.

- `related_video`: a Short's Related video (A28); a long ignores it.
- A long needs `end_screen.start_s`, 5–20 s before the video's end. `end_screen.elements` is no longer read; an old `publish.json` with it still validates.
- A Short with `end_screen` is a problem. Non-empty `cards` are a problem on any Video (the author's rule: no cards).

## Upload log (`cf-youtube-upload/1`)

`<video>/upload/youtube.json`, written by the skill as it goes; screenshots in `<video>/upload/shots/NN-<page>.png`.

```json
{"schema": "cf-youtube-upload/1", "video_id": "abc123XYZ", "url": "https://studio.youtube.com/video/abc123XYZ/edit",
 "published_url": null, "phase": "B", "staged": "YouTube/how-games-really-work/Duke Nukem 3D lies to you six times",
 "fields": {"A1": {"status": "verified", "value": "Duke Nukem 3D lies to you six times", "shot": "upload/shots/03-details.png"},
            "A4": {"status": "skipped", "reason": "Short: no thumbnail picker", "shot": "upload/shots/04-details.png"},
            "A24": {"status": "drift", "sent": "Gaming", "studio": "Entertainment", "shot": "upload/shots/12-details.png"}},
 "languages": {"ru": {"texts": "verified", "srt": "verified", "dub": "verified", "shot": "upload/shots/21-languages.png"}},
 "checks": {"copyright": "No issues found", "ads": "Pending"}}
```

- A language in `auto_dub` logs `"dub": "auto"`.
- `video_id` is written as soon as Studio shows the video link, so a broken run resumes on the same video.
- `phase`: the last phase finished (`A`, `B`, `C`).
- Field `status`: `set` (sent, not yet read back), `verified` (read back as sent), `skipped` (with `reason`), `blocked` (with `reason`) or `drift` (Studio holds another value than the one sent, a change made outside this run: `sent` and `studio` both recorded, reported, left alone).
- Key migration (2026-11-26): the Test & compare moved from phase C to phase B. A log written before then holds the test setup under `C2`; read it as `B7` and rename the entry. The old `B7` (video_id) is now `B8`; `C2` is now the test's status check; `C1`, `C3` and `C4` keep their keys.
- The upload is done after phase B only when every field is `verified` or `skipped` with a reason; `set` alone is not done, and a `drift` or `blocked` field goes to the author.
