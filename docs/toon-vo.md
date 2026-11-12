# cf.toon.vo: voice-over lines through Chatterbox

`python -m cf.toon.vo` voices every Line of a Cartoon episode (`episode.json`, `cf-episode/1`, `docs/toon.md`) with Chatterbox TTS, fits each take to exactly its Line's `dur_f`, and writes the result back into the episode. The model runs in its own venv through a worker, so the main `.venv` never imports torch.

## CLI

```
python -m cf.toon.vo <video dir | episode.json> [--only s01.l1,..] [--grow] [--dry-run] [--max-tempo 1.12]
```

- `--only`: comma-separated Line ids (`<shot>.l<n>`); an unknown id stops the run.
- `--grow`: a take too long even at `--max-tempo` lengthens the Line's `dur_f` to `ceil(samples / 1600)` frames, when that still ends before the next Line starts (any cast, record time), inside the episode and, in a punchline Shot, `deadpan_hold_min` frames before the Shot ends; the take is then fitted at tempo 1.
- `--dry-run`: lists each Line as `new` or `cached`, synthesises and writes nothing.
- `--max-tempo`: the most a take is sped up to fit (default `MAX_TEMPO`, 1.12).

Exit 0 when every Line is fitted, 1 when any Line failed (the Lines that passed are still written), 2 when the run cannot start (no episode, no interpreter, an unknown `--only` id). One table row per Line: id, status, frames, tempo, loudness, file. A worker run adds `worker device=<mps|cpu> load_s=<s>` and one `worker <line> <s> s audio gen_s=<s>` row per take.

## Contract in `cf-episode/1`

- `cast.<id>.rig` may be `null`: a voice-only member such as a narrator. Lines may name it; a Shot's `actors` or a scene's `tint_ink` may not (validation problems). Compile leaves it out of `rigs`.
- `cast.<id>.voice`: `null` is the Chatterbox built-in voice with its defaults. Otherwise an object with only these keys, each optional: `engine` (`"chatterbox"`), `prompt` (a reference clip, path relative to episode.json, or `null`), `exaggeration` (0–2, default 0.5), `cfg_weight` (0–1, default 0.5), `temperature` (0.05–2, default 0.8), `seed` (int, default 0). Unknown keys are problems. A clip in `prompt` clones that voice; use only clips the author has the rights to.
- VO length rule: a Line's `vo` names a 16- or 24-bit PCM WAV at 48000 Hz with exactly `dur_f × 48000 / fps` samples (1600 per frame at 30 fps). Any other file, rate or length is a problem naming the Line, the samples and `dur_f`.

## What a run does

1. Key per Line: sha256 of the canonical JSON of `{text, voice with defaults (no prompt path), engine "chatterbox-tts 0.1.7 ResembleAI/chatterbox", prompt file sha256 or null}`. The Line id is not in the key, so two Lines with the same text and voice share one take.
2. Raw takes live in `<toon>/vo/raw/<key[:16]>.wav` (24 kHz mono, 16-bit). Missing ones go to one worker run; when every take is cached no worker starts.
3. Fit, per Line, into its slot of `S = dur_f × 1600` samples:
   - trim leading and trailing silence below `SILENCE_DBFS` (−50 dBFS), keeping `PAD_MS` (40 ms) on each side;
   - resample to 48 kHz with soxr (VHQ);
   - `n <= S`: pad trailing silence to S; `S < n <= S × max_tempo`: ffmpeg `atempo = n / S`, then pad or trim to S, where the trim may drop only trailing samples below −50 dBFS; longer: `--grow` (above), or the Line fails with the frames it needs, e.g. `s03.l1: speech 0.92 s, slot 0.73 s (tempo 1.12 reaches 0.82 s); lengthen dur_f to >= 28 or shorten the text`.
   - loudness, on the fitted slot (what a WAV measures): a gain to `style.audio.target_lufs`, then ffmpeg `alimiter` with its ceiling at `LIMITER_CEILING_DB` (−1.5 dB, which leaves 0.5 dB for AAC overshoot under `style.audio.true_peak_dbtp`), twice so the limiter's loss is made up. Chatterbox takes peak near 0 dBTP at −17 to −18 LUFS, so a linear gain alone stops 2–4 LU short. Speech under 0.4 s gets only a true-peak gain (4× oversampled) to the same ceiling. The fitted slot must then measure `target_lufs` ±0.5 (`LUFS_TOLERANCE`, not checked on the peak path) and a true peak at or below `true_peak_dbtp` (ffmpeg loudnorm measurement), or the Line fails.
4. Write `<toon>/vo/<line id>-<key[:8]>-<dur_f>f.wav` (48 kHz mono 24-bit PCM) and set the Line's `vo` (and a grown `dur_f`) in episode.json. The rewrite keeps every other field and the key order, `indent=2`, `ensure_ascii=False`, trailing newline, and is atomic (temp file, rename). It reformats a hand-wrapped episode.json once.
5. Write `<toon>/vo/vo-index.json` (`cf-toon-vo/1`): `{schema, episode, engine, lines: {<line id>: {key, file, frames, tempo, lufs, true_peak_dbtp, limiter_gr_db, grown_from, status}}}` (`lufs` and `true_peak_dbtp` measured on the written slot; `limiter_gr_db` the limiter's peak gain reduction), `status` `new|cached|failed`. Entries of Lines outside `--only` are kept.

Constants `MAX_TEMPO`, `SILENCE_DBFS`, `PAD_MS`, `PEAK_ONLY_S`, `LIMITER_CEILING_DB` and `LUFS_TOLERANCE` live in `src/cf/toon/vo.py`. Follow-up: moving them into `style.json` would change the style hash and need a demo recompile, so it waits for a style revision.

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
