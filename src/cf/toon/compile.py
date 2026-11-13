"""Compile a validated ``cf-episode/1`` into the self-contained ``cf-toon-timeline/1`` the engine renders."""

from __future__ import annotations

import copy
import hashlib
import json
import math
import os
from pathlib import Path

from cf.toon import SCHEMAS, rigcheck, schema, tokens

HANDLES_F = 15
LOCATION_ONLY = ("tag", "pivot", "ground")


class CompileError(ValueError):
    def __init__(self, problems: list[str]):
        super().__init__("; ".join(problems))
        self.problems = problems


def dumps(doc: dict) -> str:
    return json.dumps(doc, indent=2, ensure_ascii=False, sort_keys=True) + "\n"


def write(doc: dict, out: Path) -> None:
    Path(out).write_text(dumps(doc), encoding="utf-8")


def _abs(base: Path, ref: str | None) -> str | None:
    return None if ref is None else os.path.normpath((base / ref).absolute())


def _style_ref(path: Path) -> str:
    path = path.absolute()
    try:
        return path.relative_to(tokens.REPO_ROOT).as_posix()
    except ValueError:
        return str(path)


def _rig(rig: dict, style: dict) -> dict:
    out = copy.deepcopy(rig)
    palette = rig["palette"]
    for view in out["views"].values():
        for part in view["parts"]:
            part["fill"] = tokens.color(style, part["fill"], rig_palette=palette)
            if part["shape"]["type"] == "poly":
                part["shape"].setdefault("r", 0)
        if "face" in view:
            view["face"]["skin"] = tokens.color(style, "skin", rig_palette=palette)
            view["face"]["skin_shade"] = tokens.color(style, "skin.shade", rig_palette=palette)
        for slot in view.get("slots", {}).values():
            slot["fill"] = tokens.color(style, slot["fill"], rig_palette=palette)
    for idle in out.get("idles", {}).values():
        for sine in idle["parts"].values():
            sine.setdefault("phase", 0)
    return out


def _location(loc: dict, style: dict) -> dict:
    out = {"size": copy.deepcopy(loc["size"]), "planes": copy.deepcopy(loc["planes"])}
    palette = loc.get("palette") or {}
    for shapes in out["planes"].values():
        for shape in shapes:
            for key in LOCATION_ONLY:
                shape.pop(key, None)
            if shape["fill"] not in schema.SCENE_KEY_FILLS:
                shape["fill"] = tokens.color(style, shape["fill"], location_palette=palette)
    return out


def _camera(cam: dict) -> dict:
    return {"x": cam["x"], "y": cam["y"], "zoom": cam["zoom"], "move": copy.deepcopy(cam.get("move")),
            "keys": schema.camera_keys(cam)}


def _pivot(item: dict) -> list:
    if "pivot" in item:
        return list(item["pivot"])
    if item["type"] == "path":
        return list(rigcheck.path_points(item["d"])[0])
    return [item.get("x", 0) + item.get("w", 0) / 2, item.get("y", 0) + item.get("h", 0)]


def _motion(entries: list, loc: dict, scene_key: str, style: dict) -> list:
    tags = schema.location_tags(loc)
    palette = loc.get("palette") or {}
    out = []
    for entry in entries:
        e = copy.deepcopy(entry)
        e.pop("why", None)
        if "fill" in e:
            e["fill"] = schema.motion_fill(style, e["fill"], palette, scene_key)
        if e["kind"] in schema.TAGGED_KINDS:
            e["items"] = [{"plane": plane, "i": i, "pivot": _pivot(item)} for plane, i, item in tags[e.pop("tag")]]
        if e["kind"] == "key":
            e.setdefault("loop_f", None)
            e.setdefault("stagger_f", 0)
            for key in e["keys"]:
                key.pop("why", None)
                key.setdefault("ease", "inOut")
                if "scale" in key and not isinstance(key["scale"], list):
                    key["scale"] = [key["scale"], key["scale"]]
                if "fill" in key:
                    key["fill"] = schema.motion_fill(style, key["fill"], palette, scene_key)
        if e["kind"] == "drift":
            e.setdefault("twinkle", False)
        out.append(e)
    return out


def _key(scene: dict, style: dict, rigs: dict) -> dict:
    keys = style["deadprint"]["scene_keys"]
    if scene["key"] == "power":
        power = keys["power"]
        ink = tokens.cast_ink(style, rigs[scene["tint_ink"]]["palette"]["cast_ink"])
        out = {"name": "power", "tint_ink": ink, "tint": [ink, scene.get("tint", power["default_tint"])],
               "halftone": power["halftone"], "key_deg": scene.get("key_deg", power["key_deg"])}
    else:
        out = dict(copy.deepcopy(keys[scene["key"]]), name=scene["key"])
    rim = schema.splash_rim(scene, style)
    if rim is not None:
        out["rim"] = tokens.semantic(style, rim)
    return out


