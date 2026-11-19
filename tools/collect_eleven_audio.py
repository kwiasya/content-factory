#!/usr/bin/env python3
import argparse
import csv
import hashlib
import json
import os
import re
import sys
import wave
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from cf.research.store import local_root, shared_root

ENDPOINTS = {"/sound-generation": "sfx", "/music": "music"}
SKIP_DIRS = {"node_modules", ".git"}
TAKE = re.compile(r"-t\d+$")


@dataclass
class Source:
    video: str
    audio: Path
    sidecar: Path
    meta: dict
    kind: str
    model: str
    prompt: str
    seconds: float | None
    sha256: str = ""
    mtime: float = 0.0
    used: bool = False


@dataclass
class Plan:
    sources: list[Source] = field(default_factory=list)
    skipped: Counter = field(default_factory=Counter)


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def styles(xs) -> str:
    return ", ".join(str(x) for x in xs or [])


def plan_text(plan: dict) -> str:
    parts = []
    if plan.get("positive_global_styles"):
        parts.append(styles(plan["positive_global_styles"]))
    for s in plan.get("sections") or []:
        parts.append(f"{s.get('section_name', '')}: {styles(s.get('positive_local_styles'))}".strip(": "))
    for c in plan.get("chunks") or []:
        text = str(c.get("text", "")).strip()
        st = styles(c.get("positive_styles"))
        parts.append(f"{text} ({st})" if text and st else text or st)
    return " | ".join(p for p in parts if p)


def body_prompt(body: dict) -> str:
    if body.get("text") or body.get("prompt"):
        return str(body.get("text") or body.get("prompt")).strip()
    if isinstance(body.get("composition_plan"), dict):
        return plan_text(body["composition_plan"])
    return ""


def classify(meta: dict, folder_models: Counter) -> tuple[str, str, str] | None:
    endpoint = meta.get("endpoint")
    if endpoint in ENDPOINTS and isinstance(meta.get("body"), dict):
        body = meta["body"]
        return ENDPOINTS[endpoint], str(body.get("model_id", "")), body_prompt(body)
    req = meta.get("request")
    if isinstance(req, dict):
        model = str(req.get("model_id", ""))
        if model.startswith("eleven_text_to_sound"):
            return "sfx", model, body_prompt(req) or str(meta.get("prompt", "")).strip()
        if model.startswith("music_"):
            return "music", model, body_prompt(req) or str(meta.get("prompt", "")).strip()
        return None
    if {"family", "text", "seconds"} <= meta.keys() and folder_models:
        return "sfx", folder_models.most_common(1)[0][0], str(meta["text"]).strip()
    return None


def audio_for(sidecar: Path) -> Path | None:
    for ext in (".wav", ".mp3"):
        p = sidecar.with_suffix(ext)
        if p.is_file():
            return p
    return None


def wav_seconds(path: Path) -> float | None:
    try:
        with wave.open(str(path)) as w:
            return round(w.getnframes() / w.getframerate(), 3)
    except (wave.Error, EOFError, OSError):
        return None


def discover(videos: Path) -> Plan:
    out = Plan()
    for root, dirs, files in os.walk(videos):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith("."))
        folder = Path(root)
        metas = {}
        for name in sorted(files):
            if not name.endswith(".json") or name.startswith("."):
                continue
            sidecar = folder / name
            audio = audio_for(sidecar)
            if audio is None:
                continue
            try:
                meta = json.loads(sidecar.read_text())
            except (OSError, UnicodeDecodeError, json.JSONDecodeError):
                continue
            if isinstance(meta, dict):
                metas[sidecar] = (audio, meta)
        folder_models = Counter(m["body"].get("model_id") for _, m in metas.values()
                                if m.get("endpoint") == "/sound-generation" and isinstance(m.get("body"), dict)
                                and m["body"].get("model_id"))
        for sidecar, (audio, meta) in metas.items():
            if "derived_from" in meta or "process" in meta:
                out.skipped["derived"] += 1
                continue
            got = classify(meta, folder_models)
            if got is None:
                out.skipped["not elevenlabs"] += 1
                continue
            kind, model, prompt = got
            if not prompt:
                out.skipped["no prompt"] += 1
                print(f"warning: no prompt in {sidecar}", file=sys.stderr)
                continue
            seconds = meta.get("seconds")
            seconds = float(seconds) if isinstance(seconds, (int, float)) else wav_seconds(audio)
            video = audio.relative_to(videos).parts[0]
            out.sources.append(Source(video, audio, sidecar, meta, kind, model, prompt, seconds))
    return out


def read_used(path: Path | None) -> set[str]:
    if path is None:
        return set()
    with path.open(newline="") as f:
        return {r["path"] for r in csv.DictReader(f, delimiter="\t") if r.get("used_in_final") == "yes"}


def winner_key(s: Source):
    return (not s.used, "archive" in s.audio.parts, bool(TAKE.search(s.audio.stem)), s.mtime, str(s.audio))


def target_rel(s: Source) -> str:
    ext = s.audio.suffix.lower()
    if s.kind == "music":
        return f"music/{s.video}/{s.video}-{s.audio.stem}{ext}"
    sub = "amb/" if s.audio.parent.name == "amb" else ""
    return f"sfx/{s.video}/{sub}{s.audio.stem}{ext}"


