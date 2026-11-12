"""Voice-over lines of a Cartoon episode through Chatterbox, fitted to their slots (``docs/toon-vo.md``).

``python -m cf.toon.vo <video dir | episode.json> [--only s01.l1,..] [--grow] [--dry-run] [--max-tempo 1.12]``
synthesises each missing line once (cached by text, voice and engine), fits it to exactly ``dur_f`` frames
at 48 kHz, writes ``vo`` back into episode.json and the index ``vo/vo-index.json`` (``cf-toon-vo/1``).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import wave
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from cf.render_check import FFMPEG, parse_loudnorm
from cf.toon import schema, tokens

SCHEMA = "cf-toon-vo/1"
ENGINE = "chatterbox-tts 0.1.7 ResembleAI/chatterbox"
MAX_TEMPO = 1.12
SILENCE_DBFS = -50
PAD_MS = 40
SHORT_SPEECH_S = 1.0
LRA = 11
LIMITER_CEILING_DB = -1.5
LEVEL_PASSES = 8
LUFS_TOLERANCE = 0.5
SHORT_MAX_GR_DB = 7.0
SHORT_LUFS_BELOW = 2.5
RATE = schema.VO_RATE
VOICE_DEFAULTS = {"engine": "chatterbox", "prompt": None, "exaggeration": 0.5, "cfg_weight": 0.5,
                  "temperature": 0.8, "seed": 0}
PYTHON_ENV = "CF_CHATTERBOX_PYTHON"
DEVICE_ENV = "CF_CHATTERBOX_DEVICE"
DEFAULT_PYTHON = tokens.REPO_ROOT / ".venv-chatterbox" / "bin" / "python"
DEFAULT_WORKER = tokens.REPO_ROOT / "tools" / "chatterbox_say.py"
SILENCE = 10 ** (SILENCE_DBFS / 20)


class VoError(Exception):
    """A run that cannot start, or one line that cannot be made; the message is one line."""


class FitError(VoError):
    """The speech does not fit the line's slot."""


@dataclass
class Line:
    id: str
    data: dict
    record_f: int
    voice: dict
    key: str
    raw: Path
    end_f: int | None


def resolve_voice(voice: dict | None) -> dict:
    return {**VOICE_DEFAULTS, **(voice or {})}


def line_key(text: str, voice: dict | None, base: Path) -> str:
    v = resolve_voice(voice)
    prompt = v.pop("prompt")
    doc = {"text": text, "voice": v, "engine": ENGINE,
           "prompt": hashlib.sha256((base / prompt).read_bytes()).hexdigest() if prompt else None}
    blob = json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def read_raw(path: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path), "rb") as w:
        rate, channels, width = w.getframerate(), w.getnchannels(), w.getsampwidth()
        data = w.readframes(w.getnframes())
    if width != 2:
        raise VoError(f"{path.name}: {8 * width}-bit, the worker writes 16-bit PCM")
    x = np.frombuffer(data, "<i2").astype(np.float32) / 32768
    return x.reshape(-1, channels).mean(axis=1), rate