def _flash_ink(t: dict, ep: dict, rigs: dict, style: dict) -> str | None:
    found = schema.flash_ink(t, ep["cast"], rigs, style) if t["kind"] == "spot_flash" else None
    if found is None:
        return None
    layer, name = found
    return tokens.semantic(style, name) if layer == "print" else tokens.cast_ink(style, name)


def _actor(actor: dict, rigs: dict, style: dict) -> dict:
    rig = rigs[actor["cast"]]
    defaults = rig["defaults"]
    face = {k: defaults[k] for k in ("eyes", "brows", "mouth", "hands")}
    face["gaze"] = defaults.get("gaze", style["deadprint"]["character"]["sets"]["gaze"][0])
    face.update(actor.get("face") or {})
    ink = rig["palette"].get("cast_ink")
    return {
        "cast": actor["cast"],
        "rig": rig["id"],
        "plane": actor.get("plane", "stage"),
        "x": actor["x"],
        "y": actor["y"],
        "view": actor.get("view", defaults["view"]),
        "pose": actor.get("pose", defaults["pose"]),
        "scale": actor.get("scale", 1.0),
        "face": face,
        "keys": [{f: x for f, x in key.items() if f != "why"} for key in actor.get("keys") or []],
        "cast_ink": tokens.cast_ink(style, ink) if ink else None,
        "flip": actor.get("flip", False),
        "cycles": copy.deepcopy(actor.get("cycles") or []),
        "idle": actor.get("idle"),
    }


def _card(sid: str, n: int, card: dict, style: dict) -> dict:
    return {
        "id": f"{sid}.k{n}",
        "kind": card["kind"],
        "header": card["header"],
        "body": card.get("body"),
        "number": card.get("number"),
        "ink": tokens.semantic(style, card["ink"]),
        "at_f": card["at_f"],
        "dur_f": card["dur_f"],
        "out": card.get("out", "cut"),
        "anchor": card.get("anchor", "screen"),
        "x": card.get("x"),
        "y": card.get("y"),
        "words": schema.card_words(card),
        "icon": card.get("icon"),
        "chip": card.get("chip"),
        "foot": card.get("foot"),
    }


