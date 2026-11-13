# cf.toon.vo: voice-over lines through Chatterbox

`python -m cf.toon.vo` voices every Line of a Cartoon episode (`episode.json`, `cf-episode/1`, `docs/toon.md`) with Chatterbox TTS, fits each take to exactly its Line's `dur_f`, and writes the result back into the episode. The model runs in its own venv through a worker, so the main `.venv` never imports torch.

## CLI

```
python -m cf.toon.vo <video dir | episode.json> [--only s01.l1,..] [--grow] [--dry-run] [--max-tempo 1.12] [--worker-timeout 600]
```

- `--only`: comma-separated Line ids (`<shot>.l<n>`); an unknown id stops the run.
- `--grow`: a take too long even at `--max-tempo` lengthens the Line's `dur_f`. The room runs to the next Line's start (any cast, record time) less that Line's early start, the episode end and, in a punchline Shot, `deadpan_hold_min` frames before the Shot ends. The next Line's early start is `max(0, ceil(samples / (1600 × max_tempo)) − dur_f)` of its take: the frames it would need before its `at_f` to fit at `--max-tempo` (0 when it fits or has no take yet), so a grown Line leaves the next one the slack to be moved earlier. When `ceil(samples / 1600)` frames fit the room, the Line gets that many at tempo 1; otherwise it takes the whole room at a tempo up to `--max-tempo`; otherwise it fails and the message names the room. A later run keeps `grown_from` (the `dur_f` before the first grow) while the Line's `dur_f` is still the one the index recorded, also with `--only`, a new take of a changed text or voice, or a failed fit; a `dur_f` changed by hand clears it.
- `--dry-run`: lists each Line as `new` or `cached`, synthesises and writes nothing.
- `--max-tempo`: the most a take is sped up to fit (default `MAX_TEMPO`, 1.12).
- `--worker-timeout`: seconds the worker may stay silent, at load or on one take (default `WORKER_TIMEOUT_S`, 600). Past it the worker and its process group are killed and the run stops with one line naming the first Line it had not made (exit 2); the takes it made are kept. A worker that made every take and then hangs on exit stops the run the same way, with a line saying so; rerun to fit the cached takes.

Exit 0 when every Line is fitted, 1 when any Line failed (the Lines that passed are still written), 2 when the run cannot start (no episode, no interpreter, an unknown `--only` id). One table row per Line: id, status, frames, tempo, loudness, file. A worker run adds `worker device=<mps|cpu> load_s=<s>` and one `worker <line> <s> s audio gen_s=<s>` row per take.

## Contract in `cf-episode/1`

- `cast.<id>.rig` may be `null`: a voice-only member such as a narrator. Lines may name it; a Shot's `actors` or a scene's `tint_ink` may not (validation problems). Compile leaves it out of `rigs`.
- `cast.<id>.voice`: `null` is the Chatterbox built-in voice with its defaults. Otherwise an object with only these keys, each optional: `engine` (`"chatterbox"`), `prompt` (a reference clip, path relative to episode.json, or `null`), `exaggeration` (0–2, default 0.5), `cfg_weight` (0–1, default 0.5), `temperature` (0.05–2, default 0.8), `seed` (int, default 0). Unknown keys are problems. A clip in `prompt` clones that voice; use only clips the author has the rights to.
- VO length rule: a Line's `vo` names a 16- or 24-bit PCM WAV at 48000 Hz with exactly `dur_f × 48000 / fps` samples (1600 per frame at 30 fps). Any other file, rate or length is a problem naming the Line, the samples and `dur_f`. The take must also be the Line's own: when `<toon>/vo/vo-index.json` lists the file, its `key` must equal the Line's current key (text and voice, below); a file not listed there but named `<line id>-<key[:8]>-<dur_f>f[-<fit_key[:6]>].wav` must carry the current key's first 8 characters. Otherwise it is a problem naming the Line (`… was made from another text or voice …: run python -m cf.toon.vo again`), so a stale take of another voice with the right length no longer passes. Other file names (a hand-made WAV) are checked for length only.

## What a run does

