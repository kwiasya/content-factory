import argparse
import copy
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path


class ComfyError(RuntimeError):
    pass


def _node_errors_text(node_errors: dict) -> str:
    parts = []
    for node_id, info in (node_errors or {}).items():
        errs = "; ".join(
            " ".join(x for x in (e.get("message", ""), e.get("details", "")) if x) for e in info.get("errors", [])
        )
        parts.append(f"node {node_id} ({info.get('class_type', '?')}): {errs}")
    return "; ".join(parts)


def _check_status(prompt_id: str, entry: dict) -> dict:
    status = entry.get("status") or {}
    if status.get("status_str") == "error" or not status.get("completed", True):
        for event, data in status.get("messages") or []:
            if event == "execution_error":
                raise ComfyError(
                    f"prompt {prompt_id} failed in node {data.get('node_id')} ({data.get('node_type')}): "
                    f"{data.get('exception_type', 'Error')}: {data.get('exception_message', '').strip()}"
                )
            if event == "execution_interrupted":
                raise ComfyError(f"prompt {prompt_id} was interrupted at node {data.get('node_id')}")
        raise ComfyError(f"prompt {prompt_id} did not complete (status {status.get('status_str')})")
    return entry


class ComfyClient:
    def __init__(self, base: str = "http://127.0.0.1:8188", timeout: float = 30.0):
        self.base = base.rstrip("/")
        self.timeout = timeout

    def _request(self, method: str, path: str, body: dict | None = None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method)
        if data is not None:
            req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()
        except (urllib.error.URLError, OSError) as e:
            raise ComfyError(f"ComfyUI at {self.base} is not reachable: {getattr(e, 'reason', e)}") from e

    def _json(self, method: str, path: str, body: dict | None = None):
        code, raw = self._request(method, path, body)
        try:
            payload = json.loads(raw) if raw else {}
        except ValueError:
            payload = {}
        return code, payload

    def queue(self, workflow: dict, client_id: str | None = None) -> str:
        code, payload = self._json("POST", "/prompt", {"prompt": workflow, "client_id": client_id or uuid.uuid4().hex})
        errors = _node_errors_text(payload.get("node_errors") or {})
        if code != 200 or errors:
            err = payload.get("error") or {}
            msg = err.get("message") if isinstance(err, dict) else str(err)
            details = err.get("details") if isinstance(err, dict) else ""
            text = "; ".join(x for x in (msg or f"HTTP {code}", details, errors) if x)
            raise ComfyError(f"ComfyUI rejected the workflow: {text}")
        return payload["prompt_id"]

    def _history(self, prompt_id: str) -> dict | None:
        code, payload = self._json("GET", f"/history/{prompt_id}")
        if code != 200:
            raise ComfyError(f"GET /history/{prompt_id} failed with HTTP {code}")
        return payload.get(prompt_id)

    def _in_queue(self, prompt_id: str) -> bool:
        _, payload = self._json("GET", "/queue")
        items = (payload.get("queue_running") or []) + (payload.get("queue_pending") or [])
        return any(len(item) > 1 and item[1] == prompt_id for item in items)

    def wait(self, prompt_id: str, poll_s: float = 1.0, max_wait_s: float = 900.0) -> dict:
        deadline = time.monotonic() + max_wait_s
        while True:
            entry = self._history(prompt_id)
            if entry is None and not self._in_queue(prompt_id):
                entry = self._history(prompt_id)
                if entry is None:
                    raise ComfyError(f"prompt {prompt_id} is unknown to ComfyUI (not in history or queue)")
            if entry is not None:
                return _check_status(prompt_id, entry)
            if time.monotonic() >= deadline:
                raise ComfyError(f"prompt {prompt_id} timed out after {max_wait_s:g} s")
            time.sleep(poll_s)

    def outputs(self, entry: dict, kind: str = "images") -> list[dict]:
        refs = []
        for node_id, out in (entry.get("outputs") or {}).items():
            for ref in out.get(kind) or []:
                refs.append({"filename": ref["filename"], "subfolder": ref.get("subfolder", ""),
                             "type": ref.get("type", "output"), "node": node_id})
        return refs

    def download(self, ref: dict, dest: Path) -> Path:
        query = urllib.parse.urlencode(
            {"filename": ref["filename"], "subfolder": ref.get("subfolder", ""), "type": ref.get("type", "output")}
        )
        code, raw = self._request("GET", f"/view?{query}")
        if code != 200:
            raise ComfyError(f"GET /view for {ref['filename']} failed with HTTP {code}")
        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        part = dest.with_name(dest.name + ".part")
        part.write_bytes(raw)
        os.replace(part, dest)
        return dest

    def system_stats(self) -> dict:
        code, payload = self._json("GET", "/system_stats")
        if code != 200:
            raise ComfyError(f"GET /system_stats failed with HTTP {code}")
        return payload

    def object_info(self, node_class: str | None = None) -> dict:
        path = "/object_info" + (f"/{urllib.parse.quote(node_class)}" if node_class else "")
        code, payload = self._json("GET", path)
        if code != 200:
            raise ComfyError(f"GET {path} failed with HTTP {code}")
        return payload

    def require_nodes(self, workflow: dict) -> None:
        known = self.object_info()
        missing = sorted({n["class_type"] for n in workflow.values()} - known.keys())
        if missing:
            raise ComfyError(f"ComfyUI has no node class {', '.join(missing)}; update the template or ComfyUI")

    def interrupt(self, prompt_id: str | None = None) -> None:
        code, _ = self._json("POST", "/interrupt", {"prompt_id": prompt_id} if prompt_id else {})
        if code != 200:
            raise ComfyError(f"POST /interrupt failed with HTTP {code}")


