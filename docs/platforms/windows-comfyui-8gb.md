# Running Guaardvark against a Windows ComfyUI on an 8GB GPU

This documents the verified setup for the `cloud-plus-win` line: Guaardvark runs in
WSL, ComfyUI runs natively on Windows beside the same GPU, and generation has to fit
an 8GB card.

## Topology

```
+-----------------------------+        +------------------------------+
| WSL2 (Ubuntu 22.04)         |        | Windows 11                   |
|   Guaardvark backend        |  HTTP  |   ComfyUI (ROCm)             |
|   http://172.17.112.1:8188  |------->|   --listen 0.0.0.0 --port 8188|
+-----------------------------+        +------------------------------+
```

## Do not use localhost

WSL is in default NAT mode here, so `127.0.0.1` inside WSL is WSL's own loopback and
does **not** reach a Windows-hosted ComfyUI. Measured with a throwaway listener bound
to `0.0.0.0:8188` on Windows:

| Target from WSL        | Result             |
| ---------------------- | ------------------ |
| `127.0.0.1:8188`       | refused            |
| `172.17.112.1:8188`    | works              |
| `10.255.255.254:8188`  | fails              |

`172.17.112.1` is the WSL default gateway, i.e. the Windows vEthernet (WSL) adapter.
It is **not stable across WSL restarts**, so resolve it dynamically rather than
hard-coding it:

```bash
COMFY_HOST=$(ip route | awk '/^default/{print $3; exit}')
export GUAARDVARK_COMFYUI_URL="http://${COMFY_HOST}:8188"
```

ComfyUI must be started with `--listen 0.0.0.0` (or the adapter IP) for this to work.
ComfyUI's default `--listen 127.0.0.1` is unreachable from WSL.

### Why mirrored networking is not used

`C:\Users\<user>\.wslconfig` has `networkingMode=mirrored`, but it sits **above** the
`[wsl2]` section header, where WSL ignores it. Everything must therefore be placed
under `[wsl2]`:

```ini
[wsl2]
memory=16GB
swap=4GB
networkingMode=mirrored
```

With mirrored mode actually active, `localhost:8188` works in both directions and
`--listen 127.0.0.1` is enough — but it requires `wsl --shutdown`. Until then, use the
host IP above.

## Headless ComfyUI launcher

`comfyui-rocm-headless.bat` mirrors the normal ROCm launcher but adds:

- `--disable-auto-launch` so no browser window opens
- `--listen %COMFY_LISTEN%` / `--port %COMFY_PORT%` (default `0.0.0.0:8188`)
- log file per run under `logs\comfyui-<timestamp>.log`
- no trailing `pause`, so it exits instead of hanging on a keypress
- pass-through of extra arguments (`%*`)

## 8GB VRAM tier

The card is an RX 6600M (gfx1032, RDNA2, 8.6GB). Guaardvark's registries
(`backend/services/video_model_registry.py`, `media_model_registry.py`) carry
per-model VRAM requirements and `tier_defaults` per VRAM class, so the 8GB class has
to be selected rather than left to default to a 16GB-class preset.

Consequences for model choice:

- fp8 / GGUF-quantized weights only; a 12GB bf16 checkpoint will not fit.
- Use the turbo/low-step presets for video; full-step 16GB presets OOM.
- RDNA1/2 must avoid the Flash and MemEff SDP backends (`TORCH_BACKENDS_CUDA_*`
  overrides in the launcher) and uses `--use-quad-cross-attention`.

## Verified: image generation on 8GB

First working image path on this card, with no download needed. Z-Image Turbo is the
only family whose weights are all on disk, and its fp8 UNET (5.8GB) fits where the
default 12GB bf16 does not:

```bash
export GUAARDVARK_ZIMAGE_USE_COMFYUI=1
export GUAARDVARK_ZIMAGE_UNET=z_image_turbo_fp8_e4m3fn.safetensors
```

The offline Diffusers pipeline is the default for Z-Image (`stills_pipeline
.zimage_via_comfyui_enabled()`), so without the first variable the backend never asks
ComfyUI at all. The second replaces the 12GB bf16 default.

Measured: 768x768, 8 steps, cfg 1.0 -> 651,683-byte PNG in **156.2s**, no OOM, no
`--disable-smart-memory` needed. Note that SDXL looks like the natural 8GB choice (it
is the only family rated <=8000MB) but its branch in `comfyui_image_generator.py`
loads through `DiffusersLoader` against `models/diffusers/sdxl-base-1.0`, which is
empty on this install — the five SDXL `.safetensors` checkpoints in `checkpoints/` are
not reachable from that path.

## Cross-boundary paths

ComfyUI writes images and clips into the **Windows** `output/` directory, while
Guaardvark reads `COMFYUI_OUTPUT_DIR` from the WSL side. Either point Guaardvark at
the `/mnt/c/...` path of the Windows output directory, or configure a shared
directory. Inputs have the mirror-image problem for `input/`.

## Verified: voice generation (CPU, no GPU needed)

Both engines available here synthesize on the CPU, independently of the Windows GPU:

