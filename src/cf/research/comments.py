"""Read-only YouTube comments of own videos and of References, and a heuristic summary of questions and corrections.

``fetch`` reads ``commentThreads.list`` over the API key (public comments only; 1 unit per page of 100 threads,
``pages`` pages per video at most) and upserts each top-level comment into ``comment`` (text, likes, reply count);
a video the store lacks gets its row from ``videos.list`` first, a video with comments off is noted and skipped.
``targets`` turns the CLI argument into video ids: a YouTube id or link, a Watchlist (its top YouTube References by
Outlier score, as the feed orders them) or, with ``own``, every Video folder with ``video.json youtube.video_id``.

``summary`` is a heuristic, stated in ``RULES`` and shown with every result: a comment is a question when it has
a ``?`` or opens with a question word, a correction when it holds a correction phrase (EN, RU, UK, DE); questions
whose content words overlap (Jaccard of word sets at least ``SIMILAR``) form one group, largest first. Nothing is
ever posted: ``write_drafts`` writes a Markdown file of the groups with an empty draft line each, for the author.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from cf.research import feed, ingest, ownyt, quota, youtube
from cf.research.store import Store, now_iso

DEFAULT_PAGES = 2
DEFAULT_TOP = 10
SIMILAR = 0.5
QUESTION_WORDS = frozenset(
    "what why how when where which who whose whom can could does do did is are was were will would should "
    "как почему зачем что когда где какой какая какие кто можно сколько чем откуда "
    "як чому навіщо що коли де який яка які хто скільки "
    "wie warum was wann wo welche welcher wer kann".split())
LEAD_PARTICLES = frozenset("а и і and so but но".split())
CORRECTION_RE = re.compile(
    r"\b(actually|not true|that's wrong|thats wrong|is wrong|incorrect|mistake|correction|you forgot|you missed|"
    r"technically|in fact|misspelled|mispronounc\w*)\b"
    r"|на самом деле|вообще-то|неправ\w*|ошиб\w*|не так|поправ\w*|насправді|помилк\w*|eigentlich|falsch|fehler",
    re.IGNORECASE)
STOPWORDS = frozenset(
    "the and for with that this they them you your use used can could would should will have has had its it's not "
    "but from into about there their any some what which who whom whose when where why how did does are was were "
    "just like really very also make made does doing done get got one this that these those is in on of to a an "
    "как что это так все еще уже был была были есть для его она они мне меня тут там чем".split())
WORD_RE = re.compile(r"[\w'-]+", re.UNICODE)
RULES = [
    "question: the text has '?' or its first word is a question word (EN, RU, UK, DE)",
    "correction: the text holds a correction phrase such as 'actually', 'not true', 'you forgot', 'на самом деле', "
    "'ошибка', 'насправді', 'falsch'",
    f"repeated questions: content words (3+ letters, stop words dropped) overlap by Jaccard >= {SIMILAR} with the "
    "group's first question; groups ordered by size, then likes",
    "heuristic: read the comments before acting on a group",
]


class CommentError(Exception):
    """A comment request that cannot be carried out; the message says why."""


@dataclass(frozen=True)
class FetchResult:
    videos: list[str]
    threads: int
    new: int
    calls: dict[str, int] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    stopped: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class Summary:
    videos: list[str]
    comments: int
    questions: int
    corrections: int
    question_groups: list[dict]
    corrections_top: list[dict]
    heuristic: bool = True
    rules: list[str] = field(default_factory=lambda: list(RULES))

    def to_dict(self) -> dict:
        return asdict(self)


def comment_url(video_id: str, comment_id: str) -> str:
    return f"https://www.youtube.com/watch?v={video_id}&lc={comment_id}"


# --- targets --------------------------------------------------------------------------

def targets(store: Store, target: str | None, *, own: bool = False, top: int = DEFAULT_TOP,
            root: Path | None = None, now: datetime | None = None) -> list[str]:
    """Video ids for ``target`` (module docstring); a Watchlist name wins over an id-shaped string."""
    if own:
        ids = [v.video_id for v in ownyt.own_videos(root)]
        if not ids:
            raise CommentError(f"no Video folder under {ownyt.videos_dir(root)} has video.json youtube.video_id")
        return list(dict.fromkeys(ids))
    if not target:
        raise CommentError("give a YouTube video id or link, a Watchlist name, or --own")
    if store.one("SELECT 1 FROM watchlist WHERE name = ?", (target,)):
        rows = feed.feed(store, target, platform="youtube", limit=top, now=now)
        if not rows:
            raise CommentError(f"Watchlist {target!r} has no YouTube Reference in its feed; run scout first")
        return [r.external_id for r in rows]
    from cf.research.fetch import FetchError, parse_video_ref
    try:
        return [parse_video_ref(target)]
    except FetchError:
        raise CommentError(f"{target!r} is neither a Watchlist nor a YouTube video id or link") from None


# --- fetch ----------------------------------------------------------------------------

def _int(v) -> int | None:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def fetch(store: Store, video_ids: list[str], *, pages: int = DEFAULT_PAGES, order: str = "relevance",
          transport: youtube.Transport | None = None, now: datetime | None = None) -> FetchResult:
    """Read up to ``pages`` pages of top-level comments per video into ``comment`` (module docstring)."""
    ts = now_iso(now)
    calls: dict[str, int] = {}
    errors: list[str] = []
    threads = new = 0
    stopped = None

    def count(m: str) -> None:
        calls[m] = calls.get(m, 0) + 1
    try:
        have = {r["external_id"] for r in store.query(
            f"SELECT external_id FROM video WHERE platform = 'youtube' AND external_id IN "
            f"({','.join('?' for _ in video_ids)})", tuple(video_ids))} if video_ids else set()
        missing = [v for v in video_ids if v not in have]
        for i in range(0, len(missing), youtube.MAX_IDS):
            count("videos.list")
            ingest.ingest_videos(store, youtube.videos_list(store, missing[i:i + youtube.MAX_IDS], transport=transport),
                                 fetched_at=ts)
        for vid in video_ids:
            row = store.one("SELECT id FROM video WHERE platform = 'youtube' AND external_id = ?", (vid,))
            if row is None:
                errors.append(f"{vid}: not returned by videos.list (Private, removed or a wrong id)")
                continue
            token = None
            for _ in range(max(pages, 1)):
                try:
                    count("commentThreads.list")
                    page = youtube.comment_threads_list(store, vid, page_token=token, order=order,
                                                        transport=transport)
                except youtube.YouTubeError as exc:
                    errors.append(f"{vid}: {exc}")
                    break
                got = _store_page(store, row["id"], page, ts)
                threads += got[0]
                new += got[1]
                token = page.get("nextPageToken")
                if not token:
                    break
    except quota.QuotaExceeded as exc:
        stopped = str(exc)
    return FetchResult(list(video_ids), threads, new, calls, errors, stopped)


def _store_page(store: Store, video_row_id: int, page: dict, ts: str) -> tuple[int, int]:
    n = fresh = 0
    with store.transaction() as c:
        for item in page.get("items") or []:
            sn = item.get("snippet") or {}
            top = (sn.get("topLevelComment") or {})
            tsn = top.get("snippet") or {}
            cid = top.get("id") or item.get("id")
            text = tsn.get("textOriginal") or tsn.get("textDisplay")
            if not cid or text is None:
                continue
            n += 1
            fresh += c.execute("SELECT 1 FROM comment WHERE external_id = ?", (cid,)).fetchone() is None
            c.execute("INSERT INTO comment (video_id, external_id, author, text, likes, reply_count, published_at, "
                      "fetched_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT (external_id) DO UPDATE SET "
                      "text = excluded.text, likes = excluded.likes, reply_count = excluded.reply_count, "
                      "fetched_at = excluded.fetched_at",
                      (video_row_id, cid, tsn.get("authorDisplayName"), text, _int(tsn.get("likeCount")),
                       _int(sn.get("totalReplyCount")), tsn.get("publishedAt"), ts))
    return n, fresh


# --- summary --------------------------------------------------------------------------

def _words(text: str) -> list[str]:
    return [w.strip("'-").lower() for w in WORD_RE.findall(text or "") if w.strip("'-")]


def classify(text: str) -> set[str]:
    """``{"question", "correction"}`` or a part of it, by the heuristic in ``RULES``."""
    out = set()
    words = _words(text)
    if words[:1] and words[0] in LEAD_PARTICLES:  # "А как ...", "And why ..."
        words = words[1:]
    if "?" in (text or "") or (words and words[0] in QUESTION_WORDS):
        out.add("question")
    if CORRECTION_RE.search(text or ""):
        out.add("correction")
    return out


def _content(text: str) -> set[str]:
    return {w for w in _words(text) if len(w) >= 3 and w not in STOPWORDS and w not in QUESTION_WORDS}


def _jaccard(a: set[str], b: set[str]) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def summary(store: Store, video_ids: list[str], *, limit: int = 10) -> Summary:
    """Questions grouped by shared words and the most-liked corrections among the stored comments of the videos."""
    rows = store.query(
        f"SELECT c.external_id AS id, c.text, c.likes, c.reply_count, v.external_id AS video "
        f"FROM comment c JOIN video v ON v.id = c.video_id WHERE v.platform = 'youtube' AND v.external_id IN "
        f"({','.join('?' for _ in video_ids) or 'NULL'}) ORDER BY COALESCE(c.likes, 0) DESC, c.external_id",
        tuple(video_ids))
    kinds = {r["id"]: classify(r["text"]) for r in rows}
    qs = [r for r in rows if "question" in kinds[r["id"]]]
    corr = [r for r in rows if "correction" in kinds[r["id"]]]
    groups: list[dict] = []
    for r in qs:  # most liked first: a group's seed and example is its most liked question
        words = _content(r["text"])
        g = next((g for g in groups if _jaccard(words, g["_seed"]) >= SIMILAR), None)
        if g is None:
            g = {"_seed": words, "members": []}
            groups.append(g)
        g["members"].append(r)

    def item(r: dict) -> dict:
        return {"id": r["id"], "video": r["video"], "text": r["text"], "likes": r["likes"] or 0,
                "replies": r["reply_count"] or 0, "url": comment_url(r["video"], r["id"])}
    out = []
    for g in groups:
        m = g["members"]
        out.append({"size": len(m), "likes": sum(x["likes"] or 0 for x in m), "example": m[0]["text"],
                    "words": sorted(g["_seed"]), "videos": sorted({x["video"] for x in m}),
                    "comments": [item(x) for x in m]})
    out.sort(key=lambda g: (-g["size"], -g["likes"]))
    return Summary(list(video_ids), len(rows), len(qs), len(corr), out[:limit], [item(r) for r in corr[:limit]])


def write_drafts(s: Summary, path: Path) -> Path:
    """A Markdown file of the question groups and corrections with an empty draft line each. Never posted."""
    lines = ["# Comment reply drafts", "",
             "Drafts only: nothing is posted. The author writes and posts any reply herself in YouTube Studio.",
             "Grouping is heuristic (cf.research comments): " + "; ".join(RULES[:3]) + ".", ""]
    for n, g in enumerate(s.question_groups, 1):
        if g["size"] < 2 and n > 3:
            continue
        lines += [f"## Question {n}: {g['size']} comments, {g['likes']} likes", "", f"> {g['example']}", ""]
        lines += [f"- {c['url']} ({c['likes']} likes): {c['text']}" for c in g["comments"]]
        lines += ["", "Draft:", ""]
    for c in s.corrections_top:
        lines += [f"## Correction ({c['likes']} likes)", "", f"> {c['text']}", "", c["url"], "", "Draft:", ""]
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
