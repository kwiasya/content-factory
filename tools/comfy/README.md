# ComfyUI workflows for the cartoon engine

`cf.toon.comfy` drives a local ComfyUI over HTTP (stdlib only) and fills the API-format workflow templates in this folder.

## Start ComfyUI

ComfyUI lives in `/Users/madvil2/Projects/ComfyUI` (v0.36.0, with a local MPS patch in `comfy/ldm/modules/attention.py`; leave it alone). Start it with Resolve idle (36 GB is shared), and stop it when the job is done:

```sh
cd /Users/madvil2/Projects/ComfyUI
venv312/bin/python main.py --listen 127.0.0.1 --port 8188 --use-pytorch-cross-attention --fp16-vae
```

Then, from the repo:

```sh
python -m cf.toon.comfy status                       # reachable or not, version, queue length, device
python -m cf.toon.comfy models                       # required files, present or missing (no download)
python -m cf.toon.comfy t2i --prompt "…" --seed 1234 --out plate.png [--width 1024 --height 1024 --steps 8 --no-provenance]
```

## Models

Z-Image Turbo from `Comfy-Org/Z-Image-Turbo` on Hugging Face, files under `split_files/`, into ComfyUI's `models/`:

| Set | Files (→ `models/` folder) | Size |
|---|---|---|
| **bf16 (used)** | `diffusion_models/z_image_turbo_bf16.safetensors` 12.31 GB, `text_encoders/qwen_3_4b.safetensors` 8.04 GB, `vae/ae.safetensors` 0.34 GB | **20.7 GB** |
| int8 + fp8 (smaller, unverified on MPS) | `z_image_turbo_int8_convrot.safetensors` 6.20 GB, `qwen_3_4b_fp8_mixed.safetensors` 5.63 GB, `ae.safetensors` 0.34 GB | 12.2 GB |

Peak memory with bf16 is about 12.3 GB for the model plus the text encoder while encoding.

## Template convention

Templates are ComfyUI **API format** (`{node_id: {class_type, inputs, _meta}}`), built by hand from the UI templates. Nodes the code fills carry a `_meta.title` starting with `cf:`; `set_inputs` addresses them by that title and rejects unknown titles and inputs.

`z_image_turbo_t2i.api.json`: `cf:model` (UNETLoader), `cf:clip` (CLIPLoader, type `lumina2`), `cf:vae` (VAELoader), `cf:prompt` (CLIPTextEncode `text`), `cf:latent` (EmptySD3LatentImage `width`, `height`), `cf:sampler` (KSampler `seed`, `steps`; cfg 1, `res_multistep`, `simple`, after ModelSamplingAuraFlow shift 3), `cf:save` (SaveImage). The negative is a ConditioningZeroOut of the prompt.

`require_nodes` checks every `class_type` against `/object_info`, so a node renamed by a ComfyUI update fails before anything is queued.

## Provenance

`t2i` writes `<out>.provenance.json` next to the image unless `--no-provenance` is given. Nothing checks it; it is for reproducing an image. A failed write is a note on stderr, never a failed image.

```json
{"schema": "cf-comfy-provenance/1", "prompt": "…", "seed": 1234, "steps": 8, "width": 1024, "height": 1024,
 "template": "tools/comfy/z_image_turbo_t2i.api.json", "workflow": {"…": "the exact submitted API graph"},
 "models": [{"folder": "diffusion_models", "file": "z_image_turbo_bf16.safetensors"}, "…"],
 "comfyui": "0.36.0", "prompt_id": "…", "created": "2026-11-12T12:00:00+00:00"}
```

## Licence follow-up

Licences are not checked in this test version. Before anything is published: a licence Asset manifest (`cf-assetmanifest/1`) and a credits check over every art, font, voice, SFX and music file.
