"""The EN SRT of a YouTube upload, built from the final clock's display words (``words[].w``, never ``say``).

Each cue holds at most ``max_lines`` lines of ``width`` characters; cues break at sentence ends, then at clause
punctuation, and run about ``soft_max_s`` at most. Every cue of a quote line starts with the speaker's name
(``KEN SILVERMAN:``). A cue starts on its first word and ends ``tail_s`` after its last word, never later than
``gap_s`` before the next cue. Rules from ``duke-bugs-long/audio/src/make_srt_v3.py``; ``docs/youtube.md``.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from itertools import pairwise

INF = float("inf")
WINDOW_WORDS = 30
MIN_BODY = 32


class SrtError(ValueError):
    """A clock line the SRT cannot be built from (no words, a word wider than a line, no layout)."""


@dataclass
class Cue:
    start: float
    end: float
    lines: list[str]
    line_id: str


def speaker_name(key: str, names: dict[str, str]) -> str:
    """``names[key]`` or the key upper-cased with hyphens as spaces, then ``:``."""
    return (names.get(key) or key.replace("-", " ").upper()) + ":"


def _layout(text: str, width: int, max_lines: int) -> list[str] | None:
    if len(text) <= width:
        return [text]
    if max_lines < 2:
        return None
    ws, best = text.split(" "), None
    for k in range(1, len(ws)):
        a, b = " ".join(ws[:k]), " ".join(ws[k:])
        if len(a) <= width and len(b) <= width:
            sc = abs(len(a) - len(b)) - (14 if re.search(r"[.?!:;]$", a) else 10 if a.endswith(",") else 0)
            if best is None or sc < best[0]:
                best = (sc, [a, b])
    return best[1] if best else None


def _chunks(words: list[dict], prefix: str | None, width: int, max_lines: int, soft_max_s: float):
    n = len(words)

    def text(i: int, j: int) -> str:
        return (prefix + " " if prefix else "") + " ".join(w["w"] for w in words[i:j])

    def cost(i: int, j: int) -> float:
        t = text(i, j)
        if _layout(t, width, max_lines) is None:
            return INF
        c = 100.0
        body = len(t) - (len(prefix) + 1 if prefix else 0)
        if body < MIN_BODY and not (i == 0 and j == n):
            c += 3 * (MIN_BODY - body)
        if j < n:
            end = words[j - 1]["w"]
            c += -20 if re.search(r"[.?!]$", end) else -10 if re.search(r"[,:;]$", end) else 15
        d = words[j - 1]["e"] - words[i]["s"]
        if d > soft_max_s:
            c += 10 * (d - soft_max_s)
        return c

    best, back = [0.0] + [INF] * n, [0] * (n + 1)
    for j in range(1, n + 1):
        for i in range(max(0, j - WINDOW_WORDS), j):
            if best[i] < INF:
                c = best[i] + cost(i, j)
                if c < best[j]:
                    best[j], back[j] = c, i
    if best[n] == INF:
        return None
    cuts, j = [], n
    while j > 0:
        cuts.append((back[j], j))
        j = back[j]
    return [(words[i:j], _layout(text(i, j), width, max_lines)) for i, j in reversed(cuts)]


def cues(clock: dict, names: dict[str, str], *, width: int = 42, max_lines: int = 2, tail_s: float = 0.35,
         gap_s: float = 0.05, soft_max_s: float = 7.0) -> list[Cue]:
    """The cues of every clock line in order; raises ``SrtError`` naming the line it cannot lay out."""
    out: list[Cue] = []
    for ln in clock.get("lines") or []:
        lid = ln.get("id", "?")
        words = ln.get("words") or []
        if not words:
            raise SrtError(f"{lid}: no words in the clock line")
        wide = next((w["w"] for w in words if len(w["w"]) > width), None)
        if wide is not None:
            raise SrtError(f"{lid}: word {wide!r} is longer than {width} characters")
        prefix = speaker_name(ln.get("speaker", ""), names) if ln.get("quote") else None
        chunks = _chunks(words, prefix, width, max_lines, soft_max_s)
        if chunks is None:
            raise SrtError(f"{lid}: does not fit {max_lines} lines of {width} characters")
        for ws, lines in chunks:
            out.append(Cue(start=ws[0]["s"], end=ws[-1]["e"] + tail_s, lines=lines, line_id=lid))
    for a, b in pairwise(out):
        a.end = min(a.end, b.start - gap_s)
    bad = next((c for c in out if c.end <= c.start), None)
    if bad is not None:
        raise SrtError(f"{bad.line_id}: cue at {bad.start:.3f} s has no room before the next cue")
    return out


def timestamp(t: float) -> str:
    """``HH:MM:SS,mmm`` with the milliseconds rounded half up."""
    ms = int((Decimal(repr(t)) * 1000).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def srt_text(cues: list[Cue]) -> str:
    """Numbered cues, a blank line between them, LF, a trailing newline (write it as UTF-8 without a BOM)."""
    return "\n".join(f"{k}\n{timestamp(c.start)} --> {timestamp(c.end)}\n" + "\n".join(c.lines) + "\n"
                     for k, c in enumerate(cues, 1))


def _seconds(ts: str) -> float:
    m = re.fullmatch(r"(\d+):(\d\d):(\d\d),(\d{3})", ts.strip())
    if not m:
        raise SrtError(f"bad timestamp {ts!r}")
    h, mi, s, ms = (int(x) for x in m.groups())
    return h * 3600 + mi * 60 + s + ms / 1000


def parse(text: str) -> list[Cue]:
    """The cues of an SRT file; raises ``SrtError`` on a block without a number, a time line or text."""
    out: list[Cue] = []
    for block in re.split(r"\n\s*\n", text.replace("\r\n", "\n").lstrip("\ufeff").strip()):
        rows = block.split("\n")
        if len(rows) < 3 or not rows[0].strip().isdigit() or " --> " not in rows[1]:
            raise SrtError(f"cue {rows[0][:20]!r}: needs a number, a time line and text")
        a, b = rows[1].split(" --> ", 1)
        out.append(Cue(start=_seconds(a), end=_seconds(b), lines=rows[2:], line_id=rows[0].strip()))
    return out