def load_template(path: Path) -> dict:
    return json.loads(Path(path).read_text())


def set_inputs(workflow: dict, values: dict[str, dict]) -> dict:
    out = copy.deepcopy(workflow)
    by_title = {n.get("_meta", {}).get("title"): n for n in out.values()}
    for title, inputs in values.items():
        node = by_title.get(title)
        if node is None:
            raise ComfyError(f"the workflow has no node titled {title}")
        for name, value in inputs.items():
            if name not in node["inputs"]:
                raise ComfyError(f"node {title} ({node['class_type']}) has no input {name}")
            node["inputs"][name] = value
    return out


Z_IMAGE_T2I = Path(__file__).resolve().parents[3] / "tools/comfy/z_image_turbo_t2i.api.json"


REPO = Z_IMAGE_T2I.parents[2]
LOADERS = {
    "UNETLoader": ("unet_name", "diffusion_models"),
    "CLIPLoader": ("clip_name", "text_encoders"),
    "VAELoader": ("vae_name", "vae"),
}


def required_models(template: dict) -> list[dict]:
    models = []
    for node in template.values():
        loader = LOADERS.get(node["class_type"])
        if loader:
            models.append({"folder": loader[1], "file": node["inputs"][loader[0]]})
    return models


def _repo_relative(path: Path) -> str:
    path = Path(path).resolve()
    try:
        return path.relative_to(REPO).as_posix()
    except ValueError:
        return str(path)


def _write_provenance(client, out: Path, record: dict) -> None:
    try:
        record["comfyui"] = (client.system_stats().get("system") or {}).get("comfyui_version")
    except ComfyError:
        record["comfyui"] = None
    side = out.with_name(out.name + ".provenance.json")
    try:
        part = side.with_name(side.name + ".part")
        part.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n")
        os.replace(part, side)
    except OSError as e:
        print(f"note: provenance not written for {out}: {e}", file=sys.stderr)


