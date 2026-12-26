"""Tool view, confirmations and damaged copy dialog of the app-managed yt-dlp."""

import threading
from datetime import date, timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock

import pytest

from youtube_smart_downloader.app import App
from youtube_smart_downloader.core import PLAYER_CHALLENGE_HINT
from youtube_smart_downloader.managed_yt_dlp import ManagedYtDlp, Release
from youtube_smart_downloader.tool_updates import PinState, UpdateState
from youtube_smart_downloader.tools import (
    SPECS,
    YT_DLP,
    Origin,
    Recovery,
    ToolCopy,
    ToolManager,
    ToolStatus,
)
from youtube_smart_downloader.tools_view import (
    MANAGED_NOTICE,
    NIGHTLY_WARNING,
    RepairActions,
    ToolsContent,
    ToolsWindow,
    advanced_details,
    age_notice,
    repair_options,
    tool_notices,
)
from youtube_smart_downloader.yt_dlp_source import UNREADABLE, Source

STABLE = Release("stable", "2026.12.12")
NIGHTLY = Release("nightly", "2026.12.18.232715")
NEWER = Release("stable", "2026.12.19")
MANAGED = Source("managed", "stable", STABLE.version)
WINGET_COPY = ToolCopy("/synthetic/winget/yt-dlp", "winget", "2026.10.26")
DAMAGED = ToolStatus(YT_DLP, "/managed", error="The copy is missing", source=MANAGED)


def mocked(value: object) -> Mock:
    """Give access to the mock that replaces a part of a real object."""
    assert isinstance(value, Mock)
    return value


def status_of(
    version: str = STABLE.version, origin: Origin = "managed", **kwargs: Any
) -> ToolStatus:
    chosen = Source("managed", "stable", version) if origin == "managed" else Source()
    return ToolStatus(YT_DLP, "/synthetic/yt-dlp", version, source=chosen, **kwargs)


@pytest.mark.parametrize(
    "days,suffix,warns",
    [
        (90, "", False),
        (91, "", True),
        (91, ".232715", True),
        (90, ".232715", False),
        (-5, "", False),
    ],
)
def test_age_warning(days: int, suffix: str, warns: bool) -> None:
    today = date(2026, 12, 20)
    version = (today - timedelta(days=days)).strftime("%Y.%m.%d") + suffix
    assert bool(age_notice(status_of(version), today)) is warns
    assert age_notice(status_of(version, origin="other"), today) == ""


def test_invalid_version_date_gives_no_age_warning() -> None:
    assert age_notice(status_of("2026.99.99"), date(2026, 12, 20)) == ""


def test_old_copy_is_announced_in_the_tools_window() -> None:
    assert "Try latest" in tool_notices([status_of("2020.01.01")], UpdateState())[0]


def test_managed_copy_explains_that_winget_updates_the_other_one() -> None:
    status = status_of(date.today().strftime("%Y.%m.%d"), other_copies=(WINGET_COPY,))
    assert tool_notices([status], UpdateState()) == [MANAGED_NOTICE]
    assert "Origin: Downloaded by this app" in advanced_details([status], UpdateState())


def test_damaged_copy_is_explained_without_paths() -> None:
    (notice,) = tool_notices([DAMAGED], UpdateState())
    assert "Downloads are blocked" in notice and "/managed" not in notice


def test_winget_is_preselected_with_its_version() -> None:
    actions = RepairActions(Mock(), Mock(), Mock())
    previous = status_of("2026.01.01", origin="other")
    state = UpdateState(recovery=Recovery(WINGET_COPY, previous))
    options = repair_options(DAMAGED, state, actions)
    assert options[0].label == "Use the winget copy (version 2026.10.26)"
    assert [option.preselected for option in options] == [True, False, False]
    for option in options:
        option.run()
    mocked(actions.use_winget).assert_called_once_with()
    mocked(actions.reinstall).assert_called_once_with(MANAGED)
    mocked(actions.go_back).assert_called_once_with()


def test_nothing_is_preselected_without_winget() -> None:
    options = repair_options(DAMAGED, UpdateState(), RepairActions(Mock(), Mock(), Mock()))
    assert len(options) == 1 and not options[0].preselected
    assert STABLE.version in options[0].label


def refresh(content: ToolsContent) -> Mock:
    """Refresh a tool window made of stand-ins."""
    window = Mock()
    ToolsWindow.refresh(window, content)
    return window


def button_state(button: Any) -> str:
    state = button.configure.call_args.kwargs["state"]
    assert isinstance(state, str)
    return state


@pytest.mark.parametrize(
    "content,latest,back",
    [
        (ToolsContent([], UpdateState(previous=Source())), "disabled", "disabled"),
        (ToolsContent([status_of()], UpdateState()), "normal", "disabled"),
        (ToolsContent([status_of()], UpdateState(previous=Source())), "normal", "normal"),
        (ToolsContent([status_of()], UpdateState(previous=Source()), True), "disabled", "disabled"),
    ],
)
def test_actions_need_idle_tools_and_something_to_go_back_to(
    content: ToolsContent, latest: str, back: str
) -> None:
    window = refresh(content)
    assert button_state(window.latest_button) == latest
    assert button_state(window.back_button) == back
    window.repair_button.pack.assert_not_called()