def write_wav24(path: Path, x: np.ndarray) -> None:
    ints = np.round(np.clip(x, -1.0, 1.0 - 2.0 ** -23) * 2 ** 23).astype("<i4")
    tmp = path.with_name(f".{path.name}.tmp")
    with wave.open(str(tmp), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(3)
        w.setframerate(RATE)
        w.writeframes(ints.view(np.uint8).reshape(-1, 4)[:, :3].tobytes())
    os.replace(tmp, path)


def _ffmpeg(x: np.ndarray, rate: int, af: str) -> tuple[np.ndarray, str]:
    cmd = [FFMPEG, "-hide_banner", "-nostdin", "-v", "info", "-f", "f32le", "-ar", str(rate), "-ac", "1",
           "-i", "pipe:0", "-af", af, "-f", "f32le", "-ac", "1", "pipe:1"]
    res = subprocess.run(cmd, check=False, input=x.astype("<f4").tobytes(), capture_output=True)
    err = res.stderr.decode("utf-8", "replace")
    if res.returncode:
        last = err.strip().splitlines()[-1] if err.strip() else f"exit {res.returncode}"
        raise VoError(f"ffmpeg {af.split('=')[0]} failed: {last}")
    return np.frombuffer(res.stdout, "<f4").astype(np.float64), err


def trim(x: np.ndarray, rate: int) -> np.ndarray:
    loud = np.flatnonzero(np.abs(x) >= SILENCE)
    if not loud.size:
        raise VoError(f"silent take (nothing above {SILENCE_DBFS} dBFS)")
    pad = round(PAD_MS * rate / 1000)
    return x[max(0, loud[0] - pad):min(len(x), loud[-1] + 1 + pad)]


def _finite(m: dict, *keys: str) -> bool:
    return all(isinstance(m.get(k), (int, float)) and math.isfinite(m[k]) for k in keys)


def resample(x: np.ndarray, rate: int, to: int) -> np.ndarray:
    import soxr

    return np.asarray(soxr.resample(x.astype(np.float64), rate, to, quality="VHQ"))


def true_peak(y: np.ndarray) -> float:
    return float(np.abs(resample(y, RATE, 4 * RATE)).max())


def measure(y: np.ndarray, style: dict) -> tuple[float | None, float | None]:
    """Integrated loudness (LUFS) and true peak (dBTP) as ffmpeg loudnorm measures them."""
    audio = style["audio"]
    _, err = _ffmpeg(y, RATE, f"loudnorm=I={audio['target_lufs']}:TP={audio['true_peak_dbtp']}:LRA={LRA}"
                              ":print_format=json")
    m = parse_loudnorm(err)
    return (m["input_i"] if _finite(m, "input_i") else None), (m["input_tp"] if _finite(m, "input_tp") else None)


def _limit(y: np.ndarray, ceiling_db: float) -> np.ndarray:
    limiter = f"alimiter=limit={10 ** (ceiling_db / 20):.6f}:attack=1:release=50:level=disabled:latency=1"
    return _ffmpeg(y, RATE, limiter)[0]


def normalise(y: np.ndarray, style: dict, *, short: bool) -> tuple[np.ndarray, float]:
    """Gain the fitted slot to the style loudness and limit it; returns the audio and the limiter's gain reduction.

    The limiter starts at LIMITER_CEILING_DB and is lowered until the true peak (ffmpeg's 4x oversampled
    measurement) is at or below ``style.audio.true_peak_dbtp``. ``short`` speech (under SHORT_SPEECH_S) gives up
    loudness rather than take more than SHORT_MAX_GR_DB of gain reduction. At most LEVEL_PASSES passes.
    """
    target, tp = style["audio"]["target_lufs"], style["audio"]["true_peak_dbtp"]
    lufs, _ = measure(y, style)
    peak = true_peak(y)
    if peak == 0:
        raise VoError("silent take")
    gain_db = target - lufs if lufs is not None else LIMITER_CEILING_DB - 20 * math.log10(peak)
    ceiling = LIMITER_CEILING_DB
    limited, reduction = y, 0.0
    for _ in range(LEVEL_PASSES):
        gained = y * 10 ** (gain_db / 20)
        limited = _limit(gained, ceiling)
        reduction = max(0.0, 20 * math.log10(np.abs(gained).max() / np.abs(limited).max()))
        if short and reduction > SHORT_MAX_GR_DB + 0.1:
            gain_db -= reduction - SHORT_MAX_GR_DB
            continue
        lufs, peak_db = measure(limited, style)
        if peak_db is None or peak_db > tp:
            ceiling -= (peak_db - tp if peak_db is not None else 0) + 0.1
            continue
        if lufs is None or abs(lufs - target) <= 0.1:
            break
        if short and lufs < target and reduction >= SHORT_MAX_GR_DB - 0.1:
            break
        gain_db += target - lufs
    return limited, round(reduction, 2)


def check_level(lid: str, audio: np.ndarray, style: dict, *, short: bool) -> tuple[float | None, float]:
    target, tp = style["audio"]["target_lufs"], style["audio"]["true_peak_dbtp"]
    lufs, peak = measure(audio, style)
    if peak is None or peak > tp:
        raise VoError(f"{lid}: true peak {peak} dBTP above {tp}")
    low = target - (SHORT_LUFS_BELOW if short else LUFS_TOLERANCE)
    if lufs is None and not short or lufs is not None and not low <= lufs <= target + LUFS_TOLERANCE:
        raise VoError(f"{lid}: {lufs} LUFS, want {low:g} to {target + LUFS_TOLERANCE:g}")
    return lufs, peak


def _overflow(lid: str, n: int, slot: int, spf: int, max_tempo: float) -> str:
    return (f"{lid}: speech {n / RATE:.2f} s, slot {slot / RATE:.2f} s (tempo {max_tempo:g} reaches "
            f"{slot * max_tempo / RATE:.2f} s); lengthen dur_f to >= {math.ceil(n / spf)} or shorten the text")


def fit(lid: str, y: np.ndarray, slot: int, max_tempo: float, spf: int) -> tuple[np.ndarray, float]:
    n = len(y)
    if n <= slot:
        return np.pad(y, (0, slot - n)), 1.0
    if n > slot * max_tempo:
        raise FitError(_overflow(lid, n, slot, spf, max_tempo))
    tempo = n / slot
    z, _ = _ffmpeg(y, RATE, f"atempo={tempo:.6f}")
    if len(z) > slot:
        if np.any(np.abs(z[slot:]) >= SILENCE):
            raise FitError(f"{lid}: tempo {tempo:.3f} leaves {len(z) - slot} audible samples past the slot")
        z = z[:slot]
    return np.pad(z, (0, slot - len(z))), round(tempo, 4)


def collect(ep: dict, toon: Path, style: dict) -> list[Line]:
    starts = schema.record_frames(ep)
    hold = tokens.timing(style, "deadpan_hold_min")
    cast = ep.get("cast") or {}
    out: list[Line] = []
    for _, shot in schema.iter_shots(ep):
        end_f = starts[shot["id"]] + shot["dur_f"] - hold if shot.get("beat") == "punchline" else None
        for n, data in enumerate(shot.get("lines") or [], 1):
            lid = f"{shot['id']}.l{n}"
            entry = cast.get(data.get("cast"))
            if not isinstance(entry, dict):
                raise VoError(f"{lid}: unknown cast {data.get('cast')!r}")
            voice = resolve_voice(entry.get("voice"))
            key = line_key(data["text"], entry.get("voice"), toon)
            out.append(Line(lid, data, starts[shot["id"]] + data["at_f"], voice, key,
                            toon / "vo" / "raw" / f"{key[:16]}.wav", end_f))
    return out


def _interpreter(python: str | Path | None) -> Path:
    path = Path(python or os.environ.get(PYTHON_ENV) or DEFAULT_PYTHON)
    if not path.is_file():
        raise VoError(f"{PYTHON_ENV}: no interpreter at {path} (point {PYTHON_ENV} at the .venv-chatterbox python)")
    return path


def synthesise(todo: list[Line], toon: Path, python: Path, worker: Path,
               out: Callable[[str], None]) -> tuple[set[str], str | None]:
    """One worker run for every missing raw; returns the keys it made and the worker's error, if any."""
    raw_dir = toon / "vo" / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=".tmp-", dir=raw_dir))
    by_out: dict[str, Line] = {}
    jobs = []
    for ln in todo:
        target = str(tmp / ln.raw.name)
        by_out[target] = ln
        prompt = ln.voice["prompt"]
        jobs.append({"text": ln.data["text"], "out": target, "seed": ln.voice["seed"],
                     "exaggeration": ln.voice["exaggeration"], "cfg_weight": ln.voice["cfg_weight"],
                     "temperature": ln.voice["temperature"],
                     "prompt": os.path.normpath(toon / prompt) if prompt else None})
    request = {"model": "chatterbox", "device": os.environ.get(DEVICE_ENV, "auto"), "jobs": jobs}
    made: set[str] = set()
    try:
        with tempfile.TemporaryFile(mode="w+", encoding="utf-8") as errf:
            proc = subprocess.Popen([str(python), str(worker)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                    stderr=errf, text=True, env=dict(os.environ, HF_HUB_OFFLINE="1"))
            assert proc.stdin and proc.stdout
            proc.stdin.write(json.dumps(request))
            proc.stdin.close()
            for raw_line in proc.stdout:
                try:
                    msg = json.loads(raw_line)
                except json.JSONDecodeError:
                    continue
                if "load_s" in msg:
                    out(f"worker device={msg.get('device')} load_s={msg['load_s']:.1f}")
                elif msg.get("out") in by_out and Path(msg["out"]).is_file():
                    ln = by_out[msg["out"]]
                    os.replace(msg["out"], ln.raw)
                    made.add(ln.key)
                    gen = f" gen_s={msg['gen_s']:.1f}" if "gen_s" in msg else ""
                    out(f"worker {ln.id} {msg.get('seconds', 0):.2f} s audio{gen}")
            code = proc.wait()
            errf.seek(0)
            tail = [x for x in errf.read().strip().splitlines() if x.strip()]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if code:
        return made, f"worker exit {code}: {tail[-1] if tail else 'no message'}"
    return made, None


def _write_json(path: Path, doc: Any, **kw) -> None:
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(json.dumps(doc, indent=2, ensure_ascii=False, **kw) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def run(path: Path | str, *, only: list[str] | None = None, grow: bool = False, dry_run: bool = False,
        max_tempo: float = MAX_TEMPO, python: str | Path | None = None, worker: str | Path | None = None,
        style: dict | None = None, out: Callable[[str], None] = print) -> int:
    ep_path = schema.episode_path(path)
    toon = ep_path.parent
    ep = schema.read_json(ep_path)
    style = style if style is not None else tokens.load_style()
    fps = ep["fps"]
    if RATE % fps:
        raise VoError(f"fps {fps} does not divide {RATE}: no whole samples per frame")
    spf = RATE // fps
    lines = collect(ep, toon, style)
    starts = [ln.record_f for ln in lines]
    shot_f = schema.record_frames(ep)
    duration = max(shot_f[shot["id"]] + shot["dur_f"] for _, shot in schema.iter_shots(ep))
    if only:
        unknown = sorted(set(only) - {ln.id for ln in lines})
        if unknown:
            raise VoError(f"--only: unknown lines {', '.join(unknown)}")
        lines = [ln for ln in lines if ln.id in only]

    todo = list({ln.key: ln for ln in lines if not ln.raw.is_file()}.values())
    if dry_run:
        for ln in lines:
            out(f"{ln.id:10} {'new' if not ln.raw.is_file() else 'cached':7} {ln.key[:8]} {ln.data['text']}")
        out(f"{len(todo)} to synthesise, {len(lines)} lines")
        return 0

    made: set[str] = set()
    worker_error = None
    if todo:
        made, worker_error = synthesise(todo, toon, _interpreter(python), Path(worker or DEFAULT_WORKER), out)

    vo_dir = toon / "vo"
    vo_dir.mkdir(parents=True, exist_ok=True)
    index_path = vo_dir / "vo-index.json"
    try:
        entries = schema.read_json(index_path).get("lines", {})
    except schema.EpisodeError:
        entries = {}
    failed = 0
    changed = False
    for ln in lines:
        entry = {"key": ln.key, "file": None, "frames": None, "tempo": None, "lufs": None, "true_peak_dbtp": None,
                 "limiter_gr_db": None, "speech_s": None, "grown_from": None, "status": "failed"}
        try:
            if not ln.raw.is_file():
                raise VoError(f"{ln.id}: no take ({worker_error or 'the worker made none'})")
            x, rate = read_raw(ln.raw)
            y = resample(trim(x, rate), rate, RATE)
            short = len(y) / RATE < SHORT_SPEECH_S
            dur_f = ln.data["dur_f"]
            try:
                audio, tempo = fit(ln.id, y, dur_f * spf, max_tempo, spf)
            except FitError as e:
                if not grow:
                    raise
                later = [s for s in starts if s > ln.record_f]
                room = min([duration, *later] + ([ln.end_f] if ln.end_f is not None else [])) - ln.record_f
                if room <= dur_f or len(y) > room * spf * max_tempo:
                    raise FitError(f"{e}; --grow has room for {room} frames") from None
                entry["grown_from"] = dur_f
                dur_f = min(math.ceil(len(y) / spf), room)
                audio, tempo = fit(ln.id, y, dur_f * spf, max_tempo, spf)
            audio, reduction = normalise(audio, style, short=short)
            lufs, peak = check_level(ln.id, audio, style, short=short)
            name = f"{ln.id}-{ln.key[:8]}-{dur_f}f.wav"
            write_wav24(vo_dir / name, audio)
            ref = f"vo/{name}"
            if ln.data.get("vo") != ref or ln.data["dur_f"] != dur_f:
                ln.data["vo"] = ref
                ln.data["dur_f"] = dur_f
                changed = True
            prev = entries.get(ln.id) or {}
            if entry["grown_from"] is None and prev.get("key") == ln.key and prev.get("file") == ref:
                entry["grown_from"] = prev.get("grown_from")
            entry.update(file=ref, frames=len(audio), tempo=tempo, lufs=lufs, true_peak_dbtp=peak,
                         limiter_gr_db=reduction, speech_s=round(len(y) / RATE, 3),
                         status="new" if ln.key in made else "cached")
        except (VoError, OSError, wave.Error, EOFError, ValueError) as e:
            failed += 1
            msg = str(e)
            out(msg if msg.startswith(f"{ln.id}:") else f"{ln.id}: {msg}")
        entries[ln.id] = entry
        lufs = "-" if entry["lufs"] is None else f"{entry['lufs']:.1f}"
        tempo = "-" if entry["tempo"] is None else f"{entry['tempo']:.3f}"
        frames = "-" if entry["frames"] is None else f"{entry['frames'] // spf}f"
        peak = "-" if entry["true_peak_dbtp"] is None else f"{entry['true_peak_dbtp']:.1f}"
        out(f"{ln.id:10} {entry['status']:7} {frames:>5} tempo {tempo:>5} lufs {lufs:>5} tp {peak:>5} "
            f"{entry['file'] or ''}")
    if changed:
        _write_json(ep_path, ep)
    _write_json(index_path, {"schema": SCHEMA, "episode": ep.get("id"), "engine": ENGINE, "lines": entries})
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m cf.toon.vo", description="Chatterbox VO lines fitted to their slots")
    ap.add_argument("path", help="Video folder (with toon/episode.json) or episode.json")
    ap.add_argument("--only", help="comma-separated line ids, e.g. s01.l1,s03.l2")
    ap.add_argument("--grow", action="store_true", help="lengthen dur_f when the speech fits before the next line")
    ap.add_argument("--dry-run", action="store_true", help="list the lines to synthesise, change nothing")
    ap.add_argument("--max-tempo", type=float, default=MAX_TEMPO)
    args = ap.parse_args(argv)
    try:
        return run(args.path, only=args.only.split(",") if args.only else None, grow=args.grow,
                   dry_run=args.dry_run, max_tempo=args.max_tempo)
    except (VoError, schema.EpisodeError) as e:
        print(e)
        return 2


if __name__ == "__main__":
    sys.exit(main())
