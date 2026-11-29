"""Packaging warnings and the title preview: advice on the titles and covers, never a reason to stop.

R12-08 (``docs/research/12-packaging-titles-thumbnails-ideas/rules.md``): the title and the cover carry different halves
of the hook, so a language's title, and each ``upload.ab_titles`` entry against the master language's covers, should
share no content word with the hook text of that language's covers in ``cover/cover.json``. A cover is matched to its
variant by file name (``<stem>-<id>[-<lang>].jpg``). In Title and thumbnail mode (``upload.ab_titles`` with 2 or more
master-language covers, B7 in ``docs/youtube-upload.md``) master title i is compared only with its paired cover i.
A cover spec of the wrong shape is one warning and nothing is compared. R14-12
(``docs/research/14-analytics-and-iteration/rules.md``): A/B titles are deliberately different, so two of them sharing
``PARAPHRASE_MIN`` or more of their content words (Jaccard) read as one title reworded; the game name (``upload.game``,
else ``video.json game.title``), and with 3 titles the words all three share, are left out first. Content words: runs of
letters, marks and digits, NFC, case-folded, ё as е, minus a small stopword list per language; languages written without
spaces between words (``NO_SPACES``) are not compared.

The preview cuts each title at about 40 characters (a mobile feed) and 60 (desktop search), an East Asian Wide or
Fullwidth character counting 2: at a space, or between characters of a run written without spaces (CJK, not Hangul).
R12-07 calls 50 a heuristic, so it never passes or fails. ``docs/youtube.md``.
"""
from __future__ import annotations

import json
import unicodedata
from itertools import combinations
from pathlib import Path

from cf.youtube import spec as sp
from cf.youtube.spec import Problem

PARAPHRASE_MIN = 0.6
PREVIEW_LIMITS = (40, 60)
NO_SPACES = frozenset({"ja", "zh", "th"})
COVER_SPEC = "cover/cover.json"



def fold(text: str) -> str:
    """NFC, case-folded, ё as е: the form words are compared in."""
    return unicodedata.normalize("NFC", text).casefold().replace("ё", "е")


STOPWORDS = {lang: frozenset(fold(words).split()) for lang, words in {
    "en": "a an the of for to in on at by from with and or but nor is are was were be been being am it its this that "
          "these those you your yours i my me we our us he him his she her they them their how what why when where who "
          "whom which not no so as if into onto than then there here do does did can could will would just about up "
          "out s t re ve ll d m isn aren wasn don doesn didn won",
    "ru": "и в во не на я с со как а то все всё она он оно они так его её ее их но да ты к ко у же вы мы за бы б по "
          "только мне меня мой моя моё мои твой твоя от из о об обо ли если уже или ни быть был была было были это "
          "этот эта эти того тот та те что чтобы чем кто где когда там тут для без под над при про до после ведь вот "
          "даже себя себе тебя тебе нас вас ему ей им",
    "uk": "і й та в у на з із зі зо до від за по про що щоб як це цей ця ці той та ті не ні а але чи ти ви ми він вона "
          "воно вони його її їх мене мені тебе тобі нас вас для без над під при же б би так там тут де коли хто який "
          "яка яке які або вже",
    "de": "der die das den dem des ein eine einen einem einer eines und oder aber in im ins an am auf aus bei mit nach "
          "von vom zu zum zur für über unter um durch ist sind war waren sein es er sie wir ihr du ich man nicht kein "
          "keine wie was warum wer wo dass so auch nur noch schon als wenn ob dich dir mich mir sich uns euch",
    "fr": "le la les l un une des du de d et ou mais en dans sur sous pour par avec sans au aux ce cet cette ces qui "
          "que qu quoi est sont été être il elle ils elles on nous vous tu je j me te se s ne pas plus y",
    "es": "el la los las un una unos unas de del y o pero en con sin por para a al que es son ser lo le les se su sus "
          "tu te mi me no ni como más muy ya",
    "pt": "o a os as um uma uns umas de do da dos das e ou mas em no na nos nas com sem por para ao aos que é são ser "
          "se seu sua não como mais muito já",
    "it": "il lo la i gli le l un uno una di del della dei delle e o ma in nel nella con senza per a al alla che è "
          "sono essere si suo sua non come più molto già",
}.items()}


