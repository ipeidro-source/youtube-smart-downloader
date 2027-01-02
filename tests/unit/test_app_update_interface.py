"""Notices, manual check and coordination of the update, without creating a display."""

import queue
import threading
import time
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock

import pytest

from youtube_smart_downloader import app as module
from youtube_smart_downloader import platforms
from youtube_smart_downloader.app import APPLICATION_CHECK_WAIT_SECONDS, App
from youtube_smart_downloader.app_update import RestoreError, StartError, UpdateError
from youtube_smart_downloader.app_update_view import ApplicationNotice, ApplicationProgress
from youtube_smart_downloader.platforms import System
from youtube_smart_downloader.processes import Cancelled
from youtube_smart_downloader.tool_releases import (
    APPLICATION_DISTRIBUTION,
    ManagedError,
    Release,
)

NEW = Release("stable", "0.9.1", APPLICATION_DISTRIBUTION, size=20_000_000)
METHODS = (
    "_updating_application",
    "_begin_release_check",
    "_refresh_about",
    "_begin_replacement",
    "_stop_checks",
    "_wait_for_window",
    "_cancel_application_update",
    "_end",
    "_finish_close",
)


def alive(value: bool = True) -> Any:
    return SimpleNamespace(is_alive=lambda: value, join=lambda *_args: None)


@pytest.fixture
def box(monkeypatch: pytest.MonkeyPatch) -> Mock:
    result = Mock()
    monkeypatch.setattr(module, "messagebox", result)
    return result


@pytest.fixture
def app(monkeypatch: pytest.MonkeyPatch, box: Mock) -> Any:
    monkeypatch.setattr(module, "ApplicationProgress", Mock())
    result: Any = SimpleNamespace(
        closing=False,
        worker=None,
        check_worker=None,
        release_worker=None,
        clean_worker=None,
        check_event=threading.Event(),
        release_event=threading.Event(),
        clean_event=threading.Event(),
        engine=None,
        events=queue.Queue(),
        instances=Mock(),
        looks_for_versions=True,
        check_for_updates=True,
        tools_ready=True,
        tool_statuses=[Mock()],
        grab_current=lambda: None,
        _new_release=None,
        _application_notice=None,
        _application_progress=None,
        _application_wait_until=0.0,
        _update_notice=None,
        _damage_dialog=None,
        _about_window=None,
        _checking_release=False,
        _release_result="",
        _update_page="",
        _replacing=False,
        _busy=False,
        _notice_pending=False,
        _offer_pending=False,
        _log=Mock(),
        _save=Mock(),
        _set_busy=Mock(),
        _begin_tool_check=Mock(),
        _show_application_notice=Mock(),
        _update_application=Mock(),
        _show_update_notice=Mock(),
        _offer_managed_tools=Mock(),
        status_label=Mock(),
        protocol=Mock(),
        createcommand=Mock(),
        after=Mock(),
        destroy=Mock(),
    )
    for name in METHODS:
        method = getattr(App, name)
        setattr(result, name, lambda *args, _m=method, **options: _m(result, *args, **options))
    return result


# Startup check


@pytest.mark.parametrize("frozen,setting", [(False, True), (True, False)])
def test_nothing_is_asked_from_the_source_or_with_the_check_turned_off(
    app: Any, frozen: bool, setting: bool
) -> None:
    app.looks_for_versions = frozen
    app.check_for_updates = setting
    App._begin_startup_release_check(app)
    assert app.release_worker is None and app._application_wait_until == 0


def checked(
    app: Any, monkeypatch: pytest.MonkeyPatch, answer: Any, manual: bool
) -> tuple[Any, ...]:
    find = Mock(side_effect=answer if isinstance(answer, Exception) else None, return_value=answer)
    monkeypatch.setattr(module, "find_update", find)
    if manual:
        App._begin_manual_release_check(app)
    else:
        App._begin_startup_release_check(app)
    app.release_worker.join()
    assert find.call_args.kwargs == {"refresh": manual}
    event: tuple[Any, ...] = app.events.get_nowait()
    handler = App._release_checked if event[0] == "release" else App._release_unknown
    handler(app, *event[1:])
    return event


