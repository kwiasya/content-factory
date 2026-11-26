"""The EN SRT of a narrated episode (closed captions, never burned): the script lines' written ``text`` on the
narration clock, and a ``[tag]`` cue over each meme slot (``docs/rbx-episode.md``, SRT)."""

from __future__ import annotations

ROW_CHARS = 42
ROWS = 2
MAX_CUE_S = 5.0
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


def _cues(words: list[tuple[str, int, int]], fps: int) -> list[tuple[int, int, list[str]]]:
    out = []
    cur: list[tuple[str, int, int]] = []

    def fits(ws) -> bool:
        return (ws[-1][2] - ws[0][1]) / fps <= MAX_CUE_S and rows(" ".join(w for w, _, _ in ws)) is not None

    def close(ws) -> None:
        out.append((ws[0][1], ws[-1][2], rows(" ".join(w for w, _, _ in ws))))

    for word in words:
        if cur and not fits([*cur, word]):
            cut = max((k for k, (w, _, _) in enumerate(cur[:-1]) if _tail(w) in BREAKS), default=len(cur) - 1)
            close(cur[:cut + 1])
            cur = cur[cut + 1:]
        cur.append(word)
        if _tail(word[0]) in ENDS:
            close(cur)
            cur = []
    if cur:
        close(cur)
    return out


def _time(frame: int, fps: int) -> str:
    ms = round(frame * 1000 / fps)
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def srt(clock, script: dict, fps: int) -> str:
    """The SRT of ``clock`` (``cf.rbx.narration.resolve``, frames at ``fps``) and ``script`` (``{lines: [{id,
    text}]}``): each line's ``text`` timed by its take's words, in cues of at most ``ROWS`` rows of ``ROW_CHARS``
    and ``MAX_CUE_S``, a cue closing at a sentence end and, when the next word does not fit, after its last comma or
    other break (else before that word); and ``[tag]`` over each slot."""
    texts = {ln["id"]: str(ln.get("text", "")) for ln in script.get("lines", [])}
    cues = [c for lid, line in clock.lines.items() for c in _cues(_timed(line, texts[lid]), fps)]
    cues += [(s["start_f"], s["end_f"], [f"[{s['tag']}]"]) for s in clock.slots.values()]
    blocks = [f"{n}\n{_time(a, fps)} --> {_time(b, fps)}\n" + "\n".join(rs)
              for n, (a, b, rs) in enumerate(sorted(cues, key=lambda c: c[0]), 1)]
    return "\n\n".join(blocks) + "\n"