def test_tools_window_keeps_the_alternatives_to_a_damaged_copy() -> None:
    refresh(ToolsContent([DAMAGED], UpdateState())).repair_button.pack.assert_called_once()


def test_tools_window_shows_the_result_and_the_version_in_use() -> None:
    window = refresh(ToolsContent([status_of()], UpdateState(), result="The operation failed"))
    text = window.result.configure.call_args.kwargs["text"]
    assert text == "The operation failed\nIn use: yt-dlp 2026.12.12, downloaded by this app."


@pytest.fixture
def app(monkeypatch: pytest.MonkeyPatch) -> Any:
    dialog, box = Mock(), Mock()
    monkeypatch.setattr("youtube_smart_downloader.app.DamagedCopyDialog", dialog)
    monkeypatch.setattr("youtube_smart_downloader.app.messagebox", box)
    result: Any = SimpleNamespace(
        closing=False,
        worker=None,
        tools_ready=True,
        tool_statuses=[status_of()],
        update_state=UpdateState(),
        status_label=Mock(),
        install_button=Mock(),
        _damage_dialog=None,
        _notice_shown=False,
        _busy=False,
        _tool_result="",
        _log=Mock(),
        _close=Mock(),
        _set_busy=Mock(),
        _begin_tool_check=Mock(),
        _refresh_tools_window=Mock(),
        _install_release=Mock(),
        _install_missing=Mock(),
        _try_latest=Mock(),
        _reinstall=Mock(),
        _go_back=Mock(),
        dialog=dialog,
        box=box,
    )
    result._set_tool_statuses = lambda *args: App._set_tool_statuses(result, *args)
    result._show_damage_dialog = lambda: App._show_damage_dialog(result)
    return result


def test_active_version_is_not_downloaded_again(app: Any) -> None:
    App._confirm_release(app, STABLE)
    app.box.askyesno.assert_not_called()
    app._install_release.assert_not_called()
    assert "already have the latest" in app.box.showinfo.call_args.args[1]


@pytest.mark.parametrize("release", [NEWER, NIGHTLY])
@pytest.mark.parametrize("accept", [True, False])
def test_download_needs_confirmation_of_channel_version_and_source(
    app: Any, release: Release, accept: bool
) -> None:
    app.box.askyesno.return_value = accept
    App._confirm_release(app, release)
    text = app.box.askyesno.call_args.args[1]
    assert release.version in text and f"github.com/{release.repository}" in text
    assert f"Channel: {release.channel.title()}" in text
    assert (NIGHTLY_WARNING in text) is (release.channel == "nightly")
    assert app._install_release.called is accept


def test_damaged_copy_blocks_downloads_and_opens_the_dialog_once(app: Any) -> None:
    others = [ToolStatus(spec, "/tool", "1.0") for spec in SPECS[1:]]
    App._tools_local(app, [DAMAGED, *others], UpdateState())
    assert not app.tools_ready
    app.dialog.assert_called_once()
    # It is not handled as a missing tool, which would offer winget or exit.
    app.box.askyesno.assert_not_called()
    app._close.assert_not_called()
    App._show_damage_dialog(app)
    app.dialog.assert_called_once()


def test_closed_dialog_changes_nothing_and_can_be_opened_again(app: Any) -> None:
    App._tools_local(app, [DAMAGED], UpdateState())
    app._damage_dialog.winfo_exists.return_value = False
    assert not app.tools_ready
    app._begin_tool_check.assert_not_called()
    App._show_damage_dialog(app)
    assert app.dialog.call_count == 2


def test_other_missing_tools_are_offered_without_the_damaged_copy(app: Any) -> None:
    App._tools_local(app, [DAMAGED, ToolStatus(SPECS[3], error="Not found")], UpdateState())
    text = app.box.askyesno.call_args.args[1]
    assert "deno" in text and DAMAGED.error not in text
    app.dialog.assert_not_called()


def test_reinstall_uses_the_same_version_or_asks_when_it_is_unknown(app: Any) -> None:
    App._reinstall(app, MANAGED)
    app._install_release.assert_called_once_with(STABLE)
    App._reinstall(app, UNREADABLE.chosen)
    app._try_latest.assert_called_once_with("stable")


def test_go_back_reports_version_and_origin(app: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    previous = status_of("2026.01.01", origin="other")
    monkeypatch.setattr(ManagedYtDlp, "go_back", lambda self: previous)
    app._run_maintenance = Mock()
    app._change_yt_dlp = lambda operation: App._change_yt_dlp(app, operation)
    App._go_back(app)
    operation, event = app._run_maintenance.call_args.args
    assert event == "source_changed"
    App._source_changed(app, operation(ToolManager(threading.Event()), Mock()))
    text = app.box.showinfo.call_args.args[1]
    assert text == "Now using yt-dlp 2026.01.01, another copy installed on this computer."
    # The window does not name the replaced copy while the tools are checked again.
    assert app.tool_statuses == [previous]
    app._begin_tool_check.assert_called_once_with()


def test_managed_copy_is_a_normal_state_after_discovery(app: Any) -> None:
    App._tools_updates(app, [status_of()], UpdateState(PinState()))
    text = app.status_label.configure.call_args.kwargs["text"]
    assert "downloaded by this app" in text


def test_extractor_hint_mentions_try_latest() -> None:
    assert "Try latest" in PLAYER_CHALLENGE_HINT and "Update tools" in PLAYER_CHALLENGE_HINT
