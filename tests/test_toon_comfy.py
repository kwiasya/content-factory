import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

from cf.toon import comfy
from cf.toon.comfy import ComfyClient, ComfyError

REPO = Path(__file__).resolve().parents[1]
TEMPLATE = REPO / "tools/comfy/z_image_turbo_t2i.api.json"
PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082"
)


class FakeComfy:
    def __init__(self):
        self.posts = []
        self.history = {}
        self.pending_polls = {}
        self.running = set()
        self.reject = None
        self.view = {}
        self.view_requests = []
        self.interrupts = []
        self.node_classes = {
            "UNETLoader", "CLIPLoader", "VAELoader", "CLIPTextEncode", "ConditioningZeroOut",
            "EmptySD3LatentImage", "ModelSamplingAuraFlow", "KSampler", "VAEDecode", "SaveImage",
        }
        self.next_id = 0
        self.on_queue = None

    def finish(self, prompt_id, outputs=None, status="success", messages=()):
        self.history[prompt_id] = {
            "prompt": [], "outputs": outputs or {}, "meta": {},
            "status": {"status_str": status, "completed": status == "success", "messages": list(messages)},
        }


def _handler(fake):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _json(self, code, body):
            data = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            u = urlparse(self.path)
            if u.path == "/system_stats":
                return self._json(200, {"system": {"comfyui_version": "0.36.0"},
                                        "devices": [{"name": "mps", "type": "mps"}]})
            if u.path == "/object_info":
                return self._json(200, {c: {"input": {}} for c in fake.node_classes})
            if u.path.startswith("/object_info/"):
                c = u.path.split("/", 2)[2]
                return self._json(200, {c: {"input": {}}} if c in fake.node_classes else {})
            if u.path == "/queue":
                return self._json(200, {"queue_running": [[0, p] for p in fake.running], "queue_pending": []})
            if u.path.startswith("/history/"):
                pid = u.path.split("/", 2)[2]
                if fake.pending_polls.get(pid, 0) > 0:
                    fake.pending_polls[pid] -= 1
                    return self._json(200, {})
                fake.running.discard(pid)
                return self._json(200, {pid: fake.history[pid]} if pid in fake.history else {})
            if u.path == "/view":
                q = {k: v[0] for k, v in parse_qs(u.query, keep_blank_values=True).items()}
                fake.view_requests.append(q)
                data = fake.view.get(q.get("filename"))
                if data is None:
                    return self._json(404, {})
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            self._json(404, {})

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            u = urlparse(self.path)
            if u.path == "/prompt":
                fake.posts.append(body)
                if fake.reject:
                    return self._json(400, fake.reject)
                fake.next_id += 1
                pid = f"p{fake.next_id}"
                fake.running.add(pid)
                if fake.on_queue:
                    fake.on_queue(pid, body)
                return self._json(200, {"prompt_id": pid, "number": fake.next_id, "node_errors": {}})
            if u.path == "/interrupt":
                fake.interrupts.append(body)
                return self._json(200, {})
            self._json(404, {})

    return H


@pytest.fixture
def server():
    fake = FakeComfy()
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), _handler(fake))
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    fake.base = f"http://127.0.0.1:{httpd.server_address[1]}"
    yield fake
    httpd.shutdown()
    httpd.server_close()


def test_queue_posts_the_graph_and_client_id_and_returns_prompt_id(server):
    graph = {"1": {"class_type": "SaveImage", "inputs": {}}}
    pid = ComfyClient(server.base).queue(graph, client_id="cf-test")
    assert pid == "p1"
    assert server.posts == [{"prompt": graph, "client_id": "cf-test"}]


def test_queue_raises_with_node_errors_on_http_400(server):
    server.reject = {
        "error": {"type": "prompt_outputs_failed_validation", "message": "Prompt outputs failed validation",
                  "details": "", "extra_info": {}},
        "node_errors": {"8": {"class_type": "KSampler",
                              "errors": [{"message": "Value not in list", "details": "sampler_name: 'bogus'"}]}},
    }
    with pytest.raises(ComfyError) as e:
        ComfyClient(server.base).queue({"8": {"class_type": "KSampler", "inputs": {}}})
    msg = str(e.value)
    assert "Prompt outputs failed validation" in msg
    assert "KSampler" in msg and "8" in msg
    assert "sampler_name: 'bogus'" in msg


def test_wait_polls_until_history_has_the_entry(server):
    c = ComfyClient(server.base)
    pid = c.queue({})
    server.pending_polls[pid] = 3
    server.finish(pid, outputs={"10": {"images": [{"filename": "a.png", "subfolder": "cf", "type": "output"}]}})
    entry = c.wait(pid, poll_s=0.01, max_wait_s=5)
    assert server.pending_polls[pid] == 0
    assert entry["status"]["status_str"] == "success"
    assert c.outputs(entry) == [{"filename": "a.png", "subfolder": "cf", "type": "output", "node": "10"}]


