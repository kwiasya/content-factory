"""S16: OGraf and Lottie clips in Resolve 21.2 (record-only spike).

OGraf: the Breaking-News template Resolve ships (Developer/OGraf HTML Templates), as the prebuilt ``.ograf`` and as
the example ``.ograf.json``. Lottie: a 1 s Deadprint paper rect scaling 1 -> 1.2, as ``.json`` and ``.lottie``.
Each is imported (AddItemListToMediaPool, then ImportMedia), appended on V2 over a V1 chart at start+15 for 45
frames, its Fusion comp read (OGrafLoader inputs), one text input changed, and frames rendered before and after.
Result per kind: ``editable`` (the text change shows), ``placeable`` (lands at the planned frames and renders over
V1), ``importable`` or ``not-importable``. No gate: PASS means the facts are recorded.
"""

import json
import shutil
import zipfile
from datetime import date
from pathlib import Path

import _toon_media as tm
import numpy as np
from _common import FPS, OUT_DIR, fresh_driver, render_frame, run, try_call

W, H = 1080, 1920
MEDIA = OUT_DIR / "S16"
SHIPPED = Path("/Library/Application Support/Blackmagic Design/DaVinci Resolve/Developer/OGraf HTML Templates")
SEARCH = [Path("/Applications/DaVinci Resolve"), Path("/Library/Application Support/Blackmagic Design")]
CLIP_KEYS = ("Type", "Frames", "FPS", "Resolution", "Alpha mode", "Video Codec", "Duration", "File Path",
             "Input Color Space")
AT, LEN = 15, 45
PROBE_OFFSETS = (20, 33)


def find_samples() -> list[str]:
    hits = []
    for root in SEARCH:
        for p in root.rglob("*"):
            n = p.name.lower()
            if n.endswith((".ograf", ".ograf.json", ".lottie")):
                hits.append(str(p))
    return sorted(hits)


def lottie_doc(paper: tuple[int, int, int]) -> dict:
    col = [round(c / 255, 4) for c in paper] + [1]
    scale = {"a": 1, "k": [{"t": 0, "s": [100, 100, 100], "i": {"x": [0.5], "y": [1]}, "o": {"x": [0.5], "y": [0]}},
                           {"t": 30, "s": [120, 120, 100]}]}
    rect = {"ty": "gr", "it": [
        {"ty": "rc", "d": 1, "s": {"a": 0, "k": [600, 300]}, "p": {"a": 0, "k": [0, 0]}, "r": {"a": 0, "k": 28}},
        {"ty": "fl", "c": {"a": 0, "k": col}, "o": {"a": 0, "k": 100}, "r": 1},
        {"ty": "tr", "p": {"a": 0, "k": [0, 0]}, "a": {"a": 0, "k": [0, 0]}, "s": {"a": 0, "k": [100, 100]},
         "r": {"a": 0, "k": 0}, "o": {"a": 0, "k": 100}}]}
    layer = {"ddd": 0, "ind": 1, "ty": 4, "nm": "card", "sr": 1, "ao": 0, "ip": 0, "op": 30, "st": 0, "bm": 0,
             "ks": {"o": {"a": 0, "k": 100}, "r": {"a": 0, "k": 0}, "p": {"a": 0, "k": [540, 960, 0]},
                    "a": {"a": 0, "k": [0, 0, 0]}, "s": scale},
             "shapes": [rect]}
    return {"v": "5.7.4", "fr": FPS, "ip": 0, "op": 30, "w": W, "h": H, "nm": "smoke", "ddd": 0, "assets": [],
            "layers": [layer]}


