"""Maintenance through winget, which every build has disabled, with a fake winget."""

import json
import queue
import threading
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock

import pytest

from youtube_smart_downloader.app import App
from youtube_smart_downloader.processes import Cancelled, ProcessRunner
from youtube_smart_downloader.tool_source import Source
from youtube_smart_downloader.tool_updates import UpdateErrors
from youtube_smart_downloader.tools import SPECS, YT_DLP, ToolManager, ToolStatus
from youtube_smart_downloader.winget import (
    WINGET_MAINTENANCE,
    WingetMaintenance,
    parse_winget_row,
)

# Only Windows has winget.
pytestmark = pytest.mark.usefixtures("windows")


@pytest.fixture
def manager(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> WingetMaintenance:
    monkeypatch.setattr("youtube_smart_downloader.winget.windows_supported", lambda: True)
    monkeypatch.setattr("youtube_smart_downloader.winget.shutil.which", lambda name: name + ".exe")
    return WingetMaintenance(
        ToolManager(threading.Event()),
        tmp_path / "updates.json",
        UpdateErrors(tmp_path / "errors.json"),
    )


def test_builds_are_distributed_with_winget_maintenance_disabled() -> None:
    assert not WINGET_MAINTENANCE


def installed(tmp_path: Path) -> list[ToolStatus]:
    return [
        ToolStatus(
            spec,
            path=str(
                tmp_path
                / "Microsoft/WinGet/Packages"
                / (spec.package + "_source")
                / (spec.name + ".exe")
            ),
            version="1.0",
        )
        for spec in SPECS
    ]


@pytest.mark.parametrize(
    "output,expected",
    [
        (
            "Name Id Version Available Source\n"
            "Tool   yt-dlp.yt-dlp   2026.01.01   2026.10.26   winget",
            ("2026.01.01", "2026.10.26"),
        ),
        ("Nombre Id Version Origen\nTool yt-dlp.yt-dlp 2026.10.26 winget", ("2026.10.26", None)),
        ("Tool yt-dlp.yt-dlp Unknown 2026.10.26 winget", None),
        ("Tool yt-dlp.yt-dlp-other 1.0 2.0 winget", None),
        ("No installed package found", None),
        (
            "Name   Id            Version\n------------------------\n"
            "yt-dlp yt-dlp.yt-dlp 2026.10.26",
            ("2026.10.26", None),
        ),
        ("yt-dlp yt-dlp.yt-dlp 2026.01.01 2026.10.26", ("2026.01.01", "2026.10.26")),
        ("Tool yt-dlp.yt-dlp 1.0 not-winget", None),
        ("\x1b[32mTool yt-dlp.yt-dlp 1.0 2.0 winget\x1b[0m", ("1.0", "2.0")),
    ],
)
def test_update_parser_is_conservative_and_independent_of_headers(
    output: str, expected: Any
) -> None:
    assert parse_winget_row(output, "yt-dlp.yt-dlp") == expected


def test_update_checks_only_three_packages_and_reuses_valid_cache(
    manager: WingetMaintenance, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    run = Mock(
        side_effect=lambda command, **kwargs: (
            f"Tool {command[command.index('--id') + 1]} 1.0 2.0 winget"
        )
    )
    monkeypatch.setattr(manager.runner, "run", run)
    statuses = installed(tmp_path)
    first = manager.check_updates(statuses)
    assert all(s.update == "available" and s.available_version == "2.0" for s in first)
    assert run.call_count == 3  # ffmpeg and ffprobe share a package.
    second = manager.check_updates(statuses)
    assert second == first and run.call_count == 3
    assert all("upgrade" not in call.args[0] for call in run.call_args_list)
    # A changed executable invalidates the cache.
    manager.check_updates([replace(statuses[0], version="1.1"), *statuses[1:]])
    assert run.call_count == 6


def test_up_to_date_tools_need_no_update_action(
    manager: WingetMaintenance, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(
        manager.runner,
        "run",
        lambda command, **kwargs: f"Tool {command[command.index('--id') + 1]} 1.0 winget",
    )
    statuses = manager.check_updates(installed(tmp_path))
    assert all(s.usable and s.update == "current" for s in statuses)


@pytest.mark.parametrize(
    "failure", [RuntimeError("offline"), TimeoutError("slow"), OSError("unavailable")]
)
def test_query_failure_allows_working_tools_and_is_not_cached_as_current(
    manager: WingetMaintenance, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, failure: Exception
) -> None:
    run = Mock(side_effect=failure)
    monkeypatch.setattr(manager.runner, "run", run)
    statuses = manager.check_updates(installed(tmp_path))
    assert all(s.usable and s.update == "unknown" for s in statuses)
    assert not manager.cache_path.exists()


def test_manual_executables_are_not_claimed_to_be_up_to_date(
    manager: WingetMaintenance, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = Mock()
    monkeypatch.setattr(manager.runner, "run", run)
    statuses = manager.check_updates(
        [ToolStatus(SPECS[0], path="C:/manual/yt-dlp.exe", version="2026.10.26")]
    )
    assert statuses[0].usable and statuses[0].update == "unknown"
    run.assert_not_called()


def test_missing_winget_does_not_block_installed_tools(
    manager: WingetMaintenance, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr("youtube_smart_downloader.winget.shutil.which", lambda name: None)
    statuses = manager.check_updates(installed(tmp_path))
    assert all(s.usable and s.update == "unknown" for s in statuses)


@pytest.mark.parametrize("content", ["not json", "[]", '{"fingerprint": []}', '{"time": null}'])
def test_invalid_update_cache_is_ignored(
    manager: WingetMaintenance, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, content: str
) -> None:
    manager.cache_path.write_text(content)
    monkeypatch.setattr(
        manager.runner,
        "run",
        lambda command, **kwargs: f"Tool {command[command.index('--id') + 1]} 1.0 winget",
    )
    assert all(s.update == "current" for s in manager.check_updates(installed(tmp_path)))


def test_expired_cache_is_refreshed(
    manager: WingetMaintenance, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    run = Mock(
        side_effect=lambda command, **kwargs: (
            f"Tool {command[command.index('--id') + 1]} 1.0 winget"
        )
    )
    monkeypatch.setattr(manager.runner, "run", run)
    statuses = installed(tmp_path)
    manager.check_updates(statuses)
    cache = json.loads(manager.cache_path.read_text())
    cache["time"] -= manager.CACHE_SECONDS + 1
    manager.cache_path.write_text(json.dumps(cache))
    manager.check_updates(statuses)
    assert run.call_count == 6


def test_installation_is_scoped_and_deduplicates_ffmpeg_package(
    manager: WingetMaintenance, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = Mock(return_value="")
    monkeypatch.setattr(manager.runner, "run", run)
    statuses = [ToolStatus(spec, error="missing") for spec in SPECS]
    manager.install_missing(statuses, Mock())
    assert run.call_count == 3
    assert all(call.args[0][1] == "install" for call in run.call_args_list)
    assert all("--all" not in call.args[0] for call in run.call_args_list)


def test_maintenance_can_be_cancelled_before_spawning(
    manager: WingetMaintenance, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    run = Mock()
    monkeypatch.setattr(manager.runner, "run", run)
    manager.runner.cancel_event.set()
    with pytest.raises(Cancelled):
        manager.check_updates(installed(tmp_path))
    with pytest.raises(Cancelled):
        manager.install_missing([ToolStatus(SPECS[0])], Mock())
    run.assert_not_called()


def test_installation_leaves_damaged_managed_copies_to_the_user(
    manager: WingetMaintenance, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = Mock()
    monkeypatch.setattr(manager, "run_winget", run)
    source = Source("managed", "stable", "2026.12.12")
    damaged = ToolStatus(YT_DLP, "/managed", error="damaged", source=source)
    manager.install_missing([damaged, ToolStatus(SPECS[3], error="Not found")], Mock())
    assert [call.args[1] for call in run.call_args_list] == ["DenoLand.Deno"]


@pytest.mark.parametrize("enabled", [False, True])
def test_startup_only_runs_winget_when_its_maintenance_is_enabled(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, enabled: bool
) -> None:
    """A computer whose tools were installed by winget."""
    versions = {
        "yt-dlp": "2026.12.12",
        "ffmpeg": "ffmpeg version 9.1",
        "ffprobe": "ffprobe version 9.1",
        "deno": "deno 2.9.10",
    }
    paths = {}
    for spec in SPECS:
        path = tmp_path / f"WinGet/Packages/{spec.package}_Source" / spec.name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
        paths[spec.name] = str(path)
    commands: list[list[str]] = []

    def run(self: ProcessRunner, command: list[str], **kwargs: Any) -> str:
        commands.append(command)
        return versions.get(Path(command[0]).name, "")

    monkeypatch.setattr(ProcessRunner, "run", run)
    monkeypatch.setattr("shutil.which", lambda name, **kwargs: paths.get(name, name))
    monkeypatch.setattr("youtube_smart_downloader.winget.windows_supported", lambda: True)
    monkeypatch.setattr("youtube_smart_downloader.app.WINGET_MAINTENANCE", enabled)
    app: Any = SimpleNamespace(
        closing=False, check_worker=None, status_label=Mock(), events=queue.Queue()
    )
    App._begin_tool_check(app)
    app.check_worker.join()
    events = [app.events.get() for _ in range(app.events.qsize())]
    assert [event[0] for event in events] == [
        "tools_local",
        "impersonation_targets",
        "tools_updates",
    ]
    _, statuses, state = events[-1]
    assert all(status.usable and status.origin == "winget" for status in statuses)
    assert any(command[0] == "winget" for command in commands) is enabled
    assert (state.pins is not None) is enabled
