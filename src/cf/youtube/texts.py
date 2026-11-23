"""The upload texts of one language: title, description with the chapter lines in place of ``{chapters}``, hashtags.

Limits: title 1–100 characters, description with its hashtags at most 5000, no ``<`` or ``>`` in either, hashtags
start with ``#``; a Short ends its hashtags with ``#shorts`` once.
"""
from __future__ import annotations

from cf.publish import YT_TITLE_MAX
from cf.youtube.spec import Problem

PLACEHOLDER = "{chapters}"
DESCRIPTION_MAX = 5000


class TextError(ValueError):
    pass


def description(block: dict, chapter_lines: list[str]) -> str:
    """The description with its single ``{chapters}`` line replaced; with no chapters, no placeholder may appear."""
    text = block.get("description") or ""
    lines = text.split("\n")
    at = [i for i, ln in enumerate(lines) if ln.strip() == PLACEHOLDER]
    stray = text.count(PLACEHOLDER) - len(at)
    if not chapter_lines:
        if PLACEHOLDER in text:
            raise TextError(f"{PLACEHOLDER} in a description without chapters")
        return text
    if len(at) != 1 or stray:
        raise TextError(f"the description needs {PLACEHOLDER} exactly once, on its own line "
                        f"(found {len(at)} line(s), {stray} inline)")
    return "\n".join(lines[: at[0]] + chapter_lines + lines[at[0] + 1:])


def hashtags(block: dict, short: bool) -> list[str]:
    tags, seen = [], set()
    for t in [*(block.get("hashtags") or []), *(["#shorts"] if short else [])]:
        if t.lower() not in seen:
            seen.add(t.lower())
            tags.append(t)
    return tags


def problems(lang: str, block: dict, chapter_lines: list[str], short: bool) -> list[Problem]:
    where = f"languages.{lang}"
    out: list[Problem] = []
    title = (block.get("title") or "").strip()
    if not 1 <= len(title) <= YT_TITLE_MAX:
        out.append(Problem(where, f"title has {len(title)} characters; it needs 1–{YT_TITLE_MAX}"))
    try:
        desc = description(block, chapter_lines)
    except TextError as e:
        out.append(Problem(where, str(e)))
        desc = block.get("description") or ""
    tags = hashtags(block, short)
    bad = [t for t in tags if not t.startswith("#") or " " in t]
    if bad:
        out.append(Problem(where, f"hashtags must start with # and hold no spaces: {', '.join(bad)}"))
    full = desc + ("\n\n" + " ".join(tags) if tags else "")
    if len(full) > DESCRIPTION_MAX:
        out.append(Problem(where, f"description with hashtags has {len(full)} characters; at most {DESCRIPTION_MAX}"))
    for field, text in (("title", title), ("description", desc)):
        if "<" in text or ">" in text:
            out.append(Problem(where, f"{field} holds < or >, which YouTube refuses"))
    return out


def upload_text(lang: str, block: dict, chapter_lines: list[str], short: bool) -> str:
    """The staged text of one language: language, title, description with its chapters, hashtags."""
    tags = " ".join(hashtags(block, short))
    parts = [f"Язык: {lang.upper()}", f"Название (до {YT_TITLE_MAX} знаков):\n{block['title'].strip()}",
             f"Описание:\n{description(block, chapter_lines).strip()}", tags]
    return "\n\n".join(p for p in parts if p) + "\n"