def make_media(tokens) -> dict[str, list[Path]]:
    MEDIA.mkdir(parents=True, exist_ok=True)
    og = MEDIA / "ograf"
    og.mkdir(exist_ok=True)
    out: dict[str, list[Path]] = {"ograf": [], "lottie": []}
    pre = SHIPPED / "Prebuilt" / "Breaking-News.ograf"
    if pre.exists():
        out["ograf"].append(Path(shutil.copy2(pre, og / pre.name)))
    ex = SHIPPED / "Examples" / "Breaking-News"
    if ex.exists():
        dst = og / "Breaking-News"
        shutil.copytree(ex, dst, dirs_exist_ok=True)
        out["ograf"].append(dst / "Breaking-News.ograf.json")
    doc = lottie_doc(tm.rgb(dict(tokens)["paper"]))
    lj = MEDIA / "card.json"
    lj.write_text(json.dumps(doc), encoding="utf-8")
    ll = MEDIA / "card.lottie"
    with zipfile.ZipFile(ll, "w") as z:
        z.writestr("manifest.json", json.dumps({"version": "1", "generator": "cf-smoke",
                                                "animations": [{"id": "card"}]}))
        z.writestr("animations/card.json", json.dumps(doc))
    out["lottie"] += [lj, ll]
    return out


def import_one(d, path: Path) -> tuple[dict, object]:
    mp = d.media_pool()
    d.call(mp.SetCurrentFolder, d.get_or_create_bin("S16"))
    storage = d.call(d.resolve.GetMediaStorage)
    rec: dict = {"path": str(path)}
    items = try_call(d.call, storage.AddItemListToMediaPool, [{"media": str(path)}])
    rec["AddItemListToMediaPool"] = {"ok": items["ok"], "n": len(items["value"] or []) if items["ok"] else None,
                                     "error": items.get("error")}
    got = items["value"][0] if items["ok"] and items["value"] else None
    if got is None:
        items = try_call(d.call, mp.ImportMedia, [str(path)])
        rec["ImportMedia"] = {"ok": items["ok"], "n": len(items["value"] or []) if items["ok"] else None,
                              "error": items.get("error")}
        got = items["value"][0] if items["ok"] and items["value"] else None
    if got is not None:
        props = d.call(got.GetClipProperty) or {}
        rec["props"] = {k: props.get(k) for k in CLIP_KEYS}
    return rec, got


def comp_info(d, it) -> dict:
    info: dict = {"count": d.call(it.GetFusionCompCount)}
    if not info["count"]:
        return info
    comp = d.call(it.GetFusionCompByIndex, 1)
    tools = d.call(comp.GetToolList, False) or {}
    info["tools"] = [[d.call(t.GetAttrs).get("TOOLS_Name"), d.call(t.GetAttrs).get("TOOLS_RegID")]
                     for t in tools.values()]
    loader = next((t for t in tools.values() if d.call(t.GetAttrs).get("TOOLS_RegID") == "OGrafLoader"), None)
    info["has_ograf_loader"] = loader is not None
    if loader is None:
        return info
    inputs = d.call(loader.GetInputList) or {}
    ids = {}
    for inp in inputs.values():
        a = d.call(inp.GetAttrs) or {}
        ids[a.get("INPS_ID")] = a.get("INPS_Name")
    info["n_inputs"] = len(ids)
    texts = sorted((k for k in ids if k and k.startswith("DynParamText")), key=lambda k: (len(k), k))
    info["texts"] = {k: jsonish(d.call(loader.GetInput, k)) for k in texts}
    info["texts"] = {k: v for k, v in info["texts"].items() if v not in (None, "")}
    info["TemplatePath"] = jsonish(d.call(loader.GetInput, "TemplatePath"))
    target = "DynParamText0" if "DynParamText0" in texts else (texts[0] if texts else None)
    info["edited_input"] = target
    if target:
        info["before"] = jsonish(d.call(loader.GetInput, target))
        info["set_returned"] = jsonish(d.call(loader.SetInput, target, "CHANGED"))
        info["after"] = jsonish(d.call(loader.GetInput, target))
    return info


def jsonish(v):
    return v if isinstance(v, (str, int, float, bool)) or v is None else repr(v)


def changed(a: np.ndarray, b: np.ndarray) -> int:
    return int((np.abs(a.astype(int) - b.astype(int)).max(axis=2) > 16).sum())


