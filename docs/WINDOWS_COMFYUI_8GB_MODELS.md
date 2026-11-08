# Model inventory: 8GB tier (RX 6600M, gfx1032, 8.6GB)

Card: AMD Radeon RX 6600M, 8.6GB VRAM, ROCm 7.13 / torch 2.10, ComfyUI 0.18.1 on
Windows. Guaardvark runs in WSL. Model directory:
`C:\Users\ymmtny\Documents\comfyui-rocm-040726\models\` (77GB before this pass).

## What the registries demand vs 8GB

`backend/services/media_model_registry.py` (image) and
`backend/services/video_model_registry.py` (video) carry a measured
`vram_infer_mb`. Measured against 8.6GB:

| model | rated VRAM | fits 8.6GB? |
| --- | --- | --- |
| sdxl-legacy (`sdxl-legacy`) | 8000 | **yes** |
| qwen-image-21 | 9500 | no |
| wan22-5b / wan22-14b | 11000 | no |
| zimage-turbo | 11000 | no |
| flux-dev | 12000 | no |
| krea2-turbo | 14000 | no |
| ltx23-distilled-fp8 | 14000 | no |
| ltx25-distilled-int8 | 14000 | no |
| cogvideox-5b | 16000 | no |

**Only SDXL is rated to fit.** Every video entry is measured at >= 11GB, so on this
card video depends on ComfyUI offloading weights to system RAM.

That makes the launcher flags matter: `--disable-smart-memory` and
`--disable-pinned-memory` (present in the stock `comfyui-rocm.bat`) forbid exactly
the offload a >VRAM model needs. `comfyui-rocm-headless.bat` now omits them so a
10GB Wan checkpoint can run in 8.6GB of VRAM by paging through RAM.

## Already on disk before this pass

| directory | present |
| --- | --- |
| `checkpoints/` | animagineXL40_v4Opt (6.5G, SDXL), riMixPONYIllustrious (6.5G), japaneseStyleRealistic_v20 (2.3G), dreamCreationVirtual3D (2.3G), v1-5-pruned-emaonly-fp16 (2.0G), _animaOfficial_preview3Base (3.9G) |
| `diffusion_models/` | z_image_turbo_bf16 (12G), z_image_turbo_fp8_e4m3fn (5.8G), anima-preview2/3 (3.9G each) |
| `text_encoders/` | qwen_3_4b (7.5G), Qwen3.5-4B-Q4_K_M.gguf (2.6G), qwen_3_06b_base (1.2G) |
| `vae/` | ae.safetensors (320M), vae-ft-mse-840000 (320M), qwen_image_vae (243M) |
| `loras/` | 7 z-image / anima LoRAs |
| `controlnet/` | SD1.5 openpose + scribble, depth_anything_v2_vits |
| `unet/` | **empty** |
| `clip/` | **empty** |
| `upscale_models/` | **empty** |

Two consequences:

- **Image works on SDXL today.** `sdxl-legacy` is the one rated-for-8GB family and
  five SDXL-family checkpoints are already resident.
- **Flux is entirely unavailable.** `comfyui_image_generator.py` defaults to
  `unet_name=flux1-schnell-Q8_0.gguf` with `clip/t5xxl_fp8_e4m3fn.safetensors` and
  `clip/clip_l.safetensors`; `unet/` and `clip/` are both empty. Its Q8_0 default is
  also ~12GB and would not fit this card even once downloaded.
- **Upscaling had no weights at all**, so the upscale path could not run.

## Downloaded in this pass

| file | target dir | size | why |
| --- | --- | --- | --- |
| `RealESRGAN_x2.pth` | `upscale_models/` | 64M | `upscale` path had zero weights |
| `RealESRGAN_x4.pth` | `upscale_models/` | 64M | 4x option |
| `umt5_xxl_fp8_e4m3fn_scaled.safetensors` | `text_encoders/` | 6.4G | Wan 2.2 text encoder |
| `wan2.2_vae.safetensors` | `vae/` | ~1.4G | Wan 2.2 VAE |
| `wan2.2_ti2v_5B_fp16.safetensors` | `diffusion_models/` | ~10G | smallest video model Guaardvark supports by registry (`wan22-5b`, rated 11000MB) |

Total added: ~18GB, inside the ~50GB allowance.

## Deliberately not downloaded

| model | reason |
| --- | --- |
| Flux `flux1-schnell-Q8_0.gguf` | ~12GB, exceeds 8.6GB; the default in `comfyui_image_generator.py`. A Q4_K_S quant (~6.8GB) plus the 4.9GB T5 would still exceed the card and need the same offload SDXL avoids. |
| `flux1-kontext-dev-Q6_K.gguf` | rated 14000MB, same problem |
| LTX 2.3 / 2.5 22B distilled | single transformer file far larger than the card; `vram_mb` 14000 with no smaller variant in the registry |
| CogVideoX-5b | 16000MB |
| z_image_turbo fp8 | already present (5.8G) but rated 11000MB |
