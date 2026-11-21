#!/usr/bin/env python3
import argparse
import hashlib
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from cf.research.store import shared_root

SITE = "https://www.myinstants.com"
UA = "Mozilla/5.0 (compatible; sound-library-collector/1.0; sequential, rate-limited)"
RETRY = {403, 408, 425, 429}
BLOCK = re.compile(r'<div class="instant">(.*?)<div class="result-page-instant-sharebox"', re.S)
PLAY = re.compile(r"play\('([^']+)'")
LINK = re.compile(r'<a href="(/[^"]*/instant/[^"]+)"[^>]*class="instant-link[^"]*"[^>]*>(.*?)</a>', re.S)
META = re.compile(r'<meta name="description" content="([^"]*)"')
VIEWS = re.compile(r"([\d,]+) views")
UPLOADER = re.compile(r"Uploaded by (.+?)\. Find more")
MAGIC = {".mp3": (b"ID3", b"\xff\xfb", b"\xff\xf3", b"\xff\xf2", b"\xff\xfa", b"\xff\xe3"),
         ".wav": (b"RIFF",), ".ogg": (b"OggS",)}
MAX_BYTES = 15 << 20
DEFAULT_LISTS = ["categories/memes/us", "trending/us:10"]


def parse_list(page: str) -> list[dict]:
    out = []
    for block in BLOCK.findall(page):
        play, link = PLAY.search(block), LINK.search(block)
        if not play or not link:
            continue
        out.append({"title": html.unescape(re.sub(r"<[^>]+>", "", link.group(2))).strip(),
                    "page_url": urllib.parse.urljoin(SITE, html.unescape(link.group(1))),
                    "mp3_url": urllib.parse.urljoin(SITE, html.unescape(play.group(1)))})
    return out


def parse_instant(page: str) -> dict:
    m = META.search(page)
    if not m:
        return {}
    desc = html.unescape(m.group(1))
    views, up = VIEWS.search(desc), UPLOADER.search(desc)
    return {"views": int(views.group(1).replace(",", "")) if views else None,
            "uploader": up.group(1).strip() if up else None, "description": desc}


def slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:80].strip("-")
    return s or "sound"


def sound_ext(url: str) -> str | None:
    ext = os.path.splitext(urllib.parse.urlparse(url).path)[1].lower()
    return ext if ext in MAGIC else None


def is_audio(head: bytes, ext: str) -> bool:
    return head.startswith(MAGIC[ext]) or (ext == ".mp3" and len(head) > 1 and head[0] == 0xFF
                                            and head[1] & 0xE0 == 0xE0)


def free_rel(rel: str, taken: set[str]) -> str:
    if rel not in taken:
        return rel
    stem, ext = rel.rsplit(".", 1)
    n = 2
    while f"{stem}-{n}.{ext}" in taken:
        n += 1
    return f"{stem}-{n}.{ext}"


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n")
    os.replace(tmp, path)


def on_site(url: str) -> bool:
    u = urllib.parse.urlparse(url)
    return u.scheme == "https" and u.netloc == urllib.parse.urlparse(SITE).netloc


class Client:
    def __init__(self, delay: float):
        self.delay, self.last = delay, 0.0

    def get(self, url: str, limit: int = MAX_BYTES, attempts: int = 5) -> tuple[int, bytes]:
        if not on_site(url):
            raise ValueError(f"off-site url {url}")
        for attempt in range(attempts):
            wait = self.last + self.delay - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            self.last = time.monotonic()
            pause = 2.0 ** (attempt + 1)
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}),
                                            timeout=30) as r:
                    if not on_site(r.geturl()):
                        raise ValueError(f"redirected off-site to {r.geturl()}")
                    body = r.read(limit + 1)
                    if len(body) > limit:
                        raise ValueError(f"over {limit} bytes")
                    return r.status, body
            except urllib.error.HTTPError as e:
                if (e.code not in RETRY and e.code < 500) or attempt == attempts - 1:
                    return e.code, b""
                after = e.headers.get("Retry-After", "") if e.headers else ""
                pause = max(pause, min(float(after), 120.0)) if after.isdigit() else pause
            except (urllib.error.URLError, TimeoutError, ConnectionError):
                if attempt == attempts - 1:
                    raise
            print(f"retry in {pause:.0f} s: {url}", file=sys.stderr)
            time.sleep(pause)
        raise RuntimeError("unreachable")


def crawl(client: Client, label: str, base: str, max_pages: int) -> tuple[list[dict], bool]:
    items, page = [], 1
    while page <= max_pages:
        sep = "&" if "?" in base else "?"
        try:
            status, body = client.get(base if page == 1 else f"{base}{sep}page={page}")
        except (OSError, ValueError) as err:
            print(f"{label} page {page}: {err}; keeping its old ranks", file=sys.stderr)
            return items, False
        if status not in (200, 404):
            print(f"{label} page {page}: http {status}; keeping its old ranks", file=sys.stderr)
            return items, False
        found = parse_list(body.decode("utf-8", "replace")) if status == 200 else []
        if not found:
            if page == 1:
                print(f"{label}: first page empty; keeping its old ranks", file=sys.stderr)
            return items, page > 1
        items.extend(found)
        print(f"{label} page {page}: {len(found)}", file=sys.stderr)
        page += 1
    return items, True


def load(pack: Path) -> dict:
    p = pack / "MANIFEST.json"
    if p.exists():
        return json.loads(p.read_text())
    return {"schema": "cf-myinstants-pack/1", "rows": [], "failed": []}