def tokens(text: str) -> list[str]:
    """Runs of letters, marks and digits, folded (``fold``); anything else separates."""
    out, cur = [], []
    for ch in fold(text):
        if unicodedata.category(ch)[0] in "LMN":
            cur.append(ch)
        elif cur:
            out.append("".join(cur))
            cur = []
    if cur:
        out.append("".join(cur))
    return out


def content_words(text: str, lang: str) -> set[str]:
    if lang in NO_SPACES:
        return set()
    stop = STOPWORDS.get(lang, frozenset())
    return {t for t in tokens(text) if t not in stop}


class CoverShapeError(ValueError):
    pass


def hook_text(variant) -> str:
    """The words of a cover variant's hooks, the runs of a line joined, lines and hooks with a space.

    Raises ``CoverShapeError`` naming the first part of the variant that is not the ``cf-cover/1`` shape."""
    if not isinstance(variant, dict) or not isinstance(variant.get("id"), str):
        raise CoverShapeError("a variant is not an object with a string id")
    where = f"variant {variant['id']}"
    layers = variant.get("layers", [])
    if not isinstance(layers, list):
        raise CoverShapeError(f"{where}: layers is not a list")
    if variant.get("lang") is not None and not isinstance(variant["lang"], str):
        raise CoverShapeError(f"{where}: lang is not a string")
    lines = []
    for layer in layers:
        if not isinstance(layer, dict):
            raise CoverShapeError(f"{where}: a layer is not an object")
        if "hook" not in layer:
            continue
        hook = layer["hook"]
        if not isinstance(hook, dict) or not isinstance(hook.get("lines"), list):
            raise CoverShapeError(f"{where}: a hook is not an object with a list of lines")
        for line in hook["lines"]:
            if not isinstance(line, list) or not all(isinstance(r, list) and r and isinstance(r[0], str) for r in line):
                raise CoverShapeError(f"{where}: a hook line is not a list of [text, colour] runs")
            lines.append("".join(r[0] for r in line))
    return " ".join(lines)


def _cover_words(video_dir: Path, spec: dict) -> tuple[dict[str, list[tuple[str, str] | None]], list[Problem]]:
    """Language → one (variant id, hook text) per cover it lists, ``None`` where no variant makes that cover.

    A cover spec that cannot be read, has the wrong shape or makes none of the listed covers is one warning."""
    path = video_dir / COVER_SPEC
    if not path.is_file():
        return {}, []
    try:
        cover = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(cover, dict) or not isinstance(cover.get("stem"), str) \
                or not isinstance(cover.get("variants"), list):
            raise CoverShapeError("not an object with a string stem and a list of variants")
        stem = cover["stem"]
        texts = [hook_text(v) for v in cover["variants"]]
    except (OSError, ValueError) as e:
        return {}, [Problem(COVER_SPEC, f"cannot be read ({e}); title and cover words not compared")]
    by_file = {f"{stem}-{v['id']}" + (f"-{v['lang']}" if v.get("lang") else "") + ".jpg": (v["id"], t)
               for v, t in zip(cover["variants"], texts, strict=True)}
    listed = sp.covers(spec)
    out: dict[str, list[tuple[str, str] | None]] = {}
    for lang in spec["languages"]:
        rels = listed.get(lang, listed.get(None, []))
        out[lang] = [by_file.get(Path(rel).name) for rel in rels if isinstance(rel, str)] \
            if isinstance(rels, list) else []
    if not any(h for hs in out.values() for h in hs) and any(isinstance(r, list) and r for r in listed.values()):
        return {}, [Problem(COVER_SPEC, f"stem {stem!r} makes none of the covers publish.json lists; "
                                        "title and cover words not compared")]
    return out, []


def _overlap(where: str, title: str, lang: str, hooks: list[tuple[str, str] | None]) -> list[Problem]:
    words = content_words(title, lang)
    shared = [(key, sorted(words & content_words(text, lang))) for key, text in filter(None, hooks)]
    shared = [(key, ws) for key, ws in shared if ws]
    if not shared:
        return []
    listed = "; ".join(f"{key}: {', '.join(ws)}" for key, ws in shared)
    return [Problem(where, f"repeats cover words ({listed}); R12-08: the title and the cover carry different "
                           "halves of the hook")]


