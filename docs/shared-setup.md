# Shared setup: one store, References and Library for two Macs

Two people share the research store, the References and the Library over SMB; each keeps their own Footage and Videos (ADR 0014, `GLOSSARY.md`: Shared root, Local root). The share lives on a dedicated server Mac since 2026-11-05; both people's Macs are SMB clients. This page is the server, the setup on both Macs, the move to the server Mac, the `db` commands, recovery, and the history of the 2026-10-20 move and merge onto the author's Mac. Steps marked **[author]** need sudo, System Settings or credentials and are done by the author; **[Nastya]** likewise on her Mac; the agent runs the rest, one step at a time, and stops at every checkpoint.

## Layout

```
smb://Konstantins-MacBook-Pro.local/Shared     SMB share "Shared" on the server Mac ("Konstantin’s MacBook Pro")
  content-factory/                             the real shared folder
    factory.db                                 the research store (+ factory.db-journal during writes)
    secrets.env                                API keys for both people, mode 600
    backups/                                   factory-<YYYYMMDD-HHMM>-<label>.db
    references/<watchlist|_adhoc>/<id>/        References of both people
    library/<pack>/                            the Library cache
    packs/<name>/                              Packs both people use ("davinci templates", memes, memes-inbox)
/Volumes/Shared/                               the share mounted on each Mac with that person's server login
/Users/Shared/content-factory                  the canonical path, a symlink on BOTH Macs; what the code and the store use
  both Macs:     -> /Volumes/Shared/content-factory
~/Movies/content-factory/                      each person's local root: Footage, videos/, channels/ (Briefs), _models/
/Users/madvil2/Shared/content-factory          author's Mac: the pre-server copy, kept for rollback; its store is
                                               factory.db.retired-pre-server
```

Stored paths are absolute and use `/Users/Shared/content-factory/...`. With the share not mounted the symlink dangles and every command that needs the store or a shared file stops with the mount hint; nothing is created locally. Desk still starts and serves Videos, Formats and documents.

## Settings: `.env` and `secrets.env`

| File | Holds | Who |
|---|---|---|
| `<repo>/.env` (gitignored) | `CF_PERSON` (default: the macOS user name), optional `CF_LOCAL_ROOT`, `CF_SHARED_ROOT`, `CF_FACTORY_DB` | each person, never secrets |
| `<shared root>/secrets.env` | `YOUTUBE_API_KEY`, `YOUTUBE_OAUTH_CLIENT_ID`, `YOUTUBE_OAUTH_CLIENT_SECRET`, `INSTAGRAM_ACCESS_TOKEN`, `INSTAGRAM_APP_ID`, `INSTAGRAM_APP_SECRET`, `INSTAGRAM_USER_ID` | one file for both, mode 600 |
| `<shared root>/youtube-oauth-<CF_PERSON>.env` | `YOUTUBE_OAUTH_REFRESH_TOKEN`, `YOUTUBE_OAUTH_CHANNEL_ID`, written by `yt-auth` | one per person (a token belongs to the channel owner who logged in), mode 600 |

Order: the shell wins over `.env`, which wins over `secrets.env`. `CF_ENV_FILE` and `CF_SECRETS_FILE` point at other files (the tests point both at missing ones). `ig token-refresh` rewrites the token line in the file it came from; if the atomic write fails over SMB, the author writes the new token line into `secrets.env` on the server Mac by hand. Both people share one YouTube quota and one Instagram rate bucket.

## YouTube Analytics: one-time OAuth

The API key reads public data only. Retention, watch time, impressions and CTR of the own videos (`own sync --platform youtube`) need the channel owner's consent once. **[author]**, in the Google Cloud project that holds `YOUTUBE_API_KEY`:

1. APIs & Services → Library: enable **YouTube Analytics API** and **YouTube Reporting API**.
2. Google Auth Platform (OAuth consent screen): user type External, any app name, your email. Audience: add the channel owner's Google account as a test user, then **Publish app** (In production). In Testing, Google expires the refresh token after 7 days. The app stays unverified: on the consent page choose Advanced → Go to the app.
3. Clients → Create client → application type **Desktop app**. Put its two values into `<shared root>/secrets.env` (mode 600): `YOUTUBE_OAUTH_CLIENT_ID=…` and `YOUTUBE_OAUTH_CLIENT_SECRET=…`.
4. On a Mac whose browser is logged in as the channel owner: `.venv/bin/python -m cf.research yt-auth`. The browser opens Google's page (`--no-browser` only prints the link). Pick the account, and the channel if it is a Brand account. Tick both permissions (view YouTube Analytics reports, view your YouTube account). The terminal names the channel. The refresh token goes to `<shared root>/youtube-oauth-<CF_PERSON>.env` and is never printed.
5. Check it with `yt-auth --status`, then run `own sync --platform youtube --dry-run` and then the same without `--dry-run`. The first real run creates the Reporting API job `channel_reach_basic_a1`. Impressions and CTR appear within 48 hours, the 30 days before the job included.

