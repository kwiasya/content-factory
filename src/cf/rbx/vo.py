"""The narrator takes of a narrated episode and their word times (``python -m cf.rbx vo``, ``docs/rbx-episode.md``,
VO): test takes from local Fish S2 Pro cloned from the narrator voice, word times by forced alignment
(``cf-toon-words/1``), and the final ElevenLabs batch. One take per line, used as is: nothing is time-stretched."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
import time
import urllib.request
import wave
from collections.abc import Callable
from pathlib import Path

from cf.rbx.narration import WORDS_SCHEMA, spoken, words_file
from cf.research import env, store
from cf.toon import schema
from cf.toon import words as toon_words

FISH_PYTHON = "/Users/madvil2/Projects/content-factory/.venv-fish-s2/bin/python"
FISH_TOOLS = "/Users/madvil2/Movies/content-factory/videos/duke-build-long/dub/tools"
FISH_PARAMS = {"temperature": 0.7, "top_p": 0.7, "top_k": 30, "max_tokens": 1024}
FISH_SEED = 1
LOCK_TIMEOUT = 75
LANGUAGE = "en"
ELEVEN_URL = "https://api.elevenlabs.io/v1/text-to-speech/{voice}?output_format={fmt}"
ELEVEN = {"model_id": "eleven_v4", "language_code": LANGUAGE, "output_format": "pcm_48000",
          "voice_settings": {"stability": 0.4, "similarity_boost": 0.8}, "apply_text_normalization": "on"}
ELEVEN_RATE = 48000
BATCH_SCHEMA = "cf-rbx-eleven-batch/1"


def voices_dir() -> Path:
    return store.local_root() / "voices"


def _lines(video: Path, doc: dict) -> list[tuple[str, str]]:
    """``(id, spoken text)`` of every script line the narration reads, in reading order."""
    script = json.loads((Path(video) / doc["narration"]["script"]).read_text(encoding="utf-8"))
    by_id = {ln["id"]: ln for ln in script.get("lines", [])}
    return [(item["line"], spoken(by_id[item["line"]])) for item in doc["narration"]["items"] if "line" in item]


def _voice(doc: dict) -> tuple[Path, dict]:
    d = voices_dir() / doc["narration"]["voice"]
    return d, json.loads((d / "ref.json").read_text(encoding="utf-8"))


def _ledger(takes: Path) -> dict:
    try:
        return json.loads((takes / "takes.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save_ledger(takes: Path, ledger: dict) -> None:
    (takes / "takes.json").write_text(json.dumps(ledger, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def _todo(takes: Path, lines: list[tuple[str, str]]) -> list[tuple[str, str]]:
    ledger = _ledger(takes)
    return [(lid, text) for lid, text in lines
            if not (takes / f"{lid}.wav").is_file() or ledger.get(lid, {}).get("text_sha") != schema.text_sha(text)]


def fish(video: Path, doc: dict, *, run: Callable | None = None, out: Callable[[str], None] = print) -> int:
    """Write ``audio/vo-fish/<id>.wav`` for every narration line without a take of its current text, through the
    Fish worker (``CF_FISH_PYTHON``, ``CF_FISH_WORKER``) under the heavy lock (``CF_FISH_LOCK``), cloned from the
    narrator's ``ref.wav`` and its ``ref_text`` (else ``transcript_whisper_small``), seed ``FISH_SEED``; the
    worker writes mono 16-bit 44.1 kHz. ``takes.json`` records each take's text. 0 when every take is there, 1 when
    the worker fails, 2 when the voice has no reference."""
    video = Path(video)
    takes = video / "audio" / "vo-fish"
    try:
        vdir, ref = _voice(doc)
    except (OSError, ValueError) as e:
        out(f"voice {doc['narration']['voice']}: no reference ({e})")
        return 2
    ref_text = ref.get("ref_text") or ref.get("transcript_whisper_small")
    if not ref_text or not (vdir / "ref.wav").is_file():
        out(f"voice {vdir}: needs ref.wav and ref_text (or transcript_whisper_small) in ref.json")
        return 2
    todo = _todo(takes, _lines(video, doc))
    if not todo:
        out(f"{takes}: every take is there")
        return 0
    takes.mkdir(parents=True, exist_ok=True)
    jobs = [{"text": text, "out": str(takes / f"{lid}.wav"), "ref_audio": str(vdir / "ref.wav"),
             "ref_text": ref_text, "seed": FISH_SEED, "language": LANGUAGE, **FISH_PARAMS} for lid, text in todo]
    cmd = [os.environ.get("CF_FISH_LOCK", f"{FISH_TOOLS}/withlock.sh"), f"rbx vo fish {video.name}",
           os.environ.get("CF_FISH_PYTHON", FISH_PYTHON), "-I",
           os.environ.get("CF_FISH_WORKER", f"{FISH_TOOLS}/fish_worker.py")]
    done = (run or subprocess.run)(cmd, input=json.dumps({"jobs": jobs}, ensure_ascii=False), capture_output=True,
                                   text=True, env={**os.environ, "HF_HUB_OFFLINE": "1",
                                                   "HF_HUB_DISABLE_TELEMETRY": "1"})
    by_out = {j["out"]: (lid, text) for j, (lid, text) in zip(jobs, todo)}
    ledger = _ledger(takes)
    for row in done.stdout.splitlines():
        r = json.loads(row) if row.strip().startswith("{") else {}
        if r.get("out") in by_out:
            lid, text = by_out[r["out"]]
            ledger[lid] = {"text_sha": schema.text_sha(text), "engine": "fish-s2-pro", "seed": FISH_SEED,
                           "seconds": r.get("seconds")}
            out(f"{lid}: {r.get('seconds')} s (generated in {r.get('gen_s')} s)")
    if done.returncode:
        if ledger != _ledger(takes):
            _save_ledger(takes, ledger)
        reason = "the heavy lock wait timed out" if done.returncode == LOCK_TIMEOUT else done.stderr.strip()[-400:]
        out(f"fish worker exit {done.returncode}: {reason}")
        return 1
    _save_ledger(takes, ledger)
    return 0


def words(video: Path, doc: dict, *, takes: Path | None = None, out_path: Path | None = None,
          factory: Callable = toon_words.StableAligner, out: Callable[[str], None] = print) -> int:
    """Align each narration line's take (``<takes>/<id>.wav``, default ``audio/vo-fish``) to its
    spoken text and write the word times to ``out_path`` (default ``narration.words``) as ``cf-toon-words/1``:
    timing only, no ASR check. An entry is kept while its take is there with the same file, text and content
    (``take_sha``, the SHA-256 of the WAV). 0 when every line is aligned, 1
    otherwise."""
    video = Path(video)
    target = Path(out_path) if out_path else words_file(doc, video)
    takes = Path(takes) if takes else video / "audio" / "vo-fish"
    try:
        old = json.loads(target.read_text(encoding="utf-8")).get("lines") or {}
    except (OSError, ValueError, AttributeError):
        old = {}
    entries, aligner, failed = {}, None, 0
    for lid, text in _lines(video, doc):
        wav = takes / f"{lid}.wav"
        rel = os.path.relpath(wav, video)
        sha = schema.text_sha(text)
        prev = old.get(lid)
        if not wav.is_file():
            out(f"{lid}: no take {wav}")
            failed += 1
            continue
        take = hashlib.sha256(wav.read_bytes()).hexdigest()
        if (isinstance(prev, dict) and prev.get("file") == rel and prev.get("text_sha") == sha
                and prev.get("take_sha") == take):
            entries[lid] = prev
            continue
        aligner = aligner or factory()
        aligned = aligner.align(wav, schema.normalize_text(text))
        problem = toon_words.check(lid, text, aligned)
        if problem:
            out(problem)
            failed += 1
            continue
        entries[lid] = {"file": rel, "text_sha": sha, "take_sha": take,
                        "words": toon_words.to_frames(aligned, doc["fps"])}
        out(f"{lid}: {len(aligned)} words")
    name = aligner.name if aligner else (json.loads(target.read_text(encoding="utf-8")).get("aligner")
                                         if target.is_file() else None)
    target.parent.mkdir(parents=True, exist_ok=True)
    doc_out = {"schema": WORDS_SCHEMA, "episode": video.name, "fps": doc["fps"], "aligner": name, "lines": entries}
    tmp = target.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(doc_out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(target)
    out(f"{len(entries)} lines in {target}, {failed} failed")
    return 1 if failed else 0


def batch(video: Path, doc: dict) -> dict:
    """The ElevenLabs batch of every narration line: the narrator's ``elevenlabs_voice_id``, ``ELEVEN``, and per
    line its spoken text, ``text_sha``, the take it becomes and its neighbours' text for continuity."""
    _, ref = _voice(doc)
    lines = _lines(video, doc)
    out = []
    for k, (lid, text) in enumerate(lines):
        row = {"id": lid, "text": text, "text_sha": schema.text_sha(text), "out": f"audio/vo-eleven/{lid}.wav"}
        if k:
            row["previous_text"] = lines[k - 1][1]
        if k + 1 < len(lines):
            row["next_text"] = lines[k + 1][1]
        out.append(row)
    return {"schema": BATCH_SCHEMA, "voice": doc["narration"]["voice"], "voice_id": ref["elevenlabs_voice_id"],
            **ELEVEN, "lines": out}