def _game(video_dir: Path, spec: dict) -> str:
    game = (spec.get("upload") or {}).get("game")
    if not game:
        game = (sp.video_json(video_dir).get("game") or {}).get("title")
    return game if isinstance(game, str) else ""


def _paraphrases(titles: list[str], lang: str, game: str) -> list[Problem]:
    words = [content_words(t, lang) for t in titles]
    drop = content_words(game, lang)
    if len(words) > 2:
        drop |= set.intersection(*words)
    words = [w - drop for w in words]
    out = []
    for (i, wa), (j, wb) in combinations(enumerate(words, 1), 2):
        if not wa or not wb:
            continue
        share = len(wa & wb) / len(wa | wb)
        if share >= PARAPHRASE_MIN:
            out.append(Problem("upload.ab_titles", f"titles {i} and {j} share {share:.0%} of their content words "
                                                   f"(from {PARAPHRASE_MIN:.0%} they read as one title reworded); "
                                                   "R14-12: test deliberately different variants"))
    return out


def warnings(video_dir: Path, spec: dict) -> list[Problem]:
    """Packaging advice for a structurally sound spec; none of it stops check, staging or the upload."""
    video_dir = Path(video_dir)
    hooks, out = _cover_words(video_dir, spec)
    ab = (spec.get("upload") or {}).get("ab_titles") or []
    master = spec["master"]
    master_hooks = hooks.get(master, [])
    paired = bool(ab) and len(master_hooks) >= 2

    def against(i: int) -> list:
        """Title i (1-based) of the master: its paired cover in Title and thumbnail mode, else every cover."""
        return master_hooks[i - 1: i] if paired else master_hooks

    for lang in sp.text_langs(spec):
        title = (spec["languages"][lang] or {}).get("title") or ""
        out.extend(_overlap(f"languages.{lang}.title", title, lang, against(1) if lang == master else hooks.get(lang, [])))
    for i, title in enumerate(ab[1:], 2):
        out.extend(_overlap(f"upload.ab_titles title {i}", title, master, against(i)))
    out.extend(_paraphrases(ab, master, _game(video_dir, spec)))
    return out


def _width(ch: str) -> int:
    return 2 if unicodedata.east_asian_width(ch) in "WF" else 1


def _unspaced(ch: str) -> bool:
    """A wide character of a script written without spaces (CJK); Hangul is wide but spaced."""
    o = ord(ch)
    return _width(ch) == 2 and not (0xAC00 <= o <= 0xD7A3 or 0x1100 <= o <= 0x11FF or 0x3130 <= o <= 0x318F)


def cut(title: str, limit: int) -> str:
    """What survives a cut at ``limit`` columns (a wide character is 2): up to the last space, or the last point
    inside a CJK run, that fits, and an ellipsis; the whole title when it fits."""
    t = " ".join(title.split())
    used, n = 0, 0
    for ch in t:
        if used + _width(ch) > limit:
            break
        used += _width(ch)
        n += 1
    if n == len(t):
        return t
    at = next((p for p in range(n, 0, -1)
               if t[p] == " " or _unspaced(t[p]) or _unspaced(t[p - 1])), n)
    return t[:at].rstrip(" ,.:;—–-、，。") + "…"


def previews(spec: dict) -> list[dict]:
    """Every language's title, then each A/B title after the first, cut at each ``PREVIEW_LIMITS``."""
    rows = [(lang, (spec["languages"][lang] or {}).get("title") or "") for lang in sp.text_langs(spec)]
    ab = (spec.get("upload") or {}).get("ab_titles") or []
    rows += [(f"{spec['master']} ab {i}", t) for i, t in enumerate(ab[1:], 2)]
    return [{"where": where, "chars": len(" ".join(t.split())), **{str(n): cut(t, n) for n in PREVIEW_LIMITS}}
            for where, t in rows]


def preview_line(row: dict) -> str:
    cuts = " | ".join(f"{n} → {row[str(n)]}" for n in PREVIEW_LIMITS)
    return f"title preview {row['where']} ({row['chars']}): {cuts}"
