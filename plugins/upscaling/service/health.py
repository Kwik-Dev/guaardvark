"""Health and GPU status reporting."""
import logging
import torch
from typing import Any, Dict, Optional

logger = logging.getLogger("upscaling.health")


def get_gpu_info() -> Dict[str, Any]:
    """Return GPU name, total VRAM, and used VRAM.

    Without a CUDA device the payload still names what the service runs on, so the
    Studio can say "Metal (MPS)" or "CPU" instead of implying there is no GPU at
    all: on Apple Silicon the model runs on Metal.
    """
    if not torch.cuda.is_available():
        from service.model_manager import select_device

        return {"available": False, "device": select_device()}

    props = torch.cuda.get_device_properties(0)
    free, total = torch.cuda.mem_get_info(0)
    used = total - free
    return {
        "available": True,
        "name": props.name,
        "vram_total_mb": round(total / (1024 * 1024)),
        "vram_used_mb": round(used / (1024 * 1024)),
        "vram_free_mb": round(free / (1024 * 1024)),
        "compute_capability": f"{props.major}.{props.minor}",
        "bf16_supported": torch.cuda.is_bf16_supported(),
    }


def get_health_status(
    model_loaded: Optional[str],
    active_jobs: int,
    compile_enabled: bool,
) -> Dict[str, Any]:
    """Build health response dict."""
    gpu = get_gpu_info()
    # Metal is a real accelerator: before this, an Apple Silicon box reported
    # "degraded" (and gpu "N/A") while it was in fact running on the GPU.
    device = gpu.get("device") or ("cuda" if gpu.get("available") else "cpu")
    accelerated = device in ("cuda", "mps")
    status = "healthy" if accelerated else "degraded"
    return {
        "status": status,
        "device": device,
        "gpu": gpu.get("name") or {"mps": "Metal (MPS)", "cpu": "CPU"}.get(device, "N/A"),
        "vram_total_mb": gpu.get("vram_total_mb", 0),
        "vram_used_mb": gpu.get("vram_used_mb", 0),
        "model_loaded": model_loaded,
        "active_jobs": active_jobs,
        "compile_enabled": compile_enabled,
    }