def _post(url: str, headers: dict, body: bytes) -> bytes:
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=300) as r:
        return r.read()


def eleven(video: Path, doc: dict, *, go: bool = False, post: Callable = _post, key: str | None = None,
           out: Callable[[str], None] = print) -> int:
    """Write ``audio/vo-eleven/batch.json`` (``batch``); with ``go``, send it, one request per line without a take
    of its current text, and write each take as a mono 16-bit 48 kHz WAV. 0 on success, 2 without the API key."""
    video = Path(video)
    takes = video / "audio" / "vo-eleven"
    b = batch(video, doc)
    takes.mkdir(parents=True, exist_ok=True)
    (takes / "batch.json").write_text(json.dumps(b, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    chars = sum(len(ln["text"]) for ln in b["lines"])
    out(f"{takes / 'batch.json'}: {len(b['lines'])} lines, {chars} characters, voice {b['voice_id']}, "
        f"{b['model_id']}")
    if not go:
        return 0
    key = key or env.value("ELEVENLABS_API_KEY")
    if not key:
        out("ELEVENLABS_API_KEY is not set (personal .env or the shared secrets.env)")
        return 2
    todo = {lid for lid, _ in _todo(takes, [(ln["id"], ln["text"]) for ln in b["lines"]])}
    ledger = _ledger(takes)
    fields = ("model_id", "language_code", "voice_settings", "apply_text_normalization")
    for ln in b["lines"]:
        if ln["id"] not in todo:
            continue
        body = {"text": ln["text"], **{f: b[f] for f in fields},
                **{f: ln[f] for f in ("previous_text", "next_text") if f in ln}}
        t0 = time.monotonic()
        pcm = post(ELEVEN_URL.format(voice=b["voice_id"], fmt=b["output_format"]),
                   {"xi-api-key": key, "Content-Type": "application/json"}, json.dumps(body).encode("utf-8"))
        with tempfile.NamedTemporaryFile(dir=takes, suffix=".wav", delete=False) as f:
            part = Path(f.name)
        with wave.open(str(part), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(ELEVEN_RATE)
            w.writeframes(pcm)
        part.replace(video / ln["out"])
        ledger[ln["id"]] = {"text_sha": ln["text_sha"], "engine": b["model_id"],
                            "seconds": round(len(pcm) / 2 / ELEVEN_RATE, 3)}
        _save_ledger(takes, ledger)
        out(f"{ln['id']}: {ledger[ln['id']]['seconds']} s ({time.monotonic() - t0:.1f} s)")
    return 0
