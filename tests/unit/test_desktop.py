"""Real windows and the differences between the desktops of the three systems."""

import gc
import os
import re
import sys
import time
import tkinter as tk
import webbrowser
from collections.abc import Callable, Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock

import customtkinter as ctk
import pytest

from youtube_smart_downloader import about, platforms
from youtube_smart_downloader.about import LinkWindow, open_link
from youtube_smart_downloader.app import App
from youtube_smart_downloader.desktop import set_close_action, set_icon, wheel_lines
from youtube_smart_downloader.dialogs import messagebox
from youtube_smart_downloader.platforms import System
from youtube_smart_downloader.tool_releases import Release
from youtube_smart_downloader.tool_source import Source
from youtube_smart_downloader.tool_updates import UpdateState
from youtube_smart_downloader.tools import SPECS, YT_DLP, Recovery, ToolCopy, ToolStatus

URL = "https://example.com/address"
# WSL adds the folders of Windows to PATH.
WINGET_PATH = "/mnt/c/WinGet/Packages/yt-dlp.yt-dlp_Source/yt-dlp"


@pytest.fixture(autouse=True)
def collect_windows() -> Iterator[None]:
    """Free the Tk objects in this thread, as in test_language_picker.py."""
    yield
    gc.collect()


@pytest.fixture
def app(screen: None, monkeypatch: pytest.MonkeyPatch) -> Iterator[App]:
    """The main window, which does not look for tools."""
    for name in ("showinfo", "showerror", "askyesno", "askretrycancel"):
        monkeypatch.setattr(f"youtube_smart_downloader.dialogs.messagebox.{name}", Mock())
    window = App(hidden=True)
    window.deiconify()
    yield window
    if not window.closing:
        # Windows can fail in the next window if this one still has messages without processing.
        window.update()
        window.closing = True
        window.destroy()


def wait_for(window: Any, condition: Callable[[], object]) -> None:
    deadline = time.monotonic() + 5
    while not condition():
        assert time.monotonic() < deadline, "The window did not get to the expected state"
        window.update()
        time.sleep(0.01)


# Wheel


def wheel(delta: int = 0, num: int | str = "??") -> int:
    return wheel_lines(SimpleNamespace(delta=delta, num=num))


@pytest.mark.parametrize("system", ["windows", "linux", "macos"])
def test_wheel_in_steps_moves_the_same_lines_on_every_system(
    monkeypatch: pytest.MonkeyPatch, system: System
) -> None:
    monkeypatch.setattr(platforms, "system", lambda: system)
    assert [wheel(120), wheel(-120), wheel(-360), wheel(0)] == [-3, 3, 9, 0]
    # Linux before Tk 9.
    assert [wheel(num=4), wheel(num=5)] == [-3, 3]


