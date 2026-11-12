"""Stands in for ``tools/chatterbox_say.py``: same stdin and stdout protocol, a sine instead of speech.

Each job writes a 24 kHz mono PCM16 WAV of 0.2 s silence, 0.06 s of 220 Hz sine per character of
text and 0.2 s silence, and appends the job and the worker's ``HF_HUB_OFFLINE`` to the JSON-lines file in
``FAKE_CHATTERBOX_LOG``. A job whose text contains ``FAIL`` fails the run. A job whose text contains ``PEAKY``
speaks a quieter sine with a 500 Hz burst every 0.25 s: about -18 LUFS with a -0.4 dBTP peak.
"""

import json
import math
import os
import struct
import sys
import wave

SR = 24000
BURST = 240


def speech(n: int, *, peaky: bool) -> list[int]:
    level = 0.16 if peaky else 0.3
    x = [level * math.sin(2 * math.pi * 220 * i / SR) for i in range(n)]
    if peaky:
        for start in range(0, n - BURST, SR // 4):
            for j in range(BURST):
                x[start + j] = 0.955 * math.cos(2 * math.pi * 500 * j / SR) * math.sin(math.pi * j / BURST) ** 2
    return [int(32767 * v) for v in x]


def main() -> int:
    req = json.load(sys.stdin)
    log = os.environ.get("FAKE_CHATTERBOX_LOG")
    print(json.dumps({"load_s": 0.0, "device": "fake"}), flush=True)
    for job in req["jobs"]:
        if log:
            with open(log, "a", encoding="utf-8") as f:
                f.write(json.dumps({"job": job, "model": req["model"], "device": req["device"],
                                    "HF_HUB_OFFLINE": os.environ.get("HF_HUB_OFFLINE")}) + "\n")
        if "FAIL" in job["text"]:
            print(f"job {job['out']}: fake failure", file=sys.stderr)
            return 1
        lead = int(0.2 * SR)
        n = int(0.06 * len(job["text"]) * SR)
        tone = speech(n, peaky="PEAKY" in job["text"])
        samples = [0] * lead + tone + [0] * lead
        with wave.open(job["out"], "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes(struct.pack(f"<{len(samples)}h", *samples))
        print(json.dumps({"out": job["out"], "sr": SR, "samples": len(samples), "seconds": len(samples) / SR}),
              flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
