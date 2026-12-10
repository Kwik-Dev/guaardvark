"""Contracts between shared command catalog and slash router."""

from typer.main import get_command

from llx.command_catalog import COMMAND_TREE
from llx.commands._fork import registry as fork_registry
from llx.slash import SlashRouter


def _make_router() -> SlashRouter:
    return SlashRouter(
        {
            "server": "http://localhost:5002",
            "session_id": "test-session",
            "message_count": 0,
            "agent_mode": False,
        }
    )


# Catalogued upstream for a command whose REPL app has not landed yet: the
# catalog lists `bridge` (clip bridge: make/list/status/stop/delete) and the
# router has no app to register. Kept as an explicit, shrink-only list so a new
# catalog entry still fails here rather than sliding in unnoticed.
_CATALOG_WITHOUT_A_REPL_APP = {"bridge"}


def test_catalog_commands_are_registered_in_router():
    router = _make_router()
    names = set(router.get_command_names())
    catalog = set(COMMAND_TREE.keys()) - _CATALOG_WITHOUT_A_REPL_APP
    assert names == catalog, (
        f"only in catalog: {sorted(catalog - names)}; "
        f"only in router: {sorted(names - catalog)}"
    )
    assert "quality" in names
    assert "imagine" in names
    assert "recipes" in names
    assert "music-video" in names
    assert "film-crew" in names
    # Fork groups are REPL commands too (llx/commands/_fork/registry.py).
    assert "cast" in names
    assert "websearch" in names
    assert COMMAND_TREE["cast"] and COMMAND_TREE["cast"] == sorted(COMMAND_TREE["cast"])
    # Fork extensions of upstream groups: completion and /help must list them, so the
    # catalog equals the app's real subcommands (a missing OR a dead entry fails). Driven
    # from the registry, so a future extension group is pinned too.
    extended = dict(fork_registry.extended_groups())
    assert extended, "no fork extension declares EXTENDS"
    for group, app in extended.items():
        subs = COMMAND_TREE[group]
        assert set(subs) == set(get_command(app).commands), group
        assert len(subs) == len(set(subs)), f"{group}: duplicate subcommand"
    # The upstream workflow order is kept as a prefix, not re-sorted.
    for group, upstream_prefix in [
        ("film-crew", ["list", "create", "status", "delete"]),
        ("music-video", ["list", "create", "status", "cancel", "delete"]),
        ("audio", ["tts", "play", "music", "sfx", "voices"]),
    ]:
        assert COMMAND_TREE[group][: len(upstream_prefix)] == upstream_prefix, group
    assert "approve-storyboard" in COMMAND_TREE["film-crew"]
    assert "transcribe" in COMMAND_TREE["audio"]
    assert "cuts" in COMMAND_TREE["music-video"]


def test_router_subapp_dispatch_does_not_mutate_sys_argv():
    import sys
    from unittest.mock import MagicMock, patch

    router = _make_router()
    original = list(sys.argv)
    with patch("typer.main.get_command") as mock_get_command:
        mock_get_command.return_value = MagicMock()
        router.dispatch("/models list")
        mock_get_command.assert_called_once()
    assert sys.argv == original


def test_router_quality_subapp_dispatches():
    from unittest.mock import MagicMock, patch

    router = _make_router()
    with patch("typer.main.get_command") as mock_get_command:
        click_cmd = MagicMock()
        mock_get_command.return_value = click_cmd
        router.dispatch("/quality scorecard --json")
        mock_get_command.assert_called_once()
        click_cmd.assert_called_once()
        assert click_cmd.call_args.kwargs["args"] == ["scorecard", "--json"]


def test_router_fork_subapp_dispatches():
    """A fork group routes through the same sub-app path as an upstream one."""
    from unittest.mock import MagicMock, patch

    router = _make_router()
    with patch("typer.main.get_command") as mock_get_command:
        click_cmd = MagicMock()
        mock_get_command.return_value = click_cmd
        router.dispatch("/cast list")
        mock_get_command.assert_called_once()
        click_cmd.assert_called_once()
        assert click_cmd.call_args.kwargs["args"] == ["list"]
        assert click_cmd.call_args.kwargs["prog_name"] == "guaardvark cast"