1. Key per Line: sha256 of the canonical JSON of `{text, voice with defaults (no prompt path), engine "chatterbox-tts 0.1.7 ResembleAI/chatterbox", prompt file sha256 or null}`. The Line id is not in the key, so two Lines with the same text and voice share one take.
2. Raw takes live in `<toon>/vo/raw/<key[:16]>.wav` (24 kHz mono, 16-bit). Missing ones go to one worker run; when every take is cached no worker starts.
3. Fit, per Line, into its slot of `S = dur_f × 1600` samples:
   - trim leading and trailing silence below `SILENCE_DBFS` (−50 dBFS), keeping `PAD_MS` (40 ms) on each side;
   - resample to 48 kHz with soxr (VHQ);
   - `n <= S`: pad trailing silence to S; `S < n <= S × max_tempo`: ffmpeg `atempo = n / S`, then pad or trim to S, where the trim may drop only trailing samples below −50 dBFS; longer: `--grow` (above), or the Line fails with the frames it needs, e.g. `s03.l1: speech 0.92 s, slot 0.73 s (tempo 1.12 reaches 0.82 s); lengthen dur_f to >= 28 or shorten the text`.
   - loudness, on the fitted slot (what a WAV measures), targeted at the stereo bus: the VO file is mono and the Resolve plan places it on both channels at 0 dB (`channel_db` 0 for VO), which reads `BUS_GAIN_DB` (3.01 dB, 10·log10 2) louder than the file. So the file's target is `mono_target_lufs(style)` = `style.audio.target_lufs` − 3.01 = −17.01 LUFS, −14 on the bus. A gain to that target, then ffmpeg `alimiter`, repeated up to `LEVEL_PASSES` (8) times so the limiter's loss is made up. The ceiling starts at `LIMITER_CEILING_DB` (−1.5 dB, 0.5 dB of room for AAC overshoot) and drops by the overshoot plus 0.1 dB whenever the file's true peak (ffmpeg's 4× oversampled measurement) is above `style.audio.true_peak_dbtp`: `alimiter` limits sample peaks, and a limited take can still have inter-sample peaks above them. A slot shorter than one 400 ms gating block is measured padded with silence to 400 ms.
   - no short-speech exception: at −17.01 the bench's nine takes need 0.8–4.8 dB of limiting (mean 2.35); "Don't." (0.54 s) takes the most, 4.8 dB, and reaches the target like the others.
   - acceptance: every fitted slot measures −17.01 ±0.5 LUFS integrated (ebur128) on the mono file, which is −14 ±0.5 on the stereo bus (`bus_lufs`), and has a true peak at or below `true_peak_dbtp` (−1.0 dBTP) on the file. Otherwise the Line fails.
4. Write `<toon>/vo/<line id>-<key[:8]>-<dur_f>f-<fit_key[:6]>.wav` (48 kHz mono 24-bit PCM) and set the Line's `vo` (and a grown `dur_f`) in episode.json. `fit_key` (`vo.fit_key(style)`) is the sha256 of `FIT_VERSION`, the mono and bus loudness targets, `BUS_GAIN_DB`, the true peak, the limiter (ceiling, passes, LRA), the silence and pad, the fit method and the sample rate, so a refit with other targets writes a new file. A fitted file is never rewritten or deleted: an older timeline version in Resolve may still play it (a refit with `--only`, a new voice or new targets leaves the earlier files in `<toon>/vo/`); episode.json and vo-index.json name the current one. The rewrite keeps every other field and the key order, `indent=2`, `ensure_ascii=False`, trailing newline, and is atomic (temp file, rename). It reformats a hand-wrapped episode.json once.
5. Write `<toon>/vo/vo-index.json` (`cf-toon-vo/1`): `{schema, episode, engine, lines: {<line id>: {key, fit_key, file, dur_f, frames, tempo, lufs, bus_lufs, true_peak_dbtp, limiter_gr_db, speech_s, grown_from, stale, status}}}` (`lufs` and `true_peak_dbtp` measured on the written mono slot, `bus_lufs` = `lufs` + 3.01; `limiter_gr_db` the limiter's peak gain reduction; `speech_s` the trimmed take's length), `status` `new|cached|failed`; `stale` is null, or, when a Line fails and had a `vo`, `<old vo> cleared: <reason>`: the run sets that Line's `vo` to null in episode.json, so no take of an earlier text or voice stays placed. Entries of Lines outside `--only` are kept.