`invalid_grant` (the token was revoked, or the app is still in Testing) means running `yt-auth` again. "No refresh token" means removing the app at myaccount.google.com/permissions and running it again. The first command of a checkout with store V11 migrates the store (`pre-v11` backup first; over SMB that takes minutes).

## `db` commands

| Command | Does |
|---|---|
| `python -m cf.research db check [--db P]` | read-only: path and resolved path, schema version, `journal_mode` (must be `delete`), `quick_check`, size, newest backup per label, whether the shared root is mounted; exit 1 on any problem |
| `db init [--db P]` | creates the store; the only command that does |
| `db backup [--label L]` | copies the store into `backups/` (label `manual` by default) |
| `db migrate` | migrates to this checkout's schema version after a `git pull` (any CLI command does it too, with a `pre-v<N>` backup first; Desk never migrates) |
| `db renumber [--db P]` | repairs a store migrated by the pre-merge checkout (Library as V6, idea_video as V7; every command on it fails with this hint), backup `pre-renumber` first, then migrates; idempotent |
| `db merge --base A --other N --out OUT --base-person NAME --other-person NAME [--packs skip\|import] [--dry-run]` | merges two stores into a new file; inputs are only read; every Brief, Video link and video Note gets its owner written out (an empty owner only exists in a store that was never merged and means its single person); prints and saves `<OUT>.merge-report.json`; deletes `OUT` on any FAIL and on `--dry-run` |

Backups: automatic backups are off since 2026-11-29 by the author's decision. The `daily` backup at the first command of the day and the `pre-scout`, `pre-snapshot`, `pre-fetch`, `pre-own`, `pre-index`, `pre-pack-remove` backups copied the whole store over SMB, 11–12 minutes each, and blocked the CLI (two at once hung). Before risky work, take one by hand: `python -m cf.research db backup` (label `manual`, or `--label L`). Only two copies are still taken by themselves: `pre-v<N>` before a schema migration and `pre-renumber` before `db renumber`. Old `daily` and `pre-<command>` files still in `backups/` are pruned to the newest 14 and 10; `pre-v<N>`, `pre-renumber`, `manual` and any other label are kept until removed by hand.

## Server Mac

The Mac `Konstantins-MacBook-Pro.local` (Bonjour name "Konstantin’s MacBook Pro") exports the `Shared` share over SMB 3.0.2; the shared root is its `content-factory/` folder.

- **Access.** File Sharing gives `Shared` "Everyone: Read & Write"; guest login is refused, so "Everyone" means any account on the server. Each person mounts with their own server account: the author's is `madvil2`; Nastya needs her own (a sharing-only user is enough), which is not created yet. Share permissions apply to the share point, not to the files already in it: after the move, `secrets.env` is mode 600 owned by `madvil2`, `factory.db` 644, folders 755, with no ACLs (`rsync -a` does not copy them). Another account can then neither write the store and its journal nor read `secrets.env`; the inherited ACLs of S6 give both accounts access.
- **Always on.** The server must never sleep and must start again by itself after a power loss. A sleeping or rebooting server is an unmounted share on both Macs.
- **Wired Ethernet**, strongly recommended. The current link measured 3.3 MB/s in bulk and 360 KB/s on many small files; `db check` (`quick_check` of the 50 MB store) took over 2 minutes.

## Move to the server Mac (S), 2026-11-05

Done on the author's Mac, which held the real folder at `/Users/madvil2/Shared/content-factory`. `/Volumes/Shared` is the server's share mounted as `madvil2`.

S1. Pre-copy while working: `rsync -a --exclude factory.db --exclude factory.db-journal --exclude secrets.env /Users/madvil2/Shared/content-factory/ /Volumes/Shared/content-factory/`.