def free_rel(rel: str, taken: set[str]) -> str:
    if rel not in taken:
        return rel
    stem, ext = rel.rsplit(".", 1)
    n = 2
    while f"{stem}-{n}.{ext}" in taken:
        n += 1
    return f"{stem}-{n}.{ext}"


def load_manifest(pack: Path) -> dict[str, dict]:
    p = pack / "MANIFEST.json"
    if not p.exists():
        return {}
    return {r["sha256"]: r for r in json.loads(p.read_text())["rows"]}


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n")
    os.replace(tmp, path)


def copy_verified(src: Path, dest: Path, sha: str) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(f".{dest.name}.tmp")
    h = hashlib.sha256()
    with src.open("rb") as fi, tmp.open("wb") as fo:
        for chunk in iter(lambda: fi.read(1 << 20), b""):
            h.update(chunk)
            fo.write(chunk)
    if h.hexdigest() != sha:
        tmp.unlink()
        raise SystemExit(f"sha256 changed while copying {src}")
    st = src.stat()
    os.utime(tmp, ns=(st.st_atime_ns, st.st_mtime_ns))
    os.replace(tmp, dest)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="Copy every raw ElevenLabs /sound-generation and /music output found in the Videos into the "
                    "Library Pack 'elevenlabs': one copy per sha256, its sidecar under _meta/, a MANIFEST.json row "
                    "with every source path. Derived files (sidecar with derived_from or process), VO and "
                    "non-ElevenLabs sounds are left out; an .mp3 with a .wav twin is skipped. Never writes into "
                    "the Videos. Re-runs only add new files and new sources. Then run "
                    ".venv/bin/python -m cf.library index elevenlabs.")
    ap.add_argument("--videos-root", type=Path, default=None, help="default: <CF_LOCAL_ROOT>/videos")
    ap.add_argument("--pack-root", type=Path, default=None, help="default: <CF_SHARED_ROOT>/packs/elevenlabs")
    ap.add_argument("--used", type=Path, default=None,
                    help="TSV with columns path and used_in_final (yes/no): which sources a final mix used; "
                         "the used copy wins a duplicate, and the flags are kept in MANIFEST.json")
    ap.add_argument("--dry-run", action="store_true", help="print the plan and counts, copy nothing")
    a = ap.parse_args(argv)
    videos = (a.videos_root or local_root() / "videos").expanduser()
    pack = (a.pack_root or shared_root() / "packs" / "elevenlabs").expanduser()

    found = discover(videos)
    used = read_used(a.used)
    groups: dict[str, list[Source]] = defaultdict(list)
    for s in found.sources:
        s.sha256 = sha256_of(s.audio)
        s.mtime = s.audio.stat().st_mtime
        s.used = str(s.audio) in used
        groups[s.sha256].append(s)

    rows = load_manifest(pack)
    taken = {r["rel"] for r in rows.values()}
    changed: list[tuple[str, dict, Source | None]] = []
    new = grown = 0
    for sha, members in sorted(groups.items(), key=lambda kv: winner_key(min(kv[1], key=winner_key))):
        members.sort(key=winner_key)
        best = members[0]
        paths = sorted(str(m.audio) for m in members)
        used_paths = sorted(str(m.audio) for m in members if m.used)
        row = rows.get(sha)
        if row is None:
            rel = free_rel(target_rel(best), taken)
            taken.add(rel)
            row = {"rel": rel, "kind": best.kind, "sha256": sha, "seconds": best.seconds, "model": best.model,
                   "prompt": best.prompt, "sources": paths, "used_in_final": used_paths}
            rows[sha] = row
            changed.append(("new", row, best))
            new += 1
            continue
        more = sorted(set(row["sources"]) | set(paths))
        more_used = sorted(set(row["used_in_final"]) | set(used_paths))
        if more != row["sources"] or more_used != row["used_in_final"]:
            row["sources"], row["used_in_final"] = more, more_used
            changed.append(("sources", row, None))
            grown += 1

    for what, row, best in changed:
        src = f" <- {best.audio}" if best else ""
        print(f"{what}\t{row['rel']}{src}")
    kinds = Counter(r["kind"] for r in rows.values())
    print(f"sidecars accepted: {len(found.sources)}; skipped: {dict(found.skipped)}; "
          f"unique: {len(groups)}; duplicates folded: {len(found.sources) - len(groups)}")
    print(f"new: {new}; existing rows gaining sources: {grown}; pack after run: "
          f"{kinds.get('sfx', 0)} sfx, {kinds.get('music', 0)} music")
    if a.dry_run:
        return 0

    for what, row, best in changed:
        if best is not None:
            copy_verified(best.audio, pack / row["rel"], row["sha256"])
            sidecar = best.meta
        else:
            sidecar = json.loads((pack / "_meta" / f"{row['rel']}.json").read_text())["sidecar"]
        write_json(pack / "_meta" / f"{row['rel']}.json",
                   {"prompt": row["prompt"], "model": row["model"], "kind": row["kind"], "sha256": row["sha256"],
                    "sources": row["sources"], "used_in_final": row["used_in_final"], "sidecar": sidecar})
    if changed or not (pack / "MANIFEST.json").exists():
        write_json(pack / "MANIFEST.json",
                   {"schema": "cf-eleven-pack/1", "rows": sorted(rows.values(), key=lambda r: r["rel"])})
    return 0


if __name__ == "__main__":
    sys.exit(main())
