"""Voice-over lines of a Cartoon episode through Chatterbox, fitted to their slots (``docs/toon-vo.md``).

``python -m cf.toon.vo <video dir | episode.json> [--only s01.l1,..] [--grow] [--dry-run] [--max-tempo 1.12]
[--worker-timeout 600]``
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
import signal
import subprocess
import sys
import tempfile
import threading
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
WORKER_TIMEOUT_S = 600
SILENCE_DBFS = -50
PAD_MS = 40
LRA = 11
LIMITER_CEILING_DB = -1.5
LEVEL_PASSES = 8
LUFS_TOLERANCE = 0.5
BUS_GAIN_DB = 3.01
RATE = schema.VO_RATE
GATE_BLOCK = RATE * 400 // 1000
VOICE_DEFAULTS = {"engine": "chatterbox", "prompt": None, "exaggeration": 0.5, "cfg_weight": 0.5,
                  "temperature": 0.8, "seed": 0}
PYTHON_ENV = "CF_CHATTERBOX_PYTHON"
DEVICE_ENV = "CF_CHATTERBOX_DEVICE"
DEFAULT_PYTHON = tokens.REPO_ROOT / ".venv-chatterbox" / "bin" / "python"
DEFAULT_WORKER = tokens.REPO_ROOT / "tools" / "chatterbox_say.py"
SILENCE = 10 ** (SILENCE_DBFS / 20)
FIT_VERSION = 1
FIT_METHOD = "trim, soxr VHQ, pad or atempo n/S, gain to target, alimiter attack 1 release 50 latency 1"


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
    """Integrated loudness (LUFS) and true peak (dBTP) as ffmpeg loudnorm measures them.

    A slot shorter than one 400 ms gating block is measured padded with silence to that block, as the bus meter
    reads it between silent stretches.
    """
    audio = style["audio"]
    y = np.pad(y, (0, max(0, GATE_BLOCK - len(y))))
    _, err = _ffmpeg(y, RATE, f"loudnorm=I={audio['target_lufs']}:TP={audio['true_peak_dbtp']}:LRA={LRA}"
                              ":print_format=json")
    m = parse_loudnorm(err)
    return (m["input_i"] if _finite(m, "input_i") else None), (m["input_tp"] if _finite(m, "input_tp") else None)


def _limit(y: np.ndarray, ceiling_db: float) -> np.ndarray:
    limiter = f"alimiter=limit={10 ** (ceiling_db / 20):.6f}:attack=1:release=50:level=disabled:latency=1"
    return _ffmpeg(y, RATE, limiter)[0]


def mono_target_lufs(style: dict) -> float:
    """The mono VO file's loudness that puts ``style.audio.target_lufs`` on the stereo bus (both channels at 0 dB)."""
    return round(style["audio"]["target_lufs"] - BUS_GAIN_DB, 2)


def normalise(y: np.ndarray, style: dict) -> tuple[np.ndarray, float]:
    """Gain the fitted slot to the mono target and limit it; returns the audio and the limiter's gain reduction.

    The limiter starts at LIMITER_CEILING_DB and is lowered until the true peak (ffmpeg's 4x oversampled
    measurement) is at or below ``style.audio.true_peak_dbtp``. At most LEVEL_PASSES passes.
    """
    target, tp = mono_target_lufs(style), style["audio"]["true_peak_dbtp"]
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
        lufs, peak_db = measure(limited, style)
        if peak_db is None or peak_db > tp:
            ceiling -= (peak_db - tp if peak_db is not None else 0) + 0.1
            continue
        if lufs is None or abs(lufs - target) <= 0.1:
            break
        gain_db += target - lufs
    return limited, round(reduction, 2)


def check_level(lid: str, audio: np.ndarray, style: dict) -> tuple[float, float]:
    target, tp = mono_target_lufs(style), style["audio"]["true_peak_dbtp"]
    lufs, peak = measure(audio, style)
    if peak is None or peak > tp:
        raise VoError(f"{lid}: true peak {peak} dBTP above {tp}")
    if lufs is None or abs(lufs - target) > LUFS_TOLERANCE:
        raise VoError(f"{lid}: {lufs} LUFS mono, want {target:g} +-{LUFS_TOLERANCE:g} ({target + BUS_GAIN_DB:g} on the bus)")
    return lufs, peak