| engine | how | artifact | measured |
| --- | --- | --- | --- |
| Piper 1.7.0 (Guaardvark `voice_api.py`'s own engine, voice `amy`) | `python -m piper --model en_US-amy-medium.onnx` | `/tmp/voice_test.wav` | pcm_s16le, 22050 Hz, mono, 75,264 samples = **3.41s**, 150,572 bytes |
| Kokoro 0.9.4 (`hexgrad/Kokoro-82M`, voice `af_heart`) | `KPipeline(lang_code='a')` | `/tmp/voice_kokoro.wav` | pcm_s16le, 24000 Hz, mono, 79,200 samples = **3.30s**, 158,444 bytes |

`ffprobe` and `soxi` are not installed on this box, so validation used PyAV for the
container/codec/sample-rate and soundfile for the sample count (audio *frames* are not
samples — counting frames gives a meaningless duration).

Voice model files belong in `backend/tools/voice/piper-models/` (that path is what
`.gitignore` covers at lines 200-201); `voice_api.py`'s relative `tools/voice/...`
string resolves under the backend directory, not the repo root.

### Voice: verified through the product route

The table above shows the engines in isolation. The route that actually matters is
Guaardvark's own, and it was exercised end to end:

```
POST /api/voice/narrate  {"script": "...", "engine": "piper", "voice": "amy"}
-> 200 {"engine":"piper-tts","filename":"narration_20261108_132933.wav",
        "duration_seconds":3.39,"sections":1}
```

- artifact: `data/outputs/narrations/narration_20261108_132933.wav`, 149,548 bytes
- `ffmpeg -i`: `Duration 00:00:03.39`, `pcm_s16le, 22050 Hz, mono`
- `GET /api/voice/audio/narration_20261108_132933.wav` -> 200, 149,548 bytes
- Piper model resolved by `voice_api._installed_piper_voice` at
  `backend/tools/voice/piper-models/en_US-amy-medium.onnx`

`ffprobe`/`soxi` are absent here; the bundled imageio-ffmpeg binary plus PyAV were
used instead.

### Upscale: verified through the feature

The plugin now hands stills to ComfyUI when one is reachable, so the product path
uses the Windows GPU instead of tiling on the GPU-less WSL host (which hung: 890s
at 768px, 300s twice at 256px, no output).

- `plugins/upscaling/service/comfyui_backend.py` (new) - uploads the still to
  ComfyUI, runs `UpscaleModelLoader` + `ImageUpscaleWithModel`, fetches the result
  via `/view`, resizes for non-native scales, returns `None` on any failure.
- `plugins/upscaling/service/app.py` - hooks both `/upscale/image` and
  `/upscale/image/upload` (the latter is what `/api/upscaling` calls), falling back
  to the local torch engine on miss.

Verified through `POST /api/upscaling/upscale/image` (multipart upload), asserting
the engine rather than assuming it:

| Check | Result |
| --- | --- |
| Response | 200 `{"success":true,"output_file":"img_8gb_zimage_37582118_upscaled.png"}` |
| Artifact | `data/outputs/upscaling/output/images/img_8gb_zimage_37582118_upscaled.png`, 2,409,700 B |
| Dimensions | 1536x1536 = exactly 2x of 768x768 |
| Served | `GET /api/upscaling/output/image/<file>` -> 200, 2,409,700 B |
| Engine (service log) | `uploaded image upscaled via comfyui:RealESRGAN_x2.pth@http://172.17.112.1:8188`, same second as the response |
| Engine (in the PNG) | tEXt `prompt` carries ComfyUI's graph: `LoadImage` -> `UpscaleModelLoader(model_name=RealESRGAN_x2.pth)` -> `ImageUpscaleWithModel` -> `SaveImage(filename_prefix=gv_upscale_api)` |
| Timing | ~6s, versus 890s on the CPU engine |

A fallback to the local engine would be a failed verification, not a pass; the
graph embedded in the PNG is what rules it out.

### `plugins/upscaling/scripts/start.sh`

That script sourced `backend/venv/bin/activate`, which this conda-created venv does
not have, so `set -e` exited immediately and the service could only be started by
hand. It now falls back to putting `backend/venv/bin` on `PATH`.

## Verification matrix (final)

One row per feature, each verified through Guaardvark's own route.

| Feature | Route | Artifact / measurement |
| --- | --- | --- |
| ComfyUI reachability | `get_comfyui_url()` + `probe_comfyui` + plugin manager | resolves `172.17.112.1:8188`; plugin reports `running`; `/system_stats` = ComfyUI 0.18.1, torch 2.10.0+rocm7.13, RX 6600M 8.57GB |
| Image | `ComfyUIImageGenerator.generate_image` | 768x768 PNG, 651,683 B, 156.2s, 0 OOM |
| Video | `ComfyUIVideoGenerator.generate_video` | wan22-5b, 512x512, 25 frames h264 mp4, 236,420 B, 930.7s, 0 OOM |
| Voice | `POST /api/voice/narrate` | `data/outputs/narrations/narration_20261108_132933.wav`, 149,548 B, pcm_s16le 22050 Hz mono, 3.39s, served 200 by `/api/voice/audio/` |
| Upscale | `POST /api/upscaling/upscale/image` | `img_8gb_zimage_37582118_upscaled.png`, 2,409,700 B, 1536x1536, engine `comfyui:RealESRGAN_x2.pth` |
| Music | none | deferred by operator decision - 11.92GB download, 9.20GB encoder vs a 7.98GB card, `min_vram_gb 12`, `MiniMaxMusic3` nodes absent at ComfyUI 0.18.1 |

### Two hazards found while building the upscale path

1. `object_info` types the model list as `["COMBO", {"options": [...]}]`; indexing
   `[0]` yields the string `"COMBO"`, so iterating it sends `model_name: "C"`.
2. Importing `backend.utils.comfyui_url` from inside the plugin builds the backend's
   plugin manager *in the plugin process*, and its boot pass kills whatever holds a
   plugin port - it killed its own service (PID 163705) and flipped ComfyUI's
   status. The plugin resolver is therefore self-contained.
