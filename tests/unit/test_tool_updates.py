"""Pins, confirmed updates, stored errors and the update notice, with a fake winget."""

import json
import queue
import threading
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any, ClassVar
from unittest.mock import Mock

import pytest

from youtube_smart_downloader.app import App
from youtube_smart_downloader.dialogs import _tracked, dialog_open, filedialog, messagebox
from youtube_smart_downloader.processes import Cancelled
from youtube_smart_downloader.tool_updates import (
    GENERIC_ERROR,
    PinState,
    ToolUpdate,
    UpdateError,
    UpdateErrors,
    UpdateState,
    available_updates,
    pending_updates,
    short_error,
)
from youtube_smart_downloader.tools import SPECS, YT_DLP, ToolCopy, ToolManager, ToolStatus
from youtube_smart_downloader.tools_view import advanced_details, tool_notices, update_text
from youtube_smart_downloader.winget import WingetMaintenance, is_pinned

# Real output read through a pipe on DEV-01 (winget 1.30.320, exit code 0).
PINNED_OUTPUT = """Name   Id            Version    Source Pin type
-----------------------------------------------
yt-dlp yt-dlp.yt-dlp 2026.12.12 winget Pinning
"""
NO_PINS_OUTPUT = "There are no pins configured.\n"

YT_DLP_PACKAGE, FFMPEG_PACKAGE, DENO_PACKAGE = "yt-dlp.yt-dlp", "yt-dlp.FFmpeg", "DenoLand.Deno"
NO_PINS = PinState()


class FakeWinget:
    """Answer winget commands and remember them; an exception simulates a failure."""

    def __init__(
        self,
        pins: str | Exception = NO_PINS_OUTPUT,
        failures: dict[str, tuple[list[str], Exception]] | None = None,
    ) -> None:
        self.pins = pins
        self.failures = failures or {}
        self.upgraded: list[str] = []
        self.commands: list[list[str]] = []

    def __call__(
        self, command: list[str], *, on_line: Callable[[str], None] | None = None, **kwargs: Any
    ) -> str:
        self.commands.append(command)
        assert command[0] == "winget"
        if command[1:3] == ["pin", "list"]:
            if isinstance(self.pins, Exception):
                raise self.pins
            return self.pins
        assert command[1] == "upgrade" and "--all" not in command
        package = command[command.index("--id") + 1]
        if package in self.failures:
            lines, error = self.failures[package]
            assert on_line is not None
            for line in lines:
                on_line(line)
            raise error
        self.upgraded.append(package)
        return ""


