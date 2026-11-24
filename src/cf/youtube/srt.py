"""The SRT of one language of a YouTube upload, built from a clock's display words (``words[].w``, never ``say``).

The language's ``Profile`` sets the layout: how tokens join (``" "``, or ``""`` for Japanese), the line width in
cells (a full-width character is 2 where ``wide``), and the punctuation that ends a sentence or a clause. Each cue
holds at most ``max_lines`` lines; cues break only between tokens, at sentence ends, then at clause punctuation, and
run about ``soft_max_s`` at most. Every cue of a quote line starts with the speaker's name (``KEN SILVERMAN:``). A cue
starts on its first word and ends ``tail_s`` after its last word, never later than ``gap_s`` before the next cue.
Other languages than EN take a display clock (``cf-display-clock/1``). Rules from
``duke-bugs-long/audio/src/make_srt_v3.py``; ``docs/youtube.md``.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from itertools import pairwise

INF = float("inf")
DISPLAY_SCHEMA = "cf-display-clock/1"


class SrtError(ValueError):
    """A clock line the SRT cannot be built from (no words, a word wider than a line, no layout)."""


@dataclass(frozen=True)
class Profile:
    joiner: str
    width: int
    wide: bool
    sentence: str
    clause: str
    comma: str
    min_body: int
    window: int = 30
    max_lines: int = 2


_CLOSE = "[»\"”’“‘)]*"
SPACED = Profile(" ", 42, False, f"[.?!…]{_CLOSE}$", f"[,:;—–]{_CLOSE}$", f",{_CLOSE}$", 32)
PROFILES = {
    "en": Profile(" ", 42, False, r"[.?!]$", r"[,:;]$", r",$", 32),
    "ja": Profile("", 32, True, r"[。！？!?…][」』）)]*$", r"[、，,：:；;]$", r"[、，,]$", 24, window=64),
    "ko": Profile(" ", 32, True, r"[.?!…][\"”)]*$", r"[,:;]$", r",$", 24),
    "ar": Profile(" ", 42, False, r"[.!?؟…]$", r"[،؛,:]$", r"[،,]$", 32),
    "hi": Profile(" ", 42, False, r"[।॥.?!]$", r"[,;:]$", r",$", 32),
}


def profile(lang: str) -> Profile:
    """The layout profile of a language; one not listed gets the spaced 42-character profile."""
    return PROFILES.get(lang, SPACED)


def cells(text: str, prof: Profile) -> int:
    """The width of ``text``: its length, or with East Asian wide and full-width characters as 2 where ``wide``."""
    if not prof.wide:
        return len(text)
    return sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1 for ch in text)


def fits(line: str, prof: Profile) -> bool:
    return cells(line, prof) <= prof.width


@dataclass
class Cue:
    start: float
    end: float
    lines: list[str]
    line_id: str


def speaker_name(key: str, names: dict[str, str]) -> str:
    """``names[key]`` or the key upper-cased with hyphens as spaces, then ``:``."""
    return (names.get(key) or key.replace("-", " ").upper()) + ":"


def _join(tokens: list[str], prof: Profile) -> str:
    return prof.joiner.join(tokens).strip()


def _tokens(words: list[dict], prefix: str | None, prof: Profile) -> list[str]:
    ws = [w["w"] for w in words]
    if prof.joiner:
        return prof.joiner.join(([prefix] if prefix else []) + ws).split(prof.joiner)
    return ([prefix + " "] if prefix else []) + ws


def _layout(tokens: list[str], prof: Profile) -> list[str] | None:
    text = _join(tokens, prof)
    if fits(text, prof):
        return [text]
    if prof.max_lines < 2:
        return None
    best = None
    for k in range(1, len(tokens)):
        a, b = _join(tokens[:k], prof), _join(tokens[k:], prof)
        if fits(a, prof) and fits(b, prof):
            bonus = (10 if re.search(prof.comma, a) else
                     14 if re.search(prof.sentence, a) or re.search(prof.clause, a) else 0)
            sc = abs(cells(a, prof) - cells(b, prof)) - bonus
            if best is None or sc < best[0]:
                best = (sc, [a, b])
    return best[1] if best else None


def _chunks(words: list[dict], prefix: str | None, prof: Profile, soft_max_s: float):
    n = len(words)
    head = cells(prefix + " ", prof) if prefix else 0

    def cost(i: int, j: int) -> float:
        toks = _tokens(words[i:j], prefix, prof)
        if _layout(toks, prof) is None:
            return INF
        c = 100.0
        body = cells(_join(toks, prof), prof) - head
        if body < prof.min_body and not (i == 0 and j == n):
            c += 3 * (prof.min_body - body)
        if j < n:
            end = words[j - 1]["w"].strip()
            c += -20 if re.search(prof.sentence, end) else -10 if re.search(prof.clause, end) else 15
        d = words[j - 1]["e"] - words[i]["s"]
        if d > soft_max_s:
            c += 10 * (d - soft_max_s)
        return c

    best, back = [0.0] + [INF] * n, [0] * (n + 1)
    for j in range(1, n + 1):
        for i in range(max(0, j - prof.window), j):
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
    return [(words[i:j], _layout(_tokens(words[i:j], prefix, prof), prof)) for i, j in reversed(cuts)]


def cues(clock: dict, names: dict[str, str], *, prof: Profile | None = None, tail_s: float = 0.35,
         gap_s: float = 0.05, soft_max_s: float = 7.0) -> list[Cue]:
    """The cues of every clock line in order (``prof`` defaults to EN); raises ``SrtError`` naming the line."""
    prof = prof or profile("en")
    unit = "cells" if prof.wide else "characters"
    out: list[Cue] = []
    for ln in clock.get("lines") or []:
        lid = ln.get("id", "?")
        words = ln.get("words") or []
        if not words:
            raise SrtError(f"{lid}: no words in the clock line")
        wide = next((w["w"] for w in words if not fits(w["w"].strip(), prof)), None)
        if wide is not None:
            raise SrtError(f"{lid}: word {wide!r} is wider than {prof.width} cells")
        prefix = speaker_name(ln.get("speaker", ""), names) if ln.get("quote") else None
        chunks = _chunks(words, prefix, prof, soft_max_s)
        if chunks is None:
            raise SrtError(f"{lid}: does not fit {prof.max_lines} lines of {prof.width} {unit}")
        for ws, lines in chunks:
            out.append(Cue(start=ws[0]["s"], end=ws[-1]["e"] + tail_s, lines=lines, line_id=lid))
    for a, b in pairwise(out):
        a.end = min(a.end, b.start - gap_s)
    bad = next((c for c in out if c.end <= c.start), None)
    if bad is not None:
        raise SrtError(f"{bad.line_id}: cue at {bad.start:.3f} s has no room before the next cue")
    return out


def display_problems(clock: dict, lang: str) -> list[str]:
    """Why ``clock`` is not a display clock of ``lang`` (``cf-display-clock/1``); [] when it is one."""
    if clock.get("schema") != DISPLAY_SCHEMA:
        return [f"not a display clock ({DISPLAY_SCHEMA}); a dub clock holds spoken words, see docs/youtube.md"]
    out: list[str] = []
    if clock.get("language") != lang:
        out.append(f"language is {clock.get('language')!r}, not {lang!r}")
    prof = profile(lang)
    for ln in clock.get("lines") or []:
        lid, words = ln.get("id", "?"), ln.get("words") or []
        torn = [f"{lid}: word {k} has no {', '.join(repr(f) for f in 'wse' if f not in w)}"
                for k, w in enumerate(words) if not all(f in w for f in "wse")]
        if torn:
            out.extend(torn)
            continue
        joined = prof.joiner.join(w["w"] for w in words)
        text = ln.get("text", "")
        if prof.joiner:
            joined, text = " ".join(joined.split()), " ".join(text.split())
        if joined != text:
            out.append(f"{lid}: words[].w do not join back to the text")
        for k, w in enumerate(words):
            if w["s"] > w["e"]:
                out.append(f"{lid}: word {k} ({w['w']!r}) ends before it starts")
            if k and w["s"] < words[k - 1]["s"]:
                out.append(f"{lid}: word {k} ({w['w']!r}) starts before the word before it")
    return out


def with_master(clock: dict, master: dict) -> dict:
    """``clock`` with each line's ``speaker`` and ``quote`` taken from the ``master`` line of the same id."""
    by_id = {ln.get("id"): ln for ln in master.get("lines") or []}
    missing = [ln.get("id", "?") for ln in clock.get("lines") or [] if ln.get("id") not in by_id]
    if missing:
        raise SrtError(f"not in the master clock: {', '.join(missing)}")
    lines = []
    for ln in clock.get("lines") or []:
        m = by_id[ln["id"]]
        lines.append({**ln, "speaker": m.get("speaker", ""), "quote": bool(m.get("quote"))})
    return {**clock, "lines": lines}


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