def fit_key(style: dict) -> str:
    """sha256 of everything that shapes a fitted file besides its take and length: ``FIT_VERSION``, the mono and
    bus targets, the true peak, the limiter, the fit method and the sample rate. Part of the fitted file name, so
    a refit with other targets writes a new file and never one an older timeline uses."""
    audio = style["audio"]
    doc = {"version": FIT_VERSION, "target_lufs": mono_target_lufs(style), "bus_lufs": audio["target_lufs"],
           "bus_gain_db": BUS_GAIN_DB, "true_peak_dbtp": audio["true_peak_dbtp"],
           "limiter": {"ceiling_db": LIMITER_CEILING_DB, "passes": LEVEL_PASSES, "lra": LRA},
           "silence_dbfs": SILENCE_DBFS, "pad_ms": PAD_MS, "method": FIT_METHOD, "rate": RATE}
    blob = json.dumps(doc, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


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


def synthesise(todo: list[Line], toon: Path, python: Path, worker: Path, out: Callable[[str], None],
               timeout_s: float = WORKER_TIMEOUT_S) -> tuple[set[str], str | None]:
    """One worker run for every missing raw; returns the keys it made and the worker's error, if any.

    A worker silent for ``timeout_s`` (at load or on one take) is killed with its process group, and a VoError
    names the first Line it had not made."""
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
                                    stderr=errf, text=True, env=dict(os.environ, HF_HUB_OFFLINE="1"),
                                    start_new_session=True)
            assert proc.stdin and proc.stdout
            timed_out = threading.Event()

            def kill() -> None:
                timed_out.set()
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass

            timer = threading.Timer(timeout_s, kill)
            timer.start()
            proc.stdin.write(json.dumps(request))
            proc.stdin.close()
            for raw_line in proc.stdout:
                timer.cancel()
                timer = threading.Timer(timeout_s, kill)
                timer.start()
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
            timer.cancel()
            code = proc.wait()
            if timed_out.is_set():
                pending = next((ln for ln in todo if ln.key not in made), None)
                if pending is None:
                    raise VoError(f"every line was made, but the worker hung on exit for {timeout_s:g} s and was "
                                  "killed (--worker-timeout)")
                raise VoError(f"{pending.id}: the worker gave no output for {timeout_s:g} s and was killed "
                              "(--worker-timeout)")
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
        style: dict | None = None, out: Callable[[str], None] = print, worker_timeout: float = WORKER_TIMEOUT_S) -> int:
    ep_path = schema.episode_path(path)
    toon = ep_path.parent
    ep = schema.read_json(ep_path)
    style = style if style is not None else tokens.load_style()
    fps = ep["fps"]
    if RATE % fps:
        raise VoError(f"fps {fps} does not divide {RATE}: no whole samples per frame")
    spf = RATE // fps
    lines = collect(ep, toon, style)
    every = list(lines)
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
        made, worker_error = synthesise(todo, toon, _interpreter(python), Path(worker or DEFAULT_WORKER), out,
                                        worker_timeout)

    vo_dir = toon / "vo"
    vo_dir.mkdir(parents=True, exist_ok=True)
    index_path = vo_dir / "vo-index.json"
    try:
        entries = schema.read_json(index_path).get("lines", {})
    except schema.EpisodeError:
        entries = {}
    failed = 0
    changed = False
    fkey = fit_key(style)
    speeches: dict[str, np.ndarray] = {}

    def speech(ln: Line) -> np.ndarray:
        if ln.key not in speeches:
            x, rate = read_raw(ln.raw)
            speeches[ln.key] = resample(trim(x, rate), rate, RATE)
        return speeches[ln.key]

    def early_start(ln: Line) -> int:
        """Frames ``ln`` would need before its ``at_f`` to fit at ``max_tempo`` (0 when it fits or has no take)."""
        try:
            n = len(speech(ln)) if ln.raw.is_file() else 0
        except (VoError, OSError, wave.Error, EOFError, ValueError):
            return 0
        return max(0, math.ceil(n / (spf * max_tempo)) - ln.data["dur_f"])
    for ln in lines:
        prev = entries.get(ln.id) or {}
        prev_dur = prev.get("dur_f", prev["frames"] // spf if prev.get("frames") else None)
        entry = {"key": ln.key, "fit_key": fkey, "file": None, "dur_f": ln.data["dur_f"], "frames": None,
                 "tempo": None, "lufs": None, "bus_lufs": None, "true_peak_dbtp": None, "limiter_gr_db": None,
                 "speech_s": None, "grown_from": prev.get("grown_from") if prev_dur == ln.data["dur_f"] else None,
                 "stale": None, "status": "failed"}
        try:
            if not ln.raw.is_file():
                raise VoError(f"{ln.id}: no take ({worker_error or 'the worker made none'})")
            y = speech(ln)
            dur_f = ln.data["dur_f"]
            try:
                audio, tempo = fit(ln.id, y, dur_f * spf, max_tempo, spf)
            except FitError as e:
                if not grow:
                    raise
                nxt = min((o for o in every if o.record_f > ln.record_f), key=lambda o: o.record_f, default=None)
                slack = early_start(nxt) if nxt is not None else 0
                ends = [duration] + ([nxt.record_f - slack] if nxt is not None else []) + (
                    [ln.end_f] if ln.end_f is not None else [])
                room = min(ends) - ln.record_f
                if room <= dur_f or len(y) > room * spf * max_tempo:
                    left = f" ({slack} left for {nxt.id} to start early)" if slack else ""
                    raise FitError(f"{e}; --grow has room for {room} frames{left}") from None
                entry["grown_from"] = entry["grown_from"] or dur_f
                dur_f = min(math.ceil(len(y) / spf), room)
                audio, tempo = fit(ln.id, y, dur_f * spf, max_tempo, spf)
            audio, reduction = normalise(audio, style)
            lufs, peak = check_level(ln.id, audio, style)
            name = f"{ln.id}-{ln.key[:8]}-{dur_f}f-{fkey[:6]}.wav"
            if not (vo_dir / name).is_file():
                write_wav24(vo_dir / name, audio)
            ref = f"vo/{name}"
            if ln.data.get("vo") != ref or ln.data["dur_f"] != dur_f:
                ln.data["vo"] = ref
                ln.data["dur_f"] = dur_f
                changed = True
            entry.update(file=ref, dur_f=dur_f, frames=len(audio), tempo=tempo, lufs=lufs, bus_lufs=round(lufs + BUS_GAIN_DB, 2),
                         true_peak_dbtp=peak,
                         limiter_gr_db=reduction, speech_s=round(len(y) / RATE, 3),
                         status="new" if ln.key in made else "cached")
        except (VoError, OSError, wave.Error, EOFError, ValueError) as e:
            failed += 1
            msg = str(e)
            msg = msg if msg.startswith(f"{ln.id}:") else f"{ln.id}: {msg}"
            out(msg)
            if ln.data.get("vo") is not None:
                entry["stale"] = f"{ln.data['vo']} cleared: {msg}"
                ln.data["vo"] = None
                changed = True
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
    ap.add_argument("--worker-timeout", type=float, default=WORKER_TIMEOUT_S,
                    help="seconds the worker may stay silent (load, one take) before it is killed")
    args = ap.parse_args(argv)
    try:
        return run(args.path, only=args.only.split(",") if args.only else None, grow=args.grow,
                   dry_run=args.dry_run, max_tempo=args.max_tempo, worker_timeout=args.worker_timeout)
    except (VoError, schema.EpisodeError) as e:
        print(e)
        return 2


if __name__ == "__main__":
    sys.exit(main())