@pytest.fixture
def updater(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> WingetMaintenance:
    monkeypatch.setattr("youtube_smart_downloader.winget.windows_supported", lambda: True)
    monkeypatch.setattr("shutil.which", lambda name, **kwargs: name + ".exe")
    return WingetMaintenance(
        ToolManager(threading.Event()),
        tmp_path / "updates.json",
        UpdateErrors(tmp_path / "errors.json"),
    )


def use(updater: WingetMaintenance, winget: FakeWinget) -> FakeWinget:
    updater.runner.run = winget  # type: ignore[method-assign]
    return winget


def statuses(*packages: str) -> list[ToolStatus]:
    """All tools working, with an update available for the given packages."""
    return [
        ToolStatus(
            spec,
            path=f"/synthetic/WinGet/Packages/{spec.package}_Source/{spec.name}",
            version="1.0",
            update="available" if spec.package in packages else "current",
            available_version="2.0" if spec.package in packages else "",
        )
        for spec in SPECS
    ]


def shadowed(inactive_update: str = "") -> ToolStatus:
    winget = ToolCopy("/synthetic/WinGet/Packages/yt-dlp.yt-dlp_Source/yt-dlp", "winget", "1.5")
    return ToolStatus(
        YT_DLP,
        path="/synthetic/venv/yt-dlp",
        version="1.0",
        other_copies=(winget,),
        inactive_update=inactive_update,
    )


@pytest.mark.parametrize(
    "output,expected",
    [
        (PINNED_OUTPUT, True),
        (NO_PINS_OUTPUT, False),
        ("", False),
        ("Unrecognized text without the package", False),
        # Other columns, languages, case and terminal codes do not matter.
        ("Tipo de anclaje  Id\nFijado  YT-DLP.YT-DLP", True),
        ("\x1b[32myt-dlp.yt-dlp\x1b[0m", True),
        # Longer ids, and the name of the tool alone, are not the package.
        ("yt-dlp yt-dlp.yt-dlp.nightly 1.0 winget Pinning", False),
        ("yt-dlp my.yt-dlp.yt-dlp 1.0 winget Pinning", False),
        ("yt-dlp", False),
    ],
)
def test_pin_detection_only_needs_the_exact_id(output: str, expected: bool) -> None:
    assert is_pinned(output, YT_DLP_PACKAGE) is expected


def test_pins_are_read_with_a_read_only_command(updater: WingetMaintenance) -> None:
    winget = use(updater, FakeWinget(PINNED_OUTPUT))
    assert updater.read_pins() == PinState(frozenset({YT_DLP_PACKAGE}))
    assert winget.commands == [["winget", "pin", "list", "--disable-interactivity"]]


@pytest.mark.parametrize(
    "failure", [RuntimeError("exit code 1"), TimeoutError("slow"), OSError("private detail")]
)
def test_failed_pin_query_is_unknown_and_blocks_every_update(
    updater: WingetMaintenance, failure: Exception
) -> None:
    winget = use(updater, FakeWinget(failure))
    pins = updater.read_pins()
    assert pins.error and "private" not in pins.error
    assert pending_updates(statuses(YT_DLP_PACKAGE), pins) == []
    with pytest.raises(RuntimeError, match="Nothing was updated"):
        updater.update([YT_DLP_PACKAGE], Mock())
    assert winget.upgraded == []
    # It is not a failure of the tool, so it is not stored as one.
    assert updater.errors.load() == ()


def test_pins_are_unknown_without_winget(
    updater: WingetMaintenance, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("shutil.which", lambda name, **kwargs: None)
    assert "unavailable" in updater.read_pins().error


def test_pins_are_not_cached(updater: WingetMaintenance) -> None:
    winget = use(updater, FakeWinget())
    assert updater.read_pins().packages == frozenset()
    winget.pins = PINNED_OUTPUT
    assert updater.read_pins().packages == {YT_DLP_PACKAGE}


def test_pending_updates_exclude_pinned_packages_and_group_ffmpeg() -> None:
    result = pending_updates(
        statuses(YT_DLP_PACKAGE, FFMPEG_PACKAGE), PinState(frozenset({YT_DLP_PACKAGE}))
    )
    assert result == [ToolUpdate(FFMPEG_PACKAGE, "1.0", "2.0")]
    assert update_text(result[0]) == "ffmpeg and ffprobe: 1.0 → 2.0"
    assert pending_updates(statuses(YT_DLP_PACKAGE), None) == []


def test_pinned_package_is_left_out_and_the_rest_is_updated(updater: WingetMaintenance) -> None:
    """Also covers a pin added after the notice: the list was confirmed without it."""
    winget = use(updater, FakeWinget(PINNED_OUTPUT))
    log = Mock()
    packages = [YT_DLP_PACKAGE, FFMPEG_PACKAGE, DENO_PACKAGE]
    assert updater.update(packages, log) == [YT_DLP_PACKAGE]
    assert winget.commands[0][1:3] == ["pin", "list"]
    assert winget.upgraded == [FFMPEG_PACKAGE, DENO_PACKAGE]
    assert any("pinned" in call.args[0] for call in log.call_args_list)


def test_update_only_touches_the_confirmed_packages(updater: WingetMaintenance) -> None:
    winget = use(updater, FakeWinget())
    assert updater.update([DENO_PACKAGE], Mock()) == []
    assert winget.upgraded == [DENO_PACKAGE]
    assert all(command[1:2] != ["pin"] or command[2] == "list" for command in winget.commands)


def test_failed_update_is_stored_until_an_update_of_that_tool_succeeds(
    updater: WingetMaintenance,
) -> None:
    lines = ["Found yt-dlp", "C:\\Users\\someone\\file.log", "Installer hash does not match"]
    winget = use(updater, FakeWinget(failures={YT_DLP_PACKAGE: (lines, RuntimeError("failed"))}))
    with pytest.raises(RuntimeError):
        updater.update([YT_DLP_PACKAGE], Mock())
    (error,) = updater.errors.load()
    assert error.package == YT_DLP_PACKAGE and error.date
    assert error.message == "Found yt-dlp Installer hash does not match"
    updater.update([DENO_PACKAGE], Mock())
    assert updater.errors.load() == (error,)
    winget.failures = {}
    updater.update([YT_DLP_PACKAGE], Mock())
    assert updater.errors.load() == ()


def test_error_is_forgotten_when_the_tool_is_current_however_it_was_updated(
    updater: WingetMaintenance,
) -> None:
    errors = [
        UpdateError(package, "2026-12-20", "Earlier failure")
        for package in (YT_DLP_PACKAGE, DENO_PACKAGE)
    ]
    updater.errors.errors_path.write_text(json.dumps([vars(e) for e in errors]), encoding="utf-8")
    # yt-dlp is still outdated; Deno was updated outside the application.
    updater.errors.forget_solved(statuses(YT_DLP_PACKAGE))
    assert updater.errors.load() == (errors[0],)


def test_unwritable_error_file_does_not_stop_the_check(
    updater: WingetMaintenance, monkeypatch: pytest.MonkeyPatch
) -> None:
    error = UpdateError(DENO_PACKAGE, "2026-12-20", "Earlier failure")
    updater.errors.errors_path.write_text(json.dumps([vars(error)]), encoding="utf-8")
    monkeypatch.setattr(
        "youtube_smart_downloader.tool_updates.atomic_text", Mock(side_effect=OSError("denied"))
    )
    updater.errors.forget_solved(statuses())
    assert updater.errors.load() == (error,)


def test_cancelled_update_does_not_change_the_stored_error(updater: WingetMaintenance) -> None:
    error = UpdateError(YT_DLP_PACKAGE, "2026-12-20", "Earlier failure")
    updater.errors.errors_path.write_text(json.dumps([vars(error)]), encoding="utf-8")
    use(updater, FakeWinget(failures={YT_DLP_PACKAGE: ([], Cancelled())}))
    with pytest.raises(Cancelled):
        updater.update([YT_DLP_PACKAGE], Mock())
    assert updater.errors.load() == (error,)


def test_unwritable_error_file_does_not_hide_the_update_result(
    updater: WingetMaintenance, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "youtube_smart_downloader.tool_updates.atomic_text", Mock(side_effect=OSError("denied"))
    )
    use(updater, FakeWinget(failures={YT_DLP_PACKAGE: ([], RuntimeError("winget failed"))}))
    with pytest.raises(RuntimeError, match="winget failed"):
        updater.update([YT_DLP_PACKAGE], Mock())


@pytest.mark.parametrize(
    "content",
    ["not json", "{}", "[1]", '[{"package": 1}]', '[{"package":"other","date":"","message":""}]'],
)
def test_invalid_error_file_is_ignored(updater: WingetMaintenance, content: str) -> None:
    updater.errors.errors_path.write_text(content, encoding="utf-8")
    assert updater.errors.load() == ()


@pytest.mark.parametrize(
    "line",
    [
        "Log: C:\\Users\\First Last\\winget.log",
        "Log: C:/Users/someone/winget.log",
        "Log at \\\\server\\share",
        "Downloading https://example.invalid/file?token=secret",
        "See /home/someone/winget.log",
        "██████████  10.0 MB / 23.0 MB",
        "  -  ",
    ],
)
def test_stored_message_has_no_paths_urls_or_progress(line: str) -> None:
    assert short_error([line]) == GENERIC_ERROR
    assert short_error(["Useful reason", line]) == "Useful reason"


def test_stored_message_is_short() -> None:
    assert len(short_error(["word " * 200])) <= 200


def test_shadowed_winget_copy_is_queried_and_explained(updater: WingetMaintenance) -> None:
    def winget(command: list[str], **kwargs: Any) -> str:
        return f"yt-dlp {command[command.index('--id') + 1]} 1.5 2.0"

    run = Mock(side_effect=winget)
    updater.runner.run = run  # type: ignore[method-assign]
    result = updater.check_updates([shadowed()])[0]
    assert run.call_count == 1
    assert result.update == "unknown" and result.inactive_update == "2.0"
    assert "comes first in PATH" in result.update_message
    assert "not a recognized winget" not in result.update_message
    # The answer is cached with the rest, and a change in the inactive copy renews it.
    assert updater.check_updates([shadowed()])[0] == result
    assert run.call_count == 1


def test_update_of_a_shadowed_copy_says_it_does_not_change_the_one_in_use() -> None:
    (update,) = pending_updates([shadowed("2.0")], NO_PINS)
    assert update == ToolUpdate(YT_DLP_PACKAGE, "1.5", "2.0", in_use=False)
    assert "will not change the one this app is using" in update_text(update)
    assert pending_updates([shadowed("2.0")], PinState(frozenset({YT_DLP_PACKAGE}))) == []


def test_tools_window_shows_pins_only_in_the_advanced_section_and_the_last_error() -> None:
    error = UpdateError(YT_DLP_PACKAGE, "2026-12-20", "Installer hash does not match")
    state = UpdateState(PinState(frozenset({YT_DLP_PACKAGE})), (error,))
    notices = " ".join(tool_notices(statuses(YT_DLP_PACKAGE), state))
    assert "Last update error (2026-12-20), yt-dlp: Installer hash" in notices
    assert "Updates available" not in notices and YT_DLP_PACKAGE not in notices
    assert YT_DLP_PACKAGE in advanced_details(statuses(), state).split("Pinned in winget")[1]


def test_tools_window_explains_unknown_pins_only_when_they_hold_an_update() -> None:
    state = UpdateState(PinState(error="winget returned an error"))
    assert "could not check" in tool_notices(statuses(YT_DLP_PACKAGE), state)[0]
    assert tool_notices(statuses(), state) == ["Nothing needs your attention."]
    assert "Unknown: winget returned an error" in advanced_details(statuses(), state)
    # Without winget maintenance there is nothing to say about its pins.
    assert "inned" not in advanced_details(statuses(), UpdateState())


class NoticeWindow:
    """Stand-in for the modal window that records what it was asked to show."""

    opened: ClassVar[list[Any]] = []

    def __init__(
        self,
        master: Any,
        updates: list[ToolUpdate],
        errors: tuple[UpdateError, ...],
        on_update: Callable[[], None],
    ) -> None:
        self.updates, self.errors, self.on_update = updates, errors, on_update
        self.open = True
        self.opened.append(self)

    def winfo_exists(self) -> bool:
        return self.open


@pytest.fixture
def app(monkeypatch: pytest.MonkeyPatch) -> Any:
    NoticeWindow.opened = []
    monkeypatch.setattr("youtube_smart_downloader.app.UpdateNotice", NoticeWindow)
    result: Any = SimpleNamespace(
        closing=False,
        worker=None,
        tools_ready=True,
        events=queue.Queue(),
        install_button=Mock(),
        status_label=Mock(),
        tool_statuses=[],
        update_state=UpdateState(),
        _update_notice=None,
        _damage_dialog=None,
        _refresh_tools_window=Mock(),
        _notice_pending=False,
        _notice_shown=False,
        _offer_pending=False,
        # The offer of managed tools has its own tests.
        managed_tools_offered=True,
        grab_current=lambda: None,
        _new_release=None,
        _application_wait_until=0.0,
        _updating_application=lambda: False,
        _log=Mock(),
        _set_busy=Mock(),
        _update_tools=Mock(),
    )
    result._set_tool_statuses = lambda *args: App._set_tool_statuses(result, *args)
    result._show_update_notice = lambda: App._show_update_notice(result)
    return result


def discover(
    app: Any,
    found: list[ToolStatus],
    pins: PinState = NO_PINS,
    errors: tuple[UpdateError, ...] = (),
) -> None:
    """Deliver a finished discovery and let the event loop run once."""
    App._tools_updates(app, found, UpdateState(pins, errors))
    App._show_pending_notice(app)


def test_notice_is_shown_once_per_session(app: Any) -> None:
    discover(app, statuses(YT_DLP_PACKAGE))
    (notice,) = NoticeWindow.opened
    assert [update.package for update in notice.updates] == [YT_DLP_PACKAGE]
    # "Later" only closes the window: nothing runs and the button can open it again.
    notice.open = False
    discover(app, statuses(YT_DLP_PACKAGE))
    assert len(NoticeWindow.opened) == 1
    app._update_tools.assert_not_called()
    App._show_update_notice(app)
    assert len(NoticeWindow.opened) == 2


def test_notice_waits_for_a_running_job_and_its_result(app: Any) -> None:
    app.worker = Mock()
    app.worker.is_alive.return_value = True
    discover(app, statuses(YT_DLP_PACKAGE))
    assert NoticeWindow.opened == []
    app.worker.is_alive.return_value = False
    app.events.put(("done", {}))
    App._show_pending_notice(app)
    assert NoticeWindow.opened == []
    app.events.get()
    App._show_pending_notice(app)
    assert len(NoticeWindow.opened) == 1


@pytest.mark.parametrize(
    "box,name",
    [
        (messagebox, "askyesnocancel"),
        (messagebox, "showerror"),
        (messagebox, "askyesno"),
        (filedialog, "askopenfilename"),
        (filedialog, "askdirectory"),
    ],
)
def test_notice_never_opens_over_a_native_dialog(
    app: Any, monkeypatch: pytest.MonkeyPatch, box: Any, name: str
) -> None:
    tracked = getattr(box, name)
    # Run the event loop "behind" the dialog, as Tk does.
    during: list[bool | int] = []

    def dialog(*args: Any, **kwargs: Any) -> None:
        during.append(dialog_open())
        discover(app, statuses(YT_DLP_PACKAGE))
        during.append(len(NoticeWindow.opened))

    original = tracked.__wrapped__
    cell = next(c for c in tracked.__closure__ if c.cell_contents is original)
    cell.cell_contents = dialog
    try:
        tracked("Title", "Text")
    finally:
        cell.cell_contents = original
    assert during == [True, 0] and not dialog_open()
    App._show_pending_notice(app)
    assert len(NoticeWindow.opened) == 1


def test_notice_waits_while_a_language_list_is_open(app: Any) -> None:
    app.grab_current = Mock()
    discover(app, statuses(YT_DLP_PACKAGE))
    assert NoticeWindow.opened == []


def test_dialog_tracking_survives_an_error_inside_the_dialog() -> None:
    with pytest.raises(TypeError):
        _tracked(lambda: None)("unexpected")  # type: ignore[call-arg]
    assert not dialog_open()


def test_update_now_runs_exactly_the_listed_updates(app: Any) -> None:
    discover(app, statuses(YT_DLP_PACKAGE, DENO_PACKAGE), PinState(frozenset({DENO_PACKAGE})))
    (notice,) = NoticeWindow.opened
    notice.on_update()
    app._update_tools.assert_called_once_with([ToolUpdate(YT_DLP_PACKAGE, "1.0", "2.0")])


@pytest.mark.parametrize(
    "found,pins",
    [
        (statuses(), NO_PINS),
        (statuses(YT_DLP_PACKAGE), PinState(frozenset({YT_DLP_PACKAGE}))),
        (statuses(YT_DLP_PACKAGE), PinState(error="winget returned an error")),
    ],
)
def test_nothing_to_offer_opens_no_notice_even_after_an_error(
    app: Any, found: Any, pins: Any
) -> None:
    error = UpdateError(YT_DLP_PACKAGE, "2026-12-20", "Earlier failure")
    discover(app, found, pins, (error,))
    assert NoticeWindow.opened == []
    app.install_button.pack_forget.assert_called_once()
    text = app.status_label.configure.call_args.kwargs["text"]
    assert ("pins could not be read" in text) is bool(pins.error)


def test_notice_includes_the_last_error(app: Any) -> None:
    error = UpdateError(DENO_PACKAGE, "2026-12-20", "Earlier failure")
    discover(app, statuses(YT_DLP_PACKAGE), errors=(error,))
    assert NoticeWindow.opened[0].errors == (error,)


@pytest.mark.parametrize(
    "packages,pinned,expected",
    [
        ([YT_DLP_PACKAGE], [], 0),
        ([YT_DLP_PACKAGE, DENO_PACKAGE], [DENO_PACKAGE], 1),
    ],
)
def test_user_is_told_about_packages_pinned_after_the_notice(
    monkeypatch: pytest.MonkeyPatch, packages: list[str], pinned: list[str], expected: int
) -> None:
    monkeypatch.setattr(WingetMaintenance, "update", lambda self, confirmed, log: pinned)
    app: Any = SimpleNamespace(_change_tools=Mock())
    App._update_tools(app, [ToolUpdate(package, "1.0", "2.0") for package in packages])
    changes = app._change_tools.call_args.args[0](ToolManager(threading.Event()), Mock())
    assert len(changes.failures) == expected
    assert all(package in changes.failures[0] for package in pinned)


def test_available_updates_ignore_unusable_tools() -> None:
    broken = ToolStatus(SPECS[0], path="/tool", error="broken", update="available")
    assert available_updates([broken]) == []
