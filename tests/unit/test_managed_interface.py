"""Tool view, offers, confirmations and damaged copy dialog of the app-managed tools."""

import queue
import threading
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock

import pytest

from youtube_smart_downloader import platforms
from youtube_smart_downloader.app import App
from youtube_smart_downloader.core import PLAYER_CHALLENGE_HINT
from youtube_smart_downloader.managed_tools import ManagedTool, ToolChanges
from youtube_smart_downloader.tool_releases import Release
from youtube_smart_downloader.tool_source import (
    DENO_DISTRIBUTION,
    FFMPEG_DISTRIBUTION,
    UNREADABLE,
    YT_DLP_DISTRIBUTION,
    Source,
)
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

NOW = datetime.now(UTC)
OLD = {"published": NOW - timedelta(days=5), "size": 23_000_000}
STABLE = Release("stable", "2026.12.12", **OLD)  # type: ignore[arg-type]
NIGHTLY = Release("nightly", "2026.12.18.232715", **OLD)  # type: ignore[arg-type]
NEWER = Release("stable", "2026.12.19", **OLD)  # type: ignore[arg-type]
FFMPEG = Release(
    "stable",
    "n9.1-7-gb19b76de55",
    FFMPEG_DISTRIBUTION,
    "autobuild-2026-11-30-12-45",
    NOW - timedelta(hours=5),
    94_000_000,
)
EVERY = (YT_DLP_DISTRIBUTION, FFMPEG_DISTRIBUTION, DENO_DISTRIBUTION)
MANAGED = Source("managed", "stable", STABLE.version)
WINGET_COPY = ToolCopy("/synthetic/winget/yt-dlp", "winget", "2026.10.26")
WINGET = ToolStatus(YT_DLP, "/synthetic/winget/yt-dlp", "2026.10.26", source=Source("winget"))
DAMAGED = ToolStatus(YT_DLP, "/managed", error="The copy is missing", source=MANAGED)


NO_STATE = UpdateState()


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
    assert tool_notices([status], UpdateState(PinState())) == [MANAGED_NOTICE]
    # Nothing in this app updates the winget copy while that maintenance is disabled.
    assert tool_notices([status], UpdateState()) == ["Nothing needs your attention."]
    assert "Origin: Downloaded by this app" in advanced_details([status], UpdateState())


def test_damaged_copy_is_explained_without_paths() -> None:
    (notice,) = tool_notices([DAMAGED], UpdateState())
    assert "Downloads are blocked" in notice and "/managed" not in notice


def test_winget_is_preselected_with_its_version() -> None:
    actions = RepairActions(Mock(), Mock())
    previous = status_of("2026.01.01", origin="other")
    state = UpdateState(recovery=Recovery(WINGET, (previous,)))
    options = repair_options(DAMAGED, state, actions)
    assert options[0].label == "Use the winget copy (version 2026.10.26)"
    assert [option.preselected for option in options] == [True, False, False]
    for option in options:
        option.run()
    assert [call.args for call in mocked(actions.use).call_args_list] == [
        (YT_DLP_DISTRIBUTION, Source("winget")),
        (YT_DLP_DISTRIBUTION, Source()),
    ]
    mocked(actions.reinstall).assert_called_once_with(YT_DLP_DISTRIBUTION, MANAGED)


def test_nothing_is_preselected_without_winget() -> None:
    options = repair_options(DAMAGED, UpdateState(), RepairActions(Mock(), Mock()))
    assert len(options) == 1 and not options[0].preselected
    assert STABLE.version in options[0].label


def refresh(content: ToolsContent) -> Mock:
    """Refresh a tool window made of stand-ins."""
    window = Mock(rows={distribution: Mock() for distribution in EVERY})
    ToolsWindow.refresh(window, content)
    return window


def button_state(button: Any) -> str:
    state = button.configure.call_args.kwargs["state"]
    assert isinstance(state, str)
    return state


@pytest.mark.parametrize(
    "content,latest,back",
    [
        (ToolsContent([status_of()], UpdateState()), "normal", "disabled"),
        (
            ToolsContent([status_of()], UpdateState(previous=(YT_DLP_DISTRIBUTION,))),
            "normal",
            "normal",
        ),
        (
            ToolsContent([status_of()], UpdateState(previous=(YT_DLP_DISTRIBUTION,)), True),
            "disabled",
            "disabled",
        ),
    ],
)
def test_actions_need_idle_tools_and_something_to_go_back_to(
    content: ToolsContent, latest: str, back: str
) -> None:
    window = refresh(content)
    assert button_state(window.rows[YT_DLP_DISTRIBUTION].latest) == latest
    assert button_state(window.rows[YT_DLP_DISTRIBUTION].back) == back
    window.repair_button.pack.assert_not_called()