def test_wait_raises_with_the_execution_error_message_and_node(server):
    c = ComfyClient(server.base)
    pid = c.queue({})
    server.finish(pid, status="error", messages=[
        ["execution_start", {"prompt_id": pid}],
        ["execution_error", {"prompt_id": pid, "node_id": "8", "node_type": "KSampler",
                             "exception_message": "MPS backend out of memory", "exception_type": "RuntimeError",
                             "traceback": []}],
    ])
    with pytest.raises(ComfyError) as e:
        c.wait(pid, poll_s=0.01, max_wait_s=5)
    msg = str(e.value)
    assert "MPS backend out of memory" in msg and "KSampler" in msg and "8" in msg and pid in msg


def test_wait_times_out_and_names_the_prompt(server):
    c = ComfyClient(server.base)
    pid = c.queue({})
    server.pending_polls[pid] = 10_000
    with pytest.raises(ComfyError) as e:
        c.wait(pid, poll_s=0.01, max_wait_s=0.2)
    assert pid in str(e.value) and "timed out" in str(e.value)


def test_wait_fails_fast_on_an_unknown_prompt(server):
    with pytest.raises(ComfyError) as e:
        ComfyClient(server.base).wait("nope", poll_s=0.01, max_wait_s=5)
    assert "nope" in str(e.value) and "unknown" in str(e.value)


def test_download_writes_the_view_bytes_atomically(server, tmp_path):
    server.view["a.png"] = PNG
    dest = tmp_path / "sub" / "plate.png"
    out = ComfyClient(server.base).download({"filename": "a.png", "subfolder": "cf", "type": "output"}, dest)
    assert out == dest and dest.read_bytes() == PNG
    assert server.view_requests == [{"filename": "a.png", "subfolder": "cf", "type": "output"}]
    assert sorted(p.name for p in dest.parent.iterdir()) == ["plate.png"]


def test_download_of_a_missing_file_leaves_nothing_behind(server, tmp_path):
    dest = tmp_path / "plate.png"
    with pytest.raises(ComfyError) as e:
        ComfyClient(server.base).download({"filename": "gone.png", "subfolder": "", "type": "output"}, dest)
    assert "gone.png" in str(e.value)
    assert list(tmp_path.iterdir()) == []


def test_require_nodes_names_a_missing_class(server):
    c = ComfyClient(server.base)
    c.require_nodes(comfy.load_template(TEMPLATE))
    server.node_classes.discard("ModelSamplingAuraFlow")
    with pytest.raises(ComfyError) as e:
        c.require_nodes(comfy.load_template(TEMPLATE))
    assert "ModelSamplingAuraFlow" in str(e.value)


def test_interrupt_posts_the_prompt_id(server):
    c = ComfyClient(server.base)
    c.interrupt("p7")
    c.interrupt()
    assert server.interrupts == [{"prompt_id": "p7"}, {}]


def test_set_inputs_by_title_and_rejects_unknown_titles_and_inputs():
    wf = comfy.load_template(TEMPLATE)
    out = comfy.set_inputs(wf, {"cf:prompt": {"text": "a kitchen"}, "cf:sampler": {"seed": 1234, "steps": 6},
                                "cf:latent": {"width": 768, "height": 1344}})
    assert out["4"]["inputs"]["text"] == "a kitchen"
    assert out["4"]["inputs"]["clip"] == ["2", 0]
    assert (out["8"]["inputs"]["seed"], out["8"]["inputs"]["steps"]) == (1234, 6)
    assert (out["6"]["inputs"]["width"], out["6"]["inputs"]["height"]) == (768, 1344)
    assert wf["4"]["inputs"]["text"] == "" and wf["8"]["inputs"]["seed"] == 0
    with pytest.raises(ComfyError, match="cf:nope"):
        comfy.set_inputs(wf, {"cf:nope": {"text": "x"}})
    with pytest.raises(ComfyError, match="colour"):
        comfy.set_inputs(wf, {"cf:prompt": {"colour": "x"}})


def test_the_shipped_template_has_every_cf_title_and_the_z_image_loaders():
    wf = json.loads(TEMPLATE.read_text())
    by_title = {n["_meta"]["title"]: n for n in wf.values()}
    for t in ("cf:model", "cf:clip", "cf:vae", "cf:prompt", "cf:latent", "cf:sampler", "cf:save"):
        assert t in by_title
    assert by_title["cf:model"]["class_type"] == "UNETLoader"
    assert by_title["cf:model"]["inputs"]["unet_name"] == "z_image_turbo_bf16.safetensors"
    assert by_title["cf:clip"]["class_type"] == "CLIPLoader"
    assert by_title["cf:clip"]["inputs"] == {"clip_name": "qwen_3_4b.safetensors", "type": "lumina2",
                                             "device": "default"}
    assert by_title["cf:vae"]["inputs"]["vae_name"] == "ae.safetensors"
    aura = [n for n in wf.values() if n["class_type"] == "ModelSamplingAuraFlow"]
    assert len(aura) == 1 and aura[0]["inputs"]["shift"] == 3
    ks = by_title["cf:sampler"]
    assert ks["class_type"] == "KSampler"
    assert ks["inputs"]["model"] == [next(k for k, n in wf.items() if n is aura[0]), 0]
    assert (ks["inputs"]["steps"], ks["inputs"]["cfg"], ks["inputs"]["sampler_name"], ks["inputs"]["scheduler"],
            ks["inputs"]["denoise"]) == (8, 1, "res_multistep", "simple", 1)
    neg = wf[ks["inputs"]["negative"][0]]
    assert neg["class_type"] == "ConditioningZeroOut"
    assert by_title["cf:latent"]["class_type"] == "EmptySD3LatentImage"
    assert by_title["cf:save"]["class_type"] == "SaveImage"
    for node in wf.values():
        for v in node["inputs"].values():
            if isinstance(v, list):
                assert v[0] in wf


