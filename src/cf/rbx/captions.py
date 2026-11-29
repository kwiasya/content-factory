"""The EN SRT of a narrated episode (closed captions, never burned): the script lines' written ``text`` on the
narration clock, and a ``[tag]`` cue over each meme slot (``docs/rbx-episode.md``, SRT)."""

from __future__ import annotations

ROW_CHARS = 42
ROWS = 2
MAX_CUE_S = 5.0
MIN_CUE_S = 0.8
BREAKS = ",;:.!?—…"
ENDS = ".!?…"


def _tail(word: str) -> str:
    return word.rstrip("\"'”’)]")[-1:]


def rows(text: str) -> list[str] | None:
    """``text`` on one row, or on two split at the space that keeps the longer row shortest; None when it does not
    fit ``ROWS`` rows of ``ROW_CHARS``."""
    if len(text) <= ROW_CHARS:
        return [text]
    words = text.split(" ")
    best = min((max(len(" ".join(words[:k])), len(" ".join(words[k:]))), k) for k in range(1, len(words)))
    if best[0] > ROW_CHARS:
        return None
    return [" ".join(words[:best[1]]), " ".join(words[best[1]:])]


def _timed(line: dict, text: str) -> list[tuple[str, int, int]]:
    """The written words of ``text`` timed by the take's words: written word ``j`` of ``m`` spans the spoken words
    from ``j * n // m`` to ``(j + 1) * n // m`` of ``n``, at least one."""
    spoken = line["words"]
    written = text.split()
    n, m = len(spoken), len(written)
    out = []
    for j, w in enumerate(written):
        a = min(j * n // m, n - 1)
        b = max(a, (j + 1) * n // m - 1)
        out.append((w, spoken[a][1], spoken[b][2]))
    return out


def _pieces(word: tuple[str, int, int]) -> list[tuple[str, int, int]]:
    """``word`` cut into runs of at most ``ROW_CHARS`` characters, its time shared by their lengths."""
    w, a, b = word
    if len(w) <= ROW_CHARS:
        return [word]
    parts = [w[i:i + ROW_CHARS] for i in range(0, len(w), ROW_CHARS)]
    edges = [a + (b - a) * i // len(parts) for i in range(len(parts) + 1)]
    return [(part, edges[i], max(edges[i] + 1, edges[i + 1])) for i, part in enumerate(parts)]


def _cues(words: list[tuple[str, int, int]], fps: int) -> list[tuple[int, int, list[str]]]:
    out = []
    cur: list[tuple[str, int, int]] = []

    def fits(ws) -> bool:
        return (ws[-1][2] - ws[0][1]) / fps <= MAX_CUE_S and rows(" ".join(w for w, _, _ in ws)) is not None

    def close(ws) -> None:
        out.append(ws)

    for word in (p for w in words for p in _pieces(w)):
        if cur and not fits([*cur, word]):
            cut = max((k for k, (w, _, _) in enumerate(cur[:-1]) if k and _tail(w) in BREAKS), default=len(cur) - 1)
            close(cur[:cut + 1])
            cur = cur[cut + 1:]
            if cur and not fits([*cur, word]):
                close(cur)
                cur = []
        cur.append(word)
        if _tail(word[0]) in ENDS:
            close(cur)
            cur = []
    if cur:
        close(cur)
    k = 0
    while k + 1 < len(out):
        a, b = out[k], out[k + 1]
        short = min(a[-1][2] - a[0][1], b[-1][2] - b[0][1]) < MIN_CUE_S * fps
        if short and fits([*a, *b]):
            out[k:k + 2] = [[*a, *b]]
        else:
            k += 1
    return [(ws[0][1], min(ws[-1][2], ws[0][1] + round(MAX_CUE_S * fps)), rows(" ".join(w for w, _, _ in ws)))
            for ws in out]


def _held(cues: list[tuple[int, int, list[str]]], fps: int, end: int) -> list[tuple[int, int, list[str]]]:
    """``cues`` in time order, each one shorter than ``MIN_CUE_S`` held on into the gap after it, up to the next
    cue, and none past ``end``, where a short last cue keeps what remains."""
    cues = sorted(cues, key=lambda c: c[0])
    out = []
    for k, (a, b, rs) in enumerate(cues):
        nxt = cues[k + 1][0] if k + 1 < len(cues) else end
        want = max(b, a + round(MIN_CUE_S * fps))
        out.append((a, min(max(b, min(want, nxt)), end), rs))
    return out


def _time(frame: int, fps: int) -> str:
    ms = round(frame * 1000 / fps)
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def srt(clock, script: dict, fps: int) -> str:
    """The SRT of ``clock`` (``cf.rbx.narration.resolve``, frames at ``fps``) and ``script`` (``{lines: [{id,
    text}]}``): each line's ``text`` timed by its take's words, in cues of at most ``ROWS`` rows of ``ROW_CHARS``
    and ``MAX_CUE_S``, a cue closing at a sentence end and, when the next word does not fit, after its last comma or
    other break past its first word (else before that word); a word longer than a row is cut into rows; and
    ``[tag]`` over each slot. A cue under ``MIN_CUE_S`` joins its neighbour in the same line when they fit together,
    else it is held on into the gap after it; no cue runs past the clock's ``end_f``."""
    texts = {ln["id"]: str(ln.get("text", "")) for ln in script.get("lines", [])}
    cues = [c for lid, line in clock.lines.items() for c in _cues(_timed(line, texts[lid]), fps)]
    cues += [(s["start_f"], s["end_f"], [f"[{s['tag']}]"]) for s in clock.slots.values()]
    blocks = [f"{n}\n{_time(a, fps)} --> {_time(b, fps)}\n" + "\n".join(rs)
              for n, (a, b, rs) in enumerate(_held(cues, fps, clock.end_f), 1)]
    return "\n\n".join(blocks) + "\n"