def test_tools_window_keeps_the_alternatives_to_a_damaged_copy() -> None:
    refresh(ToolsContent([DAMAGED], UpdateState())).repair_button.pack.assert_called_once()


def test_tools_window_shows_the_result_and_the_version_in_use() -> None:
    window = refresh(ToolsContent([status_of()], UpdateState(), result="The operation failed"))
    assert window.result.configure.call_args.kwargs["text"] == "The operation failed"
    label = window.rows[YT_DLP_DISTRIBUTION].label
    assert label.configure.call_args.kwargs["text"] == "yt-dlp 2026.12.12, downloaded by this app"


def test_actions_are_shown_only_when_the_tools_need_them() -> None:
    missing = ToolStatus(SPECS[3], error="Not found")
    window = refresh(ToolsContent([status_of(), missing], UpdateState()))
    window.install_button.pack.assert_called_once()
    window.switch_button.pack.assert_not_called()
    window = refresh(ToolsContent([status_of(origin="other")], UpdateState()))
    window.install_button.pack.assert_not_called()
    window.switch_button.pack.assert_called_once()
    window = refresh(ToolsContent([status_of()], UpdateState()))
    window.action_row.pack.assert_not_called()


def test_user_is_told_which_tools_are_not_updated() -> None:
    external = [ToolStatus(spec, "/tool", "1.0") for spec in SPECS[1:]]
    (notice,) = tool_notices([status_of(date.today().strftime("%Y.%m.%d")), *external], NO_STATE)
    assert "copies of FFmpeg and Deno that it did not download" in notice


def test_advanced_details_include_every_tool() -> None:
    external = [ToolStatus(spec, f"/path/{spec.name}", "1.0") for spec in SPECS[1:]]
    text = advanced_details([status_of(other_copies=(WINGET_COPY,)), *external], NO_STATE)
    for name in ("yt-dlp", "ffmpeg", "ffprobe", "deno"):
        assert f"{name} in use" in text
    assert "Another copy of yt-dlp" in text and "Pinned" not in text


@pytest.fixture
def app(monkeypatch: pytest.MonkeyPatch, windows: None) -> Any:
    """The application with the releases of Windows, because each system has its own ones."""
    dialog, box = Mock(), Mock()
    monkeypatch.setattr("youtube_smart_downloader.app.DamagedCopyDialog", dialog)
    monkeypatch.setattr("youtube_smart_downloader.app.messagebox", box)
    monkeypatch.setattr(platforms, "can_download_tools", lambda: True)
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
        _notice_pending=False,
        _offer_pending=False,
        _install_offered=False,
        _update_notice=None,
        managed_tools_offered=False,
        events=queue.Queue(),
        grab_current=lambda: None,
        _new_release=None,
        _application_wait_until=0.0,
        _updating_application=lambda: False,
        _save=Mock(),
        _busy=False,
        _tool_result="",
        _log=Mock(),
        _close=Mock(),
        _set_busy=Mock(),
        _begin_tool_check=Mock(),
        _refresh_tools_window=Mock(),
        _install=Mock(),
        _request_install=Mock(),
        _use_source=Mock(),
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
    App._confirm_latest(app, STABLE)
    app.box.askyesno.assert_not_called()
    app._install.assert_not_called()
    assert "already have the latest" in app.box.showinfo.call_args.args[1]


@pytest.mark.parametrize("release", [NEWER, NIGHTLY])
@pytest.mark.parametrize("accept", [True, False])
def test_download_needs_confirmation_of_channel_version_and_source(
    app: Any, release: Release, accept: bool
) -> None:
    app.box.askyesno.return_value = accept
    App._confirm_latest(app, release)
    text = app.box.askyesno.call_args.args[1]
    assert release.version in text and f"github.com/{release.repository}" in text
    assert f"Channel: {release.channel.title()}" in text
    assert (NIGHTLY_WARNING in text) is (release.channel == "nightly")
    assert app._install.called is accept


