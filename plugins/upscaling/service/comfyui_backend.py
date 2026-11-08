"""Upscale through a remote ComfyUI instead of local torch.

The plugin's own engine tiles Real-ESRGAN through torch on the service host. When
Guaardvark runs in WSL and ComfyUI runs on the Windows host, that host has no GPU:
the service either crawls on CPU or hangs for many minutes at realistic sizes.

So when a ComfyUI is reachable, hand the work to it. The image is uploaded over
HTTP (ComfyUI reads its own filesystem, so a WSL path is meaningless to it) and the
result is fetched back through /view, which keeps this working without knowing
where ComfyUI's output directory is mounted.
"""

from __future__ import annotations

import logging
import os
import time
import uuid

logger = logging.getLogger(__name__)


def _gateway_ip() -> str | None:
    """The WSL host's address: the default gateway in /proc/net/route."""
    try:
        with open("/proc/net/route", "r", encoding="utf-8") as f:
            for line in f.readlines()[1:]:
                fields = line.split()
                if len(fields) < 3 or fields[1] != "00000000":
                    continue
                raw = fields[2].zfill(8)
                return ".".join(str(int(raw[i : i + 2], 16)) for i in (6, 4, 2, 0))
    except OSError:
        return None
    return None


def _in_wsl() -> bool:
    try:
        with open("/proc/version", "r", encoding="utf-8", errors="replace") as f:
            return "microsoft" in f.read().lower()
    except OSError:
        return False


def _comfyui_base() -> str | None:
    """Base URL of a reachable ComfyUI, or None.

    Deliberately self-contained. Importing backend.utils.comfyui_url here would
    construct the backend's plugin manager inside this process, and its boot
    pass kills whatever holds a plugin port — including this very service on
    8202 (observed: it killed its own PID) and ComfyUI's status.
    """
    import os

    explicit = (os.environ.get("GUAARDVARK_COMFYUI_URL") or "").strip()
    if explicit:
        return explicit.rstrip("/")

    port = os.environ.get("COMFYUI_PORT", "8188")
    candidates = [f"http://127.0.0.1:{port}"]
    if _in_wsl():
        gateway = _gateway_ip()
        if gateway:
            candidates.append(f"http://{gateway}:{port}")

    import requests

    for base in candidates:
        try:
            if requests.get(f"{base}/system_stats", timeout=4).status_code == 200:
                return base
        except requests.RequestException:
            continue
    return None


def _model_choices(payload) -> list[str]:
    """Upscale model names out of an ``object_info`` input spec.

    ComfyUI 0.18 returns ``["COMBO", {"multiselect": False, "options": [...]}]``;
    older builds returned ``[["a.pth", ...], {...}]``. Accept both, and never
    iterate the spec itself — that yields characters ("C" from a Windows path).
    """
    if not isinstance(payload, list) or not payload:
        return []
    for item in payload:
        if isinstance(item, dict):
            options = item.get("options")
            if isinstance(options, list):
                return [str(o) for o in options]
        elif isinstance(item, list):
            if item and all(isinstance(o, str) for o in item):
                return [str(o) for o in item]
    return []


def _pick_model(base: str, scale: int) -> str | None:
    """An installed upscale model whose native scale matches ``scale`` if possible."""
    import requests

    try:
        info = requests.get(f"{base}/object_info/UpscaleModelLoader", timeout=10).json()
        choices = _model_choices(info["UpscaleModelLoader"]["input"]["required"]["model_name"])
    except Exception as e:  # noqa: BLE001
        logger.debug("could not list ComfyUI upscale models: %s", e)
        return None
    if not choices:
        return None
    want = "x2" if int(scale) == 2 else "x4"
    for name in choices:
        if want in name.lower():
            return name
    return choices[0]


def comfyui_available() -> bool:
    base = _comfyui_base()
    if not base:
        return False
    import requests

    try:
        return requests.get(f"{base}/system_stats", timeout=4).status_code == 200
    except requests.RequestException:
        return False


def upscale_via_comfyui(input_path: str, output_path: str, scale: float, timeout_s: int = 600) -> str | None:
    """Upscale ``input_path`` on ComfyUI and write ``output_path``.

    Returns the engine label on success, None when ComfyUI cannot be used (the
    caller then falls back to the local torch path).
    """
    import requests

    base = _comfyui_base()
    if not base:
        return None
    native = 4 if float(scale or 0) >= 4 else 2
    model_name = _pick_model(base, native)
    if not model_name:
        logger.info("ComfyUI reachable at %s but has no upscale models installed", base)
        return None

    try:
        with open(input_path, "rb") as fh:
            up = requests.post(
                f"{base}/upload/image",
                files={"image": (os.path.basename(input_path), fh, "application/octet-stream")},
                data={"overwrite": "true", "type": "input"},
                timeout=120,
            )
        up.raise_for_status()
        meta = up.json()
        name = meta.get("name")
        sub = meta.get("subfolder") or ""
        if not name:
            return None
        image_ref = f"{sub}/{name}" if sub else name

        graph = {
            "1": {"class_type": "LoadImage", "inputs": {"image": image_ref}},
            "2": {"class_type": "UpscaleModelLoader", "inputs": {"model_name": model_name}},
            "3": {
                "class_type": "ImageUpscaleWithModel",
                "inputs": {"upscale_model": ["2", 0], "image": ["1", 0]},
            },
            "4": {
                "class_type": "SaveImage",
                "inputs": {"images": ["3", 0], "filename_prefix": "gv_upscale_api"},
            },
        }
        q = requests.post(
            f"{base}/prompt", json={"prompt": graph, "client_id": uuid.uuid4().hex}, timeout=60
        )
        if q.status_code != 200:
            logger.warning("ComfyUI rejected the upscale graph: %s", q.text[:300])
            return None
        prompt_id = q.json()["prompt_id"]

        images = []
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            hist = requests.get(f"{base}/history/{prompt_id}", timeout=30).json()
            if prompt_id in hist:
                for node in hist[prompt_id].get("outputs", {}).values():
                    images += node.get("images", [])
                break
            time.sleep(1.5)
        if not images:
            logger.warning("ComfyUI upscale produced no output within %ss", timeout_s)
            return None

        first = images[0]
        view = requests.get(
            f"{base}/view",
            params={
                "filename": first["filename"],
                "subfolder": first.get("subfolder") or "",
                "type": first.get("type") or "output",
            },
            timeout=180,
        )
        view.raise_for_status()
        payload = view.content
        if not payload:
            return None

        # A non-native scale (e.g. 3x) still needs the final resize to be exact.
        if float(scale or 0) and abs(float(scale) - native) > 0.01:
            import io

            from PIL import Image as _Image

            im = _Image.open(io.BytesIO(payload))
            target = (int(im.width * float(scale) / native), int(im.height * float(scale) / native))
            im.resize(target, _Image.LANCZOS).save(output_path)
        else:
            with open(output_path, "wb") as fh:
                fh.write(payload)
        return f"comfyui:{model_name}@{base}"
    except Exception as e:  # noqa: BLE001 - fall back to the local engine
        logger.warning("ComfyUI upscale failed (%s); using the local engine", e)
        return None