def _render_on_queue(server):
    def on_queue(pid, body):
        server.view[f"{pid}.png"] = PNG
        server.finish(pid, outputs={"10": {"images": [{"filename": f"{pid}.png", "subfolder": "cf",
                                                        "type": "output"}]}})
    server.on_queue = on_queue


def test_text_to_image_round_trip_writes_png_and_provenance(server, tmp_path):
    _render_on_queue(server)
    out = tmp_path / "plate.png"
    got = comfy.text_to_image(ComfyClient(server.base), prompt="flat paper-cut kitchen", seed=1234, out=out,
                              width=768, height=1344, steps=6)
    assert got == out and out.read_bytes() == PNG
    sent = server.posts[0]["prompt"]
    assert sent["4"]["inputs"]["text"] == "flat paper-cut kitchen"
    assert (sent["8"]["inputs"]["seed"], sent["8"]["inputs"]["steps"]) == (1234, 6)
    assert (sent["6"]["inputs"]["width"], sent["6"]["inputs"]["height"]) == (768, 1344)
    side = json.loads((tmp_path / "plate.png.provenance.json").read_text())
    assert side["schema"] == "cf-comfy-provenance/1"
    assert (side["prompt"], side["seed"], side["steps"], side["width"], side["height"]) == (
        "flat paper-cut kitchen", 1234, 6, 768, 1344)
    assert side["workflow"] == sent
    assert side["template"] == "tools/comfy/z_image_turbo_t2i.api.json"
    assert side["models"] == [
        {"folder": "diffusion_models", "file": "z_image_turbo_bf16.safetensors"},
        {"folder": "text_encoders", "file": "qwen_3_4b.safetensors"},
        {"folder": "vae", "file": "ae.safetensors"},
    ]
    assert side["comfyui"] == "0.36.0" and side["prompt_id"] == "p1" and side["created"]
    assert sorted(p.name for p in tmp_path.iterdir()) == ["plate.png", "plate.png.provenance.json"]


def test_text_to_image_without_provenance_writes_only_the_image(server, tmp_path):
    _render_on_queue(server)
    out = tmp_path / "plate.png"
    comfy.text_to_image(ComfyClient(server.base), prompt="x", seed=1, out=out, provenance=False)
    assert [p.name for p in tmp_path.iterdir()] == ["plate.png"]
    assert server.posts[0]["prompt"]["6"]["inputs"]["width"] == 1024


def test_check_models_reports_missing_files_with_sizes(tmp_path):
    (tmp_path / "models/vae").mkdir(parents=True)
    (tmp_path / "models/vae/ae.safetensors").write_bytes(b"\0" * 2_000_000)
    rows = comfy.check_models(tmp_path, comfy.load_template(TEMPLATE))
    assert rows == [
        {"folder": "diffusion_models", "file": "z_image_turbo_bf16.safetensors", "present": False, "size_gb": 12.31},
        {"folder": "text_encoders", "file": "qwen_3_4b.safetensors", "present": False, "size_gb": 8.04},
        {"folder": "vae", "file": "ae.safetensors", "present": True, "size_gb": 0.0},
    ]


def test_cli_models_lists_missing_files_and_the_total(tmp_path, capsys):
    assert comfy.main(["models", "--comfy-root", str(tmp_path)]) == 1
    text = capsys.readouterr().out
    for name in ("z_image_turbo_bf16.safetensors", "qwen_3_4b.safetensors", "ae.safetensors"):
        assert name in text
    assert "missing" in text and "20.7 GB" in text


def test_cli_status_reports_not_running_without_a_traceback(capsys):
    assert comfy.main(["status", "--base", "http://127.0.0.1:9"]) == 1
    captured = capsys.readouterr()
    assert "not running" in captured.out
    assert "Traceback" not in captured.out + captured.err


def test_cli_status_shows_version_queue_and_device(server, capsys):
    assert comfy.main(["status", "--base", server.base]) == 0
    text = capsys.readouterr().out
    assert "0.36.0" in text and "mps" in text and "queue 0" in text