def compile_episode(path: Path | str, *, style_path: Path | None = None, handles_f: int = HANDLES_F) -> dict:
    style_path = Path(style_path or tokens.DEFAULT_STYLE)
    style = tokens.load_style(style_path)
    loaded = schema.load(path)
    findings = schema.check_path(loaded.path, style)
    if findings.problems:
        raise CompileError(findings.problems)
    rigs, base = loaded.rigs, loaded.path.parent
    ep = schema.resolve_anchors(schema.normalize_episode(loaded.episode)[0], base)[0]
    locations = schema.load_locations(ep, base)[0]
    fps = ep["fps"]
    aspects = schema.episode_aspects(ep)
    starts = schema.record_frames(ep)
    in_slice = set(ep["slice"]) if ep.get("slice") else None
    cap_tok = style["deadprint"]["type"]["caption"]

    shots, transitions, captions, lines, sfx, markers = [], [], [], [], [], []
    prev: dict | None = None
    for index, (scene, shot) in enumerate(schema.iter_shots(ep)):
        sid = shot["id"]
        start = starts[sid]
        live = in_slice is None or sid in in_slice
        cards = [_card(sid, n, c, style) for n, c in enumerate(shot.get("cards") or [], 1)]
        shots.append({
            "id": sid,
            "scene": scene["id"],
            "index": index,
            "in_slice": live,
            "record_f": start,
            "dur_f": shot["dur_f"],
            "render_f": [-handles_f, shot["dur_f"] + handles_f],
            "location": scene["location"],
            "key": _key(scene, style, rigs),
            "register": scene["register"],
            "camera": {a: _camera(shot["camera"][a]) for a in aspects},
            "actors": [_actor(a, rigs, style) for a in shot.get("actors") or []],
            "cards": cards,
            "has_cards": bool(cards),
            "beat": shot.get("beat"),
            "deadpan_from_f": schema.deadpan_from_f(shot),
            "motion": _motion([*(loc.get("motion") or []), *(shot.get("motion") or [])], loc, scene["key"], style)
            if (loc := locations.get(scene["location"])) is not None else [],
            "notes": shot.get("notes", ""),
        })
        texts = [ln["text"] for ln in shot.get("lines") or []]
        markers.append({
            "offset_f": start,
            "color": "Red" if shot.get("beat") == "punchline" else "Green",
            "name": sid,
            "note": " / ".join(texts) or shot.get("notes", ""),
            "custom": {"shot": sid, "scene": scene["id"], "notes": shot.get("notes", "")},
        })
        t = shot.get("transition_in") or {"kind": "cut"}
        if t["kind"] != "cut" and prev is not None and prev["in_slice"] and live:
            transitions.append(_transition(t, prev, shots[-1], style, handles_f, _flash_ink(t, ep, rigs, style)))
        prev = shots[-1]
        if not live:
            continue
        for n, c in enumerate(shot.get("captions") or [], 1):
            captions.append({
                "id": f"{sid}.c{n}",
                "shot": sid,
                "text": c["text"],
                "lines": schema.caption_lines(c["text"], cap_tok["max_chars_line"]),
                "words": len(c["text"].split()),
                "key": c["key"],
                "key_span": list(schema.key_span(c["text"], c["key"])),
                "ink": tokens.semantic(style, c["ink"]),
                "record_f": start + c["at_f"],
                "dur_f": c["dur_f"],
                "aspects": schema.caption_aspects(c, ep),
            })
        for n, ln in enumerate(shot.get("lines") or [], 1):
            lines.append({
                "id": f"{sid}.l{n}",
                "shot": sid,
                "cast": ln["cast"],
                "text": ln["text"],
                "record_f": start + ln["at_f"],
                "dur_f": ln["dur_f"],
                "vo": _abs(base, ln.get("vo")),
            })
        for n, x in enumerate(shot.get("sfx") or [], 1):
            sfx.append({"id": f"{sid}.sfx{n}", "shot": sid, "file": _abs(base, x["file"]),
                        "record_f": start + x["at_f"], "db": x["db"]})

    music = [{
        "id": f"m{n}",
        "file": _abs(base, m["file"]),
        "record_f": m["record_f"],
        "dur_f": m["dur_f"],
        "db": m["db"],
        "fade_in_f": m.get("fade_in_f", 0),
        "fade_out_f": m.get("fade_out_f", 0),
    } for n, m in enumerate(ep.get("music") or [], 1)]

    canvases = style["canvases"]
    used_rigs = {rigs[cid]["id"]: _rig(rigs[cid], style) for cid in ep["cast"] if cid in rigs}
    doc = {
        "schema": SCHEMAS["timeline"],
        "episode": ep["id"],
        "title": ep["title"],
        "fps": fps,
        "handles_f": handles_f,
        "duration_f": max(s["record_f"] + s["dur_f"] for s in shots),
        "style": {
            "version": style["deadprint"]["version"],
            "path": _style_ref(style_path),
            "sha256": hashlib.sha256(style_path.read_bytes()).hexdigest(),
        },
        "aspects": {a: {
            "width": canvases[schema.ASPECTS[a]]["width"],
            "height": canvases[schema.ASPECTS[a]]["height"],
            "reference_width": canvases[schema.ASPECTS[a]]["reference_width"],
            "preset": schema.ASPECTS[a],
        } for a in aspects},
        "rigs": used_rigs,
        "locations": {lid: _location(loc, style) for lid, loc in locations.items()},
        "shots": shots,
        "transitions": transitions,
        "captions": captions,
        "lines": lines,
        "sfx": sfx,
        "music": music,
        "markers": markers,
    }
    doc["source_hash"] = "sha256:" + hashlib.sha256(dumps(doc).encode("utf-8")).hexdigest()
    return doc


def _transition(t: dict, prev: dict, shot: dict, style: dict, handles_f: int, ink: str | None) -> dict:
    tid = f"t-{shot['id']}"
    dur = schema.transition_dur(style, t)
    cut = shot["record_f"]
    if math.ceil(dur / 2) > handles_f:
        need = math.ceil(dur / 2)
        raise CompileError([f"{tid}: {t['kind']} of {dur} frames needs handles_f >= {need}, have {handles_f}"])
    record = cut - dur // 2
    out = {"id": tid, "kind": t["kind"], "from": prev["id"], "to": shot["id"], "cut_f": cut,
           "record_f": record, "dur_f": dur, "from_f": [record, cut], "to_f": [cut, record + dur], "ink": ink}
    if t["kind"] == "panel_slide" and "chip" in t:
        out["chip"] = t["chip"]
    return out