def save(pack: Path, manifest: dict) -> None:
    manifest["rows"].sort(key=lambda r: r["rel"])
    write_json(pack / "MANIFEST.json", manifest)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="Download myinstants.com sounds into the Library Pack 'myinstants-memes': the results of each "
                    "--search name and each --list path (all pages until an empty one, or PATH:N for the first N "
                    "pages), one file per sha256 under sfx/, its sidecar under _meta/, a MANIFEST.json row with "
                    "title, page and mp3 URL, views, uploader, every list rank, downloaded_at, sha256 and licence "
                    "unknown. Requests are sequential with --delay seconds between them. Re-runs refresh ranks and "
                    "download only new sounds. Then run .venv/bin/python -m cf.library index myinstants-memes.")
    ap.add_argument("--search", action="append", help="search name (repeatable; default: meme)")
    ap.add_argument("--list", action="append", dest="lists",
                    help=f"list path under {SITE}/en/, optionally :MAXPAGES (repeatable; default: "
                         f"{' '.join(DEFAULT_LISTS)})")
    ap.add_argument("--max-pages", type=int, default=60, help="page cap for each source without :N")
    ap.add_argument("--delay", type=float, default=0.6)
    ap.add_argument("--pack-root", type=Path, default=None, help="default: <CF_SHARED_ROOT>/packs/myinstants-memes")
    ap.add_argument("--dry-run", action="store_true", help="crawl the lists and print counts, download nothing")
    a = ap.parse_args(argv)
    pack = (a.pack_root or shared_root() / "packs" / "myinstants-memes").expanduser()
    client = Client(a.delay)

    sources = [(f"search:{q}", f"{SITE}/en/search/?name={urllib.parse.quote_plus(q)}", a.max_pages)
               for q in (a.search or ["meme"])]
    for spec in a.lists or DEFAULT_LISTS:
        path, _, n = spec.partition(":")
        path = path.strip("/")
        sources.append((f"list:{path}", f"{SITE}/en/{path}/", int(n) if n else a.max_pages))

    found: dict[str, dict] = {}
    complete: set[str] = set()
    for label, base, max_pages in sources:
        items, done = crawl(client, label, base, max_pages)
        if done:
            complete.add(label)
        for rank, item in enumerate(items, 1):
            entry = found.setdefault(item["mp3_url"], {**item, "ranks": {}})
            entry["ranks"].setdefault(label, rank)
    counts = {label: sum(label in e["ranks"] for e in found.values()) for label, _, _ in sources}
    print(f"unique sounds: {len(found)}; per source: {counts}")

    manifest = load(pack)
    rows = manifest["rows"]
    by_url = {u: r for r in rows for u in [r["mp3_url"], *(x["mp3_url"] for x in r.get("aliases", []))]}
    by_sha = {r["sha256"]: r for r in rows}
    taken = {r["rel"] for r in rows}
    fresh: dict[int, dict[str, int]] = {}
    for url, e in found.items():
        if url in by_url:
            got = fresh.setdefault(id(by_url[url]), {})
            for k, v in e["ranks"].items():
                got[k] = min(v, got.get(k, v))
    for r in rows:
        r["ranks"] = {**{k: v for k, v in r.get("ranks", {}).items() if k not in complete}, **fresh.get(id(r), {})}
    todo = [e for u, e in found.items() if u not in by_url]
    print(f"already in pack: {len(found) - len(todo)}; to download: {len(todo)}")
    if a.dry_run:
        return 0

    failed, new, dup = [], 0, 0
    for i, e in enumerate(todo, 1):
        url = e["mp3_url"]
        ext = sound_ext(url)
        try:
            if ext is None:
                raise ValueError("not an mp3, wav or ogg url")
            status, body = client.get(e["page_url"], 2 << 20)
            info = parse_instant(body.decode("utf-8", "replace")) if status == 200 else {}
            status, audio = client.get(url)
            if status != 200 or not audio:
                raise ValueError(f"http {status}")
            if not is_audio(audio[:4], ext):
                raise ValueError("body is not audio")
        except (OSError, ValueError) as err:
            failed.append({"mp3_url": url, "page_url": e["page_url"], "title": e["title"], "error": str(err)})
            print(f"failed\t{url}\t{err}", file=sys.stderr)
            continue
        sha = hashlib.sha256(audio).hexdigest()
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        if sha in by_sha:
            row = by_sha[sha]
            row.setdefault("aliases", []).append({"title": e["title"], "page_url": e["page_url"], "mp3_url": url})
            for k, v in e["ranks"].items():
                row["ranks"][k] = min(v, row["ranks"].get(k, v))
            by_url[url] = row
            dup += 1
            continue
        rel = free_rel(f"sfx/{slug(Path(urllib.parse.urlparse(url).path).stem)}{ext}", taken)
        taken.add(rel)
        dest = pack / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_name(f".{dest.name}.part")
        tmp.write_bytes(audio)
        os.replace(tmp, dest)
        row = {"rel": rel, "title": e["title"], "page_url": e["page_url"], "mp3_url": url,
               "views": info.get("views"), "uploader": info.get("uploader"), "description": info.get("description"),
               "ranks": e["ranks"], "downloaded_at": now, "sha256": sha, "bytes": len(audio),
               "licence": "unknown", "source": "myinstants"}
        rows.append(row)
        by_url[url] = by_sha[sha] = row
        write_json(pack / "_meta" / f"{rel}.json", row)
        new += 1
        print(f"new\t{rel}", file=sys.stderr)
        if i % 25 == 0:
            manifest["failed"] = failed
            save(pack, manifest)
    for row in rows:
        write_json(pack / "_meta" / f"{row['rel']}.json", row)
    manifest["failed"] = failed
    save(pack, manifest)
    print(f"new: {new}; same audio as another url: {dup}; failed: {len(failed)}; pack after run: {len(rows)} files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
