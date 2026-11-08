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

## Cross-boundary paths

ComfyUI writes images and clips into the **Windows** `output/` directory, while
Guaardvark reads `COMFYUI_OUTPUT_DIR` from the WSL side. Either point Guaardvark at
the `/mnt/c/...` path of the Windows output directory, or configure a shared
directory. Inputs have the mirror-image problem for `input/`.