def text_to_image(client, *, prompt: str, seed: int, out: Path, width: int = 1024, height: int = 1024,
                  steps: int = 8, template: Path = Z_IMAGE_T2I, provenance: bool = True) -> Path:
    base = load_template(template)
    workflow = set_inputs(base, {
        "cf:prompt": {"text": prompt},
        "cf:sampler": {"seed": seed, "steps": steps},
        "cf:latent": {"width": width, "height": height},
    })
    prompt_id = client.queue(workflow)
    refs = client.outputs(client.wait(prompt_id))
    if not refs:
        raise ComfyError(f"prompt {prompt_id} finished without an image output")
    out = client.download(refs[0], Path(out))
    if provenance:
        _write_provenance(client, out, {
            "schema": "cf-comfy-provenance/1",
            "prompt": prompt, "seed": seed, "steps": steps, "width": width, "height": height,
            "template": _repo_relative(template),
            "workflow": workflow,
            "models": required_models(base),
            "comfyui": None,
            "prompt_id": prompt_id,
            "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        })
    return out


MODEL_BYTES = {
    "z_image_turbo_bf16.safetensors": 12_309_866_400,
    "qwen_3_4b.safetensors": 8_044_982_048,
    "ae.safetensors": 335_304_388,
}
COMFY_ROOT = Path("/Users/madvil2/Projects/ComfyUI")


def _gb(n: int | None) -> float | None:
    return None if n is None else round(n / 1e9, 2)


def check_models(comfy_root: Path, template: dict) -> list[dict]:
    rows = []
    for m in required_models(template):
        path = Path(comfy_root) / "models" / m["folder"] / m["file"]
        present = path.is_file()
        size = path.stat().st_size if present else MODEL_BYTES.get(m["file"])
        rows.append({**m, "present": present, "size_gb": _gb(size)})
    return rows


def _status(args) -> int:
    client = ComfyClient(args.base, timeout=5)
    try:
        stats = client.system_stats()
        _, q = client._json("GET", "/queue")
    except ComfyError:
        print(f"ComfyUI at {args.base}: not running")
        return 1
    queued = len(q.get("queue_running") or []) + len(q.get("queue_pending") or [])
    devices = ", ".join(f"{d.get('name')} ({d.get('type')})" for d in stats.get("devices") or []) or "unknown"
    version = (stats.get("system") or {}).get("comfyui_version") or "unknown"
    print(f"ComfyUI at {args.base}: running, version {version}, queue {queued}, device {devices}")
    return 0


def _models(args) -> int:
    rows = check_models(args.comfy_root, load_template(args.template))
    for r in rows:
        size = "?" if r["size_gb"] is None else f"{r['size_gb']:.2f} GB"
        state = "present" if r["present"] else "missing"
        print(f"{state:8} {size:>9}  models/{r['folder']}/{r['file']}")
    total = sum(MODEL_BYTES.get(r["file"], 0) for r in rows)
    missing = sum(MODEL_BYTES.get(r["file"], 0) for r in rows if not r["present"])
    print(f"total {total / 1e9:.1f} GB, missing {missing / 1e9:.1f} GB (Comfy-Org/Z-Image-Turbo, split_files/)")
    return 0 if all(r["present"] for r in rows) else 1


def _t2i(args) -> int:
    client = ComfyClient(args.base)
    try:
        client.require_nodes(load_template(args.template))
        out = text_to_image(client, prompt=args.prompt, seed=args.seed, out=args.out, width=args.width,
                            height=args.height, steps=args.steps, template=args.template,
                            provenance=not args.no_provenance)
    except ComfyError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(out)
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m cf.toon.comfy")
    sub = ap.add_subparsers(dest="cmd", required=True)
    st = sub.add_parser("status")
    st.add_argument("--base", default="http://127.0.0.1:8188")
    mo = sub.add_parser("models")
    mo.add_argument("--comfy-root", type=Path, default=COMFY_ROOT)
    mo.add_argument("--template", type=Path, default=Z_IMAGE_T2I)
    t2 = sub.add_parser("t2i")
    t2.add_argument("--base", default="http://127.0.0.1:8188")
    t2.add_argument("--prompt", required=True)
    t2.add_argument("--seed", type=int, required=True)
    t2.add_argument("--out", type=Path, required=True)
    t2.add_argument("--width", type=int, default=1024)
    t2.add_argument("--height", type=int, default=1024)
    t2.add_argument("--steps", type=int, default=8)
    t2.add_argument("--template", type=Path, default=Z_IMAGE_T2I)
    t2.add_argument("--no-provenance", action="store_true")
    args = ap.parse_args(argv)
    return {"status": _status, "models": _models, "t2i": _t2i}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
