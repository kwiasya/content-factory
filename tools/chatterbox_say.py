"""Chatterbox TTS worker for ``python -m cf.toon.vo``; runs only inside ``.venv-chatterbox`` (``docs/toon-vo.md``).

stdin: ``{"model": "chatterbox", "device": "auto|mps|cpu", "jobs": [{"text", "out", "seed", "exaggeration",
"cfg_weight", "temperature", "prompt"}]}``. The model loads once; each job is seeded, generated and written
as a 24 kHz mono 16-bit WAV at ``out``. stdout: one JSON line ``{"load_s", "device"}``, then one per job
``{"out", "sr", "samples", "seconds", "gen_s"}``. Exit 1 on the first failure, naming the job on stderr.
"""

import copy
import importlib.resources
import importlib.util
import json
import sys
import time
import types
import wave

import numpy as np
import torch


def _pkg_resources_shim() -> None:
    """Perth's PerthNet locates its weights through ``pkg_resources``, which setuptools 81+ no longer ships."""
    if importlib.util.find_spec("pkg_resources") is not None:
        return
    shim = types.ModuleType("pkg_resources")
    shim.resource_filename = lambda package, name: str(importlib.resources.files(package) / name)
    sys.modules["pkg_resources"] = shim


def pick_device(name: str) -> str:
    if name != "auto":
        return name
    return "mps" if torch.backends.mps.is_available() else "cpu"


def write_wav(path: str, wav: torch.Tensor, sr: int) -> int:
    x = wav.detach().cpu().numpy().reshape(-1)
    ints = np.round(np.clip(x, -1.0, 32767 / 32768) * 32768).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(ints.tobytes())
    return len(ints)


def main() -> int:
    req = json.load(sys.stdin)
    if req.get("model") != "chatterbox":
        print(f"unknown model {req.get('model')!r} (only chatterbox)", file=sys.stderr)
        return 1
    _pkg_resources_shim()
    from chatterbox.tts import ChatterboxTTS

    device = pick_device(req.get("device", "auto"))
    t0 = time.monotonic()
    tts = ChatterboxTTS.from_pretrained(device=device)
    builtin = tts.conds
    print(json.dumps({"load_s": round(time.monotonic() - t0, 2), "device": str(tts.device)}), flush=True)
    for n, job in enumerate(req["jobs"], 1):
        try:
            torch.manual_seed(job["seed"])
            if torch.backends.mps.is_available():
                torch.mps.manual_seed(job["seed"])
            if not job.get("prompt"):
                tts.conds = copy.copy(builtin)
            t1 = time.monotonic()
            wav = tts.generate(job["text"], audio_prompt_path=job.get("prompt") or None,
                               exaggeration=job["exaggeration"], cfg_weight=job["cfg_weight"],
                               temperature=job["temperature"])
            gen_s = time.monotonic() - t1
            samples = write_wav(job["out"], wav, tts.sr)
        except (RuntimeError, ValueError, TypeError, KeyError, AssertionError, OSError) as e:
            print(f"job {n} ({job.get('out')}): {type(e).__name__}: {e}", file=sys.stderr)
            return 1
        print(json.dumps({"out": job["out"], "sr": tts.sr, "samples": samples, "seconds": round(samples / tts.sr, 3),
                          "gen_s": round(gen_s, 2)}), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