def place(d, kind: str, path: Path, clip, chart) -> dict:
    rec: dict = {}
    tl = d.create_timeline(f"S16 {kind} {path.name}", W, H, FPS, custom=False)
    start = int(d.call(tl.GetStartFrame))
    d.ensure_tracks(tl, "video", 2)
    d.append([{"mediaPoolItem": chart, "startFrame": 0, "endFrame": 60, "trackIndex": 1, "recordFrame": start,
               "mediaType": 1}])
    app = try_call(d.call, d.media_pool().AppendToTimeline,
                   [{"mediaPoolItem": clip, "startFrame": 0, "endFrame": LEN, "recordFrame": start + AT,
                     "trackIndex": 2, "mediaType": 1}])
    rec["append"] = {"ok": app["ok"], "error": app.get("error"), "n": len(app["value"] or []) if app["ok"] else None}
    if not (app["ok"] and app["value"] and app["value"][0]):
        return rec
    it = app["value"][0]
    rec["item"] = {"start": d.call(it.GetStart), "end": d.call(it.GetEnd), "planned": [start + AT, start + AT + LEN],
                   "name": d.call(it.GetName)}
    rec["lands"] = [rec["item"]["start"], rec["item"]["end"]] == rec["item"]["planned"]
    out = MEDIA / "frames" / f"{kind}-{path.stem.replace('.', '-')}"
    d.call(it.SetClipEnabled, False)
    base = {o: render_frame(d, start + AT + o, out, f"v1-{o}") for o in PROBE_OFFSETS}
    d.call(it.SetClipEnabled, True)
    before = {o: render_frame(d, start + AT + o, out, f"before-{o}") for o in PROBE_OFFSETS}
    rec["visible_px"] = {str(o): changed(before[o], base[o]) for o in PROBE_OFFSETS}
    rec["renders_over_v1"] = max(rec["visible_px"].values()) > 0
    r = try_call(comp_info, d, it)
    rec["comp"] = r["value"] if r["ok"] else {"error": r["error"]}
    if r["ok"] and r["value"].get("set_returned") is not None:
        after = {o: render_frame(d, start + AT + o, out, f"after-{o}") for o in PROBE_OFFSETS}
        rec["text_change_px"] = {str(o): changed(after[o], before[o]) for o in PROBE_OFFSETS}
    return rec


def verdict(row: dict) -> str:
    if not row.get("clip"):
        return "not-importable"
    p = row.get("place") or {}
    if not (p.get("lands") and p.get("renders_over_v1")):
        return "importable"
    if max((p.get("text_change_px") or {"x": 0}).values()) > 0:
        return "editable"
    return "placeable"


def body(rec):
    tokens = tm.palette_tokens()
    rec["shipped_samples"] = find_samples()
    media = make_media(tokens)
    _, chart_mov = tm.chart_mov(W, H, tokens, MEDIA)
    d = fresh_driver(f"smoke-{date.today().isoformat()}-s16")
    rec["project_settings"] = tm.setup_project(d, OUT_DIR)
    (chart,) = d.import_media([chart_mov], bin_name="S16")
    rec["kinds"] = {}
    for kind, paths in media.items():
        rows = []
        for path in paths:
            row: dict = {}
            imp = try_call(import_one, d, path)
            if not imp["ok"]:
                row["import_error"] = imp["error"]
            else:
                row["import"], clip = imp["value"]
                row["clip"] = clip is not None
                if clip is not None:
                    pl = try_call(place, d, kind, path, clip, chart)
                    row["place"] = pl["value"] if pl["ok"] else {"error": pl["error"]}
            row["verdict"] = verdict(row)
            rows.append(row)
            d.save()
        rec["kinds"][kind] = rows
    order = ["not-importable", "importable", "placeable", "editable"]
    rec["result_per_kind"] = {k: max((r["verdict"] for r in rows), key=order.index) if rows else "not-importable"
                              for k, rows in rec["kinds"].items()}
    return "PASS"


run("S16_ograf_lottie", body)
