"""Real windows: type through the keyboard focus, rather than setting StringVar."""

import gc
import time
from collections.abc import Callable, Iterator
from types import SimpleNamespace
from typing import Any

import customtkinter as ctk
import pytest

from youtube_smart_downloader.app import language_options
from youtube_smart_downloader.desktop import LINES_PER_STEP
from youtube_smart_downloader.language_picker import LanguagePicker

NewWindow = Callable[[Callable[[], ctk.CTk]], ctk.CTk]


@pytest.fixture(autouse=True)
def collect_windows() -> Iterator[None]:
    """Free the Tk objects in this thread.

    Otherwise a later test can free them in another thread, where each Tk variable waits one
    second for the main loop. That made the local HTTP server of other tests time out.
    """
    yield
    gc.collect()


def settle(root: Any) -> None:
    deadline = time.monotonic() + 0.25
    while time.monotonic() < deadline:
        root.update()
        time.sleep(0.01)


def test_repeated_keyboard_search_across_both_pickers(new_window: NewWindow) -> None:
    root = new_window(ctk.CTk)
    root.attributes("-alpha", 0.0)
    selected: list[str] = []
    pickers = [
        LanguagePicker(root, language_options(audio), selected.append) for audio in (True, False)
    ]
    for picker in pickers:
        picker.pack()
    try:
        settle(root)
        for index, query in enumerate(("french", "japanese", "german", "italian") * 3):
            picker = pickers[index % 2]
            picker._open()
            settle(root)
            focus = root.focus_get()
            assert focus is not None and focus.winfo_class() == "Entry"
            assert str(focus).startswith(str(picker.popup))
            for character in query:
                focus.event_generate("<KeyPress>", keysym=character)
            root.update()
            assert picker.search.get() == query
            assert picker.listing.size() == 1
            assert query in picker.listing.get(0).lower()
            if index % 2:
                focus.event_generate("<Return>")
            else:
                picker.listing.event_generate("<ButtonRelease-1>", x=5, y=5)
            root.update()
            assert picker.popup is None
            assert root.grab_current() is None
        assert len(selected) == 12
        for picker in pickers:
            for cancel in ("escape", "outside"):
                picker._open()
                settle(root)
                if cancel == "escape":
                    root.focus_get().event_generate("<Escape>")
                else:
                    popup = picker.popup
                    assert popup is not None
                    picker._outside_click(SimpleNamespace(x_root=-1, y_root=-1))
                    root.update()
                    # Still open: it must also receive the release of this click.
                    assert picker.popup is popup and root.grab_current() is popup
                    popup.event_generate("<ButtonRelease-1>")
                root.update()
                assert picker.popup is None and root.grab_current() is None
    finally:
        root.destroy()


def test_list_moves_with_the_wheel_and_the_keyboard(new_window: NewWindow) -> None:
    root = new_window(ctk.CTk)
    selected: list[str] = []
    picker = LanguagePicker(root, language_options(True), selected.append)
    picker.pack()
    try:
        picker._open()
        settle(root)
        listing = picker.listing
        listing.event_generate("<MouseWheel>", delta=-240)
        root.update()
        assert listing.index("@0,0") == 2 * LINES_PER_STEP
        listing.event_generate("<MouseWheel>", delta=120)
        root.update()
        assert listing.index("@0,0") == LINES_PER_STEP
        root.focus_get().event_generate("<Down>")
        root.update()
        assert root.focus_get() is listing
        listing.event_generate("<Down>")
        listing.event_generate("<Return>")
        root.update()
        assert selected == [list(picker.options)[1]] and picker.popup is None
    finally:
        root.destroy()


def test_list_uses_the_font_of_the_theme(new_window: NewWindow) -> None:
    root = new_window(ctk.CTk)
    picker = LanguagePicker(root, language_options(True), lambda label: None)
    try:
        picker._open()
        assert ctk.CTkFont().cget("family") in str(picker.listing.cget("font"))
    finally:
        root.destroy()
