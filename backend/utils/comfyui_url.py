"""Where ComfyUI actually is.

The plugin manifest carries the default port, and an untracked
plugin.local.json next to it can override it (a Comfy Desktop install on
8000, say). Several backend clients had their own hardcoded ``:8188``, so the
override the docs recommend fixed some pages and not others. Every client
resolves through here instead.

Resolution order: ``GUAARDVARK_COMFYUI_URL`` (an explicit choice always wins),
the plugin's effective port, then the manifest default of 8188.

The host is ``localhost``, the same address the plugin manager probes for the
Running badge on the Plugins page. With two spellings of the loopback address
a ComfyUI listening on only one of them (IPv6-only, say) showed as Running on
one page and "isn't running" on the next.

WSL exception: when Guaardvark runs in WSL but ComfyUI runs on the Windows host,
``127.0.0.1`` is WSL's own loopback and never reaches it under WSL's default NAT
networking. The Windows adapter is the WSL default gateway, so when localhost
does not answer we try the gateway before giving up. Resolution happens per call
(not at import) because Guaardvark normally starts ComfyUI after its own boot,
and the gateway is stable only for the lifetime of the WSL session.
"""

from __future__ import annotations

import logging
import os
import socket
import time

logger = logging.getLogger(__name__)

DEFAULT_COMFYUI_PORT = 8188

# A short cache: health badges and several services probe in the same second.
_HOST_CACHE: dict[str, object] = {"at": 0.0, "host": ""}
_HOST_CACHE_TTL_S = 15.0
_WSL: bool | None = None


def _in_wsl() -> bool:
    global _WSL
    if _WSL is None:
        if os.environ.get("WSL_DISTRO_NAME"):
            _WSL = True
        else:
            try:
                with open("/proc/version", "r", encoding="utf-8", errors="replace") as f:
                    _WSL = "microsoft" in f.read().lower()
            except OSError:
                _WSL = False
    return _WSL


def wsl_host_ip() -> str | None:
    """The Windows-side address of the WSL host, or None outside a default route.

    /proc/net/route holds the default gateway as little-endian hex, and that
gateway is the vEthernet (WSL) adapter on the Windows side.
    """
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


def _answers(host: str, port: int, timeout: float = 0.35) -> bool:
    """True when something accepts a TCP connection. A refused connection is
    immediate, so this stays cheap when nothing is listening."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def comfyui_host(port: int | None = None) -> str:
    p = port or comfyui_port()
    if not _in_wsl():
        return "localhost"
    now = time.monotonic()
    cached = str(_HOST_CACHE["host"] or "")
    if cached and now - float(_HOST_CACHE["at"] or 0.0) < _HOST_CACHE_TTL_S:
        return cached
    host = "localhost"
    if not _answers("127.0.0.1", p):
        gateway = wsl_host_ip()
        if gateway and _answers(gateway, p):
            host = gateway
            logger.info("ComfyUI is on the Windows host; using %s:%s from WSL", gateway, p)
    _HOST_CACHE["at"] = now
    _HOST_CACHE["host"] = host
    return host


def comfyui_port() -> int:
    try:
        from backend.plugins.plugin_manager import get_plugin_manager

        info = get_plugin_manager().get_plugin_info("comfyui")
        port = int(info.get("port") or 0)
        if port > 0:
            return port
    except Exception as e:  # noqa: BLE001 - a missing plugin manager falls back to the default
        logger.debug("comfyui port lookup fell back to default: %s", e)
    return DEFAULT_COMFYUI_PORT


def get_comfyui_url(port: int | None = None) -> str:
    explicit = (os.environ.get("GUAARDVARK_COMFYUI_URL") or "").strip()
    if explicit:
        return explicit.rstrip("/")
    p = port or comfyui_port()
    return f"http://{comfyui_host(p)}:{p}"