def test_touchpad_moves_in_the_same_direction(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(platforms, "system", lambda: "windows")
    assert [wheel(30), wheel(-30)] == [-3, 3]
    # macOS before Tk 9 reports lines.
    monkeypatch.setattr(platforms, "system", lambda: "macos")
    assert [wheel(1), wheel(-4)] == [-1, 4]


# Closing and icon


@pytest.mark.parametrize("system", ["windows", "linux", "macos"])
def test_quit_of_macos_does_the_same_as_closing(
    monkeypatch: pytest.MonkeyPatch, system: System
) -> None:
    monkeypatch.setattr(platforms, "system", lambda: system)
    window, action = Mock(), Mock()
    set_close_action(window, action)
    window.protocol.assert_called_once_with("WM_DELETE_WINDOW", action)
    if system == "macos":
        window.createcommand.assert_called_once_with("::tk::mac::Quit", action)
    else:
        window.createcommand.assert_not_called()


@pytest.mark.skipif(sys.platform != "darwin", reason="Only macOS has this command")
@pytest.mark.parametrize("accept", [True, False])
def test_real_quit_command_asks_if_work_is_active(
    app: App, monkeypatch: pytest.MonkeyPatch, accept: bool
) -> None:
    ask = Mock(return_value=accept)
    monkeypatch.setattr("youtube_smart_downloader.app.messagebox.askyesno", ask)
    monkeypatch.setattr(app, "_finish_close", Mock())
    app.worker = Mock()
    app.tk.call("::tk::mac::Quit")
    ask.assert_called_once()
    assert app.closing is accept and app.winfo_exists()
    app.closing = False  # So that the fixture closes the window.


@pytest.mark.parametrize("system,expected", [("windows", 1), ("linux", 0), ("macos", 0)])
def test_ico_icon_is_only_for_windows(
    monkeypatch: pytest.MonkeyPatch, system: System, expected: int
) -> None:
    monkeypatch.setattr(platforms, "system", lambda: system)
    window = Mock()
    set_icon(window)
    assert window.iconbitmap.call_count == expected


def test_windows_open_over_the_main_one(app: App) -> None:
    for show in (app._show_about, app._show_tools, app._show_advanced):
        show()
    for window in (app._about_window, app._tools_window, app._advanced_window):
        assert window is not None
        wait_for(app, window.winfo_viewable)
        assert str(window.transient()) == str(app)
    assert app._app_icon.width() == 256


# Links


def test_link_opens_in_the_browser(monkeypatch: pytest.MonkeyPatch) -> None:
    browser = Mock(return_value=True)
    monkeypatch.setattr("webbrowser.get", Mock())
    monkeypatch.setattr("webbrowser.open_new_tab", browser)
    open_link(None, URL)
    browser.assert_called_once_with(URL)


def test_address_is_shown_without_a_browser(app: App, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("webbrowser.get", Mock())
    monkeypatch.setattr("webbrowser.open_new_tab", lambda url: False)
    # A modal window also has links.
    master = ctk.CTkToplevel(app)
    wait_for(app, master.winfo_viewable)
    master.grab_set()
    open_link(master, URL)
    (link,) = link_windows(master)
    assert link.address.get() == URL
    link.copy_button.invoke()
    assert app.clipboard_get() == URL
    wait_for(app, lambda: app.grab_current() is link)
    link.destroy()
    assert app.grab_current() is master
    master.destroy()


@pytest.fixture
def opener(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Callable[[str], None]:
    """Use a simulated xdg-open, which runs these commands, as the browser of the system."""
    if sys.platform == "win32":
        pytest.skip("Windows has no xdg-open")

    def install(commands: str) -> None:
        program = tmp_path / "xdg-open"
        program.write_text(f"#!/bin/sh\necho \"$1\" > '{tmp_path}/address'\n{commands}\n")
        program.chmod(0o755)
        monkeypatch.setenv("PATH", str(tmp_path), prepend=os.pathsep)
        browser = webbrowser.BackgroundBrowser("xdg-open")
        monkeypatch.setattr("webbrowser.get", lambda: browser)

    return install


def link_windows(window: Any) -> list[LinkWindow]:
    return [x for x in window.winfo_children() if isinstance(x, LinkWindow)]


@pytest.mark.parametrize("close_master", [False, True])
def test_address_is_shown_if_xdg_open_fails_later(
    app: App, opener: Callable[[str], None], close_master: bool
) -> None:
    opener("sleep 0.5; exit 3")
    master = ctk.CTkToplevel(app)
    started = time.monotonic()
    open_link(master, URL)
    assert time.monotonic() - started < 0.4, "The interface was blocked"
    assert not link_windows(master)
    if close_master:
        master.destroy()
    parent = app if close_master else master
    wait_for(app, lambda: link_windows(parent))
    assert link_windows(parent)[0].address.get() == URL


@pytest.mark.parametrize("commands", ["exit 0", "exec sleep 1"])
def test_nothing_is_shown_if_xdg_open_works(
    app: App,
    opener: Callable[[str], None],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    commands: str,
) -> None:
    """It can also keep running as long as the browser, whose result does not matter."""
    monkeypatch.setattr(about, "OPENER_SECONDS", 0.3)
    opener(commands)
    open_link(app, URL)
    address = tmp_path / "address"
    wait_for(app, lambda: address.exists() and address.read_text() == f"{URL}\n")
    end = time.monotonic() + 0.6
    wait_for(app, lambda: time.monotonic() > end)
    assert not link_windows(app)


def test_address_waits_for_an_open_dialog(
    app: App, opener: Callable[[str], None], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(about, "dialog_open", lambda: True)
    opener("exit 3")
    open_link(app, URL)
    end = time.monotonic() + 0.5
    wait_for(app, lambda: time.monotonic() > end)
    assert not link_windows(app)
    monkeypatch.setattr(about, "dialog_open", lambda: False)
    wait_for(app, lambda: link_windows(app))


def test_address_is_shown_if_there_is_no_browser_at_all(
    app: App, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("webbrowser.get", Mock(side_effect=webbrowser.Error("None")))
    open_link(app, URL)
    (link,) = link_windows(app)
    wait_for(app, lambda: app.grab_current() is link)


# Texts


def texts(widget: Any) -> Iterator[str]:
    """Yield the title and every text of a window and of what it contains."""
    if isinstance(widget, (tk.Tk, tk.Toplevel)):
        yield widget.title()
    if isinstance(widget, tk.Text):
        yield widget.get("1.0", "end")
    elif isinstance(widget, (tk.Label, tk.Button)):
        yield str(widget.cget("text"))
    for child in widget.winfo_children():
        yield from texts(child)


@pytest.mark.skipif(sys.platform == "win32", reason="They are the texts of the other systems")
@pytest.mark.parametrize("state", ["working", "missing", "damaged"])
def test_no_text_names_windows_on_another_system(
    app: App, monkeypatch: pytest.MonkeyPatch, state: str
) -> None:
    copies = (ToolCopy(WINGET_PATH, "other", "1.0"),)
    statuses = [
        ToolStatus(spec, path=WINGET_PATH, version="1.0", other_copies=copies) for spec in SPECS
    ]
    recovery = Recovery()
    if state == "missing":
        statuses = [ToolStatus(spec, error="Not found on PATH") for spec in SPECS]
    elif state == "damaged":
        statuses[0] = ToolStatus(YT_DLP, error="The file has changed", source=Source("managed"))
        recovery = Recovery(others=(statuses[1],))
    else:
        assert not any(status.shadows_winget for status in statuses)
        assert {status.origin for status in statuses} == {"other"}
    # Without downloads, the missing tools are explained. With them, GitHub would be asked.
    monkeypatch.setattr(platforms, "can_download_tools", lambda: state != "missing")
    update_state = UpdateState(recovery=recovery)
    app._tools_local(statuses, update_state)
    app._tools_updates(statuses, update_state)
    if state == "missing":
        monkeypatch.setattr(messagebox, "askyesno", Mock(return_value=False))
        app._confirm_install([Release("stable", "2026.12.12")])
    app._show_tools()
    app._show_advanced()
    app._show_about()
    assert app._tools_window is not None and app._about_window is not None
    app._tools_window.toggle_advanced()
    dialogs = [
        str(argument)
        for name in ("showinfo", "showerror", "askyesno", "askretrycancel")
        for call in getattr(messagebox, name).call_args_list
        for argument in call.args
    ]
    assert bool(dialogs) is (state == "missing")
    # A path is a fact about a file, whatever the system.
    shown = [text.replace(WINGET_PATH, "") for text in (*texts(app), *dialogs)]
    assert any("Tools" in text for text in shown)
    assert not [text for text in shown if re.search(r"\bWindows\b|winget", text, re.IGNORECASE)]


def test_notices_of_the_source_code_do_not_describe_a_package() -> None:
    text = about.license_text()
    assert "Permission is hereby granted" in text and about.SOURCE_NOTE in text
    assert not re.search(r"\bWindows\b|winget", text, re.IGNORECASE)


def test_notices_of_a_package_are_its_own(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    assert "could not be read" in about.license_text()
    (tmp_path / "release-docs").mkdir()
    for name in ("LICENSE.txt", "THIRD_PARTY_NOTICES.txt"):
        (tmp_path / "release-docs" / name).write_text(f"Text of {name}", encoding="utf-8")
    text = about.license_text()
    assert text == "Text of LICENSE.txt\n\nText of THIRD_PARTY_NOTICES.txt"


def test_origin_of_a_winget_copy_is_only_for_windows(monkeypatch: pytest.MonkeyPatch) -> None:
    origins = []
    for system in ("windows", "linux", "macos"):
        monkeypatch.setattr(platforms, "system", lambda system=system: system)
        origins.append(ToolStatus(YT_DLP, path=WINGET_PATH, version="1.0").origin)
    assert origins == ["winget", "other", "other"]