S2. Stop: Desk, every `cf.*` command and Resolve closed on both Macs; no `factory.db-journal` in the old folder. `python -m cf.research db backup --label pre-server`.

S3. Second pass, everything: `rsync -a /Users/madvil2/Shared/content-factory/ /Volumes/Shared/content-factory/`; `cmp /Users/madvil2/Shared/content-factory/factory.db /Volumes/Shared/content-factory/factory.db` prints nothing; `python -m cf.research db check --db /Volumes/Shared/content-factory/factory.db` passes.

S4. Repoint the canonical path: `ln -sfhn /Volumes/Shared/content-factory /Users/Shared/content-factory`.

S5. Retire the old store, so a Mac not yet switched fails with the mount hint instead of writing a split copy: `mv /Users/madvil2/Shared/content-factory/factory.db /Users/madvil2/Shared/content-factory/factory.db.retired-pre-server`. The rest of the old folder stays for rollback.

S6. Server-side ACLs (pending, once Nastya's server account exists). **[author]** in Terminal on the server Mac; take the real path of the `Shared` share's `content-factory/` folder from the server (Finder → Get Info on the shared folder) for `<server path>`, and Nastya's server account name for `<nastya-server-user>`:

```sh
for u in madvil2 <nastya-server-user>; do chmod -R +a "$u allow read,write,append,delete,delete_child,add_file,add_subdirectory,readattr,writeattr,readextattr,writeextattr,readsecurity,list,search,file_inherit,directory_inherit" "<server path>/content-factory"; done
```

`-R` covers every file already there, `secrets.env` included; `file_inherit,directory_inherit` covers the files created later. `ls -le "<server path>/content-factory/secrets.env"` lists both accounts.

S7. Nastya's switch (pending, after S6). **[Nastya]** closes Desk and every `cf.*` command; ejects the author's old `Shared` volume; Finder → Connect to Server → `smb://Konstantins-MacBook-Pro.local/Shared` with her server login (not guest), so it mounts at `/Volumes/Shared`, not `/Volumes/Shared-1`; adds it to Login Items. Then `ln -sfhn /Volumes/Shared/content-factory /Users/Shared/content-factory`; `python -m cf.research db check` passes; `wc -c < /Users/Shared/content-factory/secrets.env` prints its size (a read, not a permission error); `touch /Users/Shared/content-factory/.nastya-test && rm /Users/Shared/content-factory/.nastya-test` succeeds; `python -m cf.research notes add general "" "Nastya on the server"` succeeds and the author resolves it; the access checks of N5; and the lock test N5a, now required because both Macs reach the store over the network (the 2026-10-20 run had the author's processes local). If N5a fails, follow its outcome: one writer at a time.

S-rollback, with everyone stopped: `mv /Users/madvil2/Shared/content-factory/factory.db.retired-pre-server /Users/madvil2/Shared/content-factory/factory.db`, then `ln -sfhn /Users/madvil2/Shared/content-factory /Users/Shared/content-factory` on the author's Mac, and Nastya mounts the author's Mac again (N1 with the author's Mac name). Writes made on the server since S4 are lost unless its `factory.db` is copied over the old one first.

## History: move and merge onto the author's Mac (A), 2026-10-20

These steps moved both people onto one store hosted on the author's Mac; `/Users/madvil2/Shared/content-factory` below is that host's folder, now the retired copy (S5). The backups they created (`pre-shared`, `*-pre-merge`, `*-nastya-copy`) moved to the server with the rest.

A0. The code is on the branch the author runs and the tests are green. Add `CF_SHARED_ROOT=/Users/madvil2/Movies/content-factory` to `.env` (until A6). Repair the author's store: `python -m cf.research db renumber`, then `db check`. This alone unblocks the author's research CLI.

A1. Dry runs. `du -sh ~/Movies/content-factory/{factory.db,references,library} "/Users/madvil2/Movies/Videos/davinci templates"`; `python -m cf.library pack list`; `pgrep -fl "cf\.|uvicorn|DaVinci"` is empty here and Nastya confirms nothing of hers runs. **[Nastya]** closes her Desk and every `cf.*` command, checks that no `~/Movies/content-factory/factory.db-journal` exists, copies her LIVE `~/Movies/content-factory/factory.db` to `/Users/madvil2/Shared/content-factory/factory.db` and stops using her local store from now on. Check the copy first: `python -m cf.research db check --db /Users/madvil2/Shared/content-factory/factory.db` must show `quick_check` ok and journal `delete`; the version-mismatch line (her store is older than this checkout) is expected, `db merge` migrates its own copy. Merge dry run:

```sh
python -m cf.research db merge --base ~/Movies/content-factory/factory.db \
  --other /Users/madvil2/Shared/content-factory/factory.db \
  --out /Users/madvil2/Shared/content-factory/merge/factory.db \
  --base-person madvil2 --other-person anastasiiahlushchenko --dry-run
```

Expected on the 2026-10-15 copies: 3 watchlists, 495 channels, 8 110 videos, 16 cards, 15 335 snapshots, 100 insights, 21 picks, 37 watchlist_channel, 701 search_hit, 80 taxonomy (2 proposed kept, 3 approved from Nastya), 20 notes, 8 quota, 13 rate, 1 pack, 97 asset_author (the author's 93 untouched, and 4 of Nastya's `memes` Pack kept for its re-add in N7), 85 aliases; Packs `memes` and `memes-inbox` reported as skipped with the re-add command; every check PASS.

**Checkpoint: the author confirms the move and the merge.**

A2. Backups, in the terminal that also runs A3 and A4 (`TS` names this move's files):

```sh
TS=$(date +%Y%m%d-%H%M); echo "TS=$TS"
mkdir -p /Users/madvil2/Shared/content-factory/backups
python -m cf.research db backup --label pre-shared
cp /Users/madvil2/Shared/content-factory/factory.db "/Users/madvil2/Shared/content-factory/backups/factory-$TS-nastya-pre-merge.db"
```

A3. Re-run `pgrep -fl "cf\.|uvicorn|DaVinci"` (empty) and Nastya confirms nothing of hers runs. The merge for real (A1 without `--dry-run`); the report says PASS; `python -m cf.research db check --db /Users/madvil2/Shared/content-factory/merge/factory.db`.

A4. Re-run the `pgrep` check (empty). Move the shared parts and place the merged store (renames on one volume). Paste the whole block into the A2 terminal (it needs `TS`): it runs in a child `bash -e`, so a failure stops the block without closing the terminal; it refuses to start unless A3 left `merge/factory.db` and nothing has moved yet. After a partial run, finish the remaining lines by hand:

```sh
TS="$TS" bash -e <<'EOF'
S=/Users/madvil2/Shared/content-factory
[ -n "$TS" ] || { echo "TS is not set: run the A2 block in this terminal first"; exit 1; }
[ -f "$S/merge/factory.db" ] || { echo "no $S/merge/factory.db: run A3 first"; exit 1; }
[ ! -e "$S/references" ] && [ ! -e "$S/library" ] && [ ! -e /Users/Shared/content-factory ] || { echo "already moved, stop"; exit 1; }
mkdir -p $S/packs $S/backups
mv ~/Movies/content-factory/references $S/references
mv ~/Movies/content-factory/library    $S/library
mv ~/Movies/content-factory/backups/*  $S/backups/
mv ~/Movies/content-factory/factory.db "$S/backups/factory-$TS-author-pre-merge.db"
mv ~/Movies/content-factory/factory.db.bak-pre-v7-20261014-2355 $S/backups/factory-20261014-2355-pre-v7.db
mv $S/factory.db "$S/backups/factory-$TS-nastya-copy.db"
mv $S/merge/factory.db $S/factory.db && mv $S/merge/factory.db.merge-report.json $S/backups/ && rmdir $S/merge
mv "/Users/madvil2/Movies/Videos/davinci templates" "$S/packs/davinci templates"
ln -s /Users/madvil2/Shared/content-factory /Users/Shared/content-factory
ln -s /Users/Shared/content-factory/factory.db  ~/Movies/content-factory/factory.db
ln -s /Users/Shared/content-factory/references  ~/Movies/content-factory/references
ln -s /Users/Shared/content-factory/library     ~/Movies/content-factory/library
ln -s "/Users/Shared/content-factory/packs/davinci templates" "/Users/madvil2/Movies/Videos/davinci templates"
echo "A4 done"
EOF
```

The symlinks under `~/Movies` are for habits only; `cf.*` never uses them.

A5. Inherited ACLs on the real folder for both users (on the author's Mac; on the server Mac the File Sharing permissions grant access instead, see Server Mac):

```sh
for u in madvil2 nastaglusenko; do chmod -R +a "$u allow read,write,append,delete,delete_child,add_file,add_subdirectory,readattr,writeattr,readextattr,writeextattr,readsecurity,list,search,file_inherit,directory_inherit" /Users/madvil2/Shared/content-factory; done
```

A6. Point the code at the share: delete the `CF_SHARED_ROOT` line from `.env`. **[author]** creates `/Users/Shared/content-factory/secrets.env` (mode 600; Nastya reads and writes it through the A5 ACL, not through the mode) with `YOUTUBE_API_KEY` from his `.env`; Nastya adds the four `INSTAGRAM_*` lines (N3); the secrets leave both personal `.env` files. Pack: set `root` in `.claude/skills/index-pack/packs/davinci-templates.json` to `/Users/Shared/content-factory/packs/davinci templates`; `python -m cf.library pack add --config .claude/skills/index-pack/packs/davinci-templates.json` (same id, Author fields kept); `python -m cf.library index davinci-templates` (incremental; a full ~10-minute rebuild is acceptable).

A7. Rewrite the absolute paths the old fetches left in the Reference JSON files (`shotlog.json`, `info.json`: `/Users/madvil2/Movies/content-factory/references/...`): `python -m cf.research references relativize --dry-run` shows the files and counts, then the same without `--dry-run`. A file's own media becomes relative to its Reference folder, a path into another Reference becomes `/Users/Shared/content-factory/references/...`; `foreign paths left` must be 0. New fetches already write the Shot log's clip path relative.

A8. **[author]** File Sharing exports `Shared`; give `nastaglusenko` Read & Write; turn guest access off for `Shared` (System Settings, or `sudo sharing -e Shared -g 000`). The Mac's name for the URL: `scutil --get LocalHostName`.

A9. Verify: `db check` (path `/Users/Shared/content-factory/factory.db` resolved to `/Users/madvil2/Shared/...`, current version, `delete`, `ok`); `watchlist list` shows 3 Watchlists; `feed me-walks` shows Instagram rows; `card show Dctv4nEslv4` (Instagram) and `card show 9ND_kN7ecHQ` (YouTube); `notes list --all` shows the 20 Notes; `cf.library pack list` shows the new root; `cf.library query --category face` returns Assets; Desk: `#/agent` shows both roots and the person, `#/library` tiles and previews load, `#/contour` lists three Watchlists, `#/videos` unchanged. **[author]** Resolve opens a project that uses a template through the old path with media online.

A10. Commit the repo changes (the Pack config root) when the author asks. Nothing under the share is ever committed.

## Nastya's Mac (N)

First run 2026-10-20 against the author's Mac. One-off steps of that run: N4 and N7, and the store and `secrets.env` parts of N3. How a Mac connects to the server today: N1, N2, the install part of N3, N3a, N5, N5a, N6 and N8, after the server-side ACLs of S6. Nastya's switch: S7.

N1. **[Nastya]** Finder → Connect to Server → `smb://Konstantins-MacBook-Pro.local/Shared` with her server login (not guest); it mounts at `/Volumes/Shared` (if `/Volumes/Shared-1` appears, eject the other volume first); add it to Login Items.

N2. `ln -sfhn /Volumes/Shared/content-factory /Users/Shared/content-factory`; `ls -l /Users/Shared/content-factory` must point at `/Volumes/Shared/content-factory`.

N3. `git pull` (the checkout must have store V10), `uv pip install --python .venv/bin/python -e '.[desk,research]'`, `npm --prefix web install && npm --prefix web run build`; `.env` gets `CF_PERSON` only if she wants a name other than her macOS user; **[Nastya]** adds her four `INSTAGRAM_*` lines to `/Users/Shared/content-factory/secrets.env` and deletes them from her `.env` (the server-side ACLs of S6 give her the file; its 600 mode names only `madvil2`).

N3a. HyperFrames telemetry, once per Mac (the author's too): run `npx hyperframes telemetry disable` from `overlays/` (writes `~/.hyperframes/config.json`; covers Orca/Codex workers and shells outside Claude Code). Claude Code sessions also get `HYPERFRAMES_NO_TELEMETRY=1` from `.claude/settings.json`.

N4. Copy her References to the share once (no name clash with the author's Watchlists): `rsync -a ~/Movies/content-factory/references/ /Users/Shared/content-factory/references/`. Her `library/` cache is not copied; `index` rebuilds it after N7. Then `python -m cf.research references relativize` (as in A7) rewrites the `/Users/anastasiiahlushchenko/...` paths in her Reference JSON files.

N5. `python -m cf.research db check`; `watchlist list` (3 rows); `feed me-walks` shows her picks; `card show Dctv4nEslv4`; `notes list --all` shows her 20 Notes. Access both ways (the S6 ACLs): she runs `touch /Users/Shared/content-factory/.nastya-test` and the author deletes it; she deletes a file the author made. One write: `python -m cf.research notes add general "" "Nastya connected"`, the author resolves it with `python -m cf.research notes resolve` and the id it printed. Her local store stays in place until N5a passes.

N5a. Lock test, the go-live gate.
1. The author holds the write lock for 40 s:
   ```sh
   .venv/bin/python -c "import sqlite3,time; c=sqlite3.connect('/Users/Shared/content-factory/factory.db', timeout=10); c.execute('BEGIN IMMEDIATE'); print('holding 40 s'); time.sleep(40); c.rollback(); print('released')"
   ```
   Within those 40 s Nastya runs `python -m cf.research notes add general "" "lock test"`: it must end after about 10 s with the busy error and exit 1. After `released` she runs it again: it succeeds and the author sees the Note in `notes list`.
2. The reverse: Nastya holds the lock with the same one-liner, the author's `python -m cf.research notes add general "" "lock test back"` must wait about 10 s and fail, then succeed after `released`.
3. Freshness: the author adds a Note; her Desk shows it on refresh.

Outcome. All three pass: her local store is renamed `~/Movies/content-factory/factory.db.local-pre-shared` (kept, unused). If a write succeeds while the other Mac holds the lock, locks are not shared across the two Macs: do not retire her local store; adopt "one writer at a time" (never scout, snapshot, fetch, index or own sync on both Macs at once; Desk writes only while the other Mac is idle) and open the network-store item of ADR 0014.

N6. `python -m cf.desk` → `#/agent` shows both roots, her name and no "not mounted" line; `#/contour` shows `me-walks`; `#/library` lists the author's Pack and plays a preview; `#/videos` lists her Videos.

N7. Her Packs: move `memes` into `/Users/Shared/content-factory/packs/memes/` and copy the iCloud `Мемы` folder to `packs/memes-inbox/` (iCloud cannot be shared in place); set each config's `root` to the canonical path in `.claude/skills/index-pack/packs/`, then for each Pack:

```sh
python -m cf.library pack add --config .claude/skills/index-pack/packs/memes.json
python -m cf.library index memes
python -m cf.library pack add --config .claude/skills/index-pack/packs/memes-inbox.json
python -m cf.library index memes-inbox
```

 The 4 Author rows of `memes` kept by the merge attach again because the id stays `memes`. Until then the Library shows only `davinci-templates`.

N8. Unmount test: eject the volume; `python -m cf.research watchlist list` exits 1 with the mount hint; nothing appears under `/Volumes`, `/Users/Shared` or her local root; Desk `#/videos` still works; remount.

## Rollback and restore

Rollback of the server move: S-rollback, after S7. Rollback of the 2026-10-20 move (history), before A8 or later with everyone stopped: move the folders back, remove the five symlinks, put `backups/factory-$TS-author-pre-merge.db` (the `TS` of A2) back as `~/Movies/content-factory/factory.db` (already renumbered; `backups/factory-*-pre-renumber.db` restores the old numbering if an old checkout must read it), restore the Pack `root` and `pack add`, put `CF_SHARED_ROOT` back in `.env`. Nastya keeps her local store until N5a passes, so her side rolls back by pointing `CF_SHARED_ROOT` at her local root.

Hot journal: a `factory.db-journal` left by a crashed writer is rolled back by the next read-write opener (any `cf.research` or `cf.library` command); read-only openers (Desk reads, `db check`, the Notes hook) cannot roll it back and fail with a read-only error until one does. Never delete the journal while any process might run: it holds the pages that undo the half-written transaction.

Restore a damaged store (`db check` reports a failing `quick_check`): stop Desk and every `cf.*` on both Macs; `cp` the newest good file from `backups/` over `factory.db` (remove a stale `factory.db-journal` only now, with nothing running, since the restored file replaces what it would undo); `db check`. Writes since that backup are lost; re-run `scout` or `snapshot` to refill measurements.
