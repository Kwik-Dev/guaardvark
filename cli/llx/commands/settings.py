"""Settings commands — get, set, list.

One upstream-`cli/` edit is deliberate here: `list` used to carry a hand-kept list of
seven keys, which is exactly the inconsistency it had (it omitted keys `get` accepted,
and listed `rag_debug`, which has no route). The list now comes from the backend's
`GET /api/settings`, which is also where `settable` is decided, so the CLI cannot drift.
"""

import typer
from llx.client import get_client, LlxConnectionError, LlxError
from llx.global_opts import get_global_json, get_global_server
from llx import output

settings_app = typer.Typer(help="Application settings", no_args_is_help=True)

# name -> (field the server reads and returns for it, kind[, route]). A setting
# lives at /api/settings/<name> unless a route is named, and several name their
# field differently from the route, so the field is declared beside the name.
# Network Access and its sub-options share one route.
NETWORK_ACCESS_ROUTE = "network_access"
SETTINGS: dict[str, tuple[str, ...]] = {
    "network_access": ("mode", "choice"),
    "web_search": ("web_search", "bool", NETWORK_ACCESS_ROUTE),
    "model_code_network": ("model_code_network", "bool", NETWORK_ACCESS_ROUTE),
    "trust_local_network": ("trust_local_network", "bool", NETWORK_ACCESS_ROUTE),
    "chat_thinking_default": ("chat_thinking_default", "bool"),
    "plan_mode_default": ("plan_mode_default", "bool"),
    "rules_enabled": ("rules_enabled", "bool"),
    "behavior_learning": ("behavior_learning_enabled", "bool"),
    "confine_tool_paths": ("confine_tool_paths", "bool"),
    "job_priority": ("job_priority_enabled", "bool"),
    "advanced_debug": ("advanced_debug", "bool"),
    "llm_debug": ("llm_debug", "bool"),
    "music_directory": ("music_directory", "text"),
}

# Accepted by `settings get|set`, not listed: the older name of web search,
# which reads whether web search may run now (Network Access set to Internet
# and Web search on) and writes the Web search switch.
ALIASES: dict[str, tuple[str, ...]] = {
    "web_access": ("allow_web_search", "bool"),
}

CHOICES: dict[str, tuple[str, ...]] = {
    "network_access": ("off", "local", "internet"),
}

_TRUE = {"true", "on", "yes", "1"}
_FALSE = {"false", "off", "no", "0"}


def _spec(key: str) -> tuple[str, str, str]:
    """(field, kind, route) of a setting; an undeclared name is its own route and field."""
    spec = SETTINGS.get(key) or ALIASES.get(key) or (key, "")
    return spec[0], spec[1], spec[2] if len(spec) > 2 else key


def _read(client, key: str):
    """One setting's value: the declared field, else a lone field unwrapped."""
    field, _kind, route = _spec(key)
    data = client.get(f"/api/settings/{route}")
    val = data.get("data", data)
    if isinstance(val, dict):
        if field in val:
            return val[field]
        if len(val) == 1:
            return next(iter(val.values()))
    return val


def _shown(value) -> str:
    if isinstance(value, bool):
        return "on" if value else "off"
    return "(not set)" if value in (None, "") else str(value)


def _fetch_settings(client) -> dict:
    """The backend's canonical settings payload: {settings, settable, descriptions}."""
    data = client.get("/api/settings")
    payload = data.get("data", data)
    return payload if isinstance(payload, dict) else {}


@settings_app.command("list")
def settings_list(
    server: str = typer.Option(None, "--server", "-s", help="Override server URL"),
    json_out: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """Show all settings."""
    server = server or get_global_server()
    json_out = json_out or get_global_json()
    output.set_json_mode(json_out)
    try:
        client = get_client(server)
        payload = _fetch_settings(client)
        settings = payload.get("settings", {})
        settable = payload.get("settable", {})

        if json_out or output.is_pipe():
            output.print_json(
                {"status": "success", "data": {"settings": settings, "settable": settable}}
            )
            return

        # Studio-only keys are marked, so `list` says which keys `set` will accept.
        rows = {}
        for key, val in settings.items():
            label = key if settable.get(key, True) else f"{key} (studio-only)"
            rows[label] = str(val)
        output.print_kv(rows, title="Settings")
    except LlxConnectionError as e:
        output.print_error(str(e), code="CONNECTION_ERROR")
        raise typer.Exit(1)
    except LlxError as e:
        raise output.fail(e)


@settings_app.command("get")
def settings_get(
    key: str = typer.Argument(..., help="Setting name (see: guaardvark settings list)"),
    server: str = typer.Option(None, "--server", "-s", help="Override server URL"),
    json_out: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """Get a setting value."""
    server = server or get_global_server()
    json_out = json_out or get_global_json()
    output.set_json_mode(json_out)
    try:
        client = get_client(server)
        result = _read(client, key)
        if json_out or output.is_pipe():
            output.print_json({"status": "success", "data": {key: result}})
        else:
            output.print_kv({key: _shown(result) if not isinstance(result, dict) else str(result)})
    except LlxError as e:
        raise output.fail(e)


@settings_app.command("set")
def settings_set(
    key: str = typer.Argument(..., help="Setting name (see: guaardvark settings list)"),
    value: str = typer.Argument(..., help="New value; on/off for a switch"),
    server: str = typer.Option(None, "--server", "-s", help="Override server URL"),
    json_out: bool = typer.Option(False, "--json", "-j", help="Output as JSON"),
):
    """Set a setting value."""
    server = server or get_global_server()
    json_out = json_out or get_global_json()
    output.set_json_mode(json_out)
    field, kind, route = _spec(key)
    parsed: str | bool | int = value
    if kind == "choice":
        allowed = CHOICES.get(key, ())
        parsed = value.lower()
        if parsed not in allowed:
            output.print_error(f"{key} is one of {', '.join(allowed)}; '{value}' is not.", code="USAGE")
            raise typer.Exit(output.EXIT_USAGE)
    elif kind == "bool":
        if value.lower() in _TRUE:
            parsed = True
        elif value.lower() in _FALSE:
            parsed = False
        else:
            output.print_error(f"{key} is on or off; '{value}' is neither.", code="USAGE")
            raise typer.Exit(output.EXIT_USAGE)
    elif kind != "text":
        if value.lower() in ("true", "false"):
            parsed = value.lower() == "true"
        elif value.isdigit():
            parsed = int(value)
    try:
        client = get_client(server)

        # Read the canonical list first: it says which keys the CLI may set, and it is
        # the only guard in front of a composite setting (the typed routes accept the
        # Studio's own shape). If it cannot be read, refuse rather than post blindly.
        try:
            settable = _fetch_settings(client).get("settable", {})
        except LlxError as e:
            output.print_error(
                f"Could not read the settings list to check '{key}': {e}", code="API_ERROR"
            )
            raise typer.Exit(1)
        if settable.get(key) is False:
            output.print_error(
                f"'{key}' is a composite setting set in the Studio; the CLI cannot set it.",
                code="STUDIO_ONLY",
            )
            raise typer.Exit(1)

        data = client.post(f"/api/settings/{route}", json={field: parsed})
        saved = data.get("data", data)
        # Report what the server stored, not what was asked for.
        if isinstance(saved, dict) and field in saved:
            parsed = saved[field]
        if json_out or output.is_pipe():
            output.print_json({"status": "success", "data": {key: parsed}})
        else:
            output.print_success(f"{key} is now {_shown(parsed)}")
    except LlxError as e:
        raise output.fail(e)