Constants `MAX_TEMPO`, `SILENCE_DBFS`, `PAD_MS`, `LIMITER_CEILING_DB`, `LEVEL_PASSES`, `LUFS_TOLERANCE` and `BUS_GAIN_DB` live in `src/cf/toon/vo.py`. Follow-up: moving them into `style.json` would change the style hash and need a demo recompile, so it waits for a style revision.

## Worker and setup

- Interpreter: `CF_CHATTERBOX_PYTHON`, default `<repo>/.venv-chatterbox/bin/python`. A missing interpreter is a one-line error naming the variable. A worktree has no venv of its own: point the variable at the main checkout's.
- Worker: `tools/chatterbox_say.py` (runs only inside `.venv-chatterbox`). stdin `{"model": "chatterbox", "device": "auto", "jobs": [{text, out, seed, exaggeration, cfg_weight, temperature, prompt}]}`; `auto` is mps when available, else cpu; `CF_CHATTERBOX_DEVICE=cpu` forces the CPU when mps misbehaves. It loads `ChatterboxTTS.from_pretrained` once; per job it seeds torch (and mps), restores the built-in voice unless the job has a prompt, generates and writes a 24 kHz mono WAV. stdout: one `{load_s, device}` line, then `{out, sr, samples, seconds, gen_s}` per job; exit 1 on the first failure, naming the job on stderr.
- The worker runs with `HF_HUB_OFFLINE=1`: missing weights fail at load and never start a download. Weights (`ResembleAI/chatterbox`, MIT, about 3.2 GB) are fetched once, by hand:
  ```
  .venv-chatterbox/bin/hf download ResembleAI/chatterbox ve.safetensors t3_cfg.safetensors s3gen.safetensors tokenizer.json conds.pt
  ```
- Output carries Chatterbox's Perth watermark (always on). Perth 1.0.1 finds its weights through `pkg_resources`, which setuptools 81+ dropped; the worker installs a one-function stand-in when `pkg_resources` is missing.

## Tests

`tests/test_toon_vo.py` runs `vo.run(..., python=sys.executable, worker=tests/fixtures/toon/fake_chatterbox.py)`: the fake speaks the worker protocol, writes a 24 kHz sine (0.2 s silence, 0.06 s per character, 0.2 s silence) and logs each job and its `HF_HUB_OFFLINE` to `FAKE_CHATTERBOX_LOG`. Needs ffmpeg and the `soxr` Python package.

## Word times: `python -m cf.toon words`

```
python -m cf.toon words <video dir | episode.json> [--only s01.l1,..] [--language en]
```

Aligns each voiced Line's fitted WAV to its text with stable-ts `align` (`cf.metrics.speech.Transcriber.align`: the Whisper model of `CF_WHISPER_MODEL`, default `small`, on the CPU, because MPS fails in word alignment) and writes `<episode folder>/vo/words.json` (`cf-toon-words/1`), next to `vo-index.json`:

```
{schema, episode, fps, aligner, lines: {<line id>: {file, text_sha, words: [{w, at_f, end_f}]}}}
```

- `file`: the Line's `vo` exactly as episode.json writes it (relative to the episode's folder); `text_sha`: `schema.text_sha`, the sha256 of the Line's text after `schema.normalize_text`, UTF-8; `w`: the aligned word, whitespace stripped, punctuation kept; `at_f = floor(start × fps + 0.5)`, `end_f = max(at_f + 1, floor(end × fps + 0.5))`, frames from the start of the Line's file. `aligner` names stable-ts, the model and the device.
- An entry is fresh while `file` and `text_sha` still match its Line; a fresh entry is kept (`cached`), a missing or stale one is aligned again (`new`). `words.stale(path)` lists the stale Line ids. `schema.resolve_anchors` reads this file for `on` anchors (`docs/toon.md`); a stale entry there is a problem: run `words` again.
- A Line whose aligned word count differs from the word count of its text, or whose word times go backwards, fails by id (`s03.l1: failed: aligned 2 words, the text has 3`) and its entry is removed. A Line with no `vo` is `no vo` and has no entry. Entries of Lines outside `--only` are kept; entries of Lines no longer in the episode are dropped.
- Exit 0 when every aligned Line passes, 1 on a failed Line (the others are still written), 2 when the run cannot start (no episode, an unknown `--only` id). The run is independent of `vo-index.json`.
- Tests: `tests/test_toon_words.py` injects a fake aligner (`words.run(..., aligner=...)`).
