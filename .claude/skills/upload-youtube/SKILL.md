---
name: upload-youtube
description: Upload a Video's staged YouTube Upload set through YouTube Studio with Playwright, Private first, field by field from the registry, the Test & compare of titles and covers set up while Private; phase C (Public, the test's status, pinned comment) on its own command. Use when the author gives the go to upload a Video to YouTube, to resume a broken upload, or to make an uploaded Video public.
---

# Upload to YouTube Studio

The procedure, the field tables (A, B, C), the stop rules, the channel defaults and the upload log: `docs/youtube-upload.md`. Read it before step 4. `<video>` is the Video folder; `<staged>` its folder under `Готовые ролики/YouTube/<channel>/`.

## Steps

1. **Preconditions.** Every one holds, or stop and report which does not:
   - the author's go for this Video, quoted word for word in your report; phase C needs its own go;
   - `.venv/bin/python -m cf.youtube check <video>` prints `ok`;
   - `<staged>` was staged from the current `publish.json` (its texts match `cf.youtube fields`; restage with `cf.publish --platform youtube` only on the author's ask);
   - `.venv/bin/python -m cf.youtube fields <video>` exits 0 (no field left to fill in); keep its output as the value list and its keys as the field order;
   - the skill's Notes are read and acted on: `.venv/bin/python -m cf.research notes list --kind skill --key upload-youtube`.
2. **Studio.** Open `https://studio.youtube.com` with the Playwright MCP tools. Confirm the active channel's name equals `channel_name` in the channel defaults (`<CF_LOCAL_ROOT>/channels/<video.json channel>/youtube.json`); on another channel, stop. A login, 2FA or captcha: take a screenshot and return `NEEDS_INPUT`; the author types credentials herself.
3. **Dedupe.** A `video_id` in `<video>/upload/youtube.json` means resume that video at its `phase`: A0 (the file upload) is never repeated, and a field the log has as `set` or `verified` is read back, not set again; any drift goes in the report. Without one, search Studio Content for the exact title and for the mp4 file name (a draft's title); on a hit, stop and ask the author whether to resume it or upload anew. On a fresh upload, write `video_id` and `url` to the log the moment Studio shows the link.
4. **Phase A**: every A row of the `fields` output in its order, each value from that output and every file from `<staged>`. A6 with source `author`: ask the author (`NEEDS_INPUT`) before setting it. One screenshot per page section to `<video>/upload/shots/NN-<page>.png`; after each field, its status in the log. End on Private → Save.
5. **Phase B** once processing finishes: B1 read back every A field. A field read back as sent is `verified`. A field this run set that Studio did not save gets one more try, then `blocked`. Any other difference (changed in Studio between sessions) is `drift`, with the sent and the Studio value in the log, reported to the author and left as it is: she may have changed it on purpose. The end screen (A30) is imported from the channel's previous video, never built by hand; an end screen the author edited in Studio is not drift: read back only that one exists. Then B2 to B5 per language (text with `links_block`, SRT, dub after removing the auto-dub; a language in `auto_dub` keeps YouTube's auto-dub (log `dub: auto`), localized cover); B6 the Languages table screenshot; B7 one Test & compare in the mode and with the titles and covers the B7 value lists (Title and thumbnail pairs title 1 with cover a, 2 with b, 3 with c; Title only; Thumbnail only), saved on the Private video, read back from the titles it lists and its stored test thumbnails, status Ineligible (not public); localized titles and thumbnails (B2, B5) stay as they are; B8 the log's `phase: "B"` and `video.json youtube.video_id`.
6. **Phase C** only on the author's separate command: C1 Public or Schedule as she says, C2 confirm the test's status changes from Ineligible to running (from its listed titles and thumbnails, never by pressing A/B Testing), C3 pinned comment, C4 `published_url` and the link from the previous video.
7. **Report** a table with one row per field of the phases run: key, field, value, status (`set`, `verified`, `skipped` with reason, `blocked` with reason, `drift` with both values), screenshot. The upload is done after phase B only when every field is `verified` or `skipped` with a reason; `set`, `blocked` and `drift` rows go to the author.

## Guardrails

- The video stays Private through phases A and B; Public, Schedule and Unlisted come only from the author's phase-C command.
- Deleting or replacing a video in Studio is the author's own action.
- Never press A/B Testing on a video whose Test & compare is saved (a log entry B7, or Studio lists a test): it opens «Start a new experiment? This deletes your current experiment.». A saved test is checked only through its listed titles and stored test thumbnails; if that dialog opens, cancel, screenshot, stop, report.
- A dialog, page or field missing from the tables: take a screenshot, stop, report.
- A copyright claim at A32: stop and report with the screenshot.
- Values come from `fields` and `<staged>` only; a value Studio refuses is `blocked`, reported, never reworded on the fly.