def test_recent_release_warns_with_its_age(app: Any) -> None:
    App._confirm_latest(app, FFMPEG)
    text = app.box.askyesno.call_args.args[1]
    assert "9.1 (2026-11-30)" in text and "about 94 MB" in text
    assert "public for only 5 hours" in text and "waits 3 days" in text
    App._confirm_latest(app, NEWER)
    assert "public for only" not in app.box.askyesno.call_args.args[1]


def test_same_build_of_ffmpeg_is_recognized_despite_its_date(app: Any) -> None:
    app.tool_statuses = [ToolStatus(SPECS[1], "/ffmpeg", FFMPEG.version + "-20261130")]
    App._confirm_latest(app, FFMPEG)
    app.box.askyesno.assert_not_called()


def test_installed_ffmpeg_of_macos_is_not_downloaded_again(
    app: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(platforms, "system", lambda: "macos")
    app.tool_statuses = [ToolStatus(SPECS[1], "/ffmpeg", "9.1-jauderho/ffmpeg4apple")]
    App._confirm_latest(app, Release("stable", "9.1", FFMPEG_DISTRIBUTION, **OLD))  # type: ignore[arg-type]
    app.box.askyesno.assert_not_called()
    assert "already have the latest version: FFmpeg 9.1." in app.box.showinfo.call_args.args[1]
    App._confirm_latest(app, Release("stable", "9.2", FFMPEG_DISTRIBUTION, **OLD))  # type: ignore[arg-type]
    app.box.askyesno.assert_called_once()


@pytest.mark.parametrize("accept", [True, False])
def test_missing_tools_are_listed_before_downloading_them(app: Any, accept: bool) -> None:
    app.box.askyesno.return_value = accept
    app.tool_statuses = [ToolStatus(spec, error="Not found") for spec in SPECS]
    App._confirm_install(app, [STABLE, FFMPEG])
    text = app.box.askyesno.call_args.args[1]
    assert "missing" in text and "yt-dlp 2026.12.12 (about 23 MB)" in text
    assert "FFmpeg 9.1 (2026-11-30) (about 94 MB)\ngithub.com/FFmpeg-Builds/FFmpeg-Builds" in text
    assert app._install.called is accept
    app._close.assert_not_called()


def test_missing_tools_are_offered_once_and_stay_accessible(app: Any) -> None:
    missing = [ToolStatus(spec, error="Not found") for spec in SPECS[1:3]]
    for _ in range(2):
        App._tools_local(app, missing, UpdateState())
    app._request_install.assert_called_once_with([FFMPEG_DISTRIBUTION])
    button = app.install_button.configure.call_args.kwargs
    assert button["text"] == "Download tools"
    button["command"]()
    assert app._request_install.call_count == 2


@pytest.fixture
def no_downloads(app: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """A computer for which the tools are not published."""
    monkeypatch.setattr(platforms, "can_download_tools", lambda: False)


def test_missing_tool_is_explained_on_a_computer_without_downloads(
    app: Any, no_downloads: None
) -> None:
    app._request_install = lambda distributions: App._request_install(app, distributions)
    found = [status_of(origin="other"), ToolStatus(SPECS[2], error="Not found")]
    App._tools_local(app, found, UpdateState())
    assert not app.tools_ready
    text = app.box.showerror.call_args.args[1]
    assert "cannot download ffprobe for this computer" in text and "restart the app" in text
    assert text in tool_notices(found, UpdateState())
    app.install_button.pack.assert_not_called()
    window = refresh(ToolsContent(found, UpdateState()))
    window.action_row.pack.assert_not_called()


def test_working_copies_are_enough_on_a_computer_without_downloads(
    app: Any, no_downloads: None
) -> None:
    found = [ToolStatus(spec, "/tool", "1.0") for spec in SPECS]
    App._tools_local(app, found, UpdateState())
    App._tools_updates(app, found, UpdateState())
    assert app.tools_ready and not app._offer_pending
    window = refresh(ToolsContent(found, UpdateState()))
    window.switch_button.pack.assert_not_called()
    assert {button_state(row.latest) for row in window.rows.values()} == {"disabled"}


def test_damaged_copy_is_not_downloaded_again_without_downloads(no_downloads: None) -> None:
    actions = RepairActions(Mock(), Mock())
    previous = status_of("2026.01.01", origin="other")
    state = UpdateState(recovery=Recovery(None, (previous,)))
    (option,) = repair_options(DAMAGED, state, actions)
    option.run()
    mocked(actions.reinstall).assert_not_called()


@pytest.mark.parametrize("retry", [True, False])
def test_unavailable_github_can_be_retried(app: Any, retry: bool) -> None:
    app.box.askretrycancel.return_value = retry
    App._explain_unavailable(app, [DENO_DISTRIBUTION], "HTTP 403")
    text = app.box.askretrycancel.call_args.args[1]
    assert "HTTP 403" in text and "install Deno yourself" in text
    assert app._request_install.called is retry


@pytest.mark.parametrize("accept", [True, False])
def test_switch_is_offered_once_and_remembered(app: Any, accept: bool) -> None:
    app.box.askyesno.return_value = accept
    app._offer_managed_tools = lambda: App._offer_managed_tools(app)
    found = [status_of(origin="other"), *(ToolStatus(s, "/tool", "1.0") for s in SPECS[1:])]
    App._tools_updates(app, found, UpdateState())
    App._show_pending_notice(app)
    app.box.askyesno.assert_called_once()
    assert app.managed_tools_offered
    app._save.assert_called_once_with()
    if accept:
        app._request_install.assert_called_once_with(list(EVERY))
    else:
        app._request_install.assert_not_called()
    App._tools_updates(app, found, UpdateState())
    App._show_pending_notice(app)
    app.box.askyesno.assert_called_once()


def test_switch_is_not_offered_when_everything_is_managed(app: Any) -> None:
    App._tools_updates(app, [status_of()], UpdateState())
    assert not app._offer_pending and not app.managed_tools_offered


def test_failed_tool_is_named_next_to_the_changed_ones(app: Any) -> None:
    App._tools_changed(app, ToolChanges((status_of(),), ("Deno: no connection",)))
    text = app.box.showwarning.call_args.args[1]
    assert "Now using yt-dlp 2026.12.12" in text and "Not changed. Deno: no connection" in text
    app._begin_tool_check.assert_called_once_with()


def test_damaged_copy_blocks_downloads_and_opens_the_dialog_once(app: Any) -> None:
    others = [ToolStatus(spec, "/tool", "1.0") for spec in SPECS[1:]]
    App._tools_local(app, [DAMAGED, *others], UpdateState())
    assert not app.tools_ready
    app.dialog.assert_called_once()
    # It is not handled as a missing tool, which would offer to download it.
    app._request_install.assert_not_called()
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
    app._request_install.assert_called_once_with([DENO_DISTRIBUTION])
    app.dialog.assert_not_called()


def test_reinstall_uses_the_same_version_or_asks_when_it_is_unknown(app: Any) -> None:
    App._reinstall(app, YT_DLP_DISTRIBUTION, MANAGED)
    app._install.assert_called_once_with([STABLE])
    App._reinstall(app, YT_DLP_DISTRIBUTION, UNREADABLE.chosen)
    app._request_install.assert_called_once_with([YT_DLP_DISTRIBUTION])
    # The record does not say which build it was, so GitHub is asked first.
    App._reinstall(app, FFMPEG_DISTRIBUTION, Source("managed", "stable", FFMPEG.version))
    app._request_install.assert_called_with([FFMPEG_DISTRIBUTION])


def test_go_back_reports_version_and_origin(app: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    previous = status_of("2026.01.01", origin="other")
    monkeypatch.setattr(ManagedTool, "go_back", lambda self: previous)
    app._change_tools = Mock()
    App._go_back(app, YT_DLP_DISTRIBUTION)
    (operation,) = app._change_tools.call_args.args
    App._tools_changed(app, operation(ToolManager(threading.Event()), Mock()))
    text = app.box.showinfo.call_args.args[1]
    assert text == "Now using yt-dlp 2026.01.01, another copy installed on this computer."
    # The window does not name the replaced copy while the tools are checked again.
    assert app.tool_statuses == [previous]
    app._begin_tool_check.assert_called_once_with()


def test_managed_copy_is_a_normal_state_after_discovery(app: Any) -> None:
    App._tools_updates(app, [status_of(update="current")], UpdateState())
    assert app.status_label.configure.call_args.kwargs["text"] == "Ready"
    App._tools_updates(app, [status_of()], UpdateState())
    assert "could not be verified" in app.status_label.configure.call_args.kwargs["text"]


def test_extractor_hint_mentions_try_latest() -> None:
    assert "Try latest" in PLAYER_CHALLENGE_HINT and "Update tools" in PLAYER_CHALLENGE_HINT