def test_newer_version_is_announced_before_the_updates_of_the_tools(
    app: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    checked(app, monkeypatch, NEW, manual=False)
    app._notice_pending = True
    App._show_pending_notice(app)
    app._show_application_notice.assert_called_once_with()
    app._show_update_notice.assert_not_called()
    # Once it is closed, the one of the tools follows.
    app._new_release = None
    App._show_pending_notice(app)
    app._show_update_notice.assert_called_once_with()


def test_failed_check_is_only_logged(app: Any, monkeypatch: pytest.MonkeyPatch, box: Mock) -> None:
    app._offer_pending = True
    checked(app, monkeypatch, ManagedError("no connection"), manual=False)
    assert "unknown" in app._log.call_args.args[0] and box.mock_calls == []
    App._show_pending_notice(app)
    app._offer_managed_tools.assert_called_once_with()


def test_tools_wait_for_a_slow_check_but_not_for_ever(
    app: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = 1000.0
    monkeypatch.setattr(time, "monotonic", lambda: now)
    app._begin_release_check = Mock()
    App._begin_startup_release_check(app)
    app._notice_pending = True
    now += APPLICATION_CHECK_WAIT_SECONDS - 1
    App._show_pending_notice(app)
    app._show_update_notice.assert_not_called()
    now += 1
    App._show_pending_notice(app)
    app._show_update_notice.assert_called_once_with()
    # A late answer is still announced.
    app._notice_pending = False
    App._release_checked(app, NEW, False)
    App._show_pending_notice(app)
    app._show_application_notice.assert_called_once_with()


def test_missing_tools_do_not_prevent_the_notice(app: Any) -> None:
    app.tools_ready = False
    app._new_release = NEW
    # Their dialog goes first, so the notice waits for their check, for the job that looks for
    # them and for the dialogs.
    app.tool_statuses, app.check_worker = [], alive()
    App._show_pending_notice(app)
    app.tool_statuses, app.check_worker = [Mock()], None
    app.worker = alive()
    App._show_pending_notice(app)
    app.worker = None
    app._damage_dialog = Mock()
    App._show_pending_notice(app)
    app._show_application_notice.assert_not_called()
    app._damage_dialog.winfo_exists.return_value = False
    App._show_pending_notice(app)
    app._show_application_notice.assert_called_once_with()


def test_failed_tool_check_does_not_prevent_the_notice(app: Any) -> None:
    app.tools_ready, app.tool_statuses, app.check_worker = False, [], alive(False)
    app._new_release = NEW
    App._show_pending_notice(app)
    app._show_application_notice.assert_called_once_with()


def test_notice_is_shown_once_and_later_changes_nothing(
    app: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    create = Mock()
    monkeypatch.setattr(module, "ApplicationNotice", create)
    app._new_release = NEW
    App._show_application_notice(app)
    assert create.call_args.args[1:3] == (NEW, "about 20 MB")
    assert app._new_release is None and app.worker is None
    create.call_args.args[3]()
    app._update_application.assert_called_once_with(NEW)
    # An answer that arrives while it is open does not repeat it.
    App._release_checked(app, NEW, False)
    assert app._new_release is None


def test_notice_without_replacement_cannot_start_an_update(
    app: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    create = Mock()
    monkeypatch.setattr(module, "ApplicationNotice", create)
    app.instances, app._new_release = None, NEW
    App._show_application_notice(app)
    assert create.call_args.args[1:] == (NEW, "about 20 MB", None)


@pytest.mark.parametrize("replaces", [True, False])
def test_notice_of_each_system(
    screen: None, monkeypatch: pytest.MonkeyPatch, replaces: bool
) -> None:
    opened, update = Mock(), Mock()
    monkeypatch.setattr("youtube_smart_downloader.app_update_view.open_link", opened)
    window = App(hidden=True)
    window.deiconify()
    try:
        notice = ApplicationNotice(window, NEW, "about 20 MB", update if replaces else None)
        window.update()
        text = notice.details.cget("text")
        assert "New version: 0.9.1" in text and "about 20 MB" in text
        assert ("replace it by hand" in text) is not replaces
        assert notice.later_button.winfo_manager() and notice.update_button.winfo_manager()
        assert bool(notice.news_button.winfo_manager()) is replaces
        link = notice.news_button if replaces else notice.update_button
        assert link.cget("text") == ("What is new" if replaces else "Open download page")
        # Everything fits in the window.
        for widget in (notice.details, notice.update_button):
            assert widget.winfo_height() >= widget.winfo_reqheight()
        link.invoke()
        opened.assert_called_once()
        assert opened.call_args.args[1].endswith("/releases/tag/v0.9.1")
        assert notice.winfo_exists() and not update.called
        if replaces:
            notice.update_button.invoke()
            update.assert_called_once_with()
        else:
            notice.later_button.invoke()
        assert not notice.winfo_exists()
    finally:
        window.update()
        window.closing = True
        window.destroy()


def test_notice_buttons(monkeypatch: pytest.MonkeyPatch) -> None:
    view: Any = SimpleNamespace(destroy=Mock(), on_update=Mock())
    ApplicationNotice.accept(view)
    view.destroy.assert_called_once_with()
    view.on_update.assert_called_once_with()


# Manual check


def test_manual_check_says_the_result(app: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    app._about_window = Mock()
    show = app._about_window.show_check
    checked(app, monkeypatch, None, manual=True)
    assert show.call_args_list[0].args == ("Checking...", False)
    show.assert_called_with("The application is up to date.", True)
    checked(app, monkeypatch, ManagedError("HTTP 403"), manual=True)
    show.assert_called_with("Could not check for updates: HTTP 403", True)
    checked(app, monkeypatch, NEW, manual=True)
    show.assert_called_with("Version 0.9.1 is available.", True)
    assert app._new_release is NEW


def test_manual_check_is_not_available_with_work_in_progress(app: Any) -> None:
    app._busy = True
    app._about_window = Mock()
    App._refresh_about(app)
    app._about_window.show_check.assert_called_once_with("", False)
    App._begin_manual_release_check(app)
    assert app.release_worker is None


def test_manual_check_replaces_the_startup_one(app: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    def find(client: Any, *, refresh: bool) -> Any:
        if not refresh:
            while True:
                client.check_cancelled()
                time.sleep(0.01)
        return NEW

    monkeypatch.setattr(module, "find_update", find)
    App._begin_startup_release_check(app)
    App._begin_manual_release_check(app)
    app.release_worker.join(10)
    assert app.events.get_nowait() == ("release", NEW, True) and app.events.empty()


# Update


class FakeUpdater:
    """The steps of the update, with the failure that each test needs."""

    prepare_error: Exception | None = None
    replace_error: Exception | None = None
    calls: list[str]

    def __init__(self, *_args: Any) -> None:
        pass

    def prepare(self, release: Release, progress: Any) -> str:
        self.calls.append("prepare")
        progress(50)
        if self.prepare_error is not None:
            raise self.prepare_error
        return "staged"

    def discard(self, staged: str) -> None:
        self.calls.append(f"discard {staged}")

    def replace(self, staged: str, version: str) -> None:
        self.calls.append(f"replace {staged} {version}")
        if self.replace_error is not None:
            raise self.replace_error


@pytest.fixture
def updater(monkeypatch: pytest.MonkeyPatch) -> type[FakeUpdater]:
    result = type("Updater", (FakeUpdater,), {"calls": []})
    monkeypatch.setattr(module, "Updater", result)
    return result


def run_update(app: Any, before_replacing: Any = lambda: None) -> tuple[Any, ...]:
    """Run an update as the event loop does, and return its last event."""
    App._update_application(app, NEW)
    while True:
        event: tuple[Any, ...] = app.events.get(timeout=10)
        if event[0] == "update_replacing":
            before_replacing()
            App._begin_replacement(app, event[1])
        elif event[0] in ("update_opened", "update_failed"):
            app.worker.join()
            return event


def test_confirmed_update_saves_the_preferences_once_and_ends(
    app: Any, updater: type[FakeUpdater]
) -> None:
    assert run_update(app) == ("update_opened",)
    assert updater.calls == ["prepare", "replace staged 0.9.1"]
    app._save.assert_called_once_with()
    app.instances.reserve.assert_called_once_with()
    assert app.check_event.is_set() and app.release_event.is_set() and app.clean_event.is_set()
    # The window cannot be closed until then.
    App._close(app)
    app.destroy.assert_not_called()
    app._application_progress.lock.assert_called_once_with()
    App._end(app)
    app._save.assert_called_once_with()
    app.destroy.assert_called_once_with()


@pytest.mark.parametrize("when", ["download", "last moment"])
def test_cancelled_update_deletes_the_download(
    app: Any, updater: type[FakeUpdater], when: str
) -> None:
    if when == "download":
        updater.prepare_error = Cancelled()
        event = run_update(app)
        assert updater.calls == ["prepare"]
    else:
        event = run_update(app, app._cancel_application_update)
        assert updater.calls == ["prepare", "discard staged"]
        app.instances.open_gate.assert_called_once_with()
    assert event == ("update_failed", None, when == "last moment")
    App._application_update_failed(app, *event[1:])
    assert not app._replacing
    app._save.assert_not_called()
    app._set_busy.assert_called_with(False)
    # The checks that were cancelled run again.
    assert app._begin_tool_check.called is (when == "last moment")


def test_another_window_that_opens_during_the_download_stops_the_update(
    app: Any, updater: type[FakeUpdater], box: Mock
) -> None:
    app.instances.reserve.side_effect = UpdateError("Close the other windows")
    app._checking_release = True
    event = run_update(app)
    assert updater.calls == ["prepare", "discard staged"]
    App._application_update_failed(app, *event[1:])
    box.showerror.assert_called_once_with("Update", "Not updated. Close the other windows")
    assert not app._checking_release
    app._begin_tool_check.assert_called_once_with()


@pytest.mark.parametrize("accept", [True, False])
def test_page_is_offered_if_the_user_can_update_by_hand(
    app: Any,
    updater: type[FakeUpdater],
    box: Mock,
    monkeypatch: pytest.MonkeyPatch,
    accept: bool,
) -> None:
    browser = Mock()
    monkeypatch.setattr("webbrowser.get", Mock())
    monkeypatch.setattr("webbrowser.open_new_tab", browser)
    updater.prepare_error = UpdateError("The folder is protected.", offer_page=True)
    box.askyesno.return_value = accept
    event = run_update(app)
    App._application_update_failed(app, *event[1:])
    assert "The folder is protected." in box.askyesno.call_args.args[1]
    assert browser.called is accept
    if accept:
        assert browser.call_args.args[0].endswith("/releases/tag/v0.9.1")


def test_restored_version_can_be_used_again(
    app: Any, updater: type[FakeUpdater], box: Mock
) -> None:
    updater.replace_error = UpdateError("The previous one was restored.")
    event = run_update(app)
    App._application_update_failed(app, *event[1:])
    assert not app._replacing and not app.closing
    box.showerror.assert_called_once()
    app._begin_tool_check.assert_called_once_with()


def test_failed_restoration_only_lets_the_user_close(
    app: Any, updater: type[FakeUpdater], box: Mock
) -> None:
    updater.replace_error = RestoreError("Rename the files.")
    event = run_update(app)
    App._application_update_failed(app, *event[1:])
    app._application_progress.show_fatal.assert_called_once_with("Rename the files.", app._end)
    app.protocol.assert_called_once_with("WM_DELETE_WINDOW", app._end)
    assert app._set_busy.call_args_list[-1].args == (True,) and box.mock_calls == []
    app._begin_tool_check.assert_not_called()


def test_replacement_waits_for_an_open_question(app: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    app.engine = Mock()
    app.engine.cancel_event.is_set.return_value = False
    monkeypatch.setattr(module, "dialog_open", lambda: True)
    ready = threading.Event()
    App._begin_replacement(app, ready)
    assert not ready.is_set() and not app._replacing
    monkeypatch.setattr(module, "dialog_open", lambda: False)
    app.after.call_args.args[1]()
    assert ready.is_set() and app._replacing


def test_event_loop_shows_the_progress_and_ends_after_the_new_version_opens(app: Any) -> None:
    app._show_pending_notice = Mock()
    app._poll = Mock()
    app._release_checked, app._release_unknown = Mock(), Mock()
    app._application_update_failed, app._begin_replacement = Mock(), Mock()
    # Without the progress window, the late events of an update are harmless.
    ready = threading.Event()
    app.events.put(("update_status", "Late"))
    app.events.put(("update_progress", 1))
    App._poll(app)
    app._application_progress = Mock()
    for event in (
        ("release", NEW, False),
        ("release_error", "HTTP 403", True),
        ("update_status", "Testing the new version..."),
        ("update_progress", 40),
        ("update_replacing", ready),
        ("update_failed", None, True),
    ):
        app.events.put(event)
    App._poll(app)
    app._release_checked.assert_called_once_with(NEW, False)
    app._release_unknown.assert_called_once_with("HTTP 403", True)
    app._application_progress.show_status.assert_called_once_with("Testing the new version...")
    app._application_progress.show_download.assert_called_once_with(40)
    app._begin_replacement.assert_called_once_with(ready)
    app._application_update_failed.assert_called_once_with(None, True)
    app.destroy.assert_not_called()
    # Nothing else runs once the new version is open.
    app.after.reset_mock()
    app.events.put(("update_opened",))
    app.events.put(("release", NEW, False))
    App._poll(app)
    app.destroy.assert_called_once_with()
    app.after.assert_not_called()
    app._release_checked.assert_called_once()


@pytest.mark.parametrize("packaged", [True, False])
def test_about_only_offers_the_check_in_a_package(
    app: Any, monkeypatch: pytest.MonkeyPatch, packaged: bool
) -> None:
    create = Mock()
    monkeypatch.setattr(module, "AboutWindow", create)
    app.looks_for_versions = packaged
    app._begin_manual_release_check = Mock()
    App._show_about(app)
    create.assert_called_once_with(app, app._begin_manual_release_check if packaged else None)
    App._show_about(app)
    create.assert_called_once()
    app.closing, app._about_window = True, None
    App._show_about(app)
    create.assert_called_once()


def test_closing_window_starts_nothing(app: Any) -> None:
    app.closing = True
    App._begin_startup_release_check(app)
    App._window_opened(app)
    app._new_release = NEW
    App._show_pending_notice(app)
    assert app.release_worker is None and app.clean_worker is None
    app._show_application_notice.assert_not_called()


def test_update_needs_a_free_window_and_an_executable(app: Any) -> None:
    app.worker = alive()
    App._update_application(app, NEW)
    app.worker, app.instances = None, None
    App._update_application(app, NEW)
    assert app.worker is None
    app._set_busy.assert_not_called()


def test_cancellation_waits_for_the_checks_no_longer(app: Any, updater: type[FakeUpdater]) -> None:
    # The user cancels while a check does not end.
    app.check_worker = SimpleNamespace(
        is_alive=lambda: True, join=lambda _seconds: app.engine.cancel()
    )
    assert run_update(app) == ("update_failed", None, True)
    assert updater.calls == ["prepare", "discard staged"]


def test_progress_accepts_a_cancellation_until_it_is_locked() -> None:
    view: Any = SimpleNamespace(button=Mock(), heading=Mock(), on_cancel=Mock())
    view.show_status = Mock()
    view.button.cget.return_value = "normal"
    ApplicationProgress.cancel(view)
    view.on_cancel.assert_called_once_with()
    ApplicationProgress.lock(view)
    view.button.configure.assert_called_with(state="disabled")
    view.button.cget.return_value = "disabled"
    ApplicationProgress.cancel(view)
    view.on_cancel.assert_called_once_with()
    close = Mock()
    ApplicationProgress.show_fatal(view, "text", close)
    assert view.on_cancel is close
    view.button.configure.assert_called_with(text="Close", state="normal")


# Start


def test_window_confirms_only_once_it_is_open(app: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    steps: list[str] = []
    monkeypatch.setattr(module, "write_result", lambda _path: steps.append("confirmed"))
    monkeypatch.setattr(module, "clean", lambda *_args: steps.append("cleaned"))
    app.update_result = Mock()
    app.winfo_viewable = lambda: False
    app.state = lambda: "normal"
    app._window_opened = Mock()
    App._window_opened(app)
    assert steps == [] and app.after.call_args.args[1] is app._window_opened
    app.winfo_viewable = lambda: True
    App._window_opened(app)
    app.clean_worker.join()
    assert steps == ["confirmed", "cleaned"]


def test_unwritable_confirmation_does_not_prevent_working(
    app: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(module, "write_result", Mock(side_effect=OSError(13, "Denied")))
    cleaned = Mock()
    monkeypatch.setattr(module, "clean", cleaned)
    app.update_result, app.winfo_viewable = Mock(), lambda: True
    App._window_opened(app)
    app.clean_worker.join()
    cleaned.assert_called_once()


def package(monkeypatch: pytest.MonkeyPatch, system: System) -> None:
    """Start as the published package of a system."""
    monkeypatch.setattr("sys.frozen", True, raising=False)
    monkeypatch.setattr(platforms, "system", lambda: system)
    monkeypatch.setattr(platforms, "can_download_tools", lambda: True)
    monkeypatch.setattr(platforms, "release_library_path", Mock())


@pytest.mark.parametrize("arguments", [[], ["--smoke-test", "result.json"]])
def test_macos_only_looks_for_versions(
    monkeypatch: pytest.MonkeyPatch, arguments: list[str]
) -> None:
    instances, window = Mock(), Mock()
    package(monkeypatch, "macos")
    monkeypatch.setattr(module, "Instances", instances)
    monkeypatch.setattr(module, "App", window)
    monkeypatch.setattr("sys.argv", ["app", *arguments])
    module.main()
    instances.assert_not_called()
    assert window.call_args.kwargs["instances"] is None
    assert window.call_args.kwargs["looks_for_versions"] is not bool(arguments)


@pytest.mark.parametrize(
    "arguments,use_gate", [([], True), (["--after-update", "started.json"], False)]
)
def test_executable_takes_a_place_before_opening(
    monkeypatch: pytest.MonkeyPatch, arguments: list[str], use_gate: bool
) -> None:
    instances, window = Mock(), Mock()
    package(monkeypatch, "linux")
    monkeypatch.setattr(module, "Instances", lambda: instances)
    monkeypatch.setattr(module, "App", window)
    monkeypatch.setattr("sys.argv", ["app", *arguments])
    module.main()
    instances.enter.assert_called_once_with(use_gate=use_gate)
    assert window.call_args.kwargs["instances"] is instances
    assert window.call_args.kwargs["looks_for_versions"] is True
    assert (window.call_args.kwargs["update_result"] is None) is use_gate


def test_executable_ends_with_an_explanation_during_an_update(
    monkeypatch: pytest.MonkeyPatch, box: Mock
) -> None:
    instances, window = Mock(), Mock()
    instances.enter.side_effect = StartError("being updated")
    package(monkeypatch, "linux")
    monkeypatch.setattr(module, "Instances", lambda: instances)
    monkeypatch.setattr(module, "App", window)
    monkeypatch.setattr("sys.argv", ["app"])
    module.main()
    box.showinfo.assert_called_once()
    window.assert_not_called()
